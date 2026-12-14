"""All environment variables in one place (build contract section 1 and 8).

Nothing else in the package reads ``os.environ``. ``Settings.from_env()`` is called once by
``create_app()`` and by the worker; ``validate()`` refuses unsafe combinations, so a production
container never starts with fake time or dev login (ADR-007, spec section 15).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlsplit

APP_ENVS = ("local", "test", "prod")
AUTH_MODES = ("cookie", "dev")

# api/vinterpas/config.py -> repository root (used when running outside Docker).
_REPO_ROOT = Path(__file__).resolve().parents[2]


class ConfigError(RuntimeError):
    """The environment is invalid; the process must not start."""


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _int(value: str | None, default: int) -> int:
    if value is None or value.strip() == "":
        return default
    return int(value)


def _path(value: str | None, default: Path) -> Path:
    return Path(value) if value else default


def _database_url(env: dict[str, str]) -> str:
    url = env.get("DATABASE_URL", "").strip()
    if url:
        return url
    # Standard libpq variables, so no password has to be escaped inside a URL.
    parts = {
        "host": env.get("PGHOST", "db"),
        "port": env.get("PGPORT", "5432"),
        "dbname": env.get("PGDATABASE", "vinterpas"),
        "user": env.get("PGUSER", "vinterpas"),
        "password": env.get("PGPASSWORD", ""),
    }
    return " ".join(f"{k}={v}" for k, v in parts.items() if v)


@dataclass(frozen=True)
class Settings:
    app_env: str = "local"
    auth_mode: str = "dev"
    # Test site only (spec 15): dev login next to the real main-site login, but only for a logged-in admin.
    dev_login_behind_admin: bool = False
    fake_now: str = ""
    public_base_url: str = "http://localhost:8080"
    # local/test only: more origins accepted by the CSRF check (e.g. the e2e container). Ignored in prod.
    extra_origins: tuple[str, ...] = ()
    app_version: str = "dev"
    database_url: str = "host=db dbname=vinterpas user=vinterpas password=vinterpas"
    db_pool_max: int = 10
    # How many reverse proxies in front set X-Forwarded-For (local: Vite/nginx = 1; feva: Caddy + nginx = 2).
    proxy_hops: int = 1

    # Login (ADR-002, contract section 4).
    auth_issuer: str = ""
    auth_jwks_url: str = ""
    auth_audience: str = "vinterpas"
    auth_cookie_name: str = "kos_auth"
    auth_login_url: str = ""
    auth_logout_url: str = ""
    auth_leeway_s: int = 60
    users_api_url: str = ""
    users_api_token: str = field(default="", repr=False)

    # Mail (Mailpit locally).
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_security: str = ""  # "" | "starttls" | "ssl"
    smtp_user: str = ""
    smtp_password: str = field(default="", repr=False)
    mail_from: str = "KØS Vinterpas <vinterpas@kossejlsport.dk>"
    mail_reply_to: str = ""
    # Test environment: only these addresses (comma separated, "*@domain" allowed) get mail.
    mail_allow: str = ""

    # Push (VAPID). Locally the keys are generated on first start when PUSH_ENABLED=true.
    push_enabled: bool = False
    vapid_public_key: str = ""
    vapid_private_key: str = field(default="", repr=False)
    vapid_subject: str = "mailto:vinterpas@kossejlsport.dk"

    # Files shared with the web app.
    locales_dir: Path = _REPO_ROOT / "locales"
    content_dir: Path = _REPO_ROOT / "content"
    migrations_dir: Path = _REPO_ROOT / "api" / "migrations"

    # Worker.
    worker_interval_s: int = 60

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> Settings:
        """Read every setting from the environment (``os.environ`` unless ``env`` is given)."""
        e = dict(os.environ if env is None else env)
        d = cls()
        return cls(
            app_env=e.get("APP_ENV", d.app_env).strip() or d.app_env,
            auth_mode=e.get("AUTH_MODE", d.auth_mode).strip() or d.auth_mode,
            dev_login_behind_admin=e.get("DEV_LOGIN_BEHIND_ADMIN", "").strip().lower() in ("1", "true", "yes"),
            fake_now=e.get("FAKE_NOW", "").strip(),
            public_base_url=(e.get("PUBLIC_BASE_URL", d.public_base_url).strip() or d.public_base_url).rstrip("/"),
            extra_origins=tuple(o.strip().rstrip("/") for o in e.get("EXTRA_ORIGINS", "").split(",") if o.strip()),
            app_version=e.get("APP_VERSION", d.app_version).strip() or d.app_version,
            database_url=_database_url(e),
            db_pool_max=_int(e.get("DB_POOL_MAX"), d.db_pool_max),
            proxy_hops=_int(e.get("PROXY_HOPS"), d.proxy_hops),
            auth_issuer=e.get("AUTH_ISSUER", "").strip(),
            auth_jwks_url=e.get("AUTH_JWKS_URL", "").strip(),
            auth_audience=e.get("AUTH_AUDIENCE", d.auth_audience).strip() or d.auth_audience,
            auth_cookie_name=e.get("AUTH_COOKIE_NAME", d.auth_cookie_name).strip() or d.auth_cookie_name,
            auth_login_url=e.get("AUTH_LOGIN_URL", "").strip(),
            auth_logout_url=e.get("AUTH_LOGOUT_URL", "").strip(),
            auth_leeway_s=_int(e.get("AUTH_LEEWAY_S"), d.auth_leeway_s),
            users_api_url=e.get("USERS_API_URL", "").strip(),
            users_api_token=e.get("USERS_API_TOKEN", "").strip(),
            smtp_host=e.get("SMTP_HOST", d.smtp_host).strip(),
            smtp_port=_int(e.get("SMTP_PORT"), d.smtp_port),
            smtp_security=e.get("SMTP_SECURITY", "").strip().lower(),
            smtp_user=e.get("SMTP_USER", "").strip(),
            smtp_password=e.get("SMTP_PASSWORD", ""),
            mail_from=e.get("MAIL_FROM", d.mail_from).strip() or d.mail_from,
            mail_reply_to=e.get("MAIL_REPLY_TO", "").strip(),
            mail_allow=e.get("MAIL_ALLOW", "").strip(),
            push_enabled=_bool(e.get("PUSH_ENABLED"), d.push_enabled),
            vapid_public_key=e.get("VAPID_PUBLIC_KEY", "").strip(),
            vapid_private_key=e.get("VAPID_PRIVATE_KEY", "").strip(),
            vapid_subject=e.get("VAPID_SUBJECT", d.vapid_subject).strip() or d.vapid_subject,
            locales_dir=_path(e.get("LOCALES_DIR"), d.locales_dir),
            content_dir=_path(e.get("CONTENT_DIR"), d.content_dir),
            migrations_dir=_path(e.get("MIGRATIONS_DIR"), d.migrations_dir),
            worker_interval_s=_int(e.get("WORKER_INTERVAL_S"), d.worker_interval_s),
        )

    def with_(self, **changes) -> Settings:
        """A copy with some fields changed (tests)."""
        return replace(self, **changes)

    # ── Derived values ──────────────────────────────────────────────────────

    @property
    def is_prod(self) -> bool:
        return self.app_env == "prod"

    @property
    def fake_time_allowed(self) -> bool:
        """Fake time (env or admin override) only exists outside production (ADR-007)."""
        return self.app_env in ("local", "test")

    @property
    def dev_login_enabled(self) -> bool:
        """Whether the /dev routes exist: AUTH_MODE=dev locally/on test, or behind admin on test."""
        return self.dev_login_mode != "off"

    @property
    def dev_login_mode(self) -> str:
        """``open`` (AUTH_MODE=dev, local/test), ``admin`` (test with real login: admins only) or ``off``."""
        if self.auth_mode == "dev" and self.app_env in ("local", "test"):
            return "open"
        if self.dev_login_behind_admin and self.app_env == "test" and self.auth_mode == "cookie":
            return "admin"
        return "off"

    @property
    def public_origin(self) -> str:
        """Scheme + host[:port] of PUBLIC_BASE_URL, compared with Origin/Referer (CSRF)."""
        u = urlsplit(self.public_base_url)
        return f"{u.scheme}://{u.netloc}"

    @property
    def csrf_origins(self) -> frozenset[str]:
        """Origins a state-changing request may come from: PUBLIC_BASE_URL (+ EXTRA_ORIGINS outside prod)."""
        extra = () if self.is_prod else self.extra_origins
        return frozenset((self.public_origin, *extra))

    @property
    def secure_cookies(self) -> bool:
        """``Secure`` everywhere except local over plain http (contract section 4)."""
        return not (self.app_env == "local" and self.public_base_url.startswith("http://"))

    def validate(self) -> Settings:
        """Raise ``ConfigError`` for settings that must never run. Returns self for chaining."""
        errors: list[str] = []
        if self.app_env not in APP_ENVS:
            errors.append(f"APP_ENV must be one of {APP_ENVS}, got {self.app_env!r}")
        if self.auth_mode not in AUTH_MODES:
            errors.append(f"AUTH_MODE must be one of {AUTH_MODES}, got {self.auth_mode!r}")
        if self.is_prod:
            if self.fake_now:
                errors.append("FAKE_NOW must not be set in production")
            if self.auth_mode == "dev":
                errors.append("AUTH_MODE=dev is not allowed in production")
            if self.dev_login_behind_admin:
                errors.append("DEV_LOGIN_BEHIND_ADMIN is not allowed in production")
            if not self.public_base_url.startswith("https://"):
                errors.append("PUBLIC_BASE_URL must be https:// in production")
        if self.auth_mode == "cookie":
            for name, value in (
                ("AUTH_ISSUER", self.auth_issuer),
                ("AUTH_JWKS_URL", self.auth_jwks_url),
                ("AUTH_LOGIN_URL", self.auth_login_url),
            ):
                if not value:
                    errors.append(f"{name} is required when AUTH_MODE=cookie")
        if self.fake_now:
            from vinterpas import clock  # local import: clock imports nothing from here

            try:
                clock.parse_instant(self.fake_now)
            except ValueError as exc:
                errors.append(f"FAKE_NOW is not an ISO timestamp: {exc}")
        if errors:
            raise ConfigError("; ".join(errors))
        return self
