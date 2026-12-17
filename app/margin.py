"""역산식 마진 판정 (예시 계산식).

고객이 실제 계산식과 판정 기준을 주면 이 파일의 evaluate()만 바꾸면 됩니다.
화면과 API는 evaluate()가 돌려주는 필드 이름만 사용합니다.
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Settings(BaseModel):
    r: float = Field(0.35, description="소매 마진율")
    f: float = Field(0.12, description="플랫폼 수수료율")
    b: float = Field(0.25, description="바이어 마진율")
    target: float = Field(20, description="목표 마진 (%)")
    dom: float = Field(200, description="국내 물류·수출통관 (원/개)")


class Offer(BaseModel):
    id: str
    p: float  # 현지 소매가 (현지 통화, 세금 포함)
    fx: float  # 환율 (원/현지 통화 1단위)
    vat: float = 0  # 부가세·소비세 (%)
    tar: float = 0  # 관세 (%)
    clr: float = 0  # 개당 통관·내륙비 (원)
    frt: float = 0  # 개당 국제운임·보험 (원)
    buy: float  # 국내 매입가 (원)
    loss: float = 0  # 운송 중 손실률 (%), 청과물용
    cur: str = ""
    r: float | None = None  # 품목별 소매 마진율 (없으면 공통값)
    f: float | None = None
    b: float | None = None


class Step(BaseModel):
    label: str
    value: float
    note: str


class Result(BaseModel):
    id: str
    retail_krw: float
    fob_cap: float
    cost: float
    margin: float
    margin_pct: float
    offer_price: float
    passed: bool
    steps: list[Step]


def _won(n: float) -> str:
    return f"{round(n):,}원"


def evaluate(o: Offer, s: Settings) -> Result:
    r = s.r if o.r is None else o.r
    f = s.f if o.f is None else o.f
    b = s.b if o.b is None else o.b

    retail = o.p * o.fx
    ex_vat = retail / (1 + o.vat / 100)
    seller_cost = ex_vat * (1 - r - f)
    landed = seller_cost * (1 - b)
    cif = (landed - o.clr) / (1 + o.tar / 100)
    fob = cif - o.frt

    loss = min(max(o.loss, 0), 99) / 100
    cost = o.buy / (1 - loss) + s.dom
    margin = fob - cost
    pct = margin / fob * 100 if fob > 0 else -100.0

    # 제안 공급가: 목표 마진을 맞추는 최저가와 FOB 상한의 중간값
    floor = cost / (1 - s.target / 100) if s.target < 100 else cost
    offer = max(floor, (floor + fob) / 2)

    steps = [
        Step(label="현지 소매가", value=retail, note=f"{o.cur} {o.p:g} × {o.fx:g}원"),
        Step(label="부가세 제거", value=ex_vat, note=f"{o.vat:g}%"),
        Step(label="소매마진·수수료", value=seller_cost, note=f"{round((r + f) * 100)}%"),
        Step(label="바이어 마진", value=landed, note=f"{round(b * 100)}% 제거 = 도착원가"),
        Step(label="통관비·관세", value=cif, note=f"개당 {o.clr:g}원, 관세 {o.tar:g}%"),
        Step(label="FOB 상한", value=fob, note=f"운임 개당 {o.frt:g}원 제거"),
        Step(
            label="고객 마진",
            value=margin,
            note=f"실질 매입 {_won(cost - s.dom)}" + (f" (손실 {o.loss:g}%)" if o.loss else "") + " + 국내물류",
        ),
    ]
    return Result(
        id=o.id,
        retail_krw=retail,
        fob_cap=fob,
        cost=cost,
        margin=margin,
        margin_pct=pct,
        offer_price=offer,
        passed=pct >= s.target,
        steps=steps,
    )


class Constants(BaseModel):
    """PUT /api/constants 입력용: NaN·무한대·범위 밖 값은 422. (Settings 기본값은 그대로 evaluate 에서 씀)"""

    model_config = ConfigDict(allow_inf_nan=False)
    r: float = Field(0.35, ge=0, le=0.95)
    f: float = Field(0.12, ge=0, le=0.95)
    b: float = Field(0.25, ge=0, le=0.95)
    target: float = Field(20, ge=0, le=99)
    dom: float = Field(200, ge=0, le=1_000_000)
