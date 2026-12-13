"""The "already in the requested state" summary is used only when nothing is left (ADR 0015, 19.6).

The wording is chosen from the structured step outcomes, never from the device name or the text of
the request. A partly satisfied request must not be described as fully done while a step remains.
"""

from smarthome.agent.plan import CheckedStep
from smarthome.agent.planner import _every_step_already_satisfied
from smarthome.domain.capabilities import CapabilityKind


def _step(already_satisfied: bool) -> CheckedStep:
    return CheckedStep(
        device_id="dev-living-light",
        device_name="Đèn trần phòng khách",
        capability=CapabilityKind.ON_OFF,
        value=True,
        why="",
        outcome="allow",
        already_satisfied=already_satisfied,
    )


def test_an_empty_step_list_never_claims_the_request_is_satisfied() -> None:
    assert _every_step_already_satisfied([]) is False


def test_all_steps_satisfied_is_the_only_case_that_claims_it() -> None:
    assert _every_step_already_satisfied([_step(True), _step(True)]) is True


def test_a_step_still_to_be_sent_blocks_the_claim() -> None:
    assert _every_step_already_satisfied([_step(True), _step(False)]) is False
    assert _every_step_already_satisfied([_step(False)]) is False
