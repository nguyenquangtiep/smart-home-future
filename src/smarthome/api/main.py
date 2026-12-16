"""FastAPI application entry point: ``uvicorn smarthome.api.main:app``."""

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from smarthome import __version__
from smarthome.agent.interactions import InteractionStore
from smarthome.agent.llm import build_provider
from smarthome.agent.quota import QuotaLimits, QuotaService, QuotaStore, quota_key
from smarthome.api.deps import get_graph
from smarthome.api.routes import (
    agent,
    ai_interactions,
    ai_quota,
    approvals,
    auth,
    health,
    homes,
    members,
    plans,
    preferences,
    scenes,
    simulator,
    stream,
)
from smarthome.api.routes.stream import StreamRegistry
from smarthome.api.security import authenticate_connection
from smarthome.api.security_headers import SecurityHeaders
from smarthome.api.standby import StartupGate
from smarthome.api.validation_errors import validation_body
from smarthome.api.ws_security import AUTHENTICATED_WS_ROUTES, WsAuthLimits, WsAuthService
from smarthome.auth import passwords
from smarthome.auth.demo_login import DemoLoginLimiter
from smarthome.auth.service import AuthService
from smarthome.auth.store import PostgresAuthStore
from smarthome.bootstrap import (
    build_control,
    build_profile_reloader,
    build_realtime,
    build_supervisor,
    hydrate_realtime,
    load_configs,
    open_config_store,
    start_gateways,
)
from smarthome.control.plans import PlanService, PlanStore
from smarthome.control.scenes import SceneRunStore, SceneService
from smarthome.core.config import Settings, get_settings
from smarthome.core.logging import configure_logging, get_logger
from smarthome.gateway.ha.reload import install_signal_trigger
from smarthome.gateway.lifecycle import GatewayFactory
from smarthome.persistence import migrate
from smarthome.persistence.base import CommandStore, InstanceLockError
from smarthome.persistence.postgres import connect
from smarthome.persistence.preference_store import PreferenceStore
from smarthome.persistence.seed import seed_public_demo
from smarthome.realtime.hub import EventHub

logger = get_logger("api")


class UTF8JSONResponse(JSONResponse):
    # Explicit charset so clients like Windows PowerShell 5.1 decode Vietnamese text correctly.
    media_type = "application/json; charset=utf-8"


async def open_store(settings: Settings) -> CommandStore:
    if settings.database_url is None:
        from smarthome.persistence.memory import MemoryCommandStore

        logger.warning("SMARTHOME_DATABASE_URL not set: commands and audit are NOT durable")
        return MemoryCommandStore()
    from smarthome.persistence.postgres import PostgresCommandStore

    return await PostgresCommandStore.open(settings.database_url.get_secret_value())


async def open_plan_store(settings: Settings) -> PlanStore:
    """Plans follow the command store: durable with a database, memory without one."""
    if settings.database_url is None:
        from smarthome.persistence.plan_store import MemoryPlanStore

        return MemoryPlanStore()
    from smarthome.persistence.plan_store import PostgresPlanStore

    return await PostgresPlanStore.open(settings.database_url.get_secret_value())


async def open_preference_store(settings: Settings) -> PreferenceStore:
    """Personal preferences follow the command store: durable with a database, memory without."""
    if settings.database_url is None:
        from smarthome.persistence.preference_store import MemoryPreferenceStore

        return MemoryPreferenceStore()
    from smarthome.persistence.preference_store import PostgresPreferenceStore

    return await PostgresPreferenceStore.open(settings.database_url.get_secret_value())


async def open_interaction_store(settings: Settings) -> InteractionStore:
    """AI interaction records follow the command store: durable with a database, memory without."""
    if settings.database_url is None:
        from smarthome.persistence.ai_interaction_store import MemoryInteractionStore

        return MemoryInteractionStore()
    from smarthome.persistence.ai_interaction_store import PostgresInteractionStore

    return await PostgresInteractionStore.open(settings.database_url.get_secret_value())


async def open_quota_store(settings: Settings) -> QuotaStore:
    """The AI quota ledger follows the command store: durable with a database, memory without
    (local development only; its counters are lost on restart)."""
    if settings.database_url is None:
        from smarthome.agent.quota import MemoryQuotaStore

        return MemoryQuotaStore()
    from smarthome.persistence.ai_quota_store import PostgresQuotaStore

    return await PostgresQuotaStore.open(settings.database_url.get_secret_value())


async def open_scene_store(settings: Settings) -> SceneRunStore:
    """Scenes follow the command store: durable with a database, memory without one."""
    if settings.database_url is None:
        from smarthome.persistence.scene_store import MemorySceneStore

        return MemorySceneStore()
    from smarthome.persistence.scene_store import PostgresSceneStore

    return await PostgresSceneStore.open(settings.database_url.get_secret_value())


STANDBY_POLL_S = 3.0


async def _lock_command_store(settings: Settings) -> CommandStore:
    """Open the command store and take the exclusive instance lock; raises InstanceLockError."""
    if settings.demo_seed_enabled:
        # The store refuses a schema older than the code, so a new demo database is upgraded
        # first. The upgrade is a no-op on a current schema, and both instances of a handover run
        # the same code, so it cannot change the schema under the other instance.
        await _upgrade_public_demo_schema(settings)
    store = await open_store(settings)
    try:
        await store.acquire_instance_lock()
    except BaseException:
        await store.close()
        raise
    return store


async def _try_lock_command_store(settings: Settings) -> CommandStore | None:
    """Like _lock_command_store, but None while another instance holds the lock."""
    try:
        return await _lock_command_store(settings)
    except InstanceLockError:
        return None


async def _wait_for_command_store(settings: Settings) -> CommandStore:
    """Standby: poll until the previous instance releases the lock, then return the store."""
    logger.info("standby: another instance holds the database; waiting to take over")
    while True:
        store = await _try_lock_command_store(settings)
        if store is not None:
            logger.info("standby: database instance lock acquired; starting")
            return store
        await asyncio.sleep(STANDBY_POLL_S)


async def _upgrade_public_demo_schema(settings: Settings) -> None:
    if settings.database_url is None:
        raise RuntimeError("the demo seed needs SMARTHOME_DATABASE_URL")
    dsn = settings.database_url.get_secret_value()

    def upgrade() -> list[int]:
        with connect(dsn) as conn:
            return migrate.upgrade(conn, None)

    applied = await asyncio.to_thread(upgrade)
    if applied:
        logger.info("public demo: applied migrations %s", applied)


async def _prepare_public_demo(settings: Settings, store: CommandStore) -> None:
    """Public demonstration only (SMARTHOME_DEMO_SEED_ENABLED): seed the simulated home while
    this instance holds the lock. Startup fails if the seed gates refuse."""
    outcome = await seed_public_demo(settings, lock_store=store)
    logger.info("public demo: seed=%s", outcome)


def _record_startup(app: FastAPI, task: "asyncio.Task[None]") -> None:
    if task.cancelled() or task.exception() is None:
        return
    # Only the exception type is logged: messages can carry configuration details.
    app.state.startup_error = type(task.exception()).__name__
    logger.error("startup failed: %s", app.state.startup_error)


def create_app(
    settings: Settings | None = None,
    *,
    gateway_factories: Mapping[str, GatewayFactory] | None = None,
    gateway_options: Mapping[str, object] | None = None,
) -> FastAPI:
    """``gateway_factories``/``gateway_options`` let tests inject fake managed gateways and a
    shorter startup budget; production uses the default factories (simulator, HA gate)."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        get_graph()  # compile once at startup
        passwords.configure(
            settings.argon2_max_concurrent, settings.argon2_max_pending, settings.argon2_wait_s
        )
        # Compute the dummy hash now, in a thread, not inside the first login on the event loop.
        await asyncio.to_thread(passwords.dummy_hash)
        app.state.startup_error = None
        # Standby is opt-in (SMARTHOME_STANDBY_ON_LOCK): Render starts the new instance before it
        # stops the old one. The process listens at once, answers /health with "standby", and
        # refuses everything else (see StartupGate) until it holds the instance lock.
        async with AsyncExitStack() as stack:
            locked = await _try_lock_command_store(settings) if settings.standby_on_lock else None
            if settings.standby_on_lock and locked is None:
                app.state.ready = False
                takeover = asyncio.create_task(
                    _take_over(app, settings, stack, gateway_factories, gateway_options)
                )
                takeover.add_done_callback(lambda task: _record_startup(app, task))
                try:
                    yield
                finally:
                    takeover.cancel()
                    with contextlib.suppress(asyncio.CancelledError, Exception):
                        await takeover
                return
            await _bring_up(app, settings, stack, gateway_factories, gateway_options, locked)
            yield

    async def _take_over(
        app: FastAPI,
        settings: Settings,
        stack: AsyncExitStack,
        gateway_factories: Mapping[str, GatewayFactory] | None,
        gateway_options: Mapping[str, object] | None,
    ) -> None:
        locked = await _wait_for_command_store(settings)
        await _bring_up(app, settings, stack, gateway_factories, gateway_options, locked)

    async def _bring_up(
        app: FastAPI,
        settings: Settings,
        stack: AsyncExitStack,
        gateway_factories: Mapping[str, GatewayFactory] | None,
        gateway_options: Mapping[str, object] | None,
        locked: CommandStore | None,
    ) -> None:
        # Exclusive ownership first: the old instance releases the lock when it stops, and
        # nothing of this instance is served before that. Startup recovery, the demo seed and
        # the schema upgrade all run under this lock.
        store = locked if locked is not None else await _lock_command_store(settings)
        stack.push_async_callback(store.close)
        if settings.demo_seed_enabled:
            await _prepare_public_demo(settings, store)
        config_store = await open_config_store(settings)
        stack.push_async_callback(config_store.close)
        membership = None
        if settings.database_url is not None:
            auth_store = await PostgresAuthStore.open(settings.database_url.get_secret_value())
            stack.push_async_callback(auth_store.close)
            app.state.auth = AuthService(auth_store, settings)
            membership = auth_store.membership_source()
        configs = await load_configs(config_store)
        hub = EventHub(settings.realtime_limits())
        app.state.hub = hub
        supervisor = build_supervisor(
            settings, configs, gateway_factories, **dict(gateway_options or {})
        )
        stack.push_async_callback(supervisor.stop_all)
        app.state.gateways = supervisor
        control = build_control(settings, store, configs, supervisor, membership, hub)
        stack.push_async_callback(control.shutdown)
        app.state.control = control
        recovered = await control.recover()  # never resent
        if recovered:
            logger.warning("recovered %d interrupted command(s)", len(recovered))
        scene_store = await open_scene_store(settings)
        stack.push_async_callback(scene_store.close)
        app.state.scene_store = scene_store  # read-only provenance lookup for command history
        app.state.scenes = SceneService(control, scene_store)
        interrupted_runs = await app.state.scenes.recover()  # closed, never resumed
        if interrupted_runs:
            logger.warning("closed %d interrupted scene run(s)", len(interrupted_runs))
        plan_store = await open_plan_store(settings)
        stack.push_async_callback(plan_store.close)
        preference_store = await open_preference_store(settings)
        stack.push_async_callback(preference_store.close)
        app.state.preferences = preference_store
        app.state.plans = PlanService(
            control,
            plan_store,
            preferences=preference_store,
            preference_retention_days=settings.ai_personalization_retention_days,
        )
        app.state.plan_store = plan_store  # read-only counts for the governance summary (G3)
        interaction_store = await open_interaction_store(settings)
        stack.push_async_callback(interaction_store.close)
        app.state.ai_interactions = interaction_store
        quota_store = await open_quota_store(settings)
        stack.push_async_callback(quota_store.close)
        app.state.quota = QuotaService(
            quota_store, QuotaLimits.from_settings(settings), key=quota_key(settings)
        )
        interrupted_plans = await app.state.plans.recover()  # closed, never resumed
        if interrupted_plans:
            logger.warning("closed %d interrupted plan run(s)", len(interrupted_plans))
        realtime = await build_realtime(hub, control, store, configs)
        stack.push_async_callback(realtime.stop)
        await hydrate_realtime(realtime)
        await start_gateways(supervisor, control)
        realtime.start()
        app.state.realtime = realtime
        reloader = build_profile_reloader(settings, supervisor, control, configs)
        if reloader is not None:
            app.state.profile_reloader = reloader
            loop = asyncio.get_running_loop()
            trigger = install_signal_trigger(loop, reloader)
            if trigger is not None:
                # Pushed after control.shutdown, so it runs first on exit: no reload is in
                # flight when the control service and the database close.
                stack.push_async_callback(trigger.close, 5.0)
        # WebSocket auth reuses the same AuthService and MembershipSource (S2-03).
        app.state.ws_auth.bind(app.state.auth, control.membership)
        stack.push_async_callback(app.state.streams.drain, 5.0)
        stack.push_async_callback(app.state.ws_auth.stop)
        app.state.ws_auth.start()
        stack.callback(supervisor.close_admission)
        stack.callback(control.close_admission)
        logger.info(
            "startup complete gateways=%s durable=%s",
            ",".join(f"{s.gateway_id}:{s.state.value}" for s in supervisor.statuses()),
            store.durable,
        )
        app.state.ready = True

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        default_response_class=UTF8JSONResponse,
        # Default-deny: every HTTP route needs a session unless it is on PUBLIC_ROUTES, every
        # WebSocket route must be in ws_routes and pass the S2-03 gate before accept.
        dependencies=[Depends(authenticate_connection)],
        # Interactive docs and the schema are for local/test only (ADR 0005).
        docs_url="/docs" if settings.permissive else None,
        redoc_url="/redoc" if settings.permissive else None,
        openapi_url="/openapi.json" if settings.permissive else None,
    )
    app.state.settings = settings
    # None unless live planning is configured (SMARTHOME_LLM_PROVIDER and SMARTHOME_LLM_API_KEY).
    app.state.planner_provider = build_provider(settings)
    app.state.ws_auth = WsAuthService(settings, WsAuthLimits.from_settings(settings))
    app.state.demo_limiter = DemoLoginLimiter(
        settings.demo_login_max_per_ip, settings.demo_login_window_s
    )
    # V5.0.3: planning requests per minute, per user or demo visitor and per network. Kept in
    # this process (single instance, ADR 0001); it does not replace the provider quota ledger.
    app.state.plan_limiter = DemoLoginLimiter(settings.ai_plan_requests_per_minute, 60.0)
    app.state.plan_network_limiter = DemoLoginLimiter(
        settings.ai_plan_requests_per_minute_network, 60.0
    )
    app.state.ws_routes = set(AUTHENTICATED_WS_ROUTES)  # only the S2-04 stream route
    app.state.streams = StreamRegistry()

    @app.exception_handler(passwords.HasherBusyError)
    async def hasher_busy(request: Request, exc: passwords.HasherBusyError) -> Response:
        # Same answer for every email and route: reveals nothing about accounts (R3).
        return UTF8JSONResponse(
            status_code=503,
            content={"detail": {"code": "AUTH_BUSY", "message": "Hệ thống đang bận, thử lại sau."}},
            headers={"Retry-After": "1"},
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> Response:
        # M-07: same 422 status and list-shaped detail, with localized messages and no echoed input.
        return UTF8JSONResponse(
            status_code=422,
            content=validation_body(exc.errors()),
        )

    app.state.auth = None  # set at startup when a database is configured
    if settings.trusted_proxy_ips:
        # Honour X-Forwarded-For/-Proto only from these proxies; nothing else reads them.
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=list(settings.trusted_proxy_ips))

    @app.middleware("http")
    async def access_log(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000
        # Path only (no query string, headers or body) to avoid leaking data.
        logger.info(
            "%s %s -> %d (%.1f ms)",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    app.add_middleware(StartupGate)
    # Added last so it is the outermost layer and also marks responses from the startup gate.
    app.add_middleware(SecurityHeaders)
    app.include_router(health.router)
    app.include_router(agent.router)
    app.include_router(ai_interactions.router)
    app.include_router(ai_quota.router)
    app.include_router(approvals.router)
    app.include_router(auth.router)
    app.include_router(homes.router)
    app.include_router(members.router)
    app.include_router(plans.router)
    app.include_router(preferences.router)
    app.include_router(scenes.router)
    app.include_router(stream.router)
    if settings.permissive:
        app.include_router(simulator.router)
    if settings.web_dist_dir:
        # Same origin for the built UI. Mounted after every API router and it serves files only:
        # an unknown /api path is a 404, never the HTML shell. Static files carry no data.
        app.mount("/", StaticFiles(directory=settings.web_dist_dir, html=True), name="web")
    return app


app = create_app()
