"""Permission changes between confirmation and execution (ADR 0015, section 13.1).

A pending plan is bound to the actor who created it. These tests check the two permission cases
the lifecycle must refuse through the normal API: a creator whose role is reduced after approval,
and a user who is not the creator. Each refusal must send no device command.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.unit.test_plan_execution import (  # noqa: F401 - shared helpers and fixture
    BASE,
    GUEST,
    LIGHT_OFF,
    MEMBER,
    OWNER,
    _approve,
    _commands,
    _create,
    _execute,
    client,
)


def _set_role(client: TestClient, user_id: str, role: str) -> Any:  # noqa: F811
    return client.patch(f"{BASE}/members/{user_id}", json={"role": role}, headers=OWNER)


def test_a_member_downgraded_after_approval_cannot_execute_the_plan(client: TestClient) -> None:  # noqa: F811
    plan = _create(client, [LIGHT_OFF], user=MEMBER)
    assert _approve(client, plan, user=MEMBER).status_code == 200
    before = len(_commands(client))

    changed = _set_role(client, "user-member", "guest")
    if changed.status_code == 501:
        # Membership changes need PostgreSQL (SMARTHOME_DATABASE_URL): a skip, not a pass.
        pytest.skip("member role changes require PostgreSQL; verify on the release database")
    assert changed.status_code == 200, changed.text
    body = _execute(client, plan["plan_id"], user=MEMBER)

    assert body.status_code == 403, body.text
    assert len(_commands(client)) == before  # the refused run sent nothing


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
