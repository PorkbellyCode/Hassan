"""데이터 출처 교체 지점 5개.

지금은 샘플 데이터(app/data/sample-batch.json)로 돌립니다. 계약이 확정되면 아래 함수만 실제 로직으로 바꾸면 되고,
pipeline.py 와 화면은 이 함수들이 돌려주는 모양(Request, Candidate, dict)만 사용합니다.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from pydantic import BaseModel

from . import inquiries as inq

SAMPLE = json.loads((Path(__file__).parent / "data" / "sample-batch.json").read_text(encoding="utf-8"))
TARGET_COUNTRIES = ("미국", "일본", "베트남")


class Request(BaseModel):
    """바이어 요청."""

    id: str
    source: str  # "buyKOREA" | "tradeKorea"
    title: str
    country: str
    category: str = "뷰티"
    buyer: str = ""
    quantity: str = ""
    posted: date | None = None
    due: date | None = None
    url: str = ""
    sample: bool = True


class Candidate(BaseModel):
    """현지 소매가 짝 + 국내 매입가."""

    product: str
    site: str
    currency: str
    retail_price: float
    supplier: str
    buy_price: float
    flag: str = ""


def collect(store: inq.Store, today: date) -> tuple[list[Request], int]:
    """[교체 지점 1] 바이어 요청 수집.

    지금: 샘플 12건 + 북마클릿으로 저장된 실제 buyKOREA 글(미국·일본·베트남, 미용만).
    실제: buyKOREA·tradeKorea 의 수집 에이전트가 가져온 목록으로 교체.
    마감이 지난 요청은 목록에서 빼고 개수만 돌려줍니다.
    """
    rows: list[Request] = []
    for r in SAMPLE["requests"]:
        rows.append(Request(
            id=r["id"], source=r["source"], title=r["title"], country=r["country"], buyer=r.get("buyer", ""),
            quantity=r.get("quantity", ""), posted=today + timedelta(days=r["posted"]), due=today + timedelta(days=r["due"]),
            url="", sample=True,
        ))
    for i in store.all():
        if i.country in TARGET_COUNTRIES and i.is_beauty:
            rows.append(Request(
                id=f"bk:{i.sn}", source="buyKOREA", title=i.title, country=i.country, buyer=i.company or "",
                quantity=i.quantity or "", posted=i.start, due=i.end, url=i.url, sample=False,
            ))
    alive = [r for r in rows if r.due is None or r.due >= today]
    return alive, len(rows) - len(alive)


def find_candidates(req: Request) -> list[Candidate]:
    """[교체 지점 2] 짝 찾기 + 국내 매입가 찾기 (최대 3개, 첫 번째가 가장 유력).

    지금: 샘플 데이터의 후보를 그대로 돌려줌(샘플이 아닌 요청은 []).
    실제: 현지 쇼핑몰(Amazon·Qoo10·Shopee 등)에서 같은 상품을 찾고, 국내 도매처에서 매입가를 찾는 로직
    (find_supplier 를 따로 두고 여기서 부름).
    """
    if not req.sample:
        return []
    for r in SAMPLE["requests"]:
        if r["id"] == req.id:
            cur = SAMPLE["countries"][req.country]["currency"]
            return [Candidate(currency=cur, **c) for c in r["candidates"][:3]]
    return []


def make_proposal_doc(proposal, judgment) -> str:
    """[교체 지점 3] 제안서 문서 만들기 → 링크를 돌려줌.

    지금: 이 앱의 미리보기 주소 "/proposals/{id}".
    실제: 제안서를 Google Drive 문서로 만들고 그 공유 링크를 돌려줌.
    """
    return f"/proposals/{proposal.id}"


def send_confirm_mail(proposal) -> None:
    """[교체 지점 4] 컨펌 요청 메일.

    지금: 아무것도 안 함.
    실제: 대표에게 제안서 링크가 담긴 컨펌 요청 이메일을 보냄.
    """
    return None


def country_params(country: str) -> dict:
    """[교체 지점 5] 국가별 상수 {currency, fx, vat, tar, clr, frt}.

    지금: 샘플 파일의 고정값. 실제: 환율 API·관세율 표 등으로 교체.
    """
    return dict(SAMPLE["countries"][country])
