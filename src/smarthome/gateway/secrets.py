"""Gateway secret references and their resolution (LLD P0-09 §7, ADR 0009, S2-05).

``GatewayConnection.secret_ref`` stored in the database is a *name*, never a secret. The only
names accepted are the exact entries of ``ALLOWED_SECRET_REFS``; the value comes from the
deployment environment through ``Settings`` (``SecretStr``). Nothing here reads an arbitrary
environment variable, a file path or a URI chosen by the database, and no error message ever
contains a secret value.

One secret belongs to at most one enabled gateway (pilot: one home, one Home Assistant). A second
gateway naming the same secret is refused at startup instead of silently sharing a token across
homes. Disabled gateways are never bound and their secret is never read.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Protocol

from pydantic import SecretStr

from smarthome.domain.models import GatewayConnection

HA_TOKEN_REF = "SMARTHOME_HA_TOKEN"
ALLOWED_SECRET_REFS: frozenset[str] = frozenset({HA_TOKEN_REF})


class SecretRefError(ValueError):
    """A secret reference is unsupported, missing, shared or not bound to this gateway.

    ``code`` is a fixed machine-readable value; the message names the gateway and the reference
    name only (both are configuration identifiers, not secrets).
    """

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.detail = message
        super().__init__(f"{code}: {message}")


def check_secret_ref(ref: str | None) -> str:
    """Return ``ref`` when it is exactly an allowlisted name; raise otherwise.

    Exact comparison only: no trimming, case folding, path, URI or prefix interpretation, so
    ``file:///run/secrets/x``, ``../x`` or ``SMARTHOME_DATABASE_URL`` can never select a value.
    """
    if ref is None or ref not in ALLOWED_SECRET_REFS:
        raise SecretRefError(
            "SECRET_REF_UNSUPPORTED", "the gateway secret reference is not an allowed name"
        )
    return ref


class SecretResolver(Protocol):
    def resolve(self, gateway: GatewayConnection) -> SecretStr:
        """The secret bound to this gateway. Raises SecretRefError; never logs the value."""
        ...


@dataclass(frozen=True)
class _Binding:
    gateway_id: str
    home_id: str


class SettingsSecretResolver:
    """Resolves allowlisted references from values the operator put in the environment.

    ``values`` maps an allowlisted reference to its ``SecretStr`` (or None when unset). Blank or
    whitespace-only values count as missing. ``bind`` must be called with the enabled gateways
    that need a secret before ``resolve``.
    """

    def __init__(self, values: Mapping[str, SecretStr | None]) -> None:
        unknown = set(values) - ALLOWED_SECRET_REFS
        if unknown:
            raise ValueError("only allowlisted secret references can be provided")
        self._values = dict(values)
        self._bindings: dict[str, _Binding] = {}

    @classmethod
    def from_settings(cls, settings: object) -> "SettingsSecretResolver":
        return cls({HA_TOKEN_REF: getattr(settings, "ha_token", None)})

    def bind(self, gateways: Iterable[GatewayConnection]) -> None:
        """Bind each reference to exactly one enabled gateway; refuse sharing."""
        bindings: dict[str, _Binding] = {}
        for gateway in gateways:
            if not gateway.enabled:
                continue  # never bound, never read
            ref = check_secret_ref(gateway.secret_ref)
            owner = bindings.get(ref)
            if owner is not None:
                raise SecretRefError(
                    "SECRET_SHARED",
                    f"gateways {owner.gateway_id!r} and {gateway.id!r} name the same secret "
                    f"{ref}; one secret per gateway is supported",
                )
            bindings[ref] = _Binding(gateway.id, gateway.home_id)
        self._bindings = bindings

    def resolve(self, gateway: GatewayConnection) -> SecretStr:
        if not gateway.enabled:
            raise SecretRefError("GATEWAY_DISABLED", f"gateway {gateway.id!r} is disabled")
        ref = check_secret_ref(gateway.secret_ref)
        binding = self._bindings.get(ref)
        if binding != _Binding(gateway.id, gateway.home_id):
            raise SecretRefError(
                "SECRET_NOT_BOUND", f"secret {ref} is not bound to gateway {gateway.id!r}"
            )
        value = self._values.get(ref)
        if value is None or not value.get_secret_value().strip():
            raise SecretRefError("SECRET_MISSING", f"{ref} is not set for gateway {gateway.id!r}")
        return value
