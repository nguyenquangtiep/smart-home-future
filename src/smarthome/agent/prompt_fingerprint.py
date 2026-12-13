"""Fingerprint of the versioned model prompt templates and tool schemas (ADR 0018, D1).

The fingerprint identifies which template set a model-path request used. It is a truncated SHA-256
over the templates and the tool schemas, and it never contains request text, household data or
conversation content. A change to any template or schema changes it.
"""

import hashlib
import json
from collections.abc import Sequence

from smarthome.agent.tool_contract import ToolSpec

FINGERPRINT_LENGTH = 16


def fingerprint_material(templates: Sequence[str], specs: Sequence[ToolSpec]) -> str:
    """The canonical text that is hashed. Exposed so tests can prove what is covered."""
    return json.dumps(
        {
            "templates": list(templates),
            "tools": [
                {"name": s.name, "description": s.description, "parameters": s.parameters}
                for s in specs
            ],
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def fingerprint_of(templates: Sequence[str], specs: Sequence[ToolSpec]) -> str:
    digest = hashlib.sha256(fingerprint_material(templates, specs).encode("utf-8"))
    return digest.hexdigest()[:FINGERPRINT_LENGTH]
