"""수집 → 짝찾기·판정 → 제안서 흐름.

- 수집(매일 배치): tradeKorea 예시 오퍼 + buyKOREA 인콰이어리 저장소(Neon/메모리).
- 짝찾기·판정(매일 배치, 수집된 전체 대상): 화면의 '지금 실행' 버튼으로도 돌릴 수 있습니다.
  실제 짝찾기(현지 소매가 찾기)는 아직 없어서
  find_match()가 예시 데이터에 있는 가정 소매가만 돌려줍니다. 실제 로직은 이 함수만 바꾸면 됩니다.
- 제안서(사용자가 행마다 생성): generate_proposal()이 앱 안의 미리보기 링크를 만듭니다. 나중에 구글 드라이브 문서를
  만들고 그 링크를 돌려주도록 이 함수만 바꾸면 됩니다.

판정·제안서 기록은 지금은 메모리에만 있습니다(서버가 재시작하면 사라짐).
"""
from __future__ import annotations

import threading
from datetime import date, datetime, timezone
from typing import Callable, Literal

from pydantic import BaseModel

from . import inquiries as inq
from .margin import Offer, Result, Settings, evaluate

Source = Literal["tradeKorea", "buyKOREA"]
Verdict = Literal["통과", "미달", "짝 없음"]
ProposalStatus = Literal["대기", "메일 발송", "컨펌"]
PROPOSAL_STATUSES: tuple[ProposalStatus, ...] = ("대기", "메일 발송", "컨펌")


class Collected(BaseModel):
    """수집된 바이어 요청 한 건 (출처와 상관없이 같은 모양)."""

    id: str  # "ex:<예시 id>" 또는 "bk:<buyKOREA SN>"
    source: Source
    title: str
    country: str
    category: str
    buyer: str = ""
    quantity: str = ""
    due: str = ""
    posted: date | None = None
    url: str = ""
    example: bool = False  # 시연용 예시 데이터인지


class Match(BaseModel):
    """짝찾기 결과: 현지 소매가 샘플."""

    retail_price: float
    currency: str
    note: str  # 어디서 무엇을 비교했는지


class Judgment(BaseModel):
    id: str
    item: Collected
    verdict: Verdict
    match: Match | None = None
    result: Result | None = None
    flag: str = ""  # 규제 확인 메모
    judged_at: datetime
    proposal_id: str | None = None


class Proposal(BaseModel):
    id: str
    judgment_id: str
    title: str
    country: str
    buyer: str
    offer_price: float
    url: str
    status: ProposalStatus = "대기"
    created_at: datetime


# ------------------------------------------------------------------ 수집

def collected(examples: dict, store: inq.Store) -> list[Collected]:
    cats = examples["categories"]
    out = [
        Collected(
            id=f"ex:{o['id']}",
            source="tradeKorea",
            title=o["item"],
            country=o["cty"],
            category=cats.get(o["cat"], ""),
            buyer=o.get("buyer", ""),
            quantity=o.get("qty", ""),
            due=o.get("due", ""),
            example=True,
        )
        for o in examples["offers"]
    ]
    for i in store.all():
        out.append(
            Collected(
                id=f"bk:{i.sn}",
                source="buyKOREA",
                title=i.title,
                country=i.country,
                category="화장품" if i.is_beauty else "기타",
                buyer=i.company or "",
                quantity=i.quantity or "",
                due=i.end.strftime("%m.%d") if i.end else "",
                posted=i.start,
                url=i.url,
            )
        )
    return out


# ------------------------------------------------------------------ 짝찾기 (교체 지점)

def find_match(item: Collected, examples: dict) -> tuple[Match, Offer, str] | None:
    """현지 소매가 짝을 찾습니다. 지금은 예시 오퍼에 들어 있는 가정 소매가만 씁니다.

    돌려주는 값: (짝, 판정에 쓸 Offer, 규제 메모). 짝을 못 찾으면 None.
    """
    if not item.id.startswith("ex:"):
        return None
    o = next((x for x in examples["offers"] if x["id"] == item.id[3:]), None)
    if o is None:
        return None
    m = Match(retail_price=o["p"], currency=o["cur"], note=f"{o['cmp']} (가정값)")
    return m, Offer(**o), o.get("flag", "")


# ------------------------------------------------------------------ 제안서 (교체 지점)

def generate_proposal(pid: str, j: Judgment) -> str:
    """제안서를 만들고 링크를 돌려줍니다. 지금은 앱 안의 미리보기 주소입니다."""
    return f"/proposals/{pid}"


# ------------------------------------------------------------------ 작업 기록

class BatchRun(BaseModel):
    at: datetime
    collected: int
    judged: int
    passed: int
    no_match: int


class Work:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.last_run: BatchRun | None = None
        self.judgments: dict[str, Judgment] = {}
        self.proposals: dict[str, Proposal] = {}
        self._seq = 0
        self._lock = threading.Lock()

    def judge(self, items: list[Collected], examples: dict, matcher: Callable = find_match) -> list[Judgment]:
        now = datetime.now(timezone.utc)
        out = []
        for it in items:
            found = matcher(it, examples)
            old = self.judgments.get(it.id)
            if found is None:
                j = Judgment(id=it.id, item=it, verdict="짝 없음", judged_at=now)
            else:
                m, offer, flag = found
                r = evaluate(offer, self.settings)
                j = Judgment(id=it.id, item=it, verdict="통과" if r.passed else "미달", match=m, result=r, flag=flag, judged_at=now)
            if old:
                j.proposal_id = old.proposal_id
            self.judgments[it.id] = j
            out.append(j)
        return out

    def run_batch(self, items: list[Collected], examples: dict, matcher: Callable = find_match) -> BatchRun:
        """매일 배치와 같은 일: 수집된 전체를 짝찾기·판정합니다. 이미 만든 제안서 연결은 유지합니다."""
        with self._lock:
            js = self.judge(items, examples, matcher)
            ids = {i.id for i in items}
            for k in [k for k in self.judgments if k not in ids and not self.judgments[k].proposal_id]:
                del self.judgments[k]  # 더 이상 수집되지 않는 글 정리 (제안서가 있는 건 남김)
            self.last_run = BatchRun(
                at=datetime.now(timezone.utc),
                collected=len(items),
                judged=len(js),
                passed=sum(j.verdict == "통과" for j in js),
                no_match=sum(j.verdict == "짝 없음" for j in js),
            )
            return self.last_run

    def propose(self, jid: str) -> Proposal:
        with self._lock:
            j = self.judgments.get(jid)
            if j is None:
                raise KeyError("판정 결과가 없습니다")
            if j.verdict != "통과" or j.result is None:
                raise ValueError("목표 마진을 통과한 건만 제안서를 만들 수 있습니다")
            if j.proposal_id and j.proposal_id in self.proposals:
                return self.proposals[j.proposal_id]
            self._seq += 1
            pid = f"P{self._seq:03d}"
            p = Proposal(
                id=pid,
                judgment_id=jid,
                title=j.item.title,
                country=j.item.country,
                buyer=j.item.buyer,
                offer_price=j.result.offer_price,
                url=generate_proposal(pid, j),
                created_at=datetime.now(timezone.utc),
            )
            self.proposals[pid] = p
            j.proposal_id = pid
            return p


def proposal_html(p: Proposal, j: Judgment) -> str:
    """제안서 미리보기 HTML. 값은 모두 이스케이프합니다."""
    from html import escape as e

    r, m = j.result, j.match
    assert r is not None and m is not None
    rows = [
        ("바이어", f"{j.item.country} · {j.item.buyer or '-'}"),
        ("제안 품목", f"{j.item.title} (한국산)"),
        ("요청 수량", j.item.quantity or "-"),
        ("제안 공급가", f"FOB 부산 개당 {round(p.offer_price):,}원"),
        ("근거", f"현지 소매가 {m.currency} {m.retail_price:,g} 기준 ({m.note})"),
        ("납기·결제", "공급처 확인 후 기재"),
    ]
    if j.flag:
        rows.append(("인증·규제", f"{j.flag}. 발송 전 서류 준비"))
    body = "".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k, v in rows)
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>제안서 {e(p.id)} · {e(p.title)}</title>
<style>body{{margin:0;font:17px/1.6 system-ui,"Noto Sans KR",sans-serif;color:#111;background:#fff}}
main{{max-width:640px;margin:0 auto;padding:24px 16px 48px}}h1{{font-size:24px;line-height:1.3;margin:4px 0 20px}}
.m{{color:#5d5752;font-size:14px}}dl{{display:grid;grid-template-columns:7em 1fr;gap:10px 12px}}dt{{color:#5d5752}}dd{{margin:0}}
.note{{background:#f6f3f1;border-radius:12px;padding:12px 14px;font-size:14px;color:#5d5752;margin-top:24px}}</style></head>
<body><main><p class="m">제안서 {e(p.id)} · 상태: {e(p.status)}</p><h1>{e(p.title)}</h1><dl>{body}</dl>
<p class="note">봇이 쓴 예시 초안입니다. 단가·납기는 실제 공급처 견적으로 바꿔야 합니다. 나중에는 이 자리에 구글 드라이브 문서 링크가 들어갑니다.</p>
</main></body></html>"""
