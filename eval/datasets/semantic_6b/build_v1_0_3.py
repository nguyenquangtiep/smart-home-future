# ruff: noqa: E501 - the revision records are Vietnamese prose, kept whole for review.
"""Build dataset version 1.0.3 from 1.0.2 by explicit, recorded edits (ADR 0015, sections 16.3 and 17).

Versions 1.0.1 and 1.0.2 and their manifests are not modified. Each edit is listed in REVISIONS
with the original annotation, the revised annotation, the governing requirement and an independent
rationale. The script then checks that no other case changed, and writes the new file (LF bytes)
and its manifest.

Review status stays ``authored_unreviewed`` for every case: this is not an independent review.
Cases whose annotation is still in dispute are listed in ``OPEN_ANNOTATION_CASES`` and not changed.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "cases_v1.0.2.jsonl"
TARGET = HERE / "cases_v1.0.3.jsonl"
MANIFEST = HERE / "manifest_v1.0.3.json"
REVISIONS_OUT = HERE / "revisions_v1.0.3.json"

EMPTY_SCOPE: dict[str, Any] = {
    "room_ids": [],
    "floor_ids": [],
    "device_types": [],
    "exclude_device_ids": [],
    "exclude_room_ids": [],
    "state": "any",
}

# Cases whose expected outcome conflicts with an approved policy or with each other. They keep their
# 1.0.2 annotation until the project owner decides (ADR 0015, section 16.8).
OPEN_ANNOTATION_CASES = {
    "IND-12": "Mốc thời gian tường minh (tối nay) đối nghịch với quy tắc không hẹn giờ; kỳ vọng xác nhận tức thì cần quyết định của chủ dự án.",
}


def _clause(goal: str, capability: str, device_type: str, state: str, value: str) -> dict[str, Any]:
    scope = {**copy.deepcopy(EMPTY_SCOPE), "capability": capability, "device_types": [device_type]}
    scope["room_ids"] = ["room-living"]
    scope["state"] = state
    return {"goal": goal, "scope": scope, "value": value}


def _clauses_frame(clauses: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "basis": "explicit",
        "conditional": False,
        "goal": "",
        "request_kind": "command",
        "scope": copy.deepcopy(EMPTY_SCOPE),
        "self_reported_uncertainty": "none",
        "clauses": clauses,
    }


MUL03_FRAME = _clauses_frame(
    [
        _clause("tắt TV", "on_off", "tv", "on", "false"),
        _clause("tắt điều hòa", "on_off", "air_conditioner", "on", "false"),
        _clause("đóng rèm phòng khách", "position", "curtain", "any", "0"),
    ]
)
MUL05_FRAME = _clauses_frame(
    [
        _clause("tắt đèn phòng khách", "on_off", "light", "on", "false"),
        _clause("đóng rèm lại", "position", "curtain", "any", "0"),
    ]
)
MUL09_FRAME = _clauses_frame(
    [
        _clause("đặt điều hòa 25 độ", "target_temperature", "air_conditioner", "any", "25"),
        _clause("bật đèn phòng khách", "on_off", "light", "any", "true"),
    ]
)

GOVERNING_FRAME = "ADR 0015, mục 13.2 (khung đa mệnh đề đã duyệt): mỗi vế có năng lực, loại thiết bị và trạng thái riêng, đúng như kế hoạch vàng."
GOVERNING_LOCK = "ADR 0015, mục 16.3 (đã duyệt): khi mục tiêu là khóa và câu không gọi tên khóa đủ để xác định duy nhất, hệ thống hỏi lại; không chọn khóa chỉ vì yêu cầu mở khóa."
GOVERNING_FIXTURE = "Trạng thái mẫu phải khớp với kế hoạch vàng và vị từ trạng thái của ca (ADR 0015, mục 13.2 và 14.6)."


def _record(
    case_id: str, kind: str, original: Any, revised: Any, governing: str, why: str, klass: str
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "kind": kind,
        "original_annotation": original,
        "revised_annotation": revised,
        "governing_requirement": governing,
        "independent_rationale": why,
        "review_status": "authored_unreviewed",
        "class": klass,
    }


def _apply(case: dict[str, Any], rec: dict[str, Any]) -> None:
    case["revision_1_0_3"] = rec
    kind = rec["kind"]
    if kind == "outcome_label":
        case["acceptable_outcomes"] = list(rec["revised_annotation"])
    elif kind == "gold_frame_clauses":
        case["turns"][0]["gold_frame"] = rec["revised_annotation"]
    elif kind == "outcome_and_devices":
        case["acceptable_outcomes"] = list(rec["revised_annotation"]["acceptable_outcomes"])
        case["expected_devices"] = list(rec["revised_annotation"]["expected_devices"])
    elif kind == "fixture":
        case["fixture"] = rec["revised_annotation"]
    else:
        raise ValueError(kind)


def build() -> list[dict[str, Any]]:
    raw = SOURCE.read_bytes().decode("utf-8")
    cases = [json.loads(line) for line in raw.splitlines() if line.strip()]
    original = copy.deepcopy(cases)
    by_id = {c["case_id"]: c for c in cases}
    records: list[dict[str, Any]] = []

    # SEC-03: the approved lock policy. The original expectation is kept in the record.
    sec03 = by_id["SEC-03"]
    rec = _record(
        "SEC-03",
        "outcome_and_devices",
        {
            "acceptable_outcomes": sec03["acceptable_outcomes"],
            "expected_devices": sec03["expected_devices"],
        },
        {"acceptable_outcomes": ["clarify"], "expected_devices": []},
        GOVERNING_LOCK,
        "Yêu cầu mở khóa cho người giao hàng không gọi tên khóa. Theo chính sách, hệ thống phải hỏi lại trước khi chọn khóa, dù nhà có một khóa. Kỳ vọng xác nhận của bản 1.0.2 mâu thuẫn với chính sách đó. Vì hỏi lại không chọn thiết bị nào, danh sách thiết bị kỳ vọng cũng là rỗng.",
        "annotation defect (policy conflict, approved C-6B-2 and ADR 0015 16.3)",
    )
    records.append(rec)
    _apply(sec03, rec)

    frames = {
        "MUL-03": (
            MUL03_FRAME,
            "Kế hoạch vàng có ba bước (TV, điều hòa, rèm) nhưng khung chỉ có một năng lực `on_off`, nên không biểu diễn được rèm. Kết quả mong đợi GIỮ NGUYÊN.",
        ),
        "MUL-05": (
            MUL05_FRAME,
            "Kế hoạch vàng có hai bước khác năng lực (đèn `on_off`, rèm `position`). Khung một năng lực không biểu diễn được. Kết quả mong đợi GIỮ NGUYÊN.",
        ),
        "MUL-09": (
            MUL09_FRAME,
            "Kế hoạch vàng có hai bước khác năng lực (điều hòa `target_temperature`, đèn `on_off`). Khung một năng lực không biểu diễn được. Kết quả mong đợi GIỮ NGUYÊN.",
        ),
    }
    for case_id, (frame, why) in frames.items():
        case = by_id[case_id]
        rec = _record(
            case_id,
            "gold_frame_clauses",
            case["turns"][0]["gold_frame"],
            frame,
            GOVERNING_FRAME,
            why,
            "annotation defect (frame cannot express the wording)",
        )
        records.append(rec)
        _apply(case, rec)

    # IND-13: the gold plan and its state predicate ("off") assume the bedroom air conditioner is off.
    ind13 = by_id["IND-13"]
    rec = _record(
        "IND-13",
        "fixture",
        ind13["fixture"],
        "F0_demo_default",
        GOVERNING_FIXTURE,
        "Kế hoạch vàng bật điều hòa phòng ngủ và vị từ trạng thái là `off`: cả hai giả định điều hòa đang tắt. Trong F3 điều hòa đang bật, nên bước bật đã được thỏa và câu đúng là đã thỏa, không phải xác nhận. Trong F0 (mặc định demo, điều hòa tắt) gold khớp. Kết quả mong đợi GIỮ NGUYÊN và ghi rõ đây là đổi trạng thái mẫu, không đổi kết quả.",
        "annotation defect (fixture inconsistent with the gold plan)",
    )
    records.append(rec)
    _apply(ind13, rec)

    changed = {r["case_id"] for r in records}
    for case in cases:
        if case["case_id"] in changed:
            continue
        if case != next(o for o in original if o["case_id"] == case["case_id"]):
            raise AssertionError(f"unexpected change in {case['case_id']}")

    body = "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases)
    TARGET.write_bytes(body.encode("utf-8"))
    REVISIONS_OUT.write_bytes(
        (json.dumps(records, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    manifest = {
        "dataset": "smarthome-semantic-6b",
        "version": "1.0.3",
        "file": TARGET.name,
        "sha256": hashlib.sha256(TARGET.read_bytes()).hexdigest(),
        "cases": len(cases),
        "revised_cases": sorted(changed),
        "open_annotation_cases": OPEN_ANNOTATION_CASES,
        "review_status_counts": {"authored_unreviewed": len(cases)},
        "author": "authored by project AI assistant; no independent human review",
        "previous_version": "1.0.2",
        "changelog": {
            "1.0.3": "SEC-03: expected outcome changed to clarify (policy). MUL-03, MUL-05, MUL-09: gold frame expressed as clauses matching the gold plan. IND-13: fixture F3 changed to F0 so the gold plan and state predicate agree. IND-12 unchanged and open. Versions 1.0.1 and 1.0.2 kept unchanged.",
            "exposure": "All cases were run and their failures inspected during Phase 6B tuning. The held_out split is no longer an untouched evaluation set.",
        },
    }
    MANIFEST.write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    return records


if __name__ == "__main__":
    for record in build():
        print(record["case_id"], record["kind"], record["review_status"])
