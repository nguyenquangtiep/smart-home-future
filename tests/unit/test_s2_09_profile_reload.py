"""S2-09 E / F28: profile reload is one serialized, synchronously activated transaction.

Synthetic test-scope profiles only. No pilot approval is created. Trust is withdrawn by a reload and
is never restored by it.
"""

import asyncio
import json
import os
import signal
import sys
from collections.abc import Awaitable, Callable

import pytest
from ha_home import DEVICES, all_devices, connection, home, members, profile, registry

import smarthome.gateway.ha.reload as reload_module
from smarthome.control.execution import ControlService
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.evidence import EvidenceQuality
from smarthome.gateway.ha.profiles import ProfileRegistry
from smarthome.gateway.ha.reload import (
    ProfileReloader,
    ReloadTrigger,
    _digest,
    install_signal_trigger,
)
from smarthome.gateway.ha.sink import HaMappingSink

LIGHT = DEVICES["light"]
GW_ID = connection().id


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 10))


class QuickGateway:
    name = "home_assistant"
    commands_enabled = True
    requires_correlation = True

    def subscribe(self, listener) -> None:
        return None

    def admission_block(self, device, kind):
        return None


class Audit:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict]] = []

    async def __call__(self, action: str, detail: dict) -> None:
        self.events.append((action, detail))


def write(tmp_path, *profiles, name: str = "profiles.json") -> str:
    path = tmp_path / name
    path.write_text(
        json.dumps({"profiles": [p.model_dump(mode="json") for p in profiles]}), encoding="utf-8"
    )
    return str(path)


def build(tmp_path, initial: ProfileRegistry, *, sinks=None, environment="test"):
    devices = all_devices()
    control = ControlService(
        [home()],
        members(),
        devices,
        {GW_ID: QuickGateway()},
        reliability_profiles=initial.approved(devices),
    )
    sink = HaMappingSink(connection(), devices, profiles=initial)
    audit = Audit()
    reloader = ProfileReloader(
        path=tmp_path / "profiles.json",
        environment=environment,
        initial=initial,
        control=control,
        devices=devices,
        sinks=lambda: sinks if sinks is not None else [sink],
        audit=audit,
    )
    return reloader, control, sink, audit


def test_invalid_file_is_refused_and_nothing_changes(tmp_path) -> None:
    async def body() -> None:
        initial = registry(profile(LIGHT))
        reloader, control, sink, audit = build(tmp_path, initial)
        (tmp_path / "profiles.json").write_text("{secret-looking-content", encoding="utf-8")
        result = await reloader.reload()
        assert (result.activated, result.code) == (False, "CANDIDATE_INVALID")
        assert control.reliability_profiles  # unchanged
        assert sink.profiles is initial
        assert audit.events == [("profile.reload_rejected", {"reason": "CANDIDATE_INVALID"})]
        assert "secret" not in json.dumps(audit.events)  # no file content in the audit trail

    run(body)


def test_changed_content_under_the_same_revision_is_refused(tmp_path) -> None:
    async def body() -> None:
        reloader, control, _sink, _audit = build(tmp_path, registry(profile(LIGHT, revision=1)))
        write(tmp_path, profile(LIGHT, revision=1, ha_version="2026.12.0"))
        result = await reloader.reload()
        assert result.code == "REVISION_CONTENT_CHANGED"
        assert control.reliability_profiles

    run(body)


def test_revision_rollback_is_refused(tmp_path) -> None:
    async def body() -> None:
        reloader, _control, _sink, _audit = build(tmp_path, registry(profile(LIGHT, revision=2)))
        write(tmp_path, profile(LIGHT, revision=1))
        assert (await reloader.reload()).code == "REVISION_ROLLBACK"

    run(body)


def test_removal_then_reintroduction_with_changed_content_is_refused(tmp_path) -> None:
    async def body() -> None:
        reloader, control, _sink, _audit = build(tmp_path, registry(profile(LIGHT, revision=1)))
        write(tmp_path)  # removed
        assert (await reloader.reload()).activated
        assert control.reliability_profiles == {}
        # The old revision must not come back under different content: that would reuse the
        # identity "p-light#1" for a different qualification.
        write(tmp_path, profile(LIGHT, revision=1, ha_version="2026.12.0"))
        assert (await reloader.reload()).code == "REVISION_CONTENT_CHANGED"
        assert control.reliability_profiles == {}

    run(body)


def test_removal_and_identical_reintroduction_invalidates_but_does_not_restore_trust(
    tmp_path,
) -> None:
    async def body() -> None:
        reloader, control, _sink, _audit = build(tmp_path, registry(profile(LIGHT, revision=1)))
        write(tmp_path)
        await reloader.reload()
        write(tmp_path, profile(LIGHT, revision=1))  # identical content comes back
        result = await reloader.reload()
        assert result.activated
        assert control.reliability_profiles  # the identity is approved again
        # Trust is not restored by the reload: the capability needs new qualified evidence.
        assert control.state.quality[(LIGHT.id, K.ON_OFF)] is EvidenceQuality.UNTRUSTED

    run(body)


def test_concurrent_reloads_are_serialized(tmp_path) -> None:
    async def body() -> None:
        gate = asyncio.Event()
        order: list[str] = []
        initial = registry(profile(LIGHT, revision=1))
        reloader, control, sink, _audit = build(tmp_path, initial)

        class SlowSink:
            def activate_profiles(self, registry_):
                order.append(
                    f"activate:{registry_.profiles[0].revision if registry_.profiles else 0}"
                )
                return sink.activate_profiles(registry_)

            async def publish(self, reports):
                order.append("publish-start")
                await gate.wait()
                await sink.publish(reports)
                order.append("publish-end")

        reloader._sinks = lambda: [SlowSink()]
        write(tmp_path, profile(LIGHT, revision=2))
        first = asyncio.ensure_future(reloader.reload())
        await asyncio.sleep(0.01)  # first is parked in publish
        write(tmp_path, profile(LIGHT, revision=3))
        second = asyncio.ensure_future(reloader.reload())
        await asyncio.sleep(0.01)
        assert order == ["activate:2", "publish-start"]  # second has not started
        gate.set()
        assert (await first).activated and (await second).activated
        assert order == [
            "activate:2",
            "publish-start",
            "publish-end",
            "activate:3",
            "publish-start",
            "publish-end",
        ]

    run(body)


def test_cancellation_during_publish_keeps_withdrawn_trust(tmp_path) -> None:
    async def body() -> None:
        gate = asyncio.Event()
        reloader, control, sink, _audit = build(tmp_path, registry(profile(LIGHT, revision=1)))

        class BlockingPublish:
            def activate_profiles(self, registry_):
                return sink.activate_profiles(registry_)

            async def publish(self, reports):
                await gate.wait()

        reloader._sinks = lambda: [BlockingPublish()]
        write(tmp_path)  # remove the only profile
        task = asyncio.ensure_future(reloader.reload())
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert control.reliability_profiles == {}  # activation completed before the cancel
        assert sink.profiles.profiles == ()
        assert reloader.current.profiles == ()

    run(body)


def test_queued_changes_of_an_older_generation_are_counted_not_judged(tmp_path) -> None:
    async def body() -> None:
        reloader, _control, sink, _audit = build(tmp_path, registry(profile(LIGHT, revision=1)))
        before = sink.registry_generation
        write(tmp_path, profile(LIGHT, revision=2))
        await reloader.reload()
        assert sink.registry_generation == before + 1

    run(body)


def test_production_environment_refuses_test_scope_profiles(tmp_path) -> None:
    async def body() -> None:
        reloader, control, _sink, _audit = build(
            tmp_path, ProfileRegistry.empty("production"), environment="production"
        )
        write(tmp_path, profile(LIGHT))
        assert (await reloader.reload()).code == "CANDIDATE_INVALID"
        assert control.reliability_profiles == {}

    run(body)


def test_audit_details_contain_only_fixed_codes_and_counts(tmp_path) -> None:
    async def body() -> None:
        reloader, _control, _sink, audit = build(tmp_path, registry(profile(LIGHT, revision=1)))
        write(tmp_path, profile(LIGHT, revision=2))
        await reloader.reload()
        serialized = json.dumps(audit.events)
        assert "p-light" not in serialized  # no profile identifier
        assert "fingerprint" not in serialized
        assert audit.events[-1][0] == "profile.reloaded"
        assert set(audit.events[-1][1]) == {"profiles", "approved_capabilities", "downgrades"}

    run(body)


def test_windows_has_no_production_signal_trigger(monkeypatch) -> None:
    async def body() -> None:
        monkeypatch.setattr(sys, "platform", "win32")
        loop = asyncio.get_running_loop()
        assert install_signal_trigger(loop, reloader=None) is None  # type: ignore[arg-type]

    run(body)


@pytest.mark.skipif(sys.platform == "win32", reason="SIGHUP trigger exists on POSIX only")
def test_posix_sighup_reloads_the_configured_file_only(tmp_path) -> None:
    async def body() -> None:
        reloader, control, _sink, _audit = build(tmp_path, registry(profile(LIGHT, revision=1)))
        write(tmp_path)  # the configured file now removes the profile
        loop = asyncio.get_running_loop()
        assert install_signal_trigger(loop, reloader)
        try:
            os.kill(os.getpid(), signal.SIGHUP)
            for _ in range(200):
                if reloader.current.profiles == ():
                    break
                await asyncio.sleep(0.01)
            assert reloader.current.profiles == ()
            assert control.reliability_profiles == {}
        finally:
            loop.remove_signal_handler(signal.SIGHUP)

    run(body)


def test_trigger_is_not_installed_from_a_non_main_thread_loop(tmp_path) -> None:
    """The app's lifespan may run on a portal thread (test clients). Registration must then be
    skipped, with startup unaffected, and never raise."""
    import threading

    result: dict[str, object] = {}

    def embedded() -> None:
        async def body() -> None:
            reloader, *_ = build(tmp_path, registry(profile(LIGHT)))
            loop = asyncio.get_running_loop()
            result["installed"] = install_signal_trigger(loop, reloader)

        asyncio.run(body())

    thread = threading.Thread(target=embedded)
    thread.start()
    thread.join(5)
    # Signal handlers need the main thread on every platform: registration must not raise, and a
    # loop on another thread gets no trigger.
    assert result.get("installed") is None


# ---- S2-09 F28 completion: rollback, digest, capacity, audit failure, signal lifecycle ---------


def test_known_older_revision_with_identical_content_cannot_be_rolled_back(tmp_path) -> None:
    """Revision 1 was activated, then revision 2. Writing revision 1 again with identical content
    is still a rollback, and it is refused. The older revision never restores the earlier state."""

    async def body() -> None:
        rev1 = profile(LIGHT, revision=1)
        reloader, _control, sink, _audit = build(tmp_path, registry(rev1))
        write(tmp_path, profile(LIGHT, revision=2))
        assert (await reloader.reload()).code == "RELOADED"
        write(tmp_path, rev1)
        result = await reloader.reload()
        assert (result.activated, result.code) == (False, "REVISION_ROLLBACK")
        assert reloader.current.profiles[0].revision == 2
        assert sink.profiles is reloader.current

    run(body)


def test_digest_is_independent_of_the_serialized_order_of_capabilities() -> None:
    """Capabilities form a set. Their serialized order must not change the digest, or identical
    content would be reported as a changed revision."""

    class Dumped:
        def __init__(self, capabilities: list[str]) -> None:
            self.capabilities = capabilities

        def model_dump(self, mode: str) -> dict[str, object]:
            return {"profile_id": "p-light", "revision": 1, "capabilities": list(self.capabilities)}

    assert _digest(Dumped(["on_off", "brightness"])) == _digest(Dumped(["brightness", "on_off"]))
    assert _digest(Dumped(["on_off"])) != _digest(Dumped(["brightness"]))


def test_history_capacity_is_checked_before_activation_and_the_registry_stays_intact(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(reload_module, "MAX_REVISION_HISTORY", 1)

    async def body() -> None:
        initial = registry(profile(LIGHT, revision=1))  # the history is already at its bound
        reloader, control, sink, audit = build(tmp_path, initial)
        before = dict(control.reliability_profiles)
        write(tmp_path, profile(LIGHT, revision=2))  # a new revision would exceed the bound
        result = await reloader.reload()
        assert (result.activated, result.code) == (False, "REVISION_HISTORY_FULL")
        assert sink.profiles is initial and reloader.current is initial
        assert dict(control.reliability_profiles) == before  # no trust was withdrawn either
        assert audit.events[-1] == ("profile.reload_rejected", {"reason": "REVISION_HISTORY_FULL"})

    run(body)


class FailingAudit(Audit):
    """An audit store that fails for the given actions only."""

    def __init__(self, failing: set[str]) -> None:
        super().__init__()
        self.failing = failing

    async def __call__(self, action: str, detail: dict) -> None:
        if action in self.failing:
            raise OSError("audit store unavailable")
        await super().__call__(action, detail)


def test_audit_failure_after_activation_keeps_the_activation_and_reports_it(tmp_path) -> None:
    async def body() -> None:
        initial = registry(profile(LIGHT, revision=1))
        reloader, _control, sink, _audit = build(tmp_path, initial)
        reloader._audit = FailingAudit({"profile.reloaded"})  # the activation already took effect
        write(tmp_path, profile(LIGHT, revision=2))
        result = await reloader.reload()
        assert (result.activated, result.code) == (True, "RELOADED_UNAUDITED")
        assert reloader.current.profiles[0].revision == 2 and sink.profiles is reloader.current

    run(body)


def test_audit_failure_during_a_rejection_still_returns_the_rejection(tmp_path) -> None:
    async def body() -> None:
        initial = registry(profile(LIGHT, revision=1))
        reloader, _control, sink, _audit = build(tmp_path, initial)
        reloader._audit = FailingAudit({"profile.reload_rejected"})
        (tmp_path / "profiles.json").write_text("{not json", encoding="utf-8")
        result = await reloader.reload()
        assert (result.activated, result.code) == (False, "CANDIDATE_INVALID")
        assert sink.profiles is initial

    run(body)


class BlockingReloader:
    """A reload that runs until its gate opens; counts its runs."""

    def __init__(self) -> None:
        self.calls = 0
        self.gate = asyncio.Event()

    async def reload(self) -> None:
        self.calls += 1
        await self.gate.wait()


def test_signals_before_a_run_starts_are_covered_by_that_single_run() -> None:
    async def body() -> None:
        fake = BlockingReloader()
        trigger = ReloadTrigger(asyncio.get_running_loop(), fake)  # type: ignore[arg-type]
        for _ in range(50):
            trigger.request()  # the run has not started yet: it will see the latest file
        fake.gate.set()
        await asyncio.sleep(0.05)
        assert fake.calls == 1 and not trigger.running

    run(body)


def test_signals_during_a_run_are_coalesced_into_one_follow_up_reload() -> None:
    async def body() -> None:
        fake = BlockingReloader()
        trigger = ReloadTrigger(asyncio.get_running_loop(), fake)  # type: ignore[arg-type]
        trigger.request()
        await asyncio.sleep(0)
        assert trigger.running and fake.calls == 1
        for _ in range(50):
            trigger.request()  # arrive while the first run is still in progress
        fake.gate.set()
        await asyncio.sleep(0.05)
        assert fake.calls == 2  # one follow-up covers all fifty signals
        assert not trigger.running

    run(body)


def test_closing_the_trigger_drains_a_finishing_reload_and_cancels_a_stuck_one() -> None:
    async def body() -> None:
        loop = asyncio.get_running_loop()
        drained = BlockingReloader()
        trigger = ReloadTrigger(loop, drained)  # type: ignore[arg-type]
        trigger.request()
        await asyncio.sleep(0)
        closing = asyncio.ensure_future(trigger.close(timeout_s=2.0))
        await asyncio.sleep(0.01)
        assert not closing.done()  # waiting for the reload to finish
        drained.gate.set()
        await closing
        assert drained.calls == 1 and not trigger.running
        trigger.request()  # a closed trigger ignores new signals
        await asyncio.sleep(0.01)
        assert drained.calls == 1

        stuck = BlockingReloader()  # its gate never opens
        stuck_trigger = ReloadTrigger(loop, stuck)  # type: ignore[arg-type]
        stuck_trigger.request()
        await asyncio.sleep(0)
        await stuck_trigger.close(timeout_s=0.05)
        assert not stuck_trigger.running  # cancelled after the drain timeout

    run(body)


def test_failed_operator_audit_write_is_reported_as_unaudited(tmp_path) -> None:
    """The production audit callback must propagate a failed write. Before this fix it discarded
    the boolean, so a reload whose audit write failed was reported as RELOADED."""
    from types import SimpleNamespace

    from smarthome.bootstrap import build_profile_reloader

    class FailingControl:
        def set_reliability_profiles(self, approved) -> int:
            return 0

        async def record_operator_event(self, home_ids, action, detail) -> bool:
            return False

    async def body() -> None:
        settings = SimpleNamespace(environment="test", ha_profiles_file=write(tmp_path))
        supervisor = SimpleNamespace(instances={}, context=SimpleNamespace())
        configs = [SimpleNamespace(home=SimpleNamespace(id="home-a"), devices=[])]
        reloader = build_profile_reloader(settings, supervisor, FailingControl(), configs)
        assert reloader is not None
        result = await reloader.reload()
        assert result.code == "RELOADED_UNAUDITED"

    run(body)
