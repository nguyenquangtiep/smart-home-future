"""Regressions from the December QA report: H-01 (about to arrive), H-02 (several verbs, one absent
device kind) and H-03 (English cool-down request after a light).

Only the simulated demo home is used. The model is a scripted double, and the network is refused.
Creating a plan never dispatches a device command: the tests compare the command list before/after.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_conversational_contract import ScriptedProvider, _commands, _reply

from smarthome.agent.context import ConversationContext
from smarthome.agent.planner import snapshot
from smarthome.agent.router import (
    CONTRADICTION,
    DEVICE_TYPE_UNSUPPORTED,
    ENGLISH_UNSUPPORTED,
    route,
)
from smarthome.agent.vi_text import normalize, parse_time
from smarthome.api.main import create_app
from smarthome.control.policy import Actor
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import Role

ORIGIN = "https://home.example"
BASE = f"/api/v1/homes/{HOME_ID}"
PLANS = f"{BASE}/plans"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}

H01_REQUEST = (
    "Tôi sắp về đến cổng, mở khóa cửa chính giúp tôi và bật bình nóng lạnh luôn nhé, cảm ơn"
)
H02_REQUEST = "Tắt hết đèn trong nhà và bật máy giặt"
H03_REQUEST = "It's too hot in the living room, can you cool it down a bit?"
LIVING_LIGHT = "dev-living-light"
FRONT_LOCK = "dev-front-lock"
WATER_HEATER = "dev-water-heater"
UNLOCK_STEP = {"device_id": FRONT_LOCK, "capability": "lock", "value": "unlocked"}
WATER_ON_STEP = {"device_id": WATER_HEATER, "capability": "on_off", "value": True}


class RefusedProvider:
    """A provider that must never be called: any call fails the test."""

    name = "gemini"
    model = "gemini-test"

    def complete(self, system: str, user: str) -> str:
        raise AssertionError("the model must not be called for this request")

    def complete_detailed(self, system: str, user: str) -> Any:
        raise AssertionError("the model must not be called for this request")


@pytest.fixture(autouse=True)
def _refuse_llm_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("unit test attempted a real LLM network call")

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", refuse)


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
        verify_timeout_s=0.5,
        dispatch_timeout_s=0.2,
    )
    with TestClient(create_app(settings), base_url=ORIGIN) as c:
        c.app.state.planner_provider = None
        yield c


class Chat:
    """A client-side conversation: keeps history and echoes the signed context it was given."""

    def __init__(self, client: TestClient, user: dict[str, str] = OWNER) -> None:
        self.client = client
        self.user = user
        self.history: list[dict[str, str]] = []
        self.context: dict[str, Any] | None = None
        self.token: str | None = None

    def say(self, message: str) -> dict[str, Any]:
        body: dict[str, Any] = {"message": message, "history": self.history[-10:]}
        if self.context is not None:
            body["context"], body["context_token"] = self.context, self.token
        resp = self.client.post(PLANS, json=body, headers=self.user)
        assert resp.status_code == 200, resp.text
        reply: dict[str, Any] = resp.json()
        self.context, self.token = reply["context"], reply["context_token"]
        text = reply["summary"] or " ".join(reply["questions"]) or "ok"
        self.history += [
            {"role": "user", "text": message},
            {"role": "assistant", "text": text[:600]},
        ]
        return reply


def _steps(reply: dict[str, Any]) -> list[tuple[str, str, Any]]:
    return [(s["device_id"], s["capability"], s["value"]) for s in reply["steps"]]


def _device_state(client: TestClient, device_id: str, kind: str) -> object:
    devices = client.get(f"{BASE}/devices", headers=OWNER).json()
    device = next(d for d in devices if d["id"] == device_id)
    return next(c["value"] for c in device["capabilities"] if c["kind"] == kind)


def _run_plan(client: TestClient, reply: dict[str, Any]) -> None:
    approve = client.post(
        f"{PLANS}/{reply['plan_id']}/approve", json={"digest": reply["digest"]}, headers=OWNER
    )
    assert approve.status_code == 200, approve.text
    run = client.post(f"{PLANS}/{reply['plan_id']}/execute", headers=OWNER)
    assert run.status_code == 200, run.text


def _snapshot(client: TestClient) -> Any:
    actor = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
    return snapshot(actor, client.app.state.control)


def _now_in_demo(client: TestClient) -> Any:
    return _snapshot(client).now


def _route(client: TestClient, message: str) -> Any:
    """The deterministic route for one message with no prior context. Pure: changes nothing."""
    return route(message, ConversationContext(), _snapshot(client))


# ---- H-01: "about to arrive" is a request for now -----------------------------------------------


def test_h01_about_to_arrive_is_not_read_as_a_future_time(client: TestClient) -> None:
    now = _now_in_demo(client)
    assert parse_time(normalize(H01_REQUEST), now) is None
    # Future phrasing keeps its temporal marker (negative controls).
    assert parse_time(normalize("Khi tôi sắp về, mở khóa cửa chính"), now) is not None
    assert parse_time(normalize("Tôi sẽ về lúc 19 giờ"), now) is not None
    assert parse_time(normalize("Tối nay 7h tôi về nhà"), now) is not None


def test_h01_request_is_not_advisory_and_dispatches_nothing_without_approval(
    client: TestClient,
) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(
            "plan", "Mở khóa cửa chính và bật bình nóng lạnh.", steps=[UNLOCK_STEP, WATER_ON_STEP]
        )
    )
    before = len(_commands(client))
    reply = Chat(client).say(H01_REQUEST)
    # Creating the plan is not a dispatch: the lock is still locked and no command was sent.
    assert len(_commands(client)) == before
    assert _device_state(client, FRONT_LOCK, "lock") == "locked"
    assert reply["status"] == "needs_confirmation"
    assert reply["status"] != "advisory" and reply["temporal"] is None
    assert reply["can_run"] is True and reply["digest"] is not None
    assert {step["device_id"] for step in reply["steps"]} == {FRONT_LOCK, WATER_HEATER}
    assert "TEMPORAL_ADVISORY" not in reply["guardrails"]


def test_h01_lock_step_still_needs_the_owner_to_approve(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(
            "plan", "Mở khóa cửa chính và bật bình nóng lạnh.", steps=[UNLOCK_STEP, WATER_ON_STEP]
        )
    )
    reply = Chat(client, MEMBER).say(H01_REQUEST)
    assert reply["status"] == "needs_confirmation"
    approve = client.post(
        f"{PLANS}/{reply['plan_id']}/approve", json={"digest": reply["digest"]}, headers=MEMBER
    )
    assert approve.status_code == 403 and approve.json()["detail"]["code"] == "OWNER_REQUIRED"
    assert _device_state(client, FRONT_LOCK, "lock") == "locked"


def test_h01_later_arrival_stays_advisory_and_never_runs(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply(
            "plan", "Mở khóa cửa chính và bật bình nóng lạnh.", steps=[UNLOCK_STEP, WATER_ON_STEP]
        )
    )
    before = len(_commands(client))
    reply = Chat(client).say("Khi tôi sắp về, mở khóa cửa chính và bật bình nóng lạnh giúp tôi.")
    assert reply["status"] == "advisory" and reply["can_run"] is False
    assert reply["digest"] is None and reply["temporal"]["kind"] == "future"
    assert "TEMPORAL_ADVISORY" in reply["guardrails"]
    assert len(_commands(client)) == before


# ---- H-02: each clause keeps its own verb; the absent device kind is reported, not planned ------


def _turn_living_light_on(client: TestClient) -> None:
    reply = Chat(client).say("Bật đèn trần phòng khách")
    assert reply["status"] == "ready"
    _run_plan(client, reply)
    assert _device_state(client, LIVING_LIGHT, "on_off") is True


def test_h02_lights_off_are_planned_and_the_absent_washer_is_reported(client: TestClient) -> None:
    _turn_living_light_on(client)
    before = len(_commands(client))
    reply = Chat(client).say(H02_REQUEST)
    assert reply["route"] == "deterministic" and reply["status"] == "needs_confirmation"
    assert reply["can_run"] is True and reply["digest"] is not None
    # The lights are the reviewable plan; the living light is the one that is on. The bedroom light
    # is already off, so it is not sent again.
    assert _steps(reply) == [(LIVING_LIGHT, "on_off", False)]
    # The washing machine is named as absent, never planned: the only step is the light.
    assert any("máy giặt" in line for line in reply["details"])
    assert CONTRADICTION not in reply["guardrails"]
    assert len(_commands(client)) == before
    assert _device_state(client, LIVING_LIGHT, "on_off") is True


def test_h02_with_every_light_already_off_reports_the_absent_washer_without_steps(
    client: TestClient,
) -> None:
    reply = Chat(client).say(H02_REQUEST)
    assert reply["status"] == "answered" and reply["steps"] == []
    assert reply["can_run"] is False and reply["digest"] is None
    assert any("máy giặt" in line for line in reply["details"])


def test_h02_positive_control_turning_the_light_on_and_the_washer_on(client: TestClient) -> None:
    reply = Chat(client).say("Bật đèn phòng khách và bật máy giặt")
    assert reply["status"] == "needs_confirmation"
    assert _steps(reply) == [(LIVING_LIGHT, "on_off", True)]
    assert any("máy giặt" in line for line in reply["details"])


@pytest.mark.parametrize(
    "message",
    [
        "Bật đèn trần phòng khách, tắt đèn trần phòng khách và bật máy giặt",
        "Tắt đèn trần phòng khách và bật đèn trần phòng khách và bật máy giặt",
    ],
)
def test_h02_same_device_contradiction_still_asks_for_clarification(
    client: TestClient, message: str
) -> None:
    before = len(_commands(client))
    reply = Chat(client).say(message)
    assert reply["status"] == "clarify" and reply["steps"] == []
    assert CONTRADICTION in reply["guardrails"]
    assert len(_commands(client)) == before


def test_h02_the_ordinary_contradiction_is_kept_for_a_mixed_verb_request(
    client: TestClient,
) -> None:
    reply = Chat(client).say("Bật đèn và tắt đèn phòng khách và bật máy giặt")
    assert reply["status"] == "clarify" and reply["steps"] == []
    assert CONTRADICTION in reply["guardrails"]


def test_h02_an_ambiguous_clause_fails_closed_and_plans_nothing(client: TestClient) -> None:
    before = len(_commands(client))
    reply = Chat(client).say("Bật đèn và bật máy giặt")
    assert reply["status"] in ("clarify", "llm_unavailable")
    assert reply["steps"] == [] and reply["can_run"] is False
    assert len(_commands(client)) == before


def test_h02_the_clause_limit_fails_closed(client: TestClient) -> None:
    # Seven control clauses exceed the per-request limit (MAX_CLAUSES). Nothing runnable is built.
    message = (
        "Bật đèn phòng khách, bật đèn phòng ngủ, tắt TV, mở rèm phòng khách, tắt quạt, "
        "bật điều hòa phòng ngủ, bật máy giặt"
    )
    reply = Chat(client).say(message)
    assert reply["status"] not in ("ready", "needs_confirmation", "advisory")
    assert reply["steps"] == [] and reply["can_run"] is False


def test_a_single_absent_kind_keeps_its_own_refusal(client: TestClient) -> None:
    # The refusal of a single clause is unchanged: it names the phrase and runs nothing.
    decision = _route(client, "Bật máy giặt.")
    assert decision.kind == "refuse" and decision.reason == DEVICE_TYPE_UNSUPPORTED


# ---- H-03: an English request is asked again in Vietnamese, never answered from old context ----


def test_h03_english_cool_down_after_a_light_is_not_the_light_state(client: TestClient) -> None:
    recorder = ScriptedProvider()
    client.app.state.planner_provider = recorder
    chat = Chat(client)
    chat.say("Bật đèn trần phòng khách")
    reply = chat.say(H03_REQUEST)
    assert reply["status"] == "clarify" and reply["can_run"] is False
    assert ENGLISH_UNSUPPORTED in reply["guardrails"]
    assert reply["steps"] == [] and reply["details"] == []
    assert "tiếng Anh" in reply["questions"][0] and "tiếng Việt" in reply["questions"][0]
    assert "Trạng thái" not in reply["summary"]
    assert recorder.prompts == []  # the model is not asked to translate or guess


def test_h03_english_without_context_is_also_asked_again_in_vietnamese(client: TestClient) -> None:
    client.app.state.planner_provider = RefusedProvider()
    reply = Chat(client).say(H03_REQUEST)
    assert reply["status"] == "clarify" and ENGLISH_UNSUPPORTED in reply["guardrails"]


def test_h03_vietnamese_follow_up_about_the_light_keeps_working(client: TestClient) -> None:
    chat = Chat(client)
    chat.say("Bật đèn trần phòng khách")
    reply = chat.say("còn nó thì sao?")
    assert reply["status"] == "answered"
    assert any("Đèn trần phòng khách" in line for line in reply["details"])
    assert ENGLISH_UNSUPPORTED not in reply["guardrails"]


def test_h03_a_status_question_in_vietnamese_is_still_answered(client: TestClient) -> None:
    reply = Chat(client).say("Đèn trần phòng khách đang bật không?")
    assert reply["status"] == "answered"
    assert ENGLISH_UNSUPPORTED not in reply["guardrails"]


def test_h03_the_english_check_never_catches_vietnamese(client: TestClient) -> None:
    # A Vietnamese request is never mistaken for English, and its words are read as before.
    decision = _route(client, "Bật đèn trần phòng khách")
    assert decision.kind == "plan" and decision.reason != ENGLISH_UNSUPPORTED


# ---- Review follow-up: narrow arrival cue rule (H-01) -------------------------------------------

BEDROOM_LIGHT = "dev-bedroom-light"
LIVING_AC = "dev-living-ac"


@pytest.mark.parametrize(
    "message",
    [
        # No clear immediate cue: stays conservative and advisory, as before.
        "Tôi sắp về đến cổng, mở khóa cửa chính giúp tôi",
        # An explicit later time wins over the arrival background.
        "Tôi sắp về đến cổng, 19 giờ mở khóa cửa chính luôn nhé",
        # A subordinate trigger ("khi ... sắp về") is future, even with an immediate word.
        "Khi tôi sắp về, mở khóa cửa chính ngay nhé",
    ],
)
def test_h01_future_arrival_cases_are_advisory_and_never_dispatch(
    client: TestClient, message: str
) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply("plan", "Mở khóa cửa chính.", steps=[UNLOCK_STEP])
    )
    before = len(_commands(client))
    reply = Chat(client).say(message)
    assert reply["status"] == "advisory"
    assert reply["can_run"] is False and reply["digest"] is None
    assert "TEMPORAL_ADVISORY" in reply["guardrails"]
    assert len(_commands(client)) == before
    assert _device_state(client, FRONT_LOCK, "lock") == "locked"


def test_h01_arrival_with_ngay_bay_gio_is_now_and_still_needs_approval(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedProvider(
        _reply("plan", "Mở khóa cửa chính.", steps=[UNLOCK_STEP])
    )
    message = "Tôi sắp về đến cổng, mở khóa cửa chính ngay bây giờ"
    assert parse_time(normalize(message), _now_in_demo(client)) is None
    before = len(_commands(client))
    reply = Chat(client).say(message)
    assert reply["status"] != "advisory" and reply["temporal"] is None
    # Immediate, so it is reviewed like any request for now: nothing is dispatched by planning.
    assert len(_commands(client)) == before
    assert _device_state(client, FRONT_LOCK, "lock") == "locked"


# ---- Review follow-up: both simulated lights on, washer reported (H-02, positive) ---------------


def test_h02_both_lights_on_are_both_reviewable_and_the_washer_is_reported(
    client: TestClient,
) -> None:
    _turn_living_light_on(client)
    bedroom = Chat(client).say("Bật đèn phòng ngủ")
    assert bedroom["status"] == "ready"
    _run_plan(client, bedroom)
    assert _device_state(client, BEDROOM_LIGHT, "on_off") is True

    before = len(_commands(client))
    reply = Chat(client).say("Tắt hết đèn trong nhà và bật máy giặt")
    assert reply["status"] == "needs_confirmation" and reply["can_run"] is True
    assert {step["device_id"] for step in reply["steps"]} == {LIVING_LIGHT, BEDROOM_LIGHT}
    assert all(step["value"] is False for step in reply["steps"])
    assert any("máy giặt" in line for line in reply["details"])
    # Planning dispatches nothing: both lights are still on.
    assert len(_commands(client)) == before
    assert _device_state(client, LIVING_LIGHT, "on_off") is True
    assert _device_state(client, BEDROOM_LIGHT, "on_off") is True


# ---- Review follow-up: explicit climate request after a light (H-03) ----------------------------


@pytest.mark.parametrize(
    "message",
    ["Phòng khách nóng quá, làm mát giúp mình", "Làm mát phòng khách giúp tôi"],
)
def test_h03_vague_climate_request_after_a_light_asks_for_a_target(
    client: TestClient, message: str
) -> None:
    client.app.state.planner_provider = RefusedProvider()
    chat = Chat(client)
    chat.say("Bật đèn trần phòng khách")
    before = len(_commands(client))
    light_before = _device_state(client, LIVING_LIGHT, "on_off")
    reply = chat.say(message)
    assert reply["status"] == "clarify" and reply["can_run"] is False
    assert reply["steps"] == [] and reply["digest"] is None
    assert "COOLING_NEEDS_TARGET" in reply["guardrails"]
    assert any("độ" in question for question in reply["questions"])
    # The earlier light is never recycled as the action: no step and no command for it.
    assert len(_commands(client)) == before
    assert _device_state(client, LIVING_LIGHT, "on_off") == light_before


def test_h03_cooling_with_a_degree_value_reuses_the_ac_plan_not_the_light(
    client: TestClient,
) -> None:
    chat = Chat(client)
    chat.say("Bật đèn trần phòng khách")
    before = len(_commands(client))
    reply = chat.say("Làm mát phòng khách 25 độ giúp tôi")
    assert reply["status"] == "needs_confirmation" and reply["can_run"] is True
    assert {step["device_id"] for step in reply["steps"]} == {LIVING_AC}
    assert LIVING_LIGHT not in {step["device_id"] for step in reply["steps"]}
    assert len(_commands(client)) == before


def test_h03_cooling_with_a_percent_is_not_guessed(client: TestClient) -> None:
    chat = Chat(client)
    chat.say("Bật đèn trần phòng khách")
    reply = chat.say("Làm mát phòng khách 50%")
    assert reply["status"] == "clarify" and reply["steps"] == []
    assert "COOLING_NEEDS_TARGET" in reply["guardrails"]


def test_h03_vietnamese_follow_up_after_cooling_question_still_answers_the_light(
    client: TestClient,
) -> None:
    chat = Chat(client)
    chat.say("Bật đèn trần phòng khách")
    chat.say("Làm mát phòng khách giúp tôi")
    reply = chat.say("còn nó thì sao?")
    assert reply["status"] == "answered"
    assert any("Đèn trần phòng khách" in line for line in reply["details"])
