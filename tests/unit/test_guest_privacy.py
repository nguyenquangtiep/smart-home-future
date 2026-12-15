"""M-04 guest data minimization, deterministic and without network.

A guest sees devices, rooms, placement and connectivity, but never a door-lock or occupancy reading,
nor an alert or an event timing that reveals one. Owners and members keep the full view. Guests
still receive the public realtime stream (device states, safety alerts without command context).
"""

import json
from datetime import UTC, datetime
from uuid import UUID

from smarthome.control.events import CapturedEvent
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.domain.state import CapabilityView as DomainCapabilityView
from smarthome.domain.state import Connectivity, DisplayStatus, Source, guest_view, view_for_role
from smarthome.domain.state import DeviceView as DomainDeviceView
from smarthome.realtime.alerts import make_alert
from smarthome.realtime.contracts import (
    CapabilityView,
    DeviceData,
    DeviceView,
    Placement,
    guest_device_view,
    has_private_reading,
)
from smarthome.realtime.hub import EventHub, private_device_ids
from smarthome.realtime.limits import RealtimeLimits

T0 = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
HOME = "home-a"
LOCK = "dev-front-lock"
MOTION = "dev-living-motion"
LIGHT = "dev-living-light"


def cap(kind: K, value, status: DisplayStatus = DisplayStatus.CONFIRMED) -> CapabilityView:
    return CapabilityView(
        kind=kind,
        status=status,
        value=value,
        source=Source.SIMULATED,
        observed_at=T0,
        pending_value=None,
        pending_command_id=None,
    )


def device(device_id: str, caps: tuple[CapabilityView, ...], type_: str) -> DeviceView:
    return DeviceView(
        id=device_id,
        name=f"name of {device_id}",
        type=type_,
        room_id="room-living",
        manufacturer="Simulator",
        model="sim",
        gateway="simulator",
        placement=Placement(room_id="room-living", position=(1.0, 1.0, 0.8), rotation_y_deg=0.0),
        connectivity=Connectivity.ONLINE,
        last_seen=T0,
        capabilities=caps,
    )


def lock_view(value: str) -> DeviceView:
    return device(LOCK, (cap(K.LOCK, value),), "lock")


def motion_view(present: bool) -> DeviceView:
    return device(MOTION, (cap(K.OCCUPANCY, present),), "sensor")


def light_view(on: bool) -> DeviceView:
    return device(LIGHT, (cap(K.ON_OFF, on), cap(K.BRIGHTNESS, 80)), "light")


class FakeSource:
    """Synchronous stand-in for ControlService runtime state (the ProjectionSource protocol)."""

    def __init__(self) -> None:
        self.views = {
            HOME: {v.id: v for v in (lock_view("locked"), motion_view(True), light_view(False))}
        }
        self.generation = 0

    def now(self):
        return T0

    def home_ids(self):
        return list(self.views)

    def config_version(self, home_id):
        return 1

    def device_ids(self, home_id):
        return frozenset(self.views[home_id])

    def device_views(self, home_id):
        return list(self.views[home_id].values())

    def active_commands(self, home_id):
        return []

    def active_command_count(self, home_id):
        return 0

    def capture_generation(self, home_id):
        return self.generation

    def active_alerts(self, home_id):
        return []


def ready_hub() -> tuple[EventHub, FakeSource]:
    source = FakeSource()
    ids = iter(UUID(int=i) for i in range(1, 10_000))
    hub = EventHub(RealtimeLimits(), stream_ids=lambda: next(ids))
    hub.bind(source)
    assert hub.rebuild(HOME, hydrated=True)
    return hub, source


def emit(hub: EventHub, source: FakeSource, view: DeviceView) -> None:
    """Change the runtime and capture the change, as ControlService does on a device report."""
    source.views[HOME][view.id] = view
    hub.capture(
        CapturedEvent(home_id=HOME, type="device.view", emitted_at=T0, data=DeviceData(device=view))
    )


def drain(sub) -> list[dict]:
    frames = []
    while (frame := sub.begin_delivery()) is not None:
        frames.append(json.loads(frame))
        sub.complete_delivery()
    return frames


def kinds(view) -> list[str]:
    return [c.kind for c in view.capabilities]


# ---- one shared rule: domain and realtime representations ------------------------------------


def test_domain_guest_view_removes_only_the_private_readings_and_their_timing() -> None:
    full = DomainDeviceView(
        id=LOCK,
        name="Khóa cửa chính",
        type="lock",
        room_id="room-living",
        manufacturer="Simulator",
        model="sim",
        gateway="simulator",
        placement=None,
        connectivity=Connectivity.ONLINE,
        last_seen=T0,
        capabilities=[
            DomainCapabilityView(
                kind=K.LOCK,
                status=DisplayStatus.CONFIRMED,
                value="locked",
                source=Source.SIMULATED,
                observed_at=T0,
            )
        ],
    )
    guest = guest_view(full)
    assert guest.capabilities == []  # no "unknown" placeholder left behind
    assert guest.last_seen is None  # the report time moves with the private reading
    assert (guest.id, guest.name, guest.room_id, guest.connectivity) == (
        full.id,
        full.name,
        full.room_id,
        full.connectivity,
    )
    assert full.capabilities[0].value == "locked"  # the original is not changed
    assert view_for_role(Role.GUEST, full) == guest
    assert view_for_role(Role.MEMBER, full) is full
    assert view_for_role(Role.OWNER, full) is full


def test_realtime_guest_view_matches_the_domain_rule_and_keeps_public_readings() -> None:
    climate = device(
        "dev-living-climate",
        (cap(K.TEMPERATURE, 30.5), cap(K.HUMIDITY, 70)),
        "sensor",
    )
    assert guest_device_view(climate) is climate  # nothing private: returned unchanged
    assert not has_private_reading(climate)
    lock = lock_view("locked")
    assert has_private_reading(lock)
    stripped = guest_device_view(lock)
    assert (
        kinds(stripped) == []
        and stripped.last_seen is None
        and stripped.placement == lock.placement
    )
    assert private_device_ids([lock, motion_view(True), climate]) == frozenset({LOCK, MOTION})


# ---- snapshot ---------------------------------------------------------------------------------


def test_guest_snapshot_hides_lock_and_occupancy_but_keeps_device_identity_and_geometry() -> None:
    hub, _ = ready_hub()
    guest = hub.attach(HOME, "guest-session", restricted=True).snapshot.data
    member = hub.attach(HOME, "member-session").snapshot.data
    by_id = {d.id: d for d in guest.devices}
    full = {d.id: d for d in member.devices}
    assert set(by_id) == set(full) == {LOCK, MOTION, LIGHT}
    assert by_id[LOCK].capabilities == () and by_id[MOTION].capabilities == ()
    assert by_id[LOCK].placement == full[LOCK].placement  # geometry stays for the floor plan
    assert (
        by_id[LOCK].name == full[LOCK].name and by_id[LOCK].connectivity == full[LOCK].connectivity
    )
    assert by_id[LIGHT] == full[LIGHT]  # a device with no private reading is unchanged
    assert [c.kind for c in full[LOCK].capabilities] == [K.LOCK]  # members still see the lock


def test_guest_snapshot_omits_private_alerts_and_command_alerts_but_keeps_public_ones() -> None:
    hub, _ = ready_hub()
    hub.publish_alert(HOME, make_alert("STATE_UNVERIFIABLE", T0, (LOCK,), device_id=LOCK))
    hub.publish_alert(HOME, make_alert("GATEWAY_OFFLINE", T0, ("gw",)))
    guest_alerts = {a.code for a in hub.attach(HOME, "g", restricted=True).snapshot.data.alerts}
    member_alerts = {a.code for a in hub.attach(HOME, "m").snapshot.data.alerts}
    assert guest_alerts == {"GATEWAY_OFFLINE"}  # the lock's reliability state is private
    assert member_alerts == {"STATE_UNVERIFIABLE", "GATEWAY_OFFLINE"}


# ---- live events --------------------------------------------------------------------------


def test_private_changes_are_silent_for_guests_and_members_still_receive_them() -> None:
    hub, source = ready_hub()
    guest = hub.attach(HOME, "g", restricted=True).subscription
    member = hub.attach(HOME, "m").subscription

    emit(hub, source, lock_view("unlocked"))
    emit(hub, source, motion_view(False))
    emit(hub, source, light_view(True))

    member_frames = drain(member)
    assert [f["data"]["device"]["id"] for f in member_frames] == [LOCK, MOTION, LIGHT]
    assert member_frames[0]["data"]["device"]["capabilities"][0]["value"] == "unlocked"

    guest_frames = drain(guest)
    # Only the light changed in a guest-visible way: one event, and the guest sequence has no gap.
    assert [f["data"]["device"]["id"] for f in guest_frames] == [LIGHT]
    assert [f["seq"] for f in guest_frames] == [1]
    for frame in guest_frames:
        assert all(
            c["kind"] not in {"lock", "occupancy"} for c in frame["data"]["device"]["capabilities"]
        )


def test_refresh_path_is_silent_for_guests_too() -> None:
    hub, source = ready_hub()
    guest = hub.attach(HOME, "g", restricted=True).subscription
    member = hub.attach(HOME, "m").subscription
    source.views[HOME][LOCK] = lock_view(
        "unlocked"
    )  # changed without a capture: freshness/refresh path
    assert hub.refresh(HOME) == 1
    assert [f["data"]["device"]["id"] for f in drain(member)] == [LOCK]
    assert drain(guest) == []


def test_private_alert_is_not_delivered_to_guests_but_is_to_members() -> None:
    hub, _ = ready_hub()
    guest = hub.attach(HOME, "g", restricted=True).subscription
    member = hub.attach(HOME, "m").subscription
    hub.publish_alert(HOME, make_alert("STATE_UNVERIFIABLE", T0, (LOCK,), device_id=LOCK))
    assert drain(guest) == []
    alerts = drain(member)
    assert [f["type"] for f in alerts] == ["safety.alert"]
    assert alerts[0]["data"]["alert"]["device_id"] == LOCK


def test_guest_stream_still_carries_public_device_states_and_safety_alerts() -> None:
    hub, source = ready_hub()
    guest = hub.attach(HOME, "g", restricted=True).subscription
    emit(hub, source, light_view(True))
    hub.publish_alert(HOME, make_alert("GATEWAY_OFFLINE", T0, ("gw",)))
    frames = drain(guest)
    assert [f["type"] for f in frames] == ["device.view", "safety.alert"]
    assert [f["seq"] for f in frames] == [1, 2]
