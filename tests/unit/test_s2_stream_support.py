"""S2-04 supporting pieces: realtime settings, the per-peer handshake limiter and the reference
client harness (cache, sequence rules, reconnect policy). No sockets, no database."""

import pytest

from smarthome.api.ws_security import PeerRateLimiter, WsAuthLimits, peer_of
from smarthome.core.config import ConfigError, Settings
from smarthome.realtime.client import Applied, ReconnectPolicy, StreamCache

# ---- settings ---------------------------------------------------------------------------------


def test_realtime_settings_default_to_the_lld_values():
    settings = Settings(_env_file=None)
    limits = settings.realtime_limits()
    assert (limits.max_connections, limits.max_connections_per_home) == (64, 32)
    assert limits.max_connections_per_session == 4
    assert (limits.queue_events, limits.queue_bytes) == (128, 262_144)
    assert (limits.event_max_bytes, limits.snapshot_max_bytes) == (65_536, 1_048_576)
    assert settings.realtime_send_timeout_s == 2.0
    auth = WsAuthLimits.from_settings(settings)
    assert (auth.revalidate_s, auth.lease_s, auth.max_authorizations) == (15.0, 30.0, 64)
    assert (auth.max_handshakes, auth.handshake_deadline_s) == (16, 5.0)
    assert (auth.handshake_rate, auth.handshake_window_s) == (20, 60.0)
    assert (auth.peer_capacity, auth.peer_ttl_s) == (1024, 120.0)


@pytest.mark.parametrize(
    "overrides",
    [
        {"realtime_max_connections": 0},
        {"realtime_queue_events": -1},
        {"realtime_max_connections_per_session": 40},  # per-session > per-home
        {"realtime_max_connections_per_home": 100},  # per-home > total
        {"realtime_queue_bytes": 1000},  # cannot hold one maximum-size event
        {"realtime_snapshot_max_bytes": 1000},
        {"realtime_send_timeout_s": 0},
        {"realtime_send_timeout_s": 60},
        {"realtime_revalidate_s": 30, "realtime_auth_lease_s": 30},
        {"realtime_auth_lease_s": 90},
        {"realtime_auth_lease_s": 16},  # not more than revalidate + 2 s deadline
    ],
)
def test_invalid_or_unlimited_realtime_settings_are_refused(overrides):
    with pytest.raises(ConfigError):
        Settings(_env_file=None, **overrides)


def test_realtime_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("SMARTHOME_REALTIME_QUEUE_EVENTS", "64")
    monkeypatch.setenv("SMARTHOME_REALTIME_SEND_TIMEOUT_S", "1.5")
    settings = Settings(_env_file=None)
    assert settings.realtime_limits().queue_events == 64
    assert settings.realtime_send_timeout_s == 1.5


# ---- per-peer handshake limiter ---------------------------------------------------------------


class Mono:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_limiter_allows_twenty_per_minute_then_refuses_until_the_window_turns():
    mono = Mono()
    limiter = PeerRateLimiter(20, 60.0, 1024, 120.0, mono)
    assert [limiter.admit("10.0.0.1") for _ in range(20)] == [None] * 20
    assert limiter.admit("10.0.0.1") == "HANDSHAKE_RATE_LIMITED"
    assert limiter.admit("10.0.0.2") is None  # other peers unaffected
    mono.t += 60
    assert limiter.admit("10.0.0.1") is None


def test_limiter_tracking_is_bounded_evicts_idle_peers_and_fails_closed_when_full():
    mono = Mono()
    limiter = PeerRateLimiter(20, 60.0, 3, 120.0, mono)
    for peer in ("a", "b", "c"):
        assert limiter.admit(peer) is None
    assert limiter.admit("d") == "PEER_TRACKING_FULL"  # full of live peers: refuse
    assert limiter.tracked == 3
    mono.t += 120
    assert limiter.admit("d") is None  # idle entries evicted to make room
    assert limiter.tracked == 1


def test_peer_is_the_asgi_client_address_never_a_forwarded_header():
    scope = {"client": ("192.0.2.10", 5000), "headers": [(b"x-forwarded-for", b"203.0.113.9")]}
    assert peer_of(scope) == "192.0.2.10"
    assert peer_of({}) == "unknown"


# ---- reference client harness -----------------------------------------------------------------

STREAM = "6c1f1a5e-0000-4000-8000-000000000001"


def snapshot(seq=5, stream=STREAM, home="home-demo", commands=()):
    return {
        "schema_version": 1,
        "type": "snapshot",
        "home_id": home,
        "stream_id": stream,
        "seq": seq,
        "emitted_at": "2026-12-06T08:00:00Z",
        "data": {
            "config_version": 1,
            "generated_at": "2026-12-06T08:00:00Z",
            "devices": [{"id": "dev-a", "capabilities": []}],
            "active_commands": [{"id": c, "status": "dispatched"} for c in commands],
            "alerts": [],
        },
    }


def command_event(seq, status="succeeded", cid="cmd-1", stream=STREAM, home="home-demo"):
    return {
        "schema_version": 1,
        "type": "command.updated",
        "home_id": home,
        "stream_id": stream,
        "seq": seq,
        "emitted_at": "2026-12-06T08:00:01Z",
        "data": {"command": {"id": cid, "status": status}},
    }


def test_first_snapshot_replaces_cache_and_next_sequence_applies():
    cache = StreamCache("home-demo")
    cache.devices = {"stale": {}}
    assert cache.apply(snapshot(commands=("cmd-1",))) is Applied.SNAPSHOT
    assert set(cache.devices) == {"dev-a"} and cache.seq == 5 and cache.live
    assert cache.apply(command_event(6)) is Applied.APPLIED
    assert cache.seq == 6 and "cmd-1" not in cache.active_commands
    assert cache.command_status["cmd-1"] == "succeeded"


def test_duplicate_is_ignored_and_never_downgrades():
    cache = StreamCache("home-demo")
    cache.apply(snapshot())
    cache.apply(command_event(6, "succeeded"))
    assert cache.apply(command_event(6, "dispatched")) is Applied.DUPLICATE
    assert cache.apply(command_event(3, "dispatched")) is Applied.DUPLICATE
    assert cache.command_status["cmd-1"] == "succeeded" and cache.seq == 6


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        (command_event(8), "SEQ_GAP"),
        (command_event(6, home="home-other"), "WRONG_HOME"),
        (command_event(6, stream="6c1f1a5e-0000-4000-8000-000000000002"), "STREAM_CHANGED"),
        (snapshot(seq=9), "UNEXPECTED_SNAPSHOT"),
    ],
)
def test_gap_wrong_home_stream_change_or_second_snapshot_desynchronize(message, reason):
    cache = StreamCache("home-demo")
    cache.apply(snapshot())
    assert cache.apply(message) is Applied.DESYNC
    assert (cache.state, cache.reason) == ("desync", reason)
    assert cache.apply(command_event(6)) is Applied.IGNORED  # stops applying


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        ({**command_event(6), "schema_version": 2}, "SCHEMA_VERSION"),
        ({**command_event(6), "type": "device.deleted"}, "UNKNOWN_TYPE"),
    ],
)
def test_unsupported_schema_or_type_is_incompatible_and_never_a_success(message, reason):
    cache = StreamCache("home-demo")
    cache.apply(snapshot(commands=("cmd-1",)))
    assert cache.apply(message) is Applied.INCOMPATIBLE
    assert (cache.state, cache.reason) == ("incompatible", reason)
    assert cache.command_status["cmd-1"] == "dispatched"  # not treated as succeeded


def test_event_before_snapshot_and_wrong_home_snapshot_are_desync():
    cache = StreamCache("home-demo")
    assert cache.apply(command_event(1)) is Applied.DESYNC
    other = StreamCache("home-demo")
    assert other.apply(snapshot(home="home-other")) is Applied.DESYNC


def test_reconnect_resets_the_cursor_and_reconciles_known_commands():
    cache = StreamCache("home-demo")
    cache.apply(snapshot(seq=50, commands=("cmd-1", "cmd-2")))
    cache.connection_lost()
    assert cache.state == "offline" and cache.devices  # data kept, not device offline
    cache.connection_opened()
    new_stream = "6c1f1a5e-0000-4000-8000-000000000003"
    assert cache.apply(snapshot(seq=2, stream=new_stream, commands=("cmd-2",))) is Applied.SNAPSHOT
    assert (cache.seq, cache.stream_id) == (2, new_stream)  # lower seq accepted on a new stream
    assert cache.commands_to_reconcile({"cmd-1", "cmd-2"}) == {"cmd-1"}  # ask REST for cmd-1


def test_reconnect_policy_full_jitter_overload_floor_auth_stop_and_reset():
    bounds = []
    policy = ReconnectPolicy(rng=lambda low, high: bounds.append((low, high)) or high)
    assert [policy.next_delay(1006) for _ in range(7)] == [1, 2, 4, 8, 16, 30, 30]
    assert bounds[0] == (0.0, 1.0)
    policy.connected_for(59)
    assert policy.attempt == 7
    policy.connected_for(60)
    assert policy.attempt == 0
    low = ReconnectPolicy(rng=lambda low, high: low)
    assert low.next_delay(1013) == 5.0  # at least 5 s after overload
    assert low.next_delay(4401) is None  # check the session through REST instead
