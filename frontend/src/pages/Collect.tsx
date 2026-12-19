import { useCallback, useEffect, useId, useState } from "react";
import { api, ApiError, type Collected, type Reference, type Research, type Source } from "../api";
import { errText, md, when, won } from "../format";

type Filter = "전체" | Source;
const FILTERS: Filter[] = ["전체", "buyKOREA", "tradeKorea"];

export default function Collect({ go }: { go: (to: string) => void }) {
  const [data, setData] = useState<Collected | null>(null);
  const [refs, setRefs] = useState<Reference[]>([]);
  const [filter, setFilter] = useState<Filter>("전체");
  const [openId, setOpenId] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState("");

  const load = useCallback(() => {
    setErr("");
    return api.collected().then(setData).catch((e) => setErr(errText(e)));
  }, []);
  useEffect(() => {
    load();
    // 참고 자료 목록은 없어도 제안서는 만들 수 있으니 실패는 조용히 넘깁니다.
    api.references().then((d) => setRefs(d.items)).catch(() => {});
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

  const items = data?.items.filter((i) => filter === "전체" || i.request.source === filter) ?? [];
  const withMaterials = data?.items.filter((i) => i.materials.length > 0).length ?? 0;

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
        <div className="t-ok"><b>{data ? withMaterials : "–"}</b><span>자료 모음</span></div>
        <div className="t-mut"><b>{data?.hidden_expired ?? "–"}</b><span>마감 지나 숨김</span></div>
      </div>

      <div className="chips" role="group" aria-label="출처">
        {FILTERS.map((f) => (
          <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f}</button>
        ))}
      </div>

      {data && items.length === 0 && <p className="empty">보여 줄 요청이 없어요.</p>}
      <ul className="cards">
        {items.map((r) => (
          <Card
            key={r.id}
            r={r}
            refs={refs}
            open={openId === r.id}
            toggle={() => setOpenId((o) => (o === r.id ? null : r.id))}
            go={go}
          />
        ))}
      </ul>

      <p className="foot">
        <a href="/buykorea" onClick={(e) => { e.preventDefault(); go("/buykorea"); }}>buyKOREA 수동 수집(북마클릿)</a>
      </p>
    </main>
  );
}

function Card({ r, refs, open, toggle, go }: {
  r: Research; refs: Reference[]; open: boolean; toggle: () => void; go: (to: string) => void;
}) {
  const q = r.request;
  const detailId = useId();
  const n = r.materials.length;
  return (
    <li className="rc col xp">
      <button className="xp-h" aria-expanded={open} aria-controls={detailId} onClick={toggle}>
        <span className="c-main">
          <b>{q.title}</b>
          <span className="muted small">
            {q.country} · {q.source}
            {q.due ? ` · ~${md(q.due)}` : ""}
            {q.sample && <span className="tag">샘플</span>}
          </span>
        </span>
        {r.proposal_id ? (
          <span className="badge t-ok">제안서 있음</span>
        ) : n > 0 ? (
          <span className="badge">자료 {n}건</span>
        ) : (
          <span className="badge t-mut">자료 없음</span>
        )}
      </button>
      {open && (
        <div id={detailId} className="xp-b">
          <p className="muted small">{[q.buyer, q.quantity !== "" ? `수량 ${q.quantity}` : "", q.posted ? `게시 ${md(q.posted)}` : ""].filter(Boolean).join(" · ")}</p>
          {n === 0 ? (
            <p className="note-box">에이전트가 아직 자료를 찾지 못했어요.</p>
          ) : (
            <ol className="mats">
              {r.materials.map((m, i) => (
                <li key={i}>
                  <b>{m.product}</b>
                  <dl className="facts">
                    <dt>사이트</dt><dd>{m.site}</dd>
                    <dt>현지 소매가</dt><dd className="nw">{m.currency} {m.retail_price.toLocaleString()}</dd>
                    <dt>국내 매입처</dt><dd>{m.supplier}</dd>
                    <dt>매입가</dt><dd className="nw">{won(m.buy_price)}</dd>
                    {m.flag && (<><dt>규제 메모</dt><dd className="flag-t">{m.flag}</dd></>)}
                  </dl>
                </li>
              ))}
            </ol>
          )}
          {q.url && (
            <p className="small"><a href={q.url} target="_blank" rel="noreferrer">원문 요청 보기 ↗</a></p>
          )}
          {r.proposal_id ? (
            <div className="acts"><button onClick={() => go("/proposals")}>제안서 보기</button></div>
          ) : (
            <MakeForm requestId={r.id} refs={refs} go={go} />
          )}
        </div>
      )}
    </li>
  );
}

function MakeForm({ requestId, refs, go }: { requestId: string; refs: Reference[]; go: (to: string) => void }) {
  const latestPptx = refs.find((x) => x.kind === "pptx");
  const [price, setPrice] = useState("");
  const [refId, setRefId] = useState(latestPptx?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const id = useId();

  // 참고 자료 목록이 늦게 도착하면 그때 가장 최근 PPT를 기본으로
  const [touched, setTouched] = useState(false);
  useEffect(() => {
    if (!touched) setRefId(latestPptx?.id ?? "");
  }, [latestPptx, touched]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const raw = price.replace(/[,\s원]/g, "");
    let offer: number | null = null;
    if (raw !== "") {
      offer = Number(raw);
      if (!Number.isFinite(offer) || offer <= 0) {
        setErr("제안 공급가는 0보다 큰 숫자로 넣어 주세요.");
        return;
      }
    }
    setBusy(true);
    setErr("");
    try {
      await api.createProposal(requestId, offer, refId || null);
      go("/proposals");
    } catch (e) {
      const gone = e instanceof ApiError && e.status === 404 && refId;
      setErr(gone ? "고른 참고 자료가 삭제됐어요. 화면을 새로 고쳐 다시 골라 주세요." : "제안서를 만들지 못했어요. " + errText(e));
      setBusy(false);
    }
  };

  return (
    <form className="mk" onSubmit={submit} noValidate>
      <p className="muted small">판정은 직접 해 주세요. 통과라고 보면 공급가를 넣고 제안서를 만들어요.</p>
      <div className="fields">
        <label htmlFor={`${id}-p`}>
          제안 공급가 (원, 선택)
          <input id={`${id}-p`} inputMode="numeric" autoComplete="off" placeholder="예: 12000" value={price}
            aria-invalid={err.startsWith("제안 공급가") || undefined}
            onChange={(e) => setPrice(e.target.value)} />
        </label>
        <label htmlFor={`${id}-r`}>
          참고 자료
          <select id={`${id}-r`} value={refId} onChange={(e) => { setTouched(true); setRefId(e.target.value); }}>
            <option value="">없음</option>
            {refs.map((x) => (
              <option key={x.id} value={x.id}>{x.name}</option>
            ))}
          </select>
        </label>
      </div>
      {err && <p className="err-t" role="alert">{err}</p>}
      <div className="acts">
        <button type="submit" className="pri" disabled={busy}>{busy ? "만드는 중…" : "제안서 만들기"}</button>
      </div>
    </form>
  );
}
