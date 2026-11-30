# inventory-service

A small Tornado web service used to try the Vulnerability Vista workflow end to end on GitHub or
GitLab: scan, blocked gate, automatic fix pull/merge request, checks, approval, merge and
verification.

| Endpoint | What it does |
|---|---|
| `GET /health` | `{"status": "ok"}` |
| `POST /token` with `{"user": "alice"}` | Issues a signed token (PyJWT) |
| `GET /items` with `Authorization: Bearer <token>` | Inventory as JSON (records built with protobuf) |
| `GET /?user=alice` | HTML overview (Jinja2, auto-escaped) |

## Run it

```sh
pip install -r requirements.txt pytest==8.3.5
python -m pytest -q
python -m app.main            # http://localhost:8000/health
```

With Docker:

```sh
docker build -t inventory-service .
docker run --rm -p 127.0.0.1:8000:8000 inventory-service
```

`TOKEN_SECRET` sets the token signing key (the built-in value is for local use only).

## Layout

* `requirements.txt`: every dependency pinned with `==`, so automatic fixes can change them
* `Dockerfile`: `python:3.12-slim`, with available OS updates applied at build time
* `app/`, `tests/`: application and pytest tests, written to pass with both the pinned and the fixed versions
* `.github/workflows/tests.yml` and `.gitlab-ci.yml`: unit tests on every push

## What to expect in Vulnerability Vista

Checked against the vulnerability database bundled in the Vista image (Trivy database of
2026-11-19). Newer advisories can change the numbers.

| Package | Pinned | Blocking findings | Vista's fix | Kind |
|---|---|---|---|---|
| PyJWT | 2.3.0 | 1 Critical, 5 High | 2.14.0 | same major version |
| tornado | 6.3.3 | 11 High | 6.5.9 | same major version |
| protobuf | 5.29.4 | 2 High | 5.29.6 | same major version |
| Jinja2 | 3.1.2 | none (5 Medium) | not changed | Medium does not block by default |
| requests | 2.31.0 | none (3 Medium) | not changed | Medium does not block by default |

1. The first scan is **blocked** (Critical/High in PyJWT, tornado and protobuf).
2. **Remediate** opens one pull/merge request that changes only those three lines of `requirements.txt`.
   No major-version upgrade, so it is not marked high risk.
3. The checks build the image, run `tests/` inside it, run the smoke check and scan again.
4. After **Approve and merge**, the scan of the merge commit passes (only Medium/Low remain) and the
   remediation becomes **Published**. Reports then show **Fixed by Vista**.

The image scan in CI also sees the operating-system packages of `python:3.12-slim`. Many of them
have High findings with no fix yet. Turn on **Settings > Gate policy > Only block findings that have a
fix available** before you try this, or the base image keeps the gate blocked after the fix.
