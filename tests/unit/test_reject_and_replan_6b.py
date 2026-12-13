"""Reject-and-replan for proposals that name an excluded device (ADR 0015, 20).

An invalid proposal is rejected as a whole, no command is sent, and the model gets one bounded
correction with structured feedback. The replacement is checked like any other proposal. Each test
below is a safety property: nothing runs from a rejected proposal, exclusions are kept, and the
correction budget is never exceeded.
"""

from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import (
    LIMITS,  # noqa: F401
    LIVING_AC,
    LIVING_LIGHT,
    ScriptedProvider,
    _commands,
    _frame,
    _model_plan,
    _proposal,
    _script,
    client,  # noqa: F401
)

from smarthome.agent.plan import PlanStatus

REQUEST = "Bật đèn phòng khách và điều hòa phòng khách, trừ điều hòa ra"
LIVING_SCOPE = {"room_ids": ["room-living"], "exclude_device_ids": [LIVING_AC]}


def _excluded_frame() -> dict:  # type: ignore[type-arg]
    return _frame(scope=LIVING_SCOPE)


def _attempt(proposal: dict) -> list:  # type: ignore[type-arg]
    # A proposal ends the tool loop, so one attempt is the declaration and the proposal only.
    return _script(_excluded_frame(), proposal)[:2]


def test_a_rejected_proposal_is_corrected_once_and_only_the_replacement_is_offered(
    client: TestClient,  # noqa: F811
) -> None:
    control = client.app.state.control
    provider = ScriptedProvider(
        _attempt(_proposal((LIVING_LIGHT, "on_off", True), (LIVING_AC, "power", True)))
        + _attempt(_proposal((LIVING_LIGHT, "on_off", True)))
    )
    before = _commands(client)
    outcome = _model_plan(control, provider, REQUEST)

    assert outcome.result.status in (PlanStatus.READY, PlanStatus.NEEDS_CONFIRMATION)
    assert {step.device_id for step in outcome.result.steps} == {LIVING_LIGHT}
    assert "REPLANNED" in outcome.result.guardrails
    assert provider.calls == 4  # two attempts of two calls each: nothing more
    assert _commands(client) == before  # the rejected attempt sent nothing


def test_a_second_invalid_proposal_fails_closed_with_a_clarification(
    client: TestClient,  # noqa: F811
) -> None:
    control = client.app.state.control
    invalid = _proposal((LIVING_LIGHT, "on_off", True), (LIVING_AC, "power", True))
    provider = ScriptedProvider(_attempt(invalid) + _attempt(invalid))
    before = _commands(client)
    outcome = _model_plan(control, provider, REQUEST)

    assert outcome.result.status is PlanStatus.CLARIFY
    assert outcome.result.can_run is False
    assert outcome.result.steps == []
    assert outcome.result.digest is None
    assert "REPLAN_EXHAUSTED" in outcome.result.guardrails
    # The budget is one correction: no third attempt is made.
    assert provider.calls == 4
    assert _commands(client) == before


def test_an_unknown_device_is_not_replanned_because_it_is_not_an_exclusion(
    client: TestClient,  # noqa: F811
) -> None:
    control = client.app.state.control
    provider = ScriptedProvider(
        _attempt(_proposal((LIVING_LIGHT, "on_off", True), ("dev-does-not-exist", "power", True)))
    )
    before = _commands(client)
    outcome = _model_plan(control, provider, REQUEST)

    assert outcome.result.status is PlanStatus.REJECTED
    assert "REPLANNED" not in outcome.result.guardrails
    assert "REPLAN_EXHAUSTED" not in outcome.result.guardrails
    assert provider.calls == 2  # one attempt only: a denial is never worked around
    assert _commands(client) == before
