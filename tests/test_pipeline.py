from datetime import date, timedelta

from fastapi.testclient import TestClient

import app.main as m
from app import inquiries as inq
from app import pipeline, references, sources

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
    monkeypatch.setattr(references, "_store", None)
    return s


def items():
    return {i["id"]: i for i in client.get("/api/collected").json()["items"]}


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
    run = d["last_run"]
    assert run["collected"] == len(d["items"]) == 11 and d["hidden_expired"] == 2
    assert set(run) == {"at", "collected", "hidden_expired", "with_materials", "no_materials"}
    assert (run["with_materials"], run["no_materials"]) == (9, 2)  # s08, bk:1 은 자료 없음
    assert "s04" not in {i["id"] for i in d["items"]}
    posted = [i["request"]["posted"] for i in d["items"]]
    assert posted == sorted(posted, reverse=True)
    it = {i["id"]: i for i in d["items"]}
    assert set(it["s02"]) == {"id", "request", "materials", "proposal_id", "collected_at"}
    assert it["bk:1"]["materials"] == [] and it["s08"]["materials"] == []
    assert len(it["s03"]["materials"]) == 3 and it["s03"]["proposal_id"] is None
    mat = it["s02"]["materials"][1]
    assert mat["supplier"].startswith("국내 도매몰 A") and mat["buy_price"] == 4800 and mat["currency"] == "USD"
    assert set(mat) == {"product", "site", "currency", "retail_price", "supplier", "buy_price", "flag"}


def test_dates_are_relative_to_today(monkeypatch):
    fresh(monkeypatch)
    assert items()["s01"]["request"]["due"] == (date.today() + timedelta(days=12)).isoformat()


def test_removed_judgment_endpoints(monkeypatch):
    fresh(monkeypatch)
    assert client.get("/api/judgments").status_code in (404, 405)
    assert client.put("/api/constants", json={}).status_code in (404, 405)
    r = client.get("/judgments", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/"


def test_proposal_idempotent_and_guards(monkeypatch):
    fresh(monkeypatch)
    a = client.post("/api/proposals", json={"request_id": "s03", "offer_price": 12000})
    b = client.post("/api/proposals", json={"request_id": "s03"})
    assert a.status_code == 200 and a.json() == b.json()
    p = a.json()
    assert p["id"] == "P001" and p["status"] == "초안" and p["url"] == "/proposals/P001"
    assert p["request_id"] == "s03" and p["offer_price"] == 12000 and p["reference_id"] is None and p["reference_name"] is None
    assert len(client.get("/api/proposals").json()["items"]) == 1
    assert client.post("/api/proposals", json={"request_id": "nope"}).status_code == 404
    assert client.post("/api/proposals", json={"request_id": "s01", "reference_id": "R999"}).status_code == 404
    assert items()["s03"]["proposal_id"] == "P001"
    # 자료가 없어도(사람이 판정) 만들 수 있음, 공급가 없으면 null
    q = client.post("/api/proposals", json={"request_id": "s08"}).json()
    assert q["id"] == "P002" and q["offer_price"] is None
    assert [x["id"] for x in client.get("/api/proposals").json()["items"]] == ["P002", "P001"]


def test_offer_price_validation(monkeypatch):
    fresh(monkeypatch)
    for bad in (0, -1, "x"):
        assert client.post("/api/proposals", json={"request_id": "s01", "offer_price": bad}).status_code == 422
    for bad in ("NaN", "Infinity"):
        body = '{"request_id": "s01", "offer_price": %s}' % bad
        assert client.post("/api/proposals", content=body, headers={"content-type": "application/json"}).status_code == 422
    assert client.get("/api/proposals").json()["items"] == []
    assert client.post("/api/proposals", json={"request_id": "s01", "offer_price": None}).status_code == 200


def test_proposal_with_reference(monkeypatch):
    fresh(monkeypatch)
    ref = references.store().add("회사 양식.pdf", b"%PDF-1.4")
    p = client.post("/api/proposals", json={"request_id": "s02", "reference_id": ref.id}).json()
    assert (p["reference_id"], p["reference_name"]) == (ref.id, "회사 양식.pdf")
    assert p["snapshot"]["reference"] == {"slides": [], "colors": [], "fonts": []}
    # 참고 자료를 지워도 제안서는 그대로
    assert client.delete(f"/api/references/{ref.id}").json() == {"ok": True}
    assert client.get("/proposals/P001").status_code == 200
    assert client.get("/api/proposals").json()["items"][0]["reference_name"] == "회사 양식.pdf"


def test_status_transitions(monkeypatch):
    fresh(monkeypatch)
    mails = []
    monkeypatch.setattr(sources, "send_confirm_mail", lambda p: mails.append(p.id))
    client.post("/api/proposals", json={"request_id": "s02"})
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
    client.post("/api/proposals", json={"request_id": "s02"})
    client.post("/api/proposals/P001/status", json={"status": "컨펌 요청"})
    r = client.post("/api/batch/run", json={})
    assert r.status_code == 200 and r.json()["collected"] == 10
    assert client.post("/api/batch/run").status_code == 200
    assert items()["s02"]["proposal_id"] == "P001"
    assert client.post("/api/proposals", json={"request_id": "s02"}).json()["id"] == "P001"
    assert client.get("/api/proposals").json()["items"][0]["status"] == "컨펌 요청"


def test_preview_escapes_and_routes(monkeypatch):
    fresh(monkeypatch)
    client.post("/api/proposals", json={"request_id": "s02"})
    page = client.get("/proposals/P001")
    assert page.status_code == 200 and "샘플 초안입니다" in page.text
    assert "미정(사람이 판정 후 입력)" in page.text and "19 USD" in page.text and "4,800원" in page.text
    assert client.get("/proposals/P404").status_code == 404
    w = pipeline.work()
    w.proposals["P001"].title = "<script>alert(1)</script>"
    w.proposals["P001"].buyer = "<b>x</b>"
    t = client.get("/proposals/P001").text
    assert "<script>" not in t and "&lt;script&gt;" in t and "<b>x</b>" not in t
    assert client.get("/proposals").status_code == 200
    client.post("/api/proposals", json={"request_id": "s01", "offer_price": 15000})
    assert "15,000원" in client.get("/proposals/P002").text


def test_proposal_is_snapshot(monkeypatch):
    fresh(monkeypatch)
    pid = client.post("/api/proposals", json={"request_id": "s02"}).json()["id"]
    before = client.get(f"/proposals/{pid}").text
    assert "도매몰 A" in before and "4,800원" in before
    w = pipeline.work()
    w.research["s02"].materials[1].supplier = "바뀐 매입처"
    w.research["s02"].request.title = "바뀐 제목"
    monkeypatch.setattr(sources, "find_candidates", lambda r: [])
    w.run_batch()
    assert items()["s02"]["materials"] == []
    assert client.get(f"/proposals/{pid}").text == before
    snap = client.get("/api/proposals").json()["items"][0]["snapshot"]
    assert snap["materials"][1]["supplier"].startswith("국내 도매몰 A") and snap["reference"] is None


def test_collect_survives_store_failure(monkeypatch):
    class Broken(inq.MemoryStore):
        def all(self):
            raise RuntimeError("neon down")

    reqs, hidden = sources.collect(Broken(), date.today())
    assert len(reqs) == 10 and all(r.sample for r in reqs)
    monkeypatch.setattr(m, "_store", Broken())
    monkeypatch.setattr(pipeline, "_work", None)
    assert client.get("/api/collected").status_code == 200


def test_research_with_proposal_kept_after_expiry(monkeypatch):
    fresh(monkeypatch)
    w = pipeline.work()
    pid = client.post("/api/proposals", json={"request_id": "s02"}).json()["id"]
    orig = sources.collect
    # s02 가 마감으로 수집 목록에서 빠진 상황
    monkeypatch.setattr(sources, "collect", lambda store, today: ([r for r in orig(store, today)[0] if r.id != "s02"], 3))
    w.run_batch()
    assert "s02" not in items()  # 수집 목록에는 안 보임
    assert w.research["s02"].proposal_id == pid  # 연결은 유지
    assert client.get(f"/proposals/{pid}").status_code == 200
    assert client.post("/api/proposals", json={"request_id": "s02"}).json()["id"] == pid


def test_section_kind_matches_slide_titles():
    k = pipeline._section_kind
    assert k("Market Opportunity") == "materials" and k("Pricing & Terms") == "price"
    assert k("인증·규제 현황") == "memo" and k("Company Introduction") is None
    assert k("제품 가격") == "price"
