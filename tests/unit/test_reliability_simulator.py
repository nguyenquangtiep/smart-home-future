"""Reliability acceptance of the simulator command path, on the real clock.

Runs real low-risk commands end to end (submission, dispatch, delayed report, verification). The
wall clock is not frozen, so these tests see the platform's real clock resolution, which was the
source of the false timeouts this suite guards against. No real device is involved.
"""

import asyncio
from datetime import timedelta

from smarthome.control.execution import CommandStatus, ControlService
from smarthome.control.policy import Actor, CommandRequest
from smarthome.demo_home import HOME_ID, INITIAL_STATE, build_demo_home
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.state import Source
from smarthome.gateway.base import StateReport
from smarthome.gateway.simulator import SimBehavior, SimulatorGateway

OWNER = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
MEMBER = Actor(user_id="user-member", home_id=HOME_ID, role=Role.MEMBER)
LOW_RISK_LIGHTS = ("dev-living-light", "dev-bedroom-light", "dev-living-tv")
TERMINAL = {
    CommandStatus.SUCCEEDED,
    CommandStatus.FAILED,
    CommandStatus.TIMED_OUT,
    CommandStatus.REJECTED,
}


async def _setup(latency_s: float = 0.01, verify_timeout_s: float = 5.0):
    sim = SimulatorGateway(latency_s=latency_s)
    home, members, devices = build_demo_home()
    control = ControlService(
        [home],
        members,
        devices,
        {"simulator": sim},
        verify_timeout_s=verify_timeout_s,
        dispatch_timeout_s=1.0,
    )
    for device_id, values in INITIAL_STATE.items():
        await sim.report(device_id, values)
    return control, sim


def _cmd(device_id: str, value: bool) -> CommandRequest:
    return CommandRequest(device_id=device_id, capability=CapabilityKind.ON_OFF, value=value)


def _on_off(control: ControlService, device_id: str):
    view = control.view(control.devices[device_id])
    return next(c for c in view.capabilities if c.kind is CapabilityKind.ON_OFF)


async def _run_and_check(control, actor, device_id, value) -> CommandStatus:
    record = await control.submit(actor, _cmd(device_id, value))
    if record.status not in TERMINAL:
        await control.wait_until_terminal(record.id, 10)
    if record.status is CommandStatus.SUCCEEDED:
        # No false success: a success must carry the requested value, and the device must show it.
        assert record.verified_value is value, (device_id, value)
        assert _on_off(control, device_id).value is value, (device_id, value)
    return record.status


def test_200_alternating_commands_on_low_risk_devices_have_no_timeouts() -> None:
    async def body() -> None:
        control, _sim = await _setup()
        statuses: list[CommandStatus] = []
        for n in range(200):
            device = LOW_RISK_LIGHTS[n % len(LOW_RISK_LIGHTS)]
            actor = OWNER if n % 2 == 0 else MEMBER
            statuses.append(await _run_and_check(control, actor, device, n % 2 == 0))
        assert statuses.count(CommandStatus.TIMED_OUT) == 0
        assert statuses.count(CommandStatus.SUCCEEDED) == 200

    asyncio.run(body())


def test_200_commands_on_one_device_alternating_back_to_back() -> None:
    async def body() -> None:
        control, _sim = await _setup()
        statuses = [
            await _run_and_check(control, OWNER, "dev-living-light", n % 2 == 0) for n in range(200)
        ]
        assert statuses == [CommandStatus.SUCCEEDED] * 200

    asyncio.run(body())


def test_repeated_same_value_commands_each_succeed() -> None:
    async def body() -> None:
        control, _sim = await _setup()
        statuses = [
            await _run_and_check(control, OWNER, "dev-living-light", True) for _ in range(30)
        ]
        assert statuses == [CommandStatus.SUCCEEDED] * 30

    asyncio.run(body())


def test_concurrent_commands_on_independent_devices_all_verify() -> None:
    async def body() -> None:
        control, _sim = await _setup()
        for round_no in range(20):
            value = round_no % 2 == 0
            results = await asyncio.gather(
                *(_run_and_check(control, OWNER, device, value) for device in LOW_RISK_LIGHTS)
            )
            assert results == [CommandStatus.SUCCEEDED] * len(LOW_RISK_LIGHTS), round_no

    asyncio.run(body())


def test_commands_from_owner_and_member_sessions_both_verify() -> None:
    async def body() -> None:
        control, _sim = await _setup()
        for n in range(40):
            actor = OWNER if n % 2 else MEMBER
            assert (
                await _run_and_check(control, actor, "dev-bedroom-light", n % 2 == 0)
                is CommandStatus.SUCCEEDED
            )

    asyncio.run(body())


def test_a_delayed_report_still_verifies_within_the_deadline() -> None:
    async def body() -> None:
        control, _sim = await _setup(latency_s=0.2, verify_timeout_s=5.0)
        assert (
            await _run_and_check(control, OWNER, "dev-living-light", True)
            is CommandStatus.SUCCEEDED
        )

    asyncio.run(body())


def test_a_report_after_the_deadline_never_turns_a_timeout_into_success() -> None:
    async def body() -> None:
        # Deadline: dispatch_timeout 1.0 s + verify_timeout 0.1 s. The report arrives at 1.5 s.
        control, _sim = await _setup(latency_s=1.5, verify_timeout_s=0.1)
        record = await control.submit(OWNER, _cmd("dev-living-light", True))
        await control.wait_until_terminal(record.id, 5)
        assert record.status is CommandStatus.TIMED_OUT
        await asyncio.sleep(1.0)  # the late report arrives in this window
        assert record.status is CommandStatus.TIMED_OUT

    asyncio.run(body())


def test_a_stale_out_of_order_report_does_not_overwrite_newer_state() -> None:
    async def body() -> None:
        control, _sim = await _setup()
        assert (
            await _run_and_check(control, OWNER, "dev-living-light", True)
            is CommandStatus.SUCCEEDED
        )
        stale = StateReport(
            device_id="dev-living-light",
            values={CapabilityKind.ON_OFF: False},
            source=Source.SIMULATED,
            evidence=EvidenceQuality.SIMULATED,
            observed_at=control._clock() - timedelta(minutes=5),
        )
        await control.on_report(stale)
        assert _on_off(control, "dev-living-light").value is True

    asyncio.run(body())


def test_silent_device_times_out_and_keeps_its_old_state() -> None:
    async def body() -> None:
        control, sim = await _setup(verify_timeout_s=0.3)
        await sim.set_behavior("dev-living-light", SimBehavior.SILENT)
        record = await control.submit(OWNER, _cmd("dev-living-light", True))
        await control.wait_until_terminal(record.id, 5)
        assert record.status is CommandStatus.TIMED_OUT
        assert record.verified_value is None
        assert _on_off(control, "dev-living-light").value is False

    asyncio.run(body())


def test_refusing_device_fails_and_is_never_reported_as_success() -> None:
    async def body() -> None:
        control, sim = await _setup()
        await sim.set_behavior("dev-living-light", SimBehavior.ERROR)
        record = await control.submit(OWNER, _cmd("dev-living-light", True))
        await control.wait_until_terminal(record.id, 5)
        assert record.status is CommandStatus.FAILED
        assert record.verified_value is None
        assert _on_off(control, "dev-living-light").value is False

    asyncio.run(body())
