import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

import app.main as m
from app import inquiries as inq

client = TestClient(m.app)
SAMPLE = [
    {"sn": 317889, "ctgry": "003001003001", "title": "스킨케어 제품", "country": "일본", "start": "2026.11.25", "end": "2026.12.25", "msgs": 0, "favs": 1, "views": 73},
    {"sn": 323224, "ctgry": "010004004004", "title": "Steel", "country": "미국", "start": "2026.12.11", "end": "2027.06.09", "msgs": 0, "favs": 0, "views": 0},
]


def fresh(monkeypatch, notion=None):
    monkeypatch.setattr(m, "_store", inq.MemoryStore())
    monkeypatch.setattr(inq, "make_notion", lambda: notion)


def test_save_and_upsert_by_sn(monkeypatch):
    fresh(monkeypatch)
    r = client.post("/api/inquiries", json={"items": SAMPLE}).json()
    assert r == {"storage": "memory", "saved": 2, "new": 2, "notion_synced": 0, "notion_enabled": False, "notion_errors": []}
    changed = dict(SAMPLE[0], views=80)
    r = client.post("/api/inquiries", json={"items": [changed]}).json()
    assert r["new"] == 0
    items = client.get("/api/inquiries").json()["items"]
    assert len(items) == 2
    sk = next(i for i in items if i["sn"] == 317889)
    assert sk["views"] == 80 and sk["is_beauty"] and sk["start"] == "2026-11-25"
    assert sk["url"].endswith("inqrySn=317889")
    assert not next(i for i in items if i["sn"] == 323224)["is_beauty"]


def test_rejects_extra_personal_fields_silently_and_bad_input(monkeypatch):
    fresh(monkeypatch)
    item = dict(SAMPLE[0], email="x@y.z", buyer="kim")
    client.post("/api/inquiries", json={"items": [item]})
    stored = client.get("/api/inquiries").json()["items"][0]
    assert "email" not in stored and "buyer" not in stored
    assert client.post("/api/inquiries", json={"items": [dict(SAMPLE[0], sn=0)]}).status_code == 422


def test_notion_create_then_update(monkeypatch):
    calls = []

    def handler(req: httpx.Request):
        calls.append((req.method, req.url.path))
        if req.url.path.endswith("/query"):
            return httpx.Response(200, json={"results": []})
        if req.method == "POST":
            body = json.loads(req.content)
            assert body["parent"] == {"database_id": "db1"}
            assert body["properties"]["SN"] == {"number": 317889}
            return httpx.Response(200, json={"id": "page-1"})
        return httpx.Response(200, json={"id": "page-1"})

    notion = inq.Notion("t", "db1", client=httpx.Client(base_url="https://api.notion.com/v1", transport=httpx.MockTransport(handler)))
    fresh(monkeypatch, notion)
    r = client.post("/api/inquiries", json={"items": [SAMPLE[0]]}).json()
    assert r["notion_synced"] == 1
    client.post("/api/inquiries", json={"items": [SAMPLE[0]]})
    assert calls == [("POST", "/v1/databases/db1/query"), ("POST", "/v1/pages"), ("PATCH", "/v1/pages/page-1")]


def test_notion_failure_does_not_block_save(monkeypatch):
    notion = inq.Notion("t", "db1", client=httpx.Client(base_url="https://api.notion.com/v1", transport=httpx.MockTransport(lambda r: httpx.Response(401, json={}))))
    fresh(monkeypatch, notion)
    r = client.post("/api/inquiries", json={"items": SAMPLE}).json()
    assert r["saved"] == 2 and r["notion_synced"] == 0 and r["notion_errors"]


def test_sample_file_parses():
    p = Path(__file__).parents[1] / "app" / "data" / "buykorea-sample.json"
    items = [inq.InquiryIn(**i) for i in json.loads(p.read_text(encoding="utf-8"))["items"]]
    assert len(items) == 17 and sum(i.ctgry.startswith("003") for i in items) == 4


def test_page_has_bookmarklet():
    html = client.get("/buykorea").text
    assert "dv-CtgryGoodsList" in html and "/api/inquiries" in html
