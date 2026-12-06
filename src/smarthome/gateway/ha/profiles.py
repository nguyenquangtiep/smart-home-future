"""Reliability profiles for Home Assistant capabilities (S2-07, LLD P0-09 §4 and R4, F3).

A reliability profile records, for one capability of one configured device reached through one
gateway, that its HA state was qualified as a non-optimistic report of the device under exact
conditions. Only an APPROVED profile whose fingerprint matches *what is observed now* lets the
mapping label a value ``reported`` (trusted); everything else is ``untrusted`` (the default).

Rules enforced here:

* **Default untrusted.** No profile, an unapproved status, a missing approval, or any
  fingerprint mismatch resolves to ``None`` (no trust). ``assumed_state=true`` blocks trust in
  the mapping whatever the profile says; a missing or false ``assumed_state`` proves nothing.
* **Exact binding.** gateway id, entity id (``external_ref``), configured manufacturer and model,
  the HA version announced in ``auth_ok``, the mapping version, the capability and its evidence
  semantics. Firmware, integration and integration version can only be required when they can
  be observed: the HA entity state does not expose them (the device registry needs an admin
  account), so a profile that requires them never matches today (fail closed, Level B/S2-09).
* **Scopes do not leak.** ``test`` profiles load only when ``SMARTHOME_ENVIRONMENT=test``;
  ``lab`` profiles (Level B demo entities) never load in production; ``pilot`` profiles need an
  owner approval (who, when) and a physical qualification reference. A profile that may not
  load in the current environment is a configuration error (startup refuses), never ignored.
* **No automatic promotion.** Nothing in the runtime changes a profile: successful service
  calls or repeated outcomes never raise trust. Profiles come from an operator-managed JSON file
  (``SMARTHOME_HA_PROFILES_FILE``); there is no database table, UI or certification platform.
* **Revision identity.** The runtime identity of a profile is ``"<profile_id>#<revision>"``.
  ControlService keeps the approved identity per (device, capability) and compares it with the
  identity carried by each report (``StateReport.profile_revision``); a removed or changed
  profile is applied through ``ControlService.set_reliability_profiles`` which invalidates the
  affected devices (verification eligibility and displayed trust, F3).
"""

import json
from collections.abc import Iterable, Mapping
from datetime import date
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import Device

MAPPING_VERSION = "s2-07.1"
MAX_PROFILES = 1000
MAX_PROFILE_FILE_BYTES = 1024 * 1024


class ProfileScope(StrEnum):
    TEST = "test"  # automated tests only
    LAB = "lab"  # Level B laboratory with synthetic/demo entities
    PILOT = "pilot"  # a physical device of the pilot home (Level C qualification)


class ProfileStatus(StrEnum):
    UNTRUSTED = "untrusted"
    CONTROLLED_VALIDATION = "controlled_validation"
    EVIDENCE_REVIEW = "evidence_review"
    APPROVED = "approved"
    INVALIDATED = "invalidated"


class EvidenceSemantics(StrEnum):
    # A state_changed whose mapped value differs from the previous revision is a new report of
    # that capability, observed at the revision's last_updated. The only semantics the S2-07
    # mapping implements; anything else needs Level B evidence first.
    STATE_CHANGE = "state_change"


_SCOPES_BY_ENVIRONMENT: Mapping[str, frozenset[ProfileScope]] = {
    "test": frozenset({ProfileScope.TEST, ProfileScope.LAB, ProfileScope.PILOT}),
    "local": frozenset({ProfileScope.LAB, ProfileScope.PILOT}),
    "staging": frozenset({ProfileScope.LAB, ProfileScope.PILOT}),
    "production": frozenset({ProfileScope.PILOT}),
}


class ProfileError(ValueError):
    """The profile configuration is invalid or not allowed here. Fixed, secret-free message."""


class ProfileFingerprint(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    gateway_id: str = Field(min_length=1, max_length=64)
    entity_id: str = Field(min_length=3, max_length=255)
    manufacturer: str = Field(min_length=1, max_length=128)
    model: str = Field(min_length=1, max_length=128)
    ha_version: str = Field(min_length=1, max_length=32)
    mapping_version: str = Field(min_length=1, max_length=32)
    firmware: str | None = Field(default=None, max_length=64)
    integration: str | None = Field(default=None, max_length=64)
    integration_version: str | None = Field(default=None, max_length=32)


class ReliabilityProfile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    profile_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    revision: int = Field(ge=1)
    scope: ProfileScope
    status: ProfileStatus
    fingerprint: ProfileFingerprint
    capabilities: frozenset[CapabilityKind] = Field(min_length=1)
    evidence: EvidenceSemantics = EvidenceSemantics.STATE_CHANGE
    approved_by: str | None = Field(default=None, max_length=128)
    approved_on: date | None = None
    qualification_ref: str | None = Field(default=None, max_length=256)

    @property
    def identity(self) -> str:
        return f"{self.profile_id}#{self.revision}"

    def problems(self) -> list[str]:
        problems: list[str] = []
        if self.status is ProfileStatus.APPROVED and (
            self.approved_by is None or self.approved_on is None
        ):
            problems.append("an approved profile needs approved_by and approved_on")
        if (
            self.scope is ProfileScope.PILOT
            and self.status is ProfileStatus.APPROVED
            and not self.qualification_ref
        ):
            problems.append("an approved pilot profile needs a physical qualification_ref")
        return problems


class ObservedIdentity(BaseModel):
    """What the runtime can actually observe about an entity right now."""

    model_config = ConfigDict(frozen=True)

    ha_version: str | None
    mapping_version: str = MAPPING_VERSION
    firmware: str | None = None
    integration: str | None = None
    integration_version: str | None = None


class ProfileRegistry:
    """Immutable set of profiles allowed in this environment; lookups are pure."""

    def __init__(self, profiles: Iterable[ReliabilityProfile], *, environment: str) -> None:
        allowed = _SCOPES_BY_ENVIRONMENT.get(environment)
        if allowed is None:
            raise ProfileError(f"unknown environment {environment!r}")
        items = list(profiles)
        if len(items) > MAX_PROFILES:
            raise ProfileError("too many reliability profiles")
        seen: set[str] = set()
        keys: set[tuple[str, str, CapabilityKind]] = set()
        for profile in items:
            if profile.scope not in allowed:
                raise ProfileError(
                    f"profile {profile.profile_id}: scope {profile.scope.value} is not allowed "
                    f"in the {environment} environment"
                )
            if profile.profile_id in seen:
                raise ProfileError(f"duplicate profile id {profile.profile_id}")
            seen.add(profile.profile_id)
            problems = profile.problems()
            if problems:
                raise ProfileError(f"profile {profile.profile_id}: {problems[0]}")
            if profile.status is ProfileStatus.APPROVED:
                for kind in profile.capabilities:
                    key = (profile.fingerprint.gateway_id, profile.fingerprint.entity_id, kind)
                    if key in keys:
                        raise ProfileError(
                            f"two approved profiles cover {key[1]} {kind.value} on {key[0]}"
                        )
                    keys.add(key)
        self.environment = environment
        self.profiles: tuple[ReliabilityProfile, ...] = tuple(items)

    @classmethod
    def empty(cls, environment: str = "production") -> "ProfileRegistry":
        return cls((), environment=environment)

    def _candidate(self, device: Device, kind: CapabilityKind) -> ReliabilityProfile | None:
        for profile in self.profiles:
            fp = profile.fingerprint
            if (
                profile.status is ProfileStatus.APPROVED
                and kind in profile.capabilities
                and fp.gateway_id == device.gateway
                and fp.entity_id == device.external_ref
                and fp.manufacturer == device.manufacturer
                and fp.model == device.model
                and fp.mapping_version == MAPPING_VERSION
                and profile.evidence is EvidenceSemantics.STATE_CHANGE
            ):
                return profile
        return None

    def approved(self, devices: Iterable[Device]) -> dict[tuple[str, CapabilityKind], str]:
        """Approved identities per (device, capability) for the configured devices, matching
        everything known from configuration (the observed parts are checked per report)."""
        result: dict[tuple[str, CapabilityKind], str] = {}
        for device in devices:
            for cap in device.capabilities:
                profile = self._candidate(device, cap.kind)
                if profile is not None:
                    result[(device.id, cap.kind)] = profile.identity
        return result

    def resolve(
        self, device: Device, kind: CapabilityKind, observed: ObservedIdentity
    ) -> str | None:
        """The profile identity to put on a report, or None (untrusted)."""
        profile = self._candidate(device, kind)
        if profile is None:
            return None
        fp = profile.fingerprint
        if observed.ha_version is None or fp.ha_version != observed.ha_version:
            return None
        if fp.mapping_version != observed.mapping_version:
            return None
        for required, seen in (
            (fp.firmware, observed.firmware),
            (fp.integration, observed.integration),
            (fp.integration_version, observed.integration_version),
        ):
            if required is not None and required != seen:
                return None  # not observable today → never matches (fail closed)
        return profile.identity


def load_profiles(path: str | None, *, environment: str) -> ProfileRegistry:
    """Load the operator's profile file; no file means no trust (empty registry)."""
    if not path:
        return ProfileRegistry.empty(environment)
    file = Path(path)
    try:
        if file.stat().st_size > MAX_PROFILE_FILE_BYTES:
            raise ProfileError("the profile file is too large")
        raw = json.loads(file.read_text(encoding="utf-8"))
    except OSError:
        raise ProfileError("the profile file cannot be read") from None
    except ValueError:
        raise ProfileError("the profile file is not valid JSON") from None
    items = raw.get("profiles") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        raise ProfileError('the profile file needs a "profiles" list')
    try:
        profiles = [ReliabilityProfile.model_validate(item) for item in items]
    except ValidationError as exc:
        location = ".".join(str(part) for part in exc.errors()[0]["loc"])
        raise ProfileError(f"invalid profile field {location}") from None
    return ProfileRegistry(profiles, environment=environment)
