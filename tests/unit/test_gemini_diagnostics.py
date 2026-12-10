"""Gemini schema serialization, safe error metadata and the probe runner (V6 diagnostics).

Everything runs at the urlopen boundary or on the probe runner's pending path. No test calls Gemini.
"""

import importlib.util
import io
import json
import urllib.error
from pathlib import Path
from typing import Any

import pytest
from tests.unit.test_gemini_provider import _answer, _script

from smarthome.agent.llm import GeminiProvider, LlmError
from smarthome.agent.response_schema import minimal_probe_schema, proposal_response_schema

KEY = "AIzaSyFAKE-diagnostic-key-000000000000"
ROOT = Path(__file__).resolve().parents[2]


def _probe_module() -> Any:
    spec = importlib.util.spec_from_file_location(
        "gemini_schema_probe", ROOT / "eval" / "scripts" / "gemini_schema_probe.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _http_error(code: int, payload: dict[str, Any] | bytes) -> urllib.error.HTTPError:
    body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
    return urllib.error.HTTPError(
        "https://generativelanguage.googleapis.com/v1beta/models/m:generateContent",
        code,
        "error",
        {},
        io.BytesIO(body),
    )


# ---- schema serialization ---------------------------------------------------------------------


def test_default_request_uses_uppercase_types_and_string_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent = _script(monkeypatch, _answer('{"status": "answer", "summary": "ok"}'))
    GeminiProvider(KEY, "m", 8.0).complete("s", "u")
    schema = json.loads(sent["body"])["generationConfig"]["responseSchema"]
    assert schema["type"] == "OBJECT"
    assert schema["properties"]["steps"]["type"] == "ARRAY"
    assert schema["properties"]["steps"]["maxItems"] == "8"  # int64 values travel as strings
    assert schema["properties"]["questions"]["maxItems"] == "3"
    value = schema["properties"]["steps"]["items"]["properties"]["value"]
    assert value == {"anyOf": [{"type": "BOOLEAN"}, {"type": "NUMBER"}, {"type": "STRING"}]}


def test_every_required_property_is_declared(monkeypatch: pytest.MonkeyPatch) -> None:
    def check(node: dict[str, Any]) -> None:
        if node.get("type") == "OBJECT":
            declared = set(node["properties"])
            assert set(node.get("required", [])) <= declared
        for child in node.get("properties", {}).values():
            check(child)
        if "items" in node:
            check(node["items"])

    check(proposal_response_schema())


def test_json_mode_only_sends_no_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = _script(monkeypatch, _answer("{}"))
    GeminiProvider(KEY, "m", 8.0, structured_output=False).complete("s", "u")
    config = json.loads(sent["body"])["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert "responseSchema" not in config


def test_a_custom_schema_replaces_the_proposal_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = _script(monkeypatch, _answer("{}"))
    GeminiProvider(KEY, "m", 8.0, response_schema=minimal_probe_schema()).complete("s", "u")
    schema = json.loads(sent["body"])["generationConfig"]["responseSchema"]
    assert schema == minimal_probe_schema()
    assert "steps" not in schema["properties"]


def test_the_minimal_schema_is_small_and_union_free() -> None:
    schema = minimal_probe_schema()
    text = json.dumps(schema)
    assert "anyOf" not in text and "ARRAY" not in text and "maxItems" not in text
    assert set(schema["properties"]["status"]["enum"]) == {
        "plan",
        "answer",
        "advisory",
        "clarify",
        "unsupported",
        "cancel",
    }


# ---- safe error metadata ----------------------------------------------------------------------


def test_a_400_keeps_status_and_a_scrubbed_message_without_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = {
        "error": {
            "code": 400,
            "status": "INVALID_ARGUMENT",
            "message": f"Invalid schema at responseSchema.properties.steps (key {KEY})",
        }
    }

    def raise_400(request: Any, timeout: float) -> None:
        raise _http_error(400, body)

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", raise_400)
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "m", 8.0).complete_detailed("s", "u")
    error = failure.value
    assert error.reason == "rejected"
    assert error.detail["http_status"] == 400
    assert error.detail["provider_status"] == "INVALID_ARGUMENT"
    assert error.detail["structured_output"] is True
    assert "[redacted]" in error.detail["message_excerpt"]
    assert KEY not in error.detail["message_excerpt"]
    assert KEY not in str(error) and KEY not in repr(error.detail)


def test_a_5xx_is_unavailable_with_its_real_status(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_503(request: Any, timeout: float) -> None:
        raise _http_error(503, {"error": {"code": 503, "status": "UNAVAILABLE", "message": "x"}})

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", raise_503)
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "m", 8.0, structured_output=False).complete_detailed("s", "u")
    assert failure.value.reason == "unavailable"
    assert failure.value.detail == {
        "http_status": 503,
        "provider_status": "UNAVAILABLE",
        "message_excerpt": "x",
        "structured_output": False,
    }


def test_an_unreadable_error_body_still_keeps_the_status(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_500(request: Any, timeout: float) -> None:
        raise _http_error(500, b"<html>not json</html>")

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", raise_500)
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "m", 8.0).complete_detailed("s", "u")
    assert failure.value.detail["http_status"] == 500
    assert failure.value.detail["provider_status"] == ""
    assert failure.value.detail["message_excerpt"] == ""


def test_a_long_provider_message_is_truncated(monkeypatch: pytest.MonkeyPatch) -> None:
    long_message = "x" * 1000

    def raise_400(request: Any, timeout: float) -> None:
        raise _http_error(400, {"error": {"status": "INVALID_ARGUMENT", "message": long_message}})

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", raise_400)
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "m", 8.0).complete_detailed("s", "u")
    assert len(failure.value.detail["message_excerpt"]) == 160


def test_a_network_failure_keeps_only_the_error_class(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(request: Any, timeout: float) -> None:
        raise urllib.error.URLError("connection refused by " + KEY)

    monkeypatch.setattr("smarthome.agent.llm.urllib.request.urlopen", refuse)
    with pytest.raises(LlmError) as failure:
        GeminiProvider(KEY, "m", 8.0).complete_detailed("s", "u")
    assert failure.value.reason == "unreachable"
    assert failure.value.detail == {"error_kind": "URLError", "structured_output": True}
    assert KEY not in json.dumps(failure.value.detail)


def test_a_successful_reply_is_unchanged_by_the_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _script(monkeypatch, _answer('{"status": "answer", "summary": "ok"}'))
    completion = GeminiProvider(KEY, "m", 8.0).complete_detailed("s", "u")
    assert completion.text == '{"status": "answer", "summary": "ok"}'


# ---- probe runner -----------------------------------------------------------------------------


def test_probe_settings_map_each_probe_to_its_schema() -> None:
    probe = _probe_module()
    assert probe._probe_settings("A") == {"structured_output": False}
    assert probe._probe_settings("B")["response_schema"] == minimal_probe_schema()
    assert probe._probe_settings("C") == {"structured_output": True}


def test_without_a_key_the_probes_stop_before_any_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    probe = _probe_module()
    monkeypatch.delenv("SMARTHOME_LLM_API_KEY", raising=False)
    monkeypatch.setenv("SMARTHOME_LLM_PROVIDER", "gemini")
    monkeypatch.setattr("sys.argv", ["probe", "--repo", str(ROOT), "--probe", "A"])
    assert probe.main() == 2
    assert "PENDING" in capsys.readouterr().out


def test_more_than_three_calls_or_a_repeated_probe_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    probe = _probe_module()
    monkeypatch.setenv("SMARTHOME_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("SMARTHOME_LLM_API_KEY", KEY)
    monkeypatch.setattr("sys.argv", ["probe", "--repo", str(ROOT), "--probe", "A", "--probe", "A"])
    assert probe.main() == 2
    monkeypatch.setattr(
        "sys.argv",
        [
            "probe",
            "--repo",
            str(ROOT),
            "--probe",
            "A",
            "--probe",
            "B",
            "--probe",
            "C",
            "--probe",
            "A",
        ],
    )
    assert probe.main() == 2
