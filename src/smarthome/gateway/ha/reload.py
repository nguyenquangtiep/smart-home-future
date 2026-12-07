"""Operator-controlled reload of reliability profiles (S2-09 E / F28).

A reload is one transaction on the owning event loop:

1. ``check_candidate`` validates the complete candidate file with the startup loader, then checks
   it against the history of every profile revision already activated in this process:
   - the same ``profile_id`` and ``revision`` with different content is refused;
   - any revision lower than the highest one already activated for that profile is refused
     (rollback), whether that older revision is known or not;
   - a removed profile may come back only with the same or a newer revision and identical content
     (trust is still not restored).
   The history after the candidate is staged and its capacity is checked here as well. Nothing is
   changed before this point.
2. ``ProfileReloader.reload`` commits the staged history and activates the candidate
   **synchronously** (no await between the steps): ControlService withdraws trust for changed
   identities, then each HA mapping sink swaps its registry and bumps its ``registry_generation``.
   Queued changes of an older generation are dropped by the gateway, so they cannot be judged as new
   qualified evidence.
3. Only after activation, the downgrade reports are published asynchronously. A cancelled or failed
   publish leaves no stale trust: the trust was already withdrawn in step 2. If the audit write of
   a successful reload fails, the activation still stands (it cannot be undone safely); the failure
   is logged and the result says ``RELOADED_UNAUDITED``.

Trust is never restored by a reload. Only a changed value that passes the new registry is evidence.

Operator trigger: SIGHUP on POSIX systems, sent by a process with the same OS user (or root). It
reloads only the configured profile file; no path, body or remote request is accepted. Signals are
coalesced: at most one reload runs and at most one further reload is queued, however many signals
arrive. On shutdown the trigger stops accepting signals and drains the running reload (cancelling
it only after a timeout) before the database resources close. Windows has no SIGHUP delivery to
asyncio, so no production trigger exists there. Tests and development call ``reload`` directly.

Revision history lives in process memory. A restart clears it, so rollback protection does not
survive a restart. This is a documented limit (S2-09), not a durable guarantee.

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
    # ``capabilities`` is a set. Its serialized order depends on the process, so it is sorted
    # before hashing. Without this, the same content could look changed (CONTENT_CHANGED).
    if isinstance(dumped.get("capabilities"), list):
        dumped["capabilities"] = sorted(dumped["capabilities"])
    return hashlib.sha256(json.dumps(dumped, sort_keys=True).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class StagedHistory:
    """The history a candidate would leave behind. Built before activation, applied after."""

    digests: dict[tuple[str, int], str]
    highest: dict[str, int]


@dataclass
class RevisionHistory:
    """Digest of every (profile_id, revision) activated in this process."""

    digests: dict[tuple[str, int], str] = field(default_factory=dict)
    highest: dict[str, int] = field(default_factory=dict)

    @classmethod
    def of(cls, registry: ProfileRegistry) -> "RevisionHistory":
        history = cls()
        history.commit(history.stage(registry))
        return history

    def check(self, registry: ProfileRegistry) -> None:
        for profile in registry.profiles:
            pid, rev = profile.profile_id, profile.revision
            known = self.digests.get((pid, rev))
            if known is not None and known != _digest(profile):
                raise ReloadRejectedError("REVISION_CONTENT_CHANGED")
            # Any revision below the highest one already activated is a rollback, known or not.
            if rev < self.highest.get(pid, 0):
                raise ReloadRejectedError("REVISION_ROLLBACK")

    def stage(self, registry: ProfileRegistry) -> StagedHistory:
        """Compute the history after ``registry`` without changing this object. Raises
        REVISION_HISTORY_FULL when the new revisions would exceed the bound."""
        digests: dict[tuple[str, int], str] = {}
        highest: dict[str, int] = {}
        for profile in registry.profiles:
            pid = profile.profile_id
            digests[(pid, profile.revision)] = _digest(profile)
            highest[pid] = max(highest.get(pid, self.highest.get(pid, 0)), profile.revision)
        new_keys = sum(1 for key in digests if key not in self.digests)
        if len(self.digests) + new_keys > MAX_REVISION_HISTORY:
            raise ReloadRejectedError("REVISION_HISTORY_FULL")
        return StagedHistory(digests=digests, highest=highest)

    def commit(self, staged: StagedHistory) -> None:
        self.digests.update(staged.digests)
        self.highest.update(staged.highest)

    def record(self, registry: ProfileRegistry) -> None:
        self.commit(self.stage(registry))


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
                staged = self._history.stage(candidate)
            except ReloadRejectedError as exc:
                await self._record("profile.reload_rejected", {"reason": exc.code})
                return ReloadResult(False, exc.code)
            # --- synchronous activation: no await from here until the audit step ---
            approved = candidate.approved(self._devices)
            self._history.commit(staged)
            self._control.set_reliability_profiles(approved)
            sinks = list(self._sinks())
            pending = [(sink, sink.activate_profiles(candidate)) for sink in sinks]
            self.current = candidate
            summary = ReloadSummary(
                profiles=len(candidate.profiles),
                approved_capabilities=len(approved),
                downgraded_reports=sum(len(reports) for _, reports in pending),
            )
            audited = await self._record(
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
            code = "RELOADED" if audited else "RELOADED_UNAUDITED"
            return ReloadResult(True, code, summary)

    async def _record(self, action: str, detail: dict[str, object]) -> bool:
        """Write the audit event. A failure is logged and reported, never raised: it must not
        hide a rejection or undo an activation that already took effect."""
        logger.info("PROFILE_RELOAD %s %s", action, detail)
        if self._audit is None:
            return True
        try:
            await self._audit(action, detail)
        except Exception:
            logger.exception("PROFILE_RELOAD_AUDIT_FAILED action=%s", action)
            return False
        return True


class ReloadTrigger:
    """SIGHUP handler for the reloader. Signals are coalesced: one reload runs at a time, and any
    number of signals received meanwhile cost one follow-up run. Closing the trigger removes the
    handler, stops accepting signals, and drains the running reload. The reload is cancelled only
    after the drain timeout."""

    def __init__(self, loop: asyncio.AbstractEventLoop, reloader: ProfileReloader) -> None:
        self._loop = loop
        self._reloader = reloader
        self._task: asyncio.Task[None] | None = None
        self._again = False
        self._closed = False

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def request(self) -> None:
        if self._closed:
            return
        if self.running:
            self._again = True  # coalesced into the single follow-up run
            return
        self._task = self._loop.create_task(self._run())

    async def _run(self) -> None:
        while True:
            self._again = False
            try:
                await self._reloader.reload()
            except Exception:
                logger.exception("PROFILE_RELOAD_FAILED")
                return
            if not self._again or self._closed:
                return

    async def close(self, timeout_s: float = 5.0) -> None:
        self._closed = True
        remove_signal_trigger(self._loop)
        task = self._task
        if task is None or task.done():
            return
        done, _ = await asyncio.wait({task}, timeout=timeout_s)
        if not done:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


def install_signal_trigger(
    loop: asyncio.AbstractEventLoop,
    reloader: ProfileReloader,
) -> ReloadTrigger | None:
    """Reload on SIGHUP (POSIX only). Returns the trigger, or None where the platform has no such
    trigger or the loop cannot register it."""
    if sys.platform == "win32" or not hasattr(signal, "SIGHUP"):
        logger.info("PROFILE_RELOAD_TRIGGER unavailable on this platform")
        return None
    trigger = ReloadTrigger(loop, reloader)
    try:
        loop.add_signal_handler(signal.SIGHUP, trigger.request)
    except (ValueError, RuntimeError, NotImplementedError):
        # Signal handlers exist only on the main thread; an embedded loop (for example a test
        # client portal) runs without the trigger. The startup must not fail for that reason.
        logger.info("PROFILE_RELOAD_TRIGGER not installed on this loop")
        return None
    return trigger


def remove_signal_trigger(loop: asyncio.AbstractEventLoop) -> None:
    if sys.platform != "win32" and hasattr(signal, "SIGHUP"):
        with contextlib.suppress(ValueError, RuntimeError, NotImplementedError):
            loop.remove_signal_handler(signal.SIGHUP)
