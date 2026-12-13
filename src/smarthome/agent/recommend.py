"""Goal-oriented recommendations (V5.0.3), grounded in the household's devices and fresh state.

"Tôi thấy nóng quá", "Chuẩn bị nhà để tôi đi ngủ", "Tối nay 7h tôi về nhà", "Tôi muốn tiết kiệm
điện": each goal becomes a short list of proposed steps built from rules, from the devices the
person may operate and from current, fresh device state. No model is called.

A recommendation is only a proposal. For a present goal it becomes an ordinary plan that goes
through ``check_proposal`` and needs the person's "Xác nhận và thực hiện". For a future goal it is
advisory only: shown with its time, never stored as a runnable plan, never executed now.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from smarthome.agent.context import Goal, Refinements
from smarthome.agent.plan import ProposedStep
from smarthome.control.policy import Actor
from smarthome.control.preferences import AppliedPreference, explanation
from smarthome.domain.capabilities import CapabilityKind, role_at_least
from smarthome.domain.models import Device, DeviceType
from smarthome.domain.state import Connectivity, DeviceView, DisplayStatus

# Reports in these display states are current; anything else (stale, unknown, offline, pending)
# is not used to decide a step that depends on the present value.
FRESH_STATES = frozenset({DisplayStatus.CONFIRMED, DisplayStatus.SIMULATED})
DEFAULT_COMFORT_C = 26.0
HOT_ROOM_C = 28.0

_HVAC_LABELS = {"cool": "làm mát", "dry": "hút ẩm", "fan_only": "quạt", "auto": "tự động"}


def describe_value(kind: CapabilityKind, value: object) -> str:
    """Vietnamese wording of a capability value, for answers and step reasons."""
    if value is None:
        return "chưa rõ"
    if kind is CapabilityKind.ON_OFF:
        return "bật" if value is True else "tắt"
    if kind is CapabilityKind.LOCK:
        return "khóa" if value == "locked" else "mở khóa"
    if kind is CapabilityKind.OCCUPANCY:
        return "có người" if value is True else "không có người"
    if kind is CapabilityKind.HVAC_MODE:
        return _HVAC_LABELS.get(str(value), str(value))
    number = f"{value:g}" if isinstance(value, int | float) else str(value)
    unit = {
        CapabilityKind.BRIGHTNESS: "%",
        CapabilityKind.POSITION: "%",
        CapabilityKind.TARGET_TEMPERATURE: "°C",
        CapabilityKind.TEMPERATURE: "°C",
        CapabilityKind.HUMIDITY: "%",
        CapabilityKind.POWER: " W",
    }.get(kind, "")
    return f"{number}{unit}"


_READING_LABELS = {
    CapabilityKind.BRIGHTNESS: "độ sáng",
    CapabilityKind.POSITION: "mở",
    CapabilityKind.TARGET_TEMPERATURE: "đặt",
    CapabilityKind.HVAC_MODE: "chế độ",
    CapabilityKind.TEMPERATURE: "nhiệt độ",
    CapabilityKind.HUMIDITY: "độ ẩm",
    CapabilityKind.POWER: "công suất",
}


def describe_reading(kind: CapabilityKind, value: object) -> str:
    """A labelled reading for status answers: "độ sáng 80%", "đặt 27°C", "đang bật"."""
    label = _READING_LABELS.get(kind)
    text = describe_value(kind, value)
    if kind in (CapabilityKind.ON_OFF, CapabilityKind.LOCK):
        return f"đang {text}"
    return f"{label} {text}" if label else text


_UPPER_FLOOR_WORDS = ("tầng trên", "tầng lầu", "lầu")
_GROUND_FLOOR_WORDS = ("tầng trệt", "tầng dưới")


def floor_phrases(name: str, level: int) -> tuple[str, ...]:
    """Words a person may use for a floor: its name, plus the common words for its level.

    Level 0 is the ground floor ("tầng trệt"). Any higher level is an upper floor ("tầng lầu").
    """
    synonyms = _GROUND_FLOOR_WORDS if level == 0 else _UPPER_FLOOR_WORDS
    return (name, *synonyms)


@dataclass(frozen=True)
class Snapshot:
    """The actor's household as it is now: devices, fresh views and local time."""

    actor: Actor
    devices: tuple[Device, ...]
    views: dict[str, DeviceView]
    rooms: dict[str, str]  # room_id -> name
    now: datetime  # local household time
    # Floors, so a request can name one ("tầng trệt") and reach only its devices. Empty for a
    # household whose floors are not known: such a request then names no floor at all.
    room_floors: dict[str, str] = field(default_factory=dict)  # room_id -> floor_id
    floor_words: dict[str, tuple[str, ...]] = field(default_factory=dict)  # floor_id -> phrases

    def by_id(self, device_id: str) -> Device | None:
        return next((d for d in self.devices if d.id == device_id), None)

    def rooms_on(self, floor_ids: Iterable[str]) -> set[str]:
        wanted = set(floor_ids)
        return {room for room, floor in self.room_floors.items() if floor in wanted}

    def on_floor(self, device: Device, floor_ids: Iterable[str]) -> bool:
        return self.room_floors.get(device.room_id) in set(floor_ids)

    def reading(self, device: Device, kind: CapabilityKind) -> tuple[object, bool]:
        """The reported value and whether it is fresh enough to rely on."""
        view = self.views.get(device.id)
        if view is None:
            return None, False
        cap = next((c for c in view.capabilities if c.kind is kind), None)
        if cap is None:
            return None, False
        fresh = cap.status in FRESH_STATES and view.connectivity is not Connectivity.OFFLINE
        return cap.value, fresh

    def can_operate(self, device: Device, kind: CapabilityKind) -> bool:
        """Writable and allowed for the actor's role. The policy still decides every step."""
        cap = device.capability(kind)
        return cap is not None and cap.writable and role_at_least(self.actor.role, cap.min_role)

    def online(self, device: Device) -> bool:
        view = self.views.get(device.id)
        return view is not None and view.connectivity is not Connectivity.OFFLINE

    def of_type(self, kind: DeviceType, rooms: Iterable[str] | None = None) -> list[Device]:
        wanted = set(rooms) if rooms is not None else None
        return [
            d for d in self.devices if d.type is kind and (wanted is None or d.room_id in wanted)
        ]

    def room_temperature(self, room_id: str) -> float | None:
        for device in self.devices:
            if device.room_id != room_id or device.capability(CapabilityKind.TEMPERATURE) is None:
                continue
            value, fresh = self.reading(device, CapabilityKind.TEMPERATURE)
            if fresh and isinstance(value, int | float) and not isinstance(value, bool):
                return float(value)
        return None

    def occupied_rooms(self) -> set[str]:
        rooms = set()
        for device in self.devices:
            if device.capability(CapabilityKind.OCCUPANCY) is None:
                continue
            value, fresh = self.reading(device, CapabilityKind.OCCUPANCY)
            if fresh and value is True:
                rooms.add(device.room_id)
        return rooms

    def vacant_rooms(self) -> set[str]:
        rooms = set()
        for device in self.devices:
            if device.capability(CapabilityKind.OCCUPANCY) is None:
                continue
            value, fresh = self.reading(device, CapabilityKind.OCCUPANCY)
            if fresh and value is False:
                rooms.add(device.room_id)
        return rooms


@dataclass
class Recommendation:
    steps: list[ProposedStep] = field(default_factory=list)
    summary: str = ""
    details: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    room_ids: list[str] = field(default_factory=list)
    clarify_room: bool = False
    # Preferences this recommendation actually used (ADR 0017, D4). Empty when none was needed.
    applied_preferences: list[AppliedPreference] = field(default_factory=list)


class _Builder:
    def __init__(
        self,
        snap: Snapshot,
        refinements: Refinements,
        preference: AppliedPreference | None = None,
    ) -> None:
        self.snap = snap
        self.refinements = refinements
        self.preference = preference
        self.preference_used = False
        self.steps: list[ProposedStep] = []
        self.details: list[str] = []
        self._seen: set[tuple[str, CapabilityKind]] = set()
        self.skipped_unknown = 0

    def allowed(self, device: Device) -> bool:
        if device.type in self.refinements.excluded_types:
            return False
        return device.id not in self.refinements.excluded_device_ids

    def add(self, device: Device, kind: CapabilityKind, value: object, why: str) -> None:
        if not self.allowed(device) or not self.snap.can_operate(device, kind):
            return
        if not self.snap.online(device):
            self.details.append(f"Bỏ qua {device.name} vì đang mất kết nối.")
            return
        key = (device.id, kind)
        if key in self._seen:
            return
        self._seen.add(key)
        self.steps.append(
            ProposedStep(device_id=device.id, capability=kind, value=value, why=why[:200])
        )

    def turn_off_if_on(self, device: Device, why: str) -> None:
        value, fresh = self.snap.reading(device, CapabilityKind.ON_OFF)
        if not fresh:
            self.skipped_unknown += 1
        elif value is True:
            self.add(device, CapabilityKind.ON_OFF, False, why)

    def cool(self, device: Device, temperature: float, why_room: str) -> None:
        """Turn an air conditioner on at ``temperature`` (clamped to its range), in cool mode."""
        cap = device.capability(CapabilityKind.TARGET_TEMPERATURE)
        on, fresh_on = self.snap.reading(device, CapabilityKind.ON_OFF)
        setpoint, fresh_set = self.snap.reading(device, CapabilityKind.TARGET_TEMPERATURE)
        target = temperature
        if cap is not None:
            if cap.minimum is not None:
                target = max(target, cap.minimum)
            if cap.maximum is not None:
                target = min(target, cap.maximum)
        if not (fresh_on and on is True):
            self.add(device, CapabilityKind.ON_OFF, True, f"{why_room} Bật để làm mát.")
        if cap is not None and not (fresh_set and setpoint == target):
            self.add(
                device,
                CapabilityKind.TARGET_TEMPERATURE,
                target,
                f"Đặt {describe_value(CapabilityKind.TARGET_TEMPERATURE, target)}.",
            )
        mode_cap = device.capability(CapabilityKind.HVAC_MODE)
        if mode_cap is not None and "cool" in mode_cap.options:
            mode, fresh_mode = self.snap.reading(device, CapabilityKind.HVAC_MODE)
            if not (fresh_mode and mode == "cool"):
                self.add(device, CapabilityKind.HVAC_MODE, "cool", "Chuyển sang chế độ làm mát.")

    def comfort(self) -> float:
        """Comfort setpoint, by precedence (ADR 0017, D5): the temperature the request names, then
        the person's own stored preference, then the system default. A preference fills an open
        parameter only, and is recorded as used only when it actually decides the value."""
        if self.refinements.temperature is not None:
            return self.refinements.temperature
        if self.preference is not None:
            self.preference_used = True
            return self.preference.value
        return DEFAULT_COMFORT_C


def _room_note(snap: Snapshot, room_id: str) -> str:
    temperature = snap.room_temperature(room_id)
    name = snap.rooms.get(room_id, room_id)
    if temperature is None:
        return f"{name}:"
    return f"{name} đang {describe_value(CapabilityKind.TEMPERATURE, temperature)}."


def _entry_room(snap: Snapshot) -> str | None:
    lock = next((d for d in snap.devices if d.type is DeviceType.LOCK), None)
    if lock is not None:
        return lock.room_id
    return next(iter(snap.rooms), None)


def recommend(
    goal: Goal,
    snap: Snapshot,
    *,
    rooms: list[str],
    refinements: Refinements | None = None,
    preference: AppliedPreference | None = None,
) -> Recommendation:
    """Proposed steps for ``goal``. ``rooms`` are the rooms the person named (may be empty).
    ``preference`` is the person's own usable comfort preference, if any (ADR 0017)."""
    refinements = refinements or Refinements()
    builder = _Builder(snap, refinements, preference)
    result = Recommendation()

    if goal == "cool":
        acs = [d for d in snap.of_type(DeviceType.AIR_CONDITIONER) if builder.allowed(d)]
        target_rooms = list(rooms)
        if not target_rooms:
            occupied = sorted(snap.occupied_rooms() & {d.room_id for d in acs})
            if occupied:
                target_rooms = occupied
                result.details.append("Chọn phòng đang có người theo cảm biến hiện diện.")
            elif len({d.room_id for d in acs}) == 1:
                target_rooms = [acs[0].room_id]
        if not target_rooms and acs:
            ac_rooms = {d.room_id for d in acs}
            names = " hay ".join(name for r, name in snap.rooms.items() if r in ac_rooms)
            result.questions = [f"Bạn đang ở phòng nào: {names}?"]
            result.clarify_room = True
            return result
        for room in target_rooms:
            note = _room_note(snap, room)
            for device in (d for d in acs if d.room_id == room):
                builder.cool(device, builder.comfort(), note)
            for fan in snap.of_type(DeviceType.FAN, [room]):
                builder.add(fan, CapabilityKind.ON_OFF, True, f"{note} Bật quạt cho thoáng.")
        result.room_ids = target_rooms
        result.summary = "Làm mát " + ", ".join(snap.rooms.get(r, r) for r in target_rooms) + "."

    elif goal == "sleep":
        for light in snap.of_type(DeviceType.LIGHT):
            builder.turn_off_if_on(light, f"{light.name} đang bật; tắt để đi ngủ.")
        for tv in snap.of_type(DeviceType.TV):
            builder.turn_off_if_on(tv, f"{tv.name} đang bật.")
        for lock in snap.of_type(DeviceType.LOCK):
            value, fresh = snap.reading(lock, CapabilityKind.LOCK)
            if not (fresh and value == "locked"):
                builder.add(lock, CapabilityKind.LOCK, "locked", "Khóa cửa trước khi ngủ.")
        bedrooms = [r for r, name in snap.rooms.items() if "ngủ" in name.lower()]
        for device in snap.of_type(DeviceType.AIR_CONDITIONER, bedrooms or rooms or None):
            builder.cool(device, builder.comfort(), _room_note(snap, device.room_id))
        for curtain in snap.of_type(DeviceType.CURTAIN, bedrooms):
            position, fresh = snap.reading(curtain, CapabilityKind.POSITION)
            if fresh and isinstance(position, int | float) and position > 0:
                builder.add(curtain, CapabilityKind.POSITION, 0, "Kéo rèm lại.")
        for heater in snap.of_type(DeviceType.WATER_HEATER):
            builder.turn_off_if_on(heater, f"{heater.name} đang bật; tắt khi không dùng.")
        result.summary = "Chuẩn bị nhà để đi ngủ."

    elif goal == "arrival":
        entry = rooms[0] if rooms else _entry_room(snap)
        result.room_ids = [entry] if entry else []
        if entry is not None:
            for light in snap.of_type(DeviceType.LIGHT, [entry]):
                value, fresh = snap.reading(light, CapabilityKind.ON_OFF)
                if not (fresh and value is True):
                    builder.add(light, CapabilityKind.ON_OFF, True, "Bật đèn khi bạn về.")
            temperature = snap.room_temperature(entry)
            for device in snap.of_type(DeviceType.AIR_CONDITIONER, [entry]):
                reason = _room_note(snap, entry)
                if temperature is None:
                    reason = f"{reason} Chưa có số đo nhiệt độ mới, bật sẵn cho mát."
                builder.cool(device, builder.comfort(), reason)
        for extra in refinements.included_device_ids:
            device = snap.by_id(extra)
            if device is None:
                continue
            if device.type is DeviceType.AIR_CONDITIONER:
                builder.cool(device, builder.comfort(), _room_note(snap, device.room_id))
            elif device.capability(CapabilityKind.ON_OFF) is not None:
                builder.add(device, CapabilityKind.ON_OFF, True, "Theo yêu cầu bổ sung.")
        if snap.of_type(DeviceType.LOCK):
            builder.details.append("Trợ lý không đề xuất mở khóa cửa từ xa.")
        result.summary = "Chuẩn bị nhà khi bạn về."

    elif goal == "save_energy":
        occupied = snap.occupied_rooms()
        for light in snap.of_type(DeviceType.LIGHT):
            if light.room_id in occupied:
                value, fresh = snap.reading(light, CapabilityKind.ON_OFF)
                if fresh and value is True:
                    builder.details.append(f"Giữ {light.name} vì phòng đang có người.")
                continue
            builder.turn_off_if_on(light, f"{light.name} đang bật.")
        for tv in snap.of_type(DeviceType.TV):
            builder.turn_off_if_on(tv, f"{tv.name} đang bật.")
        for heater in snap.of_type(DeviceType.WATER_HEATER):
            builder.turn_off_if_on(heater, f"{heater.name} đang bật, tiêu thụ điện lớn.")
        for device in snap.of_type(DeviceType.AIR_CONDITIONER):
            on, fresh_on = snap.reading(device, CapabilityKind.ON_OFF)
            setpoint, fresh_set = snap.reading(device, CapabilityKind.TARGET_TEMPERATURE)
            if (
                fresh_on
                and on is True
                and fresh_set
                and isinstance(setpoint, int | float)
                and setpoint < DEFAULT_COMFORT_C
            ):
                builder.add(
                    device,
                    CapabilityKind.TARGET_TEMPERATURE,
                    DEFAULT_COMFORT_C,
                    f"Đang đặt {describe_value(CapabilityKind.TARGET_TEMPERATURE, setpoint)}; "
                    f"đặt {DEFAULT_COMFORT_C:g}°C để máy chạy nhẹ hơn.",
                )
        result.summary = "Gợi ý tiết kiệm điện từ các thiết bị đang bật."

    result.steps = builder.steps
    result.details.extend(builder.details)
    if builder.preference_used and preference is not None:
        result.applied_preferences = [preference]
        result.details.append(explanation(preference))
    if builder.skipped_unknown:
        result.details.append(
            f"{builder.skipped_unknown} thiết bị chưa có trạng thái mới nên không được đưa vào."
        )
    return result
