"""Gateway factories selected by ``GatewayConnection.kind`` from the database (S2-05).

* ``simulator``: a ``SimulatorGateway`` bound to its configured gateway id, with the simulated
  initial state of its own devices only.
* ``home_assistant``: the configuration is checked completely (endpoint policy, TLS context,
  exact secret reference bound to this gateway, secret present) and then startup fails closed
  with ``ADAPTER_NOT_IMPLEMENTED``: the protocol client is S2-06. Nothing is connected, no
  authentication frame exists, and the simulator is never used as a fallback.

Tests inject their own factories (fake managed gateways) through ``create_app``.
"""

from collections.abc import Mapping, Sequence

from smarthome.domain.models import Device, GatewayConnection
from smarthome.gateway.endpoint import EndpointPolicy, EndpointPolicyError
from smarthome.gateway.lifecycle import (
    GatewayContext,
    GatewayFactory,
    GatewayFailure,
    GatewayFatalError,
    ManagedGateway,
)
from smarthome.gateway.secrets import SecretRefError
from smarthome.gateway.simulator import SimulatorGateway


def simulator_factory(
    conn: GatewayConnection, devices: Sequence[Device], context: GatewayContext
) -> ManagedGateway:
    own = {d.id for d in devices}
    initial = {k: v for k, v in context.initial_state.items() if k in own}
    return SimulatorGateway(
        latency_s=getattr(context.settings, "sim_latency_s", 0.3),
        gateway_id=conn.id,
        initial_state=initial,  # type: ignore[arg-type]
    )


def check_home_assistant(conn: GatewayConnection, context: GatewayContext) -> None:
    """Every startup gate of an enabled Home Assistant gateway (raises GatewayFatalError)."""
    policy = context.endpoints
    if not isinstance(policy, EndpointPolicy):
        raise GatewayFatalError(conn.id, GatewayFailure.CONFIG_INVALID, "no endpoint policy")
    try:
        endpoint = policy.validate_url(conn.url)
        if endpoint.tls:
            policy.tls_context()
    except EndpointPolicyError as exc:
        failure = (
            GatewayFailure.TLS_CONFIG_INVALID
            if exc.code.startswith("CA_FILE")
            else GatewayFailure.URL_REJECTED
        )
        raise GatewayFatalError(conn.id, failure, f"{exc.code}: {exc.detail}") from None
    try:
        context.secrets.resolve(conn)  # type: ignore[attr-defined]
    except SecretRefError as exc:
        failure = GatewayFailure.__members__.get(exc.code, GatewayFailure.SECRET_MISSING)
        raise GatewayFatalError(conn.id, failure, exc.detail) from None


def home_assistant_factory(
    conn: GatewayConnection, devices: Sequence[Device], context: GatewayContext
) -> ManagedGateway:
    check_home_assistant(conn, context)
    raise GatewayFatalError(
        conn.id,
        GatewayFailure.ADAPTER_NOT_IMPLEMENTED,
        "the Home Assistant protocol client is not implemented yet (S2-06); "
        "set gateway_connections.enabled=false to start without it",
    )


def default_factories() -> Mapping[str, GatewayFactory]:
    return {"simulator": simulator_factory, "home_assistant": home_assistant_factory}
