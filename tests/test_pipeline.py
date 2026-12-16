from fastapi.testclient import TestClient

import app.main as m
from app import inquiries as inq

client = TestClient(m.app)


def fresh(monkeypatch):
    monkeypatch.setattr(m, "_store", inq.MemoryStore())
    monkeypatch.setattr(m, "_work", None)
    monkeypatch.setattr(inq, "make_notion", lambda: None)


def test_batch_runs_on_first_view_and_judges_everything(monkeypatch):
    fresh(monkeypatch)
    c = client.get("/api/collected").json()
    assert c["last_run"]["collected"] == 9 and len(c["items"]) == 9
    assert all(i["verdict"] in ("통과", "미달") for i in c["items"])
    js = client.get("/api/judgments").json()["items"]
    assert len(js) == 9 and js[0]["verdict"] == "통과"
    assert js[0]["match"]["currency"] and js[0]["result"]["steps"]


def test_buykorea_item_without_match_is_marked(monkeypatch):
    fresh(monkeypatch)
    client.post("/api/inquiries", json={"items": [{"sn": 317889, "ctgry": "003001", "title": "스킨케어 제품", "country": "일본"}]})
    run = client.post("/api/batch/run").json()
    assert run["collected"] == 10 and run["no_match"] == 1
    j = next(j for j in client.get("/api/judgments").json()["items"] if j["id"] == "bk:317889")
    assert j["verdict"] == "짝 없음" and j["item"]["source"] == "buyKOREA" and j["item"]["category"] == "화장품"


def test_proposal_flow(monkeypatch):
    fresh(monkeypatch)
    js = client.get("/api/judgments").json()["items"]
    ok = next(j for j in js if j["verdict"] == "통과")
    bad = next(j for j in js if j["verdict"] == "미달")
    assert client.post("/api/proposals", json={"judgment_id": bad["id"]}).status_code == 409
    assert client.post("/api/proposals", json={"judgment_id": "nope"}).status_code == 404
    p = client.post("/api/proposals", json={"judgment_id": ok["id"]}).json()
    assert p["status"] == "대기" and p["url"] == f"/proposals/{p['id']}"
    assert client.post("/api/proposals", json={"judgment_id": ok["id"]}).json()["id"] == p["id"]  # 두 번 눌러도 하나
    assert client.patch(f"/api/proposals/{p['id']}", json={"status": "메일 발송"}).json()["status"] == "메일 발송"
    assert client.patch(f"/api/proposals/{p['id']}", json={"status": "엉뚱"}).status_code == 422
    assert [x["id"] for x in client.get("/api/proposals").json()["items"]] == [p["id"]]
    html = client.get(p["url"]).text
    assert ok["item"]["title"] in html and "FOB" in html
    # 배치를 다시 돌려도 제안서 연결은 유지
    client.post("/api/batch/run")
    j = next(j for j in client.get("/api/judgments").json()["items"] if j["id"] == ok["id"])
    assert j["proposal_id"] == p["id"]


def test_screen_routes_serve_app():
    for path in ("/judgments", "/proposals"):
        assert client.get(path).text == client.get("/").text
