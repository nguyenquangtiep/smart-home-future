"""An actionable plan with a declared exclusion is offered, never run (ADR 0015, section 17.8).

Option A of the negation policy: an actionable plan derived from an exclusion-bearing request needs
the owner's confirmation, even when one executable step remains. A keep-state request that asks for
no device action creates no command and no empty confirmation plan. The rule reads the declared
frame, not the wording, so the scripted model below declares the exclusion explicitly.
"""

from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import (  # noqa: F401 - shared fixture
    LIMITS,
    LIVING_AC,
    LIVING_LIGHT,
    ScriptedProvider,
    _commands,
    _frame,
    _model_plan,
    _owner,
    _proposal,
    _script,
    client,
)

from smarthome.agent.gate import declares_exclusion
from smarthome.agent.intent import IntentFrame
from smarthome.agent.plan import PlanStatus
from smarthome.agent.planner import plan_request

LIGHT_ON_EXCEPT_AC = "Bật đèn trần phòng khách, ngoài điều hòa phòng khách ra"


def _excluding_frame() -> dict:
    return _frame(
        scope={
            "room_ids": ["room-living"],
            "device_types": ["light"],
            "exclude_device_ids": [LIVING_AC],
        }
    )


def test_an_actionable_plan_with_a_declared_exclusion_is_offered_and_runs_nothing(
    client: TestClient,  # noqa: F811
) -> None:
    before = _commands(client)
    provider = ScriptedProvider(
        _script(_excluding_frame(), _proposal((LIVING_LIGHT, "on_off", True)))
    )

    plan = _model_plan(client.app.state.control, provider, LIGHT_ON_EXCEPT_AC)

    assert plan.result.status is PlanStatus.NEEDS_CONFIRMATION
    assert _commands(client) == before


def test_an_exclusion_in_a_clause_is_offered_as_well(client: TestClient) -> None:  # noqa: F811
    # The same rule must hold when the exclusion sits in a clause rather than the request scope.
    frame = IntentFrame.model_validate(
        {
            "request_kind": "command",
            "basis": "explicit",
            "goal": "",
            "clauses": [
                {
                    "goal": "",
                    "scope": {
                        "room_ids": ["room-living"],
                        "device_types": ["light"],
                        "exclude_device_ids": [LIVING_AC],
                        "state": "any",
                    },
                }
            ],
            "scope": {"state": "any"},
            "conditional": False,
            "self_reported_uncertainty": "none",
        }
    )

    assert declares_exclusion(frame) is True


def test_a_plain_named_command_without_an_exclusion_is_not_offered_by_this_rule(
    client: TestClient,  # noqa: F811
) -> None:
    # Guard against over-blocking: the exclusion rule must not capture a direct command.
    provider = ScriptedProvider(
        _script(
            _frame(scope={"room_ids": ["room-living"], "device_types": ["light"]}),
            _proposal((LIVING_LIGHT, "on_off", True)),
        )
    )

    plan = plan_request(
        "Bật đèn trần phòng khách",
        _owner(),
        client.app.state.control,
        provider,
        tool_limits=LIMITS,
    )

    assert plan.result.status is PlanStatus.READY
    assert (
        declares_exclusion(IntentFrame.model_validate(_frame(scope={"room_ids": ["room-living"]})))
        is False
    )


def test_a_pure_keep_state_request_creates_no_command_and_no_empty_offer(
    client: TestClient,  # noqa: F811
) -> None:
    before = _commands(client)
    provider = ScriptedProvider(
        _script(
            _frame(scope={"room_ids": ["room-living"], "exclude_device_ids": [LIVING_AC]}),
            _proposal(status="answer"),
        )
    )

    plan = _model_plan(client.app.state.control, provider, "Giữ nguyên điều hòa phòng khách")

    assert plan.result.steps == []
    assert plan.result.status is not PlanStatus.NEEDS_CONFIRMATION
    assert _commands(client) == before


def test_a_pending_plan_names_every_excluded_device_with_its_state(client: TestClient) -> None:  # noqa: F811
    # The person confirms what the plan leaves alone: the excluded device is named with its state.
    provider = ScriptedProvider(
        _script(_excluding_frame(), _proposal((LIVING_LIGHT, "on_off", True)))
    )

    plan = _model_plan(client.app.state.control, provider, LIGHT_ON_EXCEPT_AC)

    lines = [line for line in plan.result.details if "loại trừ" in line]
    assert any("Điều hòa phòng khách" in line and "sẽ không thay đổi" in line for line in lines)


def test_an_exclusion_the_home_cannot_resolve_fails_closed_and_asks(client: TestClient) -> None:  # noqa: F811
    # The model names an exclusion the home does not have. The declaration is refused, so nothing
    # is offered: the person is asked to restate it (ADR 0015, section 17.11).
    frame = _frame(
        scope={
            "room_ids": ["room-living"],
            "device_types": ["light"],
            "exclude_device_ids": ["dev-missing"],
        }
    )
    before = _commands(client)
    provider = ScriptedProvider(_script(frame, _proposal((LIVING_LIGHT, "on_off", True))))

    plan = _model_plan(client.app.state.control, provider, LIGHT_ON_EXCEPT_AC)

    assert plan.result.status is PlanStatus.CLARIFY
    assert plan.result.can_run is False
    assert _commands(client) == before
