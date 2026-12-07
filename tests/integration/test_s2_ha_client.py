"""S2-06 Level A: the Home Assistant protocol client against isolated mock servers.

Real sockets on loopback addresses, real TLS with synthetic test certificates
(``tests/fixtures/tls``), synthetic tokens. No real Home Assistant, no household network, no
device. Passing here is protocol-level (Level A) evidence, never Level B.
"""

import asyncio
import json
import logging
import random
import socket
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from ha_mock import CA_FILE, HA_VERSION, SENTINEL_TOKEN, MockHA, entity, server_tls, state_changed
from pydantic import SecretStr

from smarthome.domain.models import GatewayConnection
from smarthome.gateway.base import GatewayError
from smarthome.gateway.endpoint import EndpointPolicy
from smarthome.gateway.ha.gateway import (
    HaLimits,
    HaStateLedger,
    HaTimeouts,
    HomeAssistantGateway,
    ReconnectPolicy,
)
from smarthome.gateway.ha.protocol import HaSnapshot, HaStateChange
from smarthome.gateway.lifecycle import GatewayFailure, GatewayFatalError, GatewayState

S = GatewayState
FAST = HaTimeouts(
    connect_s=2.0, auth_step_s=1.0, sync_s=2.0, service_s=1.0, heartbeat_s=30.0, pong_s=0.3
)


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 30))


class FastSleep:
    """Records backoff delays and waits only a tick, so reconnects are quick and observable."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)
        await asyncio.sleep(0.01)


def build(
    mock: MockHA,
    *,
    host: str | None = None,
    resolver: Callable[[str, int], Awaitable[list[str]]] | None = None,
    token: str = SENTINEL_TOKEN,
    timeouts: HaTimeouts = FAST,
    limits: HaLimits | None = None,
    sink: Any = None,
    sleep: FastSleep | None = None,
    networks: tuple[str, ...] = ("127.0.0.0/8",),
    port: int | None = None,
) -> HomeAssistantGateway:
    host = host or mock.host
    port = port or mock.port
    tls = mock.tls is not None
    policy = EndpointPolicy(
        [f"{host}:{port}"],
        networks,
        allow_insecure_local=not tls,
        permissive=True,
        ca_file=CA_FILE if tls else None,
    )
    endpoint = policy.validate_url(f"{'https' if tls else 'http'}://{host}:{port}")
    conn = GatewayConnection(id="gw-ha", home_id="home-a", kind="home_assistant", name="HA")
    return HomeAssistantGateway(
        conn,
        [],
        policy=policy,
        endpoint=endpoint,
        token=SecretStr(token),
        tls=policy.tls_context() if tls else None,
        timeouts=timeouts,
        limits=limits,
        sink=sink,
        resolver=resolver,
        reconnect=ReconnectPolicy(rng=random.Random(7)),
        sleep=sleep or FastSleep(),
    )


async def wait_state(
    gw: HomeAssistantGateway, states: set[GatewayState], timeout: float = 5.0
) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while gw.lifecycle.state not in states:
        if loop.time() > end:
            raise AssertionError(f"state {gw.lifecycle.state} not in {states}")
        await asyncio.sleep(0.01)


async def wait_for(predicate: Callable[[], bool], timeout: float = 5.0) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while not predicate():
        if loop.time() > end:
            raise AssertionError("condition not reached")
        await asyncio.sleep(0.01)


def other_tasks() -> set[asyncio.Task[Any]]:
    return {t for t in asyncio.all_tasks() if t is not asyncio.current_task()}


@pytest.fixture(autouse=True)
def _no_secret_in_logs(caplog: pytest.LogCaptureFixture):  # noqa: ANN202
    caplog.set_level(logging.DEBUG)
    yield
    assert SENTINEL_TOKEN not in caplog.text
    assert "sk-should-not-leak" not in caplog.text


# ---- authentication, subscription, snapshot -------------------------------------------------


def test_authenticates_subscribes_before_snapshot_and_becomes_ready() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gw = build(mock)
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            # S2-07: get_config (unit system for climate) follows the snapshot request.
            assert [f["type"] for f in mock.frames] == [
                "auth",
                "subscribe_events",
                "get_states",
                "get_config",
            ]
            assert [f.get("id") for f in mock.frames[1:]] == [1, 2, 3]
            assert mock.frames[1]["event_type"] == "state_changed"
            assert not any(f["type"] == "supported_features" for f in mock.frames)  # no coalescing
            assert gw.ha_version == HA_VERSION and gw.epoch == 1
            ledger = gw.sink
            assert isinstance(ledger, HaStateLedger)
            assert set(ledger.entities) == {"light.living", "sensor.temp"}
            light = ledger.entities["light.living"]
            assert light.epoch == 1 and light.received_seq >= 1 and light.state == "on"
            # S2-08: the class allows dispatch, but admission is per capability. Without a
            # qualified mapping (this ledger has none) a command is refused before any frame.
            assert gw.commands_enabled is True
            with pytest.raises(GatewayError, match="NOT_MAPPED"):
                await gw.send(None, None, None, "c1")  # type: ignore[arg-type]
            assert not any(f["type"] == "call_service" for f in mock.frames)
            assert SENTINEL_TOKEN not in repr(gw.__dict__)
            await gw.stop()
            assert gw.lifecycle.state is S.STOPPED

    run(body)


def test_events_before_during_and_after_the_snapshot_are_not_lost() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            newer = entity("light.living", "off", "2026-12-06T08:00:05+00:00")
            mock.events_before_snapshot = [
                lambda sub: state_changed(sub, "light.living", newer, "2026-12-06T08:00:05+00:00")
            ]
            later = entity("sensor.temp", "22.0", "2026-12-06T08:00:10+00:00")
            mock.events_after_snapshot = [
                lambda sub: state_changed(sub, "sensor.temp", later, "2026-12-06T08:00:10+00:00"),
                lambda sub: state_changed(sub, "light.gone", None, "2026-12-06T08:00:11+00:00"),
            ]
            snapshots: list[HaSnapshot] = []

            class Spy(HaStateLedger):
                async def apply_snapshot(self, snapshot: HaSnapshot) -> None:
                    snapshots.append(snapshot)
                    await super().apply_snapshot(snapshot)

            sink = Spy()
            gw = build(mock, sink=sink)
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            await wait_for(lambda: sink.entities["sensor.temp"].state == "22.0")
            # The event received while get_states was pending goes with the snapshot (first, in
            # receive order) and wins over the older snapshot revision. Events received after
            # the result but before the handoff may also travel with it, still in order.
            assert len(snapshots) == 1
            buffered = snapshots[0].buffered
            assert buffered and buffered[0].entity_id == "light.living"
            assert [c.received_seq for c in buffered] == sorted(c.received_seq for c in buffered)
            assert sink.entities["light.living"].state == "off"
            assert "light.gone" in sink.removed
            await gw.stop()

    run(body)


def test_auth_invalid_is_fatal_never_retried_and_fails_startup() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gw = build(mock, token="sentinel-wrong-token-1")
            await gw.start()
            with pytest.raises(GatewayFatalError) as caught:
                await gw.wait_ready(5)
            assert caught.value.failure is GatewayFailure.AUTH_INVALID
            assert gw.lifecycle.state is S.AUTH_FAILED
            await asyncio.sleep(0.2)
            assert mock.connections == 1  # no retry storm
            assert "sentinel-wrong-token-1" not in str(caught.value)
            await gw.stop()

    run(body)


@pytest.mark.parametrize("mode", ["garbage", "wrong_type"])
def test_malformed_handshake_retries_then_becomes_fatal(mode: str) -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.auth_mode = mode
            sleep = FastSleep()
            gw = build(mock, sleep=sleep)
            await gw.start()
            with pytest.raises(GatewayFatalError) as caught:
                await gw.wait_ready(5)
            assert caught.value.failure is GatewayFailure.PROTOCOL_INCOMPATIBLE
            assert gw.lifecycle.state is S.FAILED
            assert mock.connections == 3 and len(sleep.delays) == 2
            await gw.stop()

    run(body)


def test_authentication_timeout_is_temporary() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.auth_mode = "silent"
            gw = build(mock, timeouts=HaTimeouts(connect_s=1, auth_step_s=0.2, sync_s=1))
            await gw.start()
            await wait_state(gw, {S.BACKOFF})
            assert gw.lifecycle.failure is GatewayFailure.AUTH_TIMEOUT
            await wait_for(lambda: mock.connections >= 2)  # retried: not fatal
            await gw.stop()
            assert gw.lifecycle.state is S.STOPPED

    run(body)


@pytest.mark.parametrize(
    ("mode", "state", "failure"),
    [
        ("unauthorized", S.AUTH_FAILED, GatewayFailure.SUBSCRIPTION_UNAUTHORIZED),
        ("error", S.BACKOFF, GatewayFailure.REQUEST_FAILED),
        ("silent", S.BACKOFF, GatewayFailure.SYNC_TIMEOUT),
    ],
)
def test_subscription_outcomes(mode: str, state: GatewayState, failure: GatewayFailure) -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.subscribe_mode = mode
            gw = build(mock, timeouts=HaTimeouts(connect_s=1, auth_step_s=1, sync_s=0.3))
            await gw.start()
            await wait_state(gw, {state})
            assert gw.lifecycle.failure is failure
            assert not any(f["type"] == "get_states" for f in mock.frames)  # never before ack
            await gw.stop()

    run(body)


def test_invalid_snapshot_is_rejected_as_a_whole() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.snapshot_override = [mock.states[0], {"entity_id": "BAD ID", "state": "on"}]
            gw = build(mock)
            await gw.start()
            await wait_state(gw, {S.BACKOFF})
            assert gw.lifecycle.failure is GatewayFailure.PROTOCOL_ERROR
            assert gw.sink.entities == {}  # type: ignore[attr-defined]
            await gw.stop()

    run(body)


# ---- routing, heartbeat ---------------------------------------------------------------------


def test_results_are_routed_while_report_processing_is_blocked() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            release = asyncio.Event()
            seen: list[HaStateChange] = []

            class Blocked(HaStateLedger):
                async def apply_change(self, change: HaStateChange) -> None:
                    seen.append(change)
                    await release.wait()  # a slow ControlService/database listener

            later = entity("sensor.temp", "23.0", "2026-12-06T08:00:20+00:00")
            gw = build(mock, sink=Blocked())
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            await mock.push(
                lambda sub: state_changed(sub, "sensor.temp", later, "2026-12-06T08:00:20+00:00")
            )
            await wait_for(lambda: len(seen) == 1)
            session = gw._session
            assert session is not None
            await session.ping(1.0)  # routed by the receive loop despite the blocked worker
            context = await session.call_service("light", "turn_on", "light.living", {}, 1.0)
            assert context == "ctx-call"
            assert session.receive_loops_started == 1
            release.set()
            await gw.stop()

    run(body)


@pytest.mark.parametrize(
    ("mode", "failure"),
    [
        ("none", GatewayFailure.PONG_TIMEOUT),
        ("wrong_id", GatewayFailure.PONG_TIMEOUT),
        ("result", GatewayFailure.PROTOCOL_ERROR),
    ],
)
def test_heartbeat_requires_the_matching_pong(mode: str, failure: GatewayFailure) -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.pong_mode = mode
            timeouts = HaTimeouts(
                connect_s=1, auth_step_s=1, sync_s=1, heartbeat_s=0.05, pong_s=0.2
            )
            gw = build(mock, timeouts=timeouts)
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            await wait_state(gw, {S.BACKOFF})
            assert gw.lifecycle.failure is failure
            await wait_for(lambda: mock.connections >= 2)  # reconnects with a new epoch
            await gw.stop()

    run(body)


def test_heartbeat_with_matching_pong_keeps_the_epoch() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            timeouts = HaTimeouts(
                connect_s=1, auth_step_s=1, sync_s=1, heartbeat_s=0.05, pong_s=0.5
            )
            gw = build(mock, timeouts=timeouts)
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            await wait_for(lambda: sum(f["type"] == "ping" for f in mock.frames) >= 3)
            assert gw.lifecycle.state is S.READY and gw.epoch == 1
            pings = [f["id"] for f in mock.frames if f["type"] == "ping"]
            assert (
                pings == sorted(set(pings)) and pings[0] == 4
            )  # after subscribe(1), states(2), config(3)
            await gw.stop()

    run(body)


# ---- limits ---------------------------------------------------------------------------------


def test_oversized_message_ends_the_epoch() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            mock.states = [
                entity(f"sensor.s{i}", "x" * 200, "2026-12-06T08:00:00+00:00") for i in range(40)
            ]
            gw = build(mock, limits=HaLimits(max_message_bytes=4096))
            await gw.start()
            await wait_state(gw, {S.BACKOFF})
            assert gw.lifecycle.failure is GatewayFailure.BUFFER_OVERFLOW
            await gw.stop()

    run(body)


def test_snapshot_entity_limit_ends_the_epoch() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gw = build(mock, limits=HaLimits(max_snapshot_entities=1))
            await gw.start()
            await wait_state(gw, {S.BACKOFF})
            assert gw.lifecycle.failure is GatewayFailure.BUFFER_OVERFLOW
            await gw.stop()

    run(body)


def test_report_queue_overflow_ends_the_epoch_and_drops_its_reports() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            release = asyncio.Event()
            applied: list[HaStateChange] = []

            class Slow(HaStateLedger):
                async def apply_change(self, change: HaStateChange) -> None:
                    await release.wait()
                    applied.append(change)

            gw = build(mock, sink=Slow(), limits=HaLimits(report_queue_events=2))
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            for i in range(6):  # live events while the sink is stuck: queue of 2 overflows
                stamp = f"2026-12-06T08:01:{i:02d}+00:00"
                await mock.push(
                    lambda sub, i=i, stamp=stamp: state_changed(
                        sub, "sensor.temp", entity("sensor.temp", str(i), stamp), stamp
                    )
                )
            await wait_state(gw, {S.BACKOFF})
            assert gw.lifecycle.failure is GatewayFailure.BUFFER_OVERFLOW
            release.set()
            await wait_state(gw, {S.READY})
            assert gw.epoch >= 2 and gw.stale_reports_dropped >= 1
            assert all(c.epoch == gw.epoch for c in applied)  # no report of the old epoch
            await gw.stop()

    run(body)


def test_synchronization_byte_budget_overflow() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            big = entity("sensor.big", "y" * 200, "2026-12-06T08:00:01+00:00")
            mock.events_before_snapshot = [
                lambda sub: state_changed(sub, "sensor.big", big, "2026-12-06T08:00:01+00:00")
            ] * 5
            gw = build(mock, limits=HaLimits(buffer_bytes=1500))
            await gw.start()
            await wait_state(gw, {S.BACKOFF})
            assert gw.lifecycle.failure is GatewayFailure.BUFFER_OVERFLOW
            await gw.stop()

    run(body)


# ---- reconnect and epochs -------------------------------------------------------------------


def test_reconnect_starts_a_new_epoch_with_fresh_ids_auth_and_snapshot() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            sleep = FastSleep()
            gw = build(mock, sleep=sleep)
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            first_session = gw._session
            await mock.drop_all()
            await wait_state(gw, {S.BACKOFF})
            assert gw.lifecycle.failure is GatewayFailure.CONNECTION_LOST
            await wait_state(gw, {S.READY})
            assert gw.epoch == 2 and gw._session is not first_session
            assert first_session is not None and first_session.registry.closed
            kinds = [(f["type"], f.get("id")) for f in mock.frames]
            assert kinds == [
                ("auth", None),
                ("subscribe_events", 1),
                ("get_states", 2),
                ("get_config", 3),
                ("auth", None),
                ("subscribe_events", 1),
                ("get_states", 2),
                ("get_config", 3),
            ]
            assert gw.sink.epoch == 2  # type: ignore[attr-defined]
            assert len(sleep.delays) == 1 and 0 <= sleep.delays[0] <= 1.0
            await gw.stop()

    run(body)


def test_stop_during_each_phase_cleans_up_everything() -> None:
    async def body() -> None:
        for phase in ("dns", "auth", "subscribe", "snapshot", "ready", "backoff"):
            async with MockHA() as mock:
                resolver = None
                if phase == "dns":

                    async def resolver(host: str, port: int) -> list[str]:  # noqa: ARG001
                        await asyncio.sleep(3600)
                        return []

                if phase == "auth":
                    mock.auth_mode = "silent"
                if phase == "subscribe":
                    mock.subscribe_mode = "silent"
                if phase == "snapshot":
                    mock.snapshot_delay_s = 3600
                host = "localhost" if phase == "dns" else None
                gw = build(mock, host=host, resolver=resolver)
                if phase == "backoff":
                    gw = build(mock, port=_closed_port())
                await gw.start()
                await asyncio.sleep(0.15)
                if phase == "ready":
                    await wait_state(gw, {S.READY})
                await asyncio.wait_for(gw.stop(), 3)
                assert gw.lifecycle.state is S.STOPPED, phase
                await wait_for(lambda: mock.open == 0)
                connections = mock.connections
                await asyncio.sleep(0.1)
                assert mock.connections == connections  # nothing reconnects after stop
                assert _gateway_tasks() == set(), phase

    run(body)


def _gateway_tasks() -> set[asyncio.Task[Any]]:
    """Tasks still running code of the gateway/client under test (not the mock server's)."""
    return {
        t
        for t in asyncio.all_tasks()
        if not t.done() and "smarthome" in repr(t.get_coro()) and t is not asyncio.current_task()
    }


def _closed_port() -> int:
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


def test_network_unavailable_backs_off_with_jitter_and_rate_cap() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            sleep = FastSleep()

            async def unreachable(host: str, port: int) -> list[str]:  # noqa: ARG001
                raise socket.gaierror("synthetic DNS failure")  # fast, unlike a refused SYN

            gw = build(mock, host="localhost", resolver=unreachable, sleep=sleep)
            await gw.start()
            await wait_for(lambda: len(sleep.delays) >= 6)
            assert gw.lifecycle.failure is GatewayFailure.NETWORK_UNAVAILABLE
            # Full jitter within growing ceilings, then the rolling cap: the 7th attempt waits
            # for the window of the first one (nearly 60 s here because attempts were fast).
            ceilings = [1, 2, 4, 8, 16, 32]
            assert all(0 <= d <= c for d, c in zip(sleep.delays[:5], ceilings, strict=False))
            assert sleep.delays[5] > 50
            await gw.stop()

    run(body)


# ---- secure connection (F14) ----------------------------------------------------------------


def _pinned(address: str, calls: list[str] | None = None):  # noqa: ANN202
    async def resolver(host: str, port: int) -> list[str]:  # noqa: ARG001
        if calls is not None:
            calls.append(host)
        return [address]

    return resolver


def test_tls_connects_to_the_pinned_address_and_verifies_the_configured_name() -> None:
    """The name ``ha.test`` has no DNS entry: success proves the client connected to the
    validated address (127.0.0.2), verified the certificate for ``ha.test`` and sent
    ``Host: ha.test``."""

    async def body() -> None:
        async with MockHA(host="127.0.0.2", tls=server_tls("ha")) as mock:
            calls: list[str] = []
            gw = build(mock, host="ha.test", resolver=_pinned("127.0.0.2", calls))
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            assert mock.hosts == [f"ha.test:{mock.port}"]
            assert calls == ["ha.test"]
            await gw.stop()

    run(body)


@pytest.mark.parametrize("cert", ["other", "untrusted"])
def test_certificate_mismatch_or_untrusted_is_fatal_and_no_token_is_sent(cert: str) -> None:
    async def body() -> None:
        async with MockHA(host="127.0.0.2", tls=server_tls(cert)) as mock:
            gw = build(mock, host="ha.test", resolver=_pinned("127.0.0.2"))
            await gw.start()
            with pytest.raises(GatewayFatalError) as caught:
                await gw.wait_ready(5)
            assert caught.value.failure is GatewayFailure.TLS_CERT_INVALID
            assert gw.lifecycle.state is S.FAILED
            assert mock.frames == [] and not mock.saw_token()
            await gw.stop()

    run(body)


def test_redirect_is_refused_and_the_target_never_sees_a_connection() -> None:
    async def body() -> None:
        async with MockHA() as target:
            redirect = f"ws://127.0.0.1:{target.port}/api/websocket"
            async with MockHA(redirect_to=redirect) as first:
                gw = build(first)
                await gw.start()
                with pytest.raises(GatewayFatalError) as caught:
                    await gw.wait_ready(5)
                assert caught.value.failure is GatewayFailure.ENDPOINT_REJECTED
                assert len(first.hosts) == 1 and first.frames == []
                assert target.hosts == [] and target.connections == 0
                await gw.stop()

    run(body)


def test_proxy_environment_variables_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    async def body() -> None:
        accepted: list[int] = []

        async def proxy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            accepted.append(1)
            writer.close()

        proxy_server = await asyncio.start_server(proxy, "127.0.0.1", 0)
        proxy_url = f"http://127.0.0.1:{proxy_server.sockets[0].getsockname()[1]}"
        for name in (
            "HTTPS_PROXY",
            "HTTP_PROXY",
            "ALL_PROXY",
            "https_proxy",
            "http_proxy",
            "all_proxy",
        ):
            monkeypatch.setenv(name, proxy_url)
        monkeypatch.delenv("NO_PROXY", raising=False)
        monkeypatch.delenv("no_proxy", raising=False)
        try:
            async with MockHA(host="127.0.0.2", tls=server_tls("ha")) as mock:
                gw = build(mock, host="ha.test", resolver=_pinned("127.0.0.2"))
                await gw.start()
                assert await gw.wait_ready(5) is S.READY
                await gw.stop()
        finally:
            proxy_server.close()
            await proxy_server.wait_closed()
        assert accepted == []

    run(body)


@pytest.mark.parametrize("answer", [["10.0.0.5"], ["127.0.0.1", "10.0.0.5"], ["::ffff:10.0.0.5"]])
def test_plaintext_localhost_must_resolve_to_loopback_only(answer: list[str]) -> None:
    async def body() -> None:
        async with MockHA() as mock:

            async def resolver(host: str, port: int) -> list[str]:  # noqa: ARG001
                return answer

            gw = build(
                mock, host="localhost", resolver=resolver, networks=("10.0.0.0/24", "127.0.0.0/8")
            )
            await gw.start()
            with pytest.raises(GatewayFatalError) as caught:
                await gw.wait_ready(5)
            assert caught.value.failure is GatewayFailure.ENDPOINT_REJECTED
            assert mock.connections == 0 and mock.hosts == []  # no socket was opened at all
            await gw.stop()

    run(body)


def test_plaintext_ipv4_mapped_loopback_connects_over_ipv4() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gw = build(mock, host="localhost", resolver=_pinned("::ffff:127.0.0.1"))
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            await gw.stop()

    run(body)


def test_dns_is_checked_again_on_reconnect_and_rebinding_is_fatal_at_runtime() -> None:
    async def body() -> None:
        async with MockHA(host="127.0.0.2", tls=server_tls("ha")) as mock:
            answers = iter([["127.0.0.2"], ["10.9.9.9"]])

            async def resolver(host: str, port: int) -> list[str]:  # noqa: ARG001
                return next(answers)

            gw = build(mock, host="ha.test", resolver=resolver)
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            await mock.drop_all()
            await wait_state(gw, {S.FAILED})
            assert gw.lifecycle.failure is GatewayFailure.ENDPOINT_REJECTED
            assert mock.connections == 1
            await gw.stop()

    run(body)


def test_raw_frames_never_reach_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gw = build(mock)
            await gw.start()
            assert await gw.wait_ready(5) is S.READY
            await gw.stop()
        assert "access_token" not in caplog.text and "light.living" not in caplog.text
        assert json.dumps({"type": "auth_required", "ha_version": HA_VERSION}) not in caplog.text

    run(body)
