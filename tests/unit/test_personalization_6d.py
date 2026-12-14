"""Explicit personal preferences (ADR 0017, Phase 6D): rules, storage, arbitration and revalidation.

Expectations are taken from ADR 0017, not from the current code. Model-path behaviour is not tested
here: preferences never reach the model (D10), which is itself asserted.
"""

import asyncio
import json
import math
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_intent_router import ORIGIN, _settings

from smarthome.agent.context import ConversationContext
from smarthome.agent.planner import snapshot
from smarthome.agent.router import route
from smarthome.control.plans import PlanStep, plan_digest
from smarthome.control.policy import Actor
from smarthome.control.preferences import (
    COMFORT_KEY,
    VOCABULARY,
    AppliedPreference,
    Preference,
    PreferenceError,
    PreferenceStatus,
    checked_value,
    is_stale,
    spec_for,
)
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.persistence.preference_store import MemoryPreferenceStore

NOW = datetime(2026, 12, 13, 9, 0, tzinfo=UTC)
OWNER = {"x-dev-user": "user-owner", "Origin": ORIGIN}
MEMBER = {"x-dev-user": "user-member", "Origin": ORIGIN}
PLANS = f"/api/v1/homes/{HOME_ID}/plans"
PREFS = f"/api/v1/homes/{HOME_ID}/preferences"
MEMBERS = f"/api/v1/homes/{HOME_ID}/members"


def _run(coro: Any) -> Any:
    return asyncio.run(coro)


def _pref(**overrides: Any) -> Preference:
    values: dict[str, Any] = {
        "id": "p" * 32,
        "home_id": HOME_ID,
        "subject_user_id": "user-owner",
        "key": COMFORT_KEY,
        "value": 22.5,
        "version": 1,
        "status": PreferenceStatus.ACTIVE,
        "created_at": NOW,
        "updated_at": NOW,
        "last_renewed_at": NOW,
        "expires_at": NOW + timedelta(days=365),
        "deleted_at": None,
    }
    values.update(overrides)
    return Preference(**values)


def _applied(row: Preference) -> AppliedPreference:
    return AppliedPreference(
        preference_id=row.id, key=row.key, value=row.value or 0.0, version=row.version, set_at=NOW
    )


# ---- vocabulary and value rules ---------------------------------------------------------------


def test_the_comfort_key_is_the_only_stored_key_and_is_bounded() -> None:
    assert set(VOCABULARY) == {COMFORT_KEY}
    assert checked_value(COMFORT_KEY, 22.5) == 22.5
    assert checked_value(COMFORT_KEY, 16) == 16.0
    assert checked_value(COMFORT_KEY, 30) == 30.0


@pytest.mark.parametrize(
    ("value", "code"),
    [
        (True, "PREFERENCE_VALUE_INVALID"),
        ("22", "PREFERENCE_VALUE_INVALID"),
        (math.nan, "PREFERENCE_VALUE_INVALID"),
        (math.inf, "PREFERENCE_VALUE_INVALID"),
        (15.5, "PREFERENCE_VALUE_OUT_OF_RANGE"),
        (30.5, "PREFERENCE_VALUE_OUT_OF_RANGE"),
        (22.3, "PREFERENCE_VALUE_OFF_STEP"),
    ],
)
def test_a_value_outside_the_device_range_or_grid_is_refused(value: Any, code: str) -> None:
    with pytest.raises(PreferenceError) as refused:
        checked_value(COMFORT_KEY, value)
    assert refused.value.code == code


def test_unknown_and_lock_keys_are_refused() -> None:
    with pytest.raises(PreferenceError) as unknown:
        spec_for("climate.free_text")
    assert unknown.value.code == "PREFERENCE_KEY_UNKNOWN"
    # Locks and doors never personalise (ADR 0017, D3), even under a made-up key.
    with pytest.raises(PreferenceError) as forbidden:
        spec_for("lock.front_door_temperature")
    assert forbidden.value.code == "PREFERENCE_KEY_FORBIDDEN"


def test_the_comfort_preference_targets_the_air_conditioner_capability() -> None:
    spec = VOCABULARY[COMFORT_KEY]
    assert spec.capability is CapabilityKind.TARGET_TEMPERATURE


# ---- expiry and staleness ---------------------------------------------------------------------


def test_an_active_unexpired_preference_is_usable_and_an_expired_one_is_not() -> None:
    row = _pref()
    assert row.effective_status(NOW) is PreferenceStatus.ACTIVE
    assert row.usable(NOW)
    expired_at = NOW + timedelta(days=365)
    assert row.effective_status(expired_at) is PreferenceStatus.EXPIRED
    assert not row.usable(expired_at)


def test_a_disabled_preference_is_not_usable() -> None:
    assert not _pref(status=PreferenceStatus.DISABLED, value=22.5).usable(NOW)


@pytest.mark.parametrize(
    "change",
    [
        {"status": PreferenceStatus.DISABLED},
        {"value": 23.0, "version": 2},
        {"version": 2},
        {"status": PreferenceStatus.DELETED, "value": None, "deleted_at": NOW},
    ],
)
def test_a_changed_preference_makes_a_recorded_use_stale(change: dict[str, Any]) -> None:
    original = _pref()
    applied = _applied(original)
    assert not is_stale(applied, original, NOW)
    assert is_stale(applied, original.model_copy(update=change), NOW)


def test_a_removed_or_expired_preference_makes_a_recorded_use_stale() -> None:
    original = _pref()
    applied = _applied(original)
    assert is_stale(applied, None, NOW)
    assert is_stale(applied, original, original.expires_at)


# ---- storage: retention, versioning, isolation ------------------------------------------------


def test_saving_twice_increments_the_version_and_keeps_one_row() -> None:
    async def scenario() -> tuple[int, int, float | None]:
        store = MemoryPreferenceStore()
        first = await store.save_explicit(HOME_ID, "user-owner", COMFORT_KEY, 22.0, NOW, 365)
        second = await store.save_explicit(HOME_ID, "user-owner", COMFORT_KEY, 23.0, NOW, 365)
        assert first.id == second.id
        rows = await store.list_for(HOME_ID, "user-owner")
        return second.version, len(rows), rows[0].value

    assert _run(scenario()) == (2, 1, 23.0)


def test_reading_never_renews_retention() -> None:
    async def scenario() -> datetime:
        store = MemoryPreferenceStore()
        await store.save_explicit(HOME_ID, "user-owner", COMFORT_KEY, 22.0, NOW, 365)
        await store.list_for(HOME_ID, "user-owner")
        await store.get(HOME_ID, "user-owner", COMFORT_KEY)
        row = await store.get(HOME_ID, "user-owner", COMFORT_KEY)
        assert row is not None
        return row.expires_at

    assert _run(scenario()) == NOW + timedelta(days=365)


def test_disabling_does_not_renew_but_enabling_does() -> None:
    async def scenario() -> tuple[datetime, datetime]:
        store = MemoryPreferenceStore()
        await store.save_explicit(HOME_ID, "user-owner", COMFORT_KEY, 22.0, NOW, 365)
        later = NOW + timedelta(days=100)
        disabled = await store.set_active(HOME_ID, "user-owner", COMFORT_KEY, False, later, 365)
        assert disabled is not None
        after_disable = disabled.expires_at
        enabled = await store.set_active(HOME_ID, "user-owner", COMFORT_KEY, True, later, 365)
        assert enabled is not None
        return after_disable, enabled.expires_at

    after_disable, after_enable = _run(scenario())
    assert after_disable == NOW + timedelta(days=365)
    assert after_enable == NOW + timedelta(days=100 + 365)


def test_deleting_erases_the_value_and_keeps_only_the_marker() -> None:
    async def scenario() -> Preference | None:
        store = MemoryPreferenceStore()
        await store.save_explicit(HOME_ID, "user-owner", COMFORT_KEY, 22.0, NOW, 365)
        return await store.delete(HOME_ID, "user-owner", COMFORT_KEY, NOW)

    row = _run(scenario())
    assert row is not None
    assert row.status is PreferenceStatus.DELETED
    assert row.value is None
    assert row.deleted_at == NOW


def test_removing_a_member_deletes_only_that_members_preferences_in_that_home() -> None:
    async def scenario() -> tuple[int, Preference | None, Preference | None, list[Preference]]:
        store = MemoryPreferenceStore()
        await store.save_explicit(HOME_ID, "user-member", COMFORT_KEY, 24.0, NOW, 365)
        await store.save_explicit(HOME_ID, "user-owner", COMFORT_KEY, 22.0, NOW, 365)
        await store.save_explicit("home-other", "user-member", COMFORT_KEY, 21.0, NOW, 365)
        count = await store.delete_in_home(HOME_ID, "user-member", NOW)
        member = await store.get(HOME_ID, "user-member", COMFORT_KEY)
        owner = await store.get(HOME_ID, "user-owner", COMFORT_KEY)
        other = await store.list_for("home-other", "user-member")
        return count, member, owner, other

    count, member, owner, other = _run(scenario())
    assert count == 1
    assert member is not None and member.status is PreferenceStatus.DELETED
    assert owner is not None and owner.value == 22.0
    assert [row.value for row in other] == [21.0]


def test_rejoining_does_not_restore_a_deleted_preference() -> None:
    async def scenario() -> list[Preference]:
        store = MemoryPreferenceStore()
        await store.save_explicit(HOME_ID, "user-member", COMFORT_KEY, 24.0, NOW, 365)
        await store.delete_in_home(HOME_ID, "user-member", NOW)
        return await store.list_for(HOME_ID, "user-member")

    assert _run(scenario()) == []


def test_the_purge_erases_only_lapsed_values() -> None:
    async def scenario() -> tuple[int, Preference | None, Preference | None]:
        store = MemoryPreferenceStore()
        await store.save_explicit(HOME_ID, "user-member", COMFORT_KEY, 24.0, NOW, 1)
        await store.save_explicit(HOME_ID, "user-owner", COMFORT_KEY, 22.0, NOW, 365)
        erased = await store.purge_expired(NOW + timedelta(days=2))
        return (
            erased,
            await store.get(HOME_ID, "user-member", COMFORT_KEY),
            await store.get(HOME_ID, "user-owner", COMFORT_KEY),
        )

    erased, lapsed, kept = _run(scenario())
    assert erased == 1
    assert lapsed is not None and lapsed.value is None
    assert kept is not None and kept.value == 22.0


# ---- arbitration: request > preference > default ----------------------------------------------

_ACTOR = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)


def _comfort_setpoints(decision: Any) -> list[float]:
    return [
        float(step.value)
        for step in (decision.proposal.steps if decision.proposal else [])
        if step.capability is CapabilityKind.TARGET_TEMPERATURE
    ]


def _cool_goal(client: TestClient) -> tuple[Any, ConversationContext]:
    snap = snapshot(_ACTOR, client.app.state.control)
    return snap, ConversationContext(intent="goal", goal="cool")


@pytest.fixture
def client() -> Any:
    with TestClient(create_app_for_tests(personalization=True), base_url=ORIGIN) as c:
        yield c


def create_app_for_tests(*, personalization: bool) -> Any:
    from smarthome.api.main import create_app

    return create_app(_settings(ai_personalization_enabled=personalization))


def test_the_configured_retention_period_sets_the_stored_expiry() -> None:
    # Retention is configurable (ADR 0017, D11): a non-default value must reach the saved row.
    from smarthome.api.main import create_app

    app = create_app(
        _settings(ai_personalization_enabled=True, ai_personalization_retention_days=30)
    )
    with TestClient(app, base_url=ORIGIN) as client:
        resp = client.put(
            f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER
        )
        assert resp.status_code == 200, resp.text
        row = client.portal.call(
            client.app.state.preferences.get, HOME_ID, "user-owner", COMFORT_KEY
        )
    assert row is not None and row.expires_at is not None
    assert row.expires_at - row.updated_at == timedelta(days=30)


def test_without_a_preference_the_system_default_setpoint_is_used(client: TestClient) -> None:
    snap, context = _cool_goal(client)
    decision = route("Thêm điều hòa phòng ngủ.", context, snap)
    setpoints = _comfort_setpoints(decision)
    assert setpoints, "the cool goal must propose at least one setpoint"
    assert set(setpoints) == {26.0}
    assert decision.applied_preferences == []


def test_a_stored_preference_fills_the_open_setpoint_and_is_recorded(client: TestClient) -> None:
    snap, context = _cool_goal(client)
    preference = _applied(_pref(value=22.5))
    decision = route("Thêm điều hòa phòng ngủ.", context, snap, preference)
    assert set(_comfort_setpoints(decision)) == {22.5}
    assert decision.applied_preferences == [preference]
    assert any("22.5" in line for line in decision.details)


def test_a_temperature_named_in_the_request_overrides_the_preference(client: TestClient) -> None:
    snap, context = _cool_goal(client)
    preference = _applied(_pref(value=22.5))
    decision = route("Thêm điều hòa phòng ngủ 24 độ.", context, snap, preference)
    assert set(_comfort_setpoints(decision)) == {24.0}
    assert decision.applied_preferences == []


def test_a_temperature_from_the_conversation_context_overrides_the_preference(
    client: TestClient,
) -> None:
    # ADR 0017, D5: a temperature the previous turn already grounded outranks a stored preference.
    from smarthome.agent.context import Refinements

    snap, _ = _cool_goal(client)
    context = ConversationContext(
        intent="goal", goal="cool", refinements=Refinements(temperature=25.0)
    )
    decision = route("Thêm điều hòa phòng ngủ.", context, snap, _applied(_pref(value=22.5)))
    assert set(_comfort_setpoints(decision)) == {25.0}
    assert decision.applied_preferences == []


# ---- digest: provenance is approved, and absent provenance keeps old digests valid -----------


def test_the_digest_covers_applied_preferences_only_when_present() -> None:
    steps = [
        PlanStep(
            device_id="dev-ac",
            device_name="Điều hòa",
            capability=CapabilityKind("target_temperature"),
            value=22.5,
        )
    ]
    when = datetime(2027, 1, 1, tzinfo=UTC)
    plain = plan_digest("p", "h", "u", when, steps)
    assert plan_digest("p", "h", "u", when, steps, None, []) == plain
    applied = [
        AppliedPreference(
            preference_id="x" * 32, key=COMFORT_KEY, value=22.5, version=1, set_at=NOW
        )
    ]
    with_pref = plan_digest("p", "h", "u", when, steps, None, applied)
    assert with_pref != plain
    newer = [applied[0].model_copy(update={"version": 2})]
    assert plan_digest("p", "h", "u", when, steps, None, newer) != with_pref


# ---- plan revalidation through the real plan service ------------------------------------------


def _register_with_preference(client: TestClient) -> Any:
    plans = client.app.state.plans
    prefs = client.app.state.preferences
    actor = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
    row = client.portal.call(
        prefs.save_explicit, HOME_ID, "user-owner", COMFORT_KEY, 22.5, NOW, 365
    )
    steps = [
        PlanStep(
            device_id="dev-bedroom-ac",
            device_name="Điều hòa",
            capability=CapabilityKind("target_temperature"),
            value=22.5,
        )
    ]
    applied = [_applied(row)]
    plan = client.portal.call(plans.register, actor, "c" * 32, steps, [], applied)
    return plan


def test_a_plan_records_the_preference_it_used(client: TestClient) -> None:
    plan = _register_with_preference(client)
    assert [a.key for a in plan.applied_preferences] == [COMFORT_KEY]
    assert plan.applied_preferences[0].version == 1


def test_a_stale_preference_blocks_approval_and_the_plan_stays_pending(client: TestClient) -> None:
    plan = _register_with_preference(client)
    prefs = client.app.state.preferences
    client.portal.call(prefs.set_active, HOME_ID, "user-owner", COMFORT_KEY, False, NOW, 365)
    owner = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
    with pytest.raises(Exception) as refused:
        client.portal.call(client.app.state.plans.approve, owner, plan.id, plan.digest)
    assert getattr(refused.value, "code", None) == "PREFERENCE_CHANGED"
    stored = client.get(f"{PLANS}/{plan.id}", headers=OWNER).json()
    assert stored["status"] == "pending_approval"


def test_a_changed_value_blocks_execution_before_any_command(client: TestClient) -> None:
    plan = _register_with_preference(client)
    owner = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
    approved = client.portal.call(client.app.state.plans.approve, owner, plan.id, plan.digest)
    assert approved.status.value == "approved"
    prefs = client.app.state.preferences
    client.portal.call(prefs.save_explicit, HOME_ID, "user-owner", COMFORT_KEY, 23.0, NOW, 365)
    result = client.portal.call(client.app.state.plans.execute, owner, plan.id)
    assert result.status.value == "blocked"
    assert result.blocked_reason == "PREFERENCE_CHANGED"
    assert all(step.status.value == "not_run" for step in result.results)


def test_approval_renews_retention_of_the_preference_used(client: TestClient) -> None:
    plan = _register_with_preference(client)
    owner = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
    client.portal.call(client.app.state.plans.approve, owner, plan.id, plan.digest)
    prefs = client.app.state.preferences
    row = client.portal.call(prefs.get, HOME_ID, "user-owner", COMFORT_KEY)
    assert row is not None
    assert row.last_renewed_at >= NOW


# ---- HTTP: switch, confirmation, ownership and deletion ---------------------------------------


def test_personalisation_is_off_by_default_and_refuses_new_values() -> None:
    with TestClient(create_app_for_tests(personalization=False), base_url=ORIGIN) as c:
        resp = c.put(
            f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER
        )
        assert resp.status_code == 404
        assert resp.json()["detail"]["code"] == "PERSONALIZATION_DISABLED"
        # Reading and deleting still work so the person can always see and remove their data.
        listing = c.get(PREFS, headers=OWNER)
        assert listing.status_code == 200
        assert all(item["status"] == "unset" for item in listing.json())
        gone = c.delete(f"{PREFS}/{COMFORT_KEY}", headers=OWNER)
        assert gone.status_code == 200


def test_a_value_is_stored_only_after_explicit_confirmation(client: TestClient) -> None:
    refused = client.put(
        f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": False}, headers=OWNER
    )
    assert refused.status_code == 422
    assert refused.json()["detail"]["code"] == "PREFERENCE_CONFIRMATION_REQUIRED"
    listing = client.get(PREFS, headers=OWNER).json()
    assert listing[0]["status"] == "unset"

    saved = client.put(
        f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER
    )
    assert saved.status_code == 200
    assert saved.json()["value"] == 22.5 and saved.json()["version"] == 1


def test_an_out_of_range_value_is_refused_even_when_confirmed(client: TestClient) -> None:
    resp = client.put(
        f"{PREFS}/{COMFORT_KEY}", json={"value": 12, "confirmed": True}, headers=OWNER
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "PREFERENCE_VALUE_OUT_OF_RANGE"


def test_a_member_sees_only_their_own_preference(client: TestClient) -> None:
    client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 24.0, "confirmed": True}, headers=MEMBER)
    owner_view = client.get(PREFS, headers=OWNER).json()
    member_view = client.get(PREFS, headers=MEMBER).json()
    assert owner_view[0]["status"] == "unset"
    assert member_view[0]["value"] == 24.0


def test_deleting_removes_the_value_and_reading_does_not_restore_it(client: TestClient) -> None:
    client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER)
    deleted = client.delete(f"{PREFS}/{COMFORT_KEY}", headers=OWNER)
    assert deleted.status_code == 200 and deleted.json()["status"] == "unset"
    assert client.get(PREFS, headers=OWNER).json()[0]["status"] == "unset"


def test_disable_then_enable_round_trips_without_erasing_the_value(client: TestClient) -> None:
    client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER)
    off = client.post(f"{PREFS}/{COMFORT_KEY}/disable", headers=OWNER)
    assert off.status_code == 200 and off.json()["status"] == "disabled"
    on = client.post(f"{PREFS}/{COMFORT_KEY}/enable", headers=OWNER)
    assert on.status_code == 200 and on.json()["status"] == "active"
    assert on.json()["value"] == 22.5


@pytest.fixture
def pg_client(pg_dsn: str) -> Iterator[TestClient]:
    """The personalisation app of ``client``, on a fresh migrated PostgreSQL database.

    Member removal and the stored preference run on PostgreSQL here. The synthetic demo home and
    its three demo members are seeded first. Without PostgreSQL, ``pg_dsn`` skips this test; with
    SMARTHOME_REQUIRE_POSTGRES=1 it fails instead.
    """
    from smarthome.api.main import create_app
    from smarthome.persistence.seed import seed_demo

    settings = _settings(ai_personalization_enabled=True, database_url=pg_dsn)
    asyncio.run(seed_demo(settings))
    with TestClient(create_app(settings), base_url=ORIGIN) as c:
        yield c


def test_removing_a_member_deletes_their_preference_for_that_home(pg_client: TestClient) -> None:
    client = pg_client  # PostgreSQL-backed app; the assertions below are unchanged
    client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 24.0, "confirmed": True}, headers=MEMBER)
    removed = client.delete(f"{MEMBERS}/user-member", headers=OWNER)
    assert removed.status_code == 204
    row = client.portal.call(client.app.state.preferences.get, HOME_ID, "user-member", COMFORT_KEY)
    assert row is not None and row.status is PreferenceStatus.DELETED and row.value is None


# ---- saving switch, consent events and audit ----------------------------------------------------

SETTINGS = f"{PREFS}/settings"


def test_pausing_withdraws_consent_at_once_and_disables_stored_values(client: TestClient) -> None:
    client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER)
    paused = client.put(SETTINGS, json={"saving_paused": True}, headers=OWNER)
    assert paused.status_code == 200 and paused.json()["saving_paused"] is True
    assert client.get(PREFS, headers=OWNER).json()[0]["status"] == "disabled"


def test_a_paused_person_cannot_save_or_enable_until_resumed(client: TestClient) -> None:
    client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER)
    client.put(SETTINGS, json={"saving_paused": True}, headers=OWNER)
    save = client.put(
        f"{PREFS}/{COMFORT_KEY}", json={"value": 23.0, "confirmed": True}, headers=OWNER
    )
    assert save.status_code == 409
    assert save.json()["detail"]["code"] == "PREFERENCE_SAVING_PAUSED"
    enable = client.post(f"{PREFS}/{COMFORT_KEY}/enable", headers=OWNER)
    assert enable.status_code == 409


def test_resuming_lifts_the_pause_but_never_re_enables_a_value(client: TestClient) -> None:
    client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER)
    client.put(SETTINGS, json={"saving_paused": True}, headers=OWNER)
    resumed = client.put(SETTINGS, json={"saving_paused": False}, headers=OWNER)
    assert resumed.status_code == 200 and resumed.json()["saving_paused"] is False
    assert client.get(PREFS, headers=OWNER).json()[0]["status"] == "disabled"


def test_pausing_works_even_when_personalisation_is_off() -> None:
    with TestClient(create_app_for_tests(personalization=False), base_url=ORIGIN) as c:
        paused = c.put(SETTINGS, json={"saving_paused": True}, headers=OWNER)
        assert paused.status_code == 200
        resumed = c.put(SETTINGS, json={"saving_paused": False}, headers=OWNER)
        assert resumed.status_code == 404
        assert resumed.json()["detail"]["code"] == "PERSONALIZATION_DISABLED"


def test_every_change_is_audited_by_key_and_version_but_never_by_value(client: TestClient) -> None:
    client.put(f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER)
    client.post(f"{PREFS}/{COMFORT_KEY}/disable", headers=OWNER)
    client.put(SETTINGS, json={"saving_paused": True}, headers=OWNER)
    audit = client.get(f"/api/v1/homes/{HOME_ID}/audit", headers=OWNER).json()
    actions = [event["action"] for event in audit if event["action"].startswith("preference.")]
    # The audit listing is newest first.
    assert actions == ["preference.saving_paused", "preference.disabled", "preference.saved"]
    saved = next(e for e in audit if e["action"] == "preference.saved")
    assert saved["detail"]["key"] == COMFORT_KEY
    assert saved["detail"]["version"] == 1
    assert saved["detail"]["consent_text_version"] == "pref-consent-v1"
    preference_events = [e for e in audit if e["action"].startswith("preference.")]
    assert all("22.5" not in str(e["detail"]) for e in preference_events)


def test_a_text_or_logical_value_is_refused_with_the_project_code(client: TestClient) -> None:
    # Regression: the body used to accept a float only, so text fell back to FastAPI's generic
    # validation shape and ``true`` was coerced to 1.0 and reported as out of range.
    text = client.put(
        f"{PREFS}/{COMFORT_KEY}", json={"value": "22", "confirmed": True}, headers=OWNER
    )
    assert text.status_code == 422
    assert text.json()["detail"]["code"] == "PREFERENCE_VALUE_INVALID"
    logical = client.put(
        f"{PREFS}/{COMFORT_KEY}", json={"value": True, "confirmed": True}, headers=OWNER
    )
    assert logical.status_code == 422
    assert logical.json()["detail"]["code"] == "PREFERENCE_VALUE_INVALID"
    listing = client.get(PREFS, headers=OWNER).json()
    assert listing[0]["status"] == "unset"


# ---- Phase 6E closure of two recorded 6D evidence gaps (ADR 0018, D8) ----------------------------


def _tool_outputs(client: TestClient) -> list[str]:
    """Runs every read tool that the model can call, as the server would, and returns each payload.

    ``declare_intent`` and ``propose_plan`` are not read tools: declare_intent returns a candidate
    list the server builds from the registry, and propose_plan is never run here.
    """
    from smarthome.agent.tool_contract import ToolCall
    from smarthome.agent.tool_registry import ToolContext, default_registry
    from smarthome.control.policy import Actor
    from smarthome.domain.capabilities import Role

    actor = Actor(user_id="user-owner", home_id=HOME_ID, role=Role.OWNER)
    context = ToolContext(actor=actor, control=client.app.state.control)
    registry = default_registry()
    outputs: list[str] = []

    def run(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = registry.invoke(
            ToolCall(call_id=f"c-{name}", name=name, arguments=arguments), context
        )
        assert result.ok, f"{name} refused: {result.error}"
        outputs.append(json.dumps(result.payload, ensure_ascii=False, default=str))
        return dict(result.payload)

    state_reads = 0
    for room in run("list_rooms", {})["rooms"]:
        run("get_environment", {"room_id": room["room_id"]})
        for device in run("list_devices", {"room_id": room["room_id"]})["devices"]:
            run("get_device_state", {"device_id": device["device_id"]})
            state_reads += 1
    run("list_devices", {})
    assert state_reads > 0, "the home must have devices whose state the tools read"
    return outputs


def test_no_read_tool_response_carries_the_stored_preference(client: TestClient) -> None:
    # The stored value is distinctive and inside the device range, so a leak would be visible.
    stored = client.put(
        f"{PREFS}/{COMFORT_KEY}", json={"value": 16.5, "confirmed": True}, headers=OWNER
    )
    assert stored.status_code == 200, stored.text
    outputs = _tool_outputs(client)
    assert outputs, "the read tools must have produced responses to check"
    joined = "\n".join(outputs)
    assert COMFORT_KEY not in joined
    assert "Nhiệt độ điều hòa ưa thích" not in joined
    assert "16.5" not in joined
    assert "preference" not in joined.lower()


def test_a_one_time_device_command_leaves_the_long_term_preference_unchanged(
    client: TestClient,
) -> None:
    saved = client.put(
        f"{PREFS}/{COMFORT_KEY}", json={"value": 22.5, "confirmed": True}, headers=OWNER
    )
    assert saved.status_code == 200, saved.text
    before = client.get(PREFS, headers=OWNER).json()[0]
    audit_before = [
        e["action"] for e in client.get(f"/api/v1/homes/{HOME_ID}/audit", headers=OWNER).json()
    ]

    created = client.post(PLANS, json={"message": "Đặt điều hòa phòng ngủ ở 24 độ"}, headers=OWNER)
    assert created.status_code == 200, created.text
    plan_id = created.json()["plan_id"]
    digest = created.json()["digest"]
    assert digest, "the one-time command must produce a validated plan"
    approved = client.post(f"{PLANS}/{plan_id}/approve", json={"digest": digest}, headers=OWNER)
    assert approved.status_code == 200, approved.text
    executed = client.post(f"{PLANS}/{plan_id}/execute", headers=OWNER)
    assert executed.status_code == 200, executed.text
    assert executed.json()["status"] == "succeeded"

    after = client.get(PREFS, headers=OWNER).json()[0]
    assert after == before, "a one-time command must not change the stored preference"
    audit_after = [
        e["action"] for e in client.get(f"/api/v1/homes/{HOME_ID}/audit", headers=OWNER).json()
    ]
    new_events = audit_after[: len(audit_after) - len(audit_before)]
    assert not [a for a in new_events if a.startswith("preference.")]
