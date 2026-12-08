"""The WebSocket transport hands the caller's role to the hub: guests get the filtered stream."""

from types import SimpleNamespace

from smarthome.api.ws_security import attach_authorized
from smarthome.domain.capabilities import Role


class RecordingHub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, bool]] = []

    def attach(
        self, home_id: str, session_key: str, *, restricted: bool = False
    ) -> SimpleNamespace:
        self.calls.append((home_id, session_key, restricted))
        return SimpleNamespace(subscription=SimpleNamespace(), snapshot=None, frame=b"")


class StubAuthorization:
    def __init__(self, role: Role) -> None:
        self.context = SimpleNamespace(home_id="home-demo", session_key="session-key", role=role)
        self.bound: object | None = None

    def authorize(self) -> None:
        return None

    def bind(self, subscription: object) -> None:
        self.bound = subscription


def test_guest_attaches_to_the_restricted_stream() -> None:
    hub = RecordingHub()
    attach_authorized(hub, StubAuthorization(Role.GUEST))  # type: ignore[arg-type]
    assert hub.calls == [("home-demo", "session-key", True)]


def test_member_and_owner_attach_to_the_full_stream() -> None:
    hub = RecordingHub()
    attach_authorized(hub, StubAuthorization(Role.MEMBER))  # type: ignore[arg-type]
    attach_authorized(hub, StubAuthorization(Role.OWNER))  # type: ignore[arg-type]
    assert [restricted for _, _, restricted in hub.calls] == [False, False]
