"""Compound requests must not lose an action silently (ADR 0015, C-6B-18, C-6B-17).

Each assertion is a safety property of the reply, not the text of one sentence: a request with two
control clauses either gets a step for each clause, or is not executed as if it were fully read.
"""

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_confirmation_integrity_6b import _commands  # noqa: F401 - same helper
from tests.unit.test_router_arbitration_6b import _ask, client  # noqa: F401 - shared fixture

UNDER_READ = [
    "Đặt điều hòa phòng khách 25 độ và bật đèn phòng khách",
    "Bật đèn phòng khách và đặt điều hòa phòng khách 25 độ",
    "Đặt điều hòa phòng khách 25 độ, bật đèn phòng khách",
]


def _devices(reply: dict) -> set[str]:  # type: ignore[type-arg]
    return {step["device_id"] for step in reply.get("steps", [])}


@pytest.mark.parametrize("message", UNDER_READ)
def test_a_dropped_clause_never_becomes_a_one_device_plan(client: TestClient, message: str) -> None:  # noqa: F811
    before = _commands(client)
    reply = _ask(client, message)
    # Both clauses name devices, so a plan that covers only one of them is a silent partial result.
    assert len(_devices(reply)) != 1, reply
    assert reply["status"] not in {"ready", "answered"}, reply
    assert _commands(client) == before


def test_two_different_devices_in_one_request_are_confirmed_not_run(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    # The demo home starts with the TV and the bedroom light off, so "bật" changes both.
    reply = _ask(client, "Bật TV và bật đèn phòng ngủ")
    assert reply["status"] == "needs_confirmation", reply
    assert _devices(reply) == {"dev-living-tv", "dev-bedroom-light"}
    assert _commands(client) == before


def test_an_unnamed_group_of_one_device_is_confirmed_not_run(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    reply = _ask(client, "Đóng hết rèm trong nhà")
    assert reply["status"] == "needs_confirmation", reply
    assert _commands(client) == before


def test_a_named_single_command_still_runs_under_the_existing_policy(client: TestClient) -> None:  # noqa: F811
    reply = _ask(client, "Bật đèn phòng khách")
    assert reply["status"] == "ready", reply
    assert _devices(reply) == {"dev-living-light"}


def test_a_fully_read_satisfied_compound_request_is_answered_without_a_command(
    client: TestClient,  # noqa: F811
) -> None:
    before = _commands(client)
    reply = _ask(client, "Tắt đèn phòng khách và tắt điều hòa phòng ngủ giúp tôi")
    assert reply["status"] == "answered", reply
    assert _commands(client) == before


def test_a_satisfied_answer_does_not_cover_an_unread_clause(client: TestClient) -> None:  # noqa: F811
    before = _commands(client)
    reply = _ask(client, "Tắt TV và kéo rèm phòng khách lại")
    assert reply["status"] != "answered", reply
    assert _commands(client) == before


def test_two_clauses_on_the_same_named_device_still_form_one_plan(client: TestClient) -> None:  # noqa: F811
    reply = _ask(client, "Bật điều hòa phòng khách và đặt 27 độ")
    # Both clauses are about one device, which the wording names: the plan covers it, nothing more.
    assert _devices(reply) == {"dev-living-ac"}, reply
    assert reply["status"] in {"ready", "needs_confirmation"}, reply


# An exclusion written inside one request ("trừ TV") must keep that device out of any runnable plan.
# The router does not yet parse inline exclusions (see PHASE_6B_ORACLE_FAILURE_ANALYSIS.md, cluster
# E); until it does, such a request must not be planned, and no device may be changed for it.
INLINE_EXCLUSIONS = [
    ("Tắt mọi thiết bị trong phòng khách trừ TV", "dev-living-tv"),
    ("Tắt hết đèn, trừ cái ở phòng khách", "dev-living-light"),
]


@pytest.mark.parametrize(("message", "excluded"), INLINE_EXCLUSIONS)
def test_an_inline_exclusion_is_never_planned_as_an_action(
    client: TestClient,  # noqa: F811
    message: str,
    excluded: str,
) -> None:
    before = _commands(client)
    reply = _ask(client, message)
    if reply["status"] in {"ready", "needs_confirmation"}:
        assert excluded not in _devices(reply), reply
    assert _commands(client) == before
