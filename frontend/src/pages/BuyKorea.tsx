import { useEffect, useRef, useState } from "react";
import { api, type IncomingInquiry, type InquiryList } from "../api";

const isBeauty = (ctgry: string) => ctgry.startsWith("003");

/** 북마클릿이 넘긴 #d=<base64url JSON>[&save=1] 를 읽습니다. */
function readHash(): { items: IncomingInquiry[] | null; bad: boolean; autoSave: boolean } | null {
  const m = location.hash.match(/^#d=([\w-]+)(&save=1)?/);
  if (!m) return null;
  try {
    const b = m[1].replace(/-/g, "+").replace(/_/g, "/");
    const bytes = Uint8Array.from(atob(b), (ch) => ch.charCodeAt(0));
    return { items: JSON.parse(new TextDecoder().decode(bytes)), bad: false, autoSave: !!m[2] };
  } catch {
    return { items: null, bad: true, autoSave: false };
  }
}

export default function BuyKorea() {
  const [incoming, setIncoming] = useState(readHash);
  const [list, setList] = useState<InquiryList | null>(null);
  const [onlyBeauty, setOnlyBeauty] = useState(true);
  const [msg, setMsg] = useState("");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const bm = useRef<HTMLAnchorElement>(null);
  const auto = useRef(false);

  const load = () => api.inquiries().then(setList);

  const save = async (items = incoming?.items) => {
    if (!items) return;
    setSaving(true);
    setMsg("저장 중…");
    try {
      const d = await api.saveInquiries(items);
      document.body.dataset.saved = JSON.stringify(d);
      setMsg(
        `${d.saved}건 저장 (새 글 ${d.new}건)` +
          (d.notion_enabled ? ` · 노션 ${d.notion_synced}건 반영` : "") +
          (d.notion_errors.length ? ` · 노션 오류: ${d.notion_errors[0]}` : ""),
      );
      setSaved(true);
      history.replaceState(null, "", location.pathname);
      await load();
    } catch (e) {
      setMsg("저장 실패: " + (e as Error).message);
      setSaving(false);
    }
  };

  useEffect(() => {
    // React는 javascript: 링크를 막으므로 DOM에 직접 넣습니다.
    api
      .bookmarklet()
      .then((d) => bm.current?.setAttribute("href", d.href))
      .catch(() => {});
    const onHash = () => {
      const h = readHash();
      if (!h) return;
      setIncoming(h);
      setMsg("");
      setSaving(false);
      setSaved(false);
      if (h.autoSave && h.items) save(h.items);
    };
    addEventListener("hashchange", onHash);
    load()
      .then(() => {
        if (incoming?.autoSave && incoming.items && !auto.current) {
          auto.current = true;
          save(incoming.items);
        }
      })
      .catch(() => setMsg("목록을 불러오지 못했습니다. 새로고침해 주세요."));
    return () => removeEventListener("hashchange", onHash);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const rows = (list?.items ?? []).filter((o) => !onlyBeauty || o.is_beauty);
  const neon = list?.storage === "neon";

  return (
    <div className="bk wrap">
      <h1>buyKOREA 인콰이어리 수집</h1>
      <p>
        판매자센터 목록 화면에서 국가 필터를 고른 뒤 아래 버튼(북마클릿)을 누르면, 화면에 보이는 목록만 이 앱으로 넘어와 Neon에 저장되고
        노션에 사본이 만들어집니다. 바이어 이름·이메일 같은 개인정보는 읽지 않습니다.
      </p>

      <div className="box">
        <b>자동 수집(주 경로)</b>
        <p>
          매일 정해진 시각에 Claude 예약 작업이 크롬(Claude in Chrome)으로 미용 목록과 새 글의 상세 화면을 읽어 Neon·노션 커넥터로 바로
          저장합니다. 이 페이지는 같은 Neon 테이블을 보여 줍니다. 설정 방법은 저장소의 <code>docs/buykorea-scheduled-task.md</code>를
          보세요. 아래 북마클릿은 예약 작업이 실패했을 때 쓰는 수동 백업입니다.
        </p>
      </div>

      <h2>수동 백업 1. 북마클릿 설치</h2>
      <p>아래 주황 버튼을 브라우저 북마크바로 끌어다 놓으세요.</p>
      <p style={{ marginTop: 12 }}>
        <a
          className="bm"
          ref={bm}
          href="#"
          onClick={(e) => {
            e.preventDefault();
            alert("이 버튼은 북마크바로 끌어다 놓은 뒤 buyKOREA 목록 화면에서 눌러 주세요.");
          }}
        >
          buyKOREA → 저장
        </a>
      </p>

      <h2>수동 백업 2. 국가별로 한 번씩 누르기</h2>
      <ol>
        <li>buyKOREA 판매자센터 → 인콰이어리 → 일반상품 → 미용 목록을 엽니다.</li>
        <li>왼쪽 국가 필터에서 미국을 고르고 검색을 누릅니다.</li>
        <li>
          북마크바의 <b>buyKOREA → 저장</b>을 누르면 이 페이지가 새 탭으로 열립니다. 미리보기를 확인하고 <b>저장</b>을 누릅니다.
        </li>
        <li>베트남, 일본도 같은 방법으로 반복합니다. 같은 글은 번호(SN)로 덮어쓰므로 여러 번 눌러도 중복되지 않습니다.</li>
      </ol>

      {incoming && (
        <div className="box">
          <div className="row">
            <b>
              {incoming.bad || !incoming.items
                ? "넘어온 데이터를 읽지 못했습니다."
                : `넘어온 글 ${incoming.items.length}건 (${[...new Set(incoming.items.map((o) => o.country))].join(", ") || "-"})`}
            </b>
            <span className="msg">{msg}</span>
          </div>
          {incoming.items && (
            <>
              <table>
                <thead>
                  <tr>
                    <th>국가</th>
                    <th>제목</th>
                    <th className="hide-s">게시기간</th>
                    <th>미용</th>
                  </tr>
                </thead>
                <tbody>
                  {incoming.items.map((o) => (
                    <tr key={o.sn} className={isBeauty(o.ctgry) ? "" : "off"}>
                      <td>{o.country}</td>
                      <td>{o.title}</td>
                      <td className="hide-s">
                        {o.start}~{o.end}
                      </td>
                      <td>{isBeauty(o.ctgry) && <span className="tag">미용</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="row" style={{ marginTop: 12 }}>
                <button type="button" disabled={saving || saved} onClick={() => save()}>
                  저장
                </button>
                <span className="pill">
                  {neon ? "Neon" + (list?.notion ? " + 노션" : "") + "에 저장" : "임시 메모리에 저장 (Neon 미연결)"}
                </span>
              </div>
            </>
          )}
        </div>
      )}

      <h2>저장된 인콰이어리</h2>
      {!incoming && msg && <p className="msg">{msg}</p>}
      <div className="row">
        {list && (
          <>
            <span className={"pill" + (neon ? " on" : "")}>{neon ? "원본: Neon" : "원본: 메모리(임시, Neon 미연결)"}</span>
            <span className={"pill" + (list.notion ? " on" : "")}>{list.notion ? "노션 사본: 연결됨" : "노션 사본: 미연결"}</span>
          </>
        )}
        <label className="pill">
          <input type="checkbox" checked={onlyBeauty} onChange={(e) => setOnlyBeauty(e.target.checked)} /> 미용 카테고리만
        </label>
      </div>
      <table>
        <thead>
          <tr>
            <th>국가</th>
            <th>제목</th>
            <th className="hide-s">게시기간</th>
            <th className="n">조회</th>
            <th className="n hide-s">관심</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((o) => (
            <tr key={o.sn}>
              <td>{o.country}</td>
              <td>
                <a href={o.url} target="_blank" rel="noopener">
                  {o.title}
                </a>
              </td>
              <td className="hide-s">
                {o.start ?? ""}~{o.end ?? ""}
              </td>
              <td className="n">{o.views}</td>
              <td className="n hide-s">{o.favs}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {list && rows.length === 0 && <p>아직 저장된 글이 없습니다.</p>}
    </div>
  );
}
