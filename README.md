# 해외 소싱 봇 데모

중국·일본·미국 바이어의 구매오퍼(RFQ)를 현지 소매가와 짝짓고, 소매가에서 거꾸로 계산해 공급가 상한(FOB)과 마진을 판정하는 데모입니다. 수집 → 짝짓기 → 판정 → 제안서 초안 → 대표 컨펌 → 주간 브리핑까지 한 사이클을 버튼으로 시연합니다. 휴대폰 화면 기준으로 맞췄고, 홈 화면에 추가할 수 있습니다.

> 모든 데이터와 계산식은 시연용 예시입니다. 실제 계산식과 판정 기준은 수주 확정 뒤 고객에게 받아 교체합니다.

## 구조

| 경로 | 내용 |
| --- | --- |
| `app/margin.py` | 역산식 마진 판정. **고객 계산식이 오면 `evaluate()`만 바꾸면 됩니다.** |
| `app/data/offers.json` | 예시 구매오퍼 9건과 공통 가정값 |
| `app/main.py` | FastAPI 서버: `/`, `/api/offers`, `/api/evaluate`, `/healthz` |
| `app/static/index.html` | 화면 (외부 빌드 없음) |

## 로컬 실행

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8080   # http://localhost:8080
pytest -q
```

## fly.io 배포

1. `fly auth login` 후 저장소 폴더에서 `fly apps create hassan-sourcing-demo` (이름이 이미 쓰이면 바꾸고 `fly.toml`의 `app`도 같이 바꿈)
2. (선택) 비밀번호 걸기: `fly secrets set DEMO_PASSWORD=원하는비밀번호` — 브라우저가 아이디·비밀번호를 물으면 아이디는 아무거나, 비밀번호만 맞으면 됩니다.
3. 배포: `fly deploy` → `https://<앱이름>.fly.dev`

자동 배포: `fly tokens create deploy -x 999999h`로 만든 토큰을 GitHub 저장소 Settings → Secrets → Actions에 `FLY_API_TOKEN`으로 넣으면, `main`에 푸시할 때마다 테스트 후 자동 배포됩니다. 토큰이 없으면 배포 단계는 건너뜁니다.

평소엔 머신이 꺼져 있다가 접속하면 켜지므로(첫 접속 몇 초 지연) 비용이 거의 들지 않습니다.

## 데이터 출처와 한계

- 2026-12-15 tradeKorea 공개 구매오퍼 8건을 로그인 없이 열람해 수집 가능성을 확인했습니다. 그날 대상 국가·품목 오퍼가 없어 예시 오퍼로 시연합니다.
- Amazon·Qoo10은 약관상 자동 수집이 금지돼 소매가는 가정값입니다.
- 규제 표시(NMPA, FDA OTC, 식물검역 등)는 1차 체크리스트이며 관세사·KOTRA 확인이 필요합니다.
