"""Evaluation evidence is never overwritten silently (ADR 0015, section 16.8).

The guard is a file-creation rule: a second run with the same ``--json-out`` path must fail and
leave the first result byte-for-byte unchanged. Overwriting is possible only with an explicit flag.
"""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval" / "scripts"))

from output_guard import EvidenceExistsError, write_evidence  # noqa: E402


def test_new_evidence_is_written_with_lf_and_its_parent_is_created(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "result.json"

    write_evidence(target, '{"a": 1}\n')

    assert target.read_bytes() == b'{"a": 1}\n'


def test_existing_evidence_is_refused_and_keeps_its_content(tmp_path: Path) -> None:
    target = tmp_path / "result.json"
    target.write_text("first run\n", encoding="utf-8")

    with pytest.raises(EvidenceExistsError):
        write_evidence(target, "second run\n")

    assert target.read_text(encoding="utf-8") == "first run\n"


def test_overwrite_is_allowed_only_when_explicitly_requested(tmp_path: Path) -> None:
    target = tmp_path / "result.json"
    target.write_text("first run\n", encoding="utf-8")

    write_evidence(target, "deliberate replacement\n", allow_overwrite=True)

    assert target.read_text(encoding="utf-8") == "deliberate replacement\n"


def test_the_routing_runner_refuses_an_existing_output_path(tmp_path: Path) -> None:
    target = tmp_path / "routing.json"
    target.write_text("earlier evidence\n", encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "eval" / "scripts" / "run_routing_eval.py"),
            "run",
            "--mode",
            "updated",
            "--json-out",
            str(target),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={"PYTHONIOENCODING": "utf-8", **_inherited_env()},
        check=False,
    )

    assert completed.returncode != 0
    assert "not overwritten" in (completed.stderr + completed.stdout)
    assert target.read_text(encoding="utf-8") == "earlier evidence\n"


def _inherited_env() -> dict[str, str]:
    import os

    return {key: value for key, value in os.environ.items() if key != "PYTHONIOENCODING"}
