"""Multi-turn conversation (V6 CP4): short answers, refinement, exclusions, topic changes, cancel.

The client keeps the history and echoes the signed context, as the web client does. Model replies
are scripted, so these tests check how the application carries context between turns, not how well
a real model would use it.
"""

from typing import Any

from fastapi.testclient import TestClient
from tests.unit import test_conversational_contract as contract
from tests.unit.test_conversational_contract import (
    OWNER,
    PLANS,
    ScriptedProvider,
    _commands,
    _reply,
)

# The client fixture is the one defined with the contract tests.
client = contract.client

LIVING_AC_25 = {"device_id": "dev-living-ac", "capability": "target_temperature", "value": 25}
LIVING_LIGHT_ON = {"device_id": "dev-living-light", "capability": "on_off", "value": True}


class Chat:
    """A client-side conversation: keeps history and echoes the context of the last reply."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.history: list[dict[str, str]] = []
        self.context: dict[str, Any] | None = None
        self.token: str | None = None

    def say(self, message: str) -> dict[str, Any]:
        body: dict[str, Any] = {"message": message, "history": self.history[-10:]}
        if self.context is not None:
            body["context"], body["context_token"] = self.context, self.token
        resp = self.client.post(PLANS, json=body, headers=OWNER)
        assert resp.status_code == 200, resp.text
        reply: dict[str, Any] = resp.json()
        self.context, self.token = reply["context"], reply["context_token"]
        text = reply["summary"] or " ".join(reply["questions"]) or "ok"
        self.history += [
            {"role": "user", "text": message},
            {"role": "assistant", "text": text[:600]},
        ]
        return reply


def _household(provider: ScriptedProvider, call: int) -> str:
    _, user = provider.prompts[call]
    return user


def test_short_answer_to_a_clarifying_question_keeps_the_original_need(client: TestClient) -> None:
    provider = ScriptedProvider(
        _reply(
            "clarify",
            "Bạn đang ở phòng nào để tôi chỉnh cho đúng?",
            questions=["Bạn đang ở phòng nào?"],
        ),
        _reply("plan", "Hạ điều hòa phòng khách xuống 25 độ.", steps=[LIVING_AC_25]),
        _reply("plan", "Hạ điều hòa phòng khách xuống 25 độ.", steps=[LIVING_AC_25]),
    )
    client.app.state.planner_provider = provider
    chat = Chat(client)
    first = chat.say("Tôi thấy nóng quá.")
    assert first["status"] == "clarify" and first["questions"]
    second = chat.say("Phòng khách.")
    # The short answer is read together with the earlier need, not as a standalone request. The
    # earlier need is indirect, so the model's plan is not run: the server offers its checked steps.
    prompt = _household(provider, 1)
    assert "Tôi thấy nóng quá." in prompt and "Phòng khách." in prompt
    assert second["status"] == "needs_confirmation" and second["steps"]
    assert all(s["outcome"] == "require_confirmation" for s in second["steps"])
    assert second["context"]["offer"] and "Bạn có muốn" in second["questions"][0]
    assert _commands(client) == []
    # Only an acceptance of that offer runs exactly its steps.
    accepted = chat.say("Ừ, làm đi.")
    assert accepted["status"] in {"ready", "needs_confirmation"} and accepted["can_run"] is True
    assert _commands(client) == []  # the plan is only proposed; nothing was sent


def test_refinement_of_a_previous_answer_sees_that_answer(client: TestClient) -> None:
    provider = ScriptedProvider(
        _reply("answer", "Bạn có thể hạ điều hòa xuống 25 độ cho mát hơn."),
        _reply("answer", "27 độ thì dễ chịu hơn khi ngủ, và tiết kiệm điện hơn."),
    )
    client.app.state.planner_provider = provider
    chat = Chat(client)
    chat.say("Tôi thấy nóng quá.")
    refined = chat.say("Vậy 27 độ thì sao?")
    assert refined["status"] == "answered" and refined["can_run"] is False
    assert "25 độ" in _household(provider, 1)  # the earlier suggestion is in the history


def test_stated_preference_is_carried_into_the_next_request(client: TestClient) -> None:
    provider = ScriptedProvider(
        _reply("answer", "Tôi sẽ giữ nhiệt độ vừa phải."),
        _reply("answer", "Nên để quạt chạy nhẹ là đủ."),
    )
    client.app.state.planner_provider = provider
    chat = Chat(client)
    chat.say("Tôi muốn mát vừa phải, sợ lạnh quá.")
    chat.say("Vậy nên làm gì tiếp?")
    assert "mát vừa phải" in _household(provider, 1)


def test_conflicting_occupants_are_asked_rather_than_settled_silently(client: TestClient) -> None:
    provider = ScriptedProvider(
        _reply("clarify", "Hai người đang cần hai mức khác nhau.", questions=["Ai ưu tiên hơn?"]),
    )
    client.app.state.planner_provider = provider
    body = Chat(client).say("Mẹ tôi thấy lạnh, còn tôi thì thấy nóng.")
    assert body["status"] == "clarify" and body["questions"] == ["Ai ưu tiên hơn?"]
    assert body["steps"] == [] and body["can_run"] is False
    assert _commands(client) == []


def test_a_topic_change_does_not_inherit_the_earlier_need(client: TestClient) -> None:
    provider = ScriptedProvider(
        _reply("clarify", "Bạn đang ở phòng nào?", questions=["Bạn đang ở phòng nào?"]),
    )
    client.app.state.planner_provider = provider
    chat = Chat(client)
    chat.say("Tôi thấy nóng quá.")
    calls = len(provider.prompts)
    # A status question about another device is answered deterministically, with no model call.
    status = chat.say("Đèn phòng ngủ đang bật không?")
    assert status["status"] == "answered" and status["route"] == "deterministic"
    assert len(provider.prompts) == calls


def test_an_answer_after_a_plan_replaces_it_without_running_it(client: TestClient) -> None:
    provider = ScriptedProvider(
        _reply("answer", "Đèn phòng khách đang tắt. Bạn muốn tôi bật không?"),
    )
    client.app.state.planner_provider = provider
    chat = Chat(client)
    first = chat.say("Bật đèn phòng khách giúp tôi.")
    assert first["can_run"] is True
    second = chat.say("Cho tôi biết đèn đang thế nào đã, có nên bật không?")
    assert second["status"] == "answered" and second["can_run"] is False
    assert second["digest"] is None and second["plan_id"] != first["plan_id"]
    assert _commands(client) == []


def test_cancelling_after_a_plan_sends_nothing_and_asks_no_model(client: TestClient) -> None:
    provider = ScriptedProvider(_reply("plan", "Bật đèn phòng khách.", steps=[LIVING_LIGHT_ON]))
    client.app.state.planner_provider = provider
    chat = Chat(client)
    chat.say("Nên bật đèn phòng khách không?")
    calls = len(provider.prompts)
    cancelled = chat.say("Thôi, hủy đi.")
    assert cancelled["status"] == "cancelled" and cancelled["can_run"] is False
    assert cancelled["cancelled"] is True
    assert len(provider.prompts) == calls and _commands(client) == []


def test_a_mixed_request_keeps_every_device_it_names(client: TestClient) -> None:
    # One room is named with a type ("đèn phòng khách") and a second light by its room: the second
    # light is named too, and it must not be dropped because its room was not in the first part.
    provider = ScriptedProvider(_reply("answer", "Tôi sẽ không thay đổi gì lúc này."))
    client.app.state.planner_provider = provider
    Chat(client).say("Bật đèn phòng khách và đèn phòng ngủ, tắt tivi")
    user = provider.prompts[0][1]
    household = user.split("<household_data>")[1].split("</household_data>")[0]
    assert "dev-bedroom-light" in household and "dev-living-light" in household


def test_a_refinement_of_a_future_intent_never_becomes_runnable(client: TestClient) -> None:
    # The future intent comes from the model (advisory). The refinement names no time, so it must
    # inherit the future intent: a temperature change now would be a real command, so it stays
    # advisory.
    provider = ScriptedProvider(_reply("advisory", "Chuẩn bị lúc 19:00.", steps=[LIVING_AC_25]))
    client.app.state.planner_provider = provider
    chat = Chat(client)
    first = chat.say("Tối nay 7h tôi về nhà, hãy chuẩn bị.")
    assert first["status"] == "advisory" and first["can_run"] is False
    calls = len(provider.prompts)
    refined = chat.say("để 25 độ")
    assert refined["status"] == "advisory" and refined["can_run"] is False
    assert refined["digest"] is None
    assert len(provider.prompts) == calls  # the refinement is decided without another model call
    assert _commands(client) == []


def test_an_explicit_request_to_act_now_is_the_only_way_to_run_it(client: TestClient) -> None:
    provider = ScriptedProvider(_reply("advisory", "Chuẩn bị lúc 19:00.", steps=[LIVING_AC_25]))
    client.app.state.planner_provider = provider
    chat = Chat(client)
    chat.say("Tối nay 7h tôi về nhà, hãy chuẩn bị.")
    now = chat.say("Đặt điều hòa phòng khách 25 độ bây giờ.")
    assert now["status"] == "ready" and now["can_run"] is True
    assert _commands(client) == []  # planning creates no command; only an approved execution does
