"""S2-06 targeted findings: F14 (plaintext destinations must all be loopback), F15 (gateway task
and resource ownership) and F16 (fatal failures recognized at startup and at runtime), plus the
readiness boundary (a READY gateway may still refuse commands). No socket, synthetic data."""

import asyncio
from collections.abc import Awaitable, Callable

import pytest

from smarthome.domain.models import GatewayConnection
from smarthome.gateway.endpoint import EndpointPolicy, EndpointPolicyError
from smarthome.gateway.lifecycle import (
    GatewayContext,
    GatewayFailure,
    GatewayFatalError,
    GatewayLifecycle,
    GatewayState,
    GatewaySupervisor,
    IllegalTransitionError,
)

S = GatewayState


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(test())


# ---- F14: plaintext destinations ------------------------------------------------------------


def _plain_policy(networks: tuple[str, ...] = ("10.0.0.0/24",)) -> EndpointPolicy:
    return EndpointPolicy(["localhost:8123"], networks, allow_insecure_local=True, permissive=True)


@pytest.mark.parametrize(
    "addresses",
    [
        ["192.168.1.5"],
        ["10.0.0.5"],
        ["127.0.0.1", "10.0.0.5"],
        ["::ffff:10.0.0.5"],
        ["::ffff:127.0.0.1", "10.0.0.7"],
    ],
)
def test_f14_plaintext_requires_every_address_to_be_loopback(addresses: list[str]) -> None:
    policy = _plain_policy()
    endpoint = policy.validate_url("http://localhost:8123")
    with pytest.raises(EndpointPolicyError) as caught:
        policy.check_addresses(endpoint, addresses)
    assert caught.value.code == "ADDRESS_PLAINTEXT_NOT_LOOPBACK"


def test_f14_plaintext_loopback_and_ipv4_mapped_loopback_pass() -> None:
    policy = _plain_policy(networks=())
    endpoint = policy.validate_url("http://localhost:8123")
    checked = policy.check_addresses(endpoint, ["127.0.0.1", "::ffff:127.0.0.1", "::1"])
    assert [str(ip) for ip in checked] == ["127.0.0.1", "::1"]


def test_f14_tls_addresses_must_be_allowlisted_and_never_forbidden() -> None:
    policy = EndpointPolicy(["ha.lan:8123"], ["10.0.0.0/24"])
    endpoint = policy.validate_url("https://ha.lan:8123")
    assert [str(i) for i in policy.check_addresses(endpoint, ["10.0.0.9"])] == ["10.0.0.9"]
    for addresses, code in [
        (["10.0.1.9"], "ADDRESS_NOT_ALLOWED"),
        (["127.0.0.1"], "ADDRESS_NOT_ALLOWED"),  # loopback is not special for TLS
        (["169.254.169.254"], "ADDRESS_FORBIDDEN"),
        (["::ffff:169.254.169.254"], "ADDRESS_FORBIDDEN"),
        (["10.0.0.9", "0.0.0.0"], "ADDRESS_FORBIDDEN"),
    ]:
        with pytest.raises(EndpointPolicyError) as caught:
            policy.check_addresses(endpoint, addresses)
        assert caught.value.code == code


# ---- F16: fatal failures --------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        [S.STARTING],
        [S.STARTING, S.CONNECTING],
        [S.STARTING, S.CONNECTING, S.BACKOFF],
        [S.STARTING, S.CONNECTING, S.AUTHENTICATING, S.SUBSCRIBING, S.SNAPSHOTTING, S.READY],
        [S.STARTING, S.SNAPSHOTTING, S.READY, S.DEGRADED],
    ],
)
def test_f16_failed_is_reachable_at_startup_and_runtime_and_is_terminal(
    path: list[GatewayState],
) -> None:
    lifecycle = GatewayLifecycle("g")
    for state in path:
        lifecycle.transition(state)
    lifecycle.transition(S.FAILED, GatewayFailure.TLS_CERT_INVALID)
    for state in (S.CONNECTING, S.BACKOFF, S.READY, S.STARTING):
        with pytest.raises(IllegalTransitionError):
            lifecycle.transition(state)  # never retried automatically
    lifecycle.transition(S.STOPPING)
    lifecycle.transition(S.STOPPED)


def test_f16_failed_is_not_reachable_from_inactive_or_stopped() -> None:
    lifecycle = GatewayLifecycle("g")
    with pytest.raises(IllegalTransitionError):
        lifecycle.transition(S.FAILED, GatewayFailure.TLS_CERT_INVALID)
    lifecycle.transition(S.STOPPED)
    with pytest.raises(IllegalTransitionError):
        lifecycle.transition(S.FAILED, GatewayFailure.TLS_CERT_INVALID)


class ScriptedGateway:
    """Managed gateway double driven synchronously by the test."""

    name = "scripted"

    def __init__(
        self,
        gateway_id: str,
        *,
        commands_enabled: bool = True,
        start_gate: asyncio.Event | None = None,
    ) -> None:
        self.gateway_id = gateway_id
        self.lifecycle = GatewayLifecycle(gateway_id)
        self.commands_enabled = commands_enabled
        self.start_gate = start_gate
        self.stopped = 0
        self.start_cancelled = False

    def subscribe(self, listener: object) -> None:
        pass

    async def send(self, *args: object) -> None:
        raise AssertionError("never sent")

    async def start(self) -> None:
        self.lifecycle.transition(S.STARTING)
        if self.start_gate is not None:
            try:
                await self.start_gate.wait()
            except asyncio.CancelledError:
                self.start_cancelled = True
                raise

    def sync(self) -> None:
        for state in (S.CONNECTING, S.AUTHENTICATING, S.SUBSCRIBING, S.SNAPSHOTTING, S.READY):
            self.lifecycle.transition(state)

    async def wait_ready(self, timeout: float) -> GatewayState:
        return await self.lifecycle.wait_settled(timeout)

    async def stop(self) -> None:
        self.stopped += 1
        if self.lifecycle.state not in (S.STOPPED, S.STOPPING):
            if self.lifecycle.state is S.INACTIVE:
                self.lifecycle.transition(S.STOPPED)
            else:
                self.lifecycle.transition(S.STOPPING)
                self.lifecycle.transition(S.STOPPED)


def _conn(gid: str, home: str = "home-a") -> GatewayConnection:
    return GatewayConnection(id=gid, home_id=home, kind="home_assistant", name=gid)


def _supervisor(gateways: dict[str, ScriptedGateway], **kw: object) -> GatewaySupervisor:
    def factory(conn, devices, ctx):  # noqa: ANN001, ANN202, ARG001
        gateway = gateways[conn.id]
        if isinstance(gateway, Exception):
            raise gateway
        return gateway

    return GatewaySupervisor(
        [_conn(g) for g in gateways],
        [],
        {"home_assistant": factory},
        GatewayContext(settings=object(), secrets=object(), endpoints=object()),
        **kw,  # type: ignore[arg-type]
    )


def test_f16_fatal_failure_during_startup_fails_startup() -> None:
    async def body() -> None:
        bad = ScriptedGateway("gw-bad")
        good = ScriptedGateway("gw-good")
        sup = _supervisor({"gw-good": good, "gw-bad": bad}, sync_budget_s=2)
        sup.build()

        async def fail_soon() -> None:
            await asyncio.sleep(0.05)
            good.sync()
            bad.lifecycle.transition(S.CONNECTING)
            bad.lifecycle.transition(S.FAILED, GatewayFailure.TLS_CERT_INVALID)

        helper = asyncio.ensure_future(fail_soon())
        with pytest.raises(GatewayFatalError) as caught:
            await sup.start_all()
        await helper
        assert caught.value.failure is GatewayFailure.TLS_CERT_INVALID
        assert caught.value.gateway_id == "gw-bad"
        await sup.stop_all()

    run(body)


def test_f16_runtime_fatal_isolates_only_that_gateway() -> None:
    async def body() -> None:
        a, b = ScriptedGateway("gw-a"), ScriptedGateway("gw-b")
        sup = _supervisor({"gw-a": a, "gw-b": b})
        seen: list[tuple[str, str, str | None]] = []
        sup.on_change = lambda st: seen.append(
            (st.gateway_id, st.state.value, st.failure.value if st.failure else None)
        )
        sup.build()
        for gw in (a, b):
            await gw.start()
            gw.sync()
        assert sup.available("gw-a") and sup.available("gw-b")
        # A reconnect of gw-a meets a refused certificate: fatal at runtime.
        a.lifecycle.transition(S.BACKOFF, GatewayFailure.CONNECTION_LOST)
        a.lifecycle.transition(S.CONNECTING)
        a.lifecycle.transition(S.FAILED, GatewayFailure.TLS_CERT_INVALID)
        assert not sup.available("gw-a") and sup.available("gw-b")
        assert seen[-1] == ("gw-a", "failed", "TLS_CERT_INVALID")
        assert sup.status("gw-a").failure is GatewayFailure.TLS_CERT_INVALID  # type: ignore[union-attr]
        await sup.stop_all()

    run(body)


def test_readiness_boundary_commands_disabled_while_ready() -> None:
    async def body() -> None:
        gw = ScriptedGateway("gw-ha", commands_enabled=False)
        sup = _supervisor({"gw-ha": gw})
        sup.build()
        await gw.start()
        gw.sync()
        assert gw.lifecycle.state is S.READY
        assert sup.status("gw-ha").accepts_commands  # type: ignore[union-attr]  # protocol ready
        assert not sup.available("gw-ha")  # but no command may be dispatched

    run(body)


# ---- F15: ownership -------------------------------------------------------------------------


def test_f15_factory_failure_discards_gateways_already_built() -> None:
    first = ScriptedGateway("gw-1")
    failing = GatewayFatalError("gw-2", GatewayFailure.SECRET_MISSING, "missing")
    sup = _supervisor({"gw-1": first, "gw-2": failing})  # type: ignore[dict-item]
    with pytest.raises(GatewayFatalError):
        sup.build()
    assert first.lifecycle.state is S.STOPPED
    assert sup.instances == {}


def test_f15_slow_start_after_the_budget_is_owned_and_cancelled_by_stop_all() -> None:
    async def body() -> None:
        gate = asyncio.Event()
        slow = ScriptedGateway("gw-slow", start_gate=gate)
        sup = _supervisor({"gw-slow": slow}, sync_budget_s=0.05, stop_timeout_s=0.1)
        sup.build()
        assert await sup.start_all() == frozenset()
        assert sup.pending_starts == 1  # still running, but owned
        await sup.stop_all()
        assert slow.stopped == 1 and slow.start_cancelled
        assert sup.pending_starts == 0

    run(body)


def test_f15_start_cancelled_by_a_fatal_peer_keeps_an_owner() -> None:
    async def body() -> None:
        gate = asyncio.Event()
        slow = ScriptedGateway("gw-slow", start_gate=gate)
        bad = ScriptedGateway("gw-bad")
        sup = _supervisor({"gw-slow": slow, "gw-bad": bad}, sync_budget_s=2, stop_timeout_s=0.1)
        sup.build()

        async def fail_soon() -> None:
            await asyncio.sleep(0.05)
            bad.lifecycle.transition(S.CONNECTING)
            bad.lifecycle.transition(S.AUTHENTICATING)
            bad.lifecycle.transition(S.AUTH_FAILED, GatewayFailure.AUTH_INVALID)

        helper = asyncio.ensure_future(fail_soon())
        with pytest.raises(GatewayFatalError):
            await sup.start_all()
        await helper
        assert sup.pending_starts == 1  # the cancelled wait did not orphan slow.start()
        await sup.stop_all()
        assert sup.pending_starts == 0 and slow.start_cancelled

    run(body)
