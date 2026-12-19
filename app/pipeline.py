"""배치(수집→자료 찾기), 제안서 기록. 판정은 사람이 수작업으로 합니다. 데모라 메모리에만 저장합니다."""
from __future__ import annotations

import logging
import re
import threading
from datetime import date, datetime, timezone
from html import escape as e

from pydantic import BaseModel

from . import references, sources

log = logging.getLogger(__name__)
MAX_MATERIALS = 3
STATUSES = ("초안", "컨펌 요청", "컨펌됨", "반려")
TRANSITIONS = {("초안", "컨펌 요청"), ("컨펌 요청", "컨펌됨"), ("컨펌 요청", "반려"), ("반려", "초안")}
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
NOTE = "샘플 초안입니다. 실제 제안서가 아니며 가상의 데이터입니다."


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Research(BaseModel):
    """요청 하나에 대해 에이전트가 모은 자료."""

    id: str  # = 요청 id
    request: sources.Request
    materials: list[sources.Candidate]
    proposal_id: str | None = None
    collected_at: str


class BatchRun(BaseModel):
    at: str
    collected: int
    hidden_expired: int
    with_materials: int
    no_materials: int


class Snapshot(BaseModel):
    """제안서를 만들 때의 요청·자료·참고 자료 분석. 이후 재수집·참고 자료 삭제에도 바뀌지 않음."""

    request: sources.Request
    materials: list[sources.Candidate]
    reference: references.RefAnalysis | None = None


class Proposal(BaseModel):
    id: str
    request_id: str
    title: str
    country: str
    buyer: str
    offer_price: float | None = None  # 사람이 판정 후 넣는 제안 공급가(원)
    reference_id: str | None = None
    reference_name: str | None = None
    url: str
    status: str
    created_at: str
    updated_at: str
    snapshot: Snapshot | None = None


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


def _won(v: float) -> str:
    return f"{round(v):,}원"


def _font(name: str) -> str:
    return re.sub(r"[\"';{}<>\\\n\r]", "", name).strip()


class Work:
    def __init__(self, store_fn, today_fn=date.today):
        self.store_fn = store_fn
        self.today_fn = today_fn
        self.last_run: BatchRun | None = None
        self.items: list[sources.Request] = []
        self.research: dict[str, Research] = {}
        self.proposals: dict[str, Proposal] = {}
        self.lock = threading.RLock()

    def run_batch(self) -> BatchRun:
        with self.lock:
            reqs, hidden = sources.collect(self.store_fn(), self.today_fn())
            old = self.research
            self.items = reqs
            self.research = {}
            for r in reqs:
                self.research[r.id] = Research(
                    id=r.id, request=r, materials=sources.find_candidates(r)[:MAX_MATERIALS],
                    proposal_id=old[r.id].proposal_id if r.id in old else None, collected_at=_now())
            # 제안서가 이미 있는 자료는 수집 목록에서 빠져도(예: 마감) 연결을 잃지 않게 보관
            for x in old.values():
                if x.proposal_id and x.id not in self.research:
                    self.research[x.id] = x
            n = sum(1 for r in reqs if self.research[r.id].materials)
            self.last_run = BatchRun(at=_now(), collected=len(reqs), hidden_expired=hidden,
                                     with_materials=n, no_materials=len(reqs) - n)
            return self.last_run

    def ensure(self) -> None:
        with self.lock:
            if self.last_run is None:
                self.run_batch()

    def collected(self) -> dict:
        with self.lock:
            self.ensure()
            reqs = sorted(self.items, key=lambda r: (r.posted is not None, r.posted or date.min, r.id), reverse=True)
            return {"last_run": self.last_run.model_dump(), "hidden_expired": self.last_run.hidden_expired,
                    "items": [self.research[r.id].model_dump(mode="json") for r in reqs]}

    # 주의: make_proposal_doc·send_confirm_mail 은 전역 락을 잡은 채 불립니다. 실제 Drive·메일 호출로 바꿀 때 느리면 모든 요청이 기다립니다.
    def create_proposal(self, request_id: str, offer_price: float | None = None, reference_id: str | None = None) -> Proposal:
        with self.lock:
            self.ensure()
            x = self.research.get(request_id)
            if x is None:
                raise NotFound("요청을 찾을 수 없습니다")
            if x.proposal_id:
                return self.proposals[x.proposal_id]
            ref = None
            if reference_id is not None:
                ref = references.store().get(reference_id)
                if ref is None:
                    raise NotFound("참고 자료를 찾을 수 없습니다")
            now = _now()
            p = Proposal(id=f"P{len(self.proposals) + 1:03d}", request_id=x.id, title=x.request.title,
                         country=x.request.country, buyer=x.request.buyer, offer_price=offer_price,
                         reference_id=ref.id if ref else None, reference_name=ref.name if ref else None,
                         url="", status="초안", created_at=now, updated_at=now,
                         snapshot=Snapshot(request=x.request.model_copy(deep=True),
                                           materials=[c.model_copy(deep=True) for c in x.materials],
                                           reference=ref.analysis.model_copy(deep=True) if ref else None))
            p.url = sources.make_proposal_doc(p, x, ref)
            self.proposals[p.id] = p
            x.proposal_id = p.id
            return p

    def list_proposals(self) -> list[Proposal]:
        with self.lock:
            return sorted(self.proposals.values(), key=lambda p: p.id, reverse=True)

    def set_status(self, pid: str, status: str) -> Proposal:
        with self.lock:
            p = self.proposals.get(pid)
            if p is None:
                raise NotFound("제안서를 찾을 수 없습니다")
            if (p.status, status) not in TRANSITIONS:
                raise Conflict(f"'{p.status}'에서 '{status}'(으)로 바꿀 수 없습니다")
            if status == "컨펌 요청":
                sources.send_confirm_mail(p)
            p.status = status
            p.updated_at = _now()
            return p

    def preview(self, pid: str) -> str | None:
        """미리보기 HTML. 스냅샷만 씀. 참고 자료 분석이 있으면 슬라이드 제목 순서를 목차로, 첫 색·글꼴을 스타일로."""
        with self.lock:
            p = self.proposals.get(pid)
            if p is None:
                return None
            s = p.snapshot
            req = s.request if s else None
            mats = s.materials if s else []
            ref = s.reference if s else None

            def table(rows):
                return "<table>" + "".join(f"<tr><th>{e(k)}</th><td>{e(str(v))}</td></tr>" for k, v in rows) + "</table>"

            price = _won(p.offer_price) if p.offer_price is not None else "미정(사람이 판정 후 입력)"
            overview = table([("바이어", p.buyer), ("국가", p.country), ("수량", req.quantity if req else ""),
                              ("제안 공급가", price), ("상태", p.status)])
            if mats:
                head = "".join(f"<th>{e(h)}</th>" for h in ("상품", "사이트", "현지 소매가", "매입처", "매입가", "규제 메모"))
                body = "".join(
                    "<tr>" + "".join(f"<td>{e(str(v))}</td>" for v in (
                        c.product, c.site, f"{c.retail_price:,g} {c.currency}", c.supplier, _won(c.buy_price), c.flag or "-")) + "</tr>"
                    for c in mats)
                materials = f'<table class="grid"><tr>{head}</tr>{body}</table>'
            else:
                materials = "<p>모은 자료가 없습니다.</p>"
            flags = [c.flag for c in mats if c.flag]
            memo = "<ul>" + "".join(f"<li>{e(f)}</li>" for f in flags) + "</ul>" if flags else "<p>규제 메모 없음</p>"
            fillers = {"overview": overview, "materials": materials, "memo": memo,
                       "price": table([("제안 공급가", price), ("수량", req.quantity if req else "")])}
            ph = '<p class="ph">이 부분은 실제 제안서를 만들 때 채워집니다.</p>'
            if ref and ref.slides:
                titles = list(ref.slides)
                used: set[str] = set()
                bodies = []
                for t in titles:  # 슬라이드 제목의 낱말로 어떤 자료를 넣을지 고름. 맞는 게 없으면 자리표시
                    k = _section_kind(t)
                    bodies.append(fillers[k] if k and k not in used else ph)
                    if k:
                        used.add(k)
                intro = overview if "overview" not in used else ""
                rest = [fillers[k] for k in ("materials", "memo") if k not in used]
                if rest:  # 맞는 슬라이드가 없어도 모은 자료는 빠뜨리지 않음
                    titles.append("부록 · 모은 자료")
                    bodies.append("".join(rest))
            else:
                titles, bodies, intro = ["제안 개요", "자료", "규제 메모"], [overview, materials, memo], ""
            toc = "".join(f'<li><a href="#s{i + 1}">{e(t)}</a></li>' for i, t in enumerate(titles))
            secs = "".join(f'<section id="s{i + 1}"><h2>{e(t)}</h2>{b}</section>' for i, (t, b) in enumerate(zip(titles, bodies)))
            accent = ref.colors[0] if ref and ref.colors and COLOR_RE.match(ref.colors[0]) else "#ff4a1c"
            font = _font(ref.fonts[0]) if ref and ref.fonts else ""
            family = f'"{font}",sans-serif' if font else "sans-serif"
            src = f'<p class="src">참고 자료: {e(p.reference_name)}</p>' if p.reference_name else ""
            return (f'<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                    f"<title>{e(p.title)} 제안서</title>"
                    f"<style>body{{font-family:{family};max-width:720px;margin:2rem auto;padding:0 1rem}}"
                    f"h1,h2{{color:{accent}}}h2{{border-bottom:2px solid {accent};padding-bottom:.2rem}}"
                    "th{text-align:left;padding:.4rem 1rem .4rem 0}.grid{border-collapse:collapse}.grid td,.grid th{border:1px solid #ddd;padding:.3rem .5rem}"
                    ".note{background:#fff4e5;padding:.6rem;border-radius:6px}.ph,.src{color:#888}</style>"
                    f"<p class=note>{NOTE}</p><h1>{e(p.title)}</h1><p>제안서 {e(p.id)}</p>{src}"
                    f"{intro}<nav><h2>목차</h2><ol>{toc}</ol></nav>{secs}</html>")


_KINDS = (  # 위에서부터 먼저 맞는 것. "제품 가격"은 가격으로
    ("price", ("price", "pricing", "term", "quote", "offer", "가격", "단가", "조건", "견적", "공급가")),
    ("materials", ("market", "product", "lineup", "item", "시장", "제품", "상품", "라인업", "자료")),
    ("memo", ("regulat", "certif", "compliance", "규제", "인증", "허가")),
    ("overview", ("overview", "summary", "proposal", "개요", "요약", "제안")),
)


def _section_kind(title: str) -> str | None:
    t = title.lower()
    for kind, words in _KINDS:
        if any(w in t for w in words):
            return kind
    return None


_work: Work | None = None


def work() -> Work:
    global _work
    if _work is None:
        from . import main
        _work = Work(main.store)
    return _work
