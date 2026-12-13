import json

from vinterpas import i18n


def test_t_and_fallback(tmp_path):
    (tmp_path / "da").mkdir()
    (tmp_path / "en").mkdir()
    (tmp_path / "da" / "home.json").write_text(
        json.dumps(
            {
                "joker": {"ready": "Klar"},
                "hello": "Hej {name}",
                "weeks": {"one": "# uge", "other": "{count} uger"},
                "streak": "{n|# uge|# uger} i træk, {name}",
            }
        )
    )
    (tmp_path / "en" / "home.json").write_text(json.dumps({"home": {"joker": {"ready": "Ready"}}}))
    i18n.configure(tmp_path)
    try:
        assert i18n.t("da", "home.joker.ready") == "Klar"
        assert i18n.t("en", "home.joker.ready") == "Ready"  # file wrapped in its area
        assert i18n.t("en", "home.hello", name="Ida") == "Hej Ida"  # falls back to Danish
        assert i18n.t("da", "home.weeks", count=3) == "3 uger"
        assert i18n.t("da", "home.streak", n=1, name="Ida") == "1 uge i træk, Ida"
        assert i18n.t("da", "home.streak", n=4, name="Ida") == "4 uger i træk, Ida"
        assert i18n.t("xx", "home.joker.ready") == "Klar"
        assert i18n.t("da", "home.missing") == "home.missing"
    finally:
        from vinterpas.config import Settings

        i18n.configure(Settings.from_env().locales_dir)


def test_negotiate_order():
    assert i18n.negotiate("en", "da") == "en"
    assert i18n.negotiate(None, None, accept_language="en-GB,en;q=0.9,da;q=0.8") == "en"
    assert i18n.negotiate(None, accept_language="de-DE,da;q=0.5") == "da"
    assert i18n.negotiate(None, accept_language="fr") == "da"
    assert i18n.negotiate("xx") == "da"


def test_repo_locales_have_same_keys():
    from vinterpas.config import Settings

    i18n.configure(Settings.from_env().locales_dir)
    da, en = i18n.messages("da"), i18n.messages("en")
    assert da, "no locale files found"
    assert set(da) == set(en)
