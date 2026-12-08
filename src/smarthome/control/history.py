"""Query semantics of the paginated command history.

Filtering, sorting and paging happen in the store, never in the API process, so a long history is
never downloaded whole. Calendar boundaries ("today", "last 7 days", a custom date range) are
computed in the configured display timezone and converted to UTC before they reach the store,
because every stored timestamp is UTC.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from enum import StrEnum

from pydantic import BaseModel

from smarthome.control.commands import CommandRecord, CommandStatus
from smarthome.domain.models import Device

PAGE_SIZES = (10, 20, 50)
DEFAULT_PAGE_SIZE = 20
MAX_SEARCH_LENGTH = 80
MAX_ID_LENGTH = 128
MAX_CUSTOM_SPAN_DAYS = 366
# Escape character for LIKE patterns. "!" keeps the SQL free of backslash escaping.
LIKE_ESCAPE = "!"


class HistorySort(StrEnum):
    NEWEST = "newest"
    OLDEST = "oldest"


class HistoryRange(StrEnum):
    ALL = "all"
    TODAY = "today"
    LAST_7_DAYS = "last_7_days"  # the last seven calendar days, today included
    LAST_30_DAYS = "last_30_days"  # the last thirty calendar days, today included
    CUSTOM = "custom"  # both dates inclusive, in the display timezone


class HistoryQueryError(ValueError):
    """The parameters do not form a valid query. The route answers 422."""


@dataclass(frozen=True)
class CommandHistoryQuery:
    page: int
    page_size: int
    sort: HistorySort
    search: str | None  # trimmed; None means no text filter
    # Devices whose name contains the search text. They match even if the command id, the
    # capability and the value do not.
    search_device_ids: frozenset[str]
    status: CommandStatus | None
    # None means every device; an empty set matches nothing (for example an empty room).
    device_ids: frozenset[str] | None
    created_from: datetime | None  # inclusive, UTC
    created_to: datetime | None  # exclusive, UTC

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class CommandHistoryPage(BaseModel):
    items: list[CommandRecord]
    total: int
    page: int
    page_size: int
    total_pages: int
    # IANA zone that calendar filters were interpreted in; clients display times in it.
    timezone: str


def calendar_bounds(
    range_: HistoryRange,
    date_from: date | None,
    date_to: date | None,
    now: datetime,
    tz: tzinfo,
) -> tuple[datetime | None, datetime | None]:
    """UTC bounds ``[from, to)`` of a calendar range. ``None`` means unbounded on that side."""
    if range_ is not HistoryRange.CUSTOM and (date_from is not None or date_to is not None):
        raise HistoryQueryError("from and to are only allowed with range=custom")
    today = now.astimezone(tz).date()
    if range_ is HistoryRange.ALL:
        return None, None
    if range_ is HistoryRange.TODAY:
        return _start_of_day(today, tz), None
    if range_ is HistoryRange.LAST_7_DAYS:
        return _start_of_day(today - timedelta(days=6), tz), None
    if range_ is HistoryRange.LAST_30_DAYS:
        return _start_of_day(today - timedelta(days=29), tz), None
    if date_from is None or date_to is None:
        raise HistoryQueryError("range=custom needs both from and to")
    if date_from > date_to:
        raise HistoryQueryError("from must not be later than to")
    if (date_to - date_from).days + 1 > MAX_CUSTOM_SPAN_DAYS:
        raise HistoryQueryError(f"a custom range may span at most {MAX_CUSTOM_SPAN_DAYS} days")
    return _start_of_day(date_from, tz), _start_of_day(date_to + timedelta(days=1), tz)


def _start_of_day(day: date, tz: tzinfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(UTC)


def build_history_query(
    *,
    page: int,
    page_size: int,
    sort: HistorySort,
    search: str | None,
    status: CommandStatus | None,
    device_id: str | None,
    room_id: str | None,
    range_: HistoryRange,
    date_from: date | None,
    date_to: date | None,
    now: datetime,
    tz: tzinfo,
    devices: Sequence[Device],
) -> CommandHistoryQuery:
    if page_size not in PAGE_SIZES:
        raise HistoryQueryError(f"page_size must be one of {PAGE_SIZES}")
    for name, value in (("device_id", device_id), ("room_id", room_id)):
        if value is not None and len(value) > MAX_ID_LENGTH:
            raise HistoryQueryError(f"{name} may be at most {MAX_ID_LENGTH} characters")
    created_from, created_to = calendar_bounds(range_, date_from, date_to, now, tz)
    text = (search or "").strip() or None
    if text is not None and len(text) > MAX_SEARCH_LENGTH:
        raise HistoryQueryError(f"search may be at most {MAX_SEARCH_LENGTH} characters")
    needle = text.casefold() if text is not None else None
    search_device_ids = (
        frozenset(d.id for d in devices if needle in d.name.casefold()) if needle else frozenset()
    )
    return CommandHistoryQuery(
        page=page,
        page_size=page_size,
        sort=sort,
        search=text,
        search_device_ids=search_device_ids,
        status=status,
        device_ids=_device_filter(device_id, room_id, devices),
        created_from=created_from,
        created_to=created_to,
    )


def _device_filter(
    device_id: str | None, room_id: str | None, devices: Sequence[Device]
) -> frozenset[str] | None:
    allowed: frozenset[str] | None = None
    if device_id is not None:
        allowed = frozenset({device_id})
    if room_id is not None:
        in_room = frozenset(d.id for d in devices if d.room_id == room_id)
        allowed = in_room if allowed is None else allowed & in_room
    return allowed


def matches(record: CommandRecord, query: CommandHistoryQuery) -> bool:
    """The same predicate the SQL store applies. The in-memory store uses it directly."""
    if query.status is not None and record.status is not query.status:
        return False
    if query.device_ids is not None and record.device_id not in query.device_ids:
        return False
    if query.created_from is not None and record.created_at < query.created_from:
        return False
    if query.created_to is not None and record.created_at >= query.created_to:
        return False
    if query.search is None:
        return True
    needle = query.search.casefold()
    return (
        needle in record.id.casefold()
        or needle in record.capability.value.casefold()
        or needle in json.dumps(record.value).casefold()
        or record.device_id in query.search_device_ids
    )


def sort_key(record: CommandRecord) -> tuple[datetime, str]:
    return (record.created_at, record.id)


def escape_like(text: str) -> str:
    """Escape LIKE wildcards so the search text is matched literally."""
    return (
        text.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", LIKE_ESCAPE + "%")
        .replace("_", LIKE_ESCAPE + "_")
    )
