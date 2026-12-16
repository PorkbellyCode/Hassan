import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.margin import Offer, Settings, evaluate

client = TestClient(app)
DATA = json.loads((Path(__file__).parents[1] / "app" / "data" / "offers.json").read_text(encoding="utf-8"))


def test_reverse_calc_matches_review_doc_example():
    # 검토 문서 4-5 예시: ¥1,980 → FOB 상한 약 ¥700
    o = Offer(id="x", p=1980, fx=1, vat=10, tar=0, clr=60, frt=50, buy=0)
    s = Settings(r=0.40, f=0.0, b=0.25, target=20, dom=0)
    assert round(evaluate(o, s).fob_cap) == 700


def test_loss_raises_cost():
    s = Settings()
    a = evaluate(Offer(id="a", p=100, fx=10, buy=300), s)
    b = evaluate(Offer(id="b", p=100, fx=10, buy=300, loss=10), s)
    assert b.cost > a.cost and b.margin < a.margin


def test_offer_price_between_floor_and_cap_when_passing():
    s = Settings()
    for o in DATA["offers"]:
        r = evaluate(Offer(**o), s)
        if r.passed:
            assert r.offer_price <= r.fob_cap + 1e-6
            assert (r.offer_price - r.cost) / r.offer_price * 100 >= s.target - 1e-6


def test_sample_data_has_mixed_verdicts():
    rs = client.post("/api/evaluate", json={"settings": DATA["settings"], "offers": DATA["offers"]}).json()
    assert len(rs) == 9
    assert any(r["passed"] for r in rs) and not all(r["passed"] for r in rs)


def test_pages_and_health():
    assert client.get("/healthz").json() == {"ok": True}
    assert "소싱" in client.get("/").text
    assert client.get("/api/offers").json()["offers"]
    assert client.get("/manifest.webmanifest").status_code == 200


def test_react_build_served_when_present():
    import app.main as m

    if not (m.WEB / "index.html").exists():
        return  # 프론트엔드를 빌드하지 않은 환경 (CI는 빌드 후 테스트)
    html = client.get("/").text
    assert '<div id="root">' in html
    asset = next((m.WEB / "assets").glob("*.js")).name
    assert client.get(f"/assets/{asset}").status_code == 200


def test_password_gate(monkeypatch):
    import app.main as m

    monkeypatch.setattr(m, "DEMO_PASSWORD", "pw")
    assert client.get("/").status_code == 401
    assert client.get("/healthz").status_code == 200
    assert client.get("/", auth=("any", "pw")).status_code == 200
