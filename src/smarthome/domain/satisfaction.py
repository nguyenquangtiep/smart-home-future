"""Whether a device already holds a requested state, judged from trustworthy state only.

Used by planning, by plan and scene execution right before dispatch, and by the router. A state
that is stale, simulated-unknown, offline or still changing never counts: the command is then
sent and the normal verification decides.
"""

from smarthome.domain.capabilities import CapabilityKind, CommandValue
from smarthome.domain.state import Connectivity, DeviceView, DisplayStatus

TRUSTED_STATES = frozenset({DisplayStatus.CONFIRMED, DisplayStatus.SIMULATED})


def requested_state_holds(view: DeviceView, kind: CapabilityKind, value: CommandValue) -> bool:
    """True only when the device is online, its reading for ``kind`` is trusted and equal to
    ``value``, and no command for that capability is still in progress."""
    # Only a device known to be online can be judged: offline and unknown connectivity both fail.
    if view.connectivity is not Connectivity.ONLINE:
        return False
    capability = next((cap for cap in view.capabilities if cap.kind is kind), None)
    if capability is None or capability.status not in TRUSTED_STATES:
        return False
    if capability.pending_command_id is not None:
        return False
    return capability.value == value
