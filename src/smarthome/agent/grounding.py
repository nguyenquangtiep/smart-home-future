"""What the LLM may see about a household (P0-15A data minimization).

Only what planning needs: room names, device names and types, capability definitions, current
values and how fresh each value is, plus the household's local clock (added by the planner).
Never credentials, gateway or network references, member identities, emails or coordinates. The
data is the actor's own home only; other homes never reach the prompt.
"""

import json
from collections.abc import Collection

from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor
from smarthome.domain.capabilities import Capability
from smarthome.domain.models import Device
from smarthome.domain.state import CapabilityView, DeviceView


def _capability(cap: Capability, view: CapabilityView | None) -> dict[str, object]:
    entry: dict[str, object] = {
        "capability": cap.kind.value,
        "writable": cap.writable,
    }
    if cap.minimum is not None:
        entry["minimum"] = cap.minimum
    if cap.maximum is not None:
        entry["maximum"] = cap.maximum
    if cap.options:
        entry["options"] = list(cap.options)
    if cap.unit:
        entry["unit"] = cap.unit
    if view is not None and view.value is not None:
        entry["current_value"] = view.value
    if view is not None:
        # Freshness: a stale or unknown value is shown as such, so it is never presented as current.
        entry["state"] = view.status.value
    return entry


def _device(view: DeviceView, capabilities: list[dict[str, object]]) -> dict[str, object]:
    return {
        "device_id": view.id,
        "name": view.name,
        "type": view.type,
        "room_id": view.room_id,
        "connectivity": view.connectivity.value,
        "capabilities": capabilities,
    }


def device_entry(control: ControlService, device: Device) -> dict[str, object]:
    """One device of the household as the planner and the read-only tools see it: identity, room,
    connectivity and each capability with its definition and freshness. Shared by both paths."""
    view = control.view(device)
    views_by_kind = {cap.kind: cap for cap in view.capabilities}
    capabilities = [_capability(cap, views_by_kind.get(cap.kind)) for cap in device.capabilities]
    return _device(view, capabilities)


def household_context(
    actor: Actor,
    control: ControlService,
    *,
    room_ids: Collection[str] = (),
    device_types: Collection[str] = (),
) -> dict[str, object]:
    """Rooms and devices of the actor's home, reduced to the fields a plan needs.

    ``room_ids`` and ``device_types`` (V5.0.3) keep the devices a request is about, so the prompt
    stays small: a device in a named room or of a named type. When the selection would leave no
    device, the whole home is used."""
    home = control.home(actor.home_id)
    devices = []
    candidates = list(control.home_devices(actor.home_id))
    # A device is relevant when it is in a named room OR of a named type. Combining the two with
    # AND hid devices a mixed request names ("đèn phòng ngủ và điều hòa phòng khách").
    selected = [
        d
        for d in candidates
        if not (room_ids or device_types) or d.room_id in room_ids or d.type.value in device_types
    ]
    for device in selected or candidates:
        devices.append(device_entry(control, device))
    return {
        "rooms": [{"room_id": room.id, "name": room.name} for room in home.rooms],
        "devices": devices,
    }


def serialize(context: dict[str, object], *, compact: bool = False) -> str:
    """JSON text for the prompt. Ensure-ascii off keeps Vietnamese names readable. ``compact``
    (V5.0.3) drops the spaces after separators, which the model does not need."""
    separators = (",", ":") if compact else None
    return json.dumps(context, ensure_ascii=False, sort_keys=True, separators=separators)
