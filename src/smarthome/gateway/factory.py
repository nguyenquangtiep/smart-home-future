"""Gateway factories selected by ``GatewayConnection.kind`` from the database (S2-05).

* ``simulator``: a ``SimulatorGateway`` bound to its configured gateway id, with the simulated
  initial state of its own devices only.
* ``home_assistant``: the configuration is checked completely (endpoint policy, TLS context,
  exact secret reference bound to this gateway, secret present), then an *inactive*
  ``HomeAssistantGateway`` (S2-06 protocol client) with the S2-07 mapping sink (configured
  devices of this gateway only, reliability profiles from the context) is returned. The
  factory opens nothing: the supervisor starts it. The simulator is never used as a fallback.

Tests inject their own factories (fake managed gateways) through ``create_app``.
"""

import ssl
from collections.abc import Mapping, Sequence

from pydantic import SecretStr

from smarthome.domain.models import Device, GatewayConnection
from smarthome.gateway.endpoint import EndpointPolicy, EndpointPolicyError, ValidatedEndpoint
from smarthome.gateway.ha.gateway import HaTimeouts, HomeAssistantGateway, ReconnectPolicy
from smarthome.gateway.ha.profiles import ProfileRegistry
from smarthome.gateway.ha.sink import HaMappingSink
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


def check_home_assistant(
    conn: GatewayConnection, context: GatewayContext
) -> tuple[ValidatedEndpoint, ssl.SSLContext | None, SecretStr]:
    """Every startup gate of an enabled Home Assistant gateway (raises GatewayFatalError)."""
    policy = context.endpoints
    if not isinstance(policy, EndpointPolicy):
        raise GatewayFatalError(conn.id, GatewayFailure.CONFIG_INVALID, "no endpoint policy")
    try:
        endpoint = policy.validate_url(conn.url)
        tls = policy.tls_context() if endpoint.tls else None
    except EndpointPolicyError as exc:
        failure = (
            GatewayFailure.TLS_CONFIG_INVALID
            if exc.code.startswith("CA_FILE")
            else GatewayFailure.URL_REJECTED
        )
        raise GatewayFatalError(conn.id, failure, f"{exc.code}: {exc.detail}") from None
    try:
        token = context.secrets.resolve(conn)  # type: ignore[attr-defined]
    except SecretRefError as exc:
        failure = GatewayFailure.__members__.get(exc.code, GatewayFailure.SECRET_MISSING)
        raise GatewayFatalError(conn.id, failure, exc.detail) from None
    return endpoint, tls, token


def home_assistant_factory(
    conn: GatewayConnection, devices: Sequence[Device], context: GatewayContext
) -> ManagedGateway:
    endpoint, tls, token = check_home_assistant(conn, context)
    profiles = context.profiles if isinstance(context.profiles, ProfileRegistry) else None
    return HomeAssistantGateway(
        conn,
        devices,
        policy=context.endpoints,  # type: ignore[arg-type]
        endpoint=endpoint,
        token=token,
        tls=tls,
        timeouts=HaTimeouts.from_settings(context.settings),
        sink=HaMappingSink(conn, devices, profiles=profiles),
        reconnect=ReconnectPolicy(
            max_delay_s=float(getattr(context.settings, "ha_reconnect_max_delay_s", 60.0))
        ),
    )


def default_factories() -> Mapping[str, GatewayFactory]:
    return {"simulator": simulator_factory, "home_assistant": home_assistant_factory}
