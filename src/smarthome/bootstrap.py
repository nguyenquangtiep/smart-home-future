"""Startup wiring: load the home configuration and build the control path from it (ADR 0006).

With a database the configuration comes from PostgreSQL and nothing else: an empty database or
invalid data stops the application with a clear message instead of falling back to the demo
home. Without a database (local/test only, enforced by ``Settings``) the demo home is held in
memory.

S2-05 (LLD P0-09 §3.2): gateways are built by a ``GatewaySupervisor`` from the database
configuration, inactive. ControlService is created next so its scoped listeners exist before any
gateway starts; unfinished commands are recovered (never resent), the realtime projection is
hydrated, and only then do the gateways start and synchronize under one shared budget. The
interrupted commands are reconciled against synchronized gateways only. ``api/main.py`` owns the
order and the cleanup of every acquired resource.
"""

from collections.abc import Mapping

from smarthome.control.events import EventSink
from smarthome.control.execution import ControlService
from smarthome.control.membership import MembershipSource, StaticMembershipSource
from smarthome.core.config import Settings
from smarthome.core.logging import get_logger
from smarthome.demo_home import INITIAL_STATE, build_demo_config
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.config import ConfigInvalidError
from smarthome.domain.models import HomeConfig, Member
from smarthome.gateway.endpoint import EndpointPolicy
from smarthome.gateway.factory import default_factories
from smarthome.gateway.ha.profiles import ProfileError, ProfileRegistry, load_profiles
from smarthome.gateway.ha.reload import ProfileReloader
from smarthome.gateway.ha.sink import HaMappingSink
from smarthome.gateway.lifecycle import (
    GatewayContext,
    GatewayFactory,
    GatewayFatalError,
    GatewayStatus,
    GatewaySupervisor,
)
from smarthome.gateway.secrets import SettingsSecretResolver
from smarthome.living_home import LIVING_INITIAL_STATE, build_living_config
from smarthome.persistence.base import CommandStore
from smarthome.persistence.config_store import (
    HomeConfigStore,
    MemoryHomeConfigStore,
    PostgresHomeConfigStore,
)
from smarthome.realtime.hub import EventHub
from smarthome.realtime.service import RealtimeService

logger = get_logger("bootstrap")


class StartupError(RuntimeError):
    """The application cannot start safely. The message says what to do."""


def memory_configs(settings: Settings) -> list[HomeConfig]:
    """Homes of an in-memory run (no database): the demo home, plus the simulated Living Home
    only when SMARTHOME_LIVING_HOME_ENABLED is set."""
    configs = [build_demo_config()[0]]
    if settings.living_home_enabled:
        configs.append(build_living_config()[0])
    return configs


def memory_members(settings: Settings) -> list[Member]:
    members = list(build_demo_config()[1])
    if settings.living_home_enabled:
        members += build_living_config()[1]
    return members


async def open_config_store(settings: Settings) -> HomeConfigStore:
    if settings.database_url is None:
        logger.warning("SMARTHOME_DATABASE_URL not set: using the in-memory demo home")
        return MemoryHomeConfigStore(memory_configs(settings))
    return await PostgresHomeConfigStore.open(settings.database_url.get_secret_value())


async def load_configs(config_store: HomeConfigStore) -> list[HomeConfig]:
    try:
        configs = await config_store.load_all()
    except ConfigInvalidError as exc:
        raise StartupError(f"the stored home configuration is invalid: {exc}") from exc
    if not configs:
        raise StartupError(
            "no home is configured in the database. Run "
            "`python -m smarthome.persistence seed-demo` (local/test only) or import a "
            "configuration, then start the application again."
        )
    return configs


def load_reliability_profiles(settings: Settings) -> ProfileRegistry:
    """The operator's reliability profiles (S2-07). Invalid or not allowed in this environment
    (e.g. a test profile outside tests) refuses startup instead of being ignored."""
    try:
        return load_profiles(settings.ha_profiles_file, environment=settings.environment)
    except ProfileError as exc:
        raise StartupError(f"reliability profiles: {exc}") from exc


def build_profile_reloader(
    settings: Settings,
    supervisor: GatewaySupervisor,
    control: ControlService,
    configs: list[HomeConfig],
) -> ProfileReloader | None:
    """Reloader for the configured profile file only (S2-09 F28). None when no file is set; the
    file path is never taken from a request, a message or the database."""
    if not settings.ha_profiles_file:
        return None
    registry = getattr(supervisor.context, "profiles", None)
    if not isinstance(registry, ProfileRegistry):
        registry = ProfileRegistry.empty(settings.environment)
    devices = [d for config in configs for d in config.devices]
    home_ids = [config.home.id for config in configs]

    def sinks() -> list[HaMappingSink]:
        return [
            g.sink
            for g in supervisor.instances.values()
            if isinstance(getattr(g, "sink", None), HaMappingSink)
        ]

    async def audit(action: str, detail: dict[str, object]) -> None:
        # A failed write must reach ProfileReloader, which reports RELOADED_UNAUDITED.
        if not await control.record_operator_event(home_ids, action, detail):
            raise RuntimeError("operator audit write failed")

    return ProfileReloader(
        path=settings.ha_profiles_file,
        environment=settings.environment,
        initial=registry,
        control=control,
        devices=devices,
        sinks=sinks,
        audit=audit,
    )


def _approved_profiles(
    supervisor: GatewaySupervisor, configs: list[HomeConfig]
) -> dict[tuple[str, CapabilityKind], str]:
    registry = getattr(supervisor.context, "profiles", None)
    if not isinstance(registry, ProfileRegistry):
        return {}
    return registry.approved(d for config in configs for d in config.devices)


def build_supervisor(
    settings: Settings,
    configs: list[HomeConfig],
    factories: Mapping[str, GatewayFactory] | None = None,
    **options: object,
) -> GatewaySupervisor:
    """Build inactive gateway instances from the database configuration (no network I/O).

    The kind stored in ``gateway_connections`` selects the factory; ``Settings.device_gateway``
    is never consulted. Raises StartupError for a fatal configuration or secret problem.
    """
    context = GatewayContext(
        settings=settings,
        secrets=SettingsSecretResolver.from_settings(settings),
        endpoints=EndpointPolicy.from_settings(settings),
        # Simulated initial state for simulated devices only; real gateways ignore it.
        initial_state={**INITIAL_STATE, **LIVING_INITIAL_STATE},
        profiles=load_reliability_profiles(settings),
    )
    supervisor = GatewaySupervisor(
        [gw for config in configs for gw in config.gateways],
        [d for config in configs for d in config.devices],
        default_factories() if factories is None else factories,
        context,
        **options,  # type: ignore[arg-type]
    )
    try:
        supervisor.build()
    except GatewayFatalError as exc:
        raise StartupError(str(exc)) from exc
    return supervisor


def build_control(
    settings: Settings,
    store: CommandStore,
    configs: list[HomeConfig],
    supervisor: GatewaySupervisor,
    membership: MembershipSource | None = None,
    event_sink: EventSink | None = None,
) -> ControlService:
    """Create ControlService over the supervisor's (inactive) gateways. Synchronous: its
    scoped report listeners are registered here, before any gateway starts."""
    if membership is None:
        membership = StaticMembershipSource(memory_members(settings))
    return ControlService(
        homes=[c.home for c in configs],
        members=[],
        membership=membership,
        devices=[d for config in configs for d in config.devices],
        gateways=supervisor.instances,
        store=store,
        verify_timeout_s=settings.verify_timeout_s,
        dispatch_timeout_s=settings.dispatch_timeout_s,
        confirmation_ttl_s=settings.confirmation_ttl_s,
        idempotency_ttl_s=settings.idempotency_ttl_s,
        clock_skew_s=settings.verification_clock_skew_s,
        event_sink=event_sink,
        gateway_available=supervisor.available,
        reliability_profiles=_approved_profiles(supervisor, configs),
    )


def connect_lifecycle(supervisor: GatewaySupervisor, control: ControlService) -> None:
    """From now on every lifecycle transition updates device connectivity and alerts. Called
    after the initial synchronization, so a gateway that is still connecting at the start is
    reported once (by ``report_unsynchronized``), not on every intermediate state."""

    def changed(status: GatewayStatus) -> None:
        control.gateway_status_changed(status.gateway_id, status.home_id, status.accepts_commands)

    supervisor.on_change = changed


def report_unsynchronized(supervisor: GatewaySupervisor, control: ControlService) -> None:
    """After the startup budget: enabled gateways that are not READY/DEGRADED are offline with
    a GATEWAY_OFFLINE alert. A disabled gateway is intentional, not a fault: its devices are
    offline and refuse commands, without an alert."""
    for status in supervisor.statuses():
        if status.accepts_commands:
            continue
        enabled = status.gateway_id in supervisor.instances
        control.gateway_status_changed(status.gateway_id, status.home_id, False, alert=enabled)


async def start_gateways(supervisor: GatewaySupervisor, control: ControlService) -> frozenset[str]:
    """Start and wait for the initial synchronization, then reconcile interrupted commands
    against the synchronized gateways only (others: STATE_UNKNOWN_AFTER_RESTART)."""
    try:
        synced = await supervisor.start_all()
    except GatewayFatalError as exc:
        raise StartupError(str(exc)) from exc
    report_unsynchronized(supervisor, control)
    connect_lifecycle(supervisor, control)
    await control.reconcile_interrupted(synced)
    return synced


async def build_realtime(
    hub: EventHub, control: ControlService, store: CommandStore, configs: list[HomeConfig]
) -> RealtimeService:
    """The realtime service bound to ControlService (not hydrated yet)."""
    return RealtimeService(hub, control, store, {c.home.id: c.version for c in configs})


async def hydrate_realtime(realtime: RealtimeService) -> None:
    """Hydrate every home's projection after recovery and before the gateways start (S2-02).

    The hub already received ControlService captures; a home that is not yet hydrated drops
    them on purpose, because hydration reads the runtime state that contains them. Reports of
    the initial gateway synchronization then reach hydrated projections as ordinary events. A
    home whose preload overflows or fails stays unavailable for realtime (REST keeps working)
    and is retried by the scheduler; nothing is truncated.
    """
    results = await realtime.hydrate_all()
    unavailable = sorted(home_id for home_id, ok in results.items() if not ok)
    if unavailable:
        logger.warning("realtime projection unavailable for %d home(s)", len(unavailable))
