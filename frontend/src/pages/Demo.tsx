import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, type Offer, type Result, type Settings } from "../api";

// 단계: 이름, 한 줄 설명
const STAGES: [string, string][] = [
  ["수집", "중국·일본·미국 바이어의 구매오퍼 9건을 모았습니다."],
  ["짝짓기", "오퍼마다 현지 소매가 샘플을 붙였습니다."],
  ["판정", "소매가에서 거꾸로 계산해 마진이 목표를 넘는지 봤습니다."],
  ["제안서", "통과한 건만 제안서 초안을 만들었습니다."],
  ["대표 컨펌", "카드를 눌러 승인하거나 반려하세요."],
  ["주간 브리핑", "이번 사이클 결과 요약입니다."],
];
const GL: [keyof Settings, string, number][] = [
  ["target", "목표 마진 (%)", 1],
  ["r", "소매 마진율", 0.01],
  ["f", "플랫폼 수수료율", 0.01],
  ["b", "바이어 마진율", 0.01],
  ["dom", "국내 물류·수출통관 (원/개)", 10],
];
const EDIT: [keyof Offer, string, number][] = [
  ["p", "소매가", 0.01],
  ["buy", "국내 매입가 (원)", 10],
  ["fx", "환율 (원)", 0.1],
  ["vat", "부가세 (%)", 0.1],
  ["tar", "관세 (%)", 0.1],
  ["clr", "통관·내륙 (원/개)", 10],
  ["frt", "운임 (원/개)", 10],
  ["loss", "손실률 (%)", 1],
];
const KEY = "sourcing-demo-v2"; // 예전 화면과 같은 키: 저장해 둔 가정값·진행 단계를 이어받음
const LAST = STAGES.length - 1;

type Decision = "y" | "n";
type Saved = { G: Settings; R: Offer[]; stage: number; dec: Record<string, Decision> };
type Tone = "ok" | "no" | "wait" | "mut";
type Row = { x: Offer; c?: Result };

const won = (n: number) => Math.round(n).toLocaleString("ko-KR") + "원";
const num = (n: number) => Number(n).toLocaleString();
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));

function loadSaved(): Partial<Saved> | null {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "null");
  } catch {
    return null;
  }
}

export default function Demo() {
  const [base, setBase] = useState<{ G: Settings; R: Offer[]; CAT: Record<string, string> } | null>(null);
  const [G, setG] = useState<Settings | null>(null);
  const [R, setR] = useState<Offer[]>([]);
  const [RES, setRES] = useState<Record<string, Result>>({});
  const [open, setOpen] = useState<string | null>(null);
  const [stage, setStage] = useState(0);
  const [cat, setCat] = useState("all");
  const [dec, setDec] = useState<Record<string, Decision>>({});
  const [err, setErr] = useState("");
  const [json, setJson] = useState("");
  const [jmsg, setJmsg] = useState("");
  const [gen, setGen] = useState(0); // 값을 되돌리면 입력칸을 새로 그림
  const evalSeq = useRef(0);

  useEffect(() => {
    api
      .offers()
      .then((d) => {
        const s = loadSaved();
        const r = Array.isArray(s?.R) && s.R.length ? s.R : clone(d.offers);
        setBase({ G: d.settings, R: d.offers, CAT: d.categories });
        setG({ ...d.settings, ...(s?.G ?? {}) });
        setR(r);
        setStage(Math.min(s?.stage ?? 0, LAST));
        setDec(s?.dec ?? {});
        setJson(JSON.stringify(r, null, 1));
      })
      .catch(() => setErr("데이터를 불러오지 못했습니다. 새로고침해 주세요."));
  }, []);

  // 값이 바뀌면 서버가 다시 판정 (입력 중에는 잠깐 기다렸다가)
  const first = useRef(true);
  useEffect(() => {
    if (!G || !R.length) return;
    const seq = ++evalSeq.current;
    const t = setTimeout(
      () => {
        api
          .evaluate(G, R)
          .then((rs) => {
            if (seq !== evalSeq.current) return;
            setRES(Object.fromEntries(rs.map((x) => [x.id, x])));
            setErr("");
          })
          .catch(() => seq === evalSeq.current && setErr("서버 계산에 실패했습니다. 잠시 뒤 다시 시도해 주세요."));
      },
      first.current ? 0 : 250,
    );
    first.current = false;
    return () => clearTimeout(t);
  }, [G, R]);

  useEffect(() => {
    if (!G) return;
    try {
      localStorage.setItem(KEY, JSON.stringify({ G, R, stage, dec }));
    } catch {
      /* 저장 공간이 없어도 화면은 계속 동작 */
    }
  }, [G, R, stage, dec]);

  const judged = stage >= 2;
  const rows: Row[] = useMemo(() => R.map((x) => ({ x, c: RES[x.id] })), [R, RES]);
  const pass = rows.filter((r) => r.c?.passed);
  const approved = pass.filter((r) => dec[r.x.id] === "y");
  const rejected = pass.filter((r) => dec[r.x.id] === "n");
  const waiting = pass.filter((r) => !dec[r.x.id]);

  const status = (x: Offer, c?: Result): [Tone, string] => {
    if (!judged || !c) return ["mut", stage < 1 ? "수집됨" : "소매가 붙음"];
    if (!c.passed) return ["no", "미달"];
    if (stage < 3) return ["ok", "통과"];
    if (stage < 4) return ["wait", "초안 있음"];
    const d = dec[x.id];
    return d === "y" ? ["ok", "승인"] : d === "n" ? ["no", "반려"] : ["wait", "컨펌 대기"];
  };

  // 한눈에 볼 숫자는 최대 3개
  const summary: [number, string, Tone][] =
    stage >= 4
      ? [
          [approved.length, "승인", "ok"],
          [waiting.length, "컨펌 대기", "wait"],
          [rejected.length, "반려", "no"],
        ]
      : judged
        ? [
            [pass.length, "통과", "ok"],
            [rows.length - pass.length, "미달", "no"],
            [rows.length, "전체", "mut"],
          ]
        : [[rows.length, "구매오퍼", "mut"]];

  const vis = rows.filter((r) => cat === "all" || r.x.cat === cat);
  const CAT = base?.CAT ?? {};
  const cur = rows.find((r) => r.x.id === open);

  const reset = () => {
    if (!base) return;
    const r = clone(base.R);
    setG({ ...base.G });
    setR(r);
    setJson(JSON.stringify(r, null, 1));
    setGen((n) => n + 1);
  };

  const apply = () => {
    try {
      const a = JSON.parse(json);
      if (!Array.isArray(a) || !a.length || !a.every((o) => o && o.id && typeof o.p === "number")) throw 0;
      setR(a);
      setDec({});
      setStage(0);
      setGen((n) => n + 1);
      setJmsg(`${a.length}건 적용`);
    } catch {
      setJmsg("형식을 확인해 주세요 (id와 숫자 p가 있는 객체 배열)");
    }
  };

  const go = (s: number) => {
    setStage(s);
    scrollTo({ top: 0 });
  };

  return (
    <div className="demo">
      <header className="d-head">
        <p className="eyebrow">해외 소싱 봇 데모 · 예시 데이터</p>
        <h1>구매오퍼 마진 판정</h1>
      </header>

      <section className="stage" aria-live="polite">
        <div className="seg" aria-hidden="true">
          {STAGES.map(([n], i) => (
            <i key={n} className={i <= stage ? "on" : ""} />
          ))}
        </div>
        <p className="stage-n">
          {stage + 1} / {STAGES.length} 단계
        </p>
        <h2>{STAGES[stage][0]}</h2>
        <p className="stage-d">{STAGES[stage][1]}</p>
      </section>

      {err && <p className="err">{err}</p>}

      <section className="sum">
        {summary.map(([n, l, t]) => (
          <div key={l} className={`t-${t}`}>
            <b>{n}</b>
            <span>{l}</span>
          </div>
        ))}
      </section>

      {stage === LAST && <Brief pass={pass} approved={approved} waiting={waiting} rejected={rejected} total={rows.length} target={G?.target ?? 0} />}

      <section>
        <div className="chips" role="group" aria-label="품목">
          {[["all", "전체"], ...Object.entries(CAT)].map(([k, l]) => (
            <button key={k} type="button" aria-pressed={k === cat} onClick={() => setCat(k)}>
              {l}
            </button>
          ))}
        </div>

        {!base && !err && <p className="muted">불러오는 중…</p>}
        <ul className="cards">
          {vis.map(({ x, c }) => {
            const [tone, label] = status(x, c);
            return (
              <li key={x.id}>
                <button type="button" className="card" onClick={() => setOpen(x.id)}>
                  <span className="c-main">
                    <b>{x.item}</b>
                    <span className="muted">
                      {x.cty} · {CAT[x.cat] ?? ""}
                    </span>
                  </span>
                  <span className="c-side">
                    {judged && c && <span className={`pct t-${c.passed ? "ok" : "no"}`}>{Math.round(c.margin_pct)}%</span>}
                    <span className={`badge t-${tone}`}>{label}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        {base && vis.length === 0 && <p className="muted">해당 품목이 없습니다.</p>}
        <p className="muted small">카드를 누르면 자세히 볼 수 있어요. 모든 값은 시연용 가정값입니다.</p>
      </section>

      <section className="more">
        <details>
          <summary>공통 가정값 바꾸기</summary>
          <p className="muted small">바꾸면 서버가 바로 다시 판정합니다. 이 기기에만 저장됩니다.</p>
          <div className="fields">
            {G &&
              GL.map(([k, l, st]) => (
                <label key={`${k}-${gen}`}>
                  {l}
                  <input
                    type="number"
                    step={st}
                    defaultValue={G[k]}
                    inputMode="decimal"
                    onChange={(e) => {
                      const v = parseFloat(e.target.value);
                      if (!isNaN(v)) setG((g) => (g ? { ...g, [k]: v } : g));
                    }}
                  />
                </label>
              ))}
          </div>
          <button type="button" className="ghost" onClick={reset}>
            처음 값으로 되돌리기
          </button>
        </details>
        <details>
          <summary>계산 방법</summary>
          <ol className="small">
            <li>현지 소매가를 원화로 바꿉니다.</li>
            <li>부가세, 소매 마진·수수료, 바이어 마진을 차례로 뺍니다.</li>
            <li>통관비·관세, 국제운임을 빼면 FOB 공급가 상한이 나옵니다.</li>
            <li>상한에서 매입가와 국내물류를 빼면 마진입니다.</li>
          </ol>
          <p className="muted small">실제 계산식과 기준은 수주 확정 뒤 고객에게 받아 바꿉니다.</p>
        </details>
        <details>
          <summary>데이터 출처와 한계</summary>
          <p className="small">구매오퍼는 tradeKorea 공개 오퍼 형식을 본뜬 예시입니다. 소매가는 Amazon·Qoo10 약관상 자동 수집이 안 돼 가정값을 썼습니다.</p>
          <p className="small">규제 표시는 1차 체크리스트라 관세사·KOTRA 확인이 필요합니다.</p>
        </details>
        <details>
          <summary>내 데이터 붙여넣기 (JSON)</summary>
          <p className="muted small">같은 형식의 배열을 넣고 적용하면 1단계부터 다시 시작합니다.</p>
          <textarea spellCheck={false} aria-label="데이터 JSON" value={json} onChange={(e) => setJson(e.target.value)} />
          <button type="button" className="ghost" onClick={apply}>
            적용
          </button>{" "}
          <span className="muted small">{jmsg}</span>
        </details>
      </section>

      <nav className="stepbar" aria-label="단계 이동">
        <button type="button" className="ghost" disabled={stage === 0} onClick={() => go(stage - 1)}>
          이전
        </button>
        {stage < LAST ? (
          <button type="button" className="pri" onClick={() => go(stage + 1)}>
            다음: {STAGES[stage + 1][0]}
          </button>
        ) : (
          <button
            type="button"
            className="pri"
            onClick={() => {
              setDec({});
              go(0);
            }}
          >
            처음부터 다시
          </button>
        )}
      </nav>

      {cur && G && (
        <Sheet onClose={() => setOpen(null)} title={cur.x.item}>
          <Detail
            x={cur.x}
            c={cur.c}
            G={G}
            R={R}
            stage={stage}
            d={dec[cur.x.id]}
            gen={gen}
            onDecide={(v) =>
              setDec((m) => {
                const n = { ...m };
                if (v) n[cur.x.id] = v;
                else delete n[cur.x.id];
                return n;
              })
            }
            onEdit={(k, v) => setR((rs) => rs.map((r) => (r.id === cur.x.id ? { ...r, [k]: v } : r)))}
          />
        </Sheet>
      )}
    </div>
  );
}

/** 휴대폰에서는 화면 전체, 큰 화면에서는 가운데 창으로 여는 상세. */
function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    if (!d.open) d.showModal();
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = "";
    };
  }, []);
  return (
    <dialog ref={ref} className="sheet" aria-label={title} onClose={onClose} onClick={(e) => e.target === ref.current && ref.current.close()}>
      <div className="sheet-in">
        <button type="button" className="back" onClick={() => ref.current?.close()}>
          ← 목록으로
        </button>
        {children}
      </div>
    </dialog>
  );
}

type DetailProps = {
  x: Offer;
  c?: Result;
  G: Settings;
  R: Offer[];
  stage: number;
  d?: Decision;
  gen: number;
  onDecide: (v: Decision | "") => void;
  onEdit: (k: keyof Offer, v: number) => void;
};

function Detail({ x, c, G, R, stage, d, gen, onDecide, onEdit }: DetailProps) {
  const judged = stage >= 2 && c;
  const fx = (R.find((r) => r.cur === "USD") ?? { fx: 1400 }).fx;
  return (
    <>
      <p className="muted">
        {x.cty} · {x.buyer}
      </p>
      <h2 className="sheet-h">{x.item}</h2>

      {judged ? (
        <div className={`verdict t-${c.passed ? "ok" : "no"}`}>
          <span className="v-label">{c.passed ? "목표 마진 통과" : "목표 마진 미달"}</span>
          <b>{Math.round(c.margin_pct)}%</b>
          <span className="v-sub">
            목표 {G.target}% · 개당 {won(c.margin)}
          </span>
        </div>
      ) : (
        <p className="note-box">{stage < 1 ? "다음 단계에서 현지 소매가를 붙입니다." : "다음 단계에서 마진을 판정합니다."}</p>
      )}

      {judged && x.flag && <p className="warn">규제 확인: {x.flag}</p>}

      {stage >= 4 && c?.passed && (
        <div className="decide">
          <button type="button" className={d === "y" ? "pri" : "ghost"} aria-pressed={d === "y"} onClick={() => onDecide(d === "y" ? "" : "y")}>
            {d === "y" ? "✓ 승인됨" : "승인"}
          </button>
          <button type="button" className={d === "n" ? "danger" : "ghost"} aria-pressed={d === "n"} onClick={() => onDecide(d === "n" ? "" : "n")}>
            {d === "n" ? "✕ 반려됨" : "반려"}
          </button>
        </div>
      )}

      <dl className="facts">
        <dt>요청 수량</dt>
        <dd>{x.qty}</dd>
        <dt>마감</dt>
        <dd>{x.due}</dd>
        {stage >= 1 && (
          <>
            <dt>현지 소매가</dt>
            <dd>
              {x.cur} {num(x.p)}
            </dd>
          </>
        )}
        {judged && (
          <>
            <dt>공급가 상한</dt>
            <dd>{won(c.fob_cap)}</dd>
          </>
        )}
      </dl>

      {stage >= 3 && c?.passed && (
        <details open>
          <summary>제안서 초안</summary>
          <dl className="facts">
            <dt>제안 공급가</dt>
            <dd>
              FOB 부산 개당 {won(c.offer_price)} (약 USD {(c.offer_price / fx).toFixed(2)})
            </dd>
            <dt>근거</dt>
            <dd>
              현지 소매가 {x.cur} {num(x.p)} 기준, 귀사 마진 {Math.round((x.b ?? G.b) * 100)}% 확보
            </dd>
            <dt>납기·결제</dt>
            <dd>공급처 확인 후 기재</dd>
          </dl>
          <p className="muted small">봇이 쓴 초안입니다. 단가·납기는 실제 견적으로 바꿔야 합니다.</p>
        </details>
      )}

      {judged && (
        <details>
          <summary>계산 과정 보기</summary>
          <ol className="calc">
            {c.steps.map((s) => (
              <li key={s.label}>
                <span>
                  {s.label}
                  <span className="muted small">{s.note}</span>
                </span>
                <b>{won(s.value)}</b>
              </li>
            ))}
          </ol>
        </details>
      )}

      {stage >= 1 && (
        <details>
          <summary>이 건의 가정값 바꾸기</summary>
          <div className="fields">
            {EDIT.map(([k, l, st]) => (
              <label key={`${x.id}-${k}-${gen}`}>
                {k === "p" ? `${l} (${x.cur})` : l}
                <input
                  type="number"
                  step={st}
                  defaultValue={(x[k] as number | undefined) ?? 0}
                  inputMode="decimal"
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    if (!isNaN(v)) onEdit(k, v);
                  }}
                />
              </label>
            ))}
          </div>
          <p className="muted small">비교 상품: {x.cmp}</p>
        </details>
      )}
    </>
  );
}

function Brief({ pass, approved, waiting, rejected, total, target }: { pass: Row[]; approved: Row[]; waiting: Row[]; rejected: Row[]; total: number; target: number }) {
  const best = [...pass].sort((a, b) => (b.c?.margin_pct ?? 0) - (a.c?.margin_pct ?? 0))[0];
  const list = (title: string, a: Row[]) => (
    <div>
      <b>
        {title} {a.length}건
      </b>
      {a.length > 0 && (
        <ul>
          {a.map(({ x, c }) => (
            <li key={x.id}>
              {x.cty} {x.item} · {Math.round(c?.margin_pct ?? 0)}%
            </li>
          ))}
        </ul>
      )}
    </div>
  );
  return (
    <section className="brief">
      <p>
        {total}건 중 <b>{pass.length}건</b>이 목표 마진 {target}%를 넘었습니다.
        {best?.c && ` 가장 높은 건은 ${best.x.cty} ${best.x.item}(${Math.round(best.c.margin_pct)}%)입니다.`}
      </p>
      {list("발송 대기", approved)}
      {list("컨펌 대기", waiting)}
      {list("반려", rejected)}
      <p className="muted small">실제 운영에서는 매주 월요일 아침 이 요약을 보냅니다.</p>
    </section>
  );
}
