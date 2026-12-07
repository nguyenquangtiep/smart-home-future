"""Operator-controlled reload of reliability profiles (S2-09 E).

Two steps, so that a bad file can never change trust:

1. ``check_candidate`` loads and validates the complete candidate file with the same loader used at
   startup (size, JSON, schema, environment scope, duplicate and overlapping approvals). It also
   refuses changed content that reuses an unchanged profile id and revision: the identity would
   then say "the same profile" while meaning something else.
2. ``apply_reload`` runs only after step 1 succeeded. ControlService withdraws trust for every
   device whose approved identity changed (synchronously, before anything else), and then each
   gateway sink swaps its registry without an await in between. Trust is never restored by a
   reload; only a changed value accepted under the new registry becomes evidence again.

No file content or credential is returned or logged; the summary carries counts only.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import Device
from smarthome.gateway.ha.profiles import ProfileError, ProfileRegistry, load_profiles


class ControlLike(Protocol):
    def set_reliability_profiles(self, profiles: Mapping[tuple[str, CapabilityKind], str]) -> int:
        """Replace the approved identities; invalidates changed devices (ControlService)."""


class SinkLike(Protocol):
    async def replace_profiles(self, registry: ProfileRegistry) -> None:
        """Atomically swap the registry of one gateway sink (HaMappingSink)."""


@dataclass(frozen=True)
class ReloadSummary:
    profiles: int
    approved_capabilities: int


def check_candidate(
    current: ProfileRegistry, path: str | Path, *, environment: str
) -> ProfileRegistry:
    """Validate the whole candidate file; raises ProfileError and changes nothing."""
    candidate = load_profiles(str(path), environment=environment)
    _reject_changed_content_under_same_revision(current, candidate)
    return candidate


def _reject_changed_content_under_same_revision(
    current: ProfileRegistry, candidate: ProfileRegistry
) -> None:
    old = {profile.profile_id: profile for profile in current.profiles}
    for profile in candidate.profiles:
        before = old.get(profile.profile_id)
        if before is None:
            continue
        if before.revision == profile.revision and before.model_dump() != profile.model_dump():
            raise ProfileError(
                f"profile {profile.profile_id}: content changed without a new revision"
            )


async def apply_reload(
    candidate: ProfileRegistry,
    devices: Iterable[Device],
    *,
    control: "ControlLike",
    sinks: Iterable["SinkLike"],
) -> ReloadSummary:
    """Apply a candidate that passed ``check_candidate``. Trust is withdrawn first."""
    device_list = list(devices)
    approved = candidate.approved(device_list)
    control.set_reliability_profiles(approved)  # synchronous: invalidates changed devices
    for sink in sinks:
        await sink.replace_profiles(candidate)
    return ReloadSummary(profiles=len(candidate.profiles), approved_capabilities=len(approved))
