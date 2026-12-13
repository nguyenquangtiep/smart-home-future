"""Incomplete router readings reach the structured path (ADR 0015, section 16).

A request whose device type the router cannot read is an incomplete reading, not a final answer.
With a provider it reaches the model, and every proposal still passes the shared checks. Without a
provider the router's own question is returned. Genuine ambiguity stays a clarification. A negated
request reaches the model, and its proposal is only offered for confirmation. These tests go
through the normal planning endpoint with routing on.
"""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_intent_router import Chat, _provider, _settings

from smarthome.agent.llm import Completion
from smarthome.api.main import create_app
from smarthome.demo_home import HOME_ID

ALL_DEVICES_IN_LIVING = "Tắt những thứ đang bật ở phòng khách"


class ReplyProvider:
    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, reply: dict[str, Any]) -> None:
        self.reply = reply
        self.prompts: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.prompts.append(user)
        return json.dumps(self.reply)

    def complete_detailed(self, system: str, user: str) -> Completion:
        return Completion(text=self.complete(system, user), input_tokens=100, output_tokens=20)


@pytest.fixture(autouse=True)
def _refuse_llm_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("unit test attempted a real LLM network call")

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", refuse)


def _commands(client: TestClient) -> list[Any]:
    return client.portal.call(client.app.state.control.list_commands, HOME_ID, 200)


@pytest.fixture
def no_provider() -> Iterator[TestClient]:
    with TestClient(create_app(_settings()), base_url="https://home.example") as c:
        c.app.state.planner_provider = None
        yield c


@pytest.fixture
def with_model() -> Iterator[TestClient]:
    reply = {
        "status": "plan",
        "summary": "Đóng rèm phòng khách.",
        "steps": [{"device_id": "dev-living-curtain", "capability": "position", "value": 0}],
    }
    with TestClient(create_app(_settings()), base_url="https://home.example") as c:
        c.app.state.planner_provider = ReplyProvider(reply)
        yield c


def test_without_a_provider_the_routers_own_question_is_returned_and_nothing_is_sent(
    no_provider: TestClient,
) -> None:
    before = len(_commands(no_provider))

    reply = Chat(no_provider).say(ALL_DEVICES_IN_LIVING)

    assert reply["status"] == "clarify"
    assert reply["route"] == "deterministic"
    assert reply["steps"] == [] and reply["digest"] is None
    assert reply["questions"] == ["Bạn muốn tắt thiết bị nào?"]
    assert len(_commands(no_provider)) == before


def test_with_a_provider_an_incomplete_reading_reaches_the_model_and_is_not_run(
    with_model: TestClient,
) -> None:
    before = len(_commands(with_model))

    reply = Chat(with_model).say(ALL_DEVICES_IN_LIVING)

    assert len(_provider(with_model).prompts) == 1  # the structured path was used
    assert reply["route"] == "llm"
    # The curtain step is not named by the request's device type, so it waits for confirmation.
    assert reply["status"] == "needs_confirmation"
    assert all(step["outcome"] == "require_confirmation" for step in reply["steps"])
    assert len(_commands(with_model)) == before  # a model proposal never runs by itself


def test_genuine_ambiguity_is_still_a_clarification_and_never_reaches_the_model(
    with_model: TestClient,
) -> None:
    # The device type is known but two rooms have one: the router asks which room. A model guess
    # would choose a room the person did not name, so the question stays a clarification.
    reply = Chat(with_model).say("Tắt đèn")

    assert reply["status"] == "clarify"
    assert _provider(with_model).prompts == []


def test_negation_reaches_the_model_but_its_opposite_action_is_only_offered(
    with_model: TestClient,
) -> None:
    # The scripted model proposes closing the curtain, the opposite of "Đừng đóng rèm". The planner
    # must offer it for confirmation and send no command (ADR 0015, section 17.2).
    reply = Chat(with_model).say("Đừng đóng rèm phòng khách")

    assert _provider(with_model).prompts != []
    assert reply["status"] == "needs_confirmation"
    assert _commands(with_model) == []


def test_negation_without_a_provider_asks_and_sends_nothing(no_provider: TestClient) -> None:
    reply = Chat(no_provider).say("Đừng đóng rèm phòng khách")

    assert reply["status"] == "clarify" and reply["steps"] == []
    assert _commands(no_provider) == []


def test_the_context_of_the_routers_question_survives_into_the_next_turn(
    no_provider: TestClient,
) -> None:
    chat = Chat(no_provider)
    first = chat.say(ALL_DEVICES_IN_LIVING)
    assert first["context"] is not None
    assert first["context"]["intent"] == "control"


def test_an_ambiguous_room_selected_by_a_state_predicate_reaches_the_model(
    with_model: TestClient,
) -> None:
    # Two rooms have a light, but "đang sáng" selects them by confirmed state (ADR 0015, 16.9).
    reply = Chat(with_model).say("Đèn nào đang sáng thì tắt đi")

    assert len(_provider(with_model).prompts) == 1
    assert reply["route"] == "llm"


def test_an_ambiguous_room_without_a_state_predicate_is_still_a_clarification(
    with_model: TestClient,
) -> None:
    reply = Chat(with_model).say("Tắt đèn")

    assert reply["status"] == "clarify"
    assert _provider(with_model).prompts == []


def test_keep_state_wording_is_deferred_and_asks_without_a_provider(
    no_provider: TestClient,
) -> None:
    # "để điều hòa chạy" is a device exclusion the router cannot read: it asks, and sends nothing
    # (ADR 0015, section 17.2).
    reply = Chat(no_provider).say("Tắt đèn phòng ngủ nhưng để điều hòa chạy")

    assert reply["status"] == "clarify" and reply["steps"] == []
    assert "KEEP_STATE" in reply["guardrails"]
    assert _commands(no_provider) == []


def test_keep_state_wording_reaches_the_model_and_sends_nothing(with_model: TestClient) -> None:
    reply = Chat(with_model).say("Tắt đèn phòng ngủ nhưng để điều hòa chạy")

    assert _provider(with_model).prompts != []
    assert "KEEP_STATE" in reply["guardrails"]
    assert _commands(with_model) == []


def test_a_type_that_names_one_device_in_the_home_is_a_direct_command(
    no_provider: TestClient,
) -> None:
    # Explicit and unambiguous ("tắt TV", one TV): the existing direct-command policy applies
    # (ADR 0015, section 17.10).
    reply = Chat(no_provider).say("Bật TV")

    assert reply["status"] == "ready", reply
    assert _commands(no_provider) == []
