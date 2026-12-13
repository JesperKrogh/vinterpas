"""Spec 11.5/11.10: tokens and codes from URLs never reach the access logs in clear."""

import logging

import pytest

from vinterpas import logredact


@pytest.mark.parametrize(
    ("line", "secret"),
    [
        ('"GET /invite/velkommen-nina HTTP/1.1" 200', "velkommen-nina"),
        ('"GET /api/invite/abc_DEF-123 HTTP/1.1" 200', "abc_DEF-123"),
        ('"GET /barn?code=123456 HTTP/1.1" 200', "123456"),
        ('"GET /barn?t=Zk3vQ9xY_aB-c1d2E3f4gH HTTP/1.1" 200', "Zk3vQ9xY_aB-c1d2E3f4gH"),
        ('"GET /api/email/unsubscribe?t=fam.sig HTTP/1.1" 200', "fam.sig"),
        ("https://vinterpas.example/invite/tok?x=1", "tok"),
    ],
)
def test_spec_11_5_secrets_are_redacted(line, secret):
    out = logredact.redact(line)
    assert secret not in out and logredact.REDACTED in out


def test_other_paths_are_untouched():
    line = '"GET /api/sessions?week=3 HTTP/1.1" 200'
    assert logredact.redact(line) == line


def test_filter_rewrites_formatted_records():
    rec = logging.LogRecord(
        "werkzeug",
        logging.INFO,
        __file__,
        1,
        '%s - - "%s" %s',
        ("1.2.3.4", "GET /barn?code=654321 HTTP/1.1", 200),
        None,
    )
    assert logredact.RedactFilter().filter(rec) is True
    assert "654321" not in rec.getMessage() and "/barn?[redacted]" in rec.getMessage()


def test_install_is_idempotent():
    logredact.install("vinterpas.test-redact")
    logredact.install("vinterpas.test-redact")
    flt = logging.getLogger("vinterpas.test-redact").filters
    assert sum(isinstance(f, logredact.RedactFilter) for f in flt) == 1


def test_gunicorn_logger_class_exists():
    pytest.importorskip("gunicorn")
    assert logredact.GunicornLogger
