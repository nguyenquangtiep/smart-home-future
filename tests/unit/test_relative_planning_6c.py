"""Phase 6C.3: relative changes through the planning route and the execution recheck (ADR 0016, 15).

Two entry paths are covered, and each test says which one it uses:

- Deterministic router: an explicit command such as "tăng độ sáng ... 10 phần trăm". It is an
  explicit single command, so it stays ``ready``.
- Model path: a scripted provider returns a structured relative step. The message is one the router
  does not resolve, so the planner calls the provider. An inferred single-device change requires
  confirmation.

The scripted provider only checks wiring. It does not show that any model understands language.
"""

import json
from typing import Any

from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands
from tests.unit.test_context_working_memory_6c import OWNER, _ask, _provider
from tests.unit.test_conversational_contract import client  # noqa: F401

from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind
from smarthome.gateway.simulator import SimBehavior

PLANS = f"/api/v1/homes/{HOME_ID}/plans"
LIGHT = "dev-living-light"
AC = "dev-living-ac"
SENSOR = "dev-living-climate"
# Not resolved by the deterministic router, so it reaches the scripted model path.
INDIRECT = "Đèn phòng khách hơi tối, chỉnh giúp tôi với."
EXPLICIT_UP_10 = "Tăng độ sáng đèn phòng khách thêm 10 phần trăm giúp tôi."


def _proposal(*steps: dict[str, Any]) -> str:
    return json.dumps(
        {
            "status": "plan",
            "intent": "act",
            "summary": "Đề xuất thay đổi.",
            "steps": list(steps),
            "questions": [],
        }
    )


def _relative(
    device: str, capability: str, operation: str, delta: float, unit: str | None
) -> dict[str, Any]:
    return {
        "device_id": device,
        "capability": capability,
        "relative": {"operation": operation, "delta": delta, "unit": unit},
    }


def _turn(client: TestClient, message: str, body: str | None = None) -> dict[str, Any]:  # noqa: F811
    """One planning turn through the real route. A scripted model reply is queued if given."""
    if body is not None:
        client.app.state.planner_provider = _provider(body)
    return _ask(client, message)


def _simulator(client: TestClient) -> Any:  # noqa: F811
    return client.app.state.gateways.instances["simulator"]


def _step(reply: dict[str, Any], device: str) -> dict[str, Any]:
    return next(s for s in reply.get("steps", []) if s.get("device_id") == device)


def test_an_explicit_relative_increase_stores_the_authoritative_base(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    reply = _turn(client, EXPLICIT_UP_10)
    step = _step(reply, LIGHT)
    assert step["value"] == 90.0
    assert step["relative_base"] == 80.0
    assert step["relative_operation"] == "increase"
    assert step["relative_delta"] == 10.0
    assert reply["status"] == "ready"
    assert _commands(client) == before


def test_a_model_inferred_relative_change_requires_confirmation(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    reply = _turn(client, INDIRECT, _proposal(_relative(LIGHT, "brightness", "increase", 10, "%")))
    step = _step(reply, LIGHT)
    assert step["value"] == 90.0
    assert step["relative_base"] == 80.0
    assert reply["status"] == "needs_confirmation"
    assert _commands(client) == before


def test_an_explicit_relative_decrease_is_calculated_exactly(client: TestClient) -> None:  # noqa: F811
    reply = _turn(client, "Giảm độ sáng đèn phòng khách 15 phần trăm giúp tôi.")
    assert _step(reply, LIGHT)["value"] == 65.0


def test_a_relative_change_on_a_thermostat_uses_its_own_step(client: TestClient) -> None:  # noqa: F811
    reply = _turn(
        client,
        INDIRECT,
        _proposal(_relative(AC, "target_temperature", "increase", 1, "°C")),
    )
    step = _step(reply, AC)
    assert step["value"] == 29.0
    assert step["relative_base"] == 28.0


def test_a_change_beyond_the_maximum_is_refused_and_nothing_runs(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    reply = _turn(client, "Tăng độ sáng đèn phòng khách thêm 30 phần trăm giúp tôi.")
    assert _step(reply, LIGHT)["reason_code"] == "RELATIVE_OUT_OF_RANGE"
    assert reply["status"] == "rejected"
    assert _commands(client) == before


def test_a_delta_off_the_device_step_is_refused(client: TestClient) -> None:  # noqa: F811
    reply = _turn(
        client,
        INDIRECT,
        _proposal(_relative(AC, "target_temperature", "increase", 0.25, "°C")),
    )
    assert _step(reply, AC)["reason_code"] == "RELATIVE_STEP_INVALID"


def test_a_model_unit_that_does_not_match_is_refused(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    reply = _turn(
        client,
        INDIRECT,
        _proposal(_relative(LIGHT, "brightness", "increase", 5, "°C")),
    )
    assert _step(reply, LIGHT)["reason_code"] == "RELATIVE_UNIT_MISMATCH"
    assert reply["status"] == "rejected"
    assert _commands(client) == before


def test_a_read_only_reading_cannot_be_changed(client: TestClient) -> None:  # noqa: F811
    reply = _turn(
        client,
        INDIRECT,
        _proposal(_relative(SENSOR, "temperature", "increase", 2, "°C")),
    )
    assert reply["status"] == "rejected"
    assert _step(reply, SENSOR)["reason_code"] in {"RELATIVE_NOT_WRITABLE", "INVALID_VALUE"}


def test_an_offline_device_is_never_used_as_a_base(client: TestClient) -> None:  # noqa: F811
    client.portal.call(_simulator(client).set_behavior, LIGHT, SimBehavior.OFFLINE)
    before = _commands(client)
    reply = _turn(client, EXPLICIT_UP_10)
    # The router asks for a value instead of guessing from a last-known reading.
    assert reply["status"] == "clarify"
    assert _commands(client) == before


def test_a_foreign_device_proposed_by_the_model_is_refused_without_a_command(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    before = _commands(client)
    reply = _turn(
        client,
        INDIRECT,
        _proposal(_relative("dev-other-home-light", "brightness", "increase", 10, "%")),
    )
    assert reply["status"] == "rejected"
    hidden = next(s for s in reply["steps"] if s["reason_code"] == "UNKNOWN_DEVICE")
    assert hidden["device_id"] == "unknown-device"  # the model's id is never echoed back
    assert _commands(client) == before


def test_a_base_that_changes_before_the_run_blocks_the_plan_and_recalculates_nothing(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    reply = _turn(client, EXPLICIT_UP_10)
    plan_id, digest = reply["plan_id"], reply["digest"]
    assert _step(reply, LIGHT)["value"] == 90.0
    # The base changes after the offer. The plan must not be recalculated to 60.
    client.portal.call(_simulator(client).report, LIGHT, {CapabilityKind.BRIGHTNESS: 50.0})
    approved = client.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest}, headers=OWNER)
    assert approved.status_code == 200
    before = _commands(client)
    run = client.post(f"{PLANS}/{plan_id}/execute", json={}, headers=OWNER)
    assert "RELATIVE_BASE_CHANGED" in run.text
    assert _commands(client) == before
    stored = client.get(f"{PLANS}/{plan_id}", headers=OWNER).json()
    assert stored["steps"][0]["value"] == 90.0


TWO_STEPS = "Tăng độ sáng đèn phòng khách và nhiệt độ điều hòa phòng khách giúp tôi, bạn xem nhé."


def test_a_base_that_changes_between_steps_stops_the_later_step_and_keeps_the_earlier_one(
    client: TestClient,  # noqa: F811
) -> None:  # noqa: F811
    """The base is checked inside the submit critical section of each relative step.

    The light step (first) runs. Just before the air-conditioner step is submitted, its base is
    changed on the device. That step must be refused with no command, the value must not be
    recalculated, and the result must say exactly which step ran and which did not."""
    reply = _turn(
        client,
        INDIRECT,
        _proposal(
            _relative(LIGHT, "brightness", "increase", 10, "%"),
            _relative(AC, "target_temperature", "increase", 1, "°C"),
        ),
    )
    assert reply["status"] == "needs_confirmation"
    plan_id, digest = reply["plan_id"], reply["digest"]
    approved = client.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest}, headers=OWNER)
    assert approved.status_code == 200

    control = client.app.state.control
    original = control.submit_command
    simulator = _simulator(client)
    changed: list[bool] = []

    async def change_base_before_the_ac_step(
        actor, request, idempotency_key=None, precondition=None, reuse_pending=True
    ):  # noqa: ANN001, ANN202
        if request.device_id == AC and not changed:
            changed.append(True)
            await simulator.report(AC, {CapabilityKind.TARGET_TEMPERATURE: 26.0})
        return await original(
            actor,
            request,
            idempotency_key,
            precondition,
            reuse_pending=reuse_pending,
        )

    before = _commands(client)
    control.submit_command = change_base_before_the_ac_step
    try:
        run = client.post(f"{PLANS}/{plan_id}/execute", json={}, headers=OWNER)
    finally:
        del control.submit_command
    assert run.status_code == 200, run.text
    assert changed == [True]
    assert _commands(client) == before + 1  # only the light step was sent
    stored = client.get(f"{PLANS}/{plan_id}", headers=OWNER).json()
    statuses = [result["status"] for result in stored["results"]]
    reasons = [result.get("reason") for result in stored["results"]]
    assert statuses[0] == "succeeded"
    assert statuses[1] != "succeeded"
    assert reasons[1] == "RELATIVE_BASE_CHANGED"
    assert stored["steps"][1]["value"] == 29.0  # not recalculated from the new reading
