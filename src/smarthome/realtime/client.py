"""Reference client algorithm for the realtime stream (LLD P0-08 §4), for tests and development.

Not the production frontend (P0-11/12): a small, transport-free state machine that shows how a
client must treat the stream, plus the reconnect policy. ``scripts/stream_client.py`` drives it
over a real WebSocket.

Rules (one connection = one stream):

* The first message must be a ``snapshot``: it replaces the whole cache and sets the cursor,
  even if its ``seq`` is lower than before (a new connection may see a new ``stream_id``).
* ``seq == last + 1`` in the same ``home_id``/``stream_id``: apply, advance the cursor.
* ``seq <= last``: duplicate, ignored (never re-applied, never downgrades state).
* A gap, another home, another stream, or a second snapshot: desynchronized; stop applying,
  close and reconnect for a fresh snapshot.
* Unknown ``schema_version`` or ``type``: incompatible; stop applying, do not treat anything as
  a command success, do not reconnect in a tight loop.
* Losing the connection is *not* "device offline": the cache is kept and marked not live.

There is no replay, resume token or ``since`` cursor: after a reconnect only the current state
is guaranteed. Command IDs the client sent and that are missing from the new snapshot are
reconciled through REST (``commands_to_reconcile``).
"""

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

SCHEMA_VERSION = 1
EVENT_TYPES = frozenset({"device.view", "command.updated", "safety.alert"})
TERMINAL_STATUSES = frozenset(
    {"succeeded", "failed", "rejected", "cancelled", "expired", "timed_out", "interrupted"}
)


class Applied(StrEnum):
    SNAPSHOT = "snapshot"
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    DESYNC = "desync"  # close and reconnect for a fresh snapshot
    INCOMPATIBLE = "incompatible"  # stop; report, no tight reconnect loop
    IGNORED = "ignored"  # already desynchronized or incompatible


@dataclass
class StreamCache:
    """Client-side cache of one home, fed with decoded JSON messages."""

    home_id: str
    stream_id: str | None = None
    seq: int | None = None
    devices: dict[str, dict[str, Any]] = field(default_factory=dict)
    active_commands: dict[str, dict[str, Any]] = field(default_factory=dict)
    alerts: dict[str, dict[str, Any]] = field(default_factory=dict)
    command_status: dict[str, str] = field(default_factory=dict)  # every command seen, last status
    state: str = "connecting"  # connecting | live | desync | incompatible | offline
    reason: str | None = None

    @property
    def live(self) -> bool:
        return self.state == "live"

    def connection_opened(self) -> None:
        """A new connection: the next message must be a snapshot. The cache is kept."""
        self.state, self.reason = "connecting", None

    def connection_lost(self) -> None:
        """Keep the last data, labelled not live. This says nothing about the devices."""
        if self.state in ("connecting", "live"):
            self.state = "offline"

    def apply(self, message: Mapping[str, Any]) -> Applied:
        if self.state in ("desync", "incompatible"):
            return Applied.IGNORED
        if message.get("schema_version") != SCHEMA_VERSION:
            return self._stop("incompatible", "SCHEMA_VERSION")
        kind = message.get("type")
        if kind == "snapshot":
            return self._snapshot(message)
        if kind not in EVENT_TYPES:
            return self._stop("incompatible", "UNKNOWN_TYPE")
        if self.state != "live":
            return self._stop("desync", "EVENT_BEFORE_SNAPSHOT")
        if message.get("home_id") != self.home_id:
            return self._stop("desync", "WRONG_HOME")
        if message.get("stream_id") != self.stream_id:
            return self._stop("desync", "STREAM_CHANGED")
        seq = message.get("seq")
        if type(seq) is not int or self.seq is None:
            return self._stop("desync", "BAD_SEQ")
        if seq <= self.seq:
            return Applied.DUPLICATE
        if seq != self.seq + 1:
            return self._stop("desync", "SEQ_GAP")
        data = message.get("data") or {}
        if kind == "device.view":
            device = data["device"]
            self.devices[device["id"]] = device
        elif kind == "command.updated":
            command = data["command"]
            self.command_status[command["id"]] = command["status"]
            if command["status"] in TERMINAL_STATUSES:
                self.active_commands.pop(command["id"], None)
            else:
                self.active_commands[command["id"]] = command
        else:
            alert = data["alert"]
            if alert["state"] == "resolved":
                self.alerts.pop(alert["id"], None)
            else:
                self.alerts[alert["id"]] = alert
        self.seq = seq
        return Applied.APPLIED

    def commands_to_reconcile(self, sent: set[str]) -> set[str]:
        """Command IDs this client sent that the current snapshot no longer shows as active:
        they may have finished while disconnected; read them through REST."""
        return {cid for cid in sent if cid not in self.active_commands}

    def _snapshot(self, message: Mapping[str, Any]) -> Applied:
        if self.state == "live":
            return self._stop("desync", "UNEXPECTED_SNAPSHOT")
        if message.get("home_id") != self.home_id:
            return self._stop("desync", "WRONG_HOME")
        data = message["data"]
        self.devices = {d["id"]: d for d in data["devices"]}
        self.active_commands = {c["id"]: c for c in data["active_commands"]}
        for command in data["active_commands"]:
            self.command_status[command["id"]] = command["status"]
        self.alerts = {a["id"]: a for a in data["alerts"]}
        self.stream_id, self.seq = message["stream_id"], message["seq"]
        self.state, self.reason = "live", None
        return Applied.SNAPSHOT

    def _stop(self, state: str, reason: str) -> Applied:
        self.state, self.reason = state, reason
        return Applied.INCOMPATIBLE if state == "incompatible" else Applied.DESYNC


# ---- reconnect policy -------------------------------------------------------------------------

AUTH_CLOSE_CODE = 4401
OVERLOAD_CLOSE_CODE = 1013
MAX_BACKOFF_S = 30.0
OVERLOAD_MIN_S = 5.0
STABLE_RESET_S = 60.0


@dataclass
class ReconnectPolicy:
    """Full jitter: wait ``uniform(0, min(30, 2**attempt))`` s; at least 5 s after 1013; reset
    the attempt counter after 60 s of a stable connection. 4401 or a refused handshake means:
    check the session through REST and log in again, do not reconnect automatically."""

    rng: Callable[[float, float], float] = random.uniform
    attempt: int = 0

    def connected_for(self, seconds: float) -> None:
        if seconds >= STABLE_RESET_S:
            self.attempt = 0

    def next_delay(self, close_code: int | None) -> float | None:
        """Seconds to wait before reconnecting, or None when the client must not reconnect."""
        if close_code == AUTH_CLOSE_CODE:
            return None
        delay = self.rng(0.0, min(MAX_BACKOFF_S, 2.0**self.attempt))
        self.attempt += 1
        if close_code == OVERLOAD_CLOSE_CODE:
            delay = max(delay, OVERLOAD_MIN_S)
        return delay
