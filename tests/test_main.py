import json

import jwt
import pytest
import requests
from tornado.testing import AsyncHTTPTestCase

from app import main


class ServiceTest(AsyncHTTPTestCase):
    def get_app(self):
        return main.make_app()

    def test_health(self):
        resp = self.fetch("/health")
        assert resp.code == 200
        assert json.loads(resp.body) == {"status": "ok"}

    def test_items_require_a_token(self):
        assert self.fetch("/items").code == 401
        assert self.fetch("/items", headers={"Authorization": "Bearer not-a-token"}).code == 401

    def test_token_then_items(self):
        resp = self.fetch("/token", method="POST", body=json.dumps({"user": "alice"}))
        assert resp.code == 200
        token = json.loads(resp.body)["token"]
        resp = self.fetch("/items", headers={"Authorization": f"Bearer {token}"})
        assert resp.code == 200
        items = json.loads(resp.body)
        assert [i["sku"] for i in items] == ["SKU-1001", "SKU-1002", "SKU-2001"]
        assert items[0]["quantity"] == 1200

    def test_token_needs_a_user(self):
        assert self.fetch("/token", method="POST", body="{}").code == 400
        assert self.fetch("/token", method="POST", body="not json").code == 400

    def test_index_escapes_html(self):
        resp = self.fetch("/?user=%3Cscript%3Ex%3C/script%3E")
        assert resp.code == 200
        body = resp.body.decode()
        assert "&lt;script&gt;" in body and "<script>" not in body
        assert "Steel bolt M8" in body


def test_token_round_trip_and_expiry():
    claims = main.verify_token(main.issue_token("bob"))
    assert claims["sub"] == "bob"
    expired = main.issue_token("bob", now=0)
    with pytest.raises(jwt.ExpiredSignatureError):
        main.verify_token(expired)


def test_tampered_token_is_rejected():
    token = main.issue_token("carol")
    other = jwt.encode({"sub": "carol"}, "a-different-secret-of-sufficient-length-0123456789", algorithm="HS256")
    assert main.verify_token(token)["sub"] == "carol"
    with pytest.raises(jwt.InvalidSignatureError):
        main.verify_token(other)


def test_records_json_round_trip():
    data = json.loads(main.records_json(main.ITEMS))
    assert data == main.ITEMS


class _Resp:
    def __init__(self, payload, error=None):
        self.payload, self.error = payload, error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.payload


class _Session:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc = resp, exc

    def get(self, url, timeout):
        assert timeout == 5
        if self.exc:
            raise self.exc
        return self.resp


def test_supplier_status():
    assert main.supplier_status("https://supplier.invalid/status", _Session(_Resp({"status": "open"}))) == "open"
    assert main.supplier_status("https://supplier.invalid/status", _Session(exc=requests.ConnectionError())) == "unknown"
    failing = _Resp({}, error=requests.HTTPError("503"))
    assert main.supplier_status("https://supplier.invalid/status", _Session(failing)) == "unknown"
