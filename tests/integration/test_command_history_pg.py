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


def test_paginated_history_filters_run_in_postgres(history_stack: Stack) -> None:
    """The SQL twin of the in-memory filters: ILIKE with a literal escape, the JSON value text,
    device sets, status, offsets and totals. Runs against the real table, across a restart."""
    world = World(history_stack).start()
    try:
        owner = world.api("owner")
        ids = []
        for index in range(3):
            resp = owner.post(
                f"{H}/commands",
                json={**LIGHT_ON, "value": index % 2 == 0},
                headers={"Idempotency-Key": f"pg-history-{index}"},
            )
            assert resp.status_code == 202, resp.text
            _wait_terminal(owner, HOME_ID, resp.json()["id"])
            ids.append(resp.json()["id"])
    finally:
        world.stop()

    restarted = World(history_stack).start()
    try:
        member = restarted.api("member")

        def history(**params: object) -> dict:
            body = member.get(f"{H}/command-history", params=params).json()
            assert "items" in body, body
            return body

        everything = history(page_size=10)
        assert everything["total"] == 3
        assert [row["id"] for row in everything["items"]] == list(reversed(ids))
        oldest = history(page_size=10, sort="oldest")
        assert [row["id"] for row in oldest["items"]] == ids

        # A literal percent sign must not act as a wildcard.
        assert history(q="%")["total"] == 0
        # "_" is literal: "on_off" contains it, but "o_" is not a substring of it.
        assert history(q="_")["total"] == 3
        assert history(q="o_")["total"] == 0
        assert history(q="n_")["total"] == 3
        # The JSON text of a boolean value is searchable.
        assert history(q="true")["total"] == 2
        assert history(q=ids[1])["items"][0]["id"] == ids[1]

        # Status counts must agree with what the rows themselves report.
        for status in {row["status"] for row in everything["items"]}:
            expected = sum(row["status"] == status for row in everything["items"])
            assert history(status=status)["total"] == expected
        assert history(device_id=LIGHT_ON["device_id"])["total"] == 3
        assert history(status="failed")["total"] == 0
        assert history(device_id="dev-missing")["total"] == 0

        paged = history(page_size=10, page=1, room_id="room-living")
        assert paged["total"] == 3
        assert paged["total_pages"] == 1
        assert member.get(f"{H}/command-history", params={"page_size": 15}).status_code == 422
        assert history(range="today")["total"] == 3
    finally:
        restarted.stop()


def test_history_corroborates_plan_and_scene_after_restart(history_stack: Stack) -> None:
    """The saved step links remain usable after the in-process services are recreated."""
    world = World(history_stack).start()
    try:
        owner, member = world.api("owner"), world.api("member")
        planned = member.post(f"{H}/plans", json={"message": "bật đèn phòng khách"})
        assert planned.status_code == 200, planned.text
        plan = planned.json()
        assert plan["route"] == "deterministic" and plan["status"] == "ready"
        plan_url = f"{H}/plans/{plan['plan_id']}"
        approved = member.post(f"{plan_url}/approve", json={"digest": plan["digest"]})
        assert approved.status_code == 200, approved.text
        executed = member.post(f"{plan_url}/execute")
        assert executed.status_code == 200, executed.text
        plan_command = executed.json()["results"][0]["command_id"]
        assert plan_command is not None

        scene = owner.post(
            f"{H}/scenes",
            json={
                "name": "History verification",
                "steps": [{**LIGHT_ON, "value": False}],
            },
        )
        assert scene.status_code == 201, scene.text
        started = member.post(f"{H}/scenes/{scene.json()['id']}/runs")
        assert started.status_code == 202, started.text
        run_id = started.json()["id"]
        for _ in range(300):
            run = member.get(f"{H}/scene-runs/{run_id}").json()
            if run["status"] != "running":
                break
            time.sleep(0.02)
        assert run["status"] == "succeeded", run
        scene_command = run["steps"][0]["command_id"]
        assert scene_command is not None
    finally:
        world.stop()

    restarted = World(history_stack).start()
    try:
        for role in ("owner", "member"):
            response = restarted.api(role).get(f"{H}/command-history")
            assert response.status_code == 200, response.text
            items = {row["id"]: row for row in response.json()["items"]}
            assert items[plan_command]["source"] == "assistant_plan"
            assert items[scene_command]["source"] == "scene"
            for cmd in (plan_command, scene_command):
                assert {"session_binding", "plan_id", "scene_name"}.isdisjoint(items[cmd])
        assert restarted.api("guest").get(f"{H}/command-history").status_code == 403
    finally:
        restarted.stop()
