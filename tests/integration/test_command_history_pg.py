"""Persisted command history over PostgreSQL: it survives a restart and stays inside its home.

Uses the same World/Api helpers as the authentication tests. Needs SMARTHOME_TEST_DATABASE_URL
(CI provides it).
"""

import time
from collections.abc import Iterator

import pytest
from auth_helpers import SECOND_HOME, Stack, add_second_home
from test_auth_api import LIGHT_ON, PASSWORDS, World, email_of

from smarthome.demo_home import HOME_ID

H = f"/api/v1/homes/{HOME_ID}"
TERMINAL = {"succeeded", "failed", "timed_out", "rejected"}


@pytest.fixture
def history_stack(stack: Stack) -> Iterator[Stack]:
    add_second_home(stack.dsn)
    for role in ("owner", "member", "guest"):
        stack.create_user(email_of(role), PASSWORDS[role], role)
    stack.create_user(email_of("other"), PASSWORDS["other"], "owner", home_id=SECOND_HOME)
    yield stack


def _wait_terminal(api, home: str, command_id: str) -> None:  # noqa: ANN001
    for _ in range(300):
        if api.get(f"/api/v1/homes/{home}/commands/{command_id}").json()["status"] in TERMINAL:
            return
        time.sleep(0.02)
    raise AssertionError("command did not finish")


def test_history_survives_a_restart_and_only_household_roles_can_read_it(
    history_stack: Stack,
) -> None:
    first = World(history_stack).start()
    try:
        owner = first.api("owner")
        resp = owner.post(f"{H}/commands", json=LIGHT_ON)
        assert resp.status_code == 202, resp.text
        command_id = resp.json()["id"]
        _wait_terminal(owner, HOME_ID, command_id)
    finally:
        first.stop()

    # A new application instance on the same database: nothing is kept in memory.
    second = World(history_stack).start()
    try:
        for role in ("owner", "member"):
            rows = second.api(role).get(f"{H}/commands?limit=50").json()
            assert command_id in [row["id"] for row in rows], role
            found = next(row for row in rows if row["id"] == command_id)
            assert found["device_id"] == LIGHT_ON["device_id"]
            assert found["status"] in TERMINAL
        # Household activity is not for guests: neither the list nor one command.
        guest = second.api("guest")
        assert guest.get(f"{H}/commands?limit=50").status_code == 403
        assert guest.get(f"{H}/commands/{command_id}").status_code == 403
    finally:
        second.stop()


def test_history_never_lists_another_homes_commands(history_stack: Stack) -> None:
    world = World(history_stack).start()
    try:
        other = world.api("other")
        resp = other.post(
            f"/api/v1/homes/{SECOND_HOME}/commands",
            json={**LIGHT_ON, "device_id": f"{SECOND_HOME}-dev-living-light"},
        )
        assert resp.status_code == 202, resp.text
        foreign_id = resp.json()["id"]
        _wait_terminal(other, SECOND_HOME, foreign_id)
        rows = world.api("owner").get(f"{H}/commands?limit=200").json()
        assert foreign_id not in [row["id"] for row in rows]
    finally:
        world.stop()
