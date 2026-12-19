"""해외 소싱 봇 데모 서버."""
from __future__ import annotations

import base64
import json
import os
import secrets
from pathlib import Path
from typing import Literal

from urllib.parse import quote

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import inquiries as inq
from . import pipeline, references
from .margin import Offer, Result, Settings, evaluate

BASE = Path(__file__).parent
WEB = BASE / "web"  # React(Vite) 빌드 결과: frontend/ 에서 `npm run build` 하면 생김
DATA = json.loads((BASE / "data" / "offers.json").read_text(encoding="utf-8"))
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "")

app = FastAPI(title="해외 소싱 봇 데모", docs_url=None, redoc_url=None)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # NaN 같은 입력값이 에러 본문에 그대로 실리면 JSON 직렬화가 깨지므로 input·ctx 는 뺌
    errs = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errs})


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


class ProposalIn(BaseModel):
    request_id: str
    offer_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)  # 사람이 판정한 제안 공급가(원)
    reference_id: str | None = None


class StatusIn(BaseModel):
    status: Literal["초안", "컨펌 요청", "컨펌됨", "반려"]


def _guard(fn, *a):
    try:
        return fn(*a)
    except pipeline.NotFound as e:
        return JSONResponse({"detail": str(e)}, status_code=404)
    except pipeline.Conflict as e:
        return JSONResponse({"detail": str(e)}, status_code=409)


@app.get("/api/collected")
def api_collected():
    return pipeline.work().collected()


@app.post("/api/batch/run")
def api_batch_run():
    return pipeline.work().run_batch()


@app.post("/api/proposals")
def api_create_proposal(body: ProposalIn):
    return _guard(pipeline.work().create_proposal, body.request_id, body.offer_price, body.reference_id)


@app.get("/api/proposals")
def api_proposals():
    return {"items": pipeline.work().list_proposals()}


@app.post("/api/proposals/{pid}/status")
def api_proposal_status(pid: str, body: StatusIn):
    return _guard(pipeline.work().set_status, pid, body.status)


@app.get("/proposals/{pid}")
def proposal_preview(pid: str):
    page = pipeline.work().preview(pid)
    if page is None:
        return JSONResponse({"detail": "제안서를 찾을 수 없습니다"}, status_code=404)
    return HTMLResponse(page)


@app.get("/api/references")
def api_references():
    return {"items": references.store().list()}


@app.post("/api/references")
async def api_upload_reference(file: UploadFile = File(...)):
    data = await file.read(references.MAX_BYTES + 1)  # 한도+1 바이트까지만 읽어 초과 여부 판단
    try:
        return await run_in_threadpool(references.store().add, file.filename or "", data)
    except references.BadType as e:
        return JSONResponse({"detail": str(e)}, status_code=415)
    except references.TooLarge as e:
        return JSONResponse({"detail": str(e)}, status_code=413)


@app.delete("/api/references/{rid}")
def api_delete_reference(rid: str):
    if not references.store().delete(rid):
        return JSONResponse({"detail": "참고 자료를 찾을 수 없습니다"}, status_code=404)
    return {"ok": True}


@app.get("/api/references/{rid}/file")
def api_reference_file(rid: str):
    found = references.store().file(rid)
    if found is None:
        return JSONResponse({"detail": "참고 자료를 찾을 수 없습니다"}, status_code=404)
    ref, data, media = found
    ascii_name = "".join(c if c.isascii() and c.isprintable() and c not in '"\\' else "_" for c in ref.name)
    disp = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(ref.name, safe='')}"
    return Response(data, media_type=media, headers={"Content-Disposition": disp, "X-Content-Type-Options": "nosniff"})


@app.get("/judgments")
def judgments_page():
    """판정 화면은 없어졌습니다(사람이 수작업으로 판정). 예전 주소는 수집 화면으로."""
    return RedirectResponse("/", status_code=307)


@app.get("/proposals")
def proposals_page():
    return spa()


@app.get("/")
def index():
    return spa()


@app.get("/buykorea")
def buykorea_page():
    return spa()


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
# 빌드 파일 이름에 해시가 붙으므로 오래 캐시해도 됩니다.
app.mount("/assets", StaticFiles(directory=WEB / "assets", check_dir=False), name="assets")
