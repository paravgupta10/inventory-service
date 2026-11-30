"""Inventory service: a small Tornado web application.

Endpoints
  GET  /health        liveness check
  POST /token         {"user": "<name>"} -> {"token": "<JWT>"}
  GET  /items         inventory as JSON (needs "Authorization: Bearer <token>")
  GET  /              HTML overview rendered with Jinja2

Libraries: Tornado (web server), PyJWT (tokens), protobuf (item records serialised through
google.protobuf.Struct), Jinja2 (HTML) and requests (supplier status calls).
"""
from __future__ import annotations

import asyncio
import json
import os
import time

import jwt
import requests
import tornado.web
from google.protobuf import json_format, struct_pb2
from jinja2 import DictLoader, Environment, select_autoescape

PORT = int(os.environ.get("PORT", "8000"))
TOKEN_SECRET = os.environ.get("TOKEN_SECRET", "local-development-secret-change-me-0123456789")
TOKEN_TTL_SECONDS = 3600

ITEMS = [
    {"sku": "SKU-1001", "name": "Steel bolt M8", "quantity": 1200, "warehouse": "north"},
    {"sku": "SKU-1002", "name": "Hex nut M8", "quantity": 860, "warehouse": "north"},
    {"sku": "SKU-2001", "name": "Copper cable 2.5mm", "quantity": 75, "warehouse": "south"},
]

TEMPLATES = Environment(
    loader=DictLoader({
        "index.html": (
            "<!doctype html><title>Inventory</title><h1>Inventory for {{ user }}</h1>"
            "<ul>{% for i in items %}<li>{{ i.sku }}: {{ i.name }} ({{ i.quantity }})</li>{% endfor %}</ul>"
        ),
    }),
    autoescape=select_autoescape(default=True),
)


# Tokens (PyJWT) --------------------------------------------------------------------------
def issue_token(user: str, now: float | None = None) -> str:
    now = time.time() if now is None else now
    return jwt.encode({"sub": user, "iat": int(now), "exp": int(now) + TOKEN_TTL_SECONDS}, TOKEN_SECRET,
                      algorithm="HS256")


def verify_token(token: str) -> dict:
    """Raises jwt.InvalidTokenError when the token is invalid or expired."""
    return jwt.decode(token, TOKEN_SECRET, algorithms=["HS256"])


# Records (protobuf) ----------------------------------------------------------------------
def to_record(item: dict) -> struct_pb2.Struct:
    record = struct_pb2.Struct()
    record.update(item)
    return record


def records_json(items: list[dict]) -> str:
    values = struct_pb2.ListValue()
    for item in items:
        values.values.add().struct_value.CopyFrom(to_record(item))
    return json_format.MessageToJson(values, sort_keys=True, indent=None)


# Supplier status (requests) --------------------------------------------------------------
def supplier_status(url: str, session: requests.Session | None = None) -> str:
    """Status reported by a supplier endpoint ("unknown" when it cannot be reached)."""
    http = session or requests.Session()
    try:
        resp = http.get(url, timeout=5)
        resp.raise_for_status()
        return str(resp.json().get("status", "unknown"))
    except (requests.RequestException, ValueError):
        return "unknown"


# Web handlers (Tornado) ------------------------------------------------------------------
class JsonHandler(tornado.web.RequestHandler):
    def write_json(self, data, status: int = 200) -> None:
        self.set_status(status)
        self.set_header("Content-Type", "application/json")
        self.finish(json.dumps(data))

    def current_claims(self) -> dict | None:
        header = self.request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        try:
            return verify_token(header[len("Bearer "):])
        except jwt.InvalidTokenError:
            return None


class HealthHandler(JsonHandler):
    def get(self) -> None:
        self.write_json({"status": "ok"})


class TokenHandler(JsonHandler):
    def post(self) -> None:
        try:
            user = str(json.loads(self.request.body or b"{}").get("user", "")).strip()
        except ValueError:
            user = ""
        if not user:
            self.write_json({"error": "user is required"}, 400)
            return
        self.write_json({"token": issue_token(user)})


class ItemsHandler(JsonHandler):
    def get(self) -> None:
        if self.current_claims() is None:
            self.write_json({"error": "a valid bearer token is required"}, 401)
            return
        self.set_header("Content-Type", "application/json")
        self.finish(records_json(ITEMS))


class IndexHandler(tornado.web.RequestHandler):
    def get(self) -> None:
        user = self.get_argument("user", "guest")
        self.finish(TEMPLATES.get_template("index.html").render(user=user, items=ITEMS))


def make_app() -> tornado.web.Application:
    return tornado.web.Application([
        (r"/health", HealthHandler),
        (r"/token", TokenHandler),
        (r"/items", ItemsHandler),
        (r"/", IndexHandler),
    ])


async def serve() -> None:
    make_app().listen(PORT)
    print(f"inventory-service listening on port {PORT}", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(serve())
