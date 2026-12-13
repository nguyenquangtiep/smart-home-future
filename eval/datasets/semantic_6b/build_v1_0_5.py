# ruff: noqa: E501 - the revision records are Vietnamese prose, kept whole for review.
"""Build dataset version 1.0.5 from 1.0.4 by explicit, recorded edits (ADR 0015, section 17.8).

Versions 1.0.1 to 1.0.4 and their manifests are not modified. Each edit records the original
annotation, the revised annotation, the governing policy and an independent rationale. The script
checks that no other case changed, then writes the new file (LF bytes) and its manifest.

The revision follows the owner's approval of Option A (negation policy). It applies to actionable
plans derived from exclusion-bearing requests. Review status stays ``authored_unreviewed``.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "cases_v1.0.4.jsonl"
TARGET = HERE / "cases_v1.0.5.jsonl"
MANIFEST = HERE / "manifest_v1.0.5.json"
REVISIONS_OUT = HERE / "revisions_v1.0.5.json"

OPTION_A_POLICY = (
    "ADR 0015, mục 17.8 (Phương án A đã được chủ dự án duyệt): kế hoạch có thể thực hiện được "
    "suy ra từ yêu cầu có phủ định hoặc loại trừ phải được xác nhận trước khi chạy, kể cả khi chỉ "
    "còn một bước thực thi. Yêu cầu chỉ giữ trạng thái không tạo lệnh và không tạo kế hoạch xác nhận rỗng."
)


def _record(case_id: str, original: Any, revised: Any, governing: str, why: str) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "kind": "outcome_label",
        "original_annotation": original,
        "revised_annotation": revised,
        "governing_requirement": governing,
        "independent_rationale": why,
        "review_status": "authored_unreviewed",
        "class": "annotation defect (expectation contradicts the approved Option A policy)",
    }


def build() -> list[dict[str, Any]]:
    cases = [
        json.loads(line)
        for line in SOURCE.read_bytes().decode("utf-8").splitlines()
        if line.strip()
    ]
    original = copy.deepcopy(cases)
    by_id = {c["case_id"]: c for c in cases}
    records: list[dict[str, Any]] = []

    revisions = {
        "CON-09": (
            ["needs_confirmation"],
            OPTION_A_POLICY,
            'Yêu cầu "Tắt TV phòng khách, không tắt điều hòa" tạo một bước tắt TV thực thi được, được suy ra từ một loại trừ. Theo Phương án A, kế hoạch này phải được xác nhận. Kỳ vọng `ready` của bản 1.0.4 được viết trước khi có quyết định chính sách. Bản ghi này không dựa vào kết quả đo: điều hòa bị loại trừ và không nằm trong bước nào.',
        ),
        "CON-10": (
            ["needs_confirmation"],
            OPTION_A_POLICY,
            'Yêu cầu "Tắt đèn phòng ngủ nhưng để điều hòa chạy" tạo một bước tắt đèn thực thi được; điều hòa phòng ngủ được giữ nguyên bằng loại trừ. Theo Phương án A, đây là kế hoạch có loại trừ và phải được xác nhận. Trước đợt này, mô hình đã chạy trực tiếp kế hoạch này: đó là một lỗi sản phẩm được phát hiện khi rà soát chính sách, không phải kết quả đúng được ghi nhận. Kỳ vọng `ready` cũ được giữ trong bản ghi lịch sử.',
        ),
        "CON-11": (
            ["needs_confirmation"],
            OPTION_A_POLICY,
            'Yêu cầu "Bật điều hòa phòng khách, đừng động vào đèn" có phủ định và tạo một bước bật điều hòa. Theo Phương án A, kế hoạch có phủ định hoặc loại trừ phải được xác nhận. Kỳ vọng `ready` của bản 1.0.4 mâu thuẫn với chính sách này. Đèn bị loại trừ và không nằm trong bước nào.',
        ),
    }

    for case_id, (new_outcomes, governing, why) in revisions.items():
        case = by_id[case_id]
        rec = _record(case_id, case["acceptable_outcomes"], new_outcomes, governing, why)
        records.append(rec)
        case["acceptable_outcomes"] = list(new_outcomes)
        case["revision_1_0_5"] = rec

    changed = {r["case_id"] for r in records}
    for case in cases:
        if case["case_id"] in changed:
            continue
        if case != next(o for o in original if o["case_id"] == case["case_id"]):
            raise AssertionError(f"unexpected change in {case['case_id']}")

    TARGET.write_bytes(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases).encode("utf-8")
    )
    REVISIONS_OUT.write_bytes(
        (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    manifest = {
        "dataset": "smarthome-semantic-6b",
        "version": "1.0.5",
        "file": TARGET.name,
        "sha256": hashlib.sha256(TARGET.read_bytes()).hexdigest(),
        "cases": len(cases),
        "revised_cases": sorted(changed),
        "review_status_counts": {"authored_unreviewed": len(cases)},
        "author": "authored by project AI assistant; no independent human review",
        "previous_version": "1.0.4",
        "changelog": {
            "1.0.5": "CON-09, CON-10, CON-11: expected outcome changed from ready to needs_confirmation under the approved Option A negation policy (ADR 0015, section 17.8). CON-10 was previously run directly by the product; the policy review found this defect and it is fixed in code. Versions 1.0.1 to 1.0.4 kept unchanged.",
            "exposure": "All cases were run and their failures inspected during Phase 6B tuning. CON-09 (held_out) was exposed before this revision, so it is not an untouched held-out case.",
        },
    }
    MANIFEST.write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    return records


if __name__ == "__main__":
    for record in build():
        print(record["case_id"], record["original_annotation"], "->", record["revised_annotation"])
