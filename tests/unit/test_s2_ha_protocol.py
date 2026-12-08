"""S2-06 unit tests: HA wire parsing, request registry, retry policy, raw-state ledger, settings
and connection-failure classification. No socket, no Home Assistant, synthetic data only.
The targeted findings F14-F16 are in ``test_s2_ha_findings.py``."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr
from websockets.datastructures import Headers
from websockets.exceptions import InvalidStatus
from websockets.http11 import Response

from smarthome.core.config import ConfigError, Settings
from smarthome.gateway.endpoint import EndpointPolicyError
from smarthome.gateway.ha import protocol
from smarthome.gateway.ha.client import EpochFailure, classify_connect_error
from smarthome.gateway.ha.gateway import HaStateLedger, ReconnectPolicy
from smarthome.gateway.ha.protocol import (
    AuthRejected,
    HaSnapshot,
    HaStateChange,
    ProtocolError,
    RequestError,
    RequestRegistry,
)
from smarthome.gateway.lifecycle import (
    GatewayFailure,
    GatewayState,
)

S = GatewayState
T0 = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)
SENTINEL = "sentinel-unit-token-77"


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(test())


def raw_state(entity_id: str, state: str, at: datetime, **attrs: object) -> dict[str, object]:
    stamp = at.isoformat()
    return {
        "entity_id": entity_id,
        "state": state,
        "attributes": attrs,
        "last_changed": stamp,
        "last_updated": stamp,
        "context": {"id": f"ctx-{state}", "parent_id": None, "user_id": None},
    }


# ---- frames and handshake -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b'{"type":"auth_ok"}', "BINARY_FRAME"),
        ("{not json", "MALFORMED_JSON"),
        ('[{"type":"event"}]', "BATCH_NOT_EXPECTED"),
        ('"text"', "NOT_AN_OBJECT"),
        ('{"id": 1}', "MISSING_TYPE"),
        ('{"type": 5}', "MISSING_TYPE"),
    ],
)
def test_one_json_object_per_text_frame(raw: str | bytes, code: str) -> None:
    with pytest.raises(ProtocolError) as caught:
        protocol.parse_message(raw)
    assert caught.value.code == code
    assert str(caught.value) == code  # never the frame text


def test_handshake_messages() -> None:
    assert (
        protocol.expect_auth_required({"type": "auth_required", "ha_version": "2026.10.0"})
        == "2026.10.0"
    )
    # An odd version string is not recorded (bounded, allowlisted characters only).
    assert protocol.expect_auth_required({"type": "auth_required", "ha_version": "x" * 99}) is None
    with pytest.raises(ProtocolError, match="UNEXPECTED_HANDSHAKE_MESSAGE"):
        protocol.expect_auth_required({"type": "auth_ok"})
    assert (
        protocol.expect_auth_result({"type": "auth_ok", "ha_version": "2026.10.1"}) == "2026.10.1"
    )
    with pytest.raises(AuthRejected) as rejected:
        protocol.expect_auth_result({"type": "auth_invalid", "message": f"bad token {SENTINEL}"})
    assert SENTINEL not in str(rejected.value)
    with pytest.raises(ProtocolError):
        protocol.expect_auth_result({"type": "result"})
    frame = json.loads(protocol.auth_message(SecretStr(SENTINEL)))
    assert frame == {"type": "auth", "access_token": SENTINEL}


def test_result_errors_use_allowlisted_codes_only() -> None:
    assert protocol.result_payload({"success": True, "result": [1]}) == [1]
    with pytest.raises(RequestError) as known:
        protocol.result_payload(
            {"success": False, "error": {"code": "unauthorized", "message": "x"}}
        )
    assert known.value.code == "unauthorized"
    with pytest.raises(RequestError) as unknown:
        protocol.result_payload(
            {"success": False, "error": {"code": "evil <script>", "message": "y"}}
        )
    assert unknown.value.code == "unknown_error"
    with pytest.raises(ProtocolError, match="MALFORMED_RESULT"):
        protocol.result_payload({"result": 1})


# ---- snapshot and events --------------------------------------------------------------------


def test_snapshot_is_validated_as_a_whole() -> None:
    good = [raw_state("light.a", "on", T0), raw_state("sensor.b", "1", T0)]
    snap = protocol.parse_snapshot(good, epoch=3, received_seq=9, received_at=T0, size=100)
    assert set(snap.entities) == {"light.a", "sensor.b"}
    assert snap.entities["light.a"].epoch == 3 and snap.entities["light.a"].received_seq == 9
    assert snap.entities["light.a"].context_id == "ctx-on"
    cases = [
        ({"not": "a list"}, "SNAPSHOT_INVALID"),
        ([*good, raw_state("light.a", "off", T0)], "SNAPSHOT_DUPLICATE_ENTITY"),
        ([good[0], {**good[1], "entity_id": "Sensor B"}], "INVALID_ENTITY_ID"),
        ([{**good[0], "last_updated": "2026-12-06T08:00:00"}], "INVALID_TIMESTAMP"),  # naive
        ([{**good[0], "state": 3}], "INVALID_STATE"),
        ([{**good[0], "context": {"id": "c" * 99}}], "INVALID_CONTEXT"),
    ]
    for result, code in cases:
        with pytest.raises(ProtocolError) as caught:
            protocol.parse_snapshot(result, epoch=1, received_seq=1, received_at=T0, size=1)
        assert caught.value.code == code
    with pytest.raises(ProtocolError, match="SNAPSHOT_TOO_LARGE"):
        protocol.parse_snapshot(
            good, epoch=1, received_seq=1, received_at=T0, size=1, max_entities=1
        )


def test_state_changed_event_and_tombstone() -> None:
    message = {
        "id": 1,
        "type": "event",
        "event": {
            "event_type": "state_changed",
            "data": {"entity_id": "light.a", "new_state": raw_state("light.a", "off", T0)},
            "time_fired": T0.isoformat(),
        },
    }
    change = protocol.parse_state_changed(message, epoch=2, received_seq=5, received_at=T0, size=42)
    assert change.new_state is not None and change.new_state.state == "off" and change.size == 42
    message["event"]["data"]["new_state"] = None  # type: ignore[index]
    assert (
        protocol.parse_state_changed(
            message, epoch=2, received_seq=6, received_at=T0, size=1
        ).new_state
        is None
    )
    message["event"]["event_type"] = "call_service"  # type: ignore[index]
    with pytest.raises(ProtocolError, match="UNEXPECTED_EVENT"):
        protocol.parse_state_changed(message, epoch=2, received_seq=7, received_at=T0, size=1)


# ---- request registry -----------------------------------------------------------------------


def test_registry_ids_start_at_one_increase_and_are_never_reused() -> None:
    async def body() -> None:
        registry = RequestRegistry(epoch=1)
        ids = [registry.open("result")[0] for _ in range(3)]
        assert ids == [1, 2, 3]
        registry.discard(2)
        assert registry.open("result")[0] == 4
        assert RequestRegistry(epoch=2).open("result")[0] == 1  # a new epoch starts again

    run(body)


def test_registry_routes_by_id_and_expected_type() -> None:
    async def body() -> None:
        registry = RequestRegistry(epoch=1)
        rid, result = registry.open("result")
        pid, pong = registry.open("pong")
        assert registry.route({"id": pid, "type": "pong"}, 10) is True
        assert (await pong).message["type"] == "pong"
        assert registry.route({"id": 99, "type": "result"}, 1) is False  # unknown: ignored
        assert registry.route({"id": pid, "type": "pong"}, 1) is False  # duplicate: ignored
        assert registry.ignored == 2 and not result.done()
        with pytest.raises(ProtocolError, match="REPLY_TYPE_MISMATCH"):
            registry.route({"id": rid, "type": "pong"}, 1)
        with pytest.raises(ProtocolError):
            await result
        with pytest.raises(ProtocolError, match="MISSING_ID"):
            registry.route({"type": "result"}, 1)

    run(body)


def test_registry_limit_timeout_cleanup_and_closed_epoch() -> None:
    async def body() -> None:
        registry = RequestRegistry(epoch=1)
        opened = [registry.open("result") for _ in range(64)]
        with pytest.raises(RequestError, match="REGISTRY_FULL"):
            registry.open("result")
        late_id, late = opened[0]
        registry.discard(late_id)  # the caller timed out or was cancelled
        assert late.cancelled() and registry.outstanding == 63
        assert registry.route({"id": late_id, "type": "result", "success": True}, 1) is False
        registry.open("result")  # capacity is back
        failure = EpochFailure(GatewayFailure.CONNECTION_LOST)
        registry.fail_all(failure)
        assert registry.outstanding == 0 and registry.closed
        with pytest.raises(EpochFailure):
            await opened[1][1]
        with pytest.raises(RequestError, match="EPOCH_CLOSED"):
            registry.open("result")
        # A stale reply of the closed epoch never resolves anything.
        assert registry.route({"id": 2, "type": "result"}, 1) is False

    run(body)


# ---- retry policy ---------------------------------------------------------------------------


class MaxRng:
    """Deterministic stand-in: always the upper bound of uniform(a, b)."""

    def uniform(self, a: float, b: float) -> float:
        return b


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_full_jitter_backoff_is_capped_and_saturates() -> None:
    clock = Clock()
    policy = ReconnectPolicy(rng=MaxRng(), monotonic=clock, max_per_window=99)  # type: ignore[arg-type]
    delays = []
    for _ in range(9):
        policy.record_attempt()
        clock.now += 100  # no rate cap involvement
        delays.append(policy.next_delay())
    assert delays == [1, 2, 4, 8, 16, 32, 60, 60, 60]


def test_rolling_window_allows_at_most_six_attempts_per_minute() -> None:
    clock = Clock()

    class ZeroRng:
        def uniform(self, a: float, b: float) -> float:
            return 0.0

    policy = ReconnectPolicy(rng=ZeroRng(), monotonic=clock)  # type: ignore[arg-type]
    for _ in range(6):
        policy.record_attempt()
        clock.now += 1
    # Six attempts in the last 6 s: the next one must wait until the first leaves the window.
    assert policy.next_delay() == pytest.approx(54.0)
    clock.now += 60
    assert policy.next_delay() == 0.0


def test_backoff_resets_only_after_stable_ready() -> None:
    clock = Clock()
    policy = ReconnectPolicy(rng=MaxRng(), monotonic=clock, max_per_window=99)  # type: ignore[arg-type]
    for _ in range(4):
        policy.next_delay()
    assert policy.attempt == 4
    policy.ready()
    clock.now += 59
    policy.connection_lost()
    assert policy.attempt == 4  # 59 s is not stable
    policy.ready()
    clock.now += 60
    policy.connection_lost()
    assert policy.attempt == 0 and policy.next_delay() == 1


# ---- raw state ledger -----------------------------------------------------------------------


def _change(
    entity: str, state: str | None, at: datetime, epoch: int = 1, seq: int = 1
) -> HaStateChange:
    new = None
    if state is not None:
        new = protocol.parse_state(
            raw_state(entity, state, at), epoch=epoch, received_seq=seq, received_at=at
        )
    return HaStateChange(entity, new, at, epoch, seq, at)


def test_ledger_orders_revisions_and_never_resurrects() -> None:
    async def body() -> None:
        ledger = HaStateLedger()
        base = protocol.parse_snapshot(
            [raw_state("light.a", "on", T0)], epoch=1, received_seq=1, received_at=T0, size=1
        )
        snap = HaSnapshot(
            1,
            base.entities,
            1,
            T0,
            1,
            None,
            (_change("light.a", "off", T0 + timedelta(seconds=5)),),
        )
        await ledger.apply_snapshot(snap)
        assert ledger.entities["light.a"].state == "off"  # buffered newer event wins
        await ledger.apply_change(_change("light.a", "on", T0 + timedelta(seconds=1)))
        assert ledger.entities["light.a"].state == "off" and ledger.ignored_older == 1
        await ledger.apply_change(_change("light.a", "dim", T0 + timedelta(seconds=5)))
        assert "light.a" in ledger.conflicts  # same timestamp, different content
        await ledger.apply_change(_change("light.a", None, T0 + timedelta(seconds=9)))
        assert "light.a" not in ledger.entities
        await ledger.apply_change(_change("light.a", "on", T0 + timedelta(seconds=8)))
        assert "light.a" not in ledger.entities  # older than the tombstone
        await ledger.apply_change(_change("light.a", "on", T0 + timedelta(seconds=20), epoch=0))
        assert "light.a" not in ledger.entities  # an old epoch never writes

    run(body)


def test_ledger_entity_cap_ends_the_epoch() -> None:
    async def body() -> None:
        ledger = HaStateLedger(max_entities=1)
        await ledger.apply_snapshot(HaSnapshot(1, {}, 1, T0, 1))
        await ledger.apply_change(_change("light.a", "on", T0))
        with pytest.raises(EpochFailure) as caught:
            await ledger.apply_change(_change("light.b", "on", T0))
        assert caught.value.failure is GatewayFailure.BUFFER_OVERFLOW

    run(body)


# ---- settings -------------------------------------------------------------------------------


def _settings(**kw: object) -> Settings:
    return Settings(_env_file=None, environment="test", **kw)


def test_ha_timeout_defaults_and_validation() -> None:
    s = _settings()
    assert (s.ha_connect_timeout_s, s.ha_auth_timeout_s, s.ha_sync_timeout_s) == (5.0, 5.0, 10.0)
    assert (s.ha_service_timeout_s, s.ha_reconnect_max_delay_s) == (2.5, 60.0)
    bad = [
        {"ha_connect_timeout_s": 0},
        {"ha_auth_timeout_s": -1},
        {"ha_sync_timeout_s": float("inf")},
        {"ha_service_timeout_s": float("nan")},
        {"ha_reconnect_max_delay_s": 0.5},
        {"ha_reconnect_max_delay_s": 10_000},
        {"ha_service_timeout_s": 3.5},  # longer than the 3 s dispatch deadline
        {"ha_connect_timeout_s": 10, "ha_auth_timeout_s": 8},  # 10 + 16 + 10 > 30
    ]
    for values in bad:
        with pytest.raises(ConfigError):
            _settings(**values)
    # A lowered dispatch deadline caps the default service deadline instead of being extended.
    lowered = _settings(dispatch_timeout_s=1.0)
    assert lowered.effective_ha_service_timeout_s == 1.0


# ---- failure classification ---------------------------------------------------------------


def _invalid_status(code: int) -> InvalidStatus:
    return InvalidStatus(Response(code, "reason", Headers(), b""))


def test_transient_5xx_during_restart_is_retried_not_counted_as_protocol_error() -> None:
    # Level B (2026-12-08): the proxy answered 502 for about two seconds while Home Assistant
    # restarted. Counting these as PROTOCOL_ERROR ended the gateway as PROTOCOL_INCOMPATIBLE.
    for code in (500, 502, 503):
        failure = classify_connect_error(_invalid_status(code))
        assert failure.failure is GatewayFailure.NETWORK_UNAVAILABLE, code
        assert not failure.fatal, code
    # A client-side HTTP error is still a protocol problem: it is not a transient outage.
    assert classify_connect_error(_invalid_status(404)).failure is GatewayFailure.PROTOCOL_ERROR


def test_f14_policy_refusals_are_classified_fatal_except_no_answer() -> None:
    fatal = classify_connect_error(EndpointPolicyError("ADDRESS_PLAINTEXT_NOT_LOOPBACK", "x"))
    assert fatal.fatal and fatal.failure is GatewayFailure.ENDPOINT_REJECTED
    temporary = classify_connect_error(EndpointPolicyError("ADDRESS_NONE", "x"))
    assert not temporary.fatal and temporary.failure is GatewayFailure.NETWORK_UNAVAILABLE
    assert not classify_connect_error(ConnectionRefusedError()).fatal
    assert classify_connect_error(TimeoutError()).failure is GatewayFailure.CONNECT_TIMEOUT
