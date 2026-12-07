"""S2-10 direct HA regression: approver authority revoked during confirmation (Level A).

A high-power switch command submitted by a member waits for owner confirmation. The owner's
approval claim commits, then the test holds the decision open, revokes the owner's authority
and releases it. The real HomeAssistantGateway and MockHA must see no service frame. A control
case without revocation shows that an authorized approval still reaches HA exactly once.
Demo entity ``switch.heater`` from ``ha_home``; no physical device; no Level B claim.
"""

import asyncio
import random
from typing import Any

from ha_home import HOME, connection, device, home, members, profile, registry
from ha_mock import MockHA, entity
from pydantic import SecretStr
from test_s2_08_ha_dispatch import FAST, Events, service_calls, wait_ready

from smarthome.control.commands import CommandStatus
from smarthome.control.execution import ControlService
from smarthome.control.policy import Actor, CommandRequest, Origin
from smarthome.domain import capabilities as caps
from smarthome.domain.capabilities import CapabilityKind as K
from smarthome.domain.capabilities import Role, SafetyClass
from smarthome.domain.models import DeviceType
from smarthome.gateway.endpoint import EndpointPolicy
from smarthome.gateway.ha.gateway import HomeAssistantGateway, ReconnectPolicy
from smarthome.gateway.ha.sink import HaMappingSink

# A high-power heater that a member may request; turning it on needs owner confirmation.
HEATER = device(
    "dev-heater",
    "switch.heater",
    DeviceType.WATER_HEATER,
    (caps.on_off(safety=SafetyClass.HIGH_POWER, safe_values=(False,), min_role=Role.MEMBER),),
)
PROFILES = registry(profile(HEATER))
OWNER = Actor(user_id="u-owner", home_id=HOME, role=Role.OWNER, origin=Origin.UI)
MEMBER = Actor(user_id="u-member", home_id=HOME, role=Role.MEMBER, origin=Origin.UI)
HEATER_ON = CommandRequest(device_id=HEATER.id, capability=K.ON_OFF, value=True)
TOKEN = "synthetic-test-token-approver"  # test-only


def run(test) -> None:
    asyncio.run(asyncio.wait_for(test(), 30))


class GatedClaim:
    """Commits the approval claim, then holds the decision open until the test releases it."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.committed = asyncio.Event()
        self.release = asyncio.Event()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    async def claim(self, *args: Any, **kwargs: Any) -> bool:
        claimed = await self._inner.claim(*args, **kwargs)
        self.committed.set()
        await self.release.wait()
        return claimed


def build(mock: MockHA) -> tuple[HomeAssistantGateway, ControlService]:
    # The synthetic snapshot must report the heater, or the policy correctly sees it as offline.
    mock.states.append(entity("switch.heater", "off", "2026-12-06T08:00:00+00:00"))
    policy = EndpointPolicy(
        [f"{mock.host}:{mock.port}"], ("127.0.0.0/8",), allow_insecure_local=True, permissive=True
    )
    endpoint = policy.validate_url(f"http://{mock.host}:{mock.port}")
    conn = connection()
    gateway = HomeAssistantGateway(
        conn,
        [HEATER],
        policy=policy,
        endpoint=endpoint,
        token=SecretStr(TOKEN),
        tls=None,
        timeouts=FAST,
        sink=HaMappingSink(conn, [HEATER], profiles=PROFILES),
        reconnect=ReconnectPolicy(rng=random.Random(7)),
    )
    control = ControlService(
        [home()],
        members(),
        [HEATER],
        {conn.id: gateway},
        event_sink=Events(),
        reliability_profiles=PROFILES.approved([HEATER]),
        dispatch_timeout_s=1.0,
        verify_timeout_s=1.0,
    )
    return gateway, control


def test_owner_authority_revoked_during_confirmation_sends_nothing_to_ha() -> None:
    async def body() -> None:
        async with MockHA(token=TOKEN) as mock:
            gateway, control = build(mock)
            await gateway.start()
            await wait_ready(gateway)
            gated = GatedClaim(control.store)
            control.store = gated

            record = await control.submit(MEMBER, HEATER_ON)
            assert record.status is CommandStatus.AWAITING_CONFIRMATION, [
                r.code for r in record.reasons
            ]
            approval = asyncio.ensure_future(control.confirm(OWNER, record.id, approve=True))
            await gated.committed.wait()
            control.membership.remove(HOME, OWNER.user_id)  # authority revoked mid-decision
            gated.release.set()
            result = await approval

            assert result.status is CommandStatus.REJECTED
            assert [r.code for r in result.reasons] == ["APPROVER_NOT_AUTHORIZED"]
            assert service_calls(mock) == []  # no HA frame, no physical side effect
            await gateway.stop()

    run(body)


def test_authorized_approval_still_reaches_ha_exactly_once() -> None:
    async def body() -> None:
        async with MockHA(token=TOKEN) as mock:
            gateway, control = build(mock)
            await gateway.start()
            await wait_ready(gateway)

            record = await control.submit(MEMBER, HEATER_ON)
            assert record.status is CommandStatus.AWAITING_CONFIRMATION, [
                r.code for r in record.reasons
            ]
            result = await control.confirm(OWNER, record.id, approve=True)

            assert result.status is not CommandStatus.REJECTED
            assert len(service_calls(mock)) == 1  # the approved command is transmitted once
            assert service_calls(mock)[0]["domain"] == "switch"
            await gateway.stop()

    run(body)
