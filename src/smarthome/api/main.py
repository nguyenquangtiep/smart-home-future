"""FastAPI application entry point: ``uvicorn smarthome.api.main:app``."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from smarthome import __version__
from smarthome.api.deps import get_graph
from smarthome.api.routes import agent, auth, health, homes, members, simulator, stream
from smarthome.api.routes.stream import StreamRegistry
from smarthome.api.security import authenticate_connection
from smarthome.api.ws_security import AUTHENTICATED_WS_ROUTES, WsAuthLimits, WsAuthService
from smarthome.auth import passwords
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
from smarthome.core.config import Settings, get_settings
from smarthome.core.logging import configure_logging, get_logger
from smarthome.gateway.ha.reload import install_signal_trigger
from smarthome.gateway.lifecycle import GatewayFactory
from smarthome.persistence.base import CommandStore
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
        # F12: every resource is registered for cleanup the moment it exists, so a failure in
        # any later step releases exactly what was acquired, once, in reverse order. The stack
        # also fixes the shutdown order (LLD P0-09 §3.2): refuse commands -> close browser
        # streams -> stop the scheduler -> stop control tasks and report intake -> stop and join
        # gateways -> close the auth, configuration and command stores (the instance lock last).
        async with AsyncExitStack() as stack:
            store = await open_store(settings)
            stack.push_async_callback(store.close)
            config_store = await open_config_store(settings)
            stack.push_async_callback(config_store.close)
            membership = None
            if settings.database_url is not None:
                auth_store = await PostgresAuthStore.open(settings.database_url.get_secret_value())
                stack.push_async_callback(auth_store.close)
                app.state.auth = AuthService(auth_store, settings)
                membership = auth_store.membership_source()
            # Startup recovery marks unfinished commands INTERRUPTED; only safe if no other
            # instance is running against the same database. Released when the store closes.
            await store.acquire_instance_lock()
            configs = await load_configs(config_store)
            # The hub exists before ControlService so every capture has a sink (S2-02).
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
            yield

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
    app.state.ws_auth = WsAuthService(settings, WsAuthLimits.from_settings(settings))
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

    app.include_router(health.router)
    app.include_router(agent.router)
    app.include_router(auth.router)
    app.include_router(homes.router)
    app.include_router(members.router)
    app.include_router(stream.router)
    if settings.permissive:
        app.include_router(simulator.router)
    if settings.web_dist_dir:
        # Same origin for the built UI. Mounted after every API router and it serves files only:
        # an unknown /api path is a 404, never the HTML shell. Static files carry no data.
        app.mount("/", StaticFiles(directory=settings.web_dist_dir, html=True), name="web")
    return app


app = create_app()
