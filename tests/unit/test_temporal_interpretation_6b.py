"""Time and condition interpretation (ADR 0015, section 16.8).

The router never schedules an action. These tests check that a duration is not a time, that a
condition on the current state runs now, and that explicit times and real future conditions stay
advisory. Sentences here are variations beyond the evaluation dataset, not copies of its cases.
"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_intent_router import Chat, client  # noqa: F401 - fixture

from smarthome.agent.router import _CONDITIONAL
from smarthome.agent.vi_text import parse_time

NOON = datetime(2026, 12, 13, 15, 0)


def _commands(client: TestClient) -> list[object]:  # noqa: F811
    return client.portal.call(client.app.state.control.list_commands, "home-demo", 200)


@pytest.mark.parametrize(
    "text",
    ["ra ngoài một lát, nhớ lo mọi thứ", "đóng cửa sổ một lát rồi tắt đèn", "chờ tôi một lát"],
)
def test_a_duration_with_mot_lat_is_not_a_scheduled_time(text: str) -> None:
    assert parse_time(text, NOON) is None


@pytest.mark.parametrize(
    "text",
    ["bật đèn lát nữa", "tắt đèn chút nữa", "sau 10 phút tắt đèn", "ít phút nữa bật điều hòa"],
)
def test_a_real_later_time_is_still_a_future_intent(text: str) -> None:
    expression = parse_time(text, NOON)
    assert expression is not None and expression.temporal.kind == "future"


@pytest.mark.parametrize(
    "text",
    [
        "tắt tv nếu đang bật",
        "tắt đèn nếu còn sáng",
        "đóng rèm nếu vẫn mở",
        "tắt điều hòa nếu đang chạy",
    ],
)
def test_a_condition_on_the_current_state_is_not_a_schedule(text: str) -> None:
    assert _CONDITIONAL.search(text) is None


@pytest.mark.parametrize(
    "text",
    ["khi trời tối thì bật đèn", "nếu trời mưa thì đóng rèm", "mỗi tối bật đèn"],
)
def test_a_real_future_condition_is_still_conditional(text: str) -> None:
    assert _CONDITIONAL.search(text) is not None


def test_an_explicit_time_of_day_stays_advisory() -> None:
    expression = parse_time("bật đèn tối nay", NOON)
    assert expression is not None and expression.temporal.day == "today"


def test_a_state_condition_runs_now_and_sends_nothing_when_already_satisfied(
    client: TestClient,  # noqa: F811
) -> None:
    # The living television starts off, so "turn it off if it is on" is already satisfied.
    before = len(_commands(client))

    reply = Chat(client).say("Tắt TV phòng khách nếu đang bật")

    assert reply["status"] != "advisory"
    assert reply["route"] == "deterministic"
    assert len(_commands(client)) == before
