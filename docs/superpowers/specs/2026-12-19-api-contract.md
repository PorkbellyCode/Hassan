# 두 단계 데이터 모델·API 계약 (2026-12-19, 2026-12-17 계약을 대체)

날짜 `YYYY-MM-DD`, 시각 ISO 8601(UTC), 금액 원(숫자).

## 모델
- `Request` 바이어 요청 (변경 없음): `{id, source, title, country, category, buyer, quantity, posted, due, url, sample}`
- `Material` 에이전트가 모은 자료 한 건 (기존 Candidate 그대로): `{product, site, currency, retail_price, supplier, buy_price, flag}`
- `Research`: `{id (= request id), request: Request, materials: Material[] (최대 3), proposal_id: str|null, collected_at}`
- `BatchRun`: `{at, collected, hidden_expired, with_materials, no_materials}`
- `RefAnalysis`: `{slides: string[] (슬라이드 제목 순서), colors: string[] ("#RRGGBB", 최대 8), fonts: string[] (최대 4)}`
- `Reference` 참고 자료: `{id: "R001"…, name (원래 파일명), kind: "pptx"|"pdf"|"docx"|"image", size (바이트), uploaded_at, analysis: RefAnalysis}` (pptx 아니면 slides/colors/fonts 모두 [])
- `Proposal`: `{id: "P001"…, request_id, title, country, buyer, offer_price: number|null, reference_id: str|null, reference_name: str|null, url, status, created_at, updated_at}`
  - 상태·전환은 기존과 같음: 초안→컨펌 요청(메일 교체 지점), 컨펌 요청→컨펌됨|반려, 반려→초안. 나머지 409.

## API
| 메서드·경로 | 응답 |
| --- | --- |
| `GET /api/collected` | `{last_run: BatchRun, hidden_expired, items: Research[]}` 게시일 최신순(게시일 없는 건 뒤). 배치 안 돌았으면 먼저 돌림 |
| `POST /api/batch/run` | `BatchRun` |
| `POST /api/proposals` 본문 `{request_id, offer_price?: number\|null (>0), reference_id?: str\|null}` | `Proposal`. 요청이 이미 제안서 있으면 같은 것. 요청 없음 404, 참고 자료 없음 404, offer_price ≤0·NaN 422 |
| `GET /api/proposals` | `{items: Proposal[]}` 최신순 |
| `POST /api/proposals/{id}/status` 본문 `{status}` | `Proposal` (기존과 같음) |
| `GET /proposals/{id}` | 미리보기 HTML. 참고 자료 분석이 있으면 slides를 섹션 목차로, colors[0]·fonts[0]을 스타일로. 값은 모두 이스케이프, 색은 `#RRGGBB`만 허용 |
| `GET /api/references` | `{items: Reference[]}` 최신순 |
| `POST /api/references` multipart 필드 `file` | `Reference`. 20MB 초과 413, 허용 안 된 확장자 415 |
| `DELETE /api/references/{id}` | `{ok: true}`, 없음 404. 이미 만든 제안서의 스냅샷은 그대로 |
| `GET /api/references/{id}/file` | 원본 파일 다운로드(Content-Disposition attachment) |
| `GET /`, `/proposals`, `/buykorea` | React index.html. `/judgments`는 `/`로 307 |

삭제: `GET /api/judgments`, `PUT /api/constants`.

## 교체 지점 (`app/sources.py`)
`collect`, `find_candidates`(→ 이름은 그대로, 자료 찾기), `find_supplier`, `make_proposal_doc(proposal, research, reference)`, `send_confirm_mail`.
`make_proposal_doc` 실제 구현: 참고 PPT를 템플릿으로 python-pptx 등으로 같은 구성·디자인의 제안서를 만들어 드라이브에 올림.
