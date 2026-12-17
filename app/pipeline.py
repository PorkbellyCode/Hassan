"""배치(수집→짝찾기→판정), 판정·제안서 기록. 데모라 메모리에만 저장합니다."""
from __future__ import annotations

import logging
import threading
from datetime import date, datetime, timezone

from pydantic import BaseModel

from . import sources
from .margin import Offer, Result, Settings, evaluate

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
STATUSES = ("초안", "컨펌 요청", "컨펌됨", "반려")
TRANSITIONS = {("초안", "컨펌 요청"), ("컨펌 요청", "컨펌됨"), ("컨펌 요청", "반려"), ("반려", "초안")}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Attempt(BaseModel):
    candidate: sources.Candidate
    result: Result


class Judgment(BaseModel):
    id: str
    request: sources.Request
    verdict: str  # 통과 | 미달 | 짝 없음
    attempts: list[Attempt]
    chosen: int | None
    proposal_id: str | None = None
    judged_at: str


class BatchRun(BaseModel):
    at: str
    collected: int
    hidden_expired: int
    judged: int
    passed: int
    failed: int
    no_match: int


class Proposal(BaseModel):
    id: str
    judgment_id: str
    title: str
    country: str
    buyer: str
    offer_price: float
    url: str
    status: str
    created_at: str
    updated_at: str
    snapshot: Attempt | None = None  # 만들 때 고른 후보·판정 결과. 이후 재판정에도 바뀌지 않음


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


def judge(req: sources.Request, settings: Settings) -> tuple[str, list[Attempt], int | None]:
    """후보를 순서대로 최대 3개 시도. 처음 통과한 후보에서 멈춤."""
    cands = sources.find_candidates(req)[:MAX_ATTEMPTS]
    if not cands:
        return "짝 없음", [], None
    p = sources.country_params(req.country)
    attempts: list[Attempt] = []
    for i, c in enumerate(cands):
        offer = Offer(id=req.id, p=c.retail_price, fx=p["fx"], vat=p["vat"], tar=p["tar"], clr=p["clr"], frt=p["frt"],
                      buy=c.buy_price, cur=c.currency)
        attempts.append(Attempt(candidate=c, result=evaluate(offer, settings)))
        if attempts[-1].result.passed:
            return "통과", attempts, i
    return "미달", attempts, len(attempts) - 1


class Work:
    def __init__(self, store_fn, today_fn=date.today):
        self.store_fn = store_fn
        self.today_fn = today_fn
        self.constants = Settings()
        self.last_run: BatchRun | None = None
        self.items: list[sources.Request] = []
        self.judgments: dict[str, Judgment] = {}
        self.proposals: dict[str, Proposal] = {}
        self.lock = threading.RLock()

    def run_batch(self) -> BatchRun:
        with self.lock:
            reqs, hidden = sources.collect(self.store_fn(), self.today_fn())
            old = self.judgments
            self.items = reqs
            self.judgments = {}
            for r in reqs:
                verdict, attempts, chosen = judge(r, self.constants)
                self.judgments[r.id] = Judgment(
                    id=r.id, request=r, verdict=verdict, attempts=attempts, chosen=chosen,
                    proposal_id=old[r.id].proposal_id if r.id in old else None, judged_at=_now())
            # 제안서가 이미 있는 판정은 수집 목록에서 빠져도(예: 마감) 연결을 잃지 않게 보관
            for j in old.values():
                if j.proposal_id and j.id not in self.judgments:
                    self.judgments[j.id] = j
            vs = [self.judgments[r.id].verdict for r in reqs]
            self.last_run = BatchRun(at=_now(), collected=len(reqs), hidden_expired=hidden, judged=len(reqs),
                                     passed=vs.count("통과"), failed=vs.count("미달"), no_match=vs.count("짝 없음"))
            return self.last_run

    def ensure(self) -> None:
        with self.lock:
            if self.last_run is None:
                self.run_batch()

    def collected(self) -> dict:
        with self.lock:
            self.ensure()
            reqs = sorted(self.items, key=lambda r: (r.posted is not None, r.posted or date.min, r.id), reverse=True)
            items = [{**r.model_dump(mode="json"), "verdict": self.judgments[r.id].verdict} for r in reqs]
            return {"last_run": self.last_run.model_dump(), "hidden_expired": self.last_run.hidden_expired, "items": items}

    def judgments_view(self) -> dict:
        with self.lock:
            self.ensure()
            order = {"통과": 0, "미달": 1, "짝 없음": 2}

            def key(j: Judgment):
                pct = j.attempts[j.chosen].result.margin_pct if j.chosen is not None else 0
                return (order[j.verdict], -pct, j.id)

            live = {r.id for r in self.items}
            js = sorted((j for j in self.judgments.values() if j.id in live), key=key)
            return {"last_run": self.last_run.model_dump(), "constants": self.constants.model_dump(),
                    "items": [j.model_dump(mode="json") for j in js]}

    def set_constants(self, c: Settings) -> dict:
        with self.lock:
            self.constants = c
            self.run_batch()
            return {"constants": c.model_dump(), "last_run": self.last_run.model_dump()}

    # 주의: make_proposal_doc·send_confirm_mail 은 전역 락을 잡은 채 불립니다. 실제 Drive·메일 호출로 바꿀 때 느리면 모든 요청이 기다립니다.
    def create_proposal(self, judgment_id: str) -> Proposal:
        with self.lock:
            self.ensure()
            j = self.judgments.get(judgment_id)
            if j is None:
                raise NotFound("판정을 찾을 수 없습니다")
            if j.proposal_id:
                return self.proposals[j.proposal_id]
            if j.verdict != "통과":
                raise Conflict("통과한 판정만 제안서를 만들 수 있습니다")
            now = _now()
            p = Proposal(id=f"P{len(self.proposals) + 1:03d}", judgment_id=j.id, title=j.request.title,
                         country=j.request.country, buyer=j.request.buyer,
                         offer_price=j.attempts[j.chosen].result.offer_price, url="", status="초안",
                         created_at=now, updated_at=now, snapshot=j.attempts[j.chosen].model_copy(deep=True))
            p.url = sources.make_proposal_doc(p, j)
            self.proposals[p.id] = p
            j.proposal_id = p.id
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
        from html import escape as e
        with self.lock:
            p = self.proposals.get(pid)
            if p is None:
                return None
            a = p.snapshot
            rows = [("바이어", p.buyer), ("국가", p.country), ("제안 공급가", f"{round(p.offer_price):,}원"), ("상태", p.status)]
            if a:
                rows += [("상품", a.candidate.product), ("국내 매입처", a.candidate.supplier),
                         ("국내 매입가", f"{round(a.candidate.buy_price):,}원"), ("예상 마진", f"{a.result.margin_pct:.1f}%")]
                if a.candidate.flag:
                    rows.append(("규제 메모", a.candidate.flag))
            body = "".join(f"<tr><th>{e(k)}</th><td>{e(str(v))}</td></tr>" for k, v in rows)
            return (f'<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                    f"<title>{e(p.title)} 제안서</title>"
                    "<style>body{font-family:sans-serif;max-width:560px;margin:2rem auto;padding:0 1rem}th{text-align:left;padding:.4rem 1rem .4rem 0}"
                    ".note{background:#fff4e5;padding:.6rem;border-radius:6px}</style>"
                    f"<p class=note>샘플 초안입니다. 실제 제안서가 아니며 가상의 데이터입니다.</p><h1>{e(p.title)}</h1>"
                    f"<p>제안서 {e(p.id)}</p><table>{body}</table></html>")


_work: Work | None = None


def work() -> Work:
    global _work
    if _work is None:
        from . import main
        _work = Work(main.store)
    return _work
