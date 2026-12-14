"""Keep openapi.yaml and the Flask routes in step (spec 16.3).

Builds the app with local/dev settings (so the dev routes exist), lists every route + method in
``app.url_map`` and compares it with the paths in openapi.yaml. Fails (exit 1) listing both
directions. Only routes and methods are compared, not schemas.

The repo-root file is not mounted into the api container, so it is read from stdin:
    python -m vinterpas.openapi_check < openapi.yaml      (make openapi-check)
or from a path given as the only argument.
"""

from __future__ import annotations

import re
import sys

import yaml

from vinterpas import create_app
from vinterpas.config import Settings

METHODS = {"get", "put", "post", "delete", "patch"}
IGNORED_ENDPOINTS = {"static"}


def flask_routes(app) -> set[tuple[str, str]]:
    """{(METHOD, '/path/{param}')}; Flask converters (<uuid:id>, <int:seq>) become {id}."""
    found = set()
    for rule in app.url_map.iter_rules():
        if rule.endpoint in IGNORED_ENDPOINTS:
            continue
        path = re.sub(r"<(?:[^:>]+:)?([^>]+)>", r"{\1}", rule.rule)
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            found.add((method, path))
    return found


def spec_routes(doc: dict) -> set[tuple[str, str]]:
    found = set()
    for path, item in (doc.get("paths") or {}).items():
        for method in item:
            if method.lower() in METHODS:
                found.add((method.upper(), path))
    return found


def main(argv: list[str]) -> int:
    text = open(argv[0], encoding="utf-8").read() if argv and argv[0] != "-" else sys.stdin.read()
    doc = yaml.safe_load(text)
    settings = Settings.from_env().with_(
        app_env="local",
        auth_mode="dev",
        fake_now="",
        public_base_url="http://localhost:8080",
        proxy_hops=1,
    )
    code = flask_routes(create_app(settings))
    spec = spec_routes(doc)
    missing = sorted(code - spec, key=lambda x: (x[1], x[0]))
    extra = sorted(spec - code, key=lambda x: (x[1], x[0]))
    for m, p in missing:
        print(f"missing from openapi.yaml: {m} {p}")
    for m, p in extra:
        print(f"in openapi.yaml but not in the app: {m} {p}")
    if missing or extra:
        print(f"openapi.yaml is out of step with the routes ({len(missing)} missing, {len(extra)} extra)")
        return 1
    print(f"openapi.yaml matches the app: {len(code)} operations")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
