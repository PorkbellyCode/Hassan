# 세 화면 데이터 모델·API 계약 (서버와 화면이 같이 따름)

날짜는 `YYYY-MM-DD`, 시각은 ISO 8601(UTC). 금액은 원(숫자). `Result`는 기존 `app/margin.py`의 Result(id, retail_krw, fob_cap, cost, margin, margin_pct, offer_price, passed, steps[{label,value,note}]).

## 모델
- `Request` 바이어 요청: `{id, source: "buyKOREA"|"tradeKorea", title, country: "미국"|"일본"|"베트남", category: "뷰티", buyer, quantity, posted: date|null, due: date|null, url, sample: bool}`
  - 샘플 id `s01`…, 실제 buyKOREA 저장분 id `bk:<sn>`.
- `Candidate` 짝(현지 소매가 + 국내 매입가): `{product, site, currency, retail_price, supplier, buy_price, flag}` (flag = 규제 메모, 없으면 "")
- `Attempt`: `{candidate: Candidate, result: Result}`
- `Judgment`: `{id (= request id), request: Request, verdict: "통과"|"미달"|"짝 없음", attempts: Attempt[], chosen: int|null, proposal_id: str|null, judged_at}`
  - 후보를 순서대로 최대 3개 시도. 처음 통과한 후보에서 멈춤 → `통과`, `chosen` = 그 index. 다 미달 → `미달`, `chosen` = 마지막 index. 후보 없음 → `짝 없음`, attempts [], chosen null.
- `BatchRun`: `{at, collected, hidden_expired, judged, passed, failed, no_match}`
- `Constants` (판정 상수, 기존 Settings): `{r, f, b, target, dom}`
- `Proposal`: `{id: "P001"…, judgment_id, title, country, buyer, offer_price, url, status: "초안"|"컨펌 요청"|"컨펌됨"|"반려", created_at, updated_at}`
  - 허용 전환: 초안→컨펌 요청(컨펌 메일 교체 지점 호출), 컨펌 요청→컨펌됨, 컨펌 요청→반려, 반려→초안. 나머지는 409.

## API
| 메서드·경로 | 응답 |
| --- | --- |
| `GET /api/collected` | `{last_run: BatchRun\|null, hidden_expired: int, items: (Request & {verdict: verdict\|null})[]}` 게시일 최신순. 배치가 한 번도 안 돌았으면 먼저 돌림 |
| `POST /api/batch/run` (본문 없음 또는 `{}`) | `BatchRun` |
| `GET /api/judgments` | `{last_run, constants: Constants, items: Judgment[]}` 통과(마진 높은 순) → 미달 → 짝 없음. 배치 안 돌았으면 먼저 돌림 |
| `PUT /api/constants` 본문 `Constants` | `{constants, last_run}` 다시 판정함 |
| `POST /api/proposals` 본문 `{judgment_id}` | `Proposal`. 이미 있으면 같은 것. 판정 없음 404, 통과 아님 409 (`{detail}`) |
| `GET /api/proposals` | `{items: Proposal[]}` 최신순 |
| `POST /api/proposals/{id}/status` 본문 `{status}` | `Proposal`. 없음 404, 허용 안 된 전환 409, 모르는 상태 422 |
| `GET /proposals/{id}` | 제안서 미리보기 HTML (값 이스케이프) |
| `GET /`, `/judgments`, `/proposals`, `/buykorea` | React index.html |

## 교체 지점 (`app/sources.py`)
`collect(store, today) -> (list[Request], hidden_expired: int)`, `find_candidates(req) -> list[Candidate]`, `make_proposal_doc(proposal, judgment) -> str (url)`, `send_confirm_mail(proposal) -> None`, 그리고 국가 상수 `country_params(country) -> {currency, fx, vat, tar, clr, frt}`.
(매입가 찾기는 Candidate 안에 같이 들어오는 구조. 실제로 나눌 때는 find_candidates 안에서 find_supplier를 부르도록.)
