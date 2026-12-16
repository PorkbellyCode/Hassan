# buyKOREA 미용 인콰이어리 매일 자동 수집 (Claude 예약 작업 + Claude in Chrome)

buyKOREA 판매자센터는 robots.txt가 `/seller/`의 봇 접근을 막고 있어 서버 크롤러를 쓰지 않습니다. 대신 상시 켜 둔 PC의 크롬에서 Claude 예약 작업이 하루 1회 사람처럼 목록과 상세 화면을 열어 읽고, Neon(원본)과 노션(보기용 사본)에 커넥터로 바로 저장합니다. 서버 코드는 필요 없습니다.

## 흐름

1. 미용 목록(필터 없이)을 연다. 이 목록은 전부 미용 카테고리이고, 행마다 국가가 표시된다.
2. 목록에서 미국·베트남·일본 글만 고른다(2026-12-16 기준 게시 중 미용 85건 중 4건, 한 페이지). 대상 국가는 프롬프트의 T 배열로 바꿀 수 있다.
   - 왼쪽 국가 필터는 쓰지 않는다. 국가 필터를 누르면 미용 카테고리 조건이 풀려 철강·터빈 같은 다른 업종 글이 섞여 나온다(2026-12-16 확인).
3. Neon에 이미 있는 SN은 조회수 등 목록 값만 갱신하고, 새 SN만 상세 화면을 연다. 요청 수를 최소로 유지한다.
4. 상세 화면에서 아래 필드를 읽고, 이름·이메일·휴대번호 칸은 읽지 않는다. 본문 속 이메일·전화·무역관 담당자 이름은 가린다.
5. Neon에 저장(SN 기준 upsert)하고, 노션 데이터베이스에 행을 만든다.

| 저장 필드 | 출처 |
| --- | --- |
| SN, 제목, 국가, 카테고리 코드, 게시기간, 메시지·관심·조회 수 | 목록 |
| 인콰이어리 번호, 회사명, 국가(영문)/도시, 유형, 카테고리 경로, 사용처, 현재 수입국가, 웹사이트, 수량, 인콰이어리 상세(가림 처리), 첨부파일 이름 | 상세 |

## 준비 (한 번만, 친구 회사 PC)

1. Claude 데스크톱 앱 설치·로그인, 크롬에 Claude in Chrome 확장 설치·같은 계정 로그인.
2. Claude 설정 → Capabilities(또는 General) → **Preferred browser**를 **Chrome (Claude in Chrome)**으로.
3. Claude 커넥터에서 **Neon**과 **Notion**을 연결. 노션은 저장할 데이터베이스가 있는 페이지에 접근을 허용.
4. 왼쪽 **Scheduled → New task → Set up manually**:
   - 이름 `buyKOREA 미용 인콰이어리 수집`, 빈도 매일 오전 8시, 승인 방식 Auto
   - **Require this computer** 켜기 (크롬이 있는 이 PC에서 돌아야 함)
   - 프롬프트: 아래 블록 그대로 (Neon 프로젝트와 노션 DB 값은 이미 채워 둠).
5. **Run now**로 한 번 돌려 결과 확인. 전원 옵션에서 절전 모드를 꺼 둔다 (PC가 잠들면 그날 실행은 건너뜀).

## 예약 작업 프롬프트

```text
Claude in Chrome으로 buyKOREA 판매자센터의 미용 인콰이어리를 읽어 Neon과 노션에 저장해 줘.
읽기만 해. 메시지·견적서 작성, 관심 등록, 첨부파일 다운로드는 하지 마.
로그인 화면, 캡차, 오류 화면이 나오면 우회하지 말고 멈추고 무엇이 보였는지 알려 줘.

목록 = https://buykorea.org/seller/ec/inq/selectInquiryList.do?ctgryCd=003000000000&levelVal=1
상세 = https://buykorea.org/seller/ec/inq/inqryDetail.do?inqrySn={SN}
대상 국가 = 미국, 베트남, 일본 (바꾸려면 아래 자바스크립트의 T 배열을 고친다. 비우면 전체)
Neon 프로젝트 = hassan-sourcing (id flat-mouse-44139812), 테이블 = buykorea_inquiry
노션 데이터베이스 = https://app.notion.com/p/438e6c0496b8814e80f8f9c3cd972963 (데이터 소스 collection://438e6c04-96b8-81e6-b609-000bdc073231)

1) 크롬 새 탭에서 목록을 연다. 국가 필터는 누르지 마. 3초 기다린 뒤 이 자바스크립트를 실행한다.
   "전체 N"이 100보다 크면 다음 페이지에서도 실행해 합친다.

(()=>{const T=['미국','베트남','일본'];return JSON.stringify([...document.querySelectorAll('#dv-CtgryGoodsList > li')].map(li=>{const a=li.querySelector('a.title'),h=a?a.getAttribute('href')||'':'',t=s=>(li.querySelector(s)?.textContent||'').trim();const p=t('.post-term .text').match(/([\d.]+)\s*~\s*([\d.]+)/)||[];return {sn:+((h.match(/inqrySn=(\d+)/)||[])[1]||0),ctgry:(h.match(/ctgryCd=(\d+)/)||[])[1]||'',title:a?a.textContent.trim():'',country:li.querySelector('.nation img')?.alt||t('.nation .text'),start:p[1]||'',end:p[2]||'',msgs:+t('.unit-message .text')||0,favs:+t('.unit-favorites .text')||0,views:+t('.unit-view .text')||0}}).filter(o=>o.sn&&(!T.length||T.includes(o.country))))})()

2) Neon에서 `select sn from buykorea_inquiry` 로 이미 저장된 SN을 확인한다.
3) 새 SN마다 상세 주소를 열고 3초 뒤 이 자바스크립트를 실행한다. 새 글이 아니면 상세를 열지 않는다.

(()=>{const SKIP=['이름','이메일','휴대번호'];const red=s=>s.replace(/(담당자|Contact person|担当者)\s*[:：][^\n]*/gi,'$1: [삭제]').replace(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g,'[이메일 삭제]').replace(/\+?\d[\d ().-]{7,}\d/g,m=>/^\d{4}\.\d{2}\.\d{2}/.test(m)?m:'[전화 삭제]');const f={};document.querySelectorAll('.bk-tbl table.tbl tr').forEach(tr=>{const c=[...tr.children];for(let i=0;i<c.length;i+=2){const k=c[i]?.textContent.trim();if(!k||SKIP.includes(k))continue;f[k]=c[i+1]?c[i+1].innerText.trim():''}});const txt=document.querySelector('main').innerText;const [ct,city]=(f['국가 / 도시']||'').split('/').map(s=>s.trim());return JSON.stringify({inquiry_no:(txt.match(/인콰이어리 번호\s*:\s*(\S+)/)||[])[1]||'',company:f['회사명']||'',country_en:ct||'',city:city||'',biz_type:f['유형']||'',category_path:f['카테고리']||'',usage:f['사용처']||'',import_countries:f['현재 수입국가']||'',website:f['웹사이트']||'',quantity:f['수량']||'',detail:red(f['인콰이어리 상세']||''),attachments:(f['첨부파일']||'').split('\n').map(s=>s.trim()).filter(s=>s&&!/^[\d.]+\s*[km]b$/i.test(s))})})()

   결과의 detail에 KOTRA 무역관 직원 이름이 남아 있으면 [담당자 삭제]로 바꾼다.
4) Neon에 저장한다. 새 글은 목록 값과 상세 값을 함께 insert, 기존 글은 msgs·favs·views·post_end·last_seen만 update.
   url = 상세 주소, is_beauty = ctgry가 003으로 시작하면 true. 작은따옴표는 SQL에서 '' 로 바꾼다.
5) 새 글마다 노션 데이터베이스에 행을 만든다: 제목, 국가, 게시시작, 게시종료, 조회수, 관심, 메시지, SN, 링크, 수집일,
   인콰이어리번호, 회사명, 도시, 수량, 상세(앞 1,900자). 노션 행의 페이지 ID를 Neon notion_page_id에 기록한다.
   기존 글은 노션의 조회수·관심·메시지만 갱신한다.
6) 마지막에 "국가별 목록 건수 / 새 글 건수 / 저장 결과"를 한 줄씩 요약하고, 새 글은 제목·회사·수량·요청 요약 한 줄씩 보여 줘.
```

## 백업: 웹 데모 앱으로 저장

데모 앱(`/buykorea`)도 같은 테이블 구조로 저장합니다. 앱에 `DATABASE_URL`, `NOTION_TOKEN`, `NOTION_DATABASE_ID`를 넣으면, 북마클릿이나 `POST /api/inquiries`로 같은 데이터를 저장할 수 있습니다. 예약 작업이 커넥터를 쓸 수 없는 환경일 때만 이 경로를 씁니다.
