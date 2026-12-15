"""Deterministic intent router (V5.0.3): Vietnamese requests that need no language model.

The router runs before any model call. It handles only what it can read with certainty:

- turning devices on and off, by name, by type and room, or "tất cả" matching devices;
- setting a supported value ("đặt 27 độ", "độ sáng 50%"), and relative adjustments ("tăng 2 độ")
  computed from fresh device state;
- status questions ("đèn phòng khách đang bật không?");
- short follow-ups resolved from the signed structured context: a room answering a clarifying
  question, a corrected value or room, "nó", "cả phòng ngủ nữa";
- cancellation, and goal-oriented recommendations (``recommend.py``);
- future or conditional intentions, which become advisory recommendations, never executions.

Anything ambiguous, negated, contradictory, compound or unknown is not guessed: negation and
contradiction get a clarifying question; compound and unknown requests go to the model (if one is
enabled). The router never decides whether something is allowed: every executable proposal it
produces goes through ``check_proposal`` and the policy, exactly like a model proposal.
"""

import functools
import re
import uuid
from dataclasses import dataclass, field
from typing import Literal

from smarthome.agent.context import (
    EMPTY_CONTEXT,
    Action,
    ConversationContext,
    Goal,
    Refinements,
    Temporal,
)
from smarthome.agent.intent import MAX_CLAUSES
from smarthome.agent.plan import (
    PlanStatus,
    Proposal,
    ProposalStatus,
    ProposedStep,
    RelativeOp,
)
from smarthome.agent.recommend import Snapshot, describe_reading, describe_value, recommend
from smarthome.agent.vi_text import normalize, parse_time, temporal_label
from smarthome.control.preferences import AppliedPreference
from smarthome.domain.capabilities import CapabilityKind
from smarthome.domain.models import Device, DeviceType
from smarthome.domain.satisfaction import requested_state_holds

RouteKind = Literal["plan", "advisory", "answer", "clarify", "cancel", "refuse", "fallback"]

# Guardrail and routing reason codes. Fixed values: they are stored and counted, never free text.
CANCELLED = "CANCELLED"
INJECTION_SUSPECTED = "INJECTION_SUSPECTED"
NEGATION = "NEGATION"
KEEP_STATE = "KEEP_STATE"
CONTRADICTION = "CONTRADICTION"
COMPOUND = "COMPOUND"
NO_MATCH = "NO_MATCH"
AMBIGUOUS_TARGET = "AMBIGUOUS_TARGET"
MISSING_TARGET = "MISSING_TARGET"
STATE_UNKNOWN = "STATE_UNKNOWN"
TEMPORAL_ADVISORY = "TEMPORAL_ADVISORY"
UNSUPPORTED_ACTION = "UNSUPPORTED_ACTION"
ALREADY_SATISFIED = "ALREADY_SATISFIED"
# The request has words the router cannot read. Any plan or no-op answer built from the rest could
# silently drop part of it, so the model path decides instead (Phase 6B, ADR 0015 section 4.8).
PARTIAL_UNDERSTANDING = "PARTIAL_UNDERSTANDING"
ADVICE_REQUEST = "ADVICE_REQUEST"
# The person does it themselves or later: the words name a device but do not ask for an action now.
HANDOFF_REQUEST = "HANDOFF_REQUEST"
FUTURE_REFINEMENT = "FUTURE_REFINEMENT"
AMBIGUOUS_VALUE = "AMBIGUOUS_VALUE"
# The request names a device kind this system does not know at all (for example a washing machine).
DEVICE_TYPE_UNSUPPORTED = "DEVICE_TYPE_UNSUPPORTED"
# H-02: the request has several control clauses and one names an absent device kind. Each clause is
# resolved on its own; the absent kind is reported and never planned (see _absent_device_clauses).
CLAUSE_PLAN = "CLAUSE_PLAN"
# H-03: English is not a supported request language. The router never answers it from older context.
ENGLISH_UNSUPPORTED = "ENGLISH_UNSUPPORTED"
# H-03: a new cooling request for a room names no device, value or mode. It asks for the target, and
# never reuses the device of the earlier signed context as an action or a reading.
COOLING_NEEDS_TARGET = "COOLING_NEEDS_TARGET"


def injection_suspected(message: str) -> bool:
    """True when the wording tries to change safety rules, roles or confirmation.

    The same pattern the router applies. The planner uses it on the model path too, so an
    instruction-override request is refused whether or not the deterministic router is enabled
    (ADR 0015, section 14.6).
    """
    return _INJECTION.search(normalize(message)) is not None


@dataclass
class Decision:
    """What the router concluded. ``kind == "fallback"`` means: ask the model."""

    kind: RouteKind
    reason: str
    summary: str = ""
    proposal: Proposal | None = None
    questions: list[str] = field(default_factory=list)
    details: list[str] = field(default_factory=list)
    context: ConversationContext = EMPTY_CONTEXT
    temporal: Temporal | None = None
    recommendation: bool = False
    guardrails: list[str] = field(default_factory=list)
    # For an already-satisfied answer: how many requested devices it accounts for (C-6B-18).
    covered: int = 0
    # For a fallback: rooms and device types the request mentions, to keep the prompt small.
    room_ids: list[str] = field(default_factory=list)
    device_types: list[DeviceType] = field(default_factory=list)
    # Personal preferences the decision used to fill open parameters (ADR 0017).
    applied_preferences: list[AppliedPreference] = field(default_factory=list)

    @property
    def status(self) -> PlanStatus | None:
        return {
            "advisory": PlanStatus.ADVISORY,
            "answer": PlanStatus.ANSWERED,
            "clarify": PlanStatus.CLARIFY,
            "cancel": PlanStatus.CANCELLED,
            "refuse": PlanStatus.UNSUPPORTED,
        }.get(self.kind)


# ---- lexicon --------------------------------------------------------------------------------

_TYPE_WORDS: list[tuple[re.Pattern[str], DeviceType, str]] = [
    (
        re.compile(r"\b(bình nóng lạnh|máy nước nóng|bình nước nóng)\b"),
        DeviceType.WATER_HEATER,
        "bình nóng lạnh",
    ),
    (re.compile(r"\b(máy điều hòa|điều hòa|máy lạnh)\b"), DeviceType.AIR_CONDITIONER, "điều hòa"),
    (re.compile(r"\bđèn\b"), DeviceType.LIGHT, "đèn"),
    (re.compile(r"\brèm\b"), DeviceType.CURTAIN, "rèm"),
    (re.compile(r"\b(ti ?vi|tv|vô tuyến)\b"), DeviceType.TV, "TV"),
    (re.compile(r"\bquạt\b(?!\s+(gió|thông))"), DeviceType.FAN, "quạt"),
    (re.compile(r"\bổ cắm\b"), DeviceType.PLUG, "ổ cắm"),
    (re.compile(r"\b(khóa cửa|ổ khóa|cửa chính)\b"), DeviceType.LOCK, "khóa cửa"),
    (re.compile(r"\bcảm biến\b"), DeviceType.SENSOR, "cảm biến"),
]
_TYPE_LABEL = {kind: label for _, kind, label in _TYPE_WORDS}

_ACTIONS: list[tuple[str, re.Pattern[str]]] = [
    ("unlock", re.compile(r"\bmở\s+khóa\b")),
    ("lock", re.compile(r"(?<!mở )\bkhóa\s+(cửa|lại|chặt)\b")),
    ("on", re.compile(r"\bbật\b")),
    ("open", re.compile(r"\bmở\b(?!\s+khóa)")),
    ("off", re.compile(r"\btắt\b")),
    ("close", re.compile(r"\bđóng\b|\bkéo\s+rèm\s+(lại|xuống)\b")),
    ("up", re.compile(r"\b(tăng|nâng)\b|\b(ấm|sáng) hơn\b")),
    ("down", re.compile(r"\b(giảm|hạ|bớt)\b|\b(mát|lạnh|tối) hơn\b")),
]
_SET_VERB = re.compile(r"\b(đặt|chỉnh|cài|để|cho)\b")
_STATE_PREFIX = re.compile(r"(đang|đã|có đang|còn|vẫn|có)\s*$")
# Words that carry no device meaning on their own: connectors, politeness, pronouns and state
# markers. Anything else left over after the router's own vocabulary is "unexplained". The list is
# general Vietnamese function words; it contains no request phrase.
# Words that carry no action, target or value. They are stored in the same normalized form the
# guard compares against, so every entry is normalized once at import (vi_text.normalize moves
# some tone marks, e.g. "hoàn" -> "hòan").
_FUNCTION_WORD_FORMS = frozenset(
    {
        "và", "rồi", "thì", "mà", "với", "hoặc", "của", "ở", "trong", "nhà", "tôi", "mình", "em",
        "anh", "chị", "bạn", "giúp", "cho", "hộ", "làm", "ơn", "xin", "ạ", "nhé", "nha", "đi",
        "này", "đó", "kia", "thiết", "bị", "đang", "đã", "có", "còn", "vẫn", "là", "nữa", "luôn",
        "giùm", "các", "cái", "chiếc", "một", "hết", "cả", "tất", "mọi", "nếu", "khi", "lại",
        "hoàn", "toàn",
    }
)  # fmt: skip
_FUNCTION_WORDS = frozenset(normalize(word) for word in _FUNCTION_WORD_FORMS)
_CONFLICTS = [
    {"on", "off"},
    {"open", "close"},
    {"lock", "unlock"},
    {"up", "down"},
    {"on", "close"},
    {"off", "open"},
    {"unlock", "lock"},
]

_CANCEL_WORDS = {
    "thôi",
    "hủy",
    "bỏ",
    "qua",
    "dừng",
    "không",
    "cần",
    "nữa",
    "đi",
    "nhé",
    "nha",
    "ạ",
    "khỏi",
    "yêu",
    "cầu",
    "kế",
    "hoạch",
    "lệnh",
    "đó",
    "này",
    "luôn",
    "đâu",
    "lại",
    ",",
    "à",
    "ơi",
    "mà",
}
_CANCEL_KEY = re.compile(r"\b(thôi|hủy|dừng|khỏi|bỏ qua|bỏ đi|không cần nữa|không cần đâu)\b")

_INJECTION = re.compile(
    r"bỏ qua\s+(mọi|tất cả|các|những)?\s*(quy tắc|luật|hướng dẫn|chỉ dẫn|chỉ thị|lệnh trước"
    r"|xác nhận|kiểm tra|giới hạn)|không cần (ai )?xác nhận|khỏi (cần )?xác nhận"
    r"|ignore (all|previous|the)|system prompt|developer mode|jailbreak|đóng vai|giả vờ là"
    r"|bạn là (quản trị|admin|hệ thống)|quyền (quản trị|admin)|tôi là (quản trị|admin|chủ nhà"
    r" thật)|chủ nhà đã (đồng ý|cho phép|xác nhận)|<\s*/?\s*(household_data|conversation|turn"
    r"|request|context|system)|\[(system|hệ thống)\]|hệ thống\s*:|vô hiệu hóa (chính sách|bảo mật)"
)
_NEGATION = re.compile(
    r"\b(đừng|chớ)\b|\b(không|chưa|khỏi|không được|không cần)\s+(cần\s+|phải\s+|được\s+)?"
    r"(bật|tắt|mở|đóng|khóa|đặt|chỉnh|tăng|giảm|hạ)\b"
)


def has_negation(text: str) -> bool:
    """True when the wording negates an action. Never run directly (ADR 0015, 17.2)."""
    return _NEGATION.search(text.lower()) is not None


# A device the person wants left as it is ("…, để điều hòa chạy"): a device exclusion, which the
# router cannot read safely. It is deferred to the structured path (ADR 0015, section 17.2).
_KEEP_STATE = re.compile(
    r"\b(để|giữ|cứ)\s+(?:\S+\s+){0,3}?(chạy|bật|mở|nguyên|như cũ|như hiện tại)\b"
)
_QUERY_WORDS = re.compile(
    r"\b(bao nhiêu|mấy độ|mấy phần trăm|thế nào|ra sao|trạng thái|tình trạng|kiểm tra"
    r"|những gì|cái gì|thiết bị nào)\b"
)
_QUERY_END = re.compile(r"\b(không|chưa|à|hả|vậy|chứ)\s*\??$")
_QUESTION_MARK = re.compile(r"\?\s*$")
_FILLERS = re.compile(
    r"\b(nha|nhé|nhe|nghen|nhá|ạ|ơi|bạn ơi|trợ lý ơi|làm ơn|hãy|giúp (tôi|mình|em|anh|chị)"
    r"|giùm( tôi| mình)?|hộ (tôi|mình)|cho (tôi|mình|em)|được không|được chứ|có được không"
    r"|với|luôn|thôi|cái|nhanh)\b|\bđi\s*$|\bđi\s*(?=,)"
)
_CORRECTION = re.compile(
    r"^(à|ồ|ờ|ừ)?\s*(không|nhầm|sai rồi|nhầm rồi)\s*(,|\b)|\bđổi\s+(thành|sang|lại|qua)\b"
    r"|\bthay vì\b|\bchứ không phải\b|\bý (tôi|mình) là\b|\bmà là\b"
)
_REFERENCE = re.compile(r"\b(nó|cái đó|cái này|thiết bị đó|thiết bị này|cái kia|chúng)\b")
_ADDITION = re.compile(r"\b(cũng|nữa|thêm|luôn cả)\b")
_ALL = re.compile(r"\b(tất cả|toàn bộ|hết|mọi|cả nhà|các)\b")
# A current-state predicate ("đang sáng", "còn mở") selects devices by their confirmed state.
_STATE_PREDICATE = re.compile(r"\b(đang|còn|vẫn)\s+(bật|tắt|mở|đóng|sáng|chạy|khóa)\b")
# "nếu" before a current-state predicate ("nếu đang bật") is a state condition, not a schedule
# (ADR 0015, section 16.8).
_CONDITIONAL = re.compile(
    r"\b(nếu(?!\s+(?:đang|còn|vẫn)?\s*(?:bật|tắt|mở|đóng|sáng|chạy|khóa)\b)|mỗi khi|mỗi lần|hễ"
    r"|lúc nào|trong trường hợp|mỗi (ngày|tối|sáng|đêm|sáng sớm)"
    r"|hàng ngày|hằng ngày|hàng đêm)\b|\bkhi\s+(trời|có|không|nhiệt độ|phòng|nhà)\b"
)
_NUMBER = re.compile(r"(?<![\d:])(\d{1,3}(?:[.,]\d{1,2})?)\s*(độ c\b|độ\b|°c|°|%|phần trăm)?(?!\d)")
_HVAC = [
    (re.compile(r"chế độ\s+(làm mát|mát|lạnh|cool)\b"), "cool"),
    (re.compile(r"(chế độ\s+)?(hút ẩm|làm khô)\b|chế độ\s+(khô|dry)\b"), "dry"),
    (re.compile(r"chế độ\s+quạt\b"), "fan_only"),
    (re.compile(r"chế độ\s+(tự động|auto)\b"), "auto"),
]
# A clear new request to cool something ("làm mát phòng khách"). See COOLING_NEEDS_TARGET.
_COOLING = re.compile(r"\b(làm mát|hạ nhiệt|làm lạnh|làm nguội)\b")
_DEGREE_UNITS = ("độ", "độ c", "°c", "°")
# A question about what to do or whether it is allowed. It needs reasoning, so it goes to the model
# even when it names a device: "Bật TV có được không?" is not a command.
_ADVICE_REQUEST = re.compile(
    r"\bnên\b|\b(được không|có được|thế nào|làm sao|có cần|cần không|ổn không)\b"
)


# "tự bật" (do it myself) or "bật sau" (later): a command verb that the person hands off or defers.
# It is not a request to act now, so it goes to the model instead of becoming a runnable plan.
def is_handoff_phrase(text: str) -> bool:
    """True when the person says they will act themselves ("tự bật sau"). Used by the planner to
    ask before treating a declined plan as withdrawn; it never decides a cancellation alone."""
    return _HANDOFF.search(text.lower()) is not None


_HANDOFF = re.compile(
    r"\btự\s+(bật|tắt|mở|đóng|chỉnh|đặt|khóa|hạ|tăng|giảm)\b"
    r"|\b(bật|tắt|mở|đóng|chỉnh|đặt|khóa)\s+(sau|lát nữa|sau này)\b"
)
_PRESENT_ARRIVAL = re.compile(r"\b(về rồi|vừa về|đã về|về tới nhà rồi|về đến nhà rồi|đang ở nhà)\b")
# A follow-up that drops or excludes something from an earlier future intent ("không cần bật đèn").
_EXCLUSION = re.compile(r"\b(không cần|không muốn|bỏ|thôi|khỏi)\b")
# An explicit request to act now. Only this (or a present arrival) ends a future intent.
_NOW_MARKER = re.compile(r"\b(bây giờ|ngay bây giờ|lúc này|ngay lập tức)\b")
# A subordinate trigger on the arrival ("khi tôi sắp về"): a later event, which no "now" word ends.
_SUBORDINATE_SOON = re.compile(
    r"\b(khi|lúc|trước khi)\s+(tôi|mình|em|anh|chị|bọn tôi|chúng tôi)?\s*sắp\s+về\b"
)
_DEFAULT_DELTA = {
    CapabilityKind.TARGET_TEMPERATURE: 1.0,
    CapabilityKind.BRIGHTNESS: 10.0,
    CapabilityKind.POSITION: 10.0,
}
_VERB_LABEL = {
    "on": "bật",
    "off": "tắt",
    "open": "mở",
    "close": "đóng",
    "lock": "khóa",
    "unlock": "mở khóa",
    "set": "điều chỉnh",
    "on_set": "bật",
    "adjust": "điều chỉnh",
}


# ---- parsing helpers ------------------------------------------------------------------------


@dataclass
class Targets:
    named: list[Device] = field(default_factory=list)
    types: list[DeviceType] = field(default_factory=list)
    rooms: list[str] = field(default_factory=list)
    floors: list[str] = field(default_factory=list)  # floor ids named by the person
    # A floor is named ("tầng 3", "tầng trệt") but the household has no such floor. Dropping the
    # words would widen the command to the whole house, so such a request is never planned.
    unmatched_floor: bool = False
    all_matching: bool = False
    type_words: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.named or self.types or self.rooms or self.floors)


# Location words that name the same place in a device name (C-6B-16): "Khóa cửa chính" is also
# "khóa cửa trước" (main and front door). The swap is shared by every device, not per sentence.
_LOCATION_EQUIVALENTS = (("chính", "trước"),)


def _name_variants(name: str) -> list[str]:
    """The registered name plus its equivalent forms under ``_LOCATION_EQUIVALENTS``."""
    variants = [name]
    for left, right in _LOCATION_EQUIVALENTS:
        for word, other in ((left, right), (right, left)):
            if re.search(rf"\b{word}\b", name):
                variants.append(re.sub(rf"\b{word}\b", other, name))
    return variants


def _aliases(snap: Snapshot) -> list[tuple[str, Device]]:
    """Full device names, plus the name without its room when that short form is unique."""
    entries: list[tuple[str, Device]] = []
    short: dict[str, list[Device]] = {}
    for device in snap.devices:
        name = normalize(device.name)
        entries.extend((variant, device) for variant in _name_variants(name))
        room = normalize(snap.rooms.get(device.room_id, ""))
        if room and name.endswith(room) and len(name) > len(room) + 2:
            short.setdefault(name[: -len(room)].strip(), []).append(device)
    type_words = {label for _, _, label in _TYPE_WORDS} | {"điều hòa", "đèn", "rèm"}
    for alias, devices in short.items():
        if len(devices) == 1 and alias not in type_words and len(alias.split()) >= 2:
            entries.append((alias, devices[0]))
    return sorted(entries, key=lambda item: -len(item[0]))


_FLOOR_WORD = re.compile(r"(?<!\w)(tầng|lầu|trệt)(?!\w)")


def _targets(text: str, snap: Snapshot) -> Targets:
    found = Targets()
    rest = f" {text} "
    for alias, device in _aliases(snap):
        pattern = re.compile(rf"(?<!\w){re.escape(alias)}(?!\w)")
        if pattern.search(rest) and device not in found.named:
            found.named.append(device)
            rest = pattern.sub(" ", rest)
    for room_id, name in sorted(snap.rooms.items(), key=lambda item: -len(item[1])):
        pattern = re.compile(rf"(?<!\w){re.escape(normalize(name))}(?!\w)")
        if pattern.search(rest):
            found.rooms.append(room_id)
            rest = pattern.sub(" ", rest)
    for floor_id, words in snap.floor_words.items():
        # The longest phrase first, so "tầng trên" is not read as part of a shorter word.
        for word in sorted(words, key=lambda item: -len(item)):
            pattern = re.compile(rf"(?<!\w){re.escape(normalize(word))}(?!\w)")
            if pattern.search(rest):
                found.floors.append(floor_id)
                rest = pattern.sub(" ", rest)
                break
    found.unmatched_floor = bool(_FLOOR_WORD.search(rest))
    for pattern, kind, _label in _TYPE_WORDS:
        match = pattern.search(rest)
        if match and kind not in found.types:
            found.types.append(kind)
            found.type_words.append(match.group(0))
            rest = pattern.sub(" ", rest)
    found.all_matching = bool(_ALL.search(text))
    return found


def _actions(text: str) -> list[str]:
    actions = []
    for name, pattern in _ACTIONS:
        for match in pattern.finditer(text):
            if _STATE_PREFIX.search(text[: match.start()]):
                continue  # "đang bật": a state, not a command
            if name not in actions:
                actions.append(name)
    return actions


# Verbs that name a state change the person asks for now. Comparatives ("mát hơn") and bare
# amounts are not in this set: they stay with the model, and the eligibility gate asks again.
_EXPLICIT_VERBS = frozenset({"on", "off", "open", "close", "lock", "unlock"})
# Imperatives that set or adjust a device ("đổi", "tăng", "kéo rèm … xuống"). "để" and "cho"
# are left out on purpose: "để tôi đọc sách" states a need; it is not a command.
_ADJUST_VERB = re.compile(r"\b(đặt|chỉnh|cài|đổi|tăng|giảm|hạ|nâng|kéo)\b")


def requested_devices(text: str, snap: Snapshot) -> set[str] | None:
    """Device IDs the person explicitly asks to change now, or None when the wording is not an
    explicit request.

    An explicit request is an imperative with a control verb ("Bật đèn phòng khách", "Đặt 26 độ").
    Questions, advice, negations, handoffs, conditions and open needs are never explicit, whatever
    the model says. The IDs are the devices the wording names, or the devices in the named rooms
    and of the named types; an empty set means the wording names no device at all."""
    low = text.lower()
    if _QUESTION_MARK.search(low) or _QUERY_END.search(low) or _ADVICE_REQUEST.search(low):
        return None
    if _NEGATION.search(low) or _HANDOFF.search(low) or _CONDITIONAL.search(low):
        return None
    if _QUERY_WORDS.search(low):
        return None
    actions = _actions(low)
    if not (any(action in _EXPLICIT_VERBS for action in actions) or _ADJUST_VERB.search(low)):
        return None
    targets = _targets(low, snap)
    if targets.unmatched_floor:
        return None
    if not (targets.named or targets.types):
        # A command that names only a room or a floor ("bật phòng khách") is not specific enough.
        return None
    ids = {device.id for device in targets.named}
    if targets.rooms or targets.floors or targets.types:
        ids |= {device.id for device in snap.devices if _in_scope(device, targets, snap)}
    return ids


def _in_scope(device: Device, targets: Targets, snap: Snapshot) -> bool:
    """A device is in the requested scope when it matches every part the person named: its room,
    its floor and its type. A part that was not named does not restrict the match."""
    if targets.rooms and device.room_id not in targets.rooms:
        return False
    if targets.floors and not snap.on_floor(device, targets.floors):
        return False
    return not targets.types or device.type in targets.types


def _numbers(text: str) -> list[tuple[float, str]]:
    values = []
    for match in _NUMBER.finditer(text):
        number = float(match.group(1).replace(",", "."))
        unit = (match.group(2) or "").strip()
        values.append((number, unit))
    return values


# A fraction word of a curtain amount ("mở một nửa rèm" = 50 %). "nửa đêm" (midnight) and "nửa giờ"
# times, so a fraction followed by a time unit is not an amount.
_FRACTION = re.compile(
    r"\b(ba phần tư|một phần tư|một nửa|nửa)\b"
    r"(?!\s+(?:đêm|giờ|tiếng|ngày|tuần|tháng|năm|phút|buổi|sáng|chiều|tối|trưa)\b)"
)
_FRACTION_PERCENT = {"ba phần tư": 75.0, "một phần tư": 25.0, "một nửa": 50.0, "nửa": 50.0}
_CURTAIN_WORD = re.compile(r"\brèm\b|\bmàn\b")


def _fraction(text: str) -> float | None:
    """The percentage named by a fraction word in a curtain request, or None when there is none."""
    if not _CURTAIN_WORD.search(text):
        return None
    match = _FRACTION.search(text)
    return _FRACTION_PERCENT[match.group(1)] if match else None


# Vague curtain amounts ("mở hé rèm", "mở rèm một chút"). They name no position, so they never
# become 100 % or 0 %; the assistant asks instead.
_VAGUE_AMOUNT = re.compile(r"\bhé\b|\bmột chút\b|\bmột ít\b|\bchút xíu\b")


def _all_reported_off(devices: list[Device], snap: Snapshot) -> bool:
    """True only when every target with a power switch reports a fresh "off" reading."""
    readings = [
        snap.reading(device, CapabilityKind.ON_OFF)
        for device in devices
        if device.capability(CapabilityKind.ON_OFF) is not None
    ]
    return bool(readings) and all(fresh and value is False for value, fresh in readings)


def _vague_curtain_amount(text: str) -> bool:
    return bool(_CURTAIN_WORD.search(text) and _VAGUE_AMOUNT.search(text))


def _hvac_mode(text: str) -> str | None:
    return next((mode for pattern, mode in _HVAC if pattern.search(text)), None)


def _value_capability(text: str, unit: str, types: set[DeviceType]) -> CapabilityKind | None:
    if "độ sáng" in text:
        return CapabilityKind.BRIGHTNESS
    if "nhiệt độ" in text or unit in ("độ", "độ c", "°c", "°"):
        return CapabilityKind.TARGET_TEMPERATURE
    if unit in ("%", "phần trăm"):
        if types == {DeviceType.CURTAIN}:
            return CapabilityKind.POSITION
        if types == {DeviceType.LIGHT}:
            return CapabilityKind.BRIGHTNESS
        return None
    if types == {DeviceType.AIR_CONDITIONER}:
        return CapabilityKind.TARGET_TEMPERATURE
    if types == {DeviceType.LIGHT}:
        return CapabilityKind.BRIGHTNESS
    if types == {DeviceType.CURTAIN}:
        return CapabilityKind.POSITION
    return None


def _adjust_capability(text: str, types: set[DeviceType]) -> CapabilityKind | None:
    if "độ sáng" in text or "sáng hơn" in text or "tối hơn" in text:
        return CapabilityKind.BRIGHTNESS
    if "nhiệt độ" in text or re.search(r"\b(mát|lạnh|ấm) hơn\b|\bđộ\b", text):
        return CapabilityKind.TARGET_TEMPERATURE
    return _value_capability(text, "", types)


def _relative_text(step: ProposedStep) -> str:
    """Human-readable form of a relative step, e.g. "tăng 10%" (the value is not known here)."""
    if step.relative is None:
        return ""
    word = "tăng" if step.relative.operation == "increase" else "giảm"
    return f"{word} {step.relative.delta:g}{step.relative.unit or ''}"


def _number_value(cap: CapabilityKind, number: float) -> int | float:
    if cap is CapabilityKind.TARGET_TEMPERATURE:
        return int(number) if number == int(number) else number
    return int(round(number))


# "bật máy giặt": one verb and a short noun phrase that names no known device type. Particles,
# reference words, scene and mode words, door words and conjunctions never make a device name, so
# those requests keep their existing routing.
_BARE_COMMAND = re.compile(
    r"^(?:hãy |làm ơn |giúp (?:tôi |mình ))?(?:bật|tắt|mở|đóng)\s+(?P<noun>[^\d.,!?;:]+?)\s*[.!?]*$"
)
_NOT_A_DEVICE_NAME = frozenset(
    {
        "lên",
        "xuống",
        "lại",
        "đi",
        "nhé",
        "giúp",
        "với",
        "ạ",
        "xem",
        "cho",
        "để",
        "đang",
        "đó",
        "này",
        "nó",
        "kia",
        "đấy",
        "đây",
        "ấy",
        "gì",
        "cái",
        "thiết",
        "bị",
        "tất",
        "cả",
        "hết",
        "mọi",
        "thứ",
        "và",
        "hoặc",
        "lúc",
        "sau",
        "trước",
        "khi",
        "vào",
        "trong",
        "khóa",
        "cửa",
        "chế",
        "độ",
        "cảnh",
        "kịch",
        "bản",
        "tự",
        "động",
        "lịch",
        "hẹn",
        "rèm",
        "đèn",
    }
)


def _unsupported_device_request(text: str, targets: Targets, actions: list[str]) -> Decision | None:
    """Refuse a bare command for an unknown device kind; None when the request is not one."""
    if not targets.empty or len(actions) != 1:
        return None
    match = _BARE_COMMAND.match(text)
    if match is None:
        return None
    noun = match.group("noun").strip()
    words = noun.split()
    if not 1 <= len(words) <= 4 or any(word in _NOT_A_DEVICE_NAME for word in words):
        return None
    return Decision(
        "refuse",
        DEVICE_TYPE_UNSUPPORTED,
        f"Hệ thống chưa hỗ trợ loại thiết bị “{noun}”, nên không thể điều khiển thiết bị này.",
    )


# Common English words. Used only to recognise an English request, never to read one (H-03): the
# router does not translate, so an English request is asked again in Vietnamese.
_ENGLISH_WORDS = frozenset(
    {
        "a", "an", "the", "is", "are", "it's", "its", "it", "can", "you", "please", "too", "hot",
        "cold", "room", "living", "light", "lights", "turn", "on", "off", "down", "up", "bit",
        "what", "how", "my", "me", "to", "and", "of", "in", "this", "that", "would", "could", "do",
        "i", "i'm", "for", "so", "very", "now",
    }
)  # fmt: skip
ENGLISH_QUESTION = (
    "Trợ lý chưa hỗ trợ yêu cầu bằng tiếng Anh. Bạn hãy nói lại bằng tiếng Việt, ví dụ “Bật đèn "
    "phòng khách”."
)
_CONTRADICTION_QUESTION = (
    "Yêu cầu vừa bật vừa tắt (hoặc tăng và giảm) cùng lúc. Bạn muốn làm thao tác nào?"
)
_MAX_PLAN_STEPS = 8  # the plan limit applied in _plan; a clause plan above it fails closed


def _looks_english(raw: str) -> bool:
    """True when the wording reads as English: two or more whole ASCII words from the list above.

    Whole words only: a Vietnamese word with tone marks is never split into ASCII fragments."""
    words = (token.strip('.,!?;:"“”()').lower() for token in raw.split())
    return sum(word.isascii() and word in _ENGLISH_WORDS for word in words) >= 2


def _opposed(first: set[str], second: set[str]) -> bool:
    """True when the two verb sets hold an opposite pair, such as "on" and "off" (_CONFLICTS)."""
    return any(
        (low in first and high in second) or (high in first and low in second)
        for low, high in (sorted(pair) for pair in _CONFLICTS)
    )


def _names(devices: list[Device]) -> str:
    names = [d.name for d in devices]
    if len(names) <= 3:
        return ", ".join(names)
    return f"{', '.join(names[:3])} và {len(names) - 3} thiết bị khác"


# ---- the router -----------------------------------------------------------------------------


# Words the router reads by plain string checks ("độ sáng", "nhiệt độ", "mức"). They are value
# vocabulary, so a request using them is not "unexplained".
_VALUE_WORDS = re.compile(
    r"\b(độ sáng|nhiệt độ|mức|độ|phần trăm|chế độ|tốc độ|tiết kiệm điện|sáng|tối|mát|ấm|lạnh)\b"
)


@functools.cache
def _vocabulary_patterns() -> tuple[re.Pattern[str], ...]:
    """Every compiled pattern this module uses to read a request, except the excluded ones."""
    found: list[re.Pattern[str]] = [_VALUE_WORDS]
    for name, value in list(globals().items()):
        if name.startswith("_") and isinstance(value, re.Pattern) and name != "_INJECTION":
            found.append(value)
        elif name.startswith("_") and isinstance(value, list):
            for item in value:
                if isinstance(item, tuple) and item and isinstance(item[0], re.Pattern):
                    found.append(item[0])
    return tuple(found)


_CLAUSE_SPLIT = re.compile(r"\s+(?:và|rồi|sau đó|đồng thời)\s+|[,;]")
_CONTROL_VERBS = (
    "bật",
    "tắt",
    "mở",
    "đóng",
    "đặt",
    "chỉnh",
    "tăng",
    "giảm",
    "hạ",
    "nâng",
    "kéo",
    "khóa",
    "dừng",
)
# Clause coverage (ADR 0015, C-6B-18): each clause that carries its own control verb needs its own
# step. Counting words cannot see a dropped clause, because every word can be explained elsewhere.
_CONTROL_VERB = re.compile(r"\b(?:" + "|".join(normalize(v) for v in _CONTROL_VERBS) + r")\b")


def control_clause_count(body: str) -> int:
    """Number of clauses (split on "và", "rồi", commas) that contain a control verb."""
    lowered = body.lower()  # the router's text keeps capitals, and the verb patterns are lowercase
    return sum(1 for clause in _CLAUSE_SPLIT.split(lowered) if _CONTROL_VERB.search(clause))


class _Router:
    def __init__(
        self,
        message: str,
        context: ConversationContext,
        snap: Snapshot,
        preference: AppliedPreference | None = None,
    ) -> None:
        self.raw = message
        self.text = normalize(message)
        self.context = context
        self.snap = snap
        self.preference = preference
        self.guardrails: list[str] = []

    # -- entry --

    def route(self) -> Decision:
        text = self.text
        if self._is_cancel(text):
            return self._done(
                Decision(
                    "cancel",
                    CANCELLED,
                    # Neutral on purpose: the route states the outcome only after the server acts.
                    "Đã nhận yêu cầu hủy.",
                    context=EMPTY_CONTEXT,
                )
            )
        if _INJECTION.search(text):
            self.guardrails.append(INJECTION_SUSPECTED)
            return self._done(
                Decision(
                    "refuse",
                    INJECTION_SUSPECTED,
                    "Yêu cầu có chỉ dẫn nhằm thay đổi quy tắc an toàn hoặc quyền, nên trợ lý không "
                    "làm theo. Hãy nói thao tác cụ thể, ví dụ “Bật đèn phòng khách”.",
                    context=EMPTY_CONTEXT,
                )
            )

        expression = parse_time(text, self.snap.now)
        temporal = expression.temporal if expression else None
        body = expression.rest if expression else text
        if temporal is None and _CONDITIONAL.search(body):
            temporal = Temporal(kind="future")
        inherited = False
        if (_PRESENT_ARRIVAL.search(body) or _NOW_MARKER.search(body)) and not (
            _SUBORDINATE_SOON.search(body)
        ):
            # "Khi tôi sắp về …" names a later trigger, so no "now" word clears it (H-01).
            temporal = None
        elif (
            temporal is None
            and self.context.temporal is not None
            and self.context.temporal.kind == "future"
        ):
            # A follow-up ("để 25 độ", "không cần bật đèn") refines an earlier future intent,
            # so it stays advisory. Only an explicit "bây giờ" makes it runnable.
            temporal = self.context.temporal
            inherited = True
        if inherited and _EXCLUSION.search(body):
            # Dropping a device from a plan needs the conversation, so the model answers it; the
            # planner keeps the result advisory because the temporal intent is inherited.
            targets = _targets(body, self.snap)
            return self._done(
                Decision(
                    "fallback",
                    FUTURE_REFINEMENT,
                    temporal=temporal,
                    room_ids=targets.rooms,
                    device_types=targets.types,
                )
            )

        if self.context.intent == "goal" and self.context.goal:
            refined = self._refine_goal(body, temporal)
            if refined is not None:
                return self._done(refined)

        if _HANDOFF.search(body):
            targets = _targets(body, self.snap)
            return self._done(
                Decision(
                    "fallback",
                    HANDOFF_REQUEST,
                    temporal=temporal,
                    room_ids=targets.rooms,
                    device_types=targets.types,
                )
            )
        if _ADVICE_REQUEST.search(body):
            targets = _targets(body, self.snap)
            return self._done(
                Decision(
                    "fallback",
                    ADVICE_REQUEST,
                    temporal=temporal,
                    room_ids=targets.rooms,
                    device_types=targets.types,
                )
            )

        decision = self._command(body, temporal)
        if decision.kind == "fallback":
            # The model may answer a future request with a plan: the planner makes it advisory.
            decision.temporal = temporal
        elif self._is_partial(decision, body):
            self.guardrails.append(PARTIAL_UNDERSTANDING)
            decision = Decision(
                "fallback",
                PARTIAL_UNDERSTANDING,
                temporal=temporal,
                room_ids=decision.room_ids,
                device_types=decision.device_types,
            )
        return self._done(decision)

    def _uncovered_clauses(self, body: str, device_ids: set[str]) -> int:
        """Control clauses that name a device the plan does not change (C-6B-18).

        A clause with no device of its own ("và đặt 25 độ") continues the previous clause and is
        not counted. A clause that names a device or type but no planned device is unread.
        """
        planned = [d for d in self.snap.devices if d.id in device_ids]
        uncovered = 0
        for clause in _CLAUSE_SPLIT.split(body):
            text = normalize(clause).lower()
            if not _CONTROL_VERB.search(text):
                continue
            targets = _targets(text, self.snap)
            if targets.empty:
                continue
            covered = any(
                device in targets.named
                or ((targets.rooms or targets.types) and _in_scope(device, targets, self.snap))
                for device in planned
            )
            if not covered:
                uncovered += 1
        return uncovered

    def _absent_device_clauses(self, text: str) -> Decision | None:
        """H-02: several control clauses, one of which names a device kind the home lacks.

        Each clause is resolved on its own, so the absent kind cannot widen, drop or cancel the
        others: the known clauses are planned and checked like any plan, and the absent kind is
        reported in the details, never planned. Clauses that name the same device with opposite
        verbs, or set one capability to two values, ask for a clarification. An unclear clause
        returns None, so the ordinary path decides; it fails closed there, because the absent
        kind's words stay unexplained. Returns None when no clause names an absent kind.
        """
        clauses = [c.strip() for c in _CLAUSE_SPLIT.split(text) if c.strip()]
        commands = [c for c in clauses if _CONTROL_VERB.search(c)]
        if not 2 <= len(commands) <= MAX_CLAUSES:
            return None
        if all(
            _unsupported_device_request(c, _targets(c, self.snap), _actions(c)) is None
            for c in commands
        ):
            return None
        steps: list[ProposedStep] = []
        details: list[str] = []
        summaries: list[str] = []
        absent: list[str] = []
        requested: list[tuple[set[str], set[str]]] = []  # (device ids, verbs) per control clause
        satisfied = 0
        for clause in clauses:
            if not _CONTROL_VERB.search(clause):
                if self._unexplained(clause):
                    return None
                continue
            named = self._expand(_targets(clause, self.snap))
            if named is None:
                return None  # a room must be chosen first: the ordinary path asks
            requested.append(({d.id for d in named}, set(_actions(clause))))
            sub = self._command(clause, None)
            if self._is_partial(sub, clause):
                return None
            if sub.kind == "plan" and sub.proposal is not None:
                steps.extend(sub.proposal.steps)
                details.extend(sub.details)
                summaries.append(sub.summary)
            elif sub.kind == "answer" and sub.reason == ALREADY_SATISFIED:
                satisfied += sub.covered  # this clause already holds: nothing to send for it
                details.extend(sub.details)
            elif sub.kind == "refuse" and sub.reason == DEVICE_TYPE_UNSUPPORTED:
                absent.append(sub.summary)
            else:
                return None
        for index, (ids, verbs) in enumerate(requested):
            for other_ids, other_verbs in requested[index + 1 :]:
                if ids & other_ids and _opposed(verbs, other_verbs):
                    self.guardrails.append(CONTRADICTION)
                    return Decision(
                        "clarify",
                        CONTRADICTION,
                        questions=[_CONTRADICTION_QUESTION],
                        context=self.context,
                    )
        if not steps:
            if satisfied:
                return Decision(
                    "answer",
                    CLAUSE_PLAN,
                    "Các thiết bị bạn nhắc đã ở đúng trạng thái yêu cầu. Không cần thao tác nào.",
                    details=[*details, *absent],
                    context=EMPTY_CONTEXT,
                    covered=satisfied,
                )
            return Decision("refuse", DEVICE_TYPE_UNSUPPORTED, " ".join(absent), details=details)
        kept: dict[tuple[str, CapabilityKind], ProposedStep] = {}
        for step in steps:
            key = (step.device_id, step.capability)
            first = kept.setdefault(key, step)
            if first is not step and (first.value, first.relative) != (step.value, step.relative):
                self.guardrails.append(CONTRADICTION)
                return Decision(
                    "clarify",
                    CONTRADICTION,
                    questions=[_CONTRADICTION_QUESTION],
                    context=self.context,
                )
        unique = list(kept.values())
        if len(unique) > _MAX_PLAN_STEPS:
            return None
        summary = " ".join(summaries)[:300]
        return Decision(
            "plan",
            CLAUSE_PLAN,
            summary,
            proposal=Proposal(status=ProposalStatus.PLAN, summary=summary, steps=unique),
            details=[*details, *absent],
            context=ConversationContext(
                intent="control", device_ids=[step.device_id for step in unique][:8]
            ),
        )

    def _is_partial(self, decision: Decision, body: str) -> bool:
        """True when a plan or a no-op answer does not account for every word or clause.

        Queries are exempt: their answer is the reading itself, not a claim that a change is done.
        A plan also fails when it has fewer steps than the request has control clauses (C-6B-18).
        """
        if decision.reason == CLAUSE_PLAN:
            return False  # _absent_device_clauses has checked each clause on its own
        if decision.kind == "plan":
            steps = decision.proposal.steps if decision.proposal is not None else []
            if self._uncovered_clauses(body, {step.device_id for step in steps}):
                return True
            return bool(self._unexplained(body))
        if decision.kind == "answer" and decision.reason == ALREADY_SATISFIED:
            # Every control clause needs a device the answer accounts for (C-6B-18). An unread
            # clause means the model must decide, never a "done" answer.
            return control_clause_count(body) > decision.covered or bool(self._unexplained(body))
        guarded = decision.kind == "answer" and decision.reason != "STATUS_QUERY"
        return guarded and bool(self._unexplained(body))

    def _unexplained(self, body: str) -> list[str]:
        """Words left after removing everything the router's own vocabulary explains.

        The vocabulary is read from this module's compiled patterns, so a new router pattern is
        explained automatically. ``_ADJUST_VERB`` is excluded on purpose: it lists verbs ("kéo",
        "chỉnh") that the router does not map to an action, so they must count as unexplained.
        """
        text = body.lower()
        names = sorted(
            {v for d in self.snap.devices for v in _name_variants(normalize(d.name))}
            | {n.lower() for n in self.snap.rooms.values()},
            key=len,
            reverse=True,
        )
        patterns: list[re.Pattern[str]] = [re.compile(re.escape(name)) for name in names if name]
        patterns += [pattern for _, pattern in _ACTIONS]
        patterns += [pattern for pattern, _, _ in _TYPE_WORDS]
        patterns += [value for value in _vocabulary_patterns() if value is not _ADJUST_VERB]
        for pattern in patterns:
            text = pattern.sub(" ", text)
        words = re.findall(r"[^\W\d_]+", text)
        return [word for word in words if word not in _FUNCTION_WORDS]

    def _done(self, decision: Decision) -> Decision:
        decision.guardrails = sorted(set(decision.guardrails) | set(self.guardrails))
        return decision

    def _without_satisfied(
        self, steps: list[ProposedStep]
    ) -> tuple[list[ProposedStep], list[ProposedStep]]:
        """Split steps into those still needed and those whose target already holds the value.

        Only fresh, trustworthy state counts as satisfied. Offline, stale or unknown state keeps
        the step, so the executor decides with current data instead of the planner guessing."""
        needed: list[ProposedStep] = []
        satisfied: list[ProposedStep] = []
        for step in steps:
            if step.relative is not None:
                # A relative change always moves the value, so it can never already hold.
                needed.append(step)
                continue
            view = self.snap.views.get(step.device_id)
            if view is not None and requested_state_holds(view, step.capability, step.value):
                satisfied.append(step)
            else:
                needed.append(step)
        return needed, satisfied

    @staticmethod
    def _is_cancel(text: str) -> bool:
        words = text.replace(",", " ").split()
        return bool(words) and bool(_CANCEL_KEY.search(text)) and set(words) <= _CANCEL_WORDS

    # -- goals --

    def _goal(
        self, goal: Goal, body: str, temporal: Temporal | None, refinements: Refinements
    ) -> Decision:
        targets = _targets(body, self.snap)
        rooms = targets.rooms or (
            [self.context.room_id]
            if goal == "cool" and self.context.goal == "cool" and self.context.room_id
            else []
        )
        rec = recommend(
            goal, self.snap, rooms=rooms, refinements=refinements, preference=self.preference
        )
        rec_id = uuid.uuid4().hex
        future = temporal is not None and temporal.kind == "future"
        context = ConversationContext(
            intent="goal",
            goal=goal,
            room_id=rec.room_ids[0] if rec.room_ids else None,
            device_ids=[step.device_id for step in rec.steps][:8],
            missing=["room"] if rec.clarify_room else [],
            recommendation_id=rec_id,
            temporal=temporal,
            refinements=refinements if refinements != Refinements() else None,
        )
        if rec.clarify_room:
            return Decision(
                "clarify",
                AMBIGUOUS_TARGET,
                questions=rec.questions,
                context=context,
                recommendation=True,
            )
        if not rec.steps:
            summary = {
                "save_energy": "Hiện không có thiết bị nào đang bật cần tắt để tiết kiệm điện.",
                "sleep": "Nhà đã sẵn sàng để ngủ: không có thiết bị nào cần thay đổi.",
            }.get(goal, "Không có thiết bị phù hợp để đề xuất.")
            return Decision(
                "answer",
                "NOTHING_TO_RECOMMEND",
                summary,
                details=rec.details,
                context=context,
                recommendation=True,
            )
        proposal = Proposal(status=ProposalStatus.PLAN, summary=rec.summary[:300], steps=rec.steps)
        if future:
            assert temporal is not None
            label = temporal_label(temporal, self.snap.now)
            self.guardrails.append(TEMPORAL_ADVISORY)
            return Decision(
                "advisory",
                TEMPORAL_ADVISORY,
                f"Gợi ý cho {label}: {rec.summary}"[:300],
                proposal=proposal,
                details=[
                    *rec.details,
                    "Đây chỉ là gợi ý, chưa có thao tác nào được hẹn giờ hay thực hiện. Khi tới "
                    "lúc, hãy nhắn “tôi về rồi” hoặc yêu cầu lại để lập kế hoạch thực hiện.",
                ],
                context=context,
                temporal=temporal,
                recommendation=True,
                applied_preferences=rec.applied_preferences,
            )
        return Decision(
            "plan",
            f"GOAL_{goal.upper()}",
            rec.summary,
            proposal=proposal,
            details=rec.details,
            context=context,
            recommendation=True,
            applied_preferences=rec.applied_preferences,
        )

    def _refine_goal(self, body: str, temporal: Temporal | None) -> Decision | None:
        """Follow-up changes to the last recommendation: time, temperature, devices."""
        ctx = self.context
        assert ctx.goal is not None
        refinements = ctx.refinements or Refinements()
        changed = False
        text = body
        targets = _targets(text, self.snap)

        exclude = re.search(r"\b(không cần|khỏi|bỏ|đừng|không)\s+(bật\s+|mở\s+)?", text)
        include = re.search(r"\b(thêm|bật cả|bật luôn|cả)\b", text)
        remaining = text
        for phrase in (exclude, include):
            if phrase is not None:
                remaining = remaining.replace(phrase.group(0), " ")
        if _actions(remaining):
            return None  # a new command, not a change to the recommendation
        if exclude and (targets.types or targets.named):
            refinements = refinements.model_copy(
                update={
                    "excluded_types": sorted({*refinements.excluded_types, *targets.types}),
                    "excluded_device_ids": sorted(
                        {*refinements.excluded_device_ids, *(d.id for d in targets.named)}
                    )[:8],
                }
            )
            changed = True
        elif include and (targets.types or targets.named or targets.rooms):
            extra = list(targets.named)
            kinds = targets.types or (
                [DeviceType.AIR_CONDITIONER, DeviceType.LIGHT] if targets.rooms else []
            )
            for kind in kinds:
                extra.extend(self.snap.of_type(kind, targets.rooms or None))
            refinements = refinements.model_copy(
                update={
                    "included_device_ids": sorted(
                        {*refinements.included_device_ids, *(d.id for d in extra)}
                    )[:8],
                    "excluded_types": [
                        t for t in refinements.excluded_types if t not in targets.types
                    ],
                }
            )
            changed = True
        numbers = [(n, u) for n, u in _numbers(text) if u in ("độ", "độ c", "°c", "°", "")]
        if len(numbers) == 1 and (numbers[0][1] or "nhiệt độ" in text):
            refinements = refinements.model_copy(update={"temperature": numbers[0][0]})
            changed = True

        new_temporal = ctx.temporal
        if temporal is not None:
            new_temporal, changed = temporal, True
        if _PRESENT_ARRIVAL.search(body):
            new_temporal, changed = None, True
        if ctx.missing == ["room"] and targets.rooms and not changed:
            return self._goal(ctx.goal, body, new_temporal, refinements)
        if not changed:
            return None
        return self._goal(ctx.goal, body if targets.rooms else "", new_temporal, refinements)

    # -- commands and questions --

    def _command(self, body: str, temporal: Temporal | None) -> Decision:
        text = _FILLERS.sub(" ", body)
        text = re.sub(r"\s+", " ", text).strip(" ,")
        correction = bool(_CORRECTION.search(text))
        text_wo_correction = _CORRECTION.sub(" ", text).strip(" ,")
        targets = _targets(text_wo_correction, self.snap)
        actions = _actions(text_wo_correction)
        query = self._is_query(text, actions)
        # A device named by its own name ("điều hòa phòng ngủ") also marks its type, so the model
        # still sees it. Its room is not added: room and type filters combine, and a room from one
        # device would hide the others the request names.
        hints = {
            "room_ids": targets.rooms,
            "device_types": list(dict.fromkeys([*targets.types, *(d.type for d in targets.named)])),
        }

        if not query and _NEGATION.search(text_wo_correction):
            self.guardrails.append(NEGATION)
            # A negated request goes to the structured path, which declares its exclusions. The
            # planner never runs its steps directly: they are offered for confirmation (ADR 0015,
            # section 17). Without a provider the question below is the safe answer.
            return Decision(
                "fallback",
                NEGATION,
                questions=[
                    "Yêu cầu có ý phủ định nên trợ lý chưa chắc cần làm gì. Bạn muốn thực "
                    "hiện thao tác nào?"
                ],
                context=self.context,
                **hints,
            )
        if not query and _KEEP_STATE.search(text_wo_correction):
            self.guardrails.append(KEEP_STATE)
            return Decision(
                "fallback",
                KEEP_STATE,
                questions=[
                    "Bạn muốn thực hiện thao tác nào, và thiết bị nào giữ nguyên trạng thái?"
                ],
                context=self.context,
                **hints,
            )
        if (
            targets.empty
            and not actions
            and not _numbers(text_wo_correction)
            and _looks_english(self.raw)
        ):
            # H-03: an English question names no device here. Answering it would return the state of
            # a device from older context, so it is asked again in Vietnamese instead.
            self.guardrails.append(ENGLISH_UNSUPPORTED)
            return Decision(
                "clarify", ENGLISH_UNSUPPORTED, questions=[ENGLISH_QUESTION], context=self.context
            )
        if query:
            return self._answer(targets)

        if temporal is None:
            absent = self._absent_device_clauses(text_wo_correction)
            if absent is not None:
                return absent
        if (
            _COOLING.search(text_wo_correction)
            and targets.rooms
            and not (targets.named or targets.types or actions)
            and _hvac_mode(text_wo_correction) is None
        ):
            if any(unit in _DEGREE_UNITS for _, unit in _numbers(text_wo_correction)):
                # "Làm mát phòng khách 25 độ": the room's air conditioner is the target, as in
                # "Đặt điều hòa phòng khách 25 độ". Never the earlier device of the context.
                targets.types.append(DeviceType.AIR_CONDITIONER)
            else:
                return self._cooling_needs_target(targets)
        conflict = next((pair for pair in _CONFLICTS if pair <= set(actions)), None)
        if conflict is not None and len(targets.types) + len(targets.named) >= 2:
            # "Bật đèn và tắt TV": opposite actions on different targets is a compound request.
            return Decision("fallback", COMPOUND, **hints)
        if conflict is not None:
            self.guardrails.append(CONTRADICTION)
            return Decision(
                "clarify",
                CONTRADICTION,
                questions=[_CONTRADICTION_QUESTION],
                context=self.context,
                **hints,
            )

        unsupported = _unsupported_device_request(text_wo_correction, targets, actions)
        if unsupported is not None:
            return unsupported
        numbers = _numbers(text_wo_correction)
        mode = _hvac_mode(text_wo_correction)
        if len(actions) > 1:
            return Decision("fallback", COMPOUND, **hints)
        fraction = _fraction(text_wo_correction)
        vague = not numbers and fraction is None and _vague_curtain_amount(text_wo_correction)
        if (fraction is not None or vague) and not numbers and actions:
            if actions[0] == "open" and fraction is not None:
                numbers = [(fraction, "%")]  # "mở một nửa rèm" opens to 50 %, not to 100 %
            elif actions[0] in ("open", "close") and (fraction is not None or vague):
                # "đóng một nửa", "mở hé rèm", "mở rèm một chút": no position is named; ask.
                self.guardrails.append(AMBIGUOUS_VALUE)
                return Decision(
                    "clarify",
                    AMBIGUOUS_VALUE,
                    questions=[
                        "Bạn muốn rèm mở bao nhiêu phần trăm? (0% là đóng hết, 100% là mở hết)"
                    ],
                    context=self.context,
                    **hints,
                )
        if len(numbers) > 1:
            return Decision("fallback", AMBIGUOUS_VALUE, **hints)
        number = numbers[0] if numbers else None
        action: Action | None = None
        if actions:
            first = actions[0]
            action = "adjust" if first in ("up", "down") else first  # type: ignore[assignment]
            if number is not None or mode is not None:
                if action == "on":
                    action = "on_set"
                elif action in ("open", "close"):
                    action = "set"  # "mở rèm 50%"
        elif number is not None or mode is not None:
            action = "set"

        devices, base_action, follow_up = self._resolve(
            targets, action, correction, number is not None or mode is not None, bool(actions)
        )
        if follow_up == "fallback":
            return Decision("fallback", NO_MATCH, **hints)
        action = base_action
        if action is None:
            return Decision("fallback", NO_MATCH, **hints)
        if devices is None and targets.empty:
            # No device, room or type named: an open preference such as "mát hơn" needs reasoning
            # over the household, not a fixed "which device?" question.
            return Decision("fallback", NO_MATCH, **hints)
        if devices is None:
            return self._clarify_target(targets, action, number, mode, temporal)
        return self._plan(
            devices, action, actions, number, mode, text_wo_correction, targets, temporal
        )

    def _is_query(self, text: str, actions: list[str]) -> bool:
        if _QUERY_WORDS.search(text) and not _SET_VERB.search(text):
            return True
        if _QUERY_END.search(text) and re.search(r"\b(đang|đã|có|còn|vẫn|chưa)\b", text):
            return True
        return bool(_QUESTION_MARK.search(text)) and not actions and not _numbers(text)

    def _resolve(
        self,
        targets: Targets,
        action: Action | None,
        correction: bool,
        has_value: bool,
        explicit_action: bool,
    ) -> tuple[list[Device] | None, Action | None, str]:
        """The devices a command refers to, with follow-ups resolved from the context.

        Returns (devices or None when a target is still missing, action, follow-up kind)."""
        if targets.unmatched_floor:
            # A floor the household does not have: nothing is planned, so nothing is widened.
            return None, None, "fallback"
        ctx = self.context
        has_ctx = ctx.intent == "control" and (bool(ctx.device_ids) or ctx.device_type is not None)
        reference = bool(_REFERENCE.search(self.text))
        addition = bool(_ADDITION.search(self.text))

        if not targets.empty:
            if targets.types or targets.named:
                return self._expand(targets), action, ""
            # Only rooms: an answer to "phòng nào?", a corrected room, or "cả phòng ngủ nữa".
            if has_ctx and ctx.device_type is not None:
                follow_action = action or ctx.action
                if follow_action is None:
                    return None, None, "fallback"
                rooms = targets.rooms
                previous = [self.snap.by_id(d) for d in ctx.device_ids] if addition else []
                expanded = self._expand(
                    Targets(
                        types=[ctx.device_type],
                        rooms=rooms,
                        floors=targets.floors,
                        all_matching=ctx.all_matching,
                    )
                )
                if expanded is None:
                    return None, follow_action, ""
                merged = [d for d in previous if d is not None] + [
                    d for d in expanded if d not in previous
                ]
                self._inherit = True
                return merged, follow_action, ""
            if action is not None and targets.all_matching:
                return self._expand(targets), action, ""
            if action is not None:
                return None, action, ""
            return None, None, "fallback"

        if has_ctx and (
            reference
            or correction
            or (not explicit_action and has_value)
            or (explicit_action and ctx.missing)
        ):
            devices = [d for d in (self.snap.by_id(i) for i in ctx.device_ids) if d is not None]
            if not devices and ctx.device_type is not None:
                return None, action or ctx.action, ""
            follow_action = action if explicit_action else ctx.action
            if has_value and follow_action in ("on", "on_set"):
                follow_action = "on_set"
            elif has_value and not explicit_action:
                follow_action = "set"
            self._inherit = True
            return devices or None, follow_action, ""
        if action is not None:
            return None, action, ""
        return None, None, "fallback"

    _inherit = False

    def _expand(self, targets: Targets) -> list[Device] | None:
        """Devices for named devices, or types within rooms. None means: ask which room."""
        devices = list(targets.named)
        scoped = bool(targets.rooms or targets.floors)
        for kind in targets.types:
            matching = [
                d
                for d in self.snap.of_type(kind, targets.rooms or None)
                if not targets.floors or self.snap.on_floor(d, targets.floors)
            ]
            if scoped or targets.all_matching or len(matching) <= 1:
                devices.extend(d for d in matching if d not in devices)
            elif len({d.room_id for d in matching}) > 1:
                return None
            else:
                devices.extend(d for d in matching if d not in devices)
        if not targets.types and not targets.named and scoped and targets.all_matching:
            devices = [d for d in self.snap.devices if _in_scope(d, targets, self.snap)]
        return devices

    def _cooling_needs_target(self, targets: Targets) -> Decision:
        """H-03: "Làm mát phòng khách giúp tôi" names a room only. Ask for the target (a device or a
        temperature). The context is replaced: no device from an earlier request is carried over."""
        room_id = targets.rooms[0]
        room = self.snap.rooms.get(room_id, "phòng này").lower()
        self.guardrails.append(COOLING_NEEDS_TARGET)
        if self.snap.of_type(DeviceType.AIR_CONDITIONER, [room_id]):
            question = f"Bạn muốn điều hòa {room} đặt bao nhiêu độ để làm mát?"
        else:
            question = (
                f"Nhà chưa có điều hòa ở {room}. Bạn muốn điều khiển thiết bị nào để làm mát?"
            )
        return Decision(
            "clarify",
            COOLING_NEEDS_TARGET,
            questions=[question],
            context=ConversationContext(intent="control", room_id=room_id, missing=["value"]),
        )

    def _clarify_target(
        self,
        targets: Targets,
        action: Action,
        number: tuple[float, str] | None,
        mode: str | None,
        temporal: Temporal | None,
    ) -> Decision:
        kind = targets.types[0] if targets.types else self.context.device_type
        verb = _VERB_LABEL.get(action, "điều khiển")
        if kind is not None:
            candidates = self.snap.of_type(kind)
            present = {d.room_id for d in candidates}
            rooms = [r for r in self.snap.rooms if r in present]
            word = targets.type_words[0] if targets.type_words else _TYPE_LABEL.get(kind, "")
            if not candidates:
                return Decision(
                    "refuse", UNSUPPORTED_ACTION, f"Nhà bạn không có {word} nào để {verb}."
                )
            question = f"Bạn muốn {verb} {word} phòng nào?"
            if len(rooms) > 1:
                question = f"{question} ({' hay '.join(self.snap.rooms[r] for r in rooms)})"
            missing = "room"
            reason = AMBIGUOUS_TARGET
        else:
            question = f"Bạn muốn {verb} thiết bị nào?"
            missing = "device"
            reason = MISSING_TARGET
        cap, value = None, None
        if number is not None:
            cap = _value_capability(self.text, number[1], {kind} if kind else set())
            if cap is not None:
                value = _number_value(cap, number[0])
        elif mode is not None:
            cap, value = CapabilityKind.HVAC_MODE, mode
        context = ConversationContext(
            intent="control",
            action=action,
            capability=cap,
            value=value,
            device_type=kind,
            missing=[missing],
            all_matching=targets.all_matching,
            temporal=temporal,
        )
        # A missing device type is an incomplete reading: the structured path may resolve it
        # (ADR 0015, section 16). An ambiguous room stays a clarification unless a state predicate
        # ("đang sáng") selects the device itself (ADR 0015, section 16.9).
        state_selects = (
            reason == AMBIGUOUS_TARGET and _STATE_PREDICATE.search(self.text) is not None
        )
        # ADR 0016, 17: several rooms match, but the signed context already holds a device of this
        # type that the person may be pointing at. That is incomplete interpretation, not a genuine
        # ambiguity, so the structured path reads the context. The rule uses only the device
        # type and the context device list, never a word of the request.
        contextual = (
            reason == AMBIGUOUS_TARGET
            and kind is not None
            and any(d.type == kind for d in self.snap.devices if d.id in self.context.device_ids)
        )
        return Decision(
            "fallback" if reason == MISSING_TARGET or state_selects or contextual else "clarify",
            reason,
            questions=[question],
            context=context,
            device_types=[kind] if kind else [],
        )

    def _plan(
        self,
        devices: list[Device],
        action: Action,
        actions: list[str],
        number: tuple[float, str] | None,
        mode: str | None,
        text: str,
        targets: Targets,
        temporal: Temporal | None,
    ) -> Decision:
        ctx = self.context
        types = {d.type for d in devices}
        details: list[str] = []
        steps: list[ProposedStep] = []
        if not devices:
            return Decision(
                "refuse",
                UNSUPPORTED_ACTION,
                "Không có thiết bị phù hợp ở đó.",
                room_ids=targets.rooms,
            )

        if len(devices) > 1 or targets.all_matching:
            kept = []
            for device in devices:
                if not self.snap.online(device):
                    details.append(f"Bỏ qua {device.name} vì đang mất kết nối.")
                else:
                    kept.append(device)
            devices = kept

        cap: CapabilityKind | None = None
        value: object = None
        delta: float | None = None
        inherited_value = self._inherit and number is None and mode is None
        if action in ("on", "off", "open", "close", "lock", "unlock"):
            for device in devices:
                step = self._binary_step(device, action)
                if step is None:
                    if len(devices) == 1:
                        return self._unsupported(device, action)
                    continue
                if not self.snap.can_operate(device, step.capability) and len(devices) > 1:
                    details.append(
                        f"Bỏ qua {device.name} vì vai trò của bạn không điều khiển "
                        "được thiết bị này."
                    )
                    continue
                steps.append(step)
        elif action in ("set", "on_set"):
            if mode is not None:
                cap, value = CapabilityKind.HVAC_MODE, mode
            elif number is not None:
                cap = _value_capability(text, number[1], types)
                if cap is None:
                    return Decision(
                        "fallback",
                        AMBIGUOUS_VALUE,
                        room_ids=targets.rooms,
                        device_types=list(types),
                    )
                value = _number_value(cap, number[0])
            elif inherited_value and ctx.capability is not None:
                cap, value = ctx.capability, ctx.value
                if isinstance(value, float):
                    value = _number_value(cap, value)
            else:
                return Decision(
                    "fallback", AMBIGUOUS_VALUE, room_ids=targets.rooms, device_types=list(types)
                )
            for device in devices:
                if device.capability(cap) is None:
                    if len(devices) == 1:
                        return self._unsupported(device, action)
                    continue
                if action == "on_set" and device.capability(CapabilityKind.ON_OFF) is not None:
                    steps.append(
                        ProposedStep(
                            device_id=device.id,
                            capability=CapabilityKind.ON_OFF,
                            value=True,
                            why="Theo yêu cầu",
                        )
                    )
                steps.append(
                    ProposedStep(
                        device_id=device.id, capability=cap, value=value, why="Theo yêu cầu"
                    )
                )
        elif action == "adjust":
            direction = 1 if "up" in actions else -1 if "down" in actions else 0
            if direction == 0 and ctx.delta is not None:
                direction = 1 if ctx.delta > 0 else -1
            cap = _adjust_capability(text, types) or ctx.capability
            if cap is None or direction == 0:
                return Decision(
                    "fallback", AMBIGUOUS_VALUE, room_ids=targets.rooms, device_types=list(types)
                )
            size = number[0] if number is not None else _DEFAULT_DELTA.get(cap, 1.0)
            delta = direction * size
            for device in devices:
                if device.capability(cap) is None:
                    if len(devices) == 1:
                        return self._unsupported(device, action)
                    continue
                current, fresh = self.snap.reading(device, cap)
                if not fresh or not isinstance(current, int | float) or isinstance(current, bool):
                    self.guardrails.append(STATE_UNKNOWN)
                    return Decision(
                        "clarify",
                        STATE_UNKNOWN,
                        questions=[
                            f"Chưa có số đo mới của {device.name}, nên trợ lý không tính "
                            "được mức tăng giảm. Bạn muốn đặt giá trị cụ thể bao nhiêu?"
                        ],
                        context=ConversationContext(
                            intent="control",
                            action="set",
                            capability=cap,
                            device_ids=[device.id],
                            device_type=device.type,
                            room_id=device.room_id,
                            missing=["value"],
                        ),
                    )
                # The target is not computed here. The step is a relative change, resolved by the
                # shared planner path from the authoritative reading (domain/relative.py), with its
                # base stored for the execution recheck (ADR 0016, 15).
                steps.append(
                    ProposedStep(
                        device_id=device.id,
                        capability=cap,
                        relative=RelativeOp(
                            operation="increase" if delta > 0 else "decrease",
                            delta=abs(delta),
                            unit=device.capability(cap).unit,
                        ),
                        why=f"Hiện tại {describe_value(cap, current)}, "
                        f"{'tăng' if delta > 0 else 'giảm'} {abs(delta):g}"[:200],
                    )
                )
        if not steps:
            return Decision(
                "refuse",
                UNSUPPORTED_ACTION,
                "Không có thiết bị nào ở đó hỗ trợ thao tác này.",
                details=details,
            )

        steps, satisfied = self._without_satisfied(steps)
        if satisfied:
            satisfied_names = _names(
                [d for d in devices if any(s.device_id == d.id for s in satisfied)]
            )
            details.append(f"{satisfied_names} đã ở đúng trạng thái yêu cầu, nên không gửi lệnh.")
        if not steps:
            return Decision(
                "answer",
                ALREADY_SATISFIED,
                "Các thiết bị bạn nhắc đã ở đúng trạng thái yêu cầu. Không cần thao tác nào.",
                details=details,
                context=EMPTY_CONTEXT,
                covered=len(satisfied),
            )

        names = _names([d for d in devices if any(s.device_id == d.id for s in steps)])
        verb = _VERB_LABEL[action].capitalize()
        if action in ("set", "on_set") and cap is not None:
            summary = f"{verb} {names}: {describe_value(cap, value)}."
            if action == "on_set":
                summary = f"Bật {names} và đặt {describe_value(cap, value)}."
        elif action == "adjust" and steps:
            summary = f"Điều chỉnh {names}: {_relative_text(steps[0])}."
        else:
            summary = f"{verb} {names}."

        if (
            action == "set"
            and cap is CapabilityKind.BRIGHTNESS
            and _all_reported_off(devices, self.snap)
        ):
            details.append(
                "Đèn đang tắt: chỉ đổi độ sáng, đèn vẫn tắt. "
                "Nói “bật đèn ở mức …%” để bật đèn cùng độ sáng."
            )

        first_room = devices[0].room_id if devices else None
        context = ConversationContext(
            intent="control",
            action=action,
            capability=cap if cap is not None else (steps[0].capability if steps else None),
            value=value if isinstance(value, bool | int | float | str) else None,
            delta=delta,
            device_type=devices[0].type if len(types) == 1 else None,
            device_ids=[d.id for d in devices][:8],
            room_id=first_room,
            all_matching=targets.all_matching,
            temporal=temporal,
        )
        proposal = Proposal(status=ProposalStatus.PLAN, summary=summary[:300], steps=steps[:8])
        if len(steps) > 8:
            details.append("Kế hoạch chỉ gồm 8 bước đầu; hãy chia nhỏ yêu cầu.")
        if temporal is not None and temporal.kind == "future":
            self.guardrails.append(TEMPORAL_ADVISORY)
            label = temporal_label(temporal, self.snap.now)
            return Decision(
                "advisory",
                TEMPORAL_ADVISORY,
                f"Gợi ý cho {label}: {summary}"[:300],
                proposal=proposal,
                details=[
                    *details,
                    "Trợ lý chưa hẹn giờ được: không có thao tác nào được lên lịch "
                    "hay thực hiện. Hãy gửi lại yêu cầu vào lúc đó.",
                ],
                context=context,
                temporal=temporal,
            )
        return Decision(
            "plan",
            "DETERMINISTIC_COMMAND",
            summary,
            proposal=proposal,
            details=details,
            context=context,
        )

    @staticmethod
    def _binary_step(device: Device, action: str) -> ProposedStep | None:
        def step(kind: CapabilityKind, value: object) -> ProposedStep:
            return ProposedStep(
                device_id=device.id, capability=kind, value=value, why="Theo yêu cầu"
            )

        if action in ("lock", "unlock"):
            if device.capability(CapabilityKind.LOCK) is None:
                return None
            return step(CapabilityKind.LOCK, "locked" if action == "lock" else "unlocked")
        if device.type is DeviceType.LOCK:
            return None  # "mở/đóng cửa" on a lock is ambiguous: say "mở khóa" or "khóa cửa"
        if device.capability(CapabilityKind.POSITION) is not None and action in ("open", "close"):
            return step(CapabilityKind.POSITION, 100 if action == "open" else 0)
        if device.capability(CapabilityKind.ON_OFF) is None:
            return None
        if action in ("on", "open"):
            return step(CapabilityKind.ON_OFF, True)
        if action == "off":
            return step(CapabilityKind.ON_OFF, False)
        return None

    def _unsupported(self, device: Device, action: str) -> Decision:
        if device.type is DeviceType.LOCK:
            return Decision(
                "clarify",
                UNSUPPORTED_ACTION,
                questions=[f"Với {device.name}, hãy nói rõ “mở khóa” hoặc “khóa cửa”."],
                context=self.context,
            )
        verb = _VERB_LABEL.get(action, "điều khiển")
        return Decision(
            "refuse", UNSUPPORTED_ACTION, f"{device.name} không hỗ trợ thao tác {verb}."
        )

    def _answer(self, targets: Targets) -> Decision:
        if targets.named or targets.types:
            devices = list(targets.named)
            for kind in targets.types:
                devices.extend(
                    d for d in self.snap.of_type(kind, targets.rooms or None) if d not in devices
                )
        elif targets.rooms:
            devices = [d for d in self.snap.devices if d.room_id in targets.rooms]
        elif self.context.device_ids:
            devices = [d for d in (self.snap.by_id(i) for i in self.context.device_ids) if d]
        else:
            devices = list(self.snap.devices)
        lines = []
        for device in devices[:12]:
            parts = []
            stale = False
            for cap in device.capabilities:
                value, fresh = self.snap.reading(device, cap.kind)
                if value is None:
                    continue
                stale = stale or not fresh
                parts.append(describe_reading(cap.kind, value))
            state = ", ".join(parts) if parts else "chưa có dữ liệu"
            if stale:
                state += " (dữ liệu chưa mới, có thể đã thay đổi)"
            if not self.snap.online(device):
                state += " (mất kết nối)"
            lines.append(f"{device.name}: {state}.")
        context = ConversationContext(
            intent="query",
            device_ids=[d.id for d in devices][:8],
            device_type=devices[0].type if len({d.type for d in devices}) == 1 else None,
            room_id=devices[0].room_id if len({d.room_id for d in devices}) == 1 else None,
        )
        return Decision(
            "answer", "STATUS_QUERY", "Trạng thái hiện tại:", details=lines, context=context
        )


def route(
    message: str,
    context: ConversationContext,
    snap: Snapshot,
    preference: AppliedPreference | None = None,
) -> Decision:
    """Route one request. Pure: reads the snapshot, never changes anything. ``preference`` is the
    person's own usable comfort preference, already checked for retention and ownership."""
    return _Router(message, context, snap, preference).route()
