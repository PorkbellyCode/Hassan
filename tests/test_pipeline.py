from datetime import date, timedelta

from fastapi.testclient import TestClient

import app.main as m
from app import inquiries as inq
from app import pipeline, sources

client = TestClient(m.app)


def bk(sn, country, ctgry, **kw):
    d = {"sn": sn, "ctgry": ctgry, "title": f"글{sn}", "country": country, "start": "2026.12.10", "end": "2027.12.25"}
    return inq.InquiryIn(**{**d, **kw})


def fresh(monkeypatch, rows=()):
    s = inq.MemoryStore()
    if rows:
        s.upsert(list(rows))
    monkeypatch.setattr(m, "_store", s)
    monkeypatch.setattr(pipeline, "_work", None)
    return s


def js():
    return {j["id"]: j for j in client.get("/api/judgments").json()["items"]}


def test_collect_filters_country_category_and_expired(monkeypatch):
    fresh(monkeypatch, [bk(1, "미국", "003001"), bk(2, "나이지리아", "003001"), bk(3, "미국", "010004"), bk(4, "일본", "003002", end="2020.01.01")])
    reqs, hidden = sources.collect(m.store(), date.today())
    ids = {r.id for r in reqs}
    assert "bk:1" in ids and not ids & {"bk:2", "bk:3", "bk:4"}
    assert hidden == 2 + 1  # 샘플 s04, s11 + 마감 지난 bk:4
    assert "s04" not in ids and "s11" not in ids
    real = next(r for r in reqs if r.id == "bk:1")
    assert real.sample is False and real.category == "뷰티" and real.source == "buyKOREA"


def test_first_view_runs_batch_and_collected_shape(monkeypatch):
    fresh(monkeypatch, [bk(1, "미국", "003001")])
    d = client.get("/api/collected").json()
    assert d["last_run"]["collected"] == len(d["items"]) == 11
    assert d["hidden_expired"] == 2
    assert "s04" not in {i["id"] for i in d["items"]}
    posted = [i["posted"] for i in d["items"]]
    assert posted == sorted(posted, reverse=True)
    assert next(i for i in d["items"] if i["id"] == "bk:1")["verdict"] == "짝 없음"


def test_retry_loop(monkeypatch):
    fresh(monkeypatch)
    j = js()
    assert (j["s02"]["verdict"], j["s02"]["chosen"], len(j["s02"]["attempts"])) == ("통과", 1, 2)
    assert not j["s02"]["attempts"][0]["result"]["passed"] and j["s02"]["attempts"][1]["result"]["passed"]
    assert (j["s03"]["verdict"], j["s03"]["chosen"], len(j["s03"]["attempts"])) == ("미달", 2, 3)
    assert (j["s08"]["verdict"], j["s08"]["chosen"], j["s08"]["attempts"]) == ("짝 없음", None, [])
    assert "s04" not in j  # 마감 지난 건 판정 대상 아님
    order = [x["verdict"] for x in client.get("/api/judgments").json()["items"]]
    assert order == sorted(order, key=["통과", "미달", "짝 없음"].index)


def test_dates_are_relative_to_today(monkeypatch):
    fresh(monkeypatch)
    it = {i["id"]: i for i in client.get("/api/collected").json()["items"]}
    assert it["s01"]["due"] == (date.today() + timedelta(days=12)).isoformat()


def test_proposal_idempotent_and_guards(monkeypatch):
    fresh(monkeypatch)
    a = client.post("/api/proposals", json={"judgment_id": "s02"})
    b = client.post("/api/proposals", json={"judgment_id": "s02"})
    assert a.status_code == 200 and a.json() == b.json()
    p = a.json()
    assert p["id"] == "P001" and p["status"] == "초안" and p["url"] == "/proposals/P001"
    assert len(client.get("/api/proposals").json()["items"]) == 1
    assert client.post("/api/proposals", json={"judgment_id": "s03"}).status_code == 409
    assert client.post("/api/proposals", json={"judgment_id": "nope"}).status_code == 404
    assert js()["s02"]["proposal_id"] == "P001"
    assert client.post("/api/proposals", json={"judgment_id": "s01"}).json()["id"] == "P002"
    assert [x["id"] for x in client.get("/api/proposals").json()["items"]] == ["P002", "P001"]


def test_status_transitions(monkeypatch):
    fresh(monkeypatch)
    mails = []
    monkeypatch.setattr(sources, "send_confirm_mail", lambda p: mails.append(p.id))
    client.post("/api/proposals", json={"judgment_id": "s02"})
    st = lambda s: client.post("/api/proposals/P001/status", json={"status": s})
    assert st("컨펌됨").status_code == 409 and not mails
    assert st("컨펌 요청").json()["status"] == "컨펌 요청" and mails == ["P001"]
    assert st("반려").json()["status"] == "반려"
    assert st("컨펌 요청").status_code == 409
    assert st("초안").json()["status"] == "초안"
    st("컨펌 요청")
    assert st("컨펌됨").json()["status"] == "컨펌됨"
    assert st("초안").status_code == 409
    assert st("엉뚱").status_code == 422
    assert client.post("/api/proposals/P999/status", json={"status": "반려"}).status_code == 404


def test_batch_rerun_keeps_links(monkeypatch):
    fresh(monkeypatch)
    client.post("/api/proposals", json={"judgment_id": "s02"})
    client.post("/api/proposals/P001/status", json={"status": "컨펌 요청"})
    r = client.post("/api/batch/run", json={})
    assert r.status_code == 200 and r.json()["judged"] == 10
    assert client.post("/api/batch/run").status_code == 200
    assert js()["s02"]["proposal_id"] == "P001"
    assert client.post("/api/proposals", json={"judgment_id": "s02"}).json()["id"] == "P001"
    assert client.get("/api/proposals").json()["items"][0]["status"] == "컨펌 요청"


def test_constants_change_verdicts(monkeypatch):
    fresh(monkeypatch)
    before = client.get("/api/judgments").json()
    assert before["constants"] == {"r": 0.35, "f": 0.12, "b": 0.25, "target": 20, "dom": 200}
    n = sum(i["verdict"] == "통과" for i in before["items"])
    r = client.put("/api/constants", json={**before["constants"], "target": 50})
    assert r.json()["constants"]["target"] == 50 and r.json()["last_run"]["passed"] < n
    assert sum(i["verdict"] == "통과" for i in client.get("/api/judgments").json()["items"]) < n
    assert client.put("/api/constants", json={"target": "x"}).status_code == 422


def test_preview_escapes_and_routes(monkeypatch):
    fresh(monkeypatch)
    client.post("/api/proposals", json={"judgment_id": "s02"})
    page = client.get("/proposals/P001")
    assert page.status_code == 200 and "샘플" in page.text
    assert client.get("/proposals/P404").status_code == 404
    w = pipeline.work()
    w.proposals["P001"].title = "<script>alert(1)</script>"
    w.proposals["P001"].buyer = "<b>x</b>"
    t = client.get("/proposals/P001").text
    assert "<script>" not in t and "&lt;script&gt;" in t and "<b>x</b>" not in t
    assert client.get("/judgments").status_code == 200 and client.get("/proposals").status_code == 200


def test_proposal_is_snapshot(monkeypatch):
    fresh(monkeypatch)
    pid = client.post("/api/proposals", json={"judgment_id": "s02"}).json()["id"]
    before = client.get(f"/proposals/{pid}").text
    assert "도매몰 A" in before and "4,800원" in before
    r = client.put("/api/constants", json={"r": 0.35, "f": 0.12, "b": 0.25, "target": 10, "dom": 200})
    assert r.status_code == 200
    assert js()["s02"]["chosen"] == 0  # 재판정으로 다른 후보가 선택됨
    assert client.get(f"/proposals/{pid}").text == before
    assert client.get("/api/proposals").json()["items"][0]["snapshot"]["candidate"]["supplier"].startswith("국내 도매몰 A")


def test_collect_survives_store_failure(monkeypatch):
    class Broken(inq.MemoryStore):
        def all(self):
            raise RuntimeError("neon down")

    reqs, hidden = sources.collect(Broken(), date.today())
    assert len(reqs) == 10 and all(r.sample for r in reqs)
    monkeypatch.setattr(m, "_store", Broken())
    monkeypatch.setattr(pipeline, "_work", None)
    assert client.get("/api/judgments").status_code == 200


def test_constants_validation(monkeypatch):
    fresh(monkeypatch)
    ok = {"r": 0.35, "f": 0.12, "b": 0.25, "target": 20, "dom": 200}
    for bad in ({"target": float("nan")}, {"dom": float("inf")}, {"r": 1.5}, {"target": 100}, {"dom": -1}):
        assert client.put("/api/constants", content=__import__("json").dumps({**ok, **bad}), headers={"content-type": "application/json"}).status_code == 422
    assert client.get("/api/judgments").status_code == 200
    assert client.put("/api/constants", json={**ok, "target": 15}).status_code == 200


def test_judgment_with_proposal_kept_after_expiry(monkeypatch):
    fresh(monkeypatch)
    w = pipeline.work()
    pid = client.post("/api/proposals", json={"judgment_id": "s02"}).json()["id"]
    orig = sources.collect
    # s02 가 마감으로 수집 목록에서 빠진 상황
    monkeypatch.setattr(sources, "collect", lambda store, today: ([r for r in orig(store, today)[0] if r.id != "s02"], 3))
    w.run_batch()
    assert "s02" not in js()  # 판정 목록에는 안 보임
    assert w.judgments["s02"].proposal_id == pid  # 연결은 유지
    assert client.get(f"/proposals/{pid}").status_code == 200
    assert client.post("/api/proposals", json={"judgment_id": "s02"}).json()["id"] == pid
