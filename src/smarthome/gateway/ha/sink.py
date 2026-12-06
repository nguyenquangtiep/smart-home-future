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
from smarthome.domain.state import Connectivity, Source
from smarthome.gateway.base import StateReport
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
        self.ignored_unknown = 0
        self.reports_emitted = 0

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
        """Service mapping for S2-08. Authorizes nothing: commands stay disabled in S2-07."""
        mapping = self.mappings.get(device_id)
        return mapping.descriptors.get(kind) if mapping is not None else None

    # ---- HaStateSink ----------------------------------------------------------------------

    async def apply_snapshot(self, snapshot: HaSnapshot) -> None:
        self._reset(snapshot)
        for change in snapshot.buffered:
            self._apply(change)  # ordering only; buffered changes are not observations
        self.mappings = {}
        for entity_id, device in self.devices_by_entity.items():
            entity = self.entities.get(entity_id)
            if entity is None:
                detail = "ENTITY_REMOVED" if entity_id in self.removed else "ENTITY_MISSING"
                mapping = missing_entity(device, detail)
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
            current = self.mappings.get(device.id) or missing_entity(device)
            conflict = Issue(QualityReason.INVALID_REPORT, "REVISION_CONFLICT")
            mapping = EntityMapping(
                current.device_id,
                current.entity_id,
                current.connectivity,
                {},
                {cap.kind: conflict for cap in device.capabilities},
                current.descriptors,
                current.write_blocks,
                current.assumed,
                current.connectivity_detail,
            )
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

    async def _report_values(
        self,
        device: Device,
        previous: EntityMapping | None,
        mapping: EntityMapping,
        entity: protocol.HaEntityState,
        received_at: datetime,
    ) -> None:
        if mapping.connectivity is not Connectivity.ONLINE:
            return
        observed = ObservedIdentity(ha_version=self.ha_version)
        untrusted: dict[CapabilityKind, str] = {}
        for kind, value in mapping.values.items():
            before = (
                previous.values.get(kind)
                if previous is not None and previous.connectivity is Connectivity.ONLINE
                else None
            )
            if before is not None and same_value(before, value):
                continue  # unchanged: not a new observation of this capability
            if mapping.assumed:
                untrusted[kind] = QualityReason.ASSUMED_REPORT.value
                continue
            revision = self.profiles.resolve(device, kind, observed)
            if revision is None:
                untrusted[kind] = QualityReason.UNTRUSTED_REPORT.value
                continue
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
                )
            )
        if untrusted:
            evidence = EvidenceQuality.ASSUMED if mapping.assumed else EvidenceQuality.UNTRUSTED
            await self._send(
                StateReport(
                    device_id=device.id,
                    source=Source.REPORTED,
                    observed_at=received_at,
                    connectivity_at=received_at,
                    evidence=evidence,
                    epoch=self.epoch,
                    unverified=untrusted,
                )
            )

    async def _send(self, report: StateReport) -> None:
        self.reports_emitted += 1
        await self._emit(report)
