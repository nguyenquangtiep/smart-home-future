"""Demo sign-in: configuration gate, account selection and the per-address limiter (no database)."""

import pytest

from smarthome.auth.demo_login import (
    DemoLoginLimiter,
    demo_account,
    demo_login_active,
    demo_roles_available,
    scope_violation,
)
from smarthome.auth.store import HomeRole
from smarthome.core.config import ConfigError, Settings
from smarthome.domain.capabilities import Role

DSN = "postgresql://smarthome:unused@127.0.0.1:5432/smarthome"
PASSWORD = "demo-owner-passphrase-0123"


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "environment": "staging",
        "database_url": DSN,
        "allowed_origins": ("https://demo.example",),
        "demo_login_enabled": True,
        "demo_owner_password": PASSWORD,
        "demo_member_password": "demo-member-passphrase-0123",
        "demo_guest_password": "demo-guest-passphrase-0123",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_demo_login_is_off_by_default() -> None:
    values = settings(demo_login_enabled=False)
    assert demo_login_active(values) is False
    assert demo_roles_available(values) == []


def test_all_three_roles_are_available_when_enabled_with_passwords() -> None:
    values = settings()
    assert demo_login_active(values) is True
    assert demo_roles_available(values) == ["owner", "member", "guest"]


@pytest.mark.parametrize("environment", ["production"])
def test_demo_login_is_refused_at_startup_in_production(environment: str) -> None:
    with pytest.raises(ConfigError, match="never in production"):
        settings(environment=environment)


def test_demo_login_needs_a_database() -> None:
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        settings(database_url=None)


def test_a_role_without_a_usable_password_is_not_offered() -> None:
    values = settings(demo_guest_password=None, demo_member_password="too-short")
    assert demo_roles_available(values) == ["owner"]
    assert demo_account(values, "guest") is None
    assert demo_account(values, "member") is None


def test_account_is_one_of_the_three_synthetic_users_on_the_demo_domain() -> None:
    owner = demo_account(settings(), "owner")
    assert owner is not None
    assert owner.user_id == "user-owner"
    assert owner.email == "user-owner@demo.invalid"
    assert owner.password == PASSWORD
    guest = demo_account(settings(), "guest")
    assert guest is not None
    assert guest.email == "user-guest@demo.invalid"


def test_limiter_allows_the_configured_number_then_waits() -> None:
    now = [0.0]
    limiter = DemoLoginLimiter(max_per_ip=2, window_s=60.0, clock=lambda: now[0])
    assert limiter.retry_after_s("203.0.113.5") is None
    assert limiter.retry_after_s("203.0.113.5") is None
    wait = limiter.retry_after_s("203.0.113.5")
    assert wait is not None and 1 <= wait <= 60


def test_limiter_counts_each_address_separately_and_recovers_after_the_window() -> None:
    now = [0.0]
    limiter = DemoLoginLimiter(max_per_ip=1, window_s=60.0, clock=lambda: now[0])
    assert limiter.retry_after_s("198.51.100.1") is None
    assert limiter.retry_after_s("198.51.100.1") is not None
    assert limiter.retry_after_s("198.51.100.2") is None
    now[0] = 61.0
    assert limiter.retry_after_s("198.51.100.1") is None


def test_full_table_of_active_addresses_never_grows_past_its_bound() -> None:
    """Regression: the table used to exceed its bound when every tracked address was active."""
    now = [0.0]
    limiter = DemoLoginLimiter(max_per_ip=5, window_s=60.0, clock=lambda: now[0], max_tracked=3)
    for n in range(3):
        assert limiter.retry_after_s(f"192.0.2.{n}") is None
    assert limiter.tracked_addresses() == 3
    # A new address while all three are still active is refused, and the table does not grow.
    refused = limiter.retry_after_s("192.0.2.99")
    assert refused is not None and refused >= 1
    assert limiter.tracked_addresses() == 3
    # Known addresses keep their own count.
    assert limiter.retry_after_s("192.0.2.0") is None
    # Once the window passes, the idle addresses are forgotten and a new address is admitted.
    now[0] = 61.0
    assert limiter.retry_after_s("192.0.2.99") is None
    assert limiter.tracked_addresses() <= 3


def _owner_homes(role: Role = Role.OWNER, home: str = "home-demo") -> list[HomeRole]:
    return [HomeRole(home_id=home, name="Nhà", role=role)]


def test_scope_accepts_the_synthetic_owner_on_the_demo_home() -> None:
    account = demo_account(settings(), "owner")
    assert account is not None
    assert scope_violation(account, "user-owner", "user-owner@demo.invalid", _owner_homes()) is None


def test_scope_refuses_a_different_identity_or_a_real_looking_email() -> None:
    account = demo_account(settings(), "owner")
    assert account is not None
    assert (
        scope_violation(account, "user-other", "user-owner@demo.invalid", _owner_homes())
        == "identity"
    )
    assert scope_violation(account, "user-owner", "owner@example.com", _owner_homes()) == "identity"


def test_scope_refuses_another_home_or_several_homes() -> None:
    account = demo_account(settings(), "owner")
    assert account is not None
    email = "user-owner@demo.invalid"
    assert scope_violation(account, "user-owner", email, _owner_homes(home="home-b")) == "home"
    two = _owner_homes() + _owner_homes(home="home-b")
    assert scope_violation(account, "user-owner", email, two) == "home"
    assert scope_violation(account, "user-owner", email, []) == "home"


def test_scope_refuses_a_changed_membership_role() -> None:
    account = demo_account(settings(), "guest")
    assert account is not None
    assert (
        scope_violation(account, "user-guest", "user-guest@demo.invalid", _owner_homes(Role.OWNER))
        == "role"
    )
    assert (
        scope_violation(account, "user-guest", "user-guest@demo.invalid", _owner_homes(Role.GUEST))
        is None
    )


def test_only_a_non_dev_demo_domain_identity_is_a_demo_session() -> None:
    from smarthome.auth.demo_login import is_demo_identity

    assert is_demo_identity("user-owner@demo.invalid", dev=False)
    # The development identity may reuse a demo user id but is never a public demo session.
    assert not is_demo_identity("user-owner@demo.invalid", dev=True)
    assert not is_demo_identity("owner@example.com", dev=False)


# ---- visitor group (V5.0.4) -------------------------------------------------------------------


def test_a_demo_group_is_an_issued_token_shape_only() -> None:
    from smarthome.auth.demo_login import demo_group_from, new_demo_group

    issued = new_demo_group()
    assert len(issued) == 43
    assert demo_group_from(issued) == issued
    for forged in (None, "", "short", issued + "x", issued[:-1] + "!", "a" * 42 + "\n"):
        assert demo_group_from(forged) is None


def test_demo_binding_follows_the_group_and_never_collapses_to_none() -> None:
    from smarthome.auth.demo_login import demo_binding

    group = "g" * 43
    assert demo_binding(group, "session-1") == demo_binding(group, "session-2")
    assert demo_binding(group, "session-1") != demo_binding("h" * 43, "session-1")
    # Without a group the server session is the visitor; without either, still a digest.
    assert demo_binding(None, "session-1") != demo_binding(None, "session-2")
    assert len(demo_binding(None, None)) == 64
    for value in (demo_binding(group, None), demo_binding(None, "s")):
        assert len(value) == 64 and value == value.lower()


def test_binding_of_is_none_for_household_actors() -> None:
    from smarthome.control.policy import Actor, binding_of
    from smarthome.domain.capabilities import Role

    household = Actor(user_id="u", home_id="h", role=Role.OWNER, demo_binding="x" * 64)
    demo = Actor(
        user_id="u", home_id="h", role=Role.OWNER, demo_session=True, demo_binding="x" * 64
    )
    assert binding_of(household) is None
    assert binding_of(demo) == "x" * 64
