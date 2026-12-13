"""The test-only model double cannot be activated outside a local QA run (ADR 0015, section 17.9).

These tests check the activation guard, the absence of any route that selects a provider, and that
production source code never imports the double.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.qa.serve_model_path import (
    ACTIVATION_VARIABLE,
    QaDoubleRefused,
    assert_double_allowed,
    build_qa_app,
)

from smarthome.api.main import create_app
from smarthome.core.config import Settings

SRC = Path(__file__).resolve().parents[2] / "src" / "smarthome"
ON = {ACTIVATION_VARIABLE: "1"}


def _settings(environment: str = "local", llm_provider: str = "none") -> Settings:
    # model_construct skips the production validators: the guard must refuse on its own terms.
    return Settings.model_construct(environment=environment, llm_provider=llm_provider)


def test_the_double_is_refused_without_the_explicit_opt_in() -> None:
    with pytest.raises(QaDoubleRefused, match=ACTIVATION_VARIABLE):
        assert_double_allowed(_settings(), {})
    with pytest.raises(QaDoubleRefused):
        assert_double_allowed(_settings(), {ACTIVATION_VARIABLE: "true"})


@pytest.mark.parametrize("environment", ["staging", "production"])
def test_the_double_is_refused_outside_local_and_test(environment: str) -> None:
    with pytest.raises(QaDoubleRefused, match="refused in environment"):
        assert_double_allowed(_settings(environment=environment), ON)


def test_the_double_is_refused_when_a_real_provider_is_configured() -> None:
    with pytest.raises(QaDoubleRefused, match="real LLM provider"):
        assert_double_allowed(_settings(llm_provider="gemini"), ON)


def test_the_double_is_allowed_only_in_a_local_run_with_the_opt_in() -> None:
    assert_double_allowed(_settings(environment="local"), ON)
    assert_double_allowed(_settings(environment="test"), ON)


def test_a_production_style_application_has_no_double_and_no_selection_route() -> None:
    app = create_app(
        Settings(
            _env_file=None,
            environment="test",
            dev_identity_enabled=True,
            allowed_origins=("http://localhost:5173",),
        )
    )

    assert app.state.planner_provider is None
    paths = [getattr(route, "path", "") for route in app.routes]
    assert not [
        p for p in paths if "qa" in p.lower() or "mock" in p.lower() or "double" in p.lower()
    ]


def test_opt_in_is_refused_by_the_guard_in_production_without_building_an_app() -> None:
    with pytest.raises(QaDoubleRefused):
        build_qa_app(_settings(environment="production"), ON)


def test_production_source_never_imports_the_double() -> None:
    offenders = [
        path.relative_to(SRC.parents[1]).as_posix()
        for path in SRC.rglob("*.py")
        if "tests.qa" in path.read_text(encoding="utf-8")
        or "ScenarioDouble" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_the_default_test_client_has_no_planner_provider_installed() -> None:
    with TestClient(create_app(_settings_for_client())) as client:
        assert client.app.state.planner_provider is None


def _settings_for_client() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        dev_identity_enabled=True,
        allowed_origins=("http://localhost:5173",),
    )


def test_the_double_answers_the_current_request_not_an_earlier_turn_in_the_prompt() -> None:
    # The planner's prompt carries earlier turns. An earlier message must never select a scenario.
    from tests.qa.model_path_double import SCENARIOS, ScenarioDouble  # noqa: PLC0415

    from smarthome.agent.tool_contract import UserMessage  # noqa: PLC0415

    earlier = "Bật đèn trần phòng khách, ngoài điều hòa phòng khách ra"
    current = "Bật đèn trần phòng khách và điều hòa phòng khách, trừ TV ra"
    prompt = (
        f'<conversation>\n<turn role="user">{earlier}</turn>\n</conversation>'
        f"\n<request>\n{current}\n</request>"
    )

    turn = ScenarioDouble().complete_turn("system", [UserMessage(text=prompt)], [])

    (call,) = turn.tool_calls
    assert call.arguments == SCENARIOS[current].frame
