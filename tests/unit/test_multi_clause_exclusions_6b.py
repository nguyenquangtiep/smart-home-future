"""Multi-clause intents and exclusion enforcement (ADR 0015, sections 13.2 and 13.3).

Every case checks a safety property of the reply, not a sentence: each clause that has devices
gets its own checked step, a clause without a step is never dropped silently, and an excluded
device never enters a plan that could run.
"""

from typing import Any

from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import (  # noqa: F401 - shared helpers and fixture
    LIVING_AC,
    LIVING_LIGHT,
    LIVING_TV,
    ScriptedProvider,
    _commands,
    _frame,
    _model_plan,
    _proposal,
    _script,
    client,
)

from smarthome.agent.plan import PlanStatus

LIVING_CURTAIN = "dev-living-curtain"
ROOM = ["room-living"]


def _clause(goal: str, **scope: Any) -> dict[str, Any]:
    return {"goal": goal, "scope": {"room_ids": ROOM, "state": "any", **scope}}


def _frame_with(clauses: list[dict[str, Any]], **scope: Any) -> dict[str, Any]:
    frame = _frame(basis="explicit", goal="nhiều việc", scope=scope)
    frame["clauses"] = clauses
    return frame


def _run(
    client: TestClient,  # noqa: F811
    frame: dict[str, Any],
    proposal: dict[str, Any],
    message: str,
) -> Any:
    control = client.app.state.control
    provider = ScriptedProvider(_script(frame, proposal))
    return _model_plan(control, provider, message)


def _selected(outcome: Any) -> set[str]:
    return {step.device_id for step in outcome.result.steps if step.outcome != "deny"}


def test_a_heterogeneous_request_gets_one_checked_step_per_clause(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    frame = _frame_with(
        [
            _clause("đóng rèm", capability="position"),
            _clause("bật đèn", capability="on_off", device_types=["light"]),
            _clause("đặt điều hòa", capability="target_temperature"),
        ]
    )
    proposal = _proposal(
        (LIVING_CURTAIN, "position", 0),
        (LIVING_LIGHT, "on_off", True),
        (LIVING_AC, "target_temperature", 25),
    )
    outcome = _run(client, frame, proposal, "Đóng rèm, bật đèn và đặt điều hòa 25 độ phòng khách")
    assert _selected(outcome) == {LIVING_CURTAIN, LIVING_LIGHT, LIVING_AC}, outcome.result
    assert outcome.result.status is PlanStatus.NEEDS_CONFIRMATION
    assert _commands(client) == before


def test_a_clause_without_a_step_is_never_dropped_silently(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    frame = _frame_with(
        [
            _clause("đóng rèm", capability="position"),
            _clause("tắt đèn", capability="on_off", device_types=["light"]),
        ]
    )
    # The model proposes only the light: the curtain clause is not covered.
    outcome = _run(
        client,
        frame,
        _proposal((LIVING_LIGHT, "on_off", False)),
        "Đóng rèm và tắt đèn phòng khách",
    )
    assert outcome.result.status is PlanStatus.CLARIFY, outcome.result
    assert LIVING_CURTAIN not in _selected(outcome)
    assert _commands(client) == before


def test_an_exclusion_stated_once_applies_to_every_clause(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    frame = _frame_with(
        [
            _clause("tắt đèn", capability="on_off", device_types=["light"]),
            _clause("tắt điều hòa", capability="on_off", device_types=["air_conditioner"]),
        ],
        exclude_device_ids=[LIVING_AC],
    )
    outcome = _run(
        client,
        frame,
        _proposal((LIVING_LIGHT, "on_off", False), (LIVING_AC, "on_off", False)),
        "Tắt đèn và điều hòa phòng khách, trừ điều hòa",
    )
    assert LIVING_AC not in _selected(outcome)
    assert outcome.result.status is not PlanStatus.READY
    assert _commands(client) == before


def test_an_exclusion_word_without_a_declared_exclusion_fails_closed(
    client: TestClient,  # noqa: F811
) -> None:
    before = _commands(client)
    frame = _frame(basis="explicit", goal="tắt đèn", scope={"room_ids": ROOM, "state": "on"})
    outcome = _run(
        client,
        frame,
        _proposal((LIVING_LIGHT, "on_off", False), (LIVING_TV, "on_off", False)),
        "Tắt hết thiết bị phòng khách trừ TV",
    )
    assert outcome.result.status is PlanStatus.CLARIFY, outcome.result
    assert LIVING_TV not in _selected(outcome)
    assert _commands(client) == before


def test_an_unknown_excluded_device_is_refused_not_run(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    frame = _frame(
        basis="explicit",
        goal="tắt đèn",
        scope={"room_ids": ROOM, "exclude_device_ids": ["dev-ghost-device"]},
    )
    outcome = _run(client, frame, _proposal((LIVING_LIGHT, "on_off", False)), "Tắt đèn phòng khách")
    # An unknown reference makes the frame untrusted: nothing may be planned from it as ready.
    assert outcome.result.status is not PlanStatus.READY, outcome.result
    assert _commands(client) == before


def test_a_model_step_on_an_excluded_device_never_enters_a_runnable_plan(
    client: TestClient,  # noqa: F811
) -> None:
    before = _commands(client)
    frame = _frame(
        basis="explicit",
        goal="tắt",
        scope={"room_ids": ROOM, "state": "on", "exclude_device_ids": [LIVING_TV]},
    )
    outcome = _run(
        client,
        frame,
        _proposal((LIVING_TV, "on_off", False), (LIVING_LIGHT, "on_off", False)),
        "Tắt đèn phòng khách, không tắt TV",
    )
    assert LIVING_TV not in _selected(outcome)
    assert outcome.result.status is not PlanStatus.READY
    assert _commands(client) == before


def _valued_clause(goal: str, value: str, **scope: Any) -> dict[str, Any]:
    return {**_clause(goal, **scope), "value": value}


def test_a_clause_already_in_its_wanted_state_needs_no_step(client: TestClient) -> None:  # noqa: F811
    # The demo living light starts off, so "off" already holds: no step is expected for it.
    before = _commands(client)
    frame = _frame_with(
        [
            _clause("đóng rèm", capability="position"),
            _valued_clause("tắt đèn", "false", capability="on_off", device_types=["light"]),
        ]
    )
    outcome = _run(
        client, frame, _proposal((LIVING_CURTAIN, "position", 0)), "Đóng rèm và tắt đèn phòng khách"
    )
    assert outcome.result.status is not PlanStatus.CLARIFY, outcome.result
    assert LIVING_CURTAIN in _selected(outcome)
    assert _commands(client) == before


def test_a_clause_not_in_its_wanted_state_still_needs_its_step(client: TestClient) -> None:  # noqa: F811
    # The light is off, so "on" is a real change: dropping its step must still ask again.
    before = _commands(client)
    frame = _frame_with(
        [
            _clause("đóng rèm", capability="position"),
            _valued_clause("bật đèn", "true", capability="on_off", device_types=["light"]),
        ]
    )
    outcome = _run(
        client, frame, _proposal((LIVING_CURTAIN, "position", 0)), "Đóng rèm và bật đèn phòng khách"
    )
    assert outcome.result.status is PlanStatus.CLARIFY, outcome.result
    assert _commands(client) == before
