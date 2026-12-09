"""``seed-demo``: create the simulated demo home in the database (local/test only).

The command takes the instance lock first, so it cannot run while the application is running
(the application's in-memory configuration would no longer match the database), and refuses
outside local/test so simulated data never reaches a real deployment.
"""

import re

from smarthome.auth.passwords import hash_password
from smarthome.auth.store import PostgresAuthStore
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID, build_demo_config
from smarthome.domain.models import GatewayConnection, HomeConfig
from smarthome.domain.state import utc_now
from smarthome.persistence.config_store import PostgresHomeConfigStore
from smarthome.persistence.postgres import PostgresCommandStore


class SeedRefusedError(RuntimeError):
    pass


async def seed_demo(settings: Settings) -> str:
    """Seed the demo home. Returns "created" or "exists"; raises SeedRefusedError or
    InstanceLockError."""
    if not settings.permissive:
        raise SeedRefusedError(
            f"seed-demo is only allowed in local/test, not in {settings.environment!r}"
        )
    if settings.database_url is None:
        raise SeedRefusedError("SMARTHOME_DATABASE_URL is not set")
    dsn = settings.database_url.get_secret_value()
    lock = await PostgresCommandStore.open(dsn)
    try:
        await lock.acquire_instance_lock()  # raises InstanceLockError while the app runs
        config_store = await PostgresHomeConfigStore.open(dsn)
        auth_store = await PostgresAuthStore.open(dsn)
        try:
            config, members = build_demo_config()
            exists = any(c.home.id == HOME_ID for c in await config_store.load_all())
            if not exists:
                await config_store.replace_home(config, None)
            await auth_store.seed_demo_users(members, utc_now())
            return "exists" if exists else "created"
        finally:
            await auth_store.close()
            await config_store.close()
    finally:
        await lock.close()


DEMO_PASSWORD_MIN_LENGTH = 16
PUBLIC_DEMO_ENVIRONMENT = "staging"


async def seed_public_demo(
    settings: Settings, *, lock_store: PostgresCommandStore | None = None
) -> str:
    """Public demonstration seed: the simulated home, with passwords from runtime secrets.

    Gates, all required: environment ``staging`` (never production), ``SMARTHOME_DEMO_SEED_ENABLED``
    set, and an owner password of at least 16 characters. Only simulator gateways are created, so
    no household device can be reached. Returns "created" or "exists"."""
    if settings.environment != PUBLIC_DEMO_ENVIRONMENT:
        raise SeedRefusedError(
            f"the public demo seed needs environment {PUBLIC_DEMO_ENVIRONMENT!r}"
        )
    if not settings.demo_seed_enabled:
        raise SeedRefusedError("SMARTHOME_DEMO_SEED_ENABLED is not true")
    if settings.database_url is None:
        raise SeedRefusedError("SMARTHOME_DATABASE_URL is not set")
    secrets_by_user = {
        "user-owner": settings.demo_owner_password,
        "user-member": settings.demo_member_password,
        "user-guest": settings.demo_guest_password,
    }
    owner = secrets_by_user["user-owner"]
    if owner is None or len(owner.get_secret_value()) < DEMO_PASSWORD_MIN_LENGTH:
        raise SeedRefusedError("SMARTHOME_DEMO_OWNER_PASSWORD is missing or too short")
    dsn = settings.database_url.get_secret_value()
    # The caller may already hold the instance lock (application startup); otherwise take it here.
    lock = lock_store if lock_store is not None else await PostgresCommandStore.open(dsn)
    try:
        if lock_store is None:
            await lock.acquire_instance_lock()  # raises InstanceLockError while the app runs
        config_store = await PostgresHomeConfigStore.open(dsn)
        auth_store = await PostgresAuthStore.open(dsn)
        try:
            config, members = build_demo_config()
            exists = any(c.home.id == HOME_ID for c in await config_store.load_all())
            if not exists:
                await config_store.replace_home(config, None)
            now = utc_now()
            await auth_store.seed_demo_users(members, now)
            for member in members:
                secret = secrets_by_user.get(member.user_id)
                if secret is None:
                    continue  # no password configured: this demo account cannot sign in
                if len(secret.get_secret_value()) < DEMO_PASSWORD_MIN_LENGTH:
                    raise SeedRefusedError(f"demo password for {member.user_id} is too short")
                digest = await hash_password(secret.get_secret_value())
                await auth_store.set_demo_password(member.user_id, digest, now)
            return "exists" if exists else "created"
        finally:
            await auth_store.close()
            await config_store.close()
    finally:
        if lock_store is None:
            await lock.close()


PRIVATE_HOME_ID = re.compile(r"^home-[a-z0-9-]{1,40}$")


def private_home_config(home_id: str, name: str) -> HomeConfig:
    """A separate simulated home for a private account (V5.0.2): the demo layout with its own
    identifiers and its own simulator gateway, and no members. It shares nothing with the public
    demo home, so the private owner's AI records and plans never appear in the demo home."""
    config, _ = build_demo_config()
    gateway = GatewayConnection(
        id=f"gw-{home_id}", home_id=home_id, kind="simulator", name="Simulator"
    )
    devices = tuple(
        device.model_copy(
            update={"id": f"{home_id}-{device.id}", "home_id": home_id, "gateway": gateway.id}
        )
        for device in config.devices
    )
    return config.model_copy(
        update={
            "home": config.home.model_copy(update={"id": home_id, "name": name}),
            "version": 1,
            "gateways": (gateway,),
            "devices": devices,
        }
    )


async def seed_private_home(settings: Settings, home_id: str, name: str) -> str:
    """Create a separate simulated home for a private owner (accounts are created afterwards with
    ``python -m smarthome.auth create-owner``). Returns "created" or "exists".

    Takes the instance lock, like ``seed-demo``: the running application keeps its configuration in
    memory, so the home is created while it is stopped and loaded at the next start. Only a
    simulator gateway is created: no household device can be reached through this home."""
    if PRIVATE_HOME_ID.fullmatch(home_id) is None or home_id == HOME_ID:
        raise SeedRefusedError("the home id must look like home-<letters-digits>, not the demo")
    if not name.strip() or len(name) > 80:
        raise SeedRefusedError("the home name must be 1 to 80 characters")
    if settings.database_url is None:
        raise SeedRefusedError("SMARTHOME_DATABASE_URL is not set")
    dsn = settings.database_url.get_secret_value()
    lock = await PostgresCommandStore.open(dsn)
    try:
        await lock.acquire_instance_lock()  # raises InstanceLockError while the app runs
        config_store = await PostgresHomeConfigStore.open(dsn)
        try:
            if any(c.home.id == home_id for c in await config_store.load_all()):
                return "exists"
            await config_store.replace_home(private_home_config(home_id, name.strip()), None)
            return "created"
        finally:
            await config_store.close()
    finally:
        await lock.close()
