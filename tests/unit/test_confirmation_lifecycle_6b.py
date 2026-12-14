"""Permission changes between confirmation and execution (ADR 0015, section 13.1).

A pending plan is bound to the actor who created it. These tests check the two permission cases
the lifecycle must refuse through the normal API: a creator whose role is reduced after approval,
and a user who is not the creator. Each refusal must send no device command.
"""

import asyncio
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_plan_execution import (  # noqa: F401 - shared helpers and fixture
    BASE,
    GUEST,
    LIGHT_OFF,
    MEMBER,
    MODEL_PATH,
    ORIGIN,
    OWNER,
    _approve,
    _commands,
    _create,
    _execute,
    client,
)


def _set_role(client: TestClient, user_id: str, role: str) -> Any:  # noqa: F811
    return client.patch(f"{BASE}/members/{user_id}", json={"role": role}, headers=OWNER)


@pytest.fixture
def pg_client(pg_dsn: str) -> Iterator[TestClient]:
    """The plan-execution app of ``client``, on a fresh migrated PostgreSQL database.

    Membership changes need a database. The synthetic demo home and its three demo members are
    seeded first. Without PostgreSQL, ``pg_dsn`` skips this test. With
    SMARTHOME_REQUIRE_POSTGRES=1 it fails instead.
    """
    from smarthome.api.main import create_app
    from smarthome.core.config import Settings
    from smarthome.persistence.seed import seed_demo

    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=pg_dsn,
        dev_identity_enabled=True,
        **MODEL_PATH,
        allowed_origins=(ORIGIN,),
        sim_latency_s=0.02,
        verify_timeout_s=0.3,
        dispatch_timeout_s=0.1,
    )
    asyncio.run(seed_demo(settings))
    with TestClient(create_app(settings), base_url=ORIGIN) as c:
        yield c


def test_a_member_downgraded_after_approval_cannot_execute_the_plan(
    pg_client: TestClient,
) -> None:
    plan = _create(pg_client, [LIGHT_OFF], user=MEMBER)
    assert _approve(pg_client, plan, user=MEMBER).status_code == 200
    before = len(_commands(pg_client))

    changed = _set_role(pg_client, "user-member", "guest")
    if changed.status_code == 501:
        # This fixture always provisions a database, so 501 means broken wiring: fail, do not skip.
        pytest.fail(f"membership change returned 501 on PostgreSQL: {changed.text}")
    assert changed.status_code == 200, changed.text
    body = _execute(pg_client, plan["plan_id"], user=MEMBER)

    assert body.status_code == 403, body.text
    assert len(_commands(pg_client)) == before  # the refused run sent nothing


def test_a_guest_cannot_approve_a_member_pending_plan(client: TestClient) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    before = len(_commands(client))

    response = _approve(client, plan, user=GUEST)

    assert response.status_code in (403, 404), response.text
    assert len(_commands(client)) == before


def test_another_member_cannot_execute_my_approved_plan(client: TestClient) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    assert _approve(client, plan, user=MEMBER).status_code == 200
    before = len(_commands(client))

    response = _execute(client, plan["plan_id"], user=OWNER)

    # Only the creator runs a plan it approved; the owner's own plan rules do not transfer it.
    assert response.status_code in (403, 404), response.text
    assert len(_commands(client)) == before
