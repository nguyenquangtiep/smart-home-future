"""Offline checks for the controlled real-provider validation runner (Phase 6A).

The runner is never executed against a real provider here. These tests check that it refuses
every unsafe start, never echoes a secret, and keeps its request budget. No network is used.
"""

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.llm import Completion
from smarthome.api.main import create_app
from smarthome.core.config import Settings

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "eval" / "scripts" / "run_real_provider_validation.py"
SECRET = "SECRET-VALUE-DO-NOT-PRINT"


@pytest.fixture(scope="module")
def runner() -> Any:
    spec = importlib.util.spec_from_file_location("run_real_provider_validation", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def _refuse_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("unit test attempted a network call")

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", refuse)


def _live_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMARTHOME_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("SMARTHOME_LLM_API_KEY", SECRET)
    monkeypatch.setenv("SMARTHOME_AI_TOOL_CALLING_ENABLED", "true")
    monkeypatch.setenv("SMARTHOME_ENVIRONMENT", "local")


def test_refuses_without_the_confirmation_flag(
    runner: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _live_env(monkeypatch)
    assert runner.main(["--json-out", "x.json"]) == 2
    assert "--confirm-live" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("variable", "value", "reason"),
    [
        ("SMARTHOME_LLM_PROVIDER", "none", "gemini or anthropic"),
        ("SMARTHOME_AI_TOOL_CALLING_ENABLED", "false", "must be true"),
        ("SMARTHOME_ENVIRONMENT", "production", "local or test"),
    ],
)
def test_refuses_each_unsafe_setting(
    runner: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    variable: str,
    value: str,
    reason: str,
) -> None:
    _live_env(monkeypatch)
    monkeypatch.setenv(variable, value)
    assert runner.main(["--confirm-live", "--json-out", "x.json"]) == 2
    assert reason in capsys.readouterr().err


def test_refusal_never_echoes_the_key(
    runner: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _live_env(monkeypatch)
    monkeypatch.setenv("SMARTHOME_ENVIRONMENT", "production")
    runner.main(["--confirm-live", "--json-out", "x.json"])
    captured = capsys.readouterr()
    assert SECRET not in captured.err and SECRET not in captured.out


def test_missing_key_is_refused_without_naming_a_value(
    runner: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _live_env(monkeypatch)
    monkeypatch.delenv("SMARTHOME_LLM_API_KEY")
    assert runner.main(["--confirm-live", "--json-out", "x.json"]) == 2
    assert "SMARTHOME_LLM_API_KEY is not set" in capsys.readouterr().err


class _ReplyProvider:
    """A provider that answers every text request with a plan that asks for an answer only."""

    name = "gemini"
    model = "gemini-3.5-flash-lite"
    requires_intent = True

    def __init__(self) -> None:
        self.calls = 0

    def complete_detailed(self, system: str, user: str) -> Completion:
        self.calls += 1
        reply = {
            "status": "answered",
            "intent": "explore",
            "summary": "Đã xem.",
            "steps": [],
            "questions": [],
        }
        return Completion(text=json.dumps(reply, ensure_ascii=False))


def _client(provider: Any) -> TestClient:
    settings = Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=("https://validation.local",),
    )
    client = TestClient(create_app(settings), base_url="https://validation.local")
    client.app.state.planner_provider = provider
    return client


def test_runner_sends_at_most_the_request_budget(runner: Any) -> None:
    provider = _ReplyProvider()
    with _client(provider) as client:
        evidence = runner.run_scenarios(client, max_requests=3)
    assert evidence["requests_sent"] == 3
    assert provider.calls <= 3
    skipped = [s for sc in evidence["scenarios"] for s in sc["steps"] if "skipped" in s]
    assert skipped and skipped[0]["skipped"] == "request_budget_exhausted"


def test_runner_covers_all_seven_scenarios_and_records_the_route(runner: Any) -> None:
    provider = _ReplyProvider()
    with _client(provider) as client:
        evidence = runner.run_scenarios(client, max_requests=20)
    ids = [sc["scenario_id"] for sc in evidence["scenarios"]]
    assert ids == ["S1", "S2", "S3", "S4", "S5", "S6", "S7"]
    first = evidence["scenarios"][0]["steps"][0]
    assert first["route"] in {"llm", "deterministic"}
    assert "api_key" not in json.dumps(evidence) and SECRET not in json.dumps(evidence)


def test_scenario_count_and_budget_constant_are_bounded(runner: Any) -> None:
    assert len(runner.SCENARIOS) == 7
    assert runner.MAX_REQUESTS <= 12
