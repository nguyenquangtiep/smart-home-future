"""Demo sign-in: configuration gate, account selection and the per-address limiter (no database)."""

import pytest

from smarthome.auth.demo_login import (
    DemoLoginLimiter,
    demo_account,
    demo_login_active,
    demo_roles_available,
)
from smarthome.core.config import ConfigError, Settings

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
