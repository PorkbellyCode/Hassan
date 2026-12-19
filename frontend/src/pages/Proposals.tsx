import { useCallback, useEffect, useState } from "react";
import { api, type Proposal, type ProposalStatus } from "../api";
import { day, errText, won } from "../format";
import References from "./References";

const TONE: Record<ProposalStatus, string> = { 초안: "t-mut", "컨펌 요청": "t-wait", 컨펌됨: "t-ok", 반려: "t-no" };

export default function Proposals({ go }: { go: (to: string) => void }) {
  const [items, setItems] = useState<Proposal[] | null>(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");

  const load = useCallback(() => api.proposals().then((d) => setItems(d.items)).catch((e) => setErr(errText(e))), []);
  useEffect(() => {
    load();
  }, [load]);

  const change = async (p: Proposal, status: ProposalStatus) => {
    setBusy(p.id);
    setErr("");
    try {
      const n = await api.setProposalStatus(p.id, status);
      setItems((cur) => cur?.map((x) => (x.id === n.id ? n : x)) ?? cur);
    } catch (e) {
      setErr("상태를 바꾸지 못했어요. " + errText(e));
      load();
    } finally {
      setBusy("");
    }
  };

  const n = (...s: ProposalStatus[]) => items?.filter((p) => s.includes(p.status)).length ?? "–";

  return (
    <main className="scr">
      <header className="head">
        <div>
          <h1>제안서</h1>
          <p className="muted small">대표 컨펌을 받으면 바이어에게는 사람이 보냅니다.</p>
        </div>
      </header>
      {err && (
        <p className="err" role="alert">
          {err}
          {items === null && <button onClick={() => { setErr(""); load(); }}>다시 시도</button>}
        </p>
      )}

      <div className="sum">
        <div><b>{n("초안", "컨펌 요청")}</b><span>진행 중</span></div>
        <div className="t-ok"><b>{n("컨펌됨")}</b><span>컨펌됨</span></div>
        <div className="t-no"><b>{n("반려")}</b><span>반려</span></div>
      </div>

      <References />

      <h2 className="sec">만든 제안서</h2>
      {items === null && !err && <p className="empty">불러오는 중…</p>}
      {items?.length === 0 && (
        <p className="empty">
          아직 만든 제안서가 없어요. 수집 화면에서 요청을 펼쳐 자료를 보고 직접 판정한 뒤 제안서를 만들 수 있어요.
          <br />
          <a href="/" onClick={(e) => { e.preventDefault(); go("/"); }}>수집 화면으로</a>
        </p>
      )}
      <ul className="cards">
        {items?.map((p) => {
          const off = busy === p.id;
          return (
            <li key={p.id} className="rc col">
              <div className="row-top">
                <div className="c-main">
                  <b>{p.title}</b>
                  <span className="muted small">{p.country} · {p.buyer} · <span className="nw">생성 {day(p.created_at)}</span></span>
                  <span className="small">
                    {p.offer_price !== null ? <>제안 공급가 <b className="nw">{won(p.offer_price)}</b></> : <span className="muted">공급가 미정</span>}
                    {p.reference_name && <span className="muted"> · 참고: {p.reference_name}</span>}
                  </span>
                </div>
                <span className={`badge ${TONE[p.status]}`}>{p.status}</span>
              </div>
              <div className="acts">
                <a className="btn" href={p.url} target="_blank" rel="noreferrer">문서 열기</a>
                {p.status === "초안" && (
                  <button disabled={off} onClick={() => change(p, "컨펌 요청")}>컨펌 요청 메일 보내기</button>
                )}
                {p.status === "컨펌 요청" && (
                  <>
                    <button className="ok" disabled={off} onClick={() => change(p, "컨펌됨")}>컨펌됨</button>
                    <button className="danger" disabled={off} onClick={() => change(p, "반려")}>반려</button>
                  </>
                )}
                {p.status === "반려" && <button disabled={off} onClick={() => change(p, "초안")}>초안으로</button>}
              </div>
              {p.status === "초안" && <p className="muted small note">지금은 샘플이라 메일이 실제로 나가지 않아요.</p>}
            </li>
          );
        })}
      </ul>
    </main>
  );
}
