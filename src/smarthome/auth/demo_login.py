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

import hashlib
import math
import re
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from smarthome.auth.store import HomeRole
from smarthome.core.config import DEMO_LOGIN_ENVIRONMENTS, Settings
from smarthome.demo_home import HOME_ID
from smarthome.domain.capabilities import Role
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


DEMO_EXPECTED_ROLE: dict[DemoRole, Role] = {
    "owner": Role.OWNER,
    "member": Role.MEMBER,
    "guest": Role.GUEST,
}
DEMO_EMAIL_DOMAIN = "@demo.invalid"


def is_demo_identity(email: str, dev: bool) -> bool:
    """True for a session created by a public demo login. The development identity is never a
    demo session, even when its user id matches a demo account."""
    return not dev and email.endswith(DEMO_EMAIL_DOMAIN)


# A demo visitor's group: a random token kept in a browser cookie that survives sign-out and role
# switching. Owner, member and guest sessions of one browser share it, so a member's request can
# be approved by the owner of the same visitor. Visitors with other cookies are isolated from it.
DEMO_GROUP_COOKIE = "smarthome_demo_group"
DEMO_GROUP_MAX_AGE_S = 30 * 24 * 3600
_GROUP_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


def new_demo_group() -> str:
    return secrets.token_urlsafe(32)


def demo_group_from(cookie: str | None) -> str | None:
    """The group token if the cookie has the issued shape, else None (a new group is issued)."""
    return cookie if cookie and _GROUP_TOKEN.fullmatch(cookie) else None


def demo_binding(group: str | None, session_id: str | None) -> str:
    """The visitor a demo session acts for: its group when it has one, else its server session.

    Never None for a demo session: an unbound record would be visible to every visitor. The
    value is a digest, so no cookie or session identifier is stored or returned."""
    if group is not None:
        return hashlib.sha256(f"demo-group:{group}".encode()).hexdigest()
    return hashlib.sha256(f"plan-session:{session_id or 'none'}".encode()).hexdigest()


def scope_violation(
    account: DemoAccount, user_id: str, email: str, homes: list[HomeRole]
) -> str | None:
    """Why this demo account must not get a session, or None when it may.

    Checked before the password is verified and again on the session just created, so a change
    made in between still fails closed. The account must be the predefined synthetic user, on the
    demo domain, with exactly one membership: the simulated demo home, with the role its label
    promises. Anything else (a real person, another home, a changed role) is refused.
    """
    if user_id != account.user_id or email != account.email:
        return "identity"
    if not email.endswith(DEMO_EMAIL_DOMAIN):
        return "identity"
    if len(homes) != 1 or homes[0].home_id != HOME_ID:
        return "home"
    if homes[0].role is not DEMO_EXPECTED_ROLE[account.role]:
        return "role"
    return None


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
        max_tracked: int = _MAX_TRACKED_ADDRESSES,
    ) -> None:
        self._max = max_per_ip
        self._window = window_s
        self._clock = clock
        self._max_tracked = max_tracked
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def retry_after_s(self, address: str | None) -> int | None:
        """None when the attempt is allowed (and counted); otherwise the seconds to wait."""
        key = address or "unknown"
        now = self._clock()
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                if len(self._hits) >= self._max_tracked:
                    self._forget_idle(now)
                if len(self._hits) >= self._max_tracked:
                    # Every tracked address is still inside the window: refuse the new address
                    # instead of growing the table. Fails closed; the table never exceeds its bound.
                    return max(1, math.ceil(self._window))
                hits = self._hits[key] = deque()
            while hits and now - hits[0] >= self._window:
                hits.popleft()
            if len(hits) >= self._max:
                return max(1, math.ceil(self._window - (now - hits[0])))
            hits.append(now)
            return None

    def tracked_addresses(self) -> int:
        with self._lock:
            return len(self._hits)

    def _forget_idle(self, now: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or now - v[-1] >= self._window]:
            del self._hits[key]
