"""What the LLM may see about a household (P0-15A data minimization).

Only what planning needs: room names, device names and types, capability definitions and current
values. Never credentials, gateway or network references, member identities, emails, coordinates
or timestamps. The data is the actor's own home only; other homes never reach the prompt.
"""

import json

from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor
from smarthome.domain.capabilities import Capability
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


def household_context(actor: Actor, control: ControlService) -> dict[str, object]:
    """Rooms and devices of the actor's home, reduced to the fields a plan needs."""
    home = control.home(actor.home_id)
    devices = []
    for device in control.home_devices(actor.home_id):
        view = control.view(device)
        views_by_kind = {cap.kind: cap for cap in view.capabilities}
        capabilities = [
            _capability(cap, views_by_kind.get(cap.kind)) for cap in device.capabilities
        ]
        devices.append(_device(view, capabilities))
    return {
        "rooms": [{"room_id": room.id, "name": room.name} for room in home.rooms],
        "devices": devices,
    }


def serialize(context: dict[str, object]) -> str:
    """JSON text for the prompt. Ensure-ascii off keeps Vietnamese names readable."""
    return json.dumps(context, ensure_ascii=False, sort_keys=True)
