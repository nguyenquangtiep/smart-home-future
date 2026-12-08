"""One-click demo sign-in for the three synthetic demo accounts.

Rules enforced here and in the route that uses them:
  * off unless ``SMARTHOME_DEMO_LOGIN_ENABLED=true``; refused at startup in production;
  * only the three predefined users (``user-owner``, ``user-member``, ``user-guest``) and only
    the simulated demo home; an account with any membership elsewhere is refused;
  * the password stays on the server (runtime secret) and is checked by the normal login path,
    so throttling, session creation and the audit trail are the same as for e-mail sign-in;
  * a sliding-window limit per client address. The window is kept in this process, which is
    correct for the single demo instance; a multi-instance deployment needs a shared limiter.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from smarthome.core.config import DEMO_LOGIN_ENVIRONMENTS, Settings
from smarthome.persistence.seed import DEMO_PASSWORD_MIN_LENGTH

DemoRole = Literal["owner", "member", "guest"]
DEMO_ROLES: tuple[DemoRole, ...] = ("owner", "member", "guest")
DEMO_USER_IDS: dict[DemoRole, str] = {
    "owner": "user-owner",
    "member": "user-member",
    "guest": "user-guest",
}
# Limit the table so a flood of spoofed addresses cannot grow memory without bound.
_MAX_TRACKED_ADDRESSES = 4096


@dataclass(frozen=True)
class DemoAccount:
    role: DemoRole
    user_id: str
    email: str
    password: str


def _runtime_password(settings: Settings, role: DemoRole) -> str | None:
    secret = {
        "owner": settings.demo_owner_password,
        "member": settings.demo_member_password,
        "guest": settings.demo_guest_password,
    }[role]
    if secret is None:
        return None
    value = secret.get_secret_value()
    return value if len(value) >= DEMO_PASSWORD_MIN_LENGTH else None


def demo_login_active(settings: Settings) -> bool:
    return (
        settings.demo_login_enabled
        and settings.environment in DEMO_LOGIN_ENVIRONMENTS
        and settings.database_url is not None
    )


def demo_roles_available(settings: Settings) -> list[DemoRole]:
    """Roles that can sign in right now: the flag is on and the role has a usable password."""
    if not demo_login_active(settings):
        return []
    return [role for role in DEMO_ROLES if _runtime_password(settings, role) is not None]


def demo_account(settings: Settings, role: DemoRole) -> DemoAccount | None:
    """The synthetic account for ``role``, or None when that role is not available."""
    if role not in demo_roles_available(settings):
        return None
    password = _runtime_password(settings, role)
    user_id = DEMO_USER_IDS[role]
    if password is None:  # narrowed for the type checker; demo_roles_available checked it
        return None
    return DemoAccount(role, user_id, f"{user_id}@demo.invalid", password)


class DemoLoginLimiter:
    """At most ``max_per_ip`` demo sign-ins per address in ``window_s`` seconds."""

    def __init__(
        self,
        max_per_ip: int,
        window_s: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max = max_per_ip
        self._window = window_s
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def retry_after_s(self, address: str | None) -> int | None:
        """None when the attempt is allowed (and counted); otherwise the seconds to wait."""
        key = address or "unknown"
        now = self._clock()
        with self._lock:
            if key not in self._hits and len(self._hits) >= _MAX_TRACKED_ADDRESSES:
                self._forget_idle(now)
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= self._window:
                hits.popleft()
            if len(hits) >= self._max:
                return max(1, math.ceil(self._window - (now - hits[0])))
            hits.append(now)
            return None

    def _forget_idle(self, now: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or now - v[-1] >= self._window]:
            del self._hits[key]
