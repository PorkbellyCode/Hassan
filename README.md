# 해외 소싱 봇 데모

미국·일본·베트남 바이어의 구매오퍼(RFQ)를 모으고, 요청마다 현지 소매가·국내 매입처·규제 메모 같은 자료를 붙여 보여 주는 데모입니다. 에이전트는 **자료수집**과 **제안서 작성** 두 단계만 하고, 판정(마진·규제 통과 여부)은 사람이 직접 합니다(2026-12-19 변경). 제안서는 고객이 올린 기존 제안서 PPT의 구성·테마 색·글꼴을 참고해 만듭니다. 휴대폰 화면 기준이고, 홈 화면에 추가할 수 있습니다.

> 모든 데이터는 시연용 예시입니다. 실제 수집 출처·매입처·제안서 양식은 수주 확정 뒤 고객에게 받아 교체합니다.

## 구조

| 경로 | 내용 |
| --- | --- |
| `app/margin.py` | 역산식 마진 계산(예시). 판정을 사람이 하게 되면서 화면에서는 안 쓰지만, 나중에 참고용 계산이 필요할 때를 위해 `/api/evaluate`와 함께 남겨 둠 |
| `app/sources.py` | 데이터 출처 **교체 지점 5개**: collect(수집), find_candidates(자료 찾기: 현지 소매가), find_supplier(국내 매입가), make_proposal_doc(참고 PPT를 템플릿으로 제안서 만들기 → 구글 드라이브), send_confirm_mail(대표 컨펌 메일). 지금은 샘플 데이터 |
| `app/pipeline.py` | 배치(수집→자료 찾기), 제안서(스냅샷)·상태 전환·미리보기. **메모리에만 저장** |
| `app/references.py` | 참고 자료(PPT·PDF·워드·이미지) 보관함과 PPTX 분석(슬라이드 제목 순서·테마 색·글꼴). **메모리에만 저장**, 파일당 20MB·최대 20개 |
| `app/data/offers.json` | 예시 구매오퍼 9건과 공통 가정값 |
| `app/main.py` | FastAPI 서버: API(`/api/...`, `/healthz`)와 React 빌드 결과(`app/web`) 서빙 |
| `app/inquiries.py` | buyKOREA 인콰이어리 저장: Neon(원본) + 노션(사본) |
| `app/bookmarklet.js` | buyKOREA 북마클릿 본문 (`/api/bookmarklet`이 앱 주소를 넣어 링크로 만듦) |
| `frontend/` | React(Vite) 화면. 계산·저장 로직은 없고 화면과 API 호출만 |
| `frontend/src/pages/Collect.tsx` | 화면 1 `/` 수집: 지금 실행, 요청 카드, 펼치면 모은 자료와 제안서 만들기(공급가·참고 자료 선택) |
| `frontend/src/pages/Proposals.tsx` | 화면 2 `/proposals` 참고 자료 보관함 + 제안서 목록·컨펌 상태 변경 |
| `frontend/src/pages/References.tsx` | 참고 자료 올리기·목록·삭제 (제안서 화면 안) |
| `frontend/src/pages/BuyKorea.tsx` | `/buykorea` 인콰이어리 보기·북마클릿 |

배포 이미지는 `Dockerfile` 멀티스테이지로 만듭니다: 1단계에서 Node가 React를 빌드하고, 2단계 Python 이미지가 그 결과를 `app/web`에 넣어 FastAPI 하나로 서빙합니다.

## 로컬 실행

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
(cd frontend && npm ci && npm run build)    # React 화면 빌드 → app/web
uvicorn app.main:app --reload --port 8080   # http://localhost:8080
pytest -q
```

화면을 고치면서 바로 보려면 서버를 켠 채 `cd frontend && npm run dev`(http://localhost:5173)를 쓰면 됩니다. API 요청은 8080 서버로 넘어갑니다.

## fly.io 배포

1. `fly auth login` 후 저장소 폴더에서 `fly apps create hassan-sourcing-demo` (이름이 이미 쓰이면 바꾸고 `fly.toml`의 `app`도 같이 바꿈)
2. (선택) 비밀번호 걸기: `fly secrets set DEMO_PASSWORD=원하는비밀번호` — 브라우저가 아이디·비밀번호를 물으면 아이디는 아무거나, 비밀번호만 맞으면 됩니다.
3. 배포: `fly deploy` → `https://<앱이름>.fly.dev`

자동 배포: `fly tokens create deploy -x 999999h`로 만든 토큰을 GitHub 저장소 Settings → Secrets → Actions에 `FLY_API_TOKEN`으로 넣으면, `main`에 푸시할 때마다 테스트 후 자동 배포됩니다. 토큰이 없으면 배포 단계는 건너뜁니다.

수집 결과·제안서·참고 자료는 서버 메모리에만 저장되어 재시작하면 초기화됩니다(데모용). 그래서 머신은 한 대만 둬야 합니다: 배포 후 `fly scale count 1`.

평소엔 머신이 꺼져 있다가 접속하면 켜지므로(첫 접속 몇 초 지연) 비용이 거의 들지 않습니다.

## buyKOREA 인콰이어리 수집 (`/buykorea`)

주 경로는 Claude 예약 작업 + Claude in Chrome이 목록·상세를 읽어 Neon·노션 커넥터로 저장하는 방식입니다: [docs/buykorea-scheduled-task.md](docs/buykorea-scheduled-task.md). 아래 북마클릿과 API는 백업 경로입니다.

buyKOREA 판매자센터 목록은 로그인이 필요하고 robots.txt가 `/seller/`를 막고 있어 서버 크롤러를 쓰지 않습니다. 대신 로그인된 브라우저 탭에서 사람이 국가 필터를 고른 뒤 북마클릿을 누르면, 화면에 보이는 목록만 이 앱으로 넘어옵니다.

1. `/buykorea`의 주황 버튼을 북마크바로 끌어다 놓습니다.
2. 판매자센터 → 인콰이어리 → 일반상품 → 미용 목록에서 국가(미국·베트남·일본)를 고르고 검색한 뒤 북마클릿을 누릅니다.
3. 새 탭에서 미리보기를 보고 저장합니다. 번호(SN)로 덮어쓰므로 중복되지 않습니다.

저장 필드: SN, 제목, 국가, 카테고리 코드(003으로 시작하면 미용), 게시기간, 메시지·관심·조회 수, 상세 링크, 처음/마지막 수집 시각, 그리고 (있으면) 상세 화면의 인콰이어리 번호·회사명·도시·유형·카테고리 경로·사용처·수입국가·웹사이트·수량·상세 본문(이메일·전화·담당자 이름 가림)·첨부파일 이름. 바이어 이름·이메일·연락처는 읽지도 저장하지도 않습니다. 국가 필터를 걸면 미용이 아닌 글도 섞여 나오므로 `is_beauty`로 구분합니다.

| 환경변수 (fly.io Secrets) | 내용 |
| --- | --- |
| `DATABASE_URL` | Neon 연결 문자열. 없으면 메모리에 임시 저장(재시작하면 사라짐). 테이블 `buykorea_inquiry`는 자동 생성 |
| `NOTION_TOKEN` | 노션 내부 통합(Integration) 토큰 |
| `NOTION_DATABASE_ID` | 사본을 넣을 노션 데이터베이스 ID (그 통합에 공유돼 있어야 함) |

노션 데이터베이스 열(이름과 유형이 같아야 함): 제목(제목), 국가(선택), 미용(체크박스), 게시시작(날짜), 게시종료(날짜), 조회수(숫자), 관심(숫자), 메시지(숫자), SN(숫자), 링크(URL), 수집일(날짜). 노션 저장이 실패해도 Neon 저장은 그대로 됩니다.

## 데이터 출처와 한계

- 2026-12-15 tradeKorea 공개 구매오퍼 8건을 로그인 없이 열람해 수집 가능성을 확인했습니다. 그날 대상 국가·품목 오퍼가 없어 예시 오퍼로 시연합니다.
- Amazon·Qoo10은 약관상 자동 수집이 금지돼 소매가는 가정값입니다.
- 규제 표시(NMPA, FDA OTC, 식물검역 등)는 1차 체크리스트이며 관세사·KOTRA 확인이 필요합니다.
