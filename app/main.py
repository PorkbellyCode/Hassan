"""해외 소싱 봇 데모 서버."""
from __future__ import annotations

import base64
import json
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import inquiries as inq
from . import pipeline as pl
from .margin import Offer, Result, Settings, evaluate

BASE = Path(__file__).parent
WEB = BASE / "web"  # React(Vite) 빌드 결과: frontend/ 에서 `npm run build` 하면 생김
DATA = json.loads((BASE / "data" / "offers.json").read_text(encoding="utf-8"))
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "")

app = FastAPI(title="해외 소싱 봇 데모", docs_url=None, redoc_url=None)


@app.middleware("http")
async def basic_auth(request: Request, call_next):
    """DEMO_PASSWORD가 설정되면 /healthz 외 모든 요청에 비밀번호를 요구합니다 (아이디는 아무거나)."""
    if not DEMO_PASSWORD or request.url.path == "/healthz":
        return await call_next(request)
    header = request.headers.get("authorization", "")
    if header.startswith("Basic "):
        try:
            _, _, pw = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except Exception:
            pw = ""
        if secrets.compare_digest(pw.encode(), DEMO_PASSWORD.encode()):
            return await call_next(request)
    return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="sourcing-demo", charset="UTF-8"'})


class EvaluateIn(BaseModel):
    settings: Settings = Settings()
    offers: list[Offer]


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/offers")
def offers():
    return DATA


@app.post("/api/evaluate", response_model=list[Result])
def evaluate_offers(body: EvaluateIn):
    return [evaluate(o, body.settings) for o in body.offers]


_store: inq.Store | None = None


def store() -> inq.Store:
    global _store
    if _store is None:
        _store = inq.make_store()
    return _store


class InquiriesIn(BaseModel):
    items: list[inq.InquiryIn]


@app.get("/api/inquiries")
def list_inquiries():
    s = store()
    return {"storage": s.kind, "notion": inq.make_notion() is not None, "items": [i.model_dump(mode="json") for i in s.all()]}


@app.post("/api/inquiries")
def save_inquiries(body: InquiriesIn):
    """북마클릿이 보낸 목록을 Neon(없으면 메모리)에 저장하고, 설정돼 있으면 노션에도 복사합니다."""
    s = store()
    rows, new = s.upsert(body.items[:500])
    notion, synced, errors = inq.make_notion(), 0, []
    if notion:
        for r in rows:
            try:
                pid = notion.upsert(r)
                if pid != r.notion_page_id:
                    s.set_notion_id(r.sn, pid)
                synced += 1
            except Exception as e:  # 노션 실패가 원본 저장을 막지 않게
                errors.append(f"{r.sn}: {str(e)[:160]}")
    return {"storage": s.kind, "saved": len(rows), "new": new, "notion_synced": synced, "notion_enabled": notion is not None, "notion_errors": errors[:5]}


# ---------------------------------------------------------------- 수집·판정·제안서

_work: pl.Work | None = None


def work() -> pl.Work:
    global _work
    if _work is None:
        _work = pl.Work(pl.Settings(**DATA["settings"]))
    return _work


def _collected() -> list[pl.Collected]:
    return pl.collected(DATA, store())


def _ensure_batch() -> pl.Work:
    w = work()
    if w.last_run is None:  # 서버가 막 켜졌으면 한 번 돌려 둠
        w.run_batch(_collected(), DATA)
    return w


@app.get("/api/collected")
def list_collected():
    w = _ensure_batch()
    items = _collected()
    return {"last_run": w.last_run, "items": [dict(i.model_dump(mode="json"), verdict=(w.judgments.get(i.id).verdict if i.id in w.judgments else None)) for i in items]}


@app.post("/api/batch/run")
def run_batch():
    """매일 도는 수집·짝찾기·판정 배치를 지금 바로 실행합니다 (수동 실행 버튼)."""
    return work().run_batch(_collected(), DATA)


@app.get("/api/judgments")
def list_judgments():
    w = _ensure_batch()
    order = {"통과": 0, "미달": 1, "짝 없음": 2}
    js = sorted(w.judgments.values(), key=lambda j: (order[j.verdict], -(j.result.margin_pct if j.result else 0)))
    return {"last_run": w.last_run, "target": w.settings.target, "items": [j.model_dump(mode="json") for j in js]}


class ProposalIn(BaseModel):
    judgment_id: str


@app.post("/api/proposals")
def create_proposal(body: ProposalIn):
    try:
        return work().propose(body.judgment_id)
    except KeyError as e:
        return JSONResponse({"detail": e.args[0]}, status_code=404)
    except ValueError as e:
        return JSONResponse({"detail": str(e)}, status_code=409)


@app.get("/api/proposals")
def list_proposals():
    ps = sorted(work().proposals.values(), key=lambda p: p.created_at, reverse=True)
    return {"items": [p.model_dump(mode="json") for p in ps]}


class StatusIn(BaseModel):
    status: pl.ProposalStatus


@app.patch("/api/proposals/{pid}")
def set_proposal_status(pid: str, body: StatusIn):
    p = work().proposals.get(pid)
    if p is None:
        return JSONResponse({"detail": "제안서가 없습니다"}, status_code=404)
    p.status = body.status
    return p


@app.get("/proposals/{pid}")
def proposal_page(pid: str):
    """제안서 미리보기 (나중에 구글 드라이브 문서로 바뀔 자리)."""
    w = work()
    p = w.proposals.get(pid)
    j = w.judgments.get(p.judgment_id) if p else None
    if p is None or j is None or j.result is None or j.match is None:
        return HTMLResponse("<p>제안서를 찾을 수 없습니다. 서버가 다시 시작되면 예시 제안서는 사라집니다.</p>", status_code=404)
    return HTMLResponse(pl.proposal_html(p, j))


_BOOKMARKLET = "\n".join(
    line for line in (BASE / "bookmarklet.js").read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("//")
)


@app.get("/api/bookmarklet")
def bookmarklet(request: Request):
    """/buykorea 화면의 북마클릿 링크. 앱 주소를 넣어 javascript: 링크로 돌려줍니다."""
    origin = str(request.base_url).rstrip("/")
    return {"href": "javascript:" + _BOOKMARKLET.strip() + "(" + json.dumps(origin) + ");void 0"}


@app.get("/manifest.webmanifest")
def manifest():
    return JSONResponse(
        {
            "name": "해외 소싱 봇 데모",
            "short_name": "소싱 데모",
            "start_url": "/",
            "display": "standalone",
            "background_color": "#ffffff",
            "theme_color": "#ff4a1c",
            "icons": [{"src": "/static/icon.svg", "sizes": "any", "type": "image/svg+xml"}],
        },
        media_type="application/manifest+json",
    )


NOT_BUILT = """<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><title>해외 소싱 봇 데모</title>
<p>해외 소싱 봇 데모: 화면(React)이 아직 빌드되지 않았습니다. frontend 폴더에서 <code>npm run build</code>를 실행해 주세요.</p></html>"""


def spa():
    """React 화면의 index.html. 화면 주소(/, /buykorea)는 모두 이 파일을 받고 React가 나눠 그립니다."""
    page = WEB / "index.html"
    if not page.exists():
        return HTMLResponse(NOT_BUILT)
    return FileResponse(page, headers={"Cache-Control": "no-cache"})


@app.get("/")
def index():
    return spa()


@app.get("/buykorea")
def buykorea_page():
    return spa()


@app.get("/judgments")
def judgments_page():
    return spa()


@app.get("/proposals")
def proposals_page():
    return spa()


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
# 빌드 파일 이름에 해시가 붙으므로 오래 캐시해도 됩니다.
app.mount("/assets", StaticFiles(directory=WEB / "assets", check_dir=False), name="assets")
