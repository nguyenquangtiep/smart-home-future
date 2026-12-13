"""Tool registry for the hybrid agent (Phase 6A).

Every tool runs on the server, for the authenticated actor only. The registry:

- accepts only tools whose arguments follow a JSON Schema subset this module can check;
- validates every call before the handler runs (unknown tool, wrong type, unexpected or missing
field, out-of-range
  value), and returns a fixed error code instead of running;
- limits every result to ``MAX_RESULT_CHARS``;
- never exposes a device command. The only tool that can change what happens is ``propose_plan``,
and it executes
  nothing: its arguments are a candidate plan that the planner checks with the existing rules and
  the governance
  pipeline (``agent/plan.py``, ``agent/eligibility.py``, ``control/``).

Read tools use the shared serializers in ``agent/grounding.py``. They read the authorized home only,
through
``ControlService`` methods that take the actor's home id, so a device of another home is reported as
not found.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from smarthome.agent.grounding import device_entry
from smarthome.agent.response_schema import proposal_response_schema
from smarthome.agent.tool_contract import (
    TOOL_FAILED,
    TOOL_INVALID_ARGUMENTS,
    TOOL_NOT_FOUND,
    TOOL_RESULT_TOO_LARGE,
    TOOL_UNKNOWN,
    ToolCall,
    ToolResult,
    ToolSpec,
)
from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import DeviceType

MAX_RESULT_CHARS = 4000
PROPOSE_TOOL = "propose_plan"
_NAME_PATTERN = "abcdefghijklmnopqrstuvwxyz_"
SENSOR_KINDS = frozenset({"temperature", "humidity"})


@dataclass(frozen=True)
class ToolContext:
    """What a handler may use: the server-resolved actor and the control service. Nothing from the
    model.
    """

    actor: Actor
    control: ControlService


Handler = Callable[[ToolContext, Mapping[str, Any]], dict[str, Any]]


@dataclass(frozen=True)
class ToolDef:
    name: str
    description: str
    parameters: Mapping[str, Any]
    handler: Handler | None
    # True for read tools. The propose tool is not read-only in effect, but it has no handler and
    # executes nothing.
    read_only: bool = True


@dataclass
class ToolRegistry:
    _tools: dict[str, ToolDef] = field(default_factory=dict)

    def register(self, tool: ToolDef) -> None:
        if not tool.name or len(tool.name) > 40 or any(c not in _NAME_PATTERN for c in tool.name):
            raise ValueError("tool name must be 1 to 40 lowercase letters or underscores")
        if tool.name in self._tools:
            raise ValueError("tool already registered")
        if tool.parameters.get("type") != "object":
            raise ValueError("tool parameters must be an object schema")
        if tool.name != PROPOSE_TOOL and not tool.read_only:
            # Only the propose tool may be non-read. Any other write needs its own policy review.
            raise ValueError("only the propose tool may be declared non-read-only")
        if tool.name != PROPOSE_TOOL and tool.handler is None:
            raise ValueError("a read tool needs a handler")
        self._tools[tool.name] = tool

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._tools))

    def specs(self) -> tuple[ToolSpec, ...]:
        return tuple(
            ToolSpec(name=tool.name, description=tool.description, parameters=tool.parameters)
            for tool in (self._tools[name] for name in sorted(self._tools))
        )

    def get(self, name: str) -> ToolDef | None:
        return self._tools.get(name)

    def invoke(self, call: ToolCall, context: ToolContext) -> ToolResult:
        """Runs one authorized read tool, or refuses with a fixed code.

        The propose tool is never run here.
        """
        tool = self._tools.get(call.name)
        if tool is None:
            return _error(call, TOOL_UNKNOWN)
        if tool.handler is None:
            # propose_plan: the loop reads its arguments as a candidate plan. Running it is not a
            # tool action.
            return _error(call, TOOL_UNKNOWN)
        problems = validate_arguments(tool.parameters, call.arguments)
        if problems:
            return _error(call, TOOL_INVALID_ARGUMENTS)
        try:
            payload = tool.handler(context, call.arguments)
        except LookupError:
            return _error(call, TOOL_NOT_FOUND)
        except Exception:  # noqa: BLE001 - a handler failure must never reach the model or the user as text
            return _error(call, TOOL_FAILED)
        if len(json.dumps(payload, ensure_ascii=False)) > MAX_RESULT_CHARS:
            return _error(call, TOOL_RESULT_TOO_LARGE)
        return ToolResult(call_id=call.call_id, name=call.name, ok=True, payload=payload)


def _error(call: ToolCall, code: str) -> ToolResult:
    return ToolResult(call_id=call.call_id, name=call.name, ok=False, error=code)


# --- JSON Schema subset
# -------------------------------------------------------------------------------------------

_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list,),
}


def validate_arguments(schema: Mapping[str, Any], value: Any, path: str = "$") -> list[str]:
    """Problems with ``value`` against ``schema``, as ``path: rule`` strings. Empty when valid.

    Supports ``type``, ``enum``, ``properties``, ``required``, ``additionalProperties`` (False
    only), ``items``,
    ``maxItems``, ``minLength``, ``maxLength``, ``minimum`` and ``maximum``. Messages never echo the
    value."""
    problems: list[str] = []
    expected = schema.get("type")
    if expected is not None:
        python_types = _TYPES.get(str(expected), ())
        if not isinstance(value, python_types) or (
            expected in ("integer", "number") and isinstance(value, bool)
        ):
            return [f"{path}: type"]
    if "enum" in schema and value not in schema["enum"]:
        problems.append(f"{path}: enum")
    if isinstance(value, str):
        if "maxLength" in schema and len(value) > int(schema["maxLength"]):
            problems.append(f"{path}: maxLength")
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            problems.append(f"{path}: minLength")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            problems.append(f"{path}: minimum")
        if "maximum" in schema and value > schema["maximum"]:
            problems.append(f"{path}: maximum")
    if isinstance(value, dict):
        properties: Mapping[str, Any] = schema.get("properties", {})
        for name in schema.get("required", []):
            if name not in value:
                problems.append(f"{path}.{name}: required")
        if schema.get("additionalProperties") is False:
            for name in value:
                if name not in properties:
                    problems.append(f"{path}.{name}: unexpected")
        for name, child in value.items():
            if name in properties:
                problems.extend(validate_arguments(properties[name], child, f"{path}.{name}"))
    if isinstance(value, list):
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            problems.append(f"{path}: maxItems")
        if "items" in schema:
            for index, child in enumerate(value):
                problems.extend(validate_arguments(schema["items"], child, f"{path}[{index}]"))
    return problems


def to_json_schema(node: Any) -> Any:
    """Convert the proposal schema to lowercase JSON Schema with integer limits."""
    if isinstance(node, dict):
        converted: dict[str, Any] = {}
        for key, value in node.items():
            if key == "type" and isinstance(value, str):
                converted[key] = value.lower()
            elif key in ("maxItems", "minItems", "maxLength", "minLength") and isinstance(
                value, str
            ):
                converted[key] = int(value)
            else:
                converted[key] = to_json_schema(value)
        return converted
    if isinstance(node, list):
        return [to_json_schema(item) for item in node]
    return node


# --- Built-in tools
# -----------------------------------------------------------------------------------------------

_ROOM_ID = {"type": "string", "minLength": 1, "maxLength": 64}
_DEVICE_ID = {"type": "string", "minLength": 1, "maxLength": 64}
_NO_ARGUMENTS: dict[str, Any] = {"type": "object", "properties": {}, "additionalProperties": False}


def _list_rooms(context: ToolContext, _arguments: Mapping[str, Any]) -> dict[str, Any]:
    home = context.control.home(context.actor.home_id)
    return {"rooms": [{"room_id": room.id, "name": room.name} for room in home.rooms]}


def _list_devices(context: ToolContext, arguments: Mapping[str, Any]) -> dict[str, Any]:
    room_id = arguments.get("room_id")
    device_type = arguments.get("device_type")
    devices = []
    for device in context.control.home_devices(context.actor.home_id):
        if room_id is not None and device.room_id != room_id:
            continue
        if device_type is not None and device.type.value != device_type:
            continue
        devices.append(
            {
                "device_id": device.id,
                "name": device.name,
                "room_id": device.room_id,
                "type": device.type.value,
            }
        )
    return {"devices": devices}


def _device_in_home(context: ToolContext, device_id: str) -> Any:
    """The device when it belongs to the actor's home. Another home's device is 'not found', like an
    unknown id.
    """
    for device in context.control.home_devices(context.actor.home_id):
        if device.id == device_id:
            return device
    raise LookupError(device_id)


def _get_device_state(context: ToolContext, arguments: Mapping[str, Any]) -> dict[str, Any]:
    device = _device_in_home(context, str(arguments["device_id"]))
    return {"device": device_entry(context.control, device)}


def _get_environment(context: ToolContext, arguments: Mapping[str, Any]) -> dict[str, Any]:
    room_id = arguments.get("room_id")
    readings = []
    for device in context.control.home_devices(context.actor.home_id):
        if room_id is not None and device.room_id != room_id:
            continue
        entry = device_entry(context.control, device)
        for capability in entry["capabilities"]:  # type: ignore[index]
            if capability["capability"] in SENSOR_KINDS:  # type: ignore[index]
                readings.append(
                    {
                        "device_id": device.id,
                        "room_id": device.room_id,
                        "capability": capability["capability"],  # type: ignore[index]
                        "unit": capability.get("unit"),  # type: ignore[union-attr]
                        "value": capability.get("current_value"),  # type: ignore[union-attr]
                        "state": capability.get("state"),  # type: ignore[union-attr]
                    }
                )
    local_time = context.control.now().strftime("%Y-%m-%d %H:%M")
    return {"readings": readings, "local_time": local_time, "timezone": "Asia/Ho_Chi_Minh"}


def _declare_intent(context: ToolContext, arguments: Mapping[str, Any]) -> dict[str, Any]:
    """Validate an intent frame and return the devices it resolves to. Read-only: nothing runs."""
    # Imported here: the planner imports this module.
    from smarthome.agent.intent import IntentFrame  # noqa: PLC0415
    from smarthome.agent.planner import snapshot  # noqa: PLC0415
    from smarthome.agent.resolver import resolve_all, unknown_references  # noqa: PLC0415

    frame = IntentFrame.model_validate(dict(arguments))
    snap = snapshot(context.actor, context.control)
    if unknown_references(frame, snap):
        raise LookupError("unknown reference in intent")
    resolution = resolve_all(frame, snap)
    names = {device.id: device for device in snap.devices}
    candidates = []
    for device_id in resolution.candidates:
        device = names[device_id]
        candidates.append(
            {
                "device_id": device.id,
                "name": device.name,
                "room_id": device.room_id,
                "type": device.type.value,
            }
        )
    return {
        "request_kind": frame.request_kind.value,
        "candidates": candidates,
        "left_out": [
            {"device_id": left.device_id, "reason": left.reason} for left in resolution.left_out
        ],
        "reason": resolution.reason,
    }


DECLARE_INTENT = "declare_intent"
_ROOM_IDS = {
    "type": "array",
    "items": {"type": "string", "minLength": 1, "maxLength": 64},
    "maxItems": 8,
}
_CLAUSE_SCOPE: dict[str, Any] = {
    "type": "object",
    "properties": {
        "room_ids": _ROOM_IDS,
        "floor_ids": {"type": "array", "items": {"type": "string", "maxLength": 64}, "maxItems": 4},
        "device_types": {
            "type": "array",
            "items": {"type": "string", "enum": [t.value for t in DeviceType]},
            "maxItems": 8,
        },
        "capability": {"type": "string", "enum": [c.value for c in CapabilityKind]},
        "state": {"type": "string", "enum": ["any", "on", "off"]},
        "exclude_device_ids": {
            "type": "array",
            "items": {"type": "string", "maxLength": 64},
            "maxItems": 16,
        },
        "exclude_room_ids": _ROOM_IDS,
    },
    "additionalProperties": False,
}
_DECLARE_INTENT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "request_kind": {
            "type": "string",
            "enum": ["command", "query", "advice", "unsupported", "unclear"],
        },
        "basis": {"type": "string", "enum": ["explicit", "inferred"]},
        "goal": {"type": "string", "maxLength": 120},
        "scope": {
            "type": "object",
            "properties": {
                "room_ids": _ROOM_IDS,
                "floor_ids": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 64},
                    "maxItems": 4,
                },
                "device_types": {
                    "type": "array",
                    "items": {"type": "string", "enum": [t.value for t in DeviceType]},
                    "maxItems": 8,
                },
                "capability": {"type": "string", "enum": [c.value for c in CapabilityKind]},
                "state": {"type": "string", "enum": ["any", "on", "off"]},
                "exclude_device_ids": {
                    "type": "array",
                    "items": {"type": "string", "maxLength": 64},
                    "maxItems": 16,
                },
                "exclude_room_ids": _ROOM_IDS,
            },
            "additionalProperties": False,
        },
        "conditional": {"type": "boolean"},
        "self_reported_uncertainty": {"type": "string", "enum": ["none", "low", "high"]},
        "clarification": {"type": "string", "maxLength": 200},
        # ADR 0015, 13.2: optional clauses, each resolved with its own scope. Omit for one scope.
        "clauses": {
            "type": "array",
            "maxItems": 6,
            "items": {
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "maxLength": 120},
                    "scope": _CLAUSE_SCOPE,
                    "value": {"type": "string", "maxLength": 32},
                },
                "additionalProperties": False,
            },
        },
    },
    "required": ["request_kind", "basis"],
    "additionalProperties": False,
}


def _propose_parameters() -> dict[str, Any]:
    return to_json_schema(proposal_response_schema())


def default_registry() -> ToolRegistry:
    """The Phase 6A tool set. Read tools first, then the propose tool. No command or execution tool
    exists here.
    """
    registry = ToolRegistry()
    registry.register(
        ToolDef(
            "list_rooms",
            "List the rooms of the household with their ids and names.",
            _NO_ARGUMENTS,
            _list_rooms,
        )
    )
    registry.register(
        ToolDef(
            "list_devices",
            "List devices of the household, optionally in one room or of one type.",
            {
                "type": "object",
                "properties": {
                    "room_id": _ROOM_ID,
                    "device_type": {"type": "string", "enum": [t.value for t in DeviceType]},
                },
                "additionalProperties": False,
            },
            _list_devices,
        )
    )
    registry.register(
        ToolDef(
            "get_device_state",
            "Get one device with its capabilities, current values and freshness (confirmed, "
            "stale, unknown, offline "
            "or pending). A pending value is not a confirmed state.",
            {
                "type": "object",
                "properties": {"device_id": _DEVICE_ID},
                "required": ["device_id"],
                "additionalProperties": False,
            },
            _get_device_state,
        )
    )
    registry.register(
        ToolDef(
            "get_environment",
            "Read temperature and humidity sensors, optionally in one room, with the local time.",
            {"type": "object", "properties": {"room_id": _ROOM_ID}, "additionalProperties": False},
            _get_environment,
        )
    )
    registry.register(
        ToolDef(
            DECLARE_INTENT,
            "Declare what the request means: its kind, whether devices were named or inferred, the "
            "scope, state conditions and exclusions. Returns the devices it resolves to. "
            "Changes nothing.",
            _DECLARE_INTENT_SCHEMA,
            _declare_intent,
        )
    )
    registry.register(
        ToolDef(
            PROPOSE_TOOL,
            "Propose a candidate plan. This records a proposal only; nothing runs until the "
            "server checks it and the "
            "person confirms.",
            _propose_parameters(),
            None,
            read_only=False,
        )
    )
    return registry
