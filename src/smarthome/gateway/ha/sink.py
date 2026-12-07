"""Mapping state sink: ledger revisions → scoped ``StateReport``s for ControlService (S2-07).

``HaMappingSink`` extends ``HaStateLedger`` (ordering, tombstones, bounds — F17) and, for the
entities of *configured devices of this gateway only*, reports what is known:

* **Snapshot (initial or after reconnect).** One status report per configured device:
  connectivity at the backend receipt time of the snapshot (online / offline when unavailable,
  removed or missing / unknown when HA says ``unknown``) and per-capability quality marks.
  It carries **no values**: a snapshot restores the cache structure and connectivity but is not
  a new physical observation (R3); historical HA times are never turned into current ones, and
  ControlService ignores values older than the epoch invalidation anyway.
* **Live change.** A status report (connectivity at receipt time, quality marks), then one
  report per capability whose mapped value *changed* compared with the previous revision of the
  same entity in this epoch, observed at the revision's ``last_updated``. Unchanged values are
  not re-reported, so a battery or brightness update never refreshes temperature or on_off, and
  a repeated identical value creates no fresh observation.
* **Trust.** A value goes into ``values`` (``evidence=reported``) only with an approved,
  matching reliability profile and without ``assumed_state``; otherwise the capability is
  marked ``UNTRUSTED_REPORT`` / ``ASSUMED_REPORT`` in ``unverified`` and its value is not
  adopted (ControlService keeps the last trusted value under an "unknown" label).
* **Isolation.** Unknown entities never create devices (counted only); a device of another
  gateway or home is never addressed; an entity id is bound to exactly one configured device.
* **Connectivity independence (F2).** Every report carries ``connectivity_at`` (backend time),
  so a value report never infers ``online`` and an older value never overrides a newer
  offline/unknown connectivity.

No raw attributes, context or HA metadata leave this module except the HA context id as the
report's ``correlation_id`` (for S2-08 correlation) — never in public DTOs.
"""

from collections.abc import Awaitable, Callable, Iterable, Mapping
from datetime import datetime

from smarthome.core.logging import get_logger
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.evidence import EvidenceQuality
from smarthome.domain.models import Device, GatewayConnection
from smarthome.domain.state import Connectivity, Source, utc_now
from smarthome.gateway.base import IngressStamp, StateReport
from smarthome.gateway.ha import protocol
from smarthome.gateway.ha.gateway import HaStateLedger, LedgerOutcome
from smarthome.gateway.ha.mapping import (
    EntityMapping,
    Issue,
    QualityReason,
    ServiceDescriptor,
    map_entity,
    missing_entity,
    same_value,
)
from smarthome.gateway.ha.profiles import ObservedIdentity, ProfileRegistry
from smarthome.gateway.ha.protocol import HaSnapshot, HaStateChange

logger = get_logger("gateway.ha.sink")

Emit = Callable[[StateReport], Awaitable[None]]


async def _drop(report: StateReport) -> None:
    return None


def _ingress_of(entity: protocol.HaEntityState) -> IngressStamp | None:
    """The socket receipt of a revision. None when the revision was not stamped by the receive
    loop: such a report may update the observed state but can never verify a command."""
    if entity.received_mono is None:
        return None
    return IngressStamp(epoch=entity.epoch, seq=entity.received_seq, mono=entity.received_mono)


class HaMappingSink(HaStateLedger):
    def __init__(
        self,
        conn: GatewayConnection,
        devices: Iterable[Device],
        *,
        profiles: ProfileRegistry | None = None,
        emit: Emit | None = None,
        max_entities: int = protocol.MAX_SNAPSHOT_ENTITIES,
        max_tombstones: int | None = None,
    ) -> None:
        super().__init__(max_entities, max_tombstones)
        self.gateway_id = conn.id
        self.home_id = conn.home_id
        by_entity: dict[str, Device] = {}
        for device in devices:
            if device.gateway != conn.id or device.home_id != conn.home_id:
                continue  # never address a device of another gateway or home
            if device.external_ref in by_entity:
                raise ValueError("two configured devices share one Home Assistant entity")
            by_entity[device.external_ref] = device
        self.devices_by_entity: Mapping[str, Device] = by_entity
        self.profiles = profiles or ProfileRegistry.empty()
        self._emit: Emit = emit or _drop
        self.mappings: dict[str, EntityMapping] = {}
        # Untrusted capabilities last reported per device, with their reason (F21).
        self._downgraded: dict[str, dict[CapabilityKind, str]] = {}
        self.ignored_unknown = 0
        self.reports_emitted = 0
        # Bumped by every registry activation (S2-09 E); queued changes from an older generation
        # are not interpreted under the new qualification rules.
        self.registry_generation = 0

    def bind(self, emit: Emit) -> None:
        self._emit = emit

    # ---- health and descriptors ---------------------------------------------------------

    @property
    def degraded(self) -> bool:
        if not self.devices_by_entity:
            return False
        return any(
            self.mappings.get(d.id) is None or self.mappings[d.id].degraded
            for d in self.devices_by_entity.values()
        )

    def descriptor(self, device_id: str, kind: CapabilityKind) -> ServiceDescriptor | None:
        """The current service descriptor. It authorizes nothing by itself: admission_block
        decides whether a command may use it (S2-08)."""
        mapping = self.mappings.get(device_id)
        return mapping.descriptors.get(kind) if mapping is not None else None

    def admission_block(self, device: Device, kind: CapabilityKind) -> str | None:
        """Capability-specific qualification for one command (S2-08 F24). None when admitted.

        Every condition must hold: the device is the configured one of this gateway and home,
        its entity is the current online mapping, the capability is writable with a current
        service descriptor, no assumed or conflicted state, and an approved profile matches the
        observed identity. A profile approved for another capability never qualifies this one.
        """
        if device.gateway != self.gateway_id or device.home_id != self.home_id:
            return "DEVICE_NOT_CONFIGURED"
        configured = self.devices_by_entity.get(device.external_ref)
        if configured is None or configured.id != device.id:
            return "DEVICE_NOT_CONFIGURED"
        mapping = self.mappings.get(device.id)
        if mapping is None or mapping.entity_id != device.external_ref:
            return "ENTITY_NOT_SYNCHRONIZED"
        if mapping.connectivity_detail == "REVISION_CONFLICT":
            return "STATE_CONFLICTED"  # checked first: a conflict is also not ONLINE
        if mapping.connectivity is not Connectivity.ONLINE:
            return "ENTITY_NOT_ONLINE"
        if mapping.assumed:
            return "ASSUMED_STATE"
        if kind in mapping.issues:
            return "CAPABILITY_UNQUALIFIED"
        if kind in mapping.write_blocks:
            return mapping.write_blocks[kind]  # e.g. CODE_REQUIRED: no PIN is ever sent
        if mapping.descriptors.get(kind) is None:
            return "NO_SERVICE_MAPPING"
        observed = ObservedIdentity(ha_version=self.ha_version)
        if self.profiles.resolve(device, kind, observed) is None:
            return "PROFILE_NOT_APPROVED"
        return None

    # ---- HaStateSink ----------------------------------------------------------------------

    def activate_profiles(self, registry: ProfileRegistry) -> list[StateReport]:
        """Atomic registry activation (S2-09 E). Synchronous: no await before the swap, so no
        revision is judged by a half-replaced registry. Returns the downgrade reports to publish
        with ``publish``. Trust is only withdrawn here; a reload never restores trust (F21)."""
        self.profiles = registry
        self.registry_generation += 1
        now = utc_now()
        reports: list[StateReport] = []
        for device in list(self.devices_by_entity.values()):
            mapping = self.mappings.get(device.id)
            if mapping is None or mapping.connectivity is not Connectivity.ONLINE:
                continue
            observed = ObservedIdentity(ha_version=self.ha_version)
            untrusted: dict[CapabilityKind, str] = {}
            for kind in mapping.values:
                reason, _ = self._trust(device, kind, mapping, observed)
                if reason is not None:
                    untrusted[kind] = reason
            report = self._downgrade_report(device, mapping, untrusted, now)
            if report is not None:
                reports.append(report)
        return reports

    async def publish(self, reports: Iterable[StateReport]) -> None:
        """Asynchronous notification half of a reload. Trust is already withdrawn when this runs,
        so a cancelled or failed publish leaves no stale trust behind."""
        for report in reports:
            await self._send(report)

    async def apply_snapshot(self, snapshot: HaSnapshot) -> None:
        self._reset(snapshot)
        for change in snapshot.buffered:
            self._apply(change)  # ordering only; buffered changes are not observations
        self.mappings = {}
        self._downgraded = {}
        for entity_id, device in self.devices_by_entity.items():
            entity = self.entities.get(entity_id)
            if entity is None:
                detail = "ENTITY_REMOVED" if entity_id in self.removed else "ENTITY_MISSING"
                mapping = missing_entity(device, detail)
            elif entity_id in self.conflicts:
                mapping = self._conflict_mapping(device)  # fail closed (F23)
            else:
                mapping = self._map(device, entity)
            self.mappings[device.id] = mapping
            await self._report_status(device, mapping, snapshot.received_at)
        unknown = len(set(self.entities) - set(self.devices_by_entity))
        self.ignored_unknown += unknown

    async def apply_change(self, change: HaStateChange) -> None:
        if change.epoch != self.epoch:
            return  # an old epoch never writes
        result = self._apply(change)
        device = self.devices_by_entity.get(change.entity_id)
        if device is None:
            if result.outcome in (LedgerOutcome.APPLIED, LedgerOutcome.REMOVED):
                self.ignored_unknown += 1
            return
        if result.outcome in (LedgerOutcome.OLDER, LedgerOutcome.DUPLICATE):
            return
        if result.outcome is LedgerOutcome.CONFLICT:
            # Two revisions with the same time and different content: neither is chosen, so no
            # value, no trust and no service descriptor may survive (F23).
            mapping = self._conflict_mapping(device)
            self.mappings[device.id] = mapping
            await self._report_status(device, mapping, change.received_at)
            return
        if result.outcome is LedgerOutcome.REMOVED:
            mapping = missing_entity(device, "ENTITY_REMOVED")
            self.mappings[device.id] = mapping
            await self._report_status(device, mapping, change.received_at)
            return
        # APPLIED
        assert result.current is not None
        previous = self.mappings.get(device.id)
        mapping = self._map(device, result.current)
        self.mappings[device.id] = mapping
        await self._report_status(device, mapping, change.received_at)
        await self._report_values(device, previous, mapping, result.current, change.received_at)

    # ---- reporting ------------------------------------------------------------------------

    @staticmethod
    def _conflict_mapping(device: Device) -> EntityMapping:
        conflict = Issue(QualityReason.INVALID_REPORT, "REVISION_CONFLICT")
        return EntityMapping(
            device.id,
            device.external_ref,
            Connectivity.UNKNOWN,
            {},
            {cap.kind: conflict for cap in device.capabilities},
            {},
            {},
            False,
            "REVISION_CONFLICT",
        )

    def _map(self, device: Device, entity: protocol.HaEntityState) -> EntityMapping:
        try:
            return map_entity(device, entity, temperature_unit=self.temperature_unit)
        except Exception as exc:  # defect: never a fabricated observation
            logger.error("HA_MAPPING_FAILED device=%s type=%s", device.id, type(exc).__name__)
            failed = Issue(QualityReason.INVALID_REPORT, "MAPPING_FAILED")
            return EntityMapping(
                device.id,
                device.external_ref,
                Connectivity.UNKNOWN,
                issues={cap.kind: failed for cap in device.capabilities},
            )

    async def _report_status(
        self, device: Device, mapping: EntityMapping, received_at: datetime
    ) -> None:
        unverified = {kind: issue.reason.value for kind, issue in mapping.issues.items()}
        await self._send(
            StateReport(
                device_id=device.id,
                connectivity=mapping.connectivity,
                connectivity_at=received_at,
                source=Source.REPORTED,
                observed_at=received_at,
                evidence=EvidenceQuality.UNTRUSTED,
                epoch=self.epoch,
                unverified=unverified,
            )
        )

    def _trust(
        self,
        device: Device,
        kind: CapabilityKind,
        mapping: EntityMapping,
        observed: ObservedIdentity,
    ) -> tuple[str | None, str | None]:
        """(downgrade reason, profile revision). Exactly one is None. Evaluated on every revision
        (F21): a repeated value does not skip the trust check."""
        if mapping.assumed:
            return QualityReason.ASSUMED_REPORT.value, None
        revision = self.profiles.resolve(device, kind, observed)
        if revision is None:
            return QualityReason.UNTRUSTED_REPORT.value, None
        return None, revision

    async def _report_values(
        self,
        device: Device,
        previous: EntityMapping | None,
        mapping: EntityMapping,
        entity: protocol.HaEntityState,
        received_at: datetime,
    ) -> None:
        """Trust is checked on every accepted revision, independently of value changes (F21).

        * A trusted value that changed is a new observation (``observed_at`` = HA revision time).
        * A trusted value that repeats is not a new observation; it restores nothing.
        * Lost trust (assumed, malformed, no approved profile) is reported as a downgrade
          without a value and without an observation time. It is reported once per change of
          reason, so repeated revisions do not spam the realtime stream.
        * Trust is never restored by a repeated value: only a changed value that passes the
          checks is new qualified evidence.
        """
        if mapping.connectivity is not Connectivity.ONLINE:
            self._downgraded.pop(device.id, None)
            return
        observed = ObservedIdentity(ha_version=self.ha_version)
        untrusted: dict[CapabilityKind, str] = {}
        for kind, value in mapping.values.items():
            reason, revision = self._trust(device, kind, mapping, observed)
            if reason is not None:
                untrusted[kind] = reason
                continue
            before = (
                previous.values.get(kind)
                if previous is not None and previous.connectivity is Connectivity.ONLINE
                else None
            )
            if before is not None and same_value(before, value):
                continue  # trusted but unchanged: not a new observation of this capability
            assert revision is not None
            await self._send(
                StateReport(
                    device_id=device.id,
                    values={kind: value},
                    source=Source.REPORTED,
                    observed_at=entity.last_updated,
                    connectivity_at=received_at,
                    correlation_id=entity.context_id,
                    evidence=EvidenceQuality.REPORTED,
                    epoch=self.epoch,
                    profile_revision=revision,
                    fresh=True,
                    ingress=_ingress_of(entity),
                )
            )
        await self._report_downgrades(device, mapping, untrusted, received_at)

    async def _report_downgrades(
        self,
        device: Device,
        mapping: EntityMapping,
        untrusted: dict[CapabilityKind, str],
        received_at: datetime,
    ) -> None:
        report = self._downgrade_report(device, mapping, untrusted, received_at)
        if report is not None:
            await self._send(report)

    def _downgrade_report(
        self,
        device: Device,
        mapping: EntityMapping,
        untrusted: dict[CapabilityKind, str],
        at: datetime,
    ) -> StateReport | None:
        """Only the downgrades that are new for this device; the record is replaced by the
        current set, so a capability trusted again (by a changed value) is no longer listed."""
        last = self._downgraded.get(device.id, {})
        fresh = {kind: reason for kind, reason in untrusted.items() if last.get(kind) != reason}
        self._downgraded[device.id] = dict(untrusted)
        if not fresh:
            return None
        evidence = EvidenceQuality.ASSUMED if mapping.assumed else EvidenceQuality.UNTRUSTED
        return StateReport(
            device_id=device.id,
            source=Source.REPORTED,
            observed_at=at,
            connectivity_at=at,
            evidence=evidence,
            epoch=self.epoch,
            unverified=fresh,
        )

    async def _send(self, report: StateReport) -> None:
        self.reports_emitted += 1
        await self._emit(report)
