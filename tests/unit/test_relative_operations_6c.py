"""Phase 6C.3: deterministic relative parameter changes (ADR 0016, 15).

These tests use the real brightness and target-temperature capabilities. They cover the arithmetic,
the refusals, and the rule that a changed base value forces renewed confirmation rather than a
silent recalculation. The model's interpretation is not tested here.
"""

import pytest

from smarthome.domain.capabilities import CapabilityKind, brightness, target_temperature
from smarthome.domain.relative import RelativeRefusal, apply_relative, base_changed
from smarthome.domain.state import DisplayStatus

BRIGHTNESS = brightness()
TEMPERATURE = target_temperature()


def _apply(cap, base, *, status=DisplayStatus.CONFIRMED, op="increase", delta=10, unit=None):  # noqa: ANN001, ANN202
    return apply_relative(
        cap, base_value=base, base_status=status, operation=op, delta=delta, unit=unit
    )


def test_an_increase_from_the_authoritative_value_is_calculated_exactly() -> None:
    result = _apply(BRIGHTNESS, 30.0, delta=20, unit="%")
    assert result.ok and result.value == 50.0


def test_a_decrease_is_calculated_exactly() -> None:
    result = _apply(BRIGHTNESS, 60.0, op="decrease", delta=15)
    assert result.ok and result.value == 45.0


def test_a_simulated_reading_is_a_trustworthy_base() -> None:
    assert _apply(BRIGHTNESS, 30.0, status=DisplayStatus.SIMULATED).ok


def test_a_change_below_the_minimum_is_refused_not_clamped() -> None:
    result = _apply(BRIGHTNESS, 5.0, op="decrease", delta=10)
    assert result.refusal is RelativeRefusal.OUT_OF_RANGE and result.value is None


def test_a_change_above_the_maximum_is_refused_not_clamped() -> None:
    result = _apply(BRIGHTNESS, 95.0, delta=10)
    assert result.refusal is RelativeRefusal.OUT_OF_RANGE


def test_a_delta_off_the_device_step_is_refused() -> None:
    assert _apply(TEMPERATURE, 24.0, delta=0.25, unit="°C").refusal is RelativeRefusal.STEP_INVALID


def test_a_delta_on_the_half_degree_step_is_accepted() -> None:
    result = _apply(TEMPERATURE, 24.0, delta=0.5, unit="°C")
    assert result.ok and result.value == 24.5


def test_a_unit_that_does_not_match_the_capability_is_refused() -> None:
    assert _apply(BRIGHTNESS, 30.0, unit="°C").refusal is RelativeRefusal.UNIT_MISMATCH


@pytest.mark.parametrize(
    "status",
    [DisplayStatus.STALE, DisplayStatus.UNKNOWN, DisplayStatus.OFFLINE, DisplayStatus.PENDING],
)
def test_an_untrusted_reading_is_never_a_base(status: DisplayStatus) -> None:
    result = _apply(BRIGHTNESS, 30.0, status=status)
    assert result.refusal is RelativeRefusal.BASE_UNTRUSTED and result.value is None


def test_a_missing_reading_is_never_a_base() -> None:
    assert _apply(BRIGHTNESS, None).refusal is RelativeRefusal.BASE_UNTRUSTED
    assert _apply(BRIGHTNESS, True).refusal is RelativeRefusal.BASE_UNTRUSTED


def test_a_read_only_capability_cannot_change() -> None:
    from smarthome.domain.capabilities import sensor as make_sensor  # noqa: PLC0415

    reading = make_sensor(CapabilityKind.TEMPERATURE, "°C")
    result = apply_relative(
        reading,
        base_value=25.0,
        base_status=DisplayStatus.CONFIRMED,
        operation="increase",
        delta=1,
        unit=None,
    )
    assert result.refusal is RelativeRefusal.NOT_WRITABLE


def test_a_zero_or_negative_delta_is_refused() -> None:
    assert _apply(BRIGHTNESS, 30.0, delta=0).refusal is RelativeRefusal.STEP_INVALID
    assert _apply(BRIGHTNESS, 30.0, delta=-5).refusal is RelativeRefusal.STEP_INVALID


def test_a_base_value_that_changed_after_the_plan_requires_renewal() -> None:
    recorded = _apply(BRIGHTNESS, 30.0, delta=20).base
    assert recorded == 30.0
    assert base_changed(recorded, 40.0) is True
    assert base_changed(recorded, 30.0) is False


def test_an_unreadable_current_value_counts_as_changed() -> None:
    assert base_changed(30.0, None) is True
