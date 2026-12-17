import { useCallback, useEffect, useState } from "react";
import { api, type Collected, type Source } from "../api";
import { errText, md, tone, when } from "../format";

type Filter = "전체" | Source;
const FILTERS: Filter[] = ["전체", "buyKOREA", "tradeKorea"];

export default function Collect({ go }: { go: (to: string) => void }) {
  const [data, setData] = useState<Collected | null>(null);
  const [filter, setFilter] = useState<Filter>("전체");
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    setErr("");
    return api.collected().then(setData).catch((e) => setErr(errText(e)));
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const run = async () => {
    setRunning(true);
    setErr("");
    try {
      await api.runBatch();
      await load();
    } catch (e) {
      setErr("실행하지 못했어요. " + errText(e));
    } finally {
      setRunning(false);
    }
  };

  const items = data?.items.filter((i) => filter === "전체" || i.source === filter) ?? [];
  const passed = data?.items.filter((i) => i.verdict === "통과").length ?? 0;

  return (
    <main className="scr">
      <header className="head">
        <div>
          <h1>수집</h1>
          <p className="muted small">{data?.last_run ? `마지막 실행 ${when(data.last_run.at)}` : data ? "아직 실행 전" : err ? "" : "불러오는 중…"}</p>
        </div>
        <button className="pri" onClick={run} disabled={running}>
          {running ? "실행 중…" : "지금 실행"}
        </button>
      </header>
      {err && (
        <p className="err" role="alert">
          {err}
          {!data && <button onClick={load}>다시 시도</button>}
        </p>
      )}

      <div className="sum">
        <div><b>{data?.items.length ?? "–"}</b><span>새 요청</span></div>
        <div className="t-ok"><b>{data ? passed : "–"}</b><span>통과</span></div>
        <div className="t-mut"><b>{data?.hidden_expired ?? "–"}</b><span>마감 지나 숨김</span></div>
      </div>

      <div className="chips" role="group" aria-label="출처">
        {FILTERS.map((f) => (
          <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f}</button>
        ))}
      </div>

      {data && items.length === 0 && <p className="empty">보여 줄 요청이 없어요.</p>}
      <ul className="cards">
        {items.map((i) => (
          <li key={i.id} className="rc">
            <div className="c-main">
              <b>{i.title}</b>
              <span className="muted small">
                {i.country} · {i.source}
                {i.due ? ` · ~${md(i.due)}` : ""}
                {i.sample && <span className="tag">샘플</span>}
              </span>
            </div>
            {i.verdict && <span className={`badge ${tone(i.verdict)}`}>{i.verdict}</span>}
          </li>
        ))}
      </ul>

      <p className="foot">
        <a href="/buykorea" onClick={(e) => { e.preventDefault(); go("/buykorea"); }}>buyKOREA 수동 수집(북마클릿)</a>
      </p>
    </main>
  );
}
