"""``seed-living-home``: provision the simulated Living Home in the database (local/test only).

Like ``seed-demo``, this takes the instance lock first, so it cannot run while the application is
running, and it refuses outside local/test. It never edits the legacy demo home or any other home.

Idempotent: a second run finds the Living Home already stored and changes nothing. If the stored
home differs from the definition in ``smarthome.living_home`` (other devices, rooms or
capabilities), the command refuses instead of silently rewriting the home. Device states are not
touched: they are simulation starting points, and the simulator reports them at start-up.
"""

from collections.abc import Iterable

from smarthome.auth.store import PostgresAuthStore
from smarthome.core.config import Settings
from smarthome.domain.models import Device
from smarthome.domain.state import utc_now
from smarthome.living_home import LIVING_HOME_ID, build_living_config, validate_living_home
from smarthome.persistence.config_store import PostgresHomeConfigStore
from smarthome.persistence.postgres import PostgresCommandStore
from smarthome.persistence.seed import SeedRefusedError


def _device_fingerprint(devices: Iterable[Device]) -> dict[str, tuple[object, ...]]:
    """Identity of each device: room, name and capabilities. Equal results mean equal homes."""
    return {device.id: (device.room_id, device.name, device.capabilities) for device in devices}


async def seed_living_home(settings: Settings) -> str:
    """Provision the Living Home. Returns "created" or "exists"; raises SeedRefusedError or
    InstanceLockError."""
    if not settings.permissive:
        raise SeedRefusedError(
            f"seed-living-home is only allowed in local/test, not in {settings.environment!r}"
        )
    if settings.database_url is None:
        raise SeedRefusedError("SMARTHOME_DATABASE_URL is not set")
    config, members = build_living_config()
    problems = validate_living_home(config)
    if problems:
        raise SeedRefusedError("the Living Home definition is invalid: " + "; ".join(problems))
    dsn = settings.database_url.get_secret_value()
    lock = await PostgresCommandStore.open(dsn)
    try:
        await lock.acquire_instance_lock()  # raises InstanceLockError while the app runs
        config_store = await PostgresHomeConfigStore.open(dsn)
        auth_store = await PostgresAuthStore.open(dsn)
        try:
            stored = [c for c in await config_store.load_all() if c.home.id == LIVING_HOME_ID]
            exists = bool(stored)
            if exists:
                if _device_fingerprint(stored[0].devices) != _device_fingerprint(config.devices):
                    raise SeedRefusedError(
                        "the stored Living Home differs from its definition; it was not changed"
                    )
            else:
                await config_store.replace_home(config, None)
            await auth_store.seed_demo_users(list(members), utc_now())
            return "exists" if exists else "created"
        finally:
            await auth_store.close()
            await config_store.close()
    finally:
        await lock.close()
