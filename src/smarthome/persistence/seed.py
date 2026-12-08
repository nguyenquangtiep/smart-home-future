"""``seed-demo``: create the simulated demo home in the database (local/test only).

The command takes the instance lock first, so it cannot run while the application is running
(the application's in-memory configuration would no longer match the database), and refuses
outside local/test so simulated data never reaches a real deployment.
"""

from smarthome.auth.passwords import hash_password
from smarthome.auth.store import PostgresAuthStore
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID, build_demo_config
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
