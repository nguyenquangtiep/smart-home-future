"""Phase 6E: prompt fingerprints and dataset provenance on AI interaction records (ADR 0018, D1-D3).

These tests use a scripted provider double with no network. They prove what the record holds and
what it never holds. They do not measure model quality.
"""

import json
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from tests.unit.test_personalization_6d import ORIGIN, OWNER, create_app_for_tests

from smarthome.agent.interactions import AiInteraction
from smarthome.agent.llm import Completion
from smarthome.agent.planner import MODEL_PROMPT_FINGERPRINT, SYSTEM_PROMPT, TOOL_SYSTEM_PROMPT
from smarthome.agent.prompt_fingerprint import (
    FINGERPRINT_LENGTH,
    fingerprint_material,
    fingerprint_of,
)
from smarthome.agent.tool_contract import ToolSpec
from smarthome.agent.tool_registry import default_registry
from smarthome.demo_home import HOME_ID
from smarthome.persistence.ai_interaction_store import AI_SCHEMA_VERSION

PLANS = f"/api/v1/homes/{HOME_ID}/plans"
INTERACTIONS = f"/api/v1/homes/{HOME_ID}/ai-interactions"
SPECS = (ToolSpec(name="list_rooms", description="Liệt kê phòng.", parameters={"type": "object"}),)


class ScriptedModel:
    """A scripted provider double. It returns a fixed, schema-valid answer and records no prompt."""

    name = "gemini"
    model = "scripted-double"

    def complete_detailed(self, system: str, user: str) -> Completion:
        return Completion(
            text='{"status": "unsupported", "summary": "Không rõ", "steps": []}',
            input_tokens=10,
            output_tokens=5,
        )

    def complete(self, system: str, user: str) -> str:
        return self.complete_detailed(system, user).text


@pytest.fixture
def client() -> Any:
    with TestClient(create_app_for_tests(personalization=False), base_url=ORIGIN) as c:
        yield c


# ---- the fingerprint: what it covers and what it never holds -------------------------------------


def test_the_fingerprint_is_a_short_lowercase_hex_digest() -> None:
    value = fingerprint_of((SYSTEM_PROMPT, TOOL_SYSTEM_PROMPT), SPECS)
    assert len(value) == FINGERPRINT_LENGTH == 16
    assert set(value) <= set("0123456789abcdef")


def test_the_same_templates_and_tools_give_the_same_fingerprint() -> None:
    assert fingerprint_of(("a", "b"), SPECS) == fingerprint_of(("a", "b"), SPECS)


def test_changing_a_template_changes_the_fingerprint() -> None:
    assert fingerprint_of(("a", "b"), SPECS) != fingerprint_of(("a", "c"), SPECS)


def test_changing_a_tool_description_or_schema_changes_the_fingerprint() -> None:
    changed_description = (
        ToolSpec(name="list_rooms", description="Khác.", parameters={"type": "object"}),
    )
    changed_schema = (
        ToolSpec(name="list_rooms", description="Liệt kê phòng.", parameters={"type": "string"}),
    )
    base = fingerprint_of(("a",), SPECS)
    assert fingerprint_of(("a",), changed_description) != base
    assert fingerprint_of(("a",), changed_schema) != base


def test_the_hashed_material_holds_templates_and_tool_schemas_only() -> None:
    material = fingerprint_material((SYSTEM_PROMPT,), default_registry().specs())
    # The material is JSON, so the template appears in its escaped form.
    assert json.dumps(SYSTEM_PROMPT, ensure_ascii=False)[1:-1] in material
    # Nothing from a request, household or conversation can reach the material: it is built from
    # constants and registry schemas only.
    assert "Thêm điều hòa phòng ngủ" not in material
    assert "dev-" not in material


def test_the_model_fingerprint_is_the_hash_of_the_current_templates_and_tools() -> None:
    expected = fingerprint_of((SYSTEM_PROMPT, TOOL_SYSTEM_PROMPT), default_registry().specs())
    assert expected == MODEL_PROMPT_FINGERPRINT


# ---- the record: optional, validated, and backward compatible ------------------------------------


def _record(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "a" * 32,
        "home_id": HOME_ID,
        "actor_user_id": "user-owner",
        "created_at": datetime(2026, 12, 13, 9, 0, tzinfo=UTC),
        "provider": None,
        "status": "unsupported",
        "latency_ms": 1,
    }
    base.update(overrides)
    return base


def test_a_record_without_provenance_still_loads_with_null_fields() -> None:
    record = AiInteraction(**_record())
    assert record.prompt_fingerprint is None
    assert record.dataset_version is None


def test_a_malformed_fingerprint_is_refused() -> None:
    with pytest.raises(ValidationError):
        AiInteraction(**_record(prompt_fingerprint="Thêm điều hòa phòng ngủ"))
    with pytest.raises(ValidationError):
        AiInteraction(**_record(prompt_fingerprint="ABCDEF0123456789"))


def test_a_dataset_version_must_match_the_allowed_pattern() -> None:
    assert AiInteraction(**_record(dataset_version="1.0.5")).dataset_version == "1.0.5"
    with pytest.raises(ValidationError):
        AiInteraction(**_record(dataset_version="1.0.5; DROP TABLE"))


def test_schema_version_is_14_for_the_provenance_columns() -> None:
    assert AI_SCHEMA_VERSION == 14


# ---- end to end: the route records what the path used --------------------------------------------


def _latest_interaction(client: TestClient) -> dict[str, Any]:
    resp = client.get(INTERACTIONS, headers=OWNER)
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert items, "a request must leave an interaction record"
    return items[0]


def test_a_model_path_request_records_the_fingerprint_and_no_dataset(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedModel()
    resp = client.post(PLANS, json={"message": "Tôi thấy nóng quá."}, headers=OWNER)
    assert resp.status_code == 200, resp.text
    record = _latest_interaction(client)
    assert record["route"] == "llm"
    assert record["prompt_fingerprint"] == MODEL_PROMPT_FINGERPRINT
    assert record["dataset_version"] is None


def test_a_deterministic_request_records_no_fingerprint(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedModel()
    resp = client.post(PLANS, json={"message": "Tắt đèn trần phòng khách"}, headers=OWNER)
    assert resp.status_code == 200, resp.text
    record = _latest_interaction(client)
    assert record["route"] == "deterministic"
    assert record["prompt_fingerprint"] is None


def test_the_record_holds_no_prompt_text(client: TestClient) -> None:
    client.app.state.planner_provider = ScriptedModel()
    client.post(PLANS, json={"message": "Tôi thấy nóng quá."}, headers=OWNER)
    record = _latest_interaction(client)
    serialized = str(record)
    assert SYSTEM_PROMPT[:60] not in serialized
    assert TOOL_SYSTEM_PROMPT[:60] not in serialized
    assert "Tôi thấy nóng quá" not in serialized
