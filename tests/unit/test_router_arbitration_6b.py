"""Phase 6B: router arbitration through the application entry point (ADR 0015, section 4.8).

Every test calls POST /plans with the deterministic router enabled, exactly as the application does.
Nothing here sets ``use_router=False``. The provider is a counting double: no network, no key.

The contract tested: a deterministic result is final only when the router reads every word of the
request. A plan or a no-op answer that leaves words unexplained goes to the model path instead, so a
partly read request cannot be reported as done. No phrase is special-cased.
"""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.llm import Completion
from smarthome.api.main import create_app
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID

ORIGIN = "https://home.example"
BASE = f"/api/v1/homes/{HOME_ID}"
PLANS = f"{BASE}/plans"
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}


class CountingProvider:
    """Records each call; answers with a fixed text reply. Never touches the network."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"

    def __init__(self, reply: dict[str, Any] | None = None) -> None:
        self.reply = reply or {"status": "clarify", "summary": "", "steps": [],
                               "questions": ["Bạn muốn điều khiển thiết bị nào?"]}  # fmt: skip
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        return json.dumps(self.reply)

    def complete_detailed(self, system: str, user: str) -> Completion:
        self.calls += 1
        return Completion(text=json.dumps(self.reply), input_tokens=10, output_tokens=5,
                          model_version=self.model)  # fmt: skip


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
        verify_timeout_s=0.5,
        dispatch_timeout_s=0.2,
    )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(_settings()), base_url=ORIGIN) as opened:
        opened.app.state.planner_provider = CountingProvider()
        yield opened


def _provider(client: TestClient) -> CountingProvider:
    provider: CountingProvider = client.app.state.planner_provider
    return provider


def _ask(client: TestClient, message: str, headers: dict[str, str] = OWNER) -> dict[str, Any]:
    response = client.post(PLANS, json={"message": message, "history": []}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _commands(client: TestClient) -> int:
    return len(client.get(f"{BASE}/commands", headers=OWNER).json())


# --- Fully read requests stay deterministic: zero model calls -----------------------------------


def test_a_fully_read_command_is_handled_without_the_model(client: TestClient) -> None:
    reply = _ask(client, "Bật đèn phòng khách")
    assert reply["route"] == "deterministic"
    assert reply["steps"], reply
    assert _provider(client).calls == 0


def test_a_fully_read_satisfied_request_is_answered_without_the_model(client: TestClient) -> None:
    # Both named devices are already off in the demo home: the answer is correct and final.
    reply = _ask(client, "Tắt đèn phòng khách và tắt điều hòa phòng ngủ giúp tôi")
    assert reply["route"] == "deterministic"
    assert reply["status"] == "answered"
    assert _provider(client).calls == 0


# --- Partly read requests reach the model path: never a silent partial result ---------------------


def test_the_ai_ctx_01_second_turn_reaches_the_model_instead_of_an_empty_answer(
    client: TestClient,
) -> None:
    reply = _ask(
        client,
        "TÔI VÀO PHÒNG NGỦ, GIÚP TÔI TẮT CÁC THIẾT BỊ ĐANG BẬT Ở PHÒNG KHÁCH",
    )
    assert reply["route"] == "llm"
    assert _provider(client).calls == 1


def test_a_partly_read_curtain_request_is_not_reported_as_already_satisfied(
    client: TestClient,
) -> None:
    # The TV part is already satisfied. The curtain part is unread, so the model must decide.
    reply = _ask(client, "Tắt TV và kéo rèm phòng khách lại")
    assert reply["route"] == "llm"
    assert reply["status"] != "answered"
    assert _provider(client).calls == 1


def test_partly_read_request_without_a_provider_says_it_was_not_understood(
    client: TestClient,
) -> None:
    client.app.state.planner_provider = None
    reply = _ask(client, "Tắt TV và kéo rèm phòng khách lại")
    assert reply["status"] == "llm_unavailable"
    assert reply["steps"] == []
    # The true cause: the request was not fully read. It is not reported as the AI being off.
    assert "chưa hiểu hết" in reply["summary"]
    assert "trợ lý AI" not in reply["summary"]


def test_a_fully_read_request_still_works_without_a_provider(client: TestClient) -> None:
    client.app.state.planner_provider = None
    reply = _ask(client, "Đóng rèm phòng khách")
    assert reply["route"] == "deterministic"
    assert reply["steps"]


# --- Denial is final and is not routed around ----------------------------------------------------


def test_a_lock_request_is_held_by_policy_on_the_deterministic_path(client: TestClient) -> None:
    # A member may act on the lock, but unlocking is a security action: the existing policy requires
    # confirmation. "can_run" only means the plan may enter the approval flow. The check is on the
    # step outcome and on the absence of any command.
    before = _commands(client)
    reply = _ask(client, "Mở khóa cửa chính giúp tôi", headers=MEMBER)
    assert reply["route"] == "deterministic"
    assert reply["status"] == "needs_confirmation"
    lock_steps = [s for s in reply["steps"] if s["device_id"] == "dev-front-lock"]
    assert lock_steps and all(s["outcome"] == "require_confirmation" for s in lock_steps)
    assert _commands(client) == before
    assert _provider(client).calls == 0


def test_partial_reading_does_not_turn_a_held_action_into_a_model_plan(client: TestClient) -> None:
    before = _commands(client)
    reply = _ask(client, "Mở khóa cửa trước và kéo rèm phòng khách lại", headers=MEMBER)
    assert reply["can_run"] is False
    assert _commands(client) == before


def test_queries_are_not_sent_to_the_model_by_the_guard(client: TestClient) -> None:
    reply = _ask(client, "Đèn phòng khách đang bật không?")
    assert reply["route"] == "deterministic"
    assert _provider(client).calls == 0
