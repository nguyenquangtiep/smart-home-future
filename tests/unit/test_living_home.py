"""Living Home (V6.1 Phase 4): the simulated two-storey demonstration house.

The definition is checked against the domain rules, the legacy demo home is checked for
isolation, the frontend contract file is checked for drift, and the assistant's floor-aware
routing is checked on the eight Vietnamese commands of the Phase 4 brief.
"""

import asyncio
import json
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from smarthome.agent.context import ConversationContext
from smarthome.agent.planner import snapshot
from smarthome.agent.recommend import floor_phrases
from smarthome.agent.router import requested_devices, route
from smarthome.api.main import create_app
from smarthome.control.policy import Actor
from smarthome.core.config import Settings
from smarthome.demo_home import HOME_ID as LEGACY_HOME_ID
from smarthome.demo_home import build_demo_home
from smarthome.domain.capabilities import CapabilityKind, Role
from smarthome.living_home import (
    DEVICE_SPECS,
    LIVING_GATEWAY_ID,
    LIVING_HOME_ID,
    LIVING_INITIAL_STATE,
    build_living_config,
    build_living_home,
    living_contract,
    validate_living_home,
)

ORIGIN = "https://home.example"
CONTRACT_FILE = (
    Path(__file__).resolve().parents[2] / "web" / "src" / "twin" / "livingHomeContract.json"
)


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "environment": "test",
        "dev_identity_enabled": True,
        "allowed_origins": (ORIGIN,),
        "living_home_enabled": True,
        "sim_latency_s": 0.02,
        **overrides,
    }
    return Settings(**values)  # type: ignore[arg-type]


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app(_settings()), base_url=ORIGIN) as c:
        yield c


def _owner_snapshot(client: TestClient, home_id: str = LIVING_HOME_ID):  # type: ignore[no-untyped-def]
    actor = Actor(user_id="user-owner", home_id=home_id, role=Role.OWNER)
    return snapshot(actor, client.app.state.control)


# ---- definition -----------------------------------------------------------------------------


def test_definition_passes_every_consistency_check() -> None:
    assert validate_living_home(build_living_home()) == []


def test_inventory_counts_follow_the_supported_capabilities() -> None:
    by_type = Counter(spec.type.value for spec in DEVICE_SPECS)
    assert by_type == {
        "light": 9,
        "curtain": 4,
        "tv": 1,
        "air_conditioner": 2,
        "fan": 1,
        "lock": 1,
        "sensor": 2,
    }
    assert len(DEVICE_SPECS) == 20


def test_every_device_is_simulated_and_never_reuses_a_legacy_identifier() -> None:
    config = build_living_home()
    legacy_ids = {device.id for device in build_demo_home()[2]}
    assert {g.kind for g in config.gateways} == {"simulator"}
    assert {g.id for g in config.gateways} == {LIVING_GATEWAY_ID}
    for device in config.devices:
        assert device.home_id == LIVING_HOME_ID
        assert device.gateway == LIVING_GATEWAY_ID
        assert device.id.startswith("lh-")
        assert device.id not in legacy_ids
        assert device.external_ref == f"sim.{device.id}"


def test_each_device_has_a_consistent_placement_and_attachment() -> None:
    config = build_living_home()
    rooms = {room.id: room for room in config.home.rooms}
    for device in config.devices:
        assert device.placement is not None
        assert device.placement.room_id == device.room_id == rooms[device.room_id].id
    attachments = [a for spec in DEVICE_SPECS for a in spec.attachments]
    assert len(attachments) == len(set(attachments))


def test_initial_simulated_values_are_valid_for_their_capabilities() -> None:
    devices = {device.id: device for device in build_living_home().devices}
    assert set(LIVING_INITIAL_STATE) == set(devices)
    for device_id, values in LIVING_INITIAL_STATE.items():
        for kind, value in values.items():
            capability = devices[device_id].capability(kind)
            assert capability is not None, f"{device_id} has no {kind}"
            assert capability.validate_value(value) is None, f"{device_id}.{kind}={value}"


def test_lock_starts_locked_and_unlocking_needs_confirmation() -> None:
    lock = next(d for d in build_living_home().devices if d.id == "lh-lock-front-door")
    cap = lock.capability(CapabilityKind.LOCK)
    assert cap is not None
    assert LIVING_INITIAL_STATE["lh-lock-front-door"] == {CapabilityKind.LOCK: "locked"}
    assert cap.requires_confirmation("unlocked") is True
    assert cap.requires_confirmation("locked") is False


def test_members_are_scoped_to_the_living_home() -> None:
    _config, members = build_living_config()
    assert {m.home_id for m in members} == {LIVING_HOME_ID}
    assert {m.role for m in members} == {Role.OWNER, Role.MEMBER, Role.GUEST}


# ---- configuration gate ---------------------------------------------------------------------


def test_the_living_home_is_off_by_default_and_the_legacy_home_is_unchanged() -> None:
    off = Settings(_env_file=None, environment="test", dev_identity_enabled=True)
    with TestClient(create_app(off), base_url=ORIGIN) as c:
        control = c.app.state.control
        assert LIVING_HOME_ID not in {home.id for home in control.homes.values()}
        assert LEGACY_HOME_ID in {home.id for home in control.homes.values()}


def test_enabling_the_living_home_keeps_the_legacy_home_and_its_devices(client: TestClient) -> None:
    control = client.app.state.control
    assert LEGACY_HOME_ID in {home.id for home in control.homes.values()}
    legacy = [d for d in control.devices.values() if d.home_id == LEGACY_HOME_ID]
    assert len(legacy) == 10
    assert all(d.gateway == "simulator" for d in legacy)


# ---- frontend contract ----------------------------------------------------------------------


def test_the_frontend_contract_file_matches_the_backend_definition() -> None:
    stored = json.loads(CONTRACT_FILE.read_text(encoding="utf-8"))
    assert stored == living_contract(), (
        "web/src/twin/livingHomeContract.json is out of date: regenerate it with "
        "`python -m smarthome.living_home > web/src/twin/livingHomeContract.json`"
    )


# ---- floor-aware routing --------------------------------------------------------------------


def test_floor_words_cover_the_ground_and_upper_floor() -> None:
    assert "tầng trệt" in floor_phrases("Tầng trệt", 0)
    assert "tầng trên" in floor_phrases("Tầng lầu", 1)
    assert "tầng lầu" in floor_phrases("Tầng lầu", 1)


def test_all_lights_on_the_ground_floor_exclude_the_upper_floor(client: TestClient) -> None:
    snap = _owner_snapshot(client)
    ground = {
        d.id
        for d in snap.devices
        if d.type.value == "light" and snap.room_floors[d.room_id] == "living-ground"
    }
    picked = requested_devices("Tắt tất cả đèn tầng trệt.", snap)
    assert picked == ground
    assert len(ground) == 5
    assert "lh-light-master-ceiling" not in picked


def test_all_lights_on_the_upper_floor_exclude_the_ground_floor(client: TestClient) -> None:
    snap = _owner_snapshot(client)
    picked = requested_devices("Tắt tất cả đèn tầng lầu.", snap)
    assert picked == {
        "lh-light-master-ceiling",
        "lh-light-master-bedside-a",
        "lh-light-master-bedside-b",
        "lh-light-bedroom2-bedside",
    }


def test_a_floor_word_alone_is_not_a_command(client: TestClient) -> None:
    snap = _owner_snapshot(client)
    assert requested_devices("Tắt tầng trệt.", snap) is None


@pytest.mark.parametrize(
    ("message", "expected_device"),
    [
        ("Bật TV phòng khách.", "lh-tv-living"),
        ("Đóng rèm phòng ngủ thứ hai.", "lh-curtain-bedroom2"),
        ("Đặt điều hòa phòng ngủ chính ở 25 độ.", "lh-ac-master"),
        ("Bật quạt phòng làm việc.", "lh-fan-study"),
    ],
)
def test_named_commands_resolve_to_one_device(
    client: TestClient, message: str, expected_device: str
) -> None:
    snap = _owner_snapshot(client)
    decision = route(message, ConversationContext(), snap)
    assert decision.kind == "plan", decision
    assert {step.device_id for step in decision.proposal.steps} == {expected_device}


def test_a_room_command_plans_every_light_in_that_room(client: TestClient) -> None:
    snap = _owner_snapshot(client)
    decision = route("Bật đèn phòng khách.", ConversationContext(), snap)
    assert decision.kind == "plan"
    assert {step.device_id for step in decision.proposal.steps} == {
        "lh-light-living-ceiling",
        "lh-light-living-floor",
    }


def test_a_light_request_without_a_room_asks_which_room(client: TestClient) -> None:
    """Nine lights in several rooms: the existing clarification applies, nothing is planned."""
    snap = _owner_snapshot(client)
    decision = route("Bật đèn.", ConversationContext(), snap)
    assert decision.kind == "clarify"
    assert decision.reason == "AMBIGUOUS_TARGET"
    assert decision.proposal is None


def test_the_legacy_home_keeps_its_room_routing() -> None:
    settings = Settings(
        _env_file=None, environment="test", dev_identity_enabled=True, allowed_origins=(ORIGIN,)
    )
    with TestClient(create_app(settings), base_url=ORIGIN) as c:
        snap = _owner_snapshot(c, LEGACY_HOME_ID)
        assert requested_devices("Bật đèn phòng khách.", snap) == {"dev-living-light"}


def test_a_floor_the_house_does_not_have_is_never_widened_to_the_whole_house() -> None:
    """Without a ground floor, "tầng trệt" must not silently mean every light in the house."""
    settings = Settings(
        _env_file=None, environment="test", dev_identity_enabled=True, allowed_origins=(ORIGIN,)
    )
    with TestClient(create_app(settings), base_url=ORIGIN) as c:
        snap = _owner_snapshot(c, LEGACY_HOME_ID)
        assert requested_devices("Tắt tất cả đèn tầng trệt.", snap) is None
        decision = route("Tắt tất cả đèn tầng trệt.", ConversationContext(), snap)
        assert decision.kind != "plan"


def test_an_unknown_floor_in_the_living_home_is_not_planned(client: TestClient) -> None:
    snap = _owner_snapshot(client)
    assert requested_devices("Tắt tất cả đèn tầng 3.", snap) is None
    decision = route("Tắt tất cả đèn tầng 3.", ConversationContext(), snap)
    assert decision.kind != "plan"


def test_provisioning_refuses_without_a_database() -> None:
    """Without a database there is nothing to provision: the command refuses instead of guessing."""
    from smarthome.persistence.seed import SeedRefusedError
    from smarthome.persistence.seed_living import seed_living_home

    settings = Settings(_env_file=None, environment="test")
    with pytest.raises(SeedRefusedError, match="SMARTHOME_DATABASE_URL"):
        asyncio.run(seed_living_home(settings))
