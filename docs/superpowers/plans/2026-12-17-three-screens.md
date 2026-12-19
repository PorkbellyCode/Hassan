> 2026-12-19 두 단계 구성(docs/superpowers/specs/2026-12-19-*)으로 대체됨. 기록용.

# 수집 · 판정 · 제안서 세 화면 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 샘플 데이터로 매일 배치(수집→짝찾기→매입가→판정, 재탐색 2회) → 제안서 생성 → 컨펌 흐름을 세 화면으로 시연한다.

**Architecture:** FastAPI에 `app/sources.py`(교체 지점 5개), `app/pipeline.py`(배치·판정·제안서 기록, 메모리), API 라우트를 추가한다. React에 화면 세 개(`Collect`, `Judgments`, `Proposals`)를 두고 기존 6단계 `Demo`는 지운다.

**Tech Stack:** FastAPI, pydantic, pytest / React 19 + Vite + TypeScript

**Spec:** `docs/superpowers/specs/2026-12-17-three-screens-design.md`

## Global Constraints
- 타겟 국가: 미국·일본·베트남. 품목: 뷰티·미용만. 그 외 국가·카테고리는 수집 목록에서 뺀다.
- 재탐색 상한: 후보 최대 3개(처음 1 + 재탐색 2).
- 제안서 상태: `초안` → `컨펌 요청` → `컨펌됨` | `반려`.
- 기존 `/api/offers`, `/api/evaluate`, `/api/inquiries`, `/api/bookmarklet`, `/healthz`와 테스트 유지.
- 화면: 숫자 3개 이하, 카드 목록, 세부는 눌러서. 모바일 기준.

## Review Focus
- 마감이 지난 요청: 수집 목록에서 숨기고 개수만 보여 줌, 배치 판정 대상에서도 제외 → Task 1 테스트.
- 미국·일본·베트남이 아닌 buyKOREA 저장 글 / 미용 아닌 글: 목록에 안 나옴 → Task 1 테스트.
- 제안서 버튼 두 번 누름: 제안서 하나만 생김 → Task 2 테스트.
- 배치 재실행: 이미 만든 제안서와 판정 연결 유지 → Task 2 테스트.
- 허용 안 된 상태 전환(초안 → 컨펌됨): 409 → Task 2 테스트.

---

### Task 1: 샘플 데이터와 교체 지점 (`app/data/sample-batch.json`, `app/sources.py`)

**Interfaces — Produces:**
- `sources.Request`(id, source, title, country, category, buyer, quantity, posted: date|None, due: date|None, url, sample: bool)
- `sources.Candidate`(product, site, currency, retail_price, supplier, buy_price, flag)
- `collect(store, today) -> tuple[list[Request], int]` (살아 있는 요청, 마감 지나 숨긴 수)
- `find_candidates(req) -> list[Candidate]` (현지 소매가 짝 + 국내 매입가, 최대 3; 샘플 아니면 [])
- `make_proposal_doc(pid, judgment) -> str` (링크), `send_confirm_mail(proposal) -> None`
- `country_params(country) -> dict` (fx, vat, tar, clr, frt)

- [ ] 테스트 `test_collect_filters_country_category_and_expired`: buyKOREA 저장소에 나이지리아 글·미용 아닌 글을 넣어도 목록에 없음, 마감 지난 샘플은 숨김 수로만 셈.
- [ ] 구현, 통과, 커밋.

### Task 2: 배치·판정·제안서 (`app/pipeline.py`, `app/main.py`)

**Interfaces — Produces (API):** `GET /api/collected`, `POST /api/batch/run`, `GET /api/judgments`, `PUT /api/constants`, `POST /api/proposals`, `GET /api/proposals`, `POST /api/proposals/{id}/status`, `GET /proposals/{id}`(문서 미리보기), 화면 경로 `/judgments`, `/proposals`.

- [ ] 테스트: 첫 조회에 배치 자동 실행, 후보 재탐색(1번째 미달 → 2번째 통과 시 attempts 2), 3개 다 미달이면 `미달`·attempts 3, 짝 없음, 제안서 중복 방지, 상태 전환 규칙, 배치 재실행 후 연결 유지, 상수 바꾸면 재판정.
- [ ] 구현, 통과, 커밋.

### Task 3: 화면 세 개 (`frontend/src/pages/Collect.tsx`, `Judgments.tsx`, `Proposals.tsx`, `App.tsx`, `api.ts`, `styles.css`)

- [ ] `npm run build` 통과, Playwright(iPhone 13)로 지금 실행 → 판정 → 제안서 만들기 → 컨펌 요청 → 컨펌됨 흐름과 콘솔 오류 없음 확인.
- [ ] README 구조 표 갱신, 커밋, PR.
