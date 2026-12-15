"""Vietnamese text helpers for the deterministic intent router (V5.0.3): normalisation and time.

Everything here is pure and rule-based. Nothing calls a model.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta

from smarthome.agent.context import Temporal

# Older and newer tone-mark placement both occur in typed Vietnamese ("hoà" and "hòa").
_TONE_VARIANTS = {
    "oà": "òa",
    "oá": "óa",
    "oả": "ỏa",
    "oã": "õa",
    "oạ": "ọa",
    "uỷ": "ủy",
    "uý": "úy",
    "uỳ": "ùy",
    "uỹ": "ũy",
    "uỵ": "ụy",
}
_SPACES = re.compile(r"\s+")
_PUNCT = re.compile(r"[\"“”'`!;…]+")


def normalize(text: str) -> str:
    """Lower case, NFC, one tone-mark convention, single spaces, no trailing full stop."""
    value = unicodedata.normalize("NFC", text).lower()
    for old, new in _TONE_VARIANTS.items():
        value = value.replace(old, new)
    value = _PUNCT.sub(" ", value)
    value = value.replace(",", " , ").replace("?", " ? ")
    value = _SPACES.sub(" ", value).strip()
    return value.rstrip(" .")


@dataclass(frozen=True)
class TimeExpression:
    temporal: Temporal
    # The text with the time expression removed, so its digits are not read as device values.
    rest: str


_CLOCK = re.compile(
    r"(?<!\d)(?P<h>\d{1,2})(?:\s*:\s*(?P<m1>\d{2})|\s*(?:h|giờ)(?![^\W\d])"
    r"(?:\s*(?P<m2>\d{1,2})(?:\s*phút)?|\s*(?P<half>rưỡi))?)(?!\s*(?:độ|%|phần trăm))"
)
# A period of the day, but not "độ sáng" (brightness) or "sáng hơn" / "tối hơn".
_PERIOD = re.compile(r"(?<!độ )\b(sáng|trưa|chiều|tối|đêm)\b(?!\s+hơn)")
_TOMORROW = re.compile(r"\b(ngày mai|sáng mai|trưa mai|chiều mai|tối mai|đêm mai|mai)\b")
_TODAY_FUTURE = re.compile(r"\b(tối nay|đêm nay|chiều nay|trưa nay|sáng nay|lát nữa|chút nữa)\b")
_RELATIVE = re.compile(r"\bsau\s+(?P<n>\d{1,3})\s*(?P<unit>phút|tiếng|giờ)\b")
# "một lát" alone means a while (a duration), not a later time: "ra ngoài một lát" (ADR 0015, 16.8).
_LATER = re.compile(r"\b(lát nữa|chút nữa|lúc khác|ít phút nữa)\b")
_AT_WORD = re.compile(r"\b(vào lúc|lúc|vào)\s*$|\b(vào lúc|lúc)\b(?=\s*(,|$))")
# An arrival clause. A subordinate trigger ("khi tôi sắp về") or "sẽ về" is always a later time.
_ARRIVAL_FUTURE = re.compile(
    r"\b(khi|lúc|trước khi)\s+(tôi|mình|em|anh|chị|bọn tôi|chúng tôi)?\s*(sắp\s+)?về\b"
    r"|\bsẽ\s+về\b"
)
# "Tôi sắp về đến cổng" alone has no clear time. It stays a future reading (advisory), unless the
# same wording carries an unambiguous immediate cue: then it is a request for now (H-01).
_ARRIVAL_SOON = re.compile(r"\bsắp\s+về\b")
_IMMEDIATE_CUE = re.compile(r"\bluôn nhé\b|\bngay bây giờ\b")


def _hour_24(hour: int, period: str | None) -> int | None:
    if not 0 <= hour <= 24:
        return None
    hour %= 24
    if period in ("chiều", "tối") and hour < 12:
        return hour + 12
    if period == "trưa" and hour < 5:
        return hour + 12
    if period == "đêm" and 6 <= hour < 12:
        return hour + 12
    return hour


def parse_time(text: str, now: datetime) -> TimeExpression | None:
    """Find a time expression in normalised ``text``. ``now`` is local household time.

    Any expression found means a future intent: the router never executes it immediately, even
    when the clock time has already passed today (then it most likely means tomorrow).
    """
    rest = text
    at: str | None = None
    day: str | None = None
    minutes: int | None = None
    found = False

    relative = _RELATIVE.search(rest)
    if relative:
        n = int(relative.group("n"))
        minutes = n if relative.group("unit") == "phút" else n * 60
        minutes = max(1, min(minutes, 7 * 24 * 60))
        rest = rest[: relative.start()] + rest[relative.end() :]
        found = True

    period: str | None = None
    clock = _CLOCK.search(rest)
    if clock:
        period_match = _PERIOD.search(rest)
        period = period_match.group(1) if period_match else None
        hour = _hour_24(int(clock.group("h")), period)
        minute_text = clock.group("m1") or clock.group("m2")
        minute = 30 if clock.group("half") else int(minute_text) if minute_text else 0
        if hour is not None and 0 <= minute < 60:
            at = f"{hour:02d}:{minute:02d}"
            rest = rest[: clock.start()] + rest[clock.end() :]
            found = True

    if _TOMORROW.search(rest):
        day = "tomorrow"
        found = True
    elif _TODAY_FUTURE.search(rest) or _LATER.search(rest):
        day = "today"
        found = True
    arrival_soon = _ARRIVAL_SOON.search(rest) and not _IMMEDIATE_CUE.search(rest)
    if _ARRIVAL_FUTURE.search(rest) or arrival_soon:
        found = True

    if not found:
        return None
    if at is not None and day is None:
        hour, minute = (int(part) for part in at.split(":"))
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        evening = target + timedelta(hours=12)
        if target <= now and period is None and 1 <= hour <= 11 and evening > now:
            # "7h tôi về" said at 15:00 means 19:00 today, not 07:00 tomorrow.
            at, day = f"{hour + 12:02d}:{minute:02d}", "today"
        else:
            day = "today" if target > now else "tomorrow"
    for pattern in (_TOMORROW, _TODAY_FUTURE, _LATER, _PERIOD, _AT_WORD):
        rest = pattern.sub(" ", rest)
    rest = _SPACES.sub(" ", rest).strip()
    return TimeExpression(Temporal(kind="future", at=at, day=day, in_minutes=minutes), rest)


def temporal_label(temporal: Temporal, now: datetime | None = None) -> str:
    """Vietnamese label: "19:00 hôm nay", "sau 30 phút", "khi bạn về"."""
    if temporal.kind == "now":
        return "ngay bây giờ"
    if temporal.in_minutes is not None:
        if now is not None:
            at = now + timedelta(minutes=temporal.in_minutes)
            return f"sau {temporal.in_minutes} phút (khoảng {at:%H:%M})"
        return f"sau {temporal.in_minutes} phút"
    if temporal.at is not None:
        day = {"today": "hôm nay", "tomorrow": "ngày mai"}.get(temporal.day or "", "")
        return f"{temporal.at} {day}".strip()
    if temporal.day == "tomorrow":
        return "ngày mai"
    return "sau này"
