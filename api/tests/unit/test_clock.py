from datetime import date, datetime, timedelta

import pytest

from vinterpas import clock
from vinterpas.config import ConfigError, Settings


def _settings(**kw):
    return Settings().with_(**kw)


@pytest.fixture(autouse=True)
def _reset_clock():
    yield
    clock.configure(_settings(app_env="local", fake_now=""))


def test_parse_instant_naive_is_copenhagen():
    dt = clock.parse_instant("2026-12-18T17:00:00")
    assert dt.utcoffset() == timedelta(hours=1)
    assert dt.hour == 17


def test_parse_instant_date_only_and_z():
    assert clock.parse_instant("2027-01-07") == datetime(2027, 1, 7, tzinfo=clock.TZ)
    assert clock.parse_instant("2026-12-18T16:00:00Z").hour == 17


def test_parse_instant_rejects_garbage():
    with pytest.raises(ValueError):
        clock.parse_instant("i morgen")


def test_fake_now_from_env_in_local():
    clock.configure(_settings(app_env="local", fake_now="2026-12-18T17:00:00+01:00"))
    assert clock.now() == datetime(2026, 12, 18, 17, 0, tzinfo=clock.TZ)
    assert clock.today() == date(2026, 12, 18)
    assert clock.is_fake()
    assert clock.fake_now_iso().startswith("2026-12-18T17:00:00")


def test_fake_now_never_used_in_prod():
    # validate() refuses this combination; even if it slipped through, clock ignores it.
    clock.configure(_settings(app_env="prod", fake_now="2026-12-18T17:00:00+01:00"))
    assert not clock.is_fake()
    assert abs((clock.now() - clock.wall_now()).total_seconds()) < 5


def test_wall_now_is_never_faked():
    clock.configure(_settings(app_env="local", fake_now="2020-01-01T00:00:00+01:00"))
    assert clock.wall_now().year >= 2026


def test_set_override_refused_in_prod():
    clock.configure(_settings(app_env="prod"))
    with pytest.raises(PermissionError):
        clock.set_override(None, "2026-12-24T18:00:00+01:00")


def test_now_is_copenhagen_aware():
    n = clock.now()
    assert n.tzinfo is not None
    assert n.utcoffset() in (timedelta(hours=1), timedelta(hours=2))


def test_iso_week_53_in_2026_and_new_year():
    assert clock.iso_week(date(2026, 12, 31)) == (2026, 53)
    assert clock.iso_week(date(2027, 1, 3)) == (2026, 53)
    assert clock.iso_week(date(2027, 1, 4)) == (2027, 1)


def test_dst_switch_week_13_2027():
    # Summer time starts Sunday 28.3.2027: midnight before and after keep their local meaning.
    before = clock.start_of_day(date(2027, 3, 27))
    after = clock.start_of_day(date(2027, 3, 29))
    assert before.utcoffset() == timedelta(hours=1)
    assert after.utcoffset() == timedelta(hours=2)
    assert clock.days_between(date(2027, 3, 27), date(2027, 3, 29)) == 2


@pytest.mark.parametrize(
    "changes, fragment",
    [
        ({"app_env": "prod", "fake_now": "2026-12-18T17:00:00+01:00", "auth_mode": "cookie"}, "FAKE_NOW"),
        ({"app_env": "prod", "auth_mode": "dev"}, "AUTH_MODE=dev"),
        ({"app_env": "local", "fake_now": "not a time"}, "FAKE_NOW is not"),
        ({"app_env": "staging"}, "APP_ENV"),
        ({"auth_mode": "cookie"}, "AUTH_JWKS_URL"),
    ],
)
def test_settings_refuse_unsafe(changes, fragment):
    s = _settings(public_base_url="https://vinterpas.kossejlsport.dk", **changes)
    with pytest.raises(ConfigError, match=fragment):
        s.validate()


def test_settings_prod_cookie_ok():
    s = _settings(
        app_env="prod",
        auth_mode="cookie",
        public_base_url="https://vinterpas.kossejlsport.dk",
        auth_issuer="https://www.kossejlsport.dk",
        auth_jwks_url="https://www.kossejlsport.dk/.well-known/jwks.json",
        auth_login_url="https://www.kossejlsport.dk/auth/refresh",
    )
    assert s.validate() is s
    assert s.secure_cookies
    assert not s.dev_login_enabled
