"""해외 소싱 봇 데모 서버."""
from __future__ import annotations

import base64
import json
import os
import secrets
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import inquiries as inq
from .margin import Offer, Result, Settings, evaluate

BASE = Path(__file__).parent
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


@app.get("/buykorea")
def buykorea_page():
    return FileResponse(BASE / "static" / "buykorea.html", headers={"Cache-Control": "no-cache"})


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


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
