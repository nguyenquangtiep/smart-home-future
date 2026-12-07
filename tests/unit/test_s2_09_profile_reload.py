"""S2-09 E: operator-controlled profile reload is all-or-nothing and never restores trust.

The candidate file is validated completely before anything changes. Changed content under an
unchanged profile revision is refused. Trust withdrawn by a reload is reported on the device view.
Synthetic test-scope profiles only; no pilot approval is created here.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable

import pytest
from ha_home import DEVICES, GW, all_devices, connection, home, members, profile, registry

from smarthome.control.execution import ControlService
from smarthome.gateway.ha.profiles import ProfileError, ProfileRegistry
from smarthome.gateway.ha.reload import ReloadSummary, apply_reload, check_candidate
from smarthome.gateway.ha.sink import HaMappingSink

LIGHT = DEVICES["light"]


class QuickGateway:
    name = "home_assistant"
    commands_enabled = True
    requires_correlation = True

    def subscribe(self, listener) -> None:
        return None

    def admission_block(self, device, kind):
        return None


def run(test: Callable[[], Awaitable[None]]) -> None:
    asyncio.run(asyncio.wait_for(test(), 10))


def write_file(tmp_path, *profiles) -> str:
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps({"profiles": [p.model_dump(mode="json") for p in profiles]}),
        encoding="utf-8",
    )
    return str(path)


def test_candidate_with_a_malformed_file_is_refused_and_nothing_changes(tmp_path) -> None:
    current = registry(profile(LIGHT))
    path = tmp_path / "profiles.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ProfileError, match="not valid JSON"):
        check_candidate(current, str(path), environment="test")
    assert current.approved(all_devices())  # the active registry is untouched


def test_candidate_with_an_invalid_field_names_only_the_location(tmp_path) -> None:
    current = registry(profile(LIGHT))
    raw = profile(LIGHT).model_dump(mode="json")
    raw["revision"] = "not-a-number"
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"profiles": [raw]}), encoding="utf-8")
    with pytest.raises(ProfileError) as info:
        check_candidate(current, str(path), environment="test")
    assert "invalid profile field" in str(info.value)
    assert "not-a-number" not in str(info.value)  # no file content in the error


def test_changed_content_under_an_unchanged_revision_is_refused(tmp_path) -> None:
    current = registry(profile(LIGHT, revision=1))
    changed = profile(LIGHT, revision=1, ha_version="2026.12.0")  # same id and revision
    path = write_file(tmp_path, changed)
    with pytest.raises(ProfileError, match="content changed without a new revision"):
        check_candidate(current, path, environment="test")


def test_a_new_revision_with_changed_content_is_accepted(tmp_path) -> None:
    current = registry(profile(LIGHT, revision=1))
    newer = profile(LIGHT, revision=2, ha_version="2026.12.0")
    candidate = check_candidate(current, write_file(tmp_path, newer), environment="test")
    assert isinstance(candidate, ProfileRegistry)
    assert candidate.profiles[0].revision == 2


def test_test_scope_profile_is_refused_in_production(tmp_path) -> None:
    current = ProfileRegistry.empty("production")
    path = write_file(tmp_path, profile(LIGHT))
    with pytest.raises(ProfileError, match="not allowed"):
        check_candidate(current, path, environment="production")


def test_reload_that_removes_a_profile_withdraws_trust_and_never_restores_it() -> None:
    async def body() -> None:
        devices = all_devices()
        control = ControlService(
            [home()],
            members(),
            devices,
            {GW: QuickGateway()},
            reliability_profiles=registry(profile(LIGHT)).approved(devices),
        )
        sink = HaMappingSink(connection(), devices, profiles=registry(profile(LIGHT)))
        assert control.reliability_profiles  # trusted before the reload

        summary = await apply_reload(
            ProfileRegistry.empty("test"), devices, control=control, sinks=[sink]
        )
        assert summary == ReloadSummary(profiles=0, approved_capabilities=0)
        assert control.reliability_profiles == {}  # trust withdrawn at the control
        assert sink.profiles.profiles == ()  # and at the mapping sink
        # A reload never adds trust back: an empty candidate stays empty.
        await apply_reload(ProfileRegistry.empty("test"), devices, control=control, sinks=[sink])
        assert control.reliability_profiles == {}

    run(body)
