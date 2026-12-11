"""Living Home: the simulated two-storey demonstration house (V6.1 Phase 4).

Every device here is simulated. It uses its own ``simulator`` gateway and home id, so it can
never reach a legacy device, a real gateway, or the public demo home. Nothing here is physical
telemetry: the initial values below are simulation starting points and are reported with
``Source.SIMULATED``.

The house has the same floors, room ids, room names and footprints as the frontend model
``web/src/twin/houseModel.ts`` (``LIVING_HOME``). Each device names the frontend attachment point
it is drawn at (``attachment_id``). ``python -m smarthome.living_home`` prints the contract that the
frontend loads from ``web/src/twin/livingHomeContract.json``. A backend test fails when the two
drift apart, so the mapping cannot silently go stale.

Only capabilities the domain supports are used. A device with no drawn visual part is not
registered, so the inventory is smaller than the 32-device proposal (see the V6.1 report).
"""

import json
import sys
from typing import NamedTuple

from smarthome.domain import capabilities as caps
from smarthome.domain.capabilities import Capability, CapabilityKind, Role
from smarthome.domain.models import (
    Device,
    DeviceType,
    Floor,
    GatewayConnection,
    Home,
    HomeConfig,
    Member,
    Placement,
    Room,
)

LIVING_HOME_ID = "home-living"
LIVING_GATEWAY_ID = "gw-home-living"

GROUND_FLOOR = "living-ground"
UPPER_FLOOR = "living-upper"

FLOORS: tuple[Floor, ...] = (
    Floor(id=GROUND_FLOOR, name="Tầng trệt", level=0, elevation_m=0.0),
    Floor(id=UPPER_FLOOR, name="Tầng lầu", level=1, elevation_m=3.2),
)

# id, floor, name, footprint [x, z, width, depth] in metres (same as houseModel.ts).
_ROOMS: tuple[tuple[str, str, str, tuple[float, float, float, float]], ...] = (
    ("lh-foyer", GROUND_FLOOR, "Sảnh vào", (0, 0, 3, 3)),
    ("lh-living", GROUND_FLOOR, "Phòng khách", (3, 0, 5, 5)),
    ("lh-kitchen", GROUND_FLOOR, "Bếp", (8, 0, 4, 4)),
    ("lh-dining", GROUND_FLOOR, "Phòng ăn", (0, 3, 3, 4)),
    ("lh-guest", GROUND_FLOOR, "Phòng ngủ khách", (8, 4, 4, 4)),
    ("lh-wc-ground", GROUND_FLOOR, "WC tầng trệt", (3, 5, 2, 3)),
    ("lh-garden", GROUND_FLOOR, "Sân vườn", (0, 8, 12, 3)),
    ("lh-master", UPPER_FLOOR, "Phòng ngủ chính", (0, 0, 6, 5)),
    ("lh-bedroom-2", UPPER_FLOOR, "Phòng ngủ thứ hai", (6, 0, 4, 5)),
    ("lh-wc-upper", UPPER_FLOOR, "WC tầng lầu", (0, 5, 3, 3)),
    ("lh-hall", UPPER_FLOOR, "Hành lang", (3, 5, 2, 3)),
    ("lh-study", UPPER_FLOOR, "Phòng làm việc", (8, 5, 4, 4)),
    ("lh-balcony", UPPER_FLOOR, "Ban công", (0, 8, 8, 2)),
)

ROOMS: tuple[Room, ...] = tuple(
    Room(id=room_id, floor_id=floor_id, name=name, footprint=footprint)
    for room_id, floor_id, name, footprint in _ROOMS
)
ROOM_IDS: frozenset[str] = frozenset(room.id for room in ROOMS)

# Household members who may see the house. The same roles as the public demo accounts.
MEMBERS: tuple[Member, ...] = (
    Member(user_id="user-owner", home_id=LIVING_HOME_ID, display_name="Chủ nhà", role=Role.OWNER),
    Member(
        user_id="user-member", home_id=LIVING_HOME_ID, display_name="Thành viên", role=Role.MEMBER
    ),
    Member(user_id="user-guest", home_id=LIVING_HOME_ID, display_name="Khách", role=Role.GUEST),
)

_LIGHT = (caps.on_off(), caps.brightness())
_LOCK = caps.lock()


class DeviceSpec(NamedTuple):
    """One simulated device. ``attachments`` are frontend attachment ids; ``at`` is their place."""

    id: str
    room_id: str
    name: str
    type: DeviceType
    capabilities: tuple[Capability, ...]
    attachments: tuple[str, ...]
    at: tuple[float, float, float]


_DOOR_LOCK_ATTACHMENT = "att-opening-living-ground:lh-foyer:z:0.07:1.05"

DEVICE_SPECS: tuple[DeviceSpec, ...] = (
    # Lights: on/off and brightness. Each light has a fixed attachment point in the scene.
    DeviceSpec(
        "lh-light-living-ceiling",
        "lh-living",
        "Đèn trần phòng khách",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-living-ceiling",),
        (5.5, 2.79, 2.5),
    ),
    DeviceSpec(
        "lh-light-living-floor",
        "lh-living",
        "Đèn cây phòng khách",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-living-floor-lamp",),
        (3.45, 1.5, 0.75),
    ),
    DeviceSpec(
        "lh-light-kitchen-ceiling",
        "lh-kitchen",
        "Đèn trần bếp",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-kitchen-ceiling",),
        (9.8, 2.79, 2.0),
    ),
    DeviceSpec(
        "lh-light-dining-pendant",
        "lh-dining",
        "Đèn thả phòng ăn",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-dining-pendant",),
        (1.3, 1.85, 5.2),
    ),
    DeviceSpec(
        "lh-light-master-ceiling",
        "lh-master",
        "Đèn trần phòng ngủ chính",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-master-ceiling",),
        (3.0, 2.79, 2.5),
    ),
    DeviceSpec(
        "lh-light-master-bedside-a",
        "lh-master",
        "Đèn đầu giường A phòng ngủ chính",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-master-bedside-west",),
        (0.6, 0.6, 1.0),
    ),
    DeviceSpec(
        "lh-light-master-bedside-b",
        "lh-master",
        "Đèn đầu giường B phòng ngủ chính",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-master-bedside-east",),
        (0.6, 0.6, 3.9),
    ),
    DeviceSpec(
        "lh-light-guest-bedside",
        "lh-guest",
        "Đèn đầu giường phòng ngủ khách",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-guest-bedside",),
        (9.3, 0.62, 5.1),
    ),
    DeviceSpec(
        "lh-light-bedroom2-bedside",
        "lh-bedroom-2",
        "Đèn đầu giường phòng ngủ thứ hai",
        DeviceType.LIGHT,
        _LIGHT,
        ("att-bedroom2-bedside",),
        (9.2, 0.6, 0.5),
    ),
    # Motorised curtains: one device per window set. Position 0 is closed, 100 is open.
    DeviceSpec(
        "lh-curtain-living",
        "lh-living",
        "Rèm phòng khách",
        DeviceType.CURTAIN,
        (caps.position(),),
        ("att-living-curtain-west", "att-living-curtain-east"),
        (5.5, 1.37, 0.24),
    ),
    DeviceSpec(
        "lh-curtain-guest",
        "lh-guest",
        "Rèm phòng ngủ khách",
        DeviceType.CURTAIN,
        (caps.position(),),
        ("att-guest-curtain-west", "att-guest-curtain-east"),
        (10.0, 1.37, 7.76),
    ),
    DeviceSpec(
        "lh-curtain-master",
        "lh-master",
        "Rèm phòng ngủ chính",
        DeviceType.CURTAIN,
        (caps.position(),),
        ("att-master-curtain-west", "att-master-curtain-east"),
        (3.0, 1.37, 0.24),
    ),
    DeviceSpec(
        "lh-curtain-bedroom2",
        "lh-bedroom-2",
        "Rèm phòng ngủ thứ hai",
        DeviceType.CURTAIN,
        (caps.position(),),
        ("att-bedroom2-curtain-west", "att-bedroom2-curtain-east"),
        (8.0, 1.37, 0.2),
    ),
    # Television and air conditioners.
    DeviceSpec(
        "lh-tv-living",
        "lh-living",
        "TV phòng khách",
        DeviceType.TV,
        (caps.on_off(),),
        ("att-living-television",),
        (7.83, 1.3, 3.6),
    ),
    DeviceSpec(
        "lh-ac-living",
        "lh-living",
        "Điều hòa phòng khách",
        DeviceType.AIR_CONDITIONER,
        (caps.on_off(), caps.target_temperature(), caps.hvac_mode()),
        ("att-living-ac",),
        (7.74, 2.42, 4.45),
    ),
    DeviceSpec(
        "lh-ac-master",
        "lh-master",
        "Điều hòa phòng ngủ chính",
        DeviceType.AIR_CONDITIONER,
        (caps.on_off(), caps.target_temperature(), caps.hvac_mode()),
        ("att-master-ac",),
        (5.85, 2.35, 3.8),
    ),
    # Ceiling fan in the study: on/off only. Speed control is not a supported capability.
    DeviceSpec(
        "lh-fan-study",
        "lh-study",
        "Quạt trần phòng làm việc",
        DeviceType.FAN,
        (caps.on_off(),),
        ("att-study-fan",),
        (10.0, 2.55, 7.0),
    ),
    # Entrance door lock: locking is the safe value; unlocking needs the owner's confirmation.
    DeviceSpec(
        "lh-lock-front-door",
        "lh-foyer",
        "Khóa cửa chính",
        DeviceType.LOCK,
        (_LOCK,),
        (_DOOR_LOCK_ATTACHMENT,),
        (0.07, 1.0, 1.5),
    ),
    # Read-only sensors (simulated observations, not physical telemetry).
    DeviceSpec(
        "lh-motion-living",
        "lh-living",
        "Cảm biến chuyển động phòng khách",
        DeviceType.SENSOR,
        (caps.sensor(CapabilityKind.OCCUPANCY, None, max_age_s=600),),
        ("att-living-motion",),
        (5.0, 2.6, 4.6),
    ),
    DeviceSpec(
        "lh-climate-living",
        "lh-living",
        "Cảm biến nhiệt ẩm phòng khách",
        DeviceType.SENSOR,
        (caps.sensor(CapabilityKind.TEMPERATURE, "°C"), caps.sensor(CapabilityKind.HUMIDITY, "%")),
        ("att-living-climate",),
        (4.0, 1.4, 4.5),
    ),
)

# Simulation starting values. The simulator reports these with Source.SIMULATED at start-up.
LIVING_INITIAL_STATE: dict[str, dict[CapabilityKind, bool | float | str]] = {
    "lh-light-living-ceiling": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 80},
    "lh-light-living-floor": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 70},
    "lh-light-kitchen-ceiling": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 80},
    "lh-light-dining-pendant": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 70},
    "lh-light-master-ceiling": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 80},
    "lh-light-master-bedside-a": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 60},
    "lh-light-master-bedside-b": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 60},
    "lh-light-guest-bedside": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 60},
    "lh-light-bedroom2-bedside": {CapabilityKind.ON_OFF: False, CapabilityKind.BRIGHTNESS: 60},
    "lh-curtain-living": {CapabilityKind.POSITION: 100},
    "lh-curtain-guest": {CapabilityKind.POSITION: 100},
    "lh-curtain-master": {CapabilityKind.POSITION: 100},
    "lh-curtain-bedroom2": {CapabilityKind.POSITION: 100},
    "lh-tv-living": {CapabilityKind.ON_OFF: False},
    "lh-ac-living": {
        CapabilityKind.ON_OFF: False,
        CapabilityKind.TARGET_TEMPERATURE: 26,
        CapabilityKind.HVAC_MODE: "cool",
    },
    "lh-ac-master": {
        CapabilityKind.ON_OFF: False,
        CapabilityKind.TARGET_TEMPERATURE: 26,
        CapabilityKind.HVAC_MODE: "cool",
    },
    "lh-fan-study": {CapabilityKind.ON_OFF: False},
    "lh-lock-front-door": {CapabilityKind.LOCK: "locked"},
    "lh-motion-living": {CapabilityKind.OCCUPANCY: False},
    "lh-climate-living": {CapabilityKind.TEMPERATURE: 27.5, CapabilityKind.HUMIDITY: 65},
}


def build_living_devices() -> tuple[Device, ...]:
    gateway = LIVING_GATEWAY_ID
    return tuple(
        Device(
            id=spec.id,
            home_id=LIVING_HOME_ID,
            room_id=spec.room_id,
            name=spec.name,
            type=spec.type,
            manufacturer="Simulator",
            model=f"sim-living-{spec.type.value}",
            capabilities=spec.capabilities,
            placement=Placement(room_id=spec.room_id, position=spec.at),
            gateway=gateway,
            external_ref=f"sim.{spec.id}",
        )
        for spec in DEVICE_SPECS
    )


def build_living_home() -> HomeConfig:
    """The Living Home as one consistent snapshot: structure, its simulator gateway and devices."""
    home = Home(
        id=LIVING_HOME_ID,
        name="Nhà Living (giả lập)",
        floors=FLOORS,
        rooms=ROOMS,
        simulated=True,
    )
    gateway = GatewayConnection(
        id=LIVING_GATEWAY_ID,
        home_id=LIVING_HOME_ID,
        kind="simulator",
        name="Simulator Living Home",
    )
    return HomeConfig(home=home, version=1, gateways=(gateway,), devices=build_living_devices())


def build_living_config() -> tuple[HomeConfig, list[Member]]:
    return build_living_home(), list(MEMBERS)


def validate_living_home(config: HomeConfig) -> list[str]:
    """Problems with a Living Home definition. An empty list means the definition is consistent."""
    problems: list[str] = []
    floor_ids = {floor.id for floor in config.home.floors}
    rooms = {room.id: room for room in config.home.rooms}
    device_ids: set[str] = set()
    attachment_ids: set[str] = set()
    for device in config.devices:
        if device.id in device_ids:
            problems.append(f"duplicate device id {device.id}")
        device_ids.add(device.id)
        if device.home_id != config.home.id:
            problems.append(f"{device.id} belongs to another home")
        room = rooms.get(device.room_id)
        if room is None:
            problems.append(f"{device.id} refers to unknown room {device.room_id}")
        elif room.floor_id not in floor_ids:
            problems.append(f"{room.id} refers to unknown floor {room.floor_id}")
        if device.gateway not in {gateway.id for gateway in config.gateways}:
            problems.append(f"{device.id} refers to an unknown gateway")
    for spec in DEVICE_SPECS:
        for attachment in spec.attachments:
            if attachment in attachment_ids:
                problems.append(f"attachment {attachment} is used by more than one device")
            attachment_ids.add(attachment)
        if spec.room_id not in ROOM_IDS:
            problems.append(f"{spec.id} is not in a Living Home room")
    if set(LIVING_INITIAL_STATE) - device_ids:
        problems.append("initial state names a device that is not registered")
    return problems


def living_contract() -> dict[str, object]:
    """The device inventory for the frontend, as plain JSON values (no secrets, no internal ids)."""
    return {
        "homeId": LIVING_HOME_ID,
        "devices": [
            {
                "id": spec.id,
                "roomId": spec.room_id,
                "name": spec.name,
                "type": spec.type.value,
                "capabilities": [cap.kind.value for cap in spec.capabilities],
                "attachments": list(spec.attachments),
                "at": list(spec.at),
                "simulated": True,
            }
            for spec in DEVICE_SPECS
        ],
    }


def main() -> None:
    """Print the contract JSON used by the frontend (``python -m smarthome.living_home``)."""
    problems = validate_living_home(build_living_home())
    if problems:
        raise SystemExit("invalid Living Home definition: " + "; ".join(problems))
    # Bytes, not text: the console code page on Windows cannot encode Vietnamese.
    payload = json.dumps(living_contract(), ensure_ascii=False, indent=2) + "\n"
    sys.stdout.buffer.write(payload.encode("utf-8"))


if __name__ == "__main__":
    main()


__all__ = [
    "DEVICE_SPECS",
    "LIVING_GATEWAY_ID",
    "LIVING_HOME_ID",
    "LIVING_INITIAL_STATE",
    "MEMBERS",
    "ROOMS",
    "build_living_config",
    "build_living_home",
    "living_contract",
    "validate_living_home",
]
