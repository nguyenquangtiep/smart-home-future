"""S2-05: secret references, redaction, URL/host/network policy and TLS context (AC-09-10 A).

Synthetic sentinel tokens only. No DNS, no socket: resolvers are injected fakes.
"""

import asyncio
import ssl

import pytest
from pydantic import SecretStr

from smarthome.core.config import ConfigError, Settings
from smarthome.domain.models import GatewayConnection
from smarthome.gateway.endpoint import EndpointPolicy, EndpointPolicyError
from smarthome.gateway.factory import check_home_assistant, home_assistant_factory
from smarthome.gateway.ha.gateway import HomeAssistantGateway
from smarthome.gateway.lifecycle import (
    GatewayContext,
    GatewayFailure,
    GatewayFatalError,
    GatewayState,
)
from smarthome.gateway.secrets import (
    HA_TOKEN_REF,
    SecretRefError,
    SettingsSecretResolver,
    check_secret_ref,
)

SENTINEL = "sentinel-token-7c1e-do-not-log"


def ha(gid: str = "ha-1", home: str = "home-a", **kw: object) -> GatewayConnection:
    values: dict[str, object] = {"url": "https://ha.lan:8123", "secret_ref": HA_TOKEN_REF}
    values.update(kw)
    return GatewayConnection(id=gid, home_id=home, kind="home_assistant", name=gid, **values)  # type: ignore[arg-type]


# ---- secret references -------------------------------------------------------------------


@pytest.mark.parametrize(
    "ref",
    [
        None,
        "",
        " SMARTHOME_HA_TOKEN",
        "SMARTHOME_HA_TOKEN ",
        "smarthome_ha_token",
        "SMARTHOME_DATABASE_URL",
        "HA_TOKEN",
        "env:SMARTHOME_HA_TOKEN",
        "file:///run/secrets/ha",
        "../../etc/passwd",
        "/run/secrets/SMARTHOME_HA_TOKEN",
    ],
)
def test_only_the_exact_allowlisted_reference_is_accepted(ref: str | None) -> None:
    with pytest.raises(SecretRefError) as caught:
        check_secret_ref(ref)
    assert caught.value.code == "SECRET_REF_UNSUPPORTED"
    assert check_secret_ref("SMARTHOME_HA_TOKEN") == HA_TOKEN_REF


def test_resolver_never_reads_arbitrary_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMARTHOME_DATABASE_URL", SENTINEL)
    resolver = SettingsSecretResolver({HA_TOKEN_REF: None})
    with pytest.raises(SecretRefError):
        resolver.bind([ha(secret_ref="SMARTHOME_DATABASE_URL")])
    with pytest.raises(ValueError):
        SettingsSecretResolver({"SMARTHOME_DATABASE_URL": SecretStr(SENTINEL)})


@pytest.mark.parametrize("value", [None, "", "   ", "\t\n"])
def test_blank_or_missing_token_is_missing(value: str | None) -> None:
    resolver = SettingsSecretResolver({HA_TOKEN_REF: None if value is None else SecretStr(value)})
    gateway = ha()
    resolver.bind([gateway])
    with pytest.raises(SecretRefError) as caught:
        resolver.resolve(gateway)
    assert caught.value.code == "SECRET_MISSING"


def test_secret_is_bound_to_one_gateway_and_home() -> None:
    resolver = SettingsSecretResolver({HA_TOKEN_REF: SecretStr(SENTINEL)})
    first, other_home = ha("ha-1", "home-a"), ha("ha-2", "home-b")
    with pytest.raises(SecretRefError) as caught:
        resolver.bind([first, other_home])
    assert caught.value.code == "SECRET_SHARED" and SENTINEL not in str(caught.value)
    resolver.bind([first])
    assert resolver.resolve(first).get_secret_value() == SENTINEL
    for stranger in (other_home, ha("ha-1", "home-b")):  # same id, other home: not the binding
        with pytest.raises(SecretRefError) as caught:
            resolver.resolve(stranger)
        assert caught.value.code == "SECRET_NOT_BOUND"


def test_disabled_gateway_is_never_bound_or_resolved() -> None:
    resolver = SettingsSecretResolver({HA_TOKEN_REF: None})
    disabled = ha(enabled=False, secret_ref="anything-at-all")
    resolver.bind([disabled])  # no validation, no lookup
    with pytest.raises(SecretRefError) as caught:
        resolver.resolve(disabled)
    assert caught.value.code == "GATEWAY_DISABLED"


def test_settings_token_is_secret_and_blank_means_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(_env_file=None, ha_token=SENTINEL)
    assert SENTINEL not in repr(settings) and SENTINEL not in str(settings)
    assert SENTINEL not in settings.model_dump_json()
    assert SENTINEL not in str(settings.model_dump())
    assert Settings(_env_file=None, ha_token="   ").ha_token is None
    monkeypatch.setenv("SMARTHOME_HA_TOKEN", "")
    assert Settings(_env_file=None).ha_token is None


# ---- URL policy --------------------------------------------------------------------------

POLICY = EndpointPolicy(["ha.lan:8123", "[fd00::5]:8443"], ["10.0.0.0/24", "fd00::/64"])


def test_valid_https_url_becomes_a_verified_wss_endpoint() -> None:
    endpoint = POLICY.validate_url("https://HA.lan:8123/")
    assert endpoint.tls and endpoint.host == "ha.lan" and endpoint.port == 8123
    assert endpoint.websocket_url == "wss://ha.lan:8123/api/websocket"
    v6 = POLICY.validate_url("https://[fd00::5]:8443")
    assert v6.websocket_url == "wss://[fd00::5]:8443/api/websocket"


@pytest.mark.parametrize(
    ("url", "code"),
    [
        (None, "URL_INVALID"),
        ("", "URL_INVALID"),
        ("https://ha.lan:8123 /", "URL_INVALID"),
        ("wss://ha.lan:8123", "URL_SCHEME"),
        ("ftp://ha.lan:8123", "URL_SCHEME"),
        ("https://user:pass@ha.lan:8123", "URL_CREDENTIALS"),
        ("https://user@ha.lan:8123", "URL_CREDENTIALS"),
        ("https://ha.lan:8123/?next=x", "URL_QUERY"),
        ("https://ha.lan:8123/#frag", "URL_QUERY"),
        ("https://ha.lan:8123/api/websocket", "URL_PATH"),
        ("https://ha.lan", "HOST_NOT_ALLOWED"),  # effective port 443 is not allowlisted
        ("https://ha.lan:8124", "HOST_NOT_ALLOWED"),
        ("https://evil.example:8123", "HOST_NOT_ALLOWED"),
        ("https://ha.lan:99999", "URL_INVALID"),
        ("http://ha.lan:8123", "TLS_REQUIRED"),
    ],
)
def test_unsafe_urls_are_rejected(url: str | None, code: str) -> None:
    with pytest.raises(EndpointPolicyError) as caught:
        POLICY.validate_url(url)
    assert caught.value.code == code
    assert "pass" not in str(caught.value)


def test_plaintext_only_for_allowlisted_loopback_in_local_test() -> None:
    local = EndpointPolicy(
        ["127.0.0.1:8123", "ha.lan:8123"], allow_insecure_local=True, permissive=True
    )
    assert local.validate_url("http://127.0.0.1:8123").websocket_url == (
        "ws://127.0.0.1:8123/api/websocket"
    )
    with pytest.raises(EndpointPolicyError, match="TLS_REQUIRED"):
        local.validate_url("http://ha.lan:8123")  # not loopback
    with pytest.raises(EndpointPolicyError, match="TLS_REQUIRED"):
        EndpointPolicy(["127.0.0.1:8123"]).validate_url("http://127.0.0.1:8123")  # flag off
    with pytest.raises(EndpointPolicyError, match="INSECURE_NOT_ALLOWED"):
        EndpointPolicy(["127.0.0.1:8123"], allow_insecure_local=True, permissive=False)


def test_settings_refuse_insecure_gateway_outside_local_and_invalid_lists() -> None:
    strict = {
        "environment": "production",
        "database_url": "postgresql://u:p@127.0.0.1:1/x",
        "allowed_origins": ("https://home.example",),
    }
    with pytest.raises(ConfigError, match="HA_ALLOW_INSECURE_LOCAL"):
        Settings(_env_file=None, ha_allow_insecure_local=True, **strict)
    with pytest.raises(ConfigError, match="NETWORK_TOO_BROAD"):
        Settings(_env_file=None, ha_allowed_networks="0.0.0.0/0")
    with pytest.raises(ConfigError, match="NETWORK_FORBIDDEN"):
        Settings(_env_file=None, ha_allowed_networks="169.254.0.0/16")
    with pytest.raises(ConfigError, match="ALLOWLIST_INVALID"):
        Settings(_env_file=None, ha_allowed_hosts="ha.lan")  # port is mandatory
    ok = Settings(_env_file=None, ha_allowed_hosts="ha.lan:8123, 10.0.0.5:8123")
    assert ok.ha_allowed_hosts == ("ha.lan:8123", "10.0.0.5:8123")


# ---- address policy and pinning contract -------------------------------------------------


@pytest.mark.parametrize(
    ("addresses", "code"),
    [
        (["10.0.1.5"], "ADDRESS_NOT_ALLOWED"),  # outside 10.0.0.0/24
        (["8.8.8.8"], "ADDRESS_NOT_ALLOWED"),  # public
        (["169.254.169.254"], "ADDRESS_FORBIDDEN"),  # cloud metadata, link-local
        (["::ffff:169.254.169.254"], "ADDRESS_FORBIDDEN"),  # IPv4-mapped
        (["fe80::1"], "ADDRESS_FORBIDDEN"),
        (["224.0.0.1"], "ADDRESS_FORBIDDEN"),
        (["0.0.0.0"], "ADDRESS_FORBIDDEN"),
        (["127.0.0.1"], "ADDRESS_NOT_ALLOWED"),  # loopback is not in the LAN allowlist
        (["10.0.0.5", "8.8.8.8"], "ADDRESS_NOT_ALLOWED"),  # every address must pass
        ([], "ADDRESS_NONE"),
        (["not-an-ip"], "ADDRESS_INVALID"),
    ],
)
def test_every_resolved_address_must_be_allowlisted_and_safe(
    addresses: list[str], code: str
) -> None:
    endpoint = POLICY.validate_url("https://ha.lan:8123")
    with pytest.raises(EndpointPolicyError) as caught:
        POLICY.check_addresses(endpoint, addresses)
    assert caught.value.code == code


def test_pinned_endpoint_rechecks_each_resolution_and_keeps_tls_name() -> None:
    async def body() -> None:
        endpoint = POLICY.validate_url("https://ha.lan:8123")
        answers = iter([["10.0.0.5", "10.0.0.5"], ["8.8.8.8"]])
        calls: list[tuple[str, int]] = []

        async def resolver(host: str, port: int) -> list[str]:
            calls.append((host, port))
            return next(answers)

        pinned = await POLICY.resolve_pinned(endpoint, resolver)
        assert [str(a) for a in pinned.addresses] == ["10.0.0.5"]
        assert pinned.server_hostname == "ha.lan"  # TLS verifies the name, not the IP
        with pytest.raises(EndpointPolicyError, match="ADDRESS_NOT_ALLOWED"):
            await POLICY.resolve_pinned(endpoint, resolver)  # rebinding to a public address
        assert calls == [("ha.lan", 8123), ("ha.lan", 8123)]

    asyncio.run(body())


def test_tls_context_always_verifies_and_a_missing_ca_file_is_fatal(tmp_path) -> None:  # noqa: ANN001
    context = POLICY.tls_context()
    assert context.verify_mode is ssl.CERT_REQUIRED and context.check_hostname
    missing = EndpointPolicy(["ha.lan:8123"], ca_file=str(tmp_path / "nope.pem"))
    with pytest.raises(EndpointPolicyError, match="CA_FILE_MISSING"):
        missing.tls_context()
    garbage = tmp_path / "bad.pem"
    garbage.write_text("not a certificate")
    with pytest.raises(EndpointPolicyError, match="CA_FILE_INVALID"):
        EndpointPolicy(["ha.lan:8123"], ca_file=str(garbage)).tls_context()


# ---- Home Assistant factory gate ---------------------------------------------------------


def _context(token: str | None, **policy: object) -> GatewayContext:
    secrets = SettingsSecretResolver({HA_TOKEN_REF: None if token is None else SecretStr(token)})
    endpoints = EndpointPolicy(["ha.lan:8123"], ["10.0.0.0/24"], **policy)  # type: ignore[arg-type]
    return GatewayContext(settings=object(), secrets=secrets, endpoints=endpoints)


@pytest.mark.parametrize(
    ("gateway", "token", "failure"),
    [
        (ha(url="https://op:pw@ha.lan:8123"), SENTINEL, GatewayFailure.URL_REJECTED),
        (ha(url="http://ha.lan:8123"), SENTINEL, GatewayFailure.URL_REJECTED),
        (ha(), None, GatewayFailure.SECRET_MISSING),
        (ha(), "  ", GatewayFailure.SECRET_MISSING),
    ],
)
def test_home_assistant_gate_fails_closed_without_leaking(
    gateway: GatewayConnection, token: str | None, failure: GatewayFailure
) -> None:
    context = _context(token)
    context.secrets.bind([gateway])  # type: ignore[attr-defined]
    with pytest.raises(GatewayFatalError) as caught:
        check_home_assistant(gateway, context)
    assert caught.value.failure is failure
    assert SENTINEL not in str(caught.value) and "pw@" not in str(caught.value)


def test_valid_home_assistant_configuration_builds_an_inactive_gateway_without_commands() -> None:
    """S2-06 (replaces the S2-05 ADAPTER_NOT_IMPLEMENTED gate, obsolete now that the protocol
    client exists): a valid configuration yields an INACTIVE HomeAssistantGateway that opened
    nothing, is not READY and refuses commands (no mapping before S2-07)."""
    gateway = ha()
    context = _context(SENTINEL)
    context.secrets.bind([gateway])  # type: ignore[attr-defined]
    check_home_assistant(gateway, context)  # every gate passes
    built = home_assistant_factory(gateway, [], context)
    assert isinstance(built, HomeAssistantGateway)
    assert built.lifecycle.state is GatewayState.INACTIVE
    assert built.commands_enabled is True  # S2-08: admission per capability; nothing is started
    assert built._run_task is None and built._session is None  # nothing started, no socket
    assert SENTINEL not in repr(built) and SENTINEL not in str(vars(built))
