"""Mail rendering (both languages, text + HTML) and the test-environment whitelist."""

from __future__ import annotations

import json

import pytest

from vinterpas import i18n, mailer
from vinterpas.config import Settings

LOCALES = Settings.from_env().locales_dir
TEMPLATES = ("invitation", "coparent", "weekly", "restart")
VARS = {
    "name": "Anna",
    "inviter": "Bo",
    "tour_name": "Sjælland Rundt",
    "week": "Uge 52",
    "lines": ["Ida: 1/2 pas", "Noah: 2/2 pas"],
    "chart_line": "Klubbens båd har sejlet 12,5 sømil i alt.",
    "crew_line": "",
    "gentle": "",
    "url": "https://vinterpas.example/invite/abc",
    "unsubscribe_url": "https://vinterpas.example/api/email/unsubscribe?t=x",
}


@pytest.fixture(autouse=True)
def _i18n():
    i18n.configure(LOCALES)


@pytest.mark.parametrize("locale", ["da", "en"])
@pytest.mark.parametrize("template", TEMPLATES)
def test_every_template_renders_in_both_languages(template, locale):
    subject, text, html = mailer.render(template, locale, **VARS)
    assert subject and "email." not in subject and "{" not in subject
    assert "email." not in text and "{" not in text
    assert VARS["url"] in text and VARS["url"] in html
    assert "<html" in html and f'lang="{locale}"' in html


def test_weekly_mail_lists_every_sailor_and_the_unsubscribe_link_and_skips_empty_paragraphs():
    subject, text, html = mailer.render("weekly", "da", **VARS)
    assert "Uge 52" in subject
    assert "- Ida: 1/2 pas" in text and "<li>Noah: 2/2 pas</li>" in html
    assert VARS["unsubscribe_url"] in text and VARS["unsubscribe_url"] in html
    assert "\n\n\n" not in text  # the empty crew/gentle paragraphs vanish
    assert "{lines}" not in text


def test_the_gentle_line_only_appears_when_given():
    _, text, _ = mailer.render("weekly", "da", **{**VARS, "gentle": i18n.t("da", "email.weekly.gentle")})
    assert "mikropas på 3 minutter" in text


def test_html_is_escaped():
    _, _, html = mailer.render("coparent", "en", **{**VARS, "inviter": "<b>Bo</b>"})
    assert "<b>Bo</b>" not in html and "&lt;b&gt;Bo&lt;/b&gt;" in html


def test_greeting_without_a_name_has_no_dangling_space():
    _, text, _ = mailer.render("invitation", "da", url="https://x.example/")
    assert text.startswith("Hej\n")


def test_no_forbidden_words_in_mail_or_push_texts():
    bad = ("brudt", "broken", "tabt", "lost")
    for lang in ("da", "en"):
        for name in ("email.json", "push.json"):
            text = json.dumps(json.loads((LOCALES / lang / name).read_text()), ensure_ascii=False).lower()
            assert not any(w in text for w in bad), (lang, name)


@pytest.mark.parametrize(
    "env,allow,to,ok",
    [
        ("local", "", "anyone@gmail.com", True),
        ("prod", "", "anyone@gmail.com", True),
        ("test", "", "anyone@gmail.com", False),
        ("test", "*@example.com", "Test <Anna@Example.com>", True),
        ("test", "*@example.com", "anna@gmail.com", False),
        ("test", "a@x.dk, b@x.dk", "b@x.dk", True),
    ],
)
def test_test_environment_whitelist(env, allow, to, ok):
    s = Settings(app_env=env, mail_allow=allow)
    assert mailer._allowed(s, to) is ok


def test_send_drops_mail_to_non_whitelisted_addresses_without_connecting(monkeypatch):
    mailer.configure(Settings(app_env="test", mail_allow="*@example.com"))
    calls = []
    monkeypatch.setattr(mailer, "_deliver", lambda s, m: calls.append(m))
    assert mailer.send("x@gmail.com", "s", "t") is False and calls == []
    assert mailer.send("x@example.com", "s", "t") is True and len(calls) == 1


def test_smtp_failure_is_swallowed_and_reported(monkeypatch):
    mailer.configure(Settings(app_env="local"))

    def boom(s, m):
        raise ConnectionRefusedError

    monkeypatch.setattr(mailer, "_deliver", boom)
    assert mailer.send("x@example.com", "s", "t") is False
