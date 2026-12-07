"""S2-09 F25 and F27 against the real HA gateway and an isolated loopback mock HA server.

* F27: a dropped connection is published to the lifecycle listeners synchronously, while the
  failed session is already marked; queued reports of the failed epoch never reach the sink.
* F25: a command that waits for the session send lock is refused, with no service frame, when the
  profile is revoked or the gateway stops before the frame is written.

Synthetic light entity, test-scope profile, loopback sockets only. Nothing here touches a device.
"""

import asyncio

from ha_home import DEVICES, all_devices, connection, profile, registry
from ha_mock import MockHA, state_changed
from test_s2_08_ha_dispatch import OFF, OWNER, build, run, service_calls, wait_ready
from test_s2_ha_client import build as build_gateway

from smarthome.control.commands import CommandStatus
from smarthome.gateway.ha.client import EpochFailure
from smarthome.gateway.ha.gateway import HomeAssistantGateway
from smarthome.gateway.ha.sink import HaMappingSink
from smarthome.gateway.lifecycle import GatewayFailure
from smarthome.gateway.lifecycle import GatewayState as S

LIGHT = DEVICES["light"]


def test_dropped_connection_is_published_before_the_session_resumes() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, _control, _events = build(mock)
            seen: list[tuple[S, bool]] = []

            def listener(state: S, failure) -> None:
                session = gateway._session
                seen.append((state, session is not None and session.failure is not None))

            gateway.lifecycle.watch(listener)
            await gateway.start()
            await wait_ready(gateway)
            await mock.drop_all()
            for _ in range(200):
                if any(state is S.BACKOFF for state, _ in seen):
                    break
                await asyncio.sleep(0.01)
            backoff = [failed for state, failed in seen if state is S.BACKOFF]
            assert backoff, "the lifecycle never published BACKOFF"
            # The very first BACKOFF notification already saw the failed session: the epoch was
            # invalidated at the failure, not after the run loop resumed.
            assert backoff[0] is True
            await gateway.stop()

    run(body)


def test_reports_queued_before_an_epoch_failure_never_reach_the_sink() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            release = asyncio.Event()
            applied: list[str] = []

            class Slow(HaMappingSink):
                async def apply_change(self, change) -> None:
                    applied.append(change.entity_id)
                    await release.wait()

            sink = Slow(connection(), all_devices(), profiles=registry(profile(LIGHT)))
            gateway = build_gateway(mock, sink=sink)
            await gateway.start()
            await wait_ready(gateway)
            for i in range(3):  # the first one blocks the worker; two stay queued
                stamp = f"2026-12-07T09:00:{i:02d}+00:00"
                await mock.push(
                    lambda sub, i=i, stamp=stamp: state_changed(
                        sub, "light.living", _light(str(i), stamp), stamp
                    )
                )
            for _ in range(200):
                if applied:
                    break
                await asyncio.sleep(0.01)
            await mock.drop_all()  # the epoch fails while two reports are still queued
            for _ in range(200):
                if gateway.lifecycle.state is S.BACKOFF:
                    break
                await asyncio.sleep(0.01)
            release.set()
            await asyncio.sleep(0.1)
            # Only the report already inside the sink when the epoch failed was ever applied.
            assert len(applied) == 1
            assert gateway.stale_reports_dropped >= 2
            await gateway.stop()

    run(body)


def _light(state: str, stamp: str) -> dict:
    from ha_mock import entity

    return entity(
        "light.living",
        "on" if state == "0" else "off",
        stamp,
        brightness=128,
        supported_color_modes=["brightness"],
        color_mode="brightness",
    )


def test_profile_revoked_while_waiting_for_the_send_lock_sends_nothing() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _events = build(mock)
            await gateway.start()
            await wait_ready(gateway)
            session = gateway._session
            assert session is not None
            await session._send_lock.acquire()  # another frame of this epoch is being written
            try:
                submitted = asyncio.ensure_future(control.submit(OWNER, OFF))
                for _ in range(200):
                    if control._pending:
                        break
                    await asyncio.sleep(0.005)
                control.set_reliability_profiles({})  # trust is withdrawn while the command waits
            finally:
                session._send_lock.release()
            record = await asyncio.wait_for(submitted, 5)
            assert record.status is CommandStatus.REJECTED
            assert "TRANSMISSION_REFUSED" in [r.code for r in record.reasons]
            assert service_calls(mock) == []  # the refusal happened before any frame
            await gateway.stop()

    run(body)


def test_gateway_stop_while_a_command_waits_for_the_send_lock_refuses_it() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _events = build(mock)
            await gateway.start()
            await wait_ready(gateway)
            session = gateway._session
            assert session is not None
            await session._send_lock.acquire()
            try:
                submitted = asyncio.ensure_future(control.submit(OWNER, OFF))
                for _ in range(200):
                    if control._pending:
                        break
                    await asyncio.sleep(0.005)
                stopping = asyncio.ensure_future(gateway.stop())
                await asyncio.sleep(0.02)
            finally:
                session._send_lock.release()
            record = await asyncio.wait_for(submitted, 5)
            await asyncio.wait_for(stopping, 5)
            assert record.status in (CommandStatus.REJECTED, CommandStatus.FAILED)
            assert service_calls(mock) == []  # shutdown admission refused the frame

    run(body)


def test_failure_publishes_backoff_before_any_other_coroutine_runs() -> None:
    """Strict form of F27: the lifecycle leaves the connected states inside ``session.fail``
    itself, with no await in between. The run loop's later bookkeeping is not what closes the
    gate."""

    async def body() -> None:
        async with MockHA() as mock:
            gateway = build_gateway(mock)
            await gateway.start()
            await wait_ready(gateway)
            session = gateway._session
            assert session is not None
            session.fail(EpochFailure(GatewayFailure.CONNECTION_LOST))
            assert gateway.lifecycle.state is S.BACKOFF  # synchronous: no yield happened
            assert session.failure is not None
            await gateway.stop()

    run(body)


def test_worker_resuming_into_a_failed_epoch_does_not_apply_queued_reports() -> None:
    """Defense in depth (F27): even if the worker runs before the epoch teardown, a report of
    the failed session is dropped and counted, never handed to the sink."""

    async def body() -> None:
        async with MockHA() as mock:
            release = asyncio.Event()
            applied: list[str] = []

            class Slow(HaMappingSink):
                async def apply_change(self, change) -> None:
                    applied.append(change.entity_id)
                    await release.wait()

            sink = Slow(connection(), all_devices(), profiles=registry(profile(LIGHT)))
            gateway = build_gateway(mock, sink=sink)

            async def no_teardown() -> None:  # keep the failed epoch's queue alive for the worker
                return None

            gateway._end_epoch = no_teardown  # type: ignore[method-assign]
            await gateway.start()
            await wait_ready(gateway)
            for i in range(3):
                stamp = f"2026-12-07T09:01:{i:02d}+00:00"
                await mock.push(
                    lambda sub, i=i, stamp=stamp: state_changed(
                        sub, "light.living", _light(str(i), stamp), stamp
                    )
                )
            for _ in range(200):
                if applied:
                    break
                await asyncio.sleep(0.01)
            session = gateway._session
            assert session is not None
            session.fail(EpochFailure(GatewayFailure.CONNECTION_LOST))  # failed, queue remains
            release.set()
            await asyncio.sleep(0.1)
            assert applied == ["light.living"]  # only the report already inside the sink
            assert gateway.stale_reports_dropped >= 2
            gateway._end_epoch = HomeAssistantGateway._end_epoch.__get__(gateway)  # restore
            await gateway.stop()

    run(body)


def test_reports_queued_before_a_profile_reload_are_dropped_not_judged() -> None:
    """F28: a change received under the old registry generation is never judged under the new
    qualification rules. It is dropped and counted, as the epoch-failure case is."""

    async def body() -> None:

        release = asyncio.Event()
        applied: list[str] = []

        class Slow(HaMappingSink):
            async def apply_change(self, change) -> None:
                applied.append(change.entity_id)
                await release.wait()

        sink = Slow(connection(), all_devices(), profiles=registry(profile(LIGHT)))
        async with MockHA() as mock:
            gateway = build_gateway(mock, sink=sink)
            await gateway.start()
            await wait_ready(gateway)
            for i in range(3):
                stamp = f"2026-12-07T09:02:{i:02d}+00:00"
                await mock.push(
                    lambda sub, i=i, stamp=stamp: state_changed(
                        sub, "light.living", _light(str(i), stamp), stamp
                    )
                )
            for _ in range(200):
                if applied:
                    break
                await asyncio.sleep(0.01)
            # The registry changes while the worker is blocked in the sink with the first report.
            sink.activate_profiles(registry(profile(LIGHT, revision=2)))
            release.set()
            await asyncio.sleep(0.1)
            assert applied == ["light.living"]  # only the report already inside the sink
            assert gateway.stale_reports_dropped >= 2
            await gateway.stop()

    run(body)
