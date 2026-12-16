"""Mapping of framework validation errors to the application's answer (M-07)."""

from smarthome.api.validation_errors import (
    MAX_REPORTED_FIELDS,
    VALIDATION_CODE,
    VALIDATION_MESSAGE,
    field_reason,
    validation_body,
)


def test_known_error_types_have_a_vietnamese_reason() -> None:
    assert field_reason("missing") == "Thiếu giá trị bắt buộc."
    assert field_reason("string_too_short") == "Quá ngắn."
    assert field_reason("int_parsing") == "Phải là số nguyên."


def test_a_pydantic_type_family_name_gets_the_type_reason() -> None:
    assert field_reason("int_type") == "Sai kiểu dữ liệu."


def test_an_unknown_type_gets_a_generic_reason_never_the_framework_text() -> None:
    assert field_reason("some_future_error") == "Giá trị không hợp lệ."


def test_the_body_keeps_the_list_shape_with_localized_messages() -> None:
    errors = [
        {
            "type": "string_too_short",
            "loc": ("body", "password"),
            "msg": "String should have at least 8 characters",
            "input": "hunter2-secret",
            "ctx": {"min_length": 8},
        }
    ]
    body = validation_body(errors)
    assert body == {
        "detail": [{"loc": ["body", "password"], "msg": "Quá ngắn.", "type": "string_too_short"}],
        "code": VALIDATION_CODE,
        "message": VALIDATION_MESSAGE,
    }
    assert "hunter2-secret" not in str(body)
    assert "String should" not in str(body)


def test_integer_locations_stay_integers() -> None:
    errors = [{"type": "string_too_short", "loc": ("body", "steps", 0, "device_id")}]
    assert validation_body(errors)["detail"][0]["loc"] == ["body", "steps", 0, "device_id"]


def test_the_number_of_reported_items_is_bounded() -> None:
    errors = [{"type": "missing", "loc": ("body", f"f{i}")} for i in range(MAX_REPORTED_FIELDS + 5)]
    assert len(validation_body(errors)["detail"]) == MAX_REPORTED_FIELDS
