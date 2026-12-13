"""Database administration: ``python -m smarthome.persistence <command>``.

Commands:
  status                                   show current and latest schema version
  upgrade [--to N]                         apply pending migrations (back up first)
  downgrade --to N --confirm-data-loss     roll back migrations above N (destroys their data)
  purge                                    delete finished commands, audit, AI interaction
                                           and AI quota records past their retention
  seed-demo                                create the simulated demo home (local/test only,
                                           the application must be stopped)
  seed-public-demo                         simulated demo for the public demo (staging only,
                                           SMARTHOME_DEMO_SEED_ENABLED=true, runtime passwords)
  seed-private-home --home ID --name NAME  separate simulated home for a private account, no
                                           members (the application must be stopped); then
                                           create its owner with `python -m smarthome.auth`
  seed-living-home                         simulated Living Home (local/test only, idempotent,
                                           the application must be stopped)

Reads the connection string from SMARTHOME_DATABASE_URL (or .env).
"""

import argparse
import asyncio
import sys
from datetime import date, datetime, timedelta

from smarthome.core.config import Settings, get_settings
from smarthome.domain.state import utc_now
from smarthome.persistence import migrate
from smarthome.persistence.base import InstanceLockError
from smarthome.persistence.postgres import PostgresCommandStore, connect
from smarthome.persistence.seed import (
    SeedRefusedError,
    seed_demo,
    seed_private_home,
    seed_public_demo,
)
from smarthome.persistence.seed_living import seed_living_home


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m smarthome.persistence", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    up = sub.add_parser("upgrade")
    up.add_argument("--to", type=int, default=None)
    down = sub.add_parser("downgrade")
    down.add_argument("--to", type=int, required=True)
    down.add_argument("--confirm-data-loss", action="store_true")
    sub.add_parser("purge")
    sub.add_parser("seed-demo")
    sub.add_parser("seed-public-demo")
    private = sub.add_parser("seed-private-home")
    private.add_argument("--home", required=True)
    private.add_argument("--name", required=True)
    sub.add_parser("seed-living-home")
    args = parser.parse_args(argv)

    settings = get_settings()
    if settings.database_url is None:
        print("SMARTHOME_DATABASE_URL is not set", file=sys.stderr)
        return 2
    dsn = settings.database_url.get_secret_value()

    if args.command == "purge":
        return asyncio.run(
            _purge(
                dsn,
                settings.command_retention_days,
                settings.audit_retention_days,
                settings.ai_interaction_retention_days,
                settings.ai_quota_retention_days,
            )
        )

    if args.command == "seed-demo":
        return asyncio.run(_seed(settings))

    if args.command == "seed-public-demo":
        return asyncio.run(_seed_public(settings))

    if args.command == "seed-private-home":
        return asyncio.run(_seed_private(settings, args.home, args.name))

    if args.command == "seed-living-home":
        return asyncio.run(_seed_living(settings))

    with connect(dsn) as conn:
        if args.command == "status":
            print(f"current={migrate.current_version(conn)} latest={migrate.latest_version()}")
        elif args.command == "upgrade":
            print(f"applied={migrate.upgrade(conn, args.to)}")
        elif args.command == "downgrade":
            if not args.confirm_data_loss:
                print("refusing: downgrade drops data; pass --confirm-data-loss", file=sys.stderr)
                return 2
            print(f"reverted={migrate.downgrade(conn, args.to)}")
    return 0


async def _seed(settings: Settings) -> int:
    try:
        outcome = await seed_demo(settings)
    except SeedRefusedError as exc:
        print(f"refusing: {exc}", file=sys.stderr)
        return 2
    except InstanceLockError:
        print("refusing: the application is running; stop it first", file=sys.stderr)
        return 2
    print(f"seed-demo: {outcome}")
    return 0


async def _seed_private(settings: Settings, home_id: str, name: str) -> int:
    try:
        outcome = await seed_private_home(settings, home_id, name)
    except SeedRefusedError as exc:
        print(f"refusing: {exc}", file=sys.stderr)
        return 2
    except InstanceLockError:
        print("refusing: the application is running; stop it first", file=sys.stderr)
        return 2
    print(f"seed-private-home: {outcome}")
    return 0


async def _seed_living(settings: Settings) -> int:
    try:
        outcome = await seed_living_home(settings)
    except SeedRefusedError as exc:
        print(f"refusing: {exc}", file=sys.stderr)
        return 2
    except InstanceLockError:
        print("refusing: the application is running; stop it first", file=sys.stderr)
        return 2
    print(f"seed-living-home: {outcome}")
    return 0


async def _seed_public(settings: Settings) -> int:
    try:
        outcome = await seed_public_demo(settings)
    except SeedRefusedError as exc:
        print(f"refusing: {exc}", file=sys.stderr)
        return 2
    except InstanceLockError:
        print("refusing: the application is running; stop it first", file=sys.stderr)
        return 2
    print(f"seed-public-demo: {outcome}")
    return 0


async def _purge(
    dsn: str, command_days: int, audit_days: int, ai_days: int, quota_days: int = 30
) -> int:
    store = await PostgresCommandStore.open(dsn)
    try:
        now = utc_now()
        commands, audit = await store.purge(
            now - timedelta(days=command_days), now - timedelta(days=audit_days)
        )
    finally:
        await store.close()
    interactions = await _purge_interactions(dsn, now - timedelta(days=ai_days))
    quota = await _purge_quota(dsn, (now - timedelta(days=quota_days)).date())
    preferences = await _purge_preferences(dsn, now)
    print(
        f"purged commands={commands} audit_events={audit} ai_interactions={interactions} "
        f"ai_quota_attempts={quota} preferences_expired={preferences}"
    )
    return 0


async def _purge_quota(dsn: str, before: date) -> int:
    """Quota rows of provider days before ``before``; their denial counts go with them."""
    from smarthome.persistence.ai_quota_store import PostgresQuotaStore

    store = await PostgresQuotaStore.open(dsn)
    try:
        return await store.purge(before)
    finally:
        await store.close()


async def _purge_preferences(dsn: str, now: datetime) -> int:
    """Erase the values of preferences whose retention has lapsed (ADR 0017, D11)."""
    from smarthome.persistence.preference_store import PostgresPreferenceStore

    store = await PostgresPreferenceStore.open(dsn)
    try:
        return await store.purge_expired(now)
    finally:
        await store.close()


async def _purge_interactions(dsn: str, older_than: datetime) -> int:
    from smarthome.persistence.ai_interaction_store import PostgresInteractionStore

    store = await PostgresInteractionStore.open(dsn)
    try:
        return await store.purge(older_than)
    finally:
        await store.close()


if __name__ == "__main__":
    sys.exit(main())
