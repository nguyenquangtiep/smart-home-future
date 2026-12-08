"""Query semantics of the paginated command history: calendar bounds, validation, matching,
sorting and paging. The store here is the in-memory one; the SQL twin is covered on PostgreSQL."""

import asyncio
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from smarthome.control.commands import CommandRecord, CommandStatus, Origin
from smarthome.control.history import (
    CommandHistoryQuery,
    HistoryQueryError,
    HistoryRange,
    HistorySort,
    build_history_query,
    calendar_bounds,
    escape_like,
    matches,
)
from smarthome.demo_home import HOME_ID, build_demo_home
from smarthome.domain.capabilities import CapabilityKind
from smarthome.persistence.memory import MemoryCommandStore

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
NOW = datetime(2026, 12, 8, 0, 30, tzinfo=HCM)  # 2026-12-07 17:30 UTC, still 8 Dec in Vietnam
_HOME, _MEMBERS, DEVICES = build_demo_home()


def _local_midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=HCM).astimezone(UTC)


def _query(**overrides: object) -> CommandHistoryQuery:
    values: dict[str, object] = {
        "page": 1,
        "page_size": 20,
        "sort": HistorySort.NEWEST,
        "search": None,
        "status": None,
        "device_id": None,
        "room_id": None,
        "range_": HistoryRange.ALL,
        "date_from": None,
        "date_to": None,
        "now": NOW,
        "tz": HCM,
        "devices": DEVICES,
    }
    values.update(overrides)
    return build_history_query(**values)  # type: ignore[arg-type]


def _record(record_id: str, created_at: datetime, **overrides: object) -> CommandRecord:
    values: dict[str, object] = {
        "id": record_id,
        "home_id": HOME_ID,
        "device_id": DEVICES[0].id,
        "capability": CapabilityKind.ON_OFF,
        "value": True,
        "actor_id": "user-member",
        "origin": Origin.UI,
        "status": CommandStatus.SUCCEEDED,
        "created_at": created_at,
        "updated_at": created_at,
    }
    values.update(overrides)
    return CommandRecord(**values)


# --- calendar bounds (display timezone) -------------------------------------------------------


def test_today_starts_at_local_midnight_not_utc_midnight() -> None:
    start, end = calendar_bounds(HistoryRange.TODAY, None, None, NOW, HCM)
    assert start == _local_midnight(date(2026, 12, 8))
    assert start == datetime(2026, 12, 7, 17, 0, tzinfo=UTC)
    assert end is None


def test_today_boundary_follows_the_display_timezone() -> None:
    just_before = _record("c-before", datetime(2026, 12, 7, 16, 59, tzinfo=UTC))  # 23:59 on 7 Dec
    just_after = _record("c-after", datetime(2026, 12, 7, 17, 0, tzinfo=UTC))  # 00:00 on 8 Dec
    query = _query(range_=HistoryRange.TODAY)
    assert not matches(just_before, query)
    assert matches(just_after, query)


def test_last_seven_and_thirty_days_include_today() -> None:
    seven, _ = calendar_bounds(HistoryRange.LAST_7_DAYS, None, None, NOW, HCM)
    thirty, _ = calendar_bounds(HistoryRange.LAST_30_DAYS, None, None, NOW, HCM)
    assert seven == _local_midnight(date(2026, 12, 2))
    assert thirty == _local_midnight(date(2026, 11, 9))


def test_custom_range_is_inclusive_of_both_dates() -> None:
    start, end = calendar_bounds(
        HistoryRange.CUSTOM, date(2026, 12, 1), date(2026, 12, 3), NOW, HCM
    )
    assert start == _local_midnight(date(2026, 12, 1))
    assert end == _local_midnight(date(2026, 12, 4))  # exclusive upper bound


def test_custom_range_upper_bound_is_exclusive() -> None:
    query = _query(
        range_=HistoryRange.CUSTOM, date_from=date(2026, 12, 1), date_to=date(2026, 12, 3)
    )
    last_moment = _record("c-last", datetime(2026, 12, 3, 16, 59, 59, tzinfo=UTC))  # 23:59:59
    next_day = _record("c-next", datetime(2026, 12, 3, 17, 0, tzinfo=UTC))  # 00:00 on 4 Dec
    assert matches(last_moment, query)
    assert not matches(next_day, query)


@pytest.mark.parametrize(
    ("range_", "date_from", "date_to"),
    [
        (HistoryRange.CUSTOM, date(2026, 12, 3), date(2026, 12, 1)),  # from after to
        (HistoryRange.CUSTOM, date(2026, 12, 1), None),  # missing to
        (HistoryRange.CUSTOM, None, None),  # missing both
        (HistoryRange.ALL, date(2026, 12, 1), None),  # dates without custom range
        (HistoryRange.TODAY, None, date(2026, 12, 1)),
        (HistoryRange.CUSTOM, date(2025, 1, 1), date(2026, 12, 31)),  # more than 366 days
    ],
)
def test_invalid_date_combinations_are_refused(
    range_: HistoryRange, date_from: date | None, date_to: date | None
) -> None:
    with pytest.raises(HistoryQueryError):
        calendar_bounds(range_, date_from, date_to, NOW, HCM)


# --- parameter validation ----------------------------------------------------------------------


@pytest.mark.parametrize("page_size", [5, 15, 100])
def test_page_size_must_be_one_of_the_offered_sizes(page_size: int) -> None:
    with pytest.raises(HistoryQueryError):
        _query(page_size=page_size)


def test_search_is_trimmed_and_blank_search_means_no_filter() -> None:
    assert _query(search="  c-1  ").search == "c-1"
    assert _query(search="   ").search is None


def test_search_longer_than_the_limit_is_refused() -> None:
    with pytest.raises(HistoryQueryError):
        _query(search="x" * 81)


def test_device_name_search_resolves_matching_devices_case_insensitively() -> None:
    target = DEVICES[0]
    word = target.name.split()[0].upper()
    query = _query(search=word)
    assert target.id in query.search_device_ids


def test_room_filter_selects_the_devices_of_that_room() -> None:
    query = _query(room_id="room-living")
    living = {d.id for d in DEVICES if d.room_id == "room-living"}
    assert living
    assert query.device_ids == frozenset(living)


def test_room_without_devices_matches_nothing() -> None:
    assert _query(room_id="room-missing").device_ids == frozenset()


def test_device_and_room_filters_combine_as_intersection() -> None:
    bedroom_device = next(d for d in DEVICES if d.room_id == "room-bedroom")
    query = _query(device_id=bedroom_device.id, room_id="room-living")
    assert query.device_ids == frozenset()


def test_offset_is_zero_based_from_the_page_number() -> None:
    assert _query(page=1, page_size=10).offset == 0
    assert _query(page=3, page_size=20).offset == 40


# --- matching ----------------------------------------------------------------------------------


def test_status_and_device_filters_exclude_other_rows() -> None:
    record = _record("c-1", datetime(2026, 12, 7, 12, tzinfo=UTC))
    assert matches(record, _query(status=CommandStatus.SUCCEEDED))
    assert not matches(record, _query(status=CommandStatus.FAILED))
    assert not matches(record, _query(device_id=DEVICES[-1].id))


def test_search_matches_id_capability_value_or_device_name() -> None:
    record = _record("cmd-abc-123", datetime(2026, 12, 7, 12, tzinfo=UTC), value=False)
    assert matches(record, _query(search="ABC-123"))  # command id, case-insensitive
    assert matches(record, _query(search="on_off"))  # capability
    assert matches(record, _query(search="false"))  # value
    assert not matches(record, _query(search="thermostat-nope"))
    named = _query(search=DEVICES[0].name.split()[0])
    assert matches(_record("c-2", datetime(2026, 12, 7, 12, tzinfo=UTC)), named)


def test_escape_like_makes_wildcards_literal() -> None:
    assert escape_like("50%_off!") == "50!%!_off!!"


# --- memory store: ordering, paging, totals, household isolation -------------------------------


def _seeded_store() -> MemoryCommandStore:
    store = MemoryCommandStore()
    base = datetime(2026, 12, 7, 10, tzinfo=UTC)
    for minute in range(12):
        record = _record(f"c-{minute}", base.replace(minute=minute))
        store._commands[record.id] = record  # test seeding, bypasses the command lifecycle
    other = _record("c-other", base, home_id="home-other")
    store._commands[other.id] = other
    return store


def test_newest_first_pages_with_total_and_only_this_home() -> None:
    store = _seeded_store()
    records, total = asyncio.run(store.query_for_home(HOME_ID, _query(page=2, page_size=10)))
    assert total == 12  # the other home's row is not counted
    assert [r.id for r in records] == ["c-1", "c-0"]


def test_oldest_first_reverses_the_order_deterministically() -> None:
    store = _seeded_store()
    records, total = asyncio.run(
        store.query_for_home(HOME_ID, _query(sort=HistorySort.OLDEST, page_size=10))
    )
    assert total == 12
    assert [r.id for r in records] == [f"c-{minute}" for minute in range(10)]


def test_identical_timestamps_are_ordered_by_id() -> None:
    store = MemoryCommandStore()
    same = datetime(2026, 12, 7, 10, tzinfo=UTC)
    for record_id in ("c-b", "c-a", "c-c"):
        store._commands[record_id] = _record(record_id, same)
    newest, _ = asyncio.run(store.query_for_home(HOME_ID, _query(page_size=10)))
    oldest, _ = asyncio.run(
        store.query_for_home(HOME_ID, _query(page_size=10, sort=HistorySort.OLDEST))
    )
    assert [r.id for r in newest] == ["c-c", "c-b", "c-a"]
    assert [r.id for r in oldest] == ["c-a", "c-b", "c-c"]


def test_page_beyond_the_end_is_empty_but_keeps_the_total() -> None:
    store = _seeded_store()
    records, total = asyncio.run(store.query_for_home(HOME_ID, _query(page=9, page_size=10)))
    assert records == []
    assert total == 12
