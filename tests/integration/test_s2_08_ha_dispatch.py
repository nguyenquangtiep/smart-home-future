"""S2-08 end-to-end dispatch: real HomeAssistantGateway -> ControlService -> loopback mock HA.

Synthetic light entity, test-scope profile, in-memory command store, loopback sockets only.
The mock records every client frame; the tests check the exact service payload, the number of
transmissions, the verification outcome and the realtime/public exposure of the command.
"""

import asyncio
import contextlib
import json
import random
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from ha_home import DEVICES, GW, HOME, connection, home, members, profile, registry
from ha_mock import SENTINEL_TOKEN, MockHA, state_changed
from pydantic import SecretStr

from smarthome.control.commands import CommandStatus, Verification
from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role
from smarthome.gateway.endpoint import EndpointPolicy
from smarthome.gateway.ha.gateway import HaTimeouts, HomeAssistantGateway, ReconnectPolicy
from smarthome.gateway.ha.sink import HaMappingSink

LIGHT = DEVICES["light"]
OWNER = Actor(user_id="u-owner", home_id=HOME, role=Role.OWNER, origin=Origin.UI)
ON = CommandRequest(device_id=LIGHT.id, capability=K.ON_OFF, value=True)
OFF = CommandRequest(device_id=LIGHT.id, capability=K.ON_OFF, value=False)
FAST = HaTimeouts(connect_s=2.0, auth_step_s=1.0, sync_s=2.0, service_s=0.5, heartbeat_s=30.0)
PROFILES = registry(profile(LIGHT))


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 30))


class Events:
    def __init__(self) -> None:
        self.events: list[Any] = []

    def capture(self, event: Any) -> None:
        self.events.append(event)


def build(mock: MockHA, profiles: Any = PROFILES, dispatch_s: float = 1.0, verify_s: float = 1.0):
    policy = EndpointPolicy(
        [f"{mock.host}:{mock.port}"], ("127.0.0.0/8",), allow_insecure_local=True, permissive=True
    )
    endpoint = policy.validate_url(f"http://{mock.host}:{mock.port}")
    conn = connection()
    devices = [LIGHT]
    sink = HaMappingSink(conn, devices, profiles=profiles)
    gateway = HomeAssistantGateway(
        conn,
        devices,
        policy=policy,
        endpoint=endpoint,
        token=SecretStr(SENTINEL_TOKEN),
        tls=None,
        timeouts=FAST,
        sink=sink,
        reconnect=ReconnectPolicy(rng=random.Random(7)),
    )
    events = Events()
    control = ControlService(
        [home()],
        members(),
        devices,
        {GW: gateway},
        event_sink=events,
        reliability_profiles=profiles.approved(devices),
        dispatch_timeout_s=dispatch_s,
        verify_timeout_s=verify_s,
    )
    return gateway, control, events


async def wait_ready(gateway: HomeAssistantGateway) -> None:
    from smarthome.gateway.lifecycle import GatewayState

    assert await gateway.wait_ready(5) in (GatewayState.READY, GatewayState.DEGRADED)


def light_event(context_id: str, state: str, updated: datetime) -> Callable[[int], str]:
    attributes = {"brightness": 0 if state == "off" else 128}
    attributes.update({"supported_color_modes": ["brightness"], "color_mode": "brightness"})
    # A revision must be strictly newer than the epoch's synchronization time. Windows wall
    # clocks tick in ~16 ms steps, so the offset keeps this deterministic (100 ms is far inside
    # the one-second clock-skew allowance).
    iso = (updated + timedelta(milliseconds=100)).isoformat()

    def build(sub_id: int) -> str:
        new_state = {
            "entity_id": "light.living",
            "state": state,
            "attributes": attributes,
            "last_updated": iso,
            "last_changed": iso,
            "context": {"id": context_id, "parent_id": None, "user_id": None},
        }
        return state_changed(sub_id, "light.living", new_state, iso)

    return build


def result(message: dict[str, Any], *, context_id: str | None = None) -> str:
    if context_id is None:
        return json.dumps(
            {
                "id": message["id"],
                "type": "result",
                "success": False,
                "error": {"code": "not_found", "message": "raw HA detail sk-leak-check"},
            }
        )
    return json.dumps(
        {
            "id": message["id"],
            "type": "result",
            "success": True,
            "result": {"context": {"id": context_id, "parent_id": None}},
        }
    )


def service_calls(mock: MockHA) -> list[dict[str, Any]]:
    return [f for f in mock.frames if f.get("type") == "call_service"]


async def wait_terminal(control: ControlService, record, seconds: float = 5.0):
    return await control.wait_until_terminal(record.id, seconds)


# ---- lifecycle: ACK, then evidence with the matching context -----------------------------------


def test_command_is_sent_once_acknowledged_and_verified_by_matching_context() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, events = build(mock)
            await gateway.start()
            await wait_ready(gateway)

            async def reply(mock_: MockHA, ws, message) -> None:
                await ws.send(result(message, context_id="ctx-dispatch-1"))
                await mock_.push(light_event("ctx-dispatch-1", "off", datetime.now(UTC)))

            mock.on["call_service"] = reply
            record = await control.submit(OWNER, OFF)
            final = await wait_terminal(control, record)
            assert final.status is CommandStatus.SUCCEEDED
            assert final.verification is Verification.CORRELATED
            assert final.correlation_id == "ctx-dispatch-1"
            calls = service_calls(mock)
            assert len(calls) == 1  # one transmission, never a resend
            assert calls[0]["domain"] == "light" and calls[0]["service"] == "turn_off"
            assert calls[0]["target"] == {"entity_id": "light.living"}
            assert calls[0]["service_data"] == {}
            await gateway.stop()

    run(body)


def test_on_command_uses_the_light_turn_on_service_and_no_extra_data() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock, verify_s=5.0)
            await gateway.start()
            await wait_ready(gateway)

            async def reply(mock_: MockHA, ws, message) -> None:
                await ws.send(result(message, context_id="ctx-on"))

            mock.on["call_service"] = reply
            record = await control.submit(OWNER, ON)
            await wait_terminal(control, record, 0.5)
            calls = service_calls(mock)
            assert len(calls) == 1
            assert (calls[0]["domain"], calls[0]["service"]) == ("light", "turn_on")
            assert calls[0]["service_data"] == {}
            assert record.status is CommandStatus.DISPATCHED  # ACK is not success
            await gateway.stop()

    run(body)


def test_report_before_ack_is_adopted_when_the_context_is_learned() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock)
            await gateway.start()
            await wait_ready(gateway)

            async def reply(mock_: MockHA, ws, message) -> None:
                await mock_.push(light_event("ctx-early", "off", datetime.now(UTC)))
                await asyncio.sleep(0.05)
                await ws.send(result(message, context_id="ctx-early"))

            mock.on["call_service"] = reply
            record = await control.submit(OWNER, OFF)
            final = await wait_terminal(control, record)
            assert final.status is CommandStatus.SUCCEEDED
            assert final.correlation_id == "ctx-early"
            assert len(service_calls(mock)) == 1
            await gateway.stop()

    run(body)


# ---- failures: definite refusal, missing evidence, lost connection ----------------------------


def test_service_rejection_is_a_definite_failure_with_a_fixed_code() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, events = build(mock)
            await gateway.start()
            await wait_ready(gateway)

            async def refuse(mock_: MockHA, ws, message) -> None:
                await ws.send(result(message))  # success=false, raw detail must not leak

            mock.on["call_service"] = refuse
            record = await control.submit(OWNER, OFF)
            final = await wait_terminal(control, record)
            assert final.status is CommandStatus.FAILED
            assert [r.code for r in final.reasons] == ["GATEWAY_ERROR"]
            public = "".join(e.data.model_dump_json() for e in events.events)
            assert "sk-leak-check" not in public and SENTINEL_TOKEN not in public
            assert len(service_calls(mock)) == 1  # refused once, never retried
            await gateway.stop()

    run(body)


def test_error_result_after_possible_partial_execution_is_an_unknown_outcome() -> None:
    """S2-09 classification: only error codes raised before the service handler runs are a
    proven refusal. ``home_assistant_error`` can follow a partial execution, so the command is an
    unknown outcome. It ends by evidence or the deadline (TIMED_OUT), never FAILED, and is not
    resent. The raw HA detail never reaches the public stream."""

    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, events = build(mock)
            await gateway.start()
            await wait_ready(gateway)

            async def partial_failure(mock_: MockHA, ws, message) -> None:
                await ws.send(
                    json.dumps(
                        {
                            "id": message["id"],
                            "type": "result",
                            "success": False,
                            "error": {
                                "code": "home_assistant_error",
                                "message": "raw HA detail sk-leak-check",
                            },
                        }
                    )
                )

            mock.on["call_service"] = partial_failure
            record = await control.submit(OWNER, OFF)
            final = await wait_terminal(control, record)
            codes = [r.code for r in final.reasons]
            assert final.status is CommandStatus.TIMED_OUT
            assert "GATEWAY_OUTCOME_UNKNOWN" in codes and "NOT_VERIFIED" in codes
            assert "GATEWAY_ERROR" not in codes
            public = "".join(e.data.model_dump_json() for e in events.events)
            assert "sk-leak-check" not in public
            assert len(service_calls(mock)) == 1  # never resent
            await gateway.stop()

    run(body)


def test_caller_cancelled_after_transmission_never_resends_and_settles_by_its_deadline() -> None:
    """S2-09 cancellation after the boundary: the frame may already be on the wire. Cancelling the
    caller must neither resend the command nor declare a failure. The command settles by its own
    deadline (TIMED_OUT, NOT_VERIFIED), with exactly one service call."""

    async def body() -> None:
        async with MockHA() as mock:  # the mock receives the frame and never acknowledges it
            gateway, control, _events = build(mock, dispatch_s=0.3, verify_s=0.3)
            await gateway.start()
            await wait_ready(gateway)
            caller = asyncio.ensure_future(control.submit(OWNER, OFF))
            for _ in range(300):
                if service_calls(mock):
                    break
                await asyncio.sleep(0.01)
            assert len(service_calls(mock)) == 1  # the frame has crossed the boundary
            caller.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await caller
            (summary,) = control.active_command_summaries(HOME)
            final = await control.wait_until_terminal(summary.id, 5.0)
            assert final.status is CommandStatus.TIMED_OUT
            assert "NOT_VERIFIED" in [r.code for r in final.reasons]
            assert "TRANSMISSION_REFUSED" not in [r.code for r in final.reasons]
            await asyncio.sleep(0.5)  # no late resend after the settlement
            assert len(service_calls(mock)) == 1
            await gateway.stop()

    run(body)


def test_missing_acknowledgement_times_out_unverified_and_is_never_resent() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock, dispatch_s=0.1, verify_s=0.2)
            await gateway.start()
            await wait_ready(gateway)

            async def silent(mock_: MockHA, ws, message) -> None:
                return None  # no reply and no evidence

            mock.on["call_service"] = silent
            record = await control.submit(OWNER, OFF)
            final = await wait_terminal(control, record, 3.0)
            assert final.status is CommandStatus.TIMED_OUT  # unverified, not failed
            assert "NOT_VERIFIED" in [r.code for r in final.reasons]
            await asyncio.sleep(0.8)  # past the HA service deadline: still no resend
            assert len(service_calls(mock)) == 1
            await gateway.stop()

    run(body)


def test_connection_loss_after_transmission_is_outcome_unknown_not_failure() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock, dispatch_s=0.5, verify_s=0.3)
            await gateway.start()
            await wait_ready(gateway)

            async def drop(mock_: MockHA, ws, message) -> None:
                await ws.close()  # the frame arrived; the reply never does

            mock.on["call_service"] = drop
            record = await control.submit(OWNER, OFF)
            final = await wait_terminal(control, record, 4.0)
            assert final.status is CommandStatus.TIMED_OUT
            assert final.status is not CommandStatus.FAILED
            assert len(service_calls(mock)) == 1  # the reconnect never repeats the command
            await gateway.stop()

    run(body)


def test_profile_removed_while_awaiting_acknowledgement_blocks_verification() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock, dispatch_s=1.0, verify_s=0.4)
            await gateway.start()
            await wait_ready(gateway)
            release = asyncio.Event()

            async def hold(mock_: MockHA, ws, message) -> None:
                await ws.send(result(message, context_id="ctx-pending"))
                await release.wait()
                await mock_.push(light_event("ctx-pending", "off", datetime.now(UTC)))

            mock.on["call_service"] = hold
            record = await control.submit(OWNER, OFF)
            control.set_reliability_profiles({})  # trust withdrawn while the command is pending
            release.set()
            final = await wait_terminal(control, record, 3.0)
            assert final.status is not CommandStatus.SUCCEEDED
            await gateway.stop()

    run(body)


# ---- admission: no profile, no frame ----------------------------------------------------------


def test_command_without_an_approved_profile_is_rejected_before_any_frame() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock, profiles=registry())
            await gateway.start()
            await wait_ready(gateway)
            record = await control.submit(OWNER, ON)
            assert record.status is CommandStatus.REJECTED
            assert [r.code for r in record.reasons] == ["PROFILE_NOT_APPROVED"]
            assert service_calls(mock) == []
            await gateway.stop()

    run(body)


def test_unsupported_capability_is_refused_without_a_frame() -> None:
    async def body() -> None:
        async with MockHA() as mock:
            gateway, control, _ = build(mock)
            await gateway.start()
            await wait_ready(gateway)
            request = CommandRequest(device_id=LIGHT.id, capability=K.POWER, value=5)
            record = await control.submit(OWNER, request)
            assert record.status is CommandStatus.REJECTED
            assert service_calls(mock) == []
            await gateway.stop()

    run(body)
