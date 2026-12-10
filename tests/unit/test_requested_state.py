"""The shared "requested state already holds" check (V6 CP1).

Only a trustworthy, online reading equal to the requested value counts. Offline, stale, unknown
or still-changing state must never be treated as satisfied, because that would skip a command the
executor should have judged with current data.
"""

from types import SimpleNamespace

from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.satisfaction import requested_state_holds
from smarthome.domain.state import Connectivity, DisplayStatus


def _view(
    *,
    value: object = False,
    status: DisplayStatus = DisplayStatus.CONFIRMED,
    connectivity: Connectivity = Connectivity.ONLINE,
    pending_command_id: str | None = None,
) -> SimpleNamespace:
    capability = SimpleNamespace(
        kind=CapabilityKind.ON_OFF,
        value=value,
        status=status,
        pending_command_id=pending_command_id,
    )
    return SimpleNamespace(connectivity=connectivity, capabilities=[capability])


def test_trusted_equal_state_holds() -> None:
    assert requested_state_holds(_view(value=False), CapabilityKind.ON_OFF, False)


def test_simulated_state_is_trusted_like_confirmed_state() -> None:
    view = _view(value=True, status=DisplayStatus.SIMULATED)
    assert requested_state_holds(view, CapabilityKind.ON_OFF, True)


def test_different_value_does_not_hold() -> None:
    assert not requested_state_holds(_view(value=False), CapabilityKind.ON_OFF, True)


def test_offline_device_never_holds() -> None:
    view = _view(value=False, connectivity=Connectivity.OFFLINE)
    assert not requested_state_holds(view, CapabilityKind.ON_OFF, False)


def test_stale_or_unknown_reading_never_holds() -> None:
    assert not requested_state_holds(
        _view(value=False, status=DisplayStatus.STALE), CapabilityKind.ON_OFF, False
    )
    assert not requested_state_holds(
        _view(value=False, status=DisplayStatus.UNKNOWN), CapabilityKind.ON_OFF, False
    )


def test_state_with_a_command_in_progress_never_holds() -> None:
    view = _view(value=False, pending_command_id="cmd-1")
    assert not requested_state_holds(view, CapabilityKind.ON_OFF, False)


def test_missing_capability_never_holds() -> None:
    assert not requested_state_holds(_view(), CapabilityKind.BRIGHTNESS, 40)
