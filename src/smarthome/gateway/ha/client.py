"""Secure Home Assistant WebSocket connection and one protocol session per epoch (S2-06).

Connection establishment (F14, ADR 0009) — ``open_connection``:

1. ``EndpointPolicy.resolve_pinned`` resolves the configured host again for *this* attempt and
   checks every address (allowlisted networks; loopback only for the plaintext local/test
   exception).
2. The client opens its own TCP socket to one of those validated IP addresses. The library never
   resolves the name itself, so a DNS answer cannot change between the check and the connect.
3. ``websockets`` (17.x, asyncio implementation) receives the connected socket (``sock=``) with
   ``server_hostname`` = the configured host, so TLS verifies the certificate and hostname
   against the configured name, and the ``Host`` header carries the configured name. Proxies are
   disabled (``proxy=None``: ``HTTPS_PROXY``/``ALL_PROXY`` are ignored), compression is off, the
   library keepalive is off (HA application ping/pong is the single heartbeat), messages are
   limited to 4 MiB and the library receive queue to 16 frames. With a preconnected socket the
   library refuses every redirect; the refusal is classified ``ENDPOINT_REJECTED`` (fatal).
4. Everything (DNS, TCP, TLS, WebSocket upgrade) shares one connect deadline (5 s default).
   On failure or cancellation the socket is closed. The token is only sent by
   ``HaSession.authenticate`` after all of this succeeded.

A cancelled DNS lookup cannot stop ``getaddrinfo`` in its worker thread: the result is simply
discarded and never used.

``HaSession`` owns one connection epoch: authentication (each step bounded), a single receive
loop (the only ``recv()`` caller), the epoch-scoped ``RequestRegistry`` and the subscription id.
State events are handed synchronously to ``on_event``; the loop never awaits report processing,
so request results are routed even while reports are slow.

Receipt (F19): the receive loop stamps every frame (ingress sequence, wall clock, monotonic
clock) immediately after ``recv()``, before routing it to a future or handing it to
``on_event``. A result read late by its caller keeps the time it actually arrived, and its
sequence orders it correctly against the events received around it.

Deadlines (F18): every request has one absolute monotonic deadline. Sending and waiting for the
reply share it; a request whose remaining time is already exhausted is not sent at all, and a
request that may have reached the peer is never resent automatically.
"""

import asyncio
import json
import logging
import socket
import ssl
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import SecretStr
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus

from smarthome.core.logging import get_logger
from smarthome.domain.state import utc_now
from smarthome.gateway.endpoint import EndpointPolicy, EndpointPolicyError, Resolver
from smarthome.gateway.ha import protocol
from smarthome.gateway.ha.protocol import (
    AuthRejected,
    ProtocolError,
    Receipt,
    Reply,
    RequestError,
    RequestRegistry,
)
from smarthome.gateway.lifecycle import GatewayFailure

logger = get_logger("gateway.ha.client")

# websockets logs frames at DEBUG. Its logger is pinned at ERROR so an application set to DEBUG
# can never write authentication frames or state payloads to the log.
_WIRE_LOGGER = logging.getLogger("smarthome.gateway.ha.wire")
_WIRE_LOGGER.setLevel(logging.ERROR)

LIBRARY_RECEIVE_QUEUE = 16  # frames buffered by websockets before TCP back-pressure
CLOSE_TIMEOUT_S = 2.0
_REDIRECT_STATUSES = frozenset({300, 301, 302, 303, 307, 308})


class EpochFailure(Exception):
    """This connection epoch ended. ``fatal`` = no automatic retry (AUTH_FAILED/FAILED)."""

    def __init__(self, failure: GatewayFailure, *, fatal: bool = False) -> None:
        self.failure = failure
        self.fatal = fatal
        super().__init__(failure.value)


FATAL_AUTH = frozenset({GatewayFailure.AUTH_INVALID, GatewayFailure.SUBSCRIPTION_UNAUTHORIZED})


# ---- secure connection ---------------------------------------------------------------------


@dataclass(frozen=True)
class ConnectOptions:
    timeout_s: float = 5.0
    max_message_bytes: int = protocol.MAX_MESSAGE_BYTES


def _redirect_in(exc: BaseException | None) -> bool:
    seen = 0
    while exc is not None and seen < 4:
        if isinstance(exc, InvalidStatus) and exc.response.status_code in _REDIRECT_STATUSES:
            return True
        exc = exc.__cause__ or exc.__context__
        seen += 1
    return False


def classify_connect_error(exc: BaseException) -> EpochFailure:
    """Map a connection failure to a fixed failure code and its retry class (F16)."""
    if isinstance(exc, EpochFailure):
        return exc
    if isinstance(exc, EndpointPolicyError):
        if exc.code == "ADDRESS_NONE":
            return EpochFailure(GatewayFailure.NETWORK_UNAVAILABLE)
        return EpochFailure(GatewayFailure.ENDPOINT_REJECTED, fatal=True)
    if isinstance(exc, ssl.SSLCertVerificationError):
        return EpochFailure(GatewayFailure.TLS_CERT_INVALID, fatal=True)
    if _redirect_in(exc):
        return EpochFailure(GatewayFailure.ENDPOINT_REJECTED, fatal=True)
    if isinstance(exc, TimeoutError):
        return EpochFailure(GatewayFailure.CONNECT_TIMEOUT)
    if isinstance(exc, InvalidStatus) and exc.response.status_code >= 500:
        # The TLS proxy or Home Assistant answers 5xx while Home Assistant restarts. That is a
        # transient outage: retry it, and never count it as an incompatible protocol, which would
        # stop the gateway for good after a few attempts (Level B finding, 2026-12-08).
        return EpochFailure(GatewayFailure.NETWORK_UNAVAILABLE)
    if isinstance(exc, InvalidHandshake):
        return EpochFailure(GatewayFailure.PROTOCOL_ERROR)
    if isinstance(exc, OSError):  # refused, unreachable, reset, DNS failure, TLS alert
        return EpochFailure(GatewayFailure.NETWORK_UNAVAILABLE)
    return EpochFailure(GatewayFailure.PROTOCOL_ERROR)


async def _tcp_connect(addresses: Sequence[Any], port: int, deadline: float) -> socket.socket:
    loop = asyncio.get_running_loop()
    last: BaseException | None = None
    for ip in addresses:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        family = socket.AF_INET6 if ip.version == 6 else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
        try:
            sock.setblocking(False)
            await asyncio.wait_for(loop.sock_connect(sock, (str(ip), port)), remaining)
            return sock
        except (OSError, TimeoutError) as exc:
            sock.close()
            last = exc
        except BaseException:
            sock.close()
            raise
    if last is None:
        raise TimeoutError("connect deadline reached")
    raise last


async def open_connection(
    policy: EndpointPolicy,
    endpoint: Any,
    tls: ssl.SSLContext | None,
    options: ConnectOptions,
    *,
    resolver: Resolver | None = None,
) -> ClientConnection:
    """Resolve, validate, connect to a validated address and upgrade, under one deadline."""
    deadline = time.monotonic() + options.timeout_s
    pinned = await asyncio.wait_for(
        policy.resolve_pinned(endpoint, resolver), max(0.0, deadline - time.monotonic())
    )
    sock = await _tcp_connect(pinned.addresses, endpoint.port, deadline)
    try:
        kwargs: dict[str, Any] = {}
        if endpoint.tls:
            if tls is None:
                raise EpochFailure(GatewayFailure.TLS_CONFIG_INVALID, fatal=True)
            kwargs = {"ssl": tls, "server_hostname": pinned.server_hostname}
        remaining = max(0.0, deadline - time.monotonic())
        return await asyncio.wait_for(
            connect(
                endpoint.websocket_url,
                sock=sock,
                proxy=None,
                compression=None,
                ping_interval=None,
                ping_timeout=None,
                close_timeout=CLOSE_TIMEOUT_S,
                open_timeout=None,  # the shared deadline above bounds the upgrade
                max_size=options.max_message_bytes,
                max_queue=LIBRARY_RECEIVE_QUEUE,
                user_agent_header=None,
                logger=_WIRE_LOGGER,
                **kwargs,
            ),
            remaining,
        )
    except BaseException:
        sock.close()
        raise


# ---- one protocol session (epoch) ----------------------------------------------------------


EventHandler = Callable[[dict[str, Any], int, Receipt], None]
_TEMPERATURE_UNITS = frozenset({"°C", "°F"})


def remaining(deadline: float) -> float:
    """Seconds left until the monotonic ``deadline`` (never negative)."""
    return max(0.0, deadline - time.monotonic())


class TransmissionRefused(Exception):
    """Raised by the transmission boundary before any frame is written (S2-09 F25).

    A refusal here is definite: nothing reached the socket, so the caller may finish the command
    as rejected. It is never an outcome-unknown error."""


class HaSession:
    """One authenticated connection epoch. Created per connection, never reused."""

    def __init__(
        self,
        ws: Any,
        epoch: int,
        *,
        on_event: EventHandler,
        on_fail: Callable[[EpochFailure], None] | None = None,
        max_pending: int = protocol.MAX_PENDING_REQUESTS,
        clock: Callable[[], datetime] = utc_now,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ws = ws
        self.epoch = epoch
        self.registry = RequestRegistry(epoch, max_pending)
        self._on_fail = on_fail
        # Serializes frame writes of this epoch: the transmission boundary runs inside the lock,
        # immediately before ``ws.send``, so a gate can never open for a write that waits here.
        self._send_lock = asyncio.Lock()
        self.subscription_id: int | None = None
        self.ha_version: str | None = None
        self._on_event = on_event
        self._reader: asyncio.Task[None] | None = None
        self.failure: EpochFailure | None = None
        self.failed = asyncio.Event()
        self.ignored_events = 0
        self.receive_loops_started = 0
        self._clock = clock
        self._mono = monotonic
        self._ingress_seq = 0

    def _stamp(self) -> Receipt:
        self._ingress_seq += 1
        return Receipt(self._ingress_seq, self._clock(), self._mono())

    @property
    def ingress_seq(self) -> int:
        """The last ingress sequence of this epoch (the baseline of a transmission, F22)."""
        return self._ingress_seq

    # -- authentication (before the receive loop) --

    async def _recv_handshake(self, timeout: float) -> dict[str, Any]:
        try:
            raw = await asyncio.wait_for(self.ws.recv(), timeout)
        except TimeoutError:
            raise EpochFailure(GatewayFailure.AUTH_TIMEOUT) from None
        except ConnectionClosed:
            raise EpochFailure(GatewayFailure.CONNECTION_LOST) from None
        try:
            return protocol.parse_message(raw)
        except ProtocolError:
            raise EpochFailure(GatewayFailure.PROTOCOL_ERROR) from None

    async def authenticate(self, token: SecretStr, step_timeout: float) -> str | None:
        """``auth_required`` → ``auth`` → ``auth_ok``; each receive bounded by ``step_timeout``."""
        try:
            protocol.expect_auth_required(await self._recv_handshake(step_timeout))
            try:
                await asyncio.wait_for(self.ws.send(protocol.auth_message(token)), step_timeout)
            except TimeoutError:
                raise EpochFailure(GatewayFailure.AUTH_TIMEOUT) from None
            except ConnectionClosed:
                raise EpochFailure(GatewayFailure.CONNECTION_LOST) from None
            self.ha_version = protocol.expect_auth_result(await self._recv_handshake(step_timeout))
        except AuthRejected:
            raise EpochFailure(GatewayFailure.AUTH_INVALID, fatal=True) from None
        except ProtocolError:
            raise EpochFailure(GatewayFailure.PROTOCOL_ERROR) from None
        return self.ha_version

    # -- single receive loop --

    def start_receiving(self) -> None:
        if self._reader is not None:
            raise RuntimeError("the receive loop of an epoch starts once")
        self.receive_loops_started += 1
        self._reader = asyncio.ensure_future(self._receive_loop())

    async def _receive_loop(self) -> None:
        try:
            while True:
                raw = await self.ws.recv()
                receipt = self._stamp()  # F19: ingress, before routing or any await
                size = len(raw)
                message = protocol.parse_message(raw)
                kind = message["type"]
                if kind == "event":
                    sub = self.subscription_id
                    if sub is not None and message.get("id") == sub:
                        self._on_event(message, size, receipt)
                    else:
                        self.ignored_events += 1
                elif kind in ("result", "pong"):
                    self.registry.route(message, size, receipt)
                else:
                    self.ignored_events += 1  # unknown message type: ignored, counted
        except asyncio.CancelledError:
            raise
        except ConnectionClosed as exc:
            # 1009: the library refused a message above the 4 MiB limit.
            too_big = exc.sent is not None and exc.sent.code == 1009
            code = GatewayFailure.BUFFER_OVERFLOW if too_big else GatewayFailure.CONNECTION_LOST
            self.fail(EpochFailure(code))
        except ProtocolError:
            self.fail(EpochFailure(GatewayFailure.PROTOCOL_ERROR))
        except EpochFailure as exc:
            self.fail(exc)
        except Exception as exc:  # defect: fail the epoch, never continue silently
            logger.error("HA_RECEIVE_FAILED type=%s", type(exc).__name__)
            self.fail(EpochFailure(GatewayFailure.PROTOCOL_ERROR))

    def fail(self, failure: EpochFailure) -> None:
        """End the epoch: first failure wins. The failure is published synchronously (S2-09 F27):
        the owner's callback invalidates the epoch before any other coroutine can run, and only
        then are pending requests failed and waiters woken."""
        if self.failure is not None:
            self.failed.set()
            return
        self.failure = failure
        if self._on_fail is not None:
            self._on_fail(failure)
        self.registry.fail_all(failure)
        self.failed.set()

    # -- requests --

    async def _transmit(self, frame: str, prepare: Callable[[], None] | None) -> None:
        """The controlled transmission path. Lock acquisition is the only await before the gate;
        the gate (``prepare``) and the frame write follow without an await in between."""
        async with self._send_lock:
            if self.failure is not None:
                raise TransmissionRefused("SESSION_FAILED")
            if prepare is not None:
                prepare()  # may raise TransmissionRefused; opens the verification gate
            await self.ws.send(frame)

    async def request(
        self,
        payload: dict[str, Any],
        *,
        expect: str,
        timeout: float | None = None,
        deadline: float | None = None,
        prepare: Callable[[], None] | None = None,
    ) -> Reply | None:
        """Send one command; only the receive loop reads its reply. Raises RequestError
        (``REQUEST_TIMEOUT``, allowlisted HA code, ``REGISTRY_FULL``) or EpochFailure.

        F18: ``deadline`` (monotonic) or ``timeout`` (converted to a deadline once) bounds the
        whole operation: send and reply wait share it. Nothing is sent when no time is left;
        a request that may have been delivered is never resent."""
        if self.failure is not None:
            raise self.failure
        if deadline is None:
            deadline = time.monotonic() + (timeout if timeout is not None else 0.0)
        if remaining(deadline) <= 0:
            raise RequestError("REQUEST_TIMEOUT")  # exhausted before sending: nothing sent
        request_id, future = self.registry.open(expect)
        try:
            await asyncio.wait_for(
                self._transmit(json.dumps({**payload, "id": request_id}), prepare),
                remaining(deadline),
            )
            reply = await asyncio.wait_for(future, remaining(deadline))
        except TransmissionRefused:
            raise  # refused before the frame: definite, never an unknown outcome
        except TimeoutError:
            raise RequestError("REQUEST_TIMEOUT") from None
        except ConnectionClosed:
            self.fail(EpochFailure(GatewayFailure.CONNECTION_LOST))
            raise self.failure from None  # type: ignore[misc]
        finally:
            self.registry.discard(request_id)
        if expect == "pong":
            return None
        return reply

    async def subscribe_state_changed(
        self, timeout: float | None = None, *, deadline: float | None = None
    ) -> int:
        """Subscribe before ``get_states``. The id is registered before sending so an event can
        never arrive for an unknown subscription. Send and acknowledgement share one deadline."""
        if self.failure is not None:
            raise self.failure
        if deadline is None:
            deadline = time.monotonic() + (timeout if timeout is not None else 0.0)
        if remaining(deadline) <= 0:
            raise EpochFailure(GatewayFailure.SYNC_TIMEOUT)
        request_id, future = self.registry.open("result")
        self.subscription_id = request_id
        payload = {"id": request_id, "type": "subscribe_events", "event_type": "state_changed"}
        try:
            await asyncio.wait_for(self.ws.send(json.dumps(payload)), remaining(deadline))
            reply = await asyncio.wait_for(future, remaining(deadline))
        except TimeoutError:
            raise EpochFailure(GatewayFailure.SYNC_TIMEOUT) from None
        except ConnectionClosed:
            raise EpochFailure(GatewayFailure.CONNECTION_LOST) from None
        finally:
            self.registry.discard(request_id)
        try:
            protocol.result_payload(reply.message)
        except RequestError as exc:
            if exc.code in ("unauthorized", "not_allowed"):
                raise EpochFailure(GatewayFailure.SUBSCRIPTION_UNAUTHORIZED, fatal=True) from None
            raise EpochFailure(GatewayFailure.REQUEST_FAILED) from None
        except ProtocolError:
            raise EpochFailure(GatewayFailure.PROTOCOL_ERROR) from None
        return request_id

    async def get_states(
        self, timeout: float | None = None, *, deadline: float | None = None
    ) -> tuple[Any, int, Receipt | None]:
        """``get_states`` result, its size and the receipt of the frame that carried it."""
        try:
            reply = await self.request(
                {"type": "get_states"}, expect="result", timeout=timeout, deadline=deadline
            )
            assert reply is not None
            return protocol.result_payload(reply.message), reply.size, reply.receipt
        except RequestError as exc:
            code = (
                GatewayFailure.SYNC_TIMEOUT
                if exc.code == "REQUEST_TIMEOUT"
                else GatewayFailure.REQUEST_FAILED
            )
            raise EpochFailure(code) from None
        except ProtocolError:
            raise EpochFailure(GatewayFailure.PROTOCOL_ERROR) from None

    async def get_temperature_unit(self, *, deadline: float) -> str | None:
        """``get_config`` → ``unit_system.temperature`` ("°C"/"°F"). None when the server
        refuses, answers something else or the deadline is exhausted: climate temperatures are
        then left unmapped instead of guessing a unit. A lost connection still ends the epoch."""
        try:
            reply = await self.request({"type": "get_config"}, expect="result", deadline=deadline)
            assert reply is not None
            result = protocol.result_payload(reply.message)
        except (RequestError, ProtocolError):
            return None
        units = result.get("unit_system") if isinstance(result, dict) else None
        unit = units.get("temperature") if isinstance(units, dict) else None
        return unit if isinstance(unit, str) and unit in _TEMPERATURE_UNITS else None

    async def ping(self, timeout: float) -> None:
        """HA application ping; the reply must be ``pong`` with the same id. Transport liveness
        only: says nothing about devices, capability freshness or command execution."""
        try:
            await self.request({"type": "ping"}, expect="pong", timeout=timeout)
        except RequestError:
            raise EpochFailure(GatewayFailure.PONG_TIMEOUT) from None

    async def call_service(
        self,
        domain: str,
        service: str,
        entity_id: str,
        service_data: dict[str, Any],
        timeout: float,
        *,
        prepare: Callable[[], None] | None = None,
    ) -> str | None:
        """Send one ``call_service`` frame. ``prepare`` is the transmission gate: it runs inside
        the send lock immediately before the frame is written, and may raise TransmissionRefused.
        Returns the result context id. An ACK is *not* verification (S2-08)."""
        reply = await self.request(
            {
                "type": "call_service",
                "domain": domain,
                "service": service,
                "target": {"entity_id": entity_id},
                "service_data": service_data,
            },
            expect="result",
            timeout=timeout,
            prepare=prepare,
        )
        assert reply is not None
        result = protocol.result_payload(reply.message)
        context = result.get("context") if isinstance(result, dict) else None
        context_id = context.get("id") if isinstance(context, dict) else None
        return context_id if isinstance(context_id, str) and len(context_id) <= 64 else None

    # -- close --

    async def close(self) -> None:
        """Idempotent: stop the receive loop, fail pending requests, close the socket."""
        if self.failure is None:
            self.fail(EpochFailure(GatewayFailure.CONNECTION_LOST))
        reader, self._reader = self._reader, None
        if reader is not None:
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
        try:
            await asyncio.wait_for(self.ws.close(), CLOSE_TIMEOUT_S + 0.5)
        except (TimeoutError, OSError, ConnectionClosed):
            pass
        finally:
            transport = getattr(self.ws, "transport", None)
            if transport is not None and not transport.is_closing():
                transport.abort()
