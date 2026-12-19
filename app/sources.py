"""데이터 출처 교체 지점 5개: collect(수집), find_candidates(자료 찾기: 현지 소매가 후보), find_supplier(국내 매입가),
make_proposal_doc(참고 자료를 닮은 구글 드라이브 제안서), send_confirm_mail(대표 컨펌 메일).
에이전트는 자료수집·제안서 작성 두 단계만 맡고, 판정(마진·규제 통과 여부)은 사람이 수작업으로 합니다.
(country_params 는 교체 지점이 아니라 국가별 상수 도우미입니다.)

지금은 샘플 데이터(app/data/sample-batch.json)로 돌립니다. 계약이 확정되면 아래 함수만 실제 로직으로 바꾸면 되고,
pipeline.py 와 화면은 이 함수들이 돌려주는 모양(Request, Candidate, dict)만 사용합니다.
"""
from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path

from pydantic import BaseModel

from . import inquiries as inq

log = logging.getLogger(__name__)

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
    """에이전트가 모은 자료 한 건(API에서는 Material): 현지 소매가 후보 + 국내 매입처·매입가 + 규제 메모."""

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
    try:
        stored = store.all()
    except Exception:  # Neon 장애 등: 샘플 요청만으로 계속
        log.warning("buyKOREA 저장소를 읽지 못해 샘플 요청만 사용합니다", exc_info=True)
        stored = []
    for i in stored:
        if i.country in TARGET_COUNTRIES and i.is_beauty:
            rows.append(Request(
                id=f"bk:{i.sn}", source="buyKOREA", title=i.title, country=i.country, buyer=i.company or "",
                quantity=i.quantity or "", posted=i.start, due=i.end, url=i.url, sample=False,
            ))
    alive = [r for r in rows if r.due is None or r.due >= today]
    return alive, len(rows) - len(alive)


def find_candidates(req: Request) -> list[Candidate]:
    """[교체 지점 2] 자료 찾기: 요청 하나에 대한 자료 (최대 3개, 첫 번째가 가장 유력). 판정은 하지 않음.

    지금: 샘플 데이터의 후보(상품·사이트·현지 소매가·규제 메모)를 돌려줌. 샘플이 아닌 요청은 [].
    실제: 현지 쇼핑몰(Amazon·Qoo10·Shopee 등)에서 같은 상품을 찾고, 각 상품마다 find_supplier 로 국내 매입가를 붙이고
    규제 메모(성분·인증 등)를 채움. 사람이 이 자료를 보고 직접 판정합니다.
    """
    if not req.sample:
        return []
    for r in SAMPLE["requests"]:
        if r["id"] == req.id:
            cur = SAMPLE["countries"][req.country]["currency"]
            out = []
            for c in r["candidates"][:3]:
                retail = {k: c[k] for k in ("product", "site", "retail_price", "flag") if k in c}
                found = find_supplier(req, retail)
                if found:
                    supplier, buy_price = found
                    out.append(Candidate(currency=cur, supplier=supplier, buy_price=buy_price, **retail))
            return out
    return []


def find_supplier(req: Request, retail: dict) -> tuple[str, float] | None:
    """[교체 지점 3] 국내 매입가 찾기 → (매입처, 개당 매입가 원) 또는 못 찾으면 None.

    retail 은 현지 소매가 후보 {product, site, retail_price, flag}.
    지금: 샘플 데이터에 적힌 매입처·매입가.
    실제: 고객이 알려준 국내 사이트들에서 같은 상품의 매입가를 가져옴.
    """
    for r in SAMPLE["requests"]:
        if r["id"] == req.id:
            for c in r["candidates"]:
                if c["product"] == retail["product"]:
                    return c["supplier"], c["buy_price"]
    return None


def make_proposal_doc(proposal, research, reference) -> str:
    """[교체 지점 4] 제안서 문서 만들기 → 링크를 돌려줌.

    proposal: pipeline.Proposal (snapshot 에 요청·자료·참고 자료 분석, offer_price 는 사람이 넣은 제안 공급가 또는 None)
    research: pipeline.Research, reference: references.Reference 또는 None (원본 파일은 references.store().file(id))
    지금: 이 앱의 미리보기 주소 "/proposals/{id}".
    실제: 참고 자료 .pptx 를 템플릿으로 python-pptx 등으로 같은 구성(슬라이드 순서)·디자인(테마 색·글꼴)의
    제안서 PPT를 만들어 구글 드라이브에 올리고 그 공유 링크를 돌려줌. 참고 자료가 없으면 기본 양식.
    """
    return f"/proposals/{proposal.id}"


def send_confirm_mail(proposal) -> None:
    """[교체 지점 5] 대표 컨펌 메일.

    지금: 아무것도 안 함.
    실제: 대표에게 제안서 링크가 담긴 컨펌 요청 이메일을 보냄.
    """
    return None


def country_params(country: str) -> dict:
    """[교체 지점 아님] 국가별 상수 도우미 {currency, fx, vat, tar, clr, frt}.

    지금: 샘플 파일의 고정값. 나중에 환율 API·관세율 표로 바꿀 수 있지만, 위 다섯 교체 지점에는 넣지 않는 상수 도우미.
    """
    return dict(SAMPLE["countries"][country])
