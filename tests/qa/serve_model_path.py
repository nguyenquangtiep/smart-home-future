"""QA launcher for the model-path browser check. Never used in production (ADR 0015, section 17.9).

Run only with an explicit opt-in, for a local simulated home:

    SMARTHOME_QA_MODEL_PATH_DOUBLE=1 SMARTHOME_AI_TOOL_CALLING_ENABLED=true \\
    SMARTHOME_DEV_IDENTITY_ENABLED=true uvicorn tests.qa.serve_model_path:app_factory --factory

The double is installed on the application object created here. No route, header, setting or user
action can select it, and the guard refuses any environment other than ``local`` or ``test``.
"""

from __future__ import annotations

from collections.abc import Mapping

from fastapi import FastAPI
from tests.qa.model_path_double import ScenarioDouble

from smarthome.api.main import create_app
from smarthome.core.config import Settings

ACTIVATION_VARIABLE = "SMARTHOME_QA_MODEL_PATH_DOUBLE"
ALLOWED_ENVIRONMENTS = frozenset({"local", "test"})


class QaDoubleRefused(RuntimeError):
    """The test-only model double was requested outside an explicit local test activation."""


def assert_double_allowed(settings: Settings, environ: Mapping[str, str]) -> None:
    """Raise unless the test double may be installed: explicit opt-in, a local or test environment,
    and no real provider configured. Any other case is refused."""
    if environ.get(ACTIVATION_VARIABLE) != "1":
        raise QaDoubleRefused(f"{ACTIVATION_VARIABLE}=1 is required to install the QA double")
    if settings.environment not in ALLOWED_ENVIRONMENTS:
        raise QaDoubleRefused(f"the QA double is refused in environment {settings.environment!r}")
    if settings.llm_provider != "none":
        raise QaDoubleRefused("the QA double is refused when a real LLM provider is configured")


def build_qa_app(settings: Settings, environ: Mapping[str, str]) -> FastAPI:
    assert_double_allowed(settings, environ)
    app = create_app(settings)
    app.state.planner_provider = ScenarioDouble()
    return app


def app_factory() -> FastAPI:
    """Uvicorn factory: reads the environment, applies the guard, returns the application."""
    import os

    settings = Settings()
    return build_qa_app(settings, os.environ)
