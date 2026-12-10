"""Bounded conversation context for planning (V5.0.3).

The browser keeps the conversation and sends the earlier turns with each planning request. The
server stores none of it, so one visitor's turns can never reach another session: there is no
shared conversation state to mix up. Turns are untrusted input. They help the model resolve
"phòng khách nha" or "đổi thành 25 độ", but they never authorize anything: every proposed step is
checked again by the policy engine against the current device state, and an old plan is never run
because a turn mentions it.

Nothing here is logged or stored. Only the number of turns appears in log lines.
"""

import re
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_TURNS = 10
MAX_TURN_CHARS = 600
MAX_HISTORY_CHARS = 4_000

# Our own prompt delimiters. Text that imitates them is neutralised so a turn cannot close the
# data block and pose as instructions or as the current request.
_DELIMITER = re.compile(r"<\s*/?\s*(household_data|conversation|turn|request)\b[^>]*>", re.I)


class TurnRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: TurnRole
    text: Annotated[str, Field(min_length=1, max_length=MAX_TURN_CHARS)]

    @field_validator("text")
    @classmethod
    def _strip(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("turn text must not be blank")
        return stripped


def check_history(turns: list[Turn]) -> list[Turn]:
    """Reject history over the total size bound (each turn is bounded by its own field)."""
    if sum(len(turn.text) for turn in turns) > MAX_HISTORY_CHARS:
        raise ValueError(f"history must be at most {MAX_HISTORY_CHARS} characters in total")
    return turns


def neutralize(text: str) -> str:
    return _DELIMITER.sub("[thẻ đã loại bỏ]", text)


def render(turns: list[Turn]) -> str:
    """The earlier turns as one data block, oldest first. Empty when there are none."""
    if not turns:
        return ""
    lines = [f'<turn role="{turn.role.value}">{neutralize(turn.text)}</turn>' for turn in turns]
    return "<conversation>\n" + "\n".join(lines) + "\n</conversation>\n"
