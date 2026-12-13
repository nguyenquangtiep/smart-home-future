"""Application settings loaded from environment variables (prefix ``SMARTHOME_``) or ``.env``."""

import re
from functools import lru_cache
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from smarthome.realtime.limits import RealtimeLimits

Environment = Literal["local", "test", "staging", "production"]
# Environments where in-memory storage, the dev identity, seed-demo, OpenAPI docs and the
# simulator control route are allowed. Everything else is the strict (fail-closed) mode.
PERMISSIVE_ENVIRONMENTS: frozenset[str] = frozenset({"local", "test"})
# Demo sign-in is never available in production, even with the flag set.
DEMO_LOGIN_ENVIRONMENTS: frozenset[str] = frozenset({"local", "test", "staging"})


class ConfigError(RuntimeError):
    """The configuration is unsafe or inconsistent; the application must not start."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SMARTHOME_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Smart Home Future API"
    environment: Environment = "local"
    log_level: str = "INFO"
    # AI planning (P0-15A). The key comes from the environment only, never from the repository.
    # "none" disables live calls: the planning endpoint then answers llm_unavailable.
    llm_provider: Literal["none", "anthropic", "gemini"] = "none"
    llm_api_key: SecretStr | None = None
    # Empty means the provider's default model (agent/llm.py DEFAULT_MODELS).
    llm_model: str | None = None
    llm_timeout_s: float = Field(default=8.0, gt=0, le=30)
    # Tool calling (Phase 6A, agent/tool_loop.py). Off by default: the text path stays the only
    # path until a live provider is validated with it. The limits bound every planning request
    # that uses the loop.
    ai_tool_calling_enabled: bool = False
    ai_tool_max_iterations: int = Field(default=4, ge=1, le=8)
    ai_tool_max_calls: int = Field(default=6, ge=0, le=16)
    ai_tool_timeout_s: float = Field(default=20.0, gt=0, le=60)
    ai_tool_max_total_tokens: int = Field(default=20_000, ge=1_000, le=200_000)
    # Working-memory lifetime of a conversation context (ADR 0016, 3.2). It slides: each accepted
    # planning reply renews it; background and restore paths do not.
    ai_context_ttl_s: int = Field(default=1800, ge=60, le=86_400)
    # AI provider quota (V5.0.2, agent/quota.py). Application budgets sit below the provider
    # limits the owner confirmed for the Google project (free tier, shared by every application
    # of that project, may change): 15 requests/minute, 250,000 tokens/minute, 500 requests/day.
    # The daily reserve is left outside the application for other users of the same project.
    ai_provider_daily_limit: int = Field(default=500, ge=1)
    ai_provider_per_minute_limit: int = Field(default=15, ge=1)
    ai_provider_tokens_per_minute: int = Field(default=250_000, ge=1)
    ai_quota_reserved_daily: int = Field(default=100, ge=0)
    ai_quota_global_daily: int = Field(default=400, ge=1)
    ai_quota_global_per_minute: int = Field(default=10, ge=1)
    ai_quota_private_daily: int = Field(default=200, ge=0)
    ai_quota_demo_daily: int = Field(default=200, ge=0)
    ai_quota_demo_visitor_daily: int = Field(default=10, ge=0)
    ai_quota_demo_visitor_per_minute: int = Field(default=3, ge=0)
    ai_quota_concurrency: int = Field(default=1, ge=1, le=4)
    # Estimated tokens reserved per rolling minute (reported counts replace the estimate).
    ai_quota_tokens_per_minute: int = Field(default=200_000, ge=1)
    # V5.0.3 deterministic intent router: simple Vietnamese requests are planned by rules, with no
    # provider call. Off sends every request to the provider (planning-control evaluation only).
    ai_intent_router_enabled: bool = True
    # Planning requests per minute, independent of the provider quota: deterministic requests do
    # not reserve AI quota, so they are limited here, per user (or demo visitor) and per network.
    ai_plan_requests_per_minute: int = Field(default=20, ge=1, le=1_000)
    ai_plan_requests_per_minute_network: int = Field(default=60, ge=1, le=10_000)
    # Request-size guard: system prompt + household data + request, in characters.
    ai_max_prompt_chars: int = Field(default=40_000, ge=1_000, le=200_000)
    # The provider day: Google resets per-day limits at midnight Pacific time.
    ai_quota_timezone: str = "America/Los_Angeles"
    # HMAC key for the session and network digests in the quota ledger. Required whenever live
    # AI is enabled outside local/test, so digests stay stable across restarts and instances.
    ai_quota_key: SecretStr | None = None
    ai_quota_retention_days: int = Field(default=30, gt=0, le=365)

    # Legacy (S2-05): the gateway of each device comes from the database configuration
    # (GatewayConnection.kind); this value is kept for compatibility and never overrides it.
    device_gateway: Literal["simulator"] = "simulator"
    sim_latency_s: float = 0.3
    verify_timeout_s: float = 5.0
    dispatch_timeout_s: float = 3.0
    confirmation_ttl_s: float = 120.0
    idempotency_ttl_s: float = 86_400.0
    # Allowed gateway/server clock difference when filtering stale, uncorrelated reports.
    verification_clock_skew_s: float = 1.0

    # Durable storage. Unset = in-memory (development only; refused in production).
    # Example: postgresql://smarthome:change-me@127.0.0.1:5432/smarthome
    database_url: SecretStr | None = None
    command_retention_days: int = 90
    audit_retention_days: int = 365
    # AI interaction records (G1). Purged only by `python -m smarthome.persistence purge`.
    ai_interaction_retention_days: int = Field(default=180, gt=0, le=3650)
    # Personal preferences (ADR 0017). Off by default: when off, no preference is applied or
    # written. Inspection and deletion stay available so a person can always remove their data.
    ai_personalization_enabled: bool = False
    # Inactivity period after which an explicit preference expires. Renewed only by user actions.
    ai_personalization_retention_days: int = Field(default=365, gt=0, le=3650)

    # Home Assistant gateway (ADR 0009, LLD P0-09 §7). The token is only read for an enabled
    # gateway whose secret_ref is exactly "SMARTHOME_HA_TOKEN". The URL comes from the database;
    # it must match an allowlisted host:port, and resolved addresses an allowlisted network.
    ha_token: SecretStr | None = None
    ha_allowed_hosts: Annotated[tuple[str, ...], NoDecode] = ()
    ha_allowed_networks: Annotated[tuple[str, ...], NoDecode] = ()
    ha_ca_file: str | None = None
    ha_allow_insecure_local: bool = False
    # S2-06 protocol client deadlines (LLD P0-09 §3). Validated in _check_gateway_timeouts.
    ha_connect_timeout_s: float = 5.0  # DNS + TCP + TLS + WebSocket upgrade
    ha_auth_timeout_s: float = 5.0  # per authentication step
    ha_sync_timeout_s: float = 10.0  # subscription + snapshot of one connection epoch
    ha_service_timeout_s: float = 2.5  # one service request; must fit the dispatch deadline
    ha_reconnect_max_delay_s: float = 60.0
    # S2-07 reliability profiles (JSON, operator-managed). Unset: no profile, every HA value
    # stays untrusted. Test-scope profiles load only in the test environment.
    ha_profiles_file: str | None = None

    # Public demonstration (simulated devices only). The static UI is served from this directory on
    # the same origin as the API; unset in every other deployment. The demo seed is refused unless
    # the environment is "staging" and SMARTHOME_DEMO_SEED_ENABLED=true (see persistence/seed.py).
    web_dist_dir: str | None = None
    demo_seed_enabled: bool = False
    # Living Home (simulated two-storey demonstration, see living_home.py). Off by default, so no
    # deployment gains it by accident. With no database this adds the simulated house to the
    # in-memory configuration; with a database it must be provisioned with seed-living-home.
    living_home_enabled: bool = False
    # Zero-downtime handover: when the database instance lock is held by another instance, wait
    # in standby (serve /health only) instead of refusing to start. Off by default, so a second
    # instance started by mistake still fails fast; the Render Blueprint turns it on.
    standby_on_lock: bool = False
    demo_owner_password: SecretStr | None = None
    demo_member_password: SecretStr | None = None
    demo_guest_password: SecretStr | None = None

    @field_validator("llm_model")
    @classmethod
    def _model_id_is_plain(cls, value: str | None) -> str | None:
        # The model ID becomes part of a request path, so only plain identifiers are accepted.
        if value is not None and re.fullmatch(r"[A-Za-z0-9._-]{1,64}", value) is None:
            raise ValueError("llm_model must be a plain model identifier")
        return value

    @field_validator("display_timezone", "ai_quota_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown IANA timezone: {value!r}") from exc
        return value

    @field_validator(
        "database_url",
        "llm_api_key",
        "ai_quota_key",
        "ha_token",
        "demo_owner_password",
        "demo_member_password",
        "demo_guest_password",
        mode="before",
    )
    @classmethod
    def _empty_secret_is_unset(cls, value: object) -> object:
        # "SMARTHOME_DATABASE_URL=" copied from .env.example must mean "not configured", not
        # "connect with an empty DSN" (which would fall back to libpq defaults).
        if isinstance(value, str) and not value.strip():
            return None
        return value

    # Development-only identity via the X-Dev-User header. Only allowed in local/test.
    dev_identity_enabled: bool = False

    # IANA timezone of the household. Calendar filters of the command history ("today", a custom
    # date) are interpreted in it; timestamps are always stored and returned in UTC.
    display_timezone: str = "Asia/Ho_Chi_Minh"

    # Sessions and login (ADR 0005).
    cookie_secure: bool = True
    allowed_origins: Annotated[tuple[str, ...], NoDecode] = ()
    trusted_proxy_ips: Annotated[tuple[str, ...], NoDecode] = ()
    session_idle_days: int = 7
    session_max_days: int = 30
    login_max_failures_email: int = 5
    login_max_failures_ip: int = 30
    login_window_s: float = 900.0
    # One-click demo sign-in for the three synthetic demo accounts (see auth/demo_login.py). Off
    # by default. Refused in production, and it needs the demo passwords and a database.
    demo_login_enabled: bool = False
    demo_login_max_per_ip: int = Field(default=20, ge=1)
    demo_login_window_s: float = Field(default=900.0, gt=0)
    # Argon2id capacity (R3): each hash needs ~64 MiB. Beyond these, logins get 503 AUTH_BUSY.
    argon2_max_concurrent: int = Field(default=2, ge=1)
    argon2_max_pending: int = Field(default=16, ge=1)
    argon2_wait_s: float = Field(default=5.0, gt=0)

    # Realtime WebSocket stream (LLD P0-08 §6, S2-04). Every value is a hard limit; zero or a
    # negative value is refused (never "unlimited"). Validated together at startup.
    realtime_max_connections: int = 64
    realtime_max_connections_per_home: int = 32
    realtime_max_connections_per_session: int = 4
    realtime_queue_events: int = 128
    realtime_queue_bytes: int = 262_144
    realtime_event_max_bytes: int = 65_536
    realtime_snapshot_max_bytes: int = 1_048_576
    realtime_send_timeout_s: float = 2.0
    realtime_revalidate_s: float = 15.0
    realtime_auth_lease_s: float = 30.0

    def realtime_limits(self) -> RealtimeLimits:
        return RealtimeLimits(
            max_connections=self.realtime_max_connections,
            max_connections_per_home=self.realtime_max_connections_per_home,
            max_connections_per_session=self.realtime_max_connections_per_session,
            queue_events=self.realtime_queue_events,
            queue_bytes=self.realtime_queue_bytes,
            event_max_bytes=self.realtime_event_max_bytes,
            snapshot_max_bytes=self.realtime_snapshot_max_bytes,
        )

    @field_validator("ha_ca_file", "ha_profiles_file", mode="before")
    @classmethod
    def _empty_path_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "allowed_origins",
        "trusted_proxy_ips",
        "ha_allowed_hosts",
        "ha_allowed_networks",
        mode="before",
    )
    @classmethod
    def _split_list(cls, value: object) -> object:
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                import json

                return tuple(json.loads(text))
            return tuple(part.strip() for part in text.split(",") if part.strip())
        return value

    @property
    def permissive(self) -> bool:
        return self.environment in PERMISSIVE_ENVIRONMENTS

    @model_validator(mode="after")
    def _check_environment(self) -> "Settings":
        if not self.permissive:
            if self.database_url is None:
                raise ConfigError(
                    f"SMARTHOME_DATABASE_URL is required when environment is {self.environment!r}"
                )
            if self.dev_identity_enabled:
                raise ConfigError(
                    "SMARTHOME_DEV_IDENTITY_ENABLED is only allowed in local/test environments"
                )
            if not self.cookie_secure:
                raise ConfigError("SMARTHOME_COOKIE_SECURE=false is only allowed in local/test")
            if not self.allowed_origins:
                raise ConfigError(
                    f"SMARTHOME_ALLOWED_ORIGINS is required in the {self.environment!r} environment"
                )
        self._check_realtime()
        self._check_gateway_endpoints()
        self._check_gateway_timeouts()
        if self.argon2_max_pending < self.argon2_max_concurrent:
            raise ConfigError(
                "SMARTHOME_ARGON2_MAX_PENDING must be >= SMARTHOME_ARGON2_MAX_CONCURRENT"
            )
        self._check_demo_login()
        self._check_ai_quota()
        return self

    @property
    def live_ai_configured(self) -> bool:
        return self.llm_provider != "none" and self.llm_api_key is not None

    def _check_ai_quota(self) -> None:
        if self.ai_quota_global_daily + self.ai_quota_reserved_daily > self.ai_provider_daily_limit:
            raise ConfigError(
                "SMARTHOME_AI_QUOTA_GLOBAL_DAILY + SMARTHOME_AI_QUOTA_RESERVED_DAILY must not "
                "exceed SMARTHOME_AI_PROVIDER_DAILY_LIMIT"
            )
        if self.ai_quota_global_per_minute > self.ai_provider_per_minute_limit:
            raise ConfigError(
                "SMARTHOME_AI_QUOTA_GLOBAL_PER_MINUTE must not exceed the provider minute limit"
            )
        if self.ai_quota_tokens_per_minute > self.ai_provider_tokens_per_minute:
            raise ConfigError(
                "SMARTHOME_AI_QUOTA_TOKENS_PER_MINUTE must not exceed the provider token limit"
            )
        if max(self.ai_quota_private_daily, self.ai_quota_demo_daily) > self.ai_quota_global_daily:
            raise ConfigError("an AI pool budget must not exceed SMARTHOME_AI_QUOTA_GLOBAL_DAILY")
        if self.ai_quota_demo_visitor_daily > self.ai_quota_demo_daily:
            raise ConfigError(
                "SMARTHOME_AI_QUOTA_DEMO_VISITOR_DAILY must not exceed "
                "SMARTHOME_AI_QUOTA_DEMO_DAILY"
            )
        key = self.ai_quota_key
        if key is not None and len(key.get_secret_value()) < 32:
            raise ConfigError("SMARTHOME_AI_QUOTA_KEY must be at least 32 characters")
        if self.live_ai_configured and not self.permissive and key is None:
            raise ConfigError(
                "SMARTHOME_AI_QUOTA_KEY is required when live AI is enabled outside local/test"
            )

    def _check_demo_login(self) -> None:
        if not self.demo_login_enabled:
            return
        if self.environment not in DEMO_LOGIN_ENVIRONMENTS:
            raise ConfigError(
                "SMARTHOME_DEMO_LOGIN_ENABLED is only allowed in the staging, local or test "
                "environment, never in production"
            )
        if self.database_url is None:
            raise ConfigError("SMARTHOME_DEMO_LOGIN_ENABLED needs SMARTHOME_DATABASE_URL")

    def _check_gateway_endpoints(self) -> None:
        from smarthome.gateway.endpoint import EndpointPolicy, EndpointPolicyError

        if self.ha_allow_insecure_local and not self.permissive:
            raise ConfigError(
                "SMARTHOME_HA_ALLOW_INSECURE_LOCAL=true is only allowed in local/test"
            )
        try:
            EndpointPolicy.from_settings(self)
        except EndpointPolicyError as exc:
            raise ConfigError(f"SMARTHOME_HA_* endpoint settings are invalid: {exc.code}") from None

    @property
    def effective_ha_service_timeout_s(self) -> float:
        """The HA service request deadline actually used: never longer than dispatch."""
        return min(self.ha_service_timeout_s, self.dispatch_timeout_s)

    def _check_gateway_timeouts(self) -> None:
        import math

        from smarthome.gateway.lifecycle import SYNC_BUDGET_S

        values = {
            "SMARTHOME_HA_CONNECT_TIMEOUT_S": (self.ha_connect_timeout_s, 30.0),
            "SMARTHOME_HA_AUTH_TIMEOUT_S": (self.ha_auth_timeout_s, 30.0),
            "SMARTHOME_HA_SYNC_TIMEOUT_S": (self.ha_sync_timeout_s, 60.0),
            "SMARTHOME_HA_SERVICE_TIMEOUT_S": (self.ha_service_timeout_s, 10.0),
            "SMARTHOME_HA_RECONNECT_MAX_DELAY_S": (self.ha_reconnect_max_delay_s, 600.0),
        }
        for name, (value, upper) in values.items():
            if not math.isfinite(value) or not 0 < value <= upper:
                raise ConfigError(f"{name} must be a finite number in (0, {upper:g}] seconds")
        if self.ha_reconnect_max_delay_s < 1:
            raise ConfigError("SMARTHOME_HA_RECONNECT_MAX_DELAY_S must be at least 1 second")
        # A service request must fit inside the existing dispatch deadline: the HA client never
        # extends the overall command deadline. An explicit value above it is refused; the
        # default is capped at the dispatch deadline instead (effective_ha_service_timeout_s).
        explicit = "ha_service_timeout_s" in self.model_fields_set
        if explicit and self.ha_service_timeout_s > self.dispatch_timeout_s:
            raise ConfigError(
                "SMARTHOME_HA_SERVICE_TIMEOUT_S must not exceed SMARTHOME_DISPATCH_TIMEOUT_S"
            )
        # One complete first connection (connect, two auth steps, subscription + snapshot) must
        # fit the shared 30 s startup synchronization budget.
        first = self.ha_connect_timeout_s + 2 * self.ha_auth_timeout_s + self.ha_sync_timeout_s
        if first > SYNC_BUDGET_S:
            raise ConfigError(
                "SMARTHOME_HA_CONNECT_TIMEOUT_S + 2 x AUTH + SYNC must fit the 30 s startup budget"
            )

    # The revalidation outer deadline (WsAuthLimits.db_deadline_s); the lease must outlast a
    # revalidation interval plus one deadline so a healthy check always lands in time.
    _REALTIME_DB_DEADLINE_S = 2.0

    def _check_realtime(self) -> None:
        try:
            self.realtime_limits()
        except ValueError as exc:
            raise ConfigError(f"SMARTHOME_REALTIME_* limits are invalid: {exc}") from None
        if not 0 < self.realtime_send_timeout_s <= 10:
            raise ConfigError("SMARTHOME_REALTIME_SEND_TIMEOUT_S must be in (0, 10] seconds")
        revalidate, lease = self.realtime_revalidate_s, self.realtime_auth_lease_s
        if not 0 < revalidate < lease <= 60:
            raise ConfigError(
                "SMARTHOME_REALTIME_REVALIDATE_S < SMARTHOME_REALTIME_AUTH_LEASE_S <= 60 required"
            )
        if lease <= revalidate + self._REALTIME_DB_DEADLINE_S:
            raise ConfigError(
                "SMARTHOME_REALTIME_AUTH_LEASE_S must exceed the revalidation interval + 2 s"
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
