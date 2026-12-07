"""S2-09 HA-specific regression coverage at the adapter boundary (Level A).

These tests drive the real ``HomeAssistantGateway`` against a loopback ``MockHA`` through the
``build`` helper of ``test_s2_08_ha_dispatch``. The persistence failures are injected by wrapping
``control.store`` for one write; the rest of the store is the real in-memory store. The service
transmission count is the number of ``call_service`` frames that reached the mock HA.
"""

import asyncio
import contextlib
from datetime import UTC, datetime
from typing import Any

from ha_mock import MockHA
from test_s2_08_ha_dispatch import (
    OFF,
    ON,
    OWNER,
    build,
    light_event,
    result,
    service_calls,
    wait_ready,
)

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import IdempotencyConflictError

HOME = "home-ha"


def run(test) -> None:
    asyncio.run(asyncio.wait_for(test(), 30))


class FailingWrite:
    """Wraps the real store and fails exactly one ``save`` of the chosen status."""

    def __init__(self, inner: Any, status: CommandStatus) -> None:
        self._inner = inner
        self._status = status
        self.failed = False

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def save(self, record, **kwargs: Any):
        if record.status is self._status and not self.failed:
            self.failed = True
            raise RuntimeError("injected database write failure")
        return await self._inner.save(record, **kwargs)


async def until(predicate, seconds: float = 5.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    while not predicate():
        if loop.time() > deadline:
            raise AssertionError("expected state was not reached in time")
        await asyncio.sleep(0.01)


def ack_and_report(context_id: str):
    async def reply(mock: MockHA, ws, message) -> None:
        await ws.send(result(message, context_id=context_id))
        await mock.push(light_event(context_id, "off", datetime.now(UTC)))

    return reply


def test_concurrent_same_key_requests_create_one_command_and_one_transmission() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock)
            await gateway.start()
            await wait_ready(gateway)
            mock.on["call_service"] = ack_and_report("ctx-idem-1")

            first, second = await asyncio.gather(
                control.submit(OWNER, OFF, "key-idem-1"),
                control.submit(OWNER, OFF, "key-idem-1"),
            )
            assert first.id == second.id  # one command for both concurrent requests
            final = await control.wait_until_terminal(first.id, 5.0)
            assert final.status is CommandStatus.SUCCEEDED
            assert len(service_calls(mock)) == 1
            await gateway.stop()

    run(body)


def test_same_key_with_a_different_payload_is_refused_and_never_transmitted_again() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock)
            await gateway.start()
            await wait_ready(gateway)
            mock.on["call_service"] = ack_and_report("ctx-idem-2")

            record = await control.submit(OWNER, OFF, "key-idem-2")
            await control.wait_until_terminal(record.id, 5.0)
            try:
                await control.submit(OWNER, ON, "key-idem-2")  # same key, different value
            except IdempotencyConflictError as exc:
                assert exc.code == "IDEMPOTENCY_KEY_REUSED"
            else:
                raise AssertionError("a conflicting payload under the same key was accepted")
            assert len(service_calls(mock)) == 1
            await gateway.stop()

    run(body)


def test_database_failure_before_transmission_sends_no_service_call() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock)
            await gateway.start()
            await wait_ready(gateway)
            control.store = FailingWrite(control.store, CommandStatus.DISPATCHING)

            # The durable gate refuses the command: it never reaches HA.
            with contextlib.suppress(Exception):
                await control.submit(OWNER, OFF)
            await until(lambda: control.active_command_summaries(HOME) == [])
            assert service_calls(mock) == []  # no frame reached the mock HA
            assert control.store.failed
            await gateway.stop()

    run(body)


def test_database_failure_after_possible_transmission_is_not_a_second_send_or_a_false_failure() -> (
    None
):
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock)
            await gateway.start()
            await wait_ready(gateway)
            control.store = FailingWrite(control.store, CommandStatus.DISPATCHED)

            async def ack_only(mock_: MockHA, ws, message) -> None:
                # Acknowledged but never reported: the DISPATCHED row is the one that fails.
                await ws.send(result(message, context_id="ctx-after-db"))

            mock.on["call_service"] = ack_only

            record = await control.submit(OWNER, OFF)
            final = await control.wait_until_terminal(record.id, 5.0)
            assert control.store.failed
            # The frame reached HA: the outcome is unknown (TIMED_OUT), never a refusal (FAILED).
            assert final.status is CommandStatus.TIMED_OUT
            assert len(service_calls(mock)) == 1  # never resent after the failed write
            await gateway.stop()

    run(body)
