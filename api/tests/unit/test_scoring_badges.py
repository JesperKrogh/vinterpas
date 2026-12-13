"""Badge rules S7 (pure parts of ``vinterpas.badges``)."""

from dataclasses import replace
from datetime import date

from vinterpas import badges

BASE = badges.SessionFacts(
    performed_on=date(2026, 12, 17),
    kind="A",
    is_joint=False,
    logged_by_self=False,
    logged_via="sso",
    sailor_account_type="child",
    has_adult=False,
    whole_family=False,
    tour_key="ven-rundt",
    in_restart_week=False,
    long_in_tour=0,
    previous_week_empty=False,
    had_session_before_previous_week=False,
    solo_weeks=1,
    family_joint_weeks_in_tour=0,
)


def keys(**changes):
    return badges.sailor_badges_for_session(replace(BASE, **changes))


def test_S7_first_session_and_tour_badge():
    assert keys()[:2] == ["first_session", "ven_rundt"]
    assert "sjaelland_rundt" in keys(tour_key="sjaelland-rundt")
    assert badges.tour_badge_key("sjaelland-rundt") == "sjaelland_rundt"


def test_S7_julefart_and_nytaarsfart_dates():
    assert [badges.julefart_rule(date(2026, 12, d)) for d in (23, 24, 25, 26, 27)] == [False, True, True, True, False]
    assert badges.nytaarsfart_rule(date(2026, 12, 31)) and badges.nytaarsfart_rule(date(2027, 1, 1))
    assert not badges.nytaarsfart_rule(date(2027, 1, 2))
    assert "julefart" in keys(performed_on=date(2026, 12, 24))
    assert "nytaarsfart" in keys(performed_on=date(2027, 1, 1))


def test_S7_long_sessions():
    assert "lang_kurs" in keys(kind="long", long_in_tour=1)
    assert "langtur_3" not in keys(kind="long", long_in_tour=2)
    assert "langtur_3" in keys(kind="long", long_in_tour=3)
    assert "lang_kurs" not in keys(kind="A")


def test_S7_comeback_after_an_empty_week():
    assert "comeback" in keys(previous_week_empty=True, had_session_before_previous_week=True)
    assert "comeback" not in keys(previous_week_empty=True, had_session_before_previous_week=False)
    assert "comeback" not in keys(previous_week_empty=False, had_session_before_previous_week=True)


def test_S7_med_far_mor_and_solosejler():
    assert "med_far_mor" in keys(is_joint=True, has_adult=True)
    assert "med_far_mor" not in keys(is_joint=True, has_adult=False)
    assert "solosejler" not in keys(solo_weeks=2)
    assert "solosejler" in keys(solo_weeks=3)


def test_S7_egen_kurs_from_own_device():
    assert "egen_kurs" in keys(logged_by_self=True, logged_via="child_device")
    assert "egen_kurs" in keys(logged_by_self=True, logged_via="sso", sailor_account_type="youth")
    assert "egen_kurs" not in keys(logged_by_self=False, logged_via="child_device")
    assert "egen_kurs" not in keys(logged_by_self=True, logged_via="picture_code")  # a shared device


def test_S7_stormvejr_in_the_restart_week():
    assert "stormvejr" in keys(in_restart_week=True, tour_key="sjaelland-rundt")
    assert "stormvejr" not in keys()


def test_S7_family_badges():
    assert badges.family_badges_for_session(True, 0) == ["hele_besaetningen"]
    assert badges.family_badges_for_session(False, 3) == ["faelles_3"]
    assert badges.family_badges_for_session(False, 2) == []


def test_S7_port_badge_keys():
    assert badges.port_badge_key("Helsingør") == "havn_helsingor"
    assert badges.port_badge_key("Bäckviken") == "havn_backviken"
    assert badges.port_badge_key("Tuborg Havn") == "havn_tuborg_havn"
    assert badges.port_badge_key("KØS") == "havn_kos"
    assert badges.port_badge_key("Rødvig") == "havn_rodvig"
