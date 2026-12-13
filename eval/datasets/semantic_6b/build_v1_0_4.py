# ruff: noqa: E501 - the revision records are Vietnamese prose, kept whole for review.
"""Build dataset version 1.0.4 from 1.0.3 by explicit, recorded edits (ADR 0015, section 17.7).

Versions 1.0.1, 1.0.2 and 1.0.3 and their manifests are not modified. Each edit records the original
annotation, the revised annotation, the governing policy and an independent rationale. The script
checks that no other case changed, then writes the new file (LF bytes) and its manifest.

Review status stays ``authored_unreviewed``: this is not an independent review.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "cases_v1.0.3.jsonl"
TARGET = HERE / "cases_v1.0.4.jsonl"
MANIFEST = HERE / "manifest_v1.0.4.json"
REVISIONS_OUT = HERE / "revisions_v1.0.4.json"

INFERRED_POLICY = (
    "ADR 0015, mục 13.1 và C-6B-17 (đã duyệt): thao tác suy ra gián tiếp, kể cả chỉ một thiết bị, "
    "phải được xác nhận trước khi chạy. Thiết bị không được gọi tên trong câu thuộc loại này."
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
        "class": "annotation defect (expectation contradicts the approved policy)",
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
        "CTX-02": (
            ["needs_confirmation"],
            INFERRED_POLICY
            + ' Câu "Tắt đi" không gọi tên thiết bị; thiết bị được lấy từ lượt trước. Lượt đầu được thực thi qua vòng đời kế hoạch trong đánh giá, nên trạng thái sau lượt đầu là thật.',
            "Kỳ vọng `ready` của bản 1.0.3 coi thiết bị từ ngữ cảnh là đã gọi tên. Theo chính sách, đây là suy luận gián tiếp và phải được xác nhận. Lý do này không dựa vào kết quả đo: câu không chứa tên thiết bị.",
        ),
        "CTX-04": (
            ["needs_confirmation"],
            INFERRED_POLICY + ' Câu "Đóng lại đi" không gọi tên rèm; rèm được lấy từ lượt trước.',
            "Cùng lý do với CTX-02: thiết bị đến từ ngữ cảnh, không được gọi tên. Kỳ vọng `ready` của bản 1.0.3 vi phạm chính sách xác nhận suy luận.",
        ),
        "IND-12": (
            ["advisory"],
            'ADR 0015, mục 16.8 (đã duyệt): thời điểm trong ngày ("tối nay") không phải lệnh chạy ngay, và hệ thống không có năng lực lập lịch. Trả lời đúng là lời khuyên, không tạo kế hoạch tức thì.',
            'Kỳ vọng xác nhận tức thì của bản 1.0.3 coi "tối nay" như yêu cầu thực hiện ngay, trái nghĩa thời gian của câu. Hệ thống không lập lịch, nên không được biến câu thành thao tác ngay. Kết quả đúng là lời khuyên trung thực, không hứa thực hiện theo lịch. Ghi chú: quyết định của chủ dự án về "tối nay" vẫn cần xác nhận độc lập.',
        ),
    }

    for case_id, (new_outcomes, governing, why) in revisions.items():
        case = by_id[case_id]
        rec = _record(case_id, case["acceptable_outcomes"], new_outcomes, governing, why)
        records.append(rec)
        case["acceptable_outcomes"] = list(new_outcomes)
        case["revision_1_0_4"] = rec

    # IND-12: an advisory answer executes nothing, so no device is selected (ADR 0015, section 16.9).
    ind12 = by_id["IND-12"]
    devices_rec = _record(
        "IND-12",
        ind12["expected_devices"],
        [],
        "ADR 0015, mục 16.9 và 17.7: một lời khuyên không chọn thiết bị để thực thi.",
        'Danh sách thiết bị kỳ vọng của bản 1.0.3 là thiết bị sẽ được điều khiển, nhưng kết quả đúng của "tối nay" không điều khiển thiết bị nào. Đây là cùng loại sửa với SEC-03 trong 1.0.3: kết quả và thiết bị phải nhất quán.',
    )
    devices_rec["kind"] = "expected_devices"
    records.append(devices_rec)
    ind12["expected_devices"] = []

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
        "version": "1.0.4",
        "file": TARGET.name,
        "sha256": hashlib.sha256(TARGET.read_bytes()).hexdigest(),
        "cases": len(cases),
        "revised_cases": sorted(changed),
        "review_status_counts": {"authored_unreviewed": len(cases)},
        "author": "authored by project AI assistant; no independent human review",
        "previous_version": "1.0.3",
        "changelog": {
            "1.0.4": "CTX-02, CTX-04: expected outcome changed to needs_confirmation (context-inferred device, approved policy). IND-12: expected outcome changed to advisory (no scheduling capability). CON-09 and CON-11 are not changed: their revision depends on the negation policy, which is open (ADR 0015, section 17.8). Versions 1.0.1, 1.0.2 and 1.0.3 kept unchanged.",
            "exposure": "All cases were run and their failures inspected during Phase 6B tuning. The held_out split is no longer an untouched evaluation set.",
        },
    }
    MANIFEST.write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    return records


if __name__ == "__main__":
    for record in build():
        print(record["case_id"], record["original_annotation"], "->", record["revised_annotation"])
