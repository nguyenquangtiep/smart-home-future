"""Applied migrations are history: they must never be edited (AC-06-12). Change the schema with a
new migration instead. Line endings are normalised so Windows and Linux checkouts agree."""

import hashlib

import pytest

from smarthome.persistence.migrate import MIGRATIONS_DIR, discover

# sha256 of each file's text with "\n" newlines.
FROZEN = {
    "0001_commands_audit.up.sql": (
        "27c9e99d81741ccde6e5d99756aa8e7e9cafb09b7213a1a1b1c3716b43e75c69"
    ),
    "0001_commands_audit.down.sql": (
        "592ee97cd74a6788a2be3822f9e43c2dfe537484167dd56d35d955b31b588335"
    ),
    # V5.0.2 adds 0007; the schema version deployed with V5 (0006) must stay byte-identical.
    "0006_ai_interactions.up.sql": (
        "7482228e656fcd0427ce14a6509db0a87148d8bea5cbe8331a75443aa897e64a"
    ),
    "0006_ai_interactions.down.sql": (
        "a75175b030ace161fa6ac8add5151882b27bb92f35a080bc52b2842ce7280ae0"
    ),
    # V5.0.3 adds 0008; 0007 (deployed with V5.0.2) must stay byte-identical.
    "0007_ai_quota.up.sql": ("7b84f21c90456c24a00c73248ad60491a408ac67f9032f32c2d253ddc849676f"),
    "0007_ai_quota.down.sql": ("44660f7234e30993c1184ab4e6a737f98fcf19c14e55940904c982aafe4bac44"),
    # V5.0.3 deployed 0008; V5.0.4 adds 0009, so 0008 must stay byte-identical from now on.
    "0008_ai_routing.up.sql": ("351499e0b63b0c86aa844864a5357234786d6b8080a2a064031508bae16c8951"),
    "0008_ai_routing.down.sql": (
        "3dfddbdf999fff60408e733087c758ab87caa2bb72d2ce2d9b175db65889d9f7"
    ),
}


@pytest.mark.parametrize(("name", "digest"), sorted(FROZEN.items()))
def test_frozen_migration_is_unchanged(name: str, digest: str) -> None:
    text = (MIGRATIONS_DIR / name).read_text(encoding="utf-8").replace("\r\n", "\n")
    assert hashlib.sha256(text.encode()).hexdigest() == digest


def test_migrations_are_contiguous_and_reversible() -> None:
    migrations = discover()
    assert [m.version for m in migrations] == list(range(1, 15))
    assert [m.name for m in migrations] == [
        "commands_audit",
        "home_config",
        "auth",
        "scenes",
        "plans",
        "ai_interactions",
        "ai_quota",
        "ai_routing",
        "demo_visitor_binding",
        "ai_denial_outcomes",
        "plan_notes",
        "plan_awaiting_replacement",
        "personal_preferences",
        "ai_interaction_provenance",
    ]
    assert all(m.down_sql.strip() for m in migrations)
