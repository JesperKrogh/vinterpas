"""Pairing a child's own device: code + QR, 10 minutes, single use, hashed, rate-limited (spec 2.3, 11.5)."""

from datetime import timedelta

from tests.conftest import login_as, post
from tests.integration.core_helpers import count, new_client, send, session_body
from vinterpas import clock, db, seed


def _code(parent, pid=seed.P_IDA):
    r = post(parent, f"/api/family/participants/{pid}/pairing-code")
    assert r.status_code == 201, r.get_json()
    return r.get_json()


def test_pairing_flow_end_to_end(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    made = _code(parent)
    assert len(made["code"]) == 6 and made["code"].isdigit()
    assert made["qr_svg"].startswith("<svg") and "viewBox" in made["qr_svg"]
    assert "/barn?t=" in made["url"] and made["code"] not in made["url"]  # QR carries a 128-bit token
    # Ten minutes, counted on the wall clock.
    exp = clock.parse_instant(made["expires_at"]) if isinstance(made["expires_at"], str) else made["expires_at"]
    assert timedelta(minutes=9) < exp - clock.wall_now() <= timedelta(minutes=10)

    kid = parent.application.test_client()
    r = post(kid, "/api/child/pair", {"code": made["code"], "label": "  Idas   nye telefon "})
    assert r.status_code == 200
    assert r.get_json()["participant"]["nickname"] == "Ida"
    assert "family" not in r.get_json() and "family_id" not in r.get_json()["participant"]
    cookie = r.headers["Set-Cookie"]
    assert "vp_device=" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Domain" not in cookie

    me = kid.get("/api/me").get_json()
    assert me["principal"]["kind"] == "child" and me["principal"]["participant_id"] == seed.P_IDA
    # The child logs a solo session without a parent present.
    r = post(kid, "/api/sessions", session_body([seed.P_IDA], day="2026-12-18"))
    assert r.status_code == 201 and r.get_json()["session"]["logged_via"] == "child_device"
    # The parent sees the new device with its label.
    devices = parent.get("/api/family").get_json()["participants"]
    ida = next(p for p in devices if p["id"] == seed.P_IDA)
    assert "Idas nye telefon" in {d["label"] for d in ida["devices"]}


def test_code_is_stored_hashed_only(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    code = _code(parent)["code"]
    with db.conn() as c:
        rows = db.all(c, "SELECT code_hash FROM pairing_code")
    assert rows and all(code not in r["code_hash"] and len(r["code_hash"]) == 64 for r in rows)


def test_code_works_once(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    code = _code(parent)["code"]
    first = parent.application.test_client()
    second = parent.application.test_client()
    assert post(first, "/api/child/pair", {"code": code, "label": "A"}).status_code == 200
    r = post(second, "/api/child/pair", {"code": code, "label": "B"})
    assert r.status_code == 400 and r.get_json()["error"] == "invalid_code"
    assert count("SELECT count(*) FROM child_device WHERE label IN ('A', 'B')") == 1


def test_expired_code_and_replaced_code_do_not_work(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    old = _code(parent)["code"]
    new = _code(parent)["code"]  # replaces the unused old one
    kid = parent.application.test_client()
    assert post(kid, "/api/child/pair", {"code": old, "label": "x"}).status_code == 400
    with db.conn() as c:
        c.execute("UPDATE pairing_code SET expires_at = %s", (clock.wall_now() - timedelta(seconds=1),))
    r = post(parent.application.test_client(), "/api/child/pair", {"code": new, "label": "x"})
    assert r.status_code == 400 and r.get_json()["error"] == "invalid_code"


def test_wrong_codes_are_rate_limited_per_ip(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    good = _code(parent)["code"]
    kid = parent.application.test_client()
    wrong = "000000" if good != "000000" else "111111"
    answers = [post(kid, "/api/child/pair", {"code": wrong, "label": "x"}).status_code for _ in range(5)]
    assert answers == [400] * 5
    r = post(kid, "/api/child/pair", {"code": good, "label": "x"})
    assert r.status_code == 429 and r.get_json()["error"] == "rate_limited"  # even the right one: locked
    assert count("SELECT count(*) FROM child_device WHERE label = 'x'") == 0


def _pair_from(kid, code: str, ip: str):
    return post(kid, "/api/child/pair", {"code": code, "label": "x"}, headers={"X-Forwarded-For": ip})


def test_spec_11_5_global_pressure_cannot_switch_pairing_off(make_app, seeded):
    """Spec 11.5: many wrong codes from many IPs limit each IP to one try, but a family typing the
    right code from a clean IP still pairs; only a botnet-sized flood blocks everyone."""
    from vinterpas.routes import child

    parent = new_client(make_app, "parent-anna")
    good = _code(parent)["code"]
    wrong = "000000" if good != "000000" else "111111"
    kid = parent.application.test_client()
    with db.conn() as c:  # a distributed attack has filled the global count past the soft cap
        c.execute(
            "INSERT INTO login_attempt (key, at) SELECT 'pair:all', now() FROM generate_series(1, %s)",
            (child.PAIR_GLOBAL_SOFT + 50,),
        )
    # An IP with a wrong code in the window is locked out under pressure ...
    assert _pair_from(kid, wrong, "198.51.100.7").status_code == 400
    assert _pair_from(kid, wrong, "198.51.100.7").status_code == 429
    # ... while a clean IP still gets its try and pairs with the right code.
    assert _pair_from(kid, good, "203.0.113.9").status_code == 200
    # The hard cap blocks everyone, even a clean IP.
    other = parent.application.test_client()
    with db.conn() as c:
        c.execute(
            "INSERT INTO login_attempt (key, at) SELECT 'pair:all', now() FROM generate_series(1, %s)",
            (child.PAIR_GLOBAL_HARD,),
        )
    assert _pair_from(other, _code(parent)["code"], "192.0.2.1").status_code == 429


def test_malformed_codes_are_just_wrong(make_app, seeded):
    kid = make_app().test_client()
    for bad in ("12345", "1234567", "abcdef", "", None, 123456.0, ["123456"]):
        r = post(kid, "/api/child/pair", {"code": bad})
        assert r.status_code in (400, 429), bad


def test_child_account_only_and_not_for_guardians_logged_in(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    assert post(parent, f"/api/family/participants/{seed.P_FAR}/pairing-code").status_code == 400
    code = _code(parent)["code"]
    r = post(parent, "/api/child/pair", {"code": code, "label": "x"})  # a guardian's own browser
    assert r.status_code == 409 and r.get_json()["error"] == "logout_first"


def test_other_familys_child_cannot_get_a_code(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    r = post(parent, f"/api/family/participants/{seed.P_NOAH}/pairing-code")
    assert r.status_code == 404


def test_revoked_device_is_401_on_the_very_next_request(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    kid = parent.application.test_client()
    post(kid, "/api/child/pair", {"code": _code(parent)["code"], "label": "Idas iPad 2"})
    assert kid.get("/api/home").status_code != 401
    ida = next(p for p in parent.get("/api/family").get_json()["participants"] if p["id"] == seed.P_IDA)
    dev = next(d for d in ida["devices"] if d["label"] == "Idas iPad 2")
    assert send(parent, "delete", f"/api/devices/{dev['id']}").status_code == 200
    r = kid.get("/api/sessions")
    assert r.status_code == 401 and r.get_json()["error"] == "device_revoked"


def test_removing_a_child_revokes_its_devices(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    kid = parent.application.test_client()
    login_as(kid, "child-ida")
    assert send(parent, "delete", f"/api/family/participants/{seed.P_IDA}").status_code == 200
    assert kid.get("/api/sessions").status_code == 401
    assert seed.P_IDA not in {p["id"] for p in parent.get("/api/family").get_json()["participants"]}


def test_only_the_own_family_can_manage_devices(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    other_device = "70000000-0000-4000-8000-000000000002"  # Noah's seeded device (Berg)
    assert send(parent, "delete", f"/api/devices/{other_device}").status_code == 404
    assert send(parent, "patch", f"/api/devices/{other_device}", {"push_allowed": True}).status_code == 404


def test_push_for_a_child_device_is_off_until_a_parent_allows_it(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    ida = next(p for p in parent.get("/api/family").get_json()["participants"] if p["id"] == seed.P_IDA)
    dev = ida["devices"][0]
    assert dev["push_allowed"] is False
    r = send(parent, "patch", f"/api/devices/{dev['id']}", {"push_allowed": True})
    assert r.status_code == 200
    assert count("SELECT count(*) FROM child_device WHERE id = %s AND push_allowed", dev["id"]) == 1
    assert send(parent, "patch", f"/api/devices/{dev['id']}", {"push_allowed": "yes"}).status_code == 400


def test_spec_11_5_network_of_groups_ipv4_24_and_ipv6_64():
    from vinterpas.routes.child import network_of

    assert network_of("198.51.100.7") == network_of("198.51.100.250") == "198.51.100.0/24"
    assert network_of("2001:db8:1:2::1") == network_of("2001:db8:1:2:ffff::9") == "2001:db8:1:2::/64"
    assert network_of("2001:db8:1:3::1") != network_of("2001:db8:1:2::1")
    assert network_of("::ffff:198.51.100.7") == "198.51.100.0/24"
    assert network_of("unknown") == "unknown"


def test_spec_11_5_rotating_addresses_in_one_ipv6_64_is_capped(make_app, seeded):
    """One IPv6 host owns a whole /64: fresh addresses in it must not give fresh guesses."""
    from vinterpas.routes import child

    kid = make_app().test_client()
    codes = []
    for i in range(child.PAIR_NET_LIMIT + 3):
        codes.append(_pair_from(kid, "000000", f"2001:db8:aa:bb::{i + 1:x}").status_code)
    assert codes[: child.PAIR_NET_LIMIT] == [400] * child.PAIR_NET_LIMIT
    assert set(codes[child.PAIR_NET_LIMIT :]) == {429}
    # another network is unaffected
    assert _pair_from(kid, "000000", "2001:db8:aa:cc::1").status_code == 400


def test_spec_11_5_soft_cap_counts_networks_not_addresses(make_app, seeded):
    """Above the soft cap a network that already guessed wrong is locked, whichever address it uses."""
    from vinterpas.routes import child

    parent = new_client(make_app, "parent-anna")
    kid = parent.application.test_client()
    with db.conn() as c:
        c.execute(
            "INSERT INTO login_attempt (key, at) SELECT 'pair:all', now() FROM generate_series(1, %s)",
            (child.PAIR_GLOBAL_SOFT + 10,),
        )
    assert _pair_from(kid, "000000", "2001:db8:5:6::1").status_code == 400
    assert _pair_from(kid, "000000", "2001:db8:5:6::2").status_code == 429


def _token(made: dict) -> str:
    return made["url"].split("?t=", 1)[1]


def test_spec_11_5_qr_token_pairs_even_when_typed_codes_are_blocked(make_app, seeded):
    """An attacker can fill the global budget for typed codes, but scanning the QR still works."""
    from vinterpas.routes import child

    parent = new_client(make_app, "parent-anna")
    made = _code(parent)
    with db.conn() as c:
        c.execute(
            "INSERT INTO login_attempt (key, at) SELECT 'pair:all', now() FROM generate_series(1, %s)",
            (child.PAIR_GLOBAL_HARD + 5,),
        )
    kid = parent.application.test_client()
    assert _pair_from(kid, made["code"], "192.0.2.10").status_code == 429  # typed: blocked
    r = post(kid, "/api/child/pair", {"token": _token(made), "label": "x"}, headers={"X-Forwarded-For": "192.0.2.10"})
    assert r.status_code == 200 and r.get_json()["participant"]["nickname"] == "Ida"


def test_qr_token_is_single_use_and_shares_the_code(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    made = _code(parent)
    a, b = parent.application.test_client(), parent.application.test_client()
    assert post(a, "/api/child/pair", {"token": _token(made)}).status_code == 200
    assert post(b, "/api/child/pair", {"token": _token(made)}).status_code == 400  # used
    assert post(b, "/api/child/pair", {"code": made["code"]}).status_code == 400  # same pairing, used


def test_bad_qr_tokens_are_just_wrong(make_app, seeded):
    kid = make_app().test_client()
    for bad in ("short", "x" * 65, "a" * 22 + "!", 5, ["t"]):
        assert post(kid, "/api/child/pair", {"token": bad}).status_code in (400, 429), bad
