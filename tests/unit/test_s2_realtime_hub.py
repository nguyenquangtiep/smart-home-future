"""S2-02 Event Hub and projection: deterministic, no network, no task per event."""

import asyncio
import json
import threading
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from smarthome.control.commands import CommandStatus
from smarthome.control.events import CapturedEvent
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.state import Connectivity, DisplayStatus, Source
from smarthome.realtime.alerts import ALERT_LIMIT_ID, AlertBook, make_alert
from smarthome.realtime.contracts import (
    AlertData,
    CapabilityView,
    CommandData,
    CommandEvent,
    CommandSummary,
    DeviceData,
    DeviceEvent,
    DeviceView,
)
from smarthome.realtime.hub import EventHub, EventTooLargeError, HomeState
from smarthome.realtime.limits import (
    CLOSE_CODES,
    MAX_SEQ,
    AdmissionError,
    CloseReason,
    ProjectionIntegrityError,
    RealtimeLimits,
    SubscriptionClosedError,
)

T0 = datetime(2026, 12, 4, tzinfo=UTC)


def view(device_id, *, value=True, status=DisplayStatus.CONFIRMED, conn=Connectivity.ONLINE,
         quality_reason=None, name="Đèn"):  # fmt: skip
    return DeviceView(
        id=device_id,
        name=name,
        type="light",
        room_id="living",
        manufacturer="Demo",
        model="A",
        gateway="gw",
        placement=None,
        connectivity=conn,
        last_seen=T0,
        capabilities=(
            CapabilityView(
                kind=K.ON_OFF,
                status=status,
                value=value,
                source=Source.SIMULATED,
                observed_at=T0,
                pending_value=None,
                pending_command_id=None,
                quality_reason=quality_reason,
            ),
        ),
    )


def command(command_id, device_id, status=CommandStatus.REQUESTED):
    return CommandSummary(
        id=command_id,
        device_id=device_id,
        capability=K.ON_OFF,
        value=True,
        status=status,
        created_at=T0,
        updated_at=T0,
        reasons=(),
        verification=None,
        verified_value=None,
        confirmation_expires_at=None,
    )


class FakeSource:
    def __init__(self, homes=None):
        self.t = T0
        homes = homes or {"home-a": ["a1", "a2"], "home-b": ["b1"]}
        self.views = {h: {d: view(d) for d in devs} for h, devs in homes.items()}
        self.commands = {h: [] for h in homes}
        self.generation = {h: 0 for h in homes}
        self.fail_views = False

    def now(self):
        return self.t

    def home_ids(self):
        return list(self.views)

    def config_version(self, home_id):
        return 3

    def device_ids(self, home_id):
        return frozenset(self.views[home_id])

    def device_views(self, home_id):
        if self.fail_views:
            raise ValueError("cannot represent view")
        return list(self.views[home_id].values())

    def active_commands(self, home_id):
        self.command_reads = getattr(self, "command_reads", 0) + 1
        return list(self.commands[home_id])

    def active_command_count(self, home_id):
        return len(self.commands[home_id])

    def capture_generation(self, home_id):
        return self.generation[home_id]

    def active_alerts(self, home_id):
        return []


def ready_hub(limits=None, source=None):
    source = source or FakeSource()
    ids = iter(UUID(int=i) for i in range(1, 10_000))
    hub = EventHub(limits, stream_ids=lambda: next(ids))
    hub.bind(source)
    for home_id in source.home_ids():
        assert hub.rebuild(home_id, hydrated=True)
    return hub, source


def dev_event(home_id, v, at=T0):
    return CapturedEvent(
        home_id=home_id, type="device.view", emitted_at=at, data=DeviceData(device=v)
    )


def emit(hub, source, home_id, v, at=T0):
    """Mutate the fake runtime and capture it, as ControlService does."""
    source.views[home_id][v.id] = v
    hub.capture(dev_event(home_id, v, at))


def cmd_event(home_id, c, at=T0):
    return CapturedEvent(
        home_id=home_id, type="command.updated", emitted_at=at, data=CommandData(command=c)
    )


def drain(sub):
    frames = []
    while (frame := sub.begin_delivery()) is not None:
        frames.append(json.loads(frame))
        sub.complete_delivery()
    return frames


def frame_size(event):
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "probe").subscription
    hub.capture(event)
    frame = sub.begin_delivery()
    return len(frame)


# ---- isolation and ownership ------------------------------------------------------------


def test_projection_isolation_between_homes():
    hub, _ = ready_hub()
    a = hub.attach("home-a", "s1")
    b = hub.attach("home-b", "s2")
    hub.capture(dev_event("home-a", view("a1", value=False)))
    assert [f["data"]["device"]["id"] for f in drain(a.subscription)] == ["a1"]
    assert drain(b.subscription) == []
    assert {d.id for d in a.snapshot.data.devices} == {"a1", "a2"}
    assert {d.id for d in b.snapshot.data.devices} == {"b1"}
    assert hub.attach("home-b", "s3").snapshot.seq == 0  # home B cursor untouched


def test_foreign_device_or_command_is_rejected_and_resets_only_that_home():
    hub, _ = ready_hub()
    a = hub.attach("home-a", "s1").subscription
    b = hub.attach("home-b", "s2").subscription
    with pytest.raises(ProjectionIntegrityError):
        hub.capture(dev_event("home-a", view("b1")))  # device of home B injected into A
    assert a.closed is CloseReason.STREAM_RESET
    assert b.closed is None
    hub.check("home-a")
    hub.capture(cmd_event("home-b", command("c1", "b1")))
    with pytest.raises(ProjectionIntegrityError):
        hub.capture(cmd_event("home-a", command("c1", "a1")))  # same command id in two homes
    hub.capture(cmd_event("home-a", command("c2", "b1")))  # invalid home: dropped until rebuilt
    hub.check("home-a")
    with pytest.raises(ProjectionIntegrityError):
        hub.capture(cmd_event("home-a", command("c2", "b1")))
    with pytest.raises(ProjectionIntegrityError):
        hub.capture(CapturedEvent(home_id="other", type="device.view", emitted_at=T0,
                                  data=DeviceData(device=view("a1"))))  # fmt: skip


def test_alert_ownership_is_validated():
    hub, _ = ready_hub()
    foreign = make_alert("COMMAND_UNVERIFIED", T0, ("x",), device_id="a1", command_id="b-cmd")
    with pytest.raises(ProjectionIntegrityError):
        hub.publish_alert("home-a", foreign)
    hub.check("home-a")
    with pytest.raises(ProjectionIntegrityError):
        hub.publish_alert("home-a", make_alert("GATEWAY_OFFLINE", T0, ("gw",), device_id="b1"))


# ---- snapshot, attach and ordering ------------------------------------------------------


def test_attach_is_atomic_events_before_in_snapshot_after_in_queue():
    hub, source = ready_hub()
    early = hub.attach("home-a", "early").subscription
    emit(hub, source, "home-a", view("a1", value=False))  # before attach: seq 1
    source.commands["home-a"] = [command("c1", "a1")]
    hub.capture(cmd_event("home-a", command("c1", "a1")))  # seq 2
    late = hub.attach("home-a", "late")
    assert late.snapshot.seq == 2 and late.subscription.snapshot_seq == 2
    assert {d.id: d.capabilities[0].value for d in late.snapshot.data.devices}["a1"] is False
    assert [c.id for c in late.snapshot.data.active_commands] == ["c1"]
    # Event arriving while the transport is still sending the snapshot is queued after it.
    hub.capture(cmd_event("home-a", command("c1", "a1", CommandStatus.DISPATCHING)))
    assert [f["seq"] for f in drain(late.subscription)] == [3]
    assert [f["seq"] for f in drain(early)] == [1, 2, 3]
    assert json.loads(late.frame)["type"] == "snapshot"


def test_reentrant_calls_from_a_source_or_sink_are_refused():
    source = FakeSource()
    hub, _ = ready_hub(source=source)
    original = source.device_views

    def reentrant(home_id):
        hub.capture(dev_event("home-a", view("a1", value=False)))
        return original(home_id)

    source.device_views = reentrant
    with pytest.raises(AdmissionError) as err:
        hub.attach("home-a", "s")  # refresh failed closed; nothing registered
    assert err.value.reason == "PROJECTION_UNAVAILABLE" and hub.connection_count == 0


def test_strict_sequence_shared_immutable_bytes_and_schema():
    hub, source = ready_hub()
    one = hub.attach("home-a", "s1").subscription
    two = hub.attach("home-a", "s2").subscription
    for i in range(10):
        hub.capture(dev_event("home-a", view("a1", value=bool(i % 2), name=f"n{i}")))
    frames_one = []
    frames_two = []
    for _ in range(10):
        frames_one.append(one.begin_delivery())
        frames_two.append(two.begin_delivery())
        one.complete_delivery()
        two.complete_delivery()
    assert all(x is y for x, y in zip(frames_one, frames_two, strict=True))  # shared bytes
    assert all(isinstance(f, bytes) for f in frames_one)
    seqs = [DeviceEvent.model_validate_json(f).seq for f in frames_one]
    assert seqs == list(range(1, 11))
    # Changing runtime data afterwards cannot alter a queued or delivered payload.
    source.views["home-a"]["a1"] = view("a1", value=False, name="changed")
    assert json.loads(frames_one[-1])["data"]["device"]["name"] == "n9"


def test_identical_update_publishes_nothing():
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "s").subscription
    hub.capture(dev_event("home-a", view("a1")))  # same as projection
    assert sub.queued_events == 0 and hub.status("home-a").seq == 0


def test_terminal_command_leaves_projection_but_update_is_delivered():
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "s").subscription
    hub.capture(cmd_event("home-a", command("c1", "a1")))
    hub.capture(cmd_event("home-a", command("c1", "a1", CommandStatus.SUCCEEDED)))
    frames = drain(sub)
    assert [f["data"]["command"]["status"] for f in frames] == ["requested", "succeeded"]
    assert hub.attach("home-a", "s2").snapshot.data.active_commands == ()
    # A terminal update for a command never seen (e.g. reconcile) is delivered, not stored.
    hub.capture(cmd_event("home-a", command("old", "a1", CommandStatus.INTERRUPTED)))
    assert [f["type"] for f in drain(sub)] == ["command.updated", "safety.alert"]
    assert hub.attach("home-a", "s3").snapshot.data.active_commands == ()


def test_awaiting_confirmation_is_an_active_command():
    hub, _ = ready_hub()
    hub.capture(cmd_event("home-a", command("c1", "a1", CommandStatus.AWAITING_CONFIRMATION)))
    snap = hub.attach("home-a", "s").snapshot
    assert [c.status for c in snap.data.active_commands] == [CommandStatus.AWAITING_CONFIRMATION]


def test_stale_view_is_published_to_existing_subscribers_before_new_snapshot():
    hub, source = ready_hub()
    old = hub.attach("home-a", "old").subscription
    source.views["home-a"]["a1"] = view("a1", status=DisplayStatus.STALE)  # time passed
    new = hub.attach("home-a", "new")
    frames = drain(old)
    assert [(f["seq"], f["data"]["device"]["capabilities"][0]["status"]) for f in frames] == [
        (1, "stale")
    ]
    assert new.snapshot.seq == 1
    assert new.snapshot.data.devices[0].capabilities[0].status is DisplayStatus.STALE
    assert hub.refresh("home-a") == 0  # unchanged label: no new event


async def _wait_wakes(sub, hub):
    waiter = asyncio.ensure_future(sub.wait())
    await asyncio.sleep(0)
    assert not waiter.done()
    hub.capture(dev_event("home-a", view("a1", value=False)))
    await asyncio.wait_for(waiter, 1)


def test_wait_returns_when_a_frame_is_queued():
    async def body():
        hub, _ = ready_hub()
        sub = hub.attach("home-a", "s").subscription
        await _wait_wakes(sub, hub)

    asyncio.run(body())


# ---- bounded queues ---------------------------------------------------------------------


def test_count_overflow_closes_only_the_slow_subscriber():
    hub, _ = ready_hub(RealtimeLimits(queue_events=3))
    slow = hub.attach("home-a", "slow").subscription
    healthy = hub.attach("home-a", "healthy").subscription
    received = []
    for i in range(6):
        hub.capture(dev_event("home-a", view("a1", value=bool(i % 2), name=f"n{i}")))
        received.extend(f["seq"] for f in drain(healthy))
    assert received == [1, 2, 3, 4, 5, 6]
    assert slow.closed is CloseReason.RESYNC_REQUIRED
    assert CLOSE_CODES[CloseReason.RESYNC_REQUIRED] == 1013
    assert slow.queued_events == 0 and slow.queued_bytes == 0  # discarded, not delivered
    with pytest.raises(SubscriptionClosedError) as err:
        slow.begin_delivery()
    assert err.value.reason is CloseReason.RESYNC_REQUIRED
    assert hub.status("home-a").subscribers == 1  # removed from routing immediately
    assert hub.connection_count == 2  # quota held until the transport releases
    slow.release()
    slow.release()
    assert hub.connection_count == 1


def test_byte_overflow_happens_before_count_overflow():
    size = frame_size(dev_event("home-a", view("a1", value=False)))
    limits = RealtimeLimits(queue_events=128, queue_bytes=size * 2 + 10, event_max_bytes=size + 5)
    hub, _ = ready_hub(limits)
    sub = hub.attach("home-a", "s").subscription
    hub.capture(dev_event("home-a", view("a1", value=False)))
    hub.capture(dev_event("home-a", view("a1", value=True)))
    assert sub.closed is None and sub.queued_bytes <= limits.queue_bytes
    hub.capture(dev_event("home-a", view("a1", value=False)))
    assert sub.closed is CloseReason.RESYNC_REQUIRED


def test_in_flight_frame_stays_accounted_until_delivery_completes():
    hub, _ = ready_hub(RealtimeLimits(queue_events=2))
    sub = hub.attach("home-a", "s").subscription
    hub.capture(dev_event("home-a", view("a1", value=False)))
    hub.capture(dev_event("home-a", view("a1", value=True)))
    sub.begin_delivery()  # being written to the socket
    assert sub.queued_events == 2
    with pytest.raises(RuntimeError):
        sub.begin_delivery()  # single sender: finish the previous frame first
    sub.complete_delivery()
    assert sub.queued_events == 1
    hub.capture(dev_event("home-a", view("a1", value=False)))
    sub.begin_delivery()
    hub.capture(dev_event("home-a", view("a1", value=True)))  # in-flight + 1 + 1 > 2
    assert sub.closed is CloseReason.RESYNC_REQUIRED
    sub.complete_delivery()  # late completion after invalidation is harmless
    assert sub.queued_bytes == 0


def test_event_and_snapshot_byte_limits():
    size = frame_size(dev_event("home-a", view("a1", value=False)))
    hub, _ = ready_hub(RealtimeLimits(event_max_bytes=size - 1, queue_bytes=size * 4))
    sub = hub.attach("home-a", "s").subscription
    with pytest.raises(EventTooLargeError):
        hub.capture(dev_event("home-a", view("a1", value=False)))
    assert sub.closed is CloseReason.STREAM_RESET  # cannot skip it: stream reset
    hub2, _ = ready_hub(RealtimeLimits(snapshot_max_bytes=65_536, event_max_bytes=1000))
    big = FakeSource({"home-a": [f"d{i:03}" for i in range(200)]})
    hub3, _ = ready_hub(RealtimeLimits(snapshot_max_bytes=65_536, event_max_bytes=1000), big)
    with pytest.raises(AdmissionError) as err:
        hub3.attach("home-a", "s")
    assert err.value.reason == "SNAPSHOT_LIMIT" and hub3.connection_count == 0
    assert hub2.attach("home-a", "s").frame  # small home still fits


def test_snapshot_count_limit_refuses_attach_without_truncation():
    # F5: the count limit is enforced when the projection is built, before any snapshot.
    source = FakeSource({"home-a": ["a1"]})
    hub, _ = ready_hub(source=source)
    source.commands["home-a"] = [command(f"c{i}", "a1") for i in range(501)]
    assert not hub.rebuild("home-a")
    assert hub.status("home-a").reason == "PROJECTION_CAPACITY"
    with pytest.raises(AdmissionError) as err:
        hub.attach("home-a", "s")
    assert err.value.reason == "PROJECTION_UNAVAILABLE"


def test_global_home_and_session_quotas_and_idempotent_release():
    limits = RealtimeLimits(max_connections=3, max_connections_per_home=2,
                            max_connections_per_session=1)  # fmt: skip
    hub, _ = ready_hub(limits)
    a1 = hub.attach("home-a", "s1").subscription
    with pytest.raises(AdmissionError) as err:
        hub.attach("home-b", "s1")
    assert err.value.reason == "SESSION_LIMIT"
    hub.attach("home-a", "s2")
    with pytest.raises(AdmissionError) as err:
        hub.attach("home-a", "s3")
    assert err.value.reason == "HOME_LIMIT"
    hub.attach("home-b", "s4")
    with pytest.raises(AdmissionError) as err:
        hub.attach("home-b", "s5")
    assert err.value.reason == "GLOBAL_LIMIT"
    a1.release()
    a1.release()
    assert hub.connection_count == 2
    assert hub.attach("home-a", "s1").subscription.closed is None  # quota really returned


def test_limits_are_validated():
    for bad in (
        dict(max_connections=0),
        dict(queue_events=True),
        dict(max_connections_per_session=40),
        dict(queue_bytes=100),
        dict(snapshot_max_bytes=1000),
    ):
        with pytest.raises(ValueError):
            RealtimeLimits(**bad)
    assert RealtimeLimits() == RealtimeLimits(64, 32, 4, 128, 262_144, 65_536, 1_048_576)


# ---- capture generation and stream reset ------------------------------------------------


def test_capture_generation_change_resets_stream_and_requires_fresh_snapshot():
    hub, source = ready_hub()
    sub = hub.attach("home-a", "s")
    other = hub.attach("home-b", "t").subscription
    hub.capture(dev_event("home-a", view("a1", value=False)))
    source.generation["home-a"] += 1  # ControlService lost a capture for home A
    source.views["home-a"]["a2"] = view("a2", value=False)  # mutation that was not captured
    with pytest.raises(SubscriptionClosedError) as err:
        sub.subscription.begin_delivery()  # queued seq 1 is discarded, never delivered
    assert err.value.reason is CloseReason.STREAM_RESET
    assert CLOSE_CODES[CloseReason.STREAM_RESET] == 1012
    assert sub.subscription.queued_events == 0
    fresh = hub.attach("home-a", "s2")
    assert fresh.snapshot.stream_id != sub.snapshot.stream_id and fresh.snapshot.seq == 0
    values = {d.id: d.capabilities[0].value for d in fresh.snapshot.data.devices}
    assert values == {"a1": True, "a2": False}  # rebuilt from runtime state
    assert other.closed is None  # home B unaffected


def test_generation_change_is_detected_on_capture_before_publishing():
    hub, source = ready_hub()
    sub = hub.attach("home-a", "s").subscription
    source.generation["home-a"] += 1
    hub.capture(dev_event("home-a", view("a1", value=False)))  # dropped, not delivered
    assert sub.closed is CloseReason.STREAM_RESET
    assert hub.status("home-a").state is HomeState.INVALID
    assert hub.check("home-a") and hub.status("home-a").seq == 0


def test_rebuild_failure_fails_closed_until_runtime_can_be_read():
    hub, source = ready_hub()
    source.generation["home-a"] += 1
    source.fail_views = True
    with pytest.raises(AdmissionError) as err:
        hub.attach("home-a", "s")
    assert err.value.reason == "PROJECTION_UNAVAILABLE"
    assert hub.status("home-a").reason == "REBUILD_FAILED"
    assert not hub.check("home-a")  # scheduler retry while runtime still unreadable
    source.fail_views = False
    assert hub.check("home-a")  # scheduler retry succeeds without a new attach
    assert hub.attach("home-a", "s").snapshot.seq == 0


def test_unhydrated_home_drops_captures_and_refuses_attach():
    source = FakeSource()
    hub = EventHub()
    hub.bind(source)
    hub.capture(dev_event("home-a", view("a1", value=False)))
    with pytest.raises(AdmissionError) as err:
        hub.attach("home-a", "s")
    assert err.value.reason == "PROJECTION_UNAVAILABLE"
    assert not hub.rebuild("home-a")  # needs hydration from the preload step
    assert hub.rebuild("home-a", hydrated=True)


def test_sequence_exhaustion_resets_the_stream():
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "s")
    hub._homes["home-a"].projection.seq = MAX_SEQ
    with pytest.raises(OverflowError):
        hub.capture(dev_event("home-a", view("a1", value=False)))
    assert sub.subscription.closed is CloseReason.STREAM_RESET
    assert hub.attach("home-a", "s2").snapshot.stream_id != sub.snapshot.stream_id


def test_coalesced_rebuild_runs_without_task_per_event():
    async def body():
        hub, source = ready_hub()
        sub = hub.attach("home-a", "s").subscription
        before = len(asyncio.all_tasks())
        for i in range(200):
            hub.capture(dev_event("home-a", view("a1", value=bool(i % 2), name=f"n{i}")))
            sub.begin_delivery()
            sub.complete_delivery()
        assert len(asyncio.all_tasks()) == before
        source.generation["home-a"] += 1
        for _ in range(5):
            hub.capture(dev_event("home-a", view("a1", value=False)))
        assert len(asyncio.all_tasks()) == before
        await asyncio.sleep(0)  # one call_soon callback rebuilt the home
        assert hub.status("home-a").state is HomeState.READY

    asyncio.run(body())


# ---- lifecycle --------------------------------------------------------------------------


def test_shutdown_closes_subscribers_and_refuses_new_ones():
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "s").subscription
    hub.close()
    assert sub.closed is CloseReason.SHUTDOWN and CLOSE_CODES[CloseReason.SHUTDOWN] == 1001
    with pytest.raises(AdmissionError) as err:
        hub.attach("home-a", "s2")
    assert err.value.reason == "SHUTDOWN"
    sub.release()
    assert hub.connection_count == 0


def test_hub_is_owned_by_one_thread():
    hub, _ = ready_hub()
    errors = []

    def other():
        try:
            hub.capture(dev_event("home-a", view("a1", value=False)))
        except RuntimeError as exc:
            errors.append(str(exc))

    thread = threading.Thread(target=other)
    thread.start()
    thread.join()
    assert errors and "owning" in errors[0]


# ---- alerts -----------------------------------------------------------------------------


def test_device_alerts_are_deduplicated_and_resolved():
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "s").subscription
    offline = view("a1", conn=Connectivity.OFFLINE, status=DisplayStatus.OFFLINE)
    hub.capture(dev_event("home-a", offline))
    hub.capture(dev_event("home-a", offline.model_copy(update={"name": "renamed"})))
    hub.capture(dev_event("home-a", view("a1")))
    alerts = [f["data"]["alert"] for f in drain(sub) if f["type"] == "safety.alert"]
    assert [(a["id"], a["code"], a["state"]) for a in alerts] == [
        ("device-unavailable-a1", "DEVICE_UNAVAILABLE", "active"),
        ("device-unavailable-a1", "DEVICE_UNAVAILABLE", "resolved"),
    ]
    assert hub.attach("home-a", "s2").snapshot.data.alerts == ()


def test_unverified_command_alert_lifecycle():
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "s").subscription
    hub.capture(cmd_event("home-a", command("c1", "a1", CommandStatus.TIMED_OUT)))
    hub.capture(cmd_event("home-a", command("c2", "a1", CommandStatus.TIMED_OUT)))  # dedup
    snap = hub.attach("home-a", "s2").snapshot
    assert [(a.code, a.command_id) for a in snap.data.alerts] == [("COMMAND_UNVERIFIED", "c1")]
    hub.capture(cmd_event("home-a", command("c3", "a1", CommandStatus.SUCCEEDED)))
    states = [f["data"]["alert"]["state"] for f in drain(sub) if f["type"] == "safety.alert"]
    assert states == ["active", "resolved"]


def test_alert_capacity_and_alert_limit():
    book = AlertBook(capacity=2)
    out = []
    for i in range(4):
        out += book.apply(make_alert("DEVICE_UNAVAILABLE", T0, (f"d{i}",), device_id=f"d{i}"))
    assert [a.id for a in out] == ["device-unavailable-d0", "device-unavailable-d1", ALERT_LIMIT_ID]
    assert len(book.active()) == 3  # capacity + one aggregate
    assert book.apply(make_alert("DEVICE_UNAVAILABLE", T0, ("d3",), active=False)) == []
    with pytest.raises(ValueError):
        book.apply(make_alert("ALERT_LIMIT", T0, ()))
    carried = book.carry_over()
    assert carried.active() == ()  # device-derived ones are recomputed on rebuild


def test_snapshot_never_exceeds_128_alerts():
    source = FakeSource({"home-a": [f"d{i:03}" for i in range(200)]})
    hub, _ = ready_hub(source=source)
    for i in range(200):
        emit(hub, source, "home-a", view(f"d{i:03}", conn=Connectivity.OFFLINE))
    alerts = hub.attach("home-a", "s").snapshot.data.alerts
    assert len(alerts) == 128 and alerts[-1].code == "ALERT_LIMIT"


def test_external_alerts_survive_stream_reset_but_device_alerts_are_rederived():
    # COMMAND_UNVERIFIED is not runtime-derived. GATEWAY_OFFLINE was the example here until
    # S2-05 made it runtime-derived (see the gateway alert test below).
    hub, source = ready_hub()
    hub.publish_alert("home-a", make_alert("COMMAND_UNVERIFIED", T0, ("a1", "on_off")))
    hub.capture(dev_event("home-a", view("a1", conn=Connectivity.OFFLINE)))
    source.generation["home-a"] += 1  # reset; the runtime says a1 is online
    codes = {a.code for a in hub.attach("home-a", "s").snapshot.data.alerts}
    assert codes == {"COMMAND_UNVERIFIED"}


def test_gateway_offline_alert_is_rederived_from_runtime_on_reset():
    """S2-05: a gateway that recovered while the projection was being reset does not keep a
    stale GATEWAY_OFFLINE alert; one the runtime still reports is re-derived."""
    hub, source = ready_hub()
    hub.publish_alert("home-a", make_alert("GATEWAY_OFFLINE", T0, ("gw",)))
    source.generation["home-a"] += 1  # reset; the runtime has no offline gateway
    assert hub.attach("home-a", "s").snapshot.data.alerts == ()


def test_alert_payload_is_allowlisted():
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "s").subscription
    hub.capture(dev_event("home-a", view("a1", quality_reason="UNTRUSTED_REPORT")))
    alert = [f for f in drain(sub) if f["type"] == "safety.alert"][0]["data"]["alert"]
    assert set(alert) == {"id", "code", "severity", "state", "occurred_at", "device_id",
                          "command_id"}  # fmt: skip
    assert alert["code"] == "STATE_UNVERIFIABLE"


def test_event_models_round_trip():
    hub, _ = ready_hub()
    sub = hub.attach("home-a", "s").subscription
    hub.capture(cmd_event("home-a", command("c1", "a1"), T0 + timedelta(seconds=1)))
    frame = sub.begin_delivery()
    event = CommandEvent.model_validate_json(frame)
    assert event.emitted_at == T0 + timedelta(seconds=1) and event.home_id == "home-a"
    assert isinstance(AlertData, type)


def test_guest_stream_hides_command_activity_and_numbers_its_own_events():
    """Guests see device states only. Hidden events leave no gap in their own sequence."""
    hub, source = ready_hub()
    owner = hub.attach("home-a", "owner").subscription
    guest_att = hub.attach("home-a", "guest", restricted=True)
    guest = guest_att.subscription
    body = json.loads(guest_att.frame)["data"]
    assert body["active_commands"] == []
    assert all(alert["command_id"] is None for alert in body["alerts"])

    source.commands["home-a"] = [command("c1", "a1")]
    hub.capture(cmd_event("home-a", command("c1", "a1")))  # command activity: hidden from guest
    emit(hub, source, "home-a", view("a1", value=False))  # device state: visible

    owner_seqs = [f["seq"] for f in drain(owner)]
    guest_frames = drain(guest)
    assert owner_seqs == [1, 2]
    assert [f["type"] for f in guest_frames] == ["device.view"]
    assert guest_frames[0]["seq"] == guest.snapshot_seq + 1  # contiguous, no gap
    assert all(f["type"] != "command.updated" for f in guest_frames)
    assert "c1" not in json.dumps(guest_frames)
