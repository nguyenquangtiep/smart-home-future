"""Lab-only seeding for the S2-10 Level B backend. Runs once per fresh lab root.

Uses only the production stores: PostgresHomeConfigStore for the home, PostgresAuthStore for the lab
owner, and the production password hashing. It creates one home whose device is bound to a demo
light of the laboratory Home Assistant, one owner account with a random password, and one
LAB-scope reliability profile on the pinned HA version. The password goes to the secrets directory
(mode 0600); the profile goes to the state directory. No household device is touched.
"""

import asyncio
import json
import os
import secrets
import ssl
import sys
from datetime import datetime
from pathlib import Path

from websockets.asyncio.client import connect

from smarthome.auth.passwords import hash_password
from smarthome.auth.store import PostgresAuthStore
from smarthome.domain import capabilities as caps
from smarthome.domain.capabilities import Role
from smarthome.domain.models import (
    Device,
    DeviceType,
    Floor,
    GatewayConnection,
    Home,
    HomeConfig,
    Member,
    Room,
)
from smarthome.domain.state import utc_now
from smarthome.gateway.ha.profiles import (
    MAPPING_VERSION,
    ProfileFingerprint,
    ProfileScope,
    ProfileStatus,
    ReliabilityProfile,
)
from smarthome.persistence.config_store import PostgresHomeConfigStore

HOME_ID = "home-lab"
GATEWAY_ID = "ha-lab"
DEVICE_ID = "dev-lab-light"
OWNER_ID = "user-lab-owner"
OWNER_EMAIL = f"{OWNER_ID}@demo.invalid"  # reserved ".invalid" domain; not a real mailbox
# The gateway record stores the HTTP base URL; the adapter derives the WebSocket path itself.
HA_BASE_URL = "https://ha.lab.test"
HA_WEBSOCKET_URL = "wss://ha.lab.test/api/websocket"
PASSWORD_FILE = "lab-owner-password"
PROFILE_FILE = "profiles.json"


def required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        sys.exit(f"seed refused: {name} is not set")
    return value


async def discover_demo_light(token: str, ca_file: str) -> str:
    """The first demo light this Home Assistant exposes. Only entity ids are read, never secrets."""
    socket = await connect(
        HA_WEBSOCKET_URL,
        ssl=ssl.create_default_context(cafile=ca_file),
        max_size=2**22,
        open_timeout=30,
    )
    try:
        json.loads(await socket.recv())
        await socket.send(json.dumps({"type": "auth", "access_token": token}))
        if json.loads(await socket.recv()).get("type") != "auth_ok":
            sys.exit("seed refused: the laboratory token was not accepted by Home Assistant")
        await socket.send(json.dumps({"id": 1, "type": "get_states"}))
        states = json.loads(await socket.recv())["result"]
    finally:
        await socket.close()
    lights = sorted(s["entity_id"] for s in states if s["entity_id"].startswith("light."))
    if not lights:
        sys.exit("seed refused: no demo light is exposed by the laboratory Home Assistant")
    return lights[0]


def build_config(entity_id: str) -> HomeConfig:
    home = Home(
        id=HOME_ID,
        name="Nhà phòng thí nghiệm",
        floors=(Floor(id="floor-1", name="Tầng 1", level=1),),
        rooms=(
            Room(id="room-1", floor_id="floor-1", name="Phòng thí nghiệm", footprint=(0, 0, 5, 5)),
        ),
    )
    gateway = GatewayConnection(
        id=GATEWAY_ID,
        home_id=HOME_ID,
        kind="home_assistant",
        name="Home Assistant phòng thí nghiệm",
        url=HA_BASE_URL,
        secret_ref="SMARTHOME_HA_TOKEN",
    )
    device = Device(
        id=DEVICE_ID,
        home_id=HOME_ID,
        room_id="room-1",
        name="Đèn demo",
        type=DeviceType.LIGHT,
        manufacturer="Home Assistant demo",
        model="demo light",
        capabilities=(caps.on_off(),),
        gateway=GATEWAY_ID,
        external_ref=entity_id,
    )
    return HomeConfig(home=home, version=1, gateways=(gateway,), devices=(device,))


def build_profile(device: Device, ha_version: str, now: datetime) -> ReliabilityProfile:
    """A synthetic LAB-scope profile. approved_by names the fixture, not an owner: it is not a pilot
    approval and does not qualify any physical device."""
    return ReliabilityProfile(
        profile_id=f"lab-{device.id}",
        revision=1,
        scope=ProfileScope.LAB,
        status=ProfileStatus.APPROVED,
        fingerprint=ProfileFingerprint(
            gateway_id=device.gateway,
            entity_id=device.external_ref,
            manufacturer=device.manufacturer,
            model=device.model,
            ha_version=ha_version,
            mapping_version=MAPPING_VERSION,
            firmware=None,
        ),
        capabilities=frozenset(c.kind for c in device.capabilities),
        approved_by="lab-synthetic-fixture",
        approved_on=now.date(),
        qualification_ref=None,
    )


def write_private(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)


async def main() -> None:
    dsn = required("SMARTHOME_DATABASE_URL")
    token = required("SMARTHOME_HA_TOKEN")
    ca_file = required("SMARTHOME_HA_CA_FILE")
    ha_version = required("SMARTHOME_LAB_HA_VERSION")
    out_dir = Path(required("SMARTHOME_LAB_OUT"))
    state_dir = Path(required("SMARTHOME_LAB_STATE"))
    password_path = out_dir / PASSWORD_FILE
    if password_path.exists():
        sys.exit("seed refused: this lab root is already seeded; use a fresh root")

    entity_id = await discover_demo_light(token, ca_file)
    config = build_config(entity_id)
    now = utc_now()
    owner = Member(
        user_id=OWNER_ID, home_id=HOME_ID, display_name="Chủ phòng thí nghiệm", role=Role.OWNER
    )
    password = secrets.token_urlsafe(24)

    config_store = await PostgresHomeConfigStore.open(dsn)
    try:
        await config_store.replace_home(config, None)
    finally:
        await config_store.close()

    auth_store = await PostgresAuthStore.open(dsn)
    try:
        await auth_store.seed_demo_users([owner], now)
        await auth_store.set_password(OWNER_EMAIL, await hash_password(password), now)
    finally:
        await auth_store.close()

    profile = build_profile(config.devices[0], ha_version, now)
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / PROFILE_FILE).write_text(
        json.dumps({"profiles": [profile.model_dump(mode="json")]}, ensure_ascii=False),
        encoding="utf-8",
    )
    write_private(password_path, password)
    print(
        json.dumps(
            {"seeded": True, "home": HOME_ID, "device": DEVICE_ID, "profile": profile.profile_id}
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
