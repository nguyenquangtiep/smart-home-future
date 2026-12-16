"""Stable, localized answer for an invalid request body or query (M-07).

FastAPI's default 422 puts English ``msg`` text, the ``type`` identifiers and the value the person
sent back (``input``) with extra context into ``detail``. This module keeps the same list shape in
``detail`` (``loc``, ``msg``, ``type``) with a Vietnamese ``msg``, and adds top-level ``code`` and
``message``. The HTTP status stays 422.

Each item carries only its location and a Vietnamese reason. The submitted value is never echoed, so
the answer cannot repeat a password or another secret that was sent in the body.
"""

from collections.abc import Sequence
from typing import Any

VALIDATION_CODE = "VALIDATION_ERROR"
VALIDATION_MESSAGE = "Dữ liệu gửi lên chưa hợp lệ. Hãy kiểm tra các trường được nêu."
MAX_REPORTED_FIELDS = 10

# Reason per FastAPI / pydantic error type. Unknown types fall back to one generic sentence.
_REASON_BY_TYPE: dict[str, str] = {
    "missing": "Thiếu giá trị bắt buộc.",
    "string_too_short": "Quá ngắn.",
    "string_too_long": "Quá dài.",
    "too_short": "Có quá ít phần tử.",
    "too_long": "Có quá nhiều phần tử.",
    "greater_than_equal": "Giá trị nhỏ hơn mức tối thiểu.",
    "greater_than": "Giá trị phải lớn hơn mức cho phép.",
    "less_than_equal": "Giá trị lớn hơn mức tối đa.",
    "less_than": "Giá trị phải nhỏ hơn mức cho phép.",
    "literal_error": "Giá trị không nằm trong danh sách cho phép.",
    "enum": "Giá trị không nằm trong danh sách cho phép.",
    "int_parsing": "Phải là số nguyên.",
    "float_parsing": "Phải là số.",
    "bool_parsing": "Phải là đúng hoặc sai.",
    "json_invalid": "Nội dung không phải JSON hợp lệ.",
    "model_attributes_type": "Sai cấu trúc dữ liệu.",
    "dict_type": "Phải là một đối tượng.",
    "list_type": "Phải là một danh sách.",
    "string_type": "Phải là chuỗi ký tự.",
}
_GENERIC_REASON = "Giá trị không hợp lệ."


def field_reason(error_type: str) -> str:
    if error_type.endswith("_type") and error_type not in _REASON_BY_TYPE:
        return "Sai kiểu dữ liệu."
    return _REASON_BY_TYPE.get(error_type, _GENERIC_REASON)


def validation_body(errors: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """The 422 response body for a failed validation.

    ``detail`` keeps FastAPI's list shape so existing API clients still read ``loc``, ``msg`` and
    ``type``, but ``msg`` is the Vietnamese reason instead of the framework text. ``code`` and
    ``message`` are added at the top level and are stable. ``input`` and ``ctx`` from the framework
    are deliberately left out, so no submitted value is echoed.
    """
    detail = [
        {
            "loc": [part if isinstance(part, int) else str(part) for part in error.get("loc", ())],
            "msg": field_reason(str(error.get("type", ""))),
            "type": str(error.get("type", ""))[:64],
        }
        for error in list(errors)[:MAX_REPORTED_FIELDS]
    ]
    return {"detail": detail, "code": VALIDATION_CODE, "message": VALIDATION_MESSAGE}
