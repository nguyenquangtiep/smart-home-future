"""Personal preferences: inspect, set, disable, enable and delete one's own (ADR 0017).

Each route acts only on the caller's own preference in the caller's current home. Reading, deleting
and pausing work even when personalisation is switched off, so a person can always see, remove or
stop the use of what is stored. Setting a value needs the feature switch, an explicit confirmation
and saving not paused. A command or a chat message never reaches these routes, so one-time requests
cannot change a preference. Every change is audited by key, version and consent text version, never
by value.
"""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from smarthome.api.identity import ActorDep, ControlDep, refuse_demo_session
from smarthome.api.security import error
from smarthome.control.preferences import (
    CONSENT_TEXT_VERSION,
    VOCABULARY,
    Preference,
    PreferenceError,
    PreferenceStatus,
    checked_value,
    spec_for,
)
from smarthome.domain.capabilities import Role, role_at_least

router = APIRouter(prefix="/api/v1/homes/{home_id}/preferences", tags=["preferences"])


class PreferenceOut(BaseModel):
    """One vocabulary entry as the person sees it. ``status`` is ``unset`` when nothing is stored
    or the stored preference was deleted: a deleted preference is not visible to anyone."""

    key: str
    label: str
    unit: str
    minimum: float
    maximum: float
    step: float
    status: Literal["unset", "active", "disabled", "expired"]
    value: float | None = None
    version: int | None = None
    updated_at: datetime | None = None
    expires_at: datetime | None = None


class SetPreferenceBody(BaseModel):
    # Any JSON value reaches the domain check, so each refusal carries a project code
    # (ADR 0017, D2).
    value: object
    # The person has seen the value and confirmed it. Without this the value is not stored.
    confirmed: bool


class SavingSettingsOut(BaseModel):
    saving_paused: bool


class SavingSettingsBody(BaseModel):
    saving_paused: bool


def _out(key: str, row: Preference | None, now: datetime) -> PreferenceOut:
    spec = VOCABULARY[key]
    base = {
        "key": key,
        "label": spec.label,
        "unit": spec.unit,
        "minimum": spec.minimum,
        "maximum": spec.maximum,
        "step": spec.step,
    }
    if row is None or row.status is PreferenceStatus.DELETED:
        return PreferenceOut(**base, status="unset")
    effective = row.effective_status(now).value
    return PreferenceOut(
        **base,
        status=effective,
        value=row.value,
        version=row.version,
        updated_at=row.updated_at,
        expires_at=row.expires_at,
    )


def _require_member(actor_role: Role) -> None:
    if not role_at_least(actor_role, Role.MEMBER):
        raise error(403, "FORBIDDEN_ROLE", "Sở thích cá nhân cần quyền thành viên.")


def _preference_error(exc: PreferenceError) -> HTTPException:
    http = 404 if exc.code == "PREFERENCE_KEY_UNKNOWN" else 422
    return error(http, exc.code, exc.message)


def _feature_on(request: Request) -> None:
    if not request.app.state.settings.ai_personalization_enabled:
        raise error(404, "PERSONALIZATION_DISABLED", "Tính năng cá nhân hóa đang tắt.")


def _retention_days(request: Request) -> int:
    return request.app.state.settings.ai_personalization_retention_days


async def _refuse_if_paused(request: Request, actor_home: str, actor_user: str) -> None:
    if await request.app.state.preferences.saving_paused(actor_home, actor_user):
        raise error(
            409,
            "PREFERENCE_SAVING_PAUSED",
            "Bạn đã tắt lưu sở thích mới. Hãy bật lại trước khi lưu hoặc bật sở thích.",
        )


@router.get("", response_model=list[PreferenceOut])
async def list_preferences(
    actor: ActorDep, control: ControlDep, request: Request
) -> list[PreferenceOut]:
    """Reading never renews retention (ADR 0017, D11): it only shows what is stored."""
    _require_member(actor.role)
    now = control.now()
    store = request.app.state.preferences
    items: list[PreferenceOut] = []
    for key in sorted(VOCABULARY):
        row = await store.get(actor.home_id, actor.user_id, key)
        items.append(_out(key, row, now))
    return items


@router.get("/settings", response_model=SavingSettingsOut)
async def read_saving_settings(actor: ActorDep, request: Request) -> SavingSettingsOut:
    _require_member(actor.role)
    paused = await request.app.state.preferences.saving_paused(actor.home_id, actor.user_id)
    return SavingSettingsOut(saving_paused=paused)


@router.put("/settings", response_model=SavingSettingsOut)
async def write_saving_settings(
    body: SavingSettingsBody, actor: ActorDep, control: ControlDep, request: Request
) -> SavingSettingsOut:
    """Pausing withdraws consent at once: every active preference of this person here is disabled
    (ADR 0017, section 8). Resuming only lifts the pause; nothing is re-enabled. Pausing works
    even when the feature is off; resuming needs the feature, as saving does."""
    _require_member(actor.role)
    refuse_demo_session(actor.demo_session)
    if not body.saving_paused:
        _feature_on(request)
    now = control.now()
    store = request.app.state.preferences
    disabled = await store.set_saving_paused(actor.home_id, actor.user_id, body.saving_paused, now)
    action = "preference.saving_paused" if body.saving_paused else "preference.saving_resumed"
    await control.audit_preference(actor, action, {"disabled_keys": disabled})
    return SavingSettingsOut(saving_paused=body.saving_paused)


@router.put("/{key}", response_model=PreferenceOut)
async def set_preference(
    key: str, body: SetPreferenceBody, actor: ActorDep, control: ControlDep, request: Request
) -> PreferenceOut:
    _require_member(actor.role)
    refuse_demo_session(actor.demo_session)
    _feature_on(request)
    try:
        spec_for(key)
    except PreferenceError as exc:
        raise _preference_error(exc) from None
    await _refuse_if_paused(request, actor.home_id, actor.user_id)
    if not body.confirmed:
        raise error(
            422,
            "PREFERENCE_CONFIRMATION_REQUIRED",
            "Cần xác nhận giá trị trước khi lưu sở thích.",
        )
    try:
        value = checked_value(key, body.value)
    except PreferenceError as exc:
        raise _preference_error(exc) from None
    now = control.now()
    row = await request.app.state.preferences.save_explicit(
        actor.home_id, actor.user_id, key, value, now, _retention_days(request)
    )
    await control.audit_preference(
        actor,
        "preference.saved",
        {"key": key, "version": row.version, "consent_text_version": CONSENT_TEXT_VERSION},
    )
    return _out(key, row, now)


@router.post("/{key}/disable", response_model=PreferenceOut)
async def disable_preference(
    key: str, actor: ActorDep, control: ControlDep, request: Request
) -> PreferenceOut:
    return await _toggle(key, active=False, actor=actor, control=control, request=request)


@router.post("/{key}/enable", response_model=PreferenceOut)
async def enable_preference(
    key: str, actor: ActorDep, control: ControlDep, request: Request
) -> PreferenceOut:
    _feature_on(request)
    await _refuse_if_paused(request, actor.home_id, actor.user_id)
    return await _toggle(key, active=True, actor=actor, control=control, request=request)


async def _toggle(
    key: str, *, active: bool, actor: ActorDep, control: ControlDep, request: Request
) -> PreferenceOut:
    _require_member(actor.role)
    refuse_demo_session(actor.demo_session)
    try:
        spec_for(key)
    except PreferenceError as exc:
        raise _preference_error(exc) from None
    now = control.now()
    row = await request.app.state.preferences.set_active(
        actor.home_id, actor.user_id, key, active, now, _retention_days(request)
    )
    if row is None:
        raise error(404, "PREFERENCE_NOT_FOUND", "Chưa có sở thích này để thay đổi.")
    action = "preference.enabled" if active else "preference.disabled"
    await control.audit_preference(actor, action, {"key": key, "version": row.version})
    return _out(key, row, now)


@router.delete("/{key}", response_model=PreferenceOut)
async def delete_preference(
    key: str, actor: ActorDep, control: ControlDep, request: Request
) -> PreferenceOut:
    """Deletion always works, even when personalisation is off. Idempotent: deleting an unset
    preference reports it as unset."""
    _require_member(actor.role)
    refuse_demo_session(actor.demo_session)
    try:
        spec_for(key)
    except PreferenceError as exc:
        raise _preference_error(exc) from None
    now = control.now()
    row = await request.app.state.preferences.delete(actor.home_id, actor.user_id, key, now)
    if row is not None:
        await control.audit_preference(actor, "preference.deleted", {"key": key})
    return _out(key, None, now)
