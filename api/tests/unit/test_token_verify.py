"""Main-site JWT verification (ADR-002): Ed25519 via JWKS, iss/aud/exp, only EdDSA/RS256."""

import base64
import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jwt.algorithms import OKPAlgorithm

from vinterpas.auth import InvalidToken, TokenExpired, TokenVerifier

ISS = "https://www.test.kossejlsport.dk"
KID = "test-key-1"


@pytest.fixture(scope="module")
def key():
    return Ed25519PrivateKey.generate()


@pytest.fixture(scope="module")
def verifier(key):
    jwk = json.loads(OKPAlgorithm.to_jwk(key.public_key()))
    jwk.update({"kid": KID, "use": "sig", "alg": "EdDSA"})
    return TokenVerifier.from_jwks({"keys": [jwk]}, issuer=ISS, audience="vinterpas", leeway=60)


def make(key, *, kid=KID, alg="EdDSA", **over):
    now = int(time.time())
    claims = {
        "iss": ISS,
        "aud": ["www", "logbog", "vinterpas"],
        "sub": "a0000000-0000-4000-8000-000000000001",
        "name": "Anna Holm",
        "email": "anna@example.com",
        "roles": ["vinterpas:admin"],
        "iat": now,
        "exp": now + 900,
    }
    claims.update(over)
    return jwt.encode(claims, key, algorithm=alg, headers={"kid": kid})


def test_valid_token(key, verifier):
    ident = verifier.verify(make(key))
    assert ident.sub.endswith("000000000001")
    assert ident.first_name == "Anna"
    assert ident.roles == ("vinterpas:admin",)


def test_expired_rejected(key, verifier):
    now = int(time.time())
    with pytest.raises(TokenExpired):
        verifier.verify(make(key, iat=now - 2000, exp=now - 120))


def test_leeway_60s(key, verifier):
    now = int(time.time())
    assert verifier.verify(make(key, iat=now - 1000, exp=now - 30))


def test_wrong_audience_rejected(key, verifier):
    with pytest.raises(InvalidToken):
        verifier.verify(make(key, aud=["www", "logbog"]))


def test_wrong_issuer_rejected(key, verifier):
    with pytest.raises(InvalidToken):
        verifier.verify(make(key, iss="https://www.kossejlsport.dk"))


def test_unknown_kid_rejected(key, verifier):
    with pytest.raises(InvalidToken):
        verifier.verify(make(key, kid="other"))


def test_other_key_rejected(verifier):
    with pytest.raises(InvalidToken):
        verifier.verify(make(Ed25519PrivateKey.generate()))


def test_alg_none_rejected(verifier):
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()

    now = int(time.time())
    header = b64({"alg": "none", "kid": KID, "typ": "JWT"})
    body = b64({"iss": ISS, "aud": "vinterpas", "sub": "x", "iat": now, "exp": now + 60})
    token = f"{header}.{body}."
    with pytest.raises(InvalidToken, match="algorithm"):
        verifier.verify(token)


def test_hs256_rejected(verifier):
    token = jwt.encode(
        {"iss": ISS, "aud": "vinterpas", "sub": "x", "iat": int(time.time()), "exp": int(time.time()) + 60},
        "a-shared-secret-that-is-long-enough-for-hs256",
        algorithm="HS256",
        headers={"kid": KID},
    )
    with pytest.raises(InvalidToken, match="algorithm"):
        verifier.verify(token)


def test_missing_sub_rejected(key, verifier):
    now = int(time.time())
    token = jwt.encode(
        {"iss": ISS, "aud": "vinterpas", "iat": now, "exp": now + 60}, key, algorithm="EdDSA", headers={"kid": KID}
    )
    with pytest.raises(InvalidToken):
        verifier.verify(token)


def test_garbage_rejected(verifier):
    with pytest.raises(InvalidToken):
        verifier.verify("not-a-jwt")
