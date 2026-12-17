import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Judgment, type Judgments as Data, type Settings } from "../api";
import { errText, md, pct, tone, won } from "../format";

const chosenOf = (j: Judgment) => (j.chosen === null ? null : j.attempts[j.chosen] ?? null);
const cand = (j: Judgment) => (j.attempts.length === 3 && j.verdict === "미달" ? "후보 3/3 · 재탐색 끝" : `후보 ${j.attempts.length}/3`);

const FIELDS: { k: keyof Settings; label: string; step: string }[] = [
  { k: "target", label: "목표 마진 (%)", step: "1" },
  { k: "r", label: "소매 마진율 (r)", step: "0.01" },
  { k: "f", label: "플랫폼 수수료율 (f)", step: "0.01" },
  { k: "b", label: "바이어 마진율 (b)", step: "0.01" },
  { k: "dom", label: "국내 물류·통관 (원/개)", step: "100" },
];

export default function JudgmentsPage({ go }: { go: (to: string) => void }) {
  const [data, setData] = useState<Data | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const [consts, setConsts] = useState<Settings | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const timer = useRef<number>(0);
  const pending = useRef<Settings | null>(null);
  const latest = useRef<Settings | null>(null);
  const dlg = useRef<HTMLDialogElement>(null);

  const load = useCallback(
    () =>
      api.judgments().then((d) => {
        setData(d);
        setConsts((c) => {
          if (c) return c;
          latest.current = d.constants;
          setDraft(Object.fromEntries(Object.entries(d.constants).map(([k, v]) => [k, String(v)])));
          return d.constants;
        });
      }).catch((e) => setErr(errText(e))),
    [],
  );
  useEffect(() => {
    load();
    return () => {
      clearTimeout(timer.current);
      if (pending.current) api.putConstants(pending.current).catch(() => {});
    };
  }, [load]);

  const open = data?.items.find((j) => j.id === openId) ?? null;
  useEffect(() => {
    const d = dlg.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);

  const make = async (j: Judgment) => {
    setBusy(j.id);
    setErr("");
    try {
      const p = await api.createProposal(j.id);
      setData((d) => d && { ...d, items: d.items.map((x) => (x.id === j.id ? { ...x, proposal_id: p.id } : x)) });
    } catch (e) {
      setErr("제안서를 만들지 못했어요. " + errText(e));
    } finally {
      setBusy("");
    }
  };

  const edit = (k: keyof Settings, v: string) => {
    setDraft((d) => ({ ...d, [k]: v }));
    const n = Number(v);
    if (!latest.current || v.trim() === "" || !Number.isFinite(n)) return;
    const next = { ...latest.current, [k]: n };
    latest.current = next;
    pending.current = next;
    clearTimeout(timer.current);
    timer.current = window.setTimeout(async () => {
      pending.current = null;
      try {
        setErr("");
        await api.putConstants(next);
        await load();
      } catch (e) {
        setErr("상수를 저장하지 못했어요. " + errText(e));
      }
    }, 400);
  };

  const count = (v: string) => data?.items.filter((j) => j.verdict === v).length ?? "–";
  const toProposals = (e: React.MouseEvent) => {
    e.stopPropagation();
    go("/proposals");
  };

  const action = (j: Judgment) =>
    j.proposal_id ? (
      <button onClick={toProposals}>제안서 보기</button>
    ) : j.verdict === "통과" ? (
      <button className="pri" disabled={busy === j.id} onClick={(e) => { e.stopPropagation(); make(j); }}>
        {busy === j.id ? "만드는 중…" : "제안서 만들기"}
      </button>
    ) : null;

  return (
    <>
    <main className="scr">
      <header className="head">
        <div>
          <h1>판정</h1>
          <p className="muted small">누르면 계산 과정을 볼 수 있어요.</p>
        </div>
      </header>
      {err && (
        <p className="err" role="alert">
          {err}
          {!data && <button onClick={() => { setErr(""); load(); }}>다시 시도</button>}
        </p>
      )}

      <div className="sum">
        <div className="t-ok"><b>{count("통과")}</b><span>통과</span></div>
        <div className="t-no"><b>{count("미달")}</b><span>미달</span></div>
        <div className="t-mut"><b>{count("짝 없음")}</b><span>짝 없음</span></div>
      </div>

      {!data && !err && <p className="empty">불러오는 중…</p>}
      <ul className="cards">
        {data?.items.map((j) => {
          const a = chosenOf(j);
          return (
            <li key={j.id}>
              <div className="rc col tap" role="button" tabIndex={0} onClick={() => setOpenId(j.id)}
                onKeyDown={(e) => { if (e.target !== e.currentTarget) return; if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setOpenId(j.id); } }}>
                <div className="row-top">
                  <div className="c-main">
                    <b>{j.request.title}</b>
                    <span className="muted small">
                      {j.request.country}
                      {a && <> · {cand(j)}</>}
                      {a?.candidate.flag && <span className="flag" title={a.candidate.flag}>⚑ 규제</span>}
                    </span>
                  </div>
                  {a ? (
                    <span className={`pct ${tone(j.verdict)}`}>{pct(a.result.margin_pct)}</span>
                  ) : (
                    <span className="badge t-mut">짝 없음</span>
                  )}
                </div>
                {!a && j.id.startsWith("bk:") && <p className="muted small note">짝찾기 로직 연결 전</p>}
                {j.verdict !== "짝 없음" && <div className="acts">{action(j)}</div>}
              </div>
            </li>
          );
        })}
      </ul>

      <details className="consts">
        <summary>판정 상수</summary>
        {consts && (
          <div className="fields">
            {FIELDS.map((f) => (
              <label key={f.k}>
                {f.label}
                <input type="number" inputMode="decimal" step={f.step} value={draft[f.k] ?? ""} onChange={(e) => edit(f.k, e.target.value)} />
              </label>
            ))}
          </div>
        )}
      </details>

    </main>

    <dialog ref={dlg} className="sheet" onClose={() => setOpenId(null)} onClick={(e) => { if (e.target === dlg.current) setOpenId(null); }}>
    {open && <Sheet j={open} close={() => setOpenId(null)} action={action(open)} />}
  </dialog>
    </>
  );
}

function Sheet({ j, close, action }: { j: Judgment; close: () => void; action: React.ReactNode }) {
  const a = chosenOf(j);
  const r = j.request;
  return (
    <div className="sheet-in">
      <button className="back" onClick={close}>← 목록으로</button>
      <h2 className="sheet-h">{r.title}</h2>
      <p className="muted small">{r.country} · {r.buyer}{r.due ? ` · ~${md(r.due)}` : ""}</p>

      {a ? (
        <>
          <div className={`verdict ${tone(j.verdict)}`}>
            <span className="v-label">{j.verdict}</span>
            <b>{pct(a.result.margin_pct)}</b>
            <span className="v-sub">{cand(j)}</span>
          </div>
          <dl className="facts">
            <dt>개당 마진</dt><dd>{won(a.result.margin)}</dd>
            <dt>매입처·매입가</dt><dd>{a.candidate.supplier} · {won(a.candidate.buy_price)}</dd>
            <dt>현지 비교 상품</dt><dd>{a.candidate.product}</dd>
            <dt>사이트</dt><dd>{a.candidate.site}</dd>
            <dt>현지 소매가</dt><dd>{a.candidate.retail_price.toLocaleString()} {a.candidate.currency}</dd>
            {a.candidate.flag && (<><dt>규제</dt><dd>{a.candidate.flag}</dd></>)}
          </dl>
          <details>
            <summary>계산 과정</summary>
            <ol className="calc">
              {a.result.steps.map((s, i) => (
                <li key={i}>
                  <span>{s.label}<small className="muted">{s.note}</small></span>
                  <b>{Math.round(s.value).toLocaleString()}</b>
                </li>
              ))}
            </ol>
          </details>
          <details>
            <summary>재탐색 이력</summary>
            <ol className="hist">
              {j.attempts.map((t, i) => (
                <li key={i}>
                  <span>{t.candidate.product}<small className="muted">{t.candidate.site}</small></span>
                  <b className={t.result.passed ? "t-ok" : "t-no"}>{pct(t.result.margin_pct)} {t.result.passed ? "통과" : "미달"}</b>
                </li>
              ))}
            </ol>
          </details>
          <div className="acts sheet-acts">{action}</div>
        </>
      ) : (
        <p className="note-box">
          {j.id.startsWith("bk:") ? "짝찾기 로직 연결 전이라 짝을 찾지 않았어요." : "현지 소매가 후보를 찾지 못했어요."}
        </p>
      )}
    </div>
  );
}
