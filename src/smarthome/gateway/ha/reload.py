"""Operator-controlled reload of reliability profiles (S2-09 E / F28).

A reload is one transaction on the owning event loop:

1. ``check_candidate`` validates the complete candidate file with the startup loader, then checks
   it against the history of every profile revision already activated in this process:
   - the same ``profile_id`` and ``revision`` with different content is refused;
   - a revision lower than one already activated (rollback) is refused;
   - a removed profile may come back only with a newer revision or identical content.
2. ``ProfileReloader.reload`` activates the candidate **synchronously** (no await between the
   steps): ControlService withdraws trust for changed identities, then each HA mapping sink swaps
   its registry and bumps its ``registry_generation``. Queued changes of an older generation are
   dropped by the gateway, so they cannot be judged as new qualified evidence.
3. Only after activation, the downgrade reports are published asynchronously. A cancelled or failed
   publish leaves no stale trust: the trust was already withdrawn in step 2.

Trust is never restored by a reload. Only a changed value that passes the new registry is evidence.

Operator trigger: SIGHUP on POSIX systems, sent by a process with the same OS user (or root). It
reloads only the configured profile file; no path, body or remote request is accepted. Windows has
no SIGHUP delivery to asyncio, so no production trigger exists there. Tests call ``reload``.

No file content, credential or profile field value is logged or audited. Audit details carry fixed
codes and counts only.
"""

import asyncio
import contextlib
import hashlib
import json
import signal
import sys
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from smarthome.core.logging import get_logger
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import Device
from smarthome.gateway.base import StateReport
from smarthome.gateway.ha.profiles import ProfileError, ProfileRegistry, load_profiles

logger = get_logger("gateway.ha.reload")

MAX_REVISION_HISTORY = 10_000  # bounded memory for the per-process revision history


class ControlLike(Protocol):
    def set_reliability_profiles(self, profiles: Mapping[tuple[str, CapabilityKind], str]) -> int:
        """Replace the approved identities; invalidates changed devices (ControlService)."""


class SinkLike(Protocol):
    def activate_profiles(self, registry: ProfileRegistry) -> list[StateReport]:
        """Synchronously swap the registry; returns the downgrade reports to publish."""

    async def publish(self, reports: Iterable[StateReport]) -> None:
        """Asynchronously notify the downgrades (trust is already withdrawn)."""


class ReloadRejectedError(Exception):
    """The candidate was refused; ``code`` is a fixed machine-readable reason."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ReloadSummary:
    profiles: int
    approved_capabilities: int
    downgraded_reports: int = 0


def _digest(profile: object) -> str:
    dumped = profile.model_dump(mode="json")  # type: ignore[attr-defined]
    return hashlib.sha256(json.dumps(dumped, sort_keys=True).encode("utf-8")).hexdigest()


@dataclass
class RevisionHistory:
    """Digest of every (profile_id, revision) activated in this process."""

    digests: dict[tuple[str, int], str] = field(default_factory=dict)
    highest: dict[str, int] = field(default_factory=dict)

    @classmethod
    def of(cls, registry: ProfileRegistry) -> "RevisionHistory":
        history = cls()
        history.record(registry)
        return history

    def check(self, registry: ProfileRegistry) -> None:
        for profile in registry.profiles:
            pid, rev = profile.profile_id, profile.revision
            known = self.digests.get((pid, rev))
            if known is not None and known != _digest(profile):
                raise ReloadRejectedError("REVISION_CONTENT_CHANGED")
            if known is None and rev < self.highest.get(pid, 0):
                raise ReloadRejectedError("REVISION_ROLLBACK")

    def record(self, registry: ProfileRegistry) -> None:
        for profile in registry.profiles:
            key = (profile.profile_id, profile.revision)
            if key not in self.digests and len(self.digests) >= MAX_REVISION_HISTORY:
                raise ReloadRejectedError("REVISION_HISTORY_FULL")
            self.digests[key] = _digest(profile)
            self.highest[profile.profile_id] = max(
                self.highest.get(profile.profile_id, 0), profile.revision
            )


def check_candidate(
    path: str | Path, *, environment: str, history: RevisionHistory
) -> ProfileRegistry:
    """Validate the whole candidate file; raises ReloadRejectedError with a fixed code."""
    try:
        candidate = load_profiles(str(path), environment=environment)
    except ProfileError:
        raise ReloadRejectedError("CANDIDATE_INVALID") from None
    history.check(candidate)
    return candidate


@dataclass(frozen=True)
class ReloadResult:
    activated: bool
    code: str
    summary: ReloadSummary | None = None


AuditFn = Callable[[str, dict[str, object]], Awaitable[None]]


class ProfileReloader:
    """Owns the single active registry of this process and serializes reload transactions."""

    def __init__(
        self,
        *,
        path: str | Path,
        environment: str,
        initial: ProfileRegistry,
        control: ControlLike,
        devices: Iterable[Device],
        sinks: Callable[[], Iterable[SinkLike]],
        audit: AuditFn | None = None,
    ) -> None:
        self.path = Path(path)
        self.environment = environment
        self.current = initial
        self._history = RevisionHistory.of(initial)
        self._control = control
        self._devices = tuple(devices)
        self._sinks = sinks
        self._audit = audit
        self._lock = asyncio.Lock()

    async def reload(self) -> ReloadResult:
        async with self._lock:  # concurrent requests run one after another
            try:
                candidate = check_candidate(
                    self.path, environment=self.environment, history=self._history
                )
            except ReloadRejectedError as exc:
                await self._record("profile.reload_rejected", {"reason": exc.code})
                return ReloadResult(False, exc.code)
            # --- synchronous activation: no await from here to the end of the swap ---
            approved = candidate.approved(self._devices)
            self._control.set_reliability_profiles(approved)
            sinks = list(self._sinks())
            pending = [(sink, sink.activate_profiles(candidate)) for sink in sinks]
            self.current = candidate
            self._history.record(candidate)
            summary = ReloadSummary(
                profiles=len(candidate.profiles),
                approved_capabilities=len(approved),
                downgraded_reports=sum(len(reports) for _, reports in pending),
            )
            await self._record(
                "profile.reloaded",
                {
                    "profiles": summary.profiles,
                    "approved_capabilities": summary.approved_capabilities,
                    "downgrades": summary.downgraded_reports,
                },
            )
            # --- asynchronous notification: trust is already withdrawn at this point ---
            for sink, reports in pending:
                await sink.publish(reports)
            return ReloadResult(True, "RELOADED", summary)

    async def _record(self, action: str, detail: dict[str, object]) -> None:
        logger.info("PROFILE_RELOAD %s %s", action, detail)
        if self._audit is not None:
            await self._audit(action, detail)


def install_signal_trigger(
    loop: asyncio.AbstractEventLoop,
    reloader: ProfileReloader,
) -> bool:
    """Reload on SIGHUP (POSIX only). Returns False where the platform has no such trigger."""
    if sys.platform == "win32" or not hasattr(signal, "SIGHUP"):
        logger.info("PROFILE_RELOAD_TRIGGER unavailable on this platform")
        return False
    tasks: set[asyncio.Task[ReloadResult]] = set()

    def on_signal() -> None:
        task = loop.create_task(reloader.reload())
        tasks.add(task)
        task.add_done_callback(tasks.discard)

    try:
        loop.add_signal_handler(signal.SIGHUP, on_signal)
    except (ValueError, RuntimeError, NotImplementedError):
        # Signal handlers exist only on the main thread; an embedded loop (for example a test
        # client portal) runs without the trigger. The startup must not fail for that reason.
        logger.info("PROFILE_RELOAD_TRIGGER not installed on this loop")
        return False
    return True


def remove_signal_trigger(loop: asyncio.AbstractEventLoop) -> None:
    if sys.platform != "win32" and hasattr(signal, "SIGHUP"):
        with contextlib.suppress(ValueError, RuntimeError, NotImplementedError):
            loop.remove_signal_handler(signal.SIGHUP)
