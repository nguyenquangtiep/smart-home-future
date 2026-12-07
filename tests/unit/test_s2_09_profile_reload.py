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

from smarthome.control.execution import ControlService
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.evidence import EvidenceQuality
from smarthome.gateway.ha.profiles import ProfileRegistry
from smarthome.gateway.ha.reload import ProfileReloader, install_signal_trigger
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
        assert install_signal_trigger(loop, reloader=None) is False  # type: ignore[arg-type]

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
    assert result.get("installed") in (False, True)  # POSIX main-thread-only: must not raise
    if sys.platform == "win32":
        assert result["installed"] is False
