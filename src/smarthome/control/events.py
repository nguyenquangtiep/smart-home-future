"""Synchronous immutable capture boundary. Transport assigns stream/sequence later."""

from datetime import datetime
from typing import Literal, Protocol

from pydantic import model_validator

from smarthome.realtime.contracts import AlertData, CommandData, DeviceData, PublicModel


class CapturedEvent(PublicModel):
    home_id: str
    type: Literal["device.view", "command.updated", "safety.alert"]
    emitted_at: datetime
    data: DeviceData | CommandData | AlertData

    @model_validator(mode="after")
    def matching_payload(self):
        expected = {
            "device.view": DeviceData,
            "command.updated": CommandData,
            "safety.alert": AlertData,
        }
        if not isinstance(self.data, expected[self.type]):
            raise ValueError("event type does not match payload")
        return self


class EventSink(Protocol):
    def capture(self, event: CapturedEvent) -> None: ...


class NullEventSink:
    def capture(self, event: CapturedEvent) -> None:
        pass
