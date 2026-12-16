import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { api, type Offer, type Result, type Settings } from "../api";

const STAGES: [string, string, string][] = [
  ["수집", "구매오퍼 모으기", "tradeKorea·buyKOREA 등에서 중국·일본·미국의 속옷·화장품·청과물 구매오퍼 9건을 모았습니다."],
  ["짝짓기", "현지 소매가 샘플", "각 오퍼 품목과 비슷한 현지 판매 상품 3개의 가격 중앙값을 붙였습니다."],
  ["판정", "역산 마진·규제", "소매가에서 거꾸로 공급가 상한을 구하고 목표 마진과 비교했습니다. 규제 확인이 필요한 건은 표시합니다."],
  ["제안서", "통과 건 초안", "마진을 통과한 건만 바이어용 제안서 초안을 만들었습니다. 행을 눌러 초안을 보세요."],
  ["대표 컨펌", "승인·반려", "대표가 초안을 승인해야 발송 대기로 넘어갑니다. 봇은 직접 발송하지 않습니다."],
  ["주간 브리핑", "이번 주 요약", "이번 사이클 결과를 주간 브리핑으로 정리했습니다."],
];
const GL: [keyof Settings, string, number][] = [
  ["r", "소매 마진율", 0.01],
  ["f", "플랫폼 수수료율", 0.01],
  ["b", "바이어 마진율", 0.01],
  ["target", "목표 마진 (%)", 1],
  ["dom", "국내 물류·수출통관 (원/개)", 10],
];
const EDIT: [keyof Offer, string, number][] = [
  ["p", "소매가", 0.01],
  ["fx", "환율 (원)", 0.1],
  ["vat", "부가세 (%)", 0.1],
  ["tar", "관세 (%)", 0.1],
  ["clr", "통관·내륙 (원/개)", 10],
  ["frt", "운임 (원/개)", 10],
  ["buy", "국내 매입가 (원)", 10],
  ["loss", "손실률 (%)", 1],
];
const KEY = "sourcing-demo-v2"; // 예전 화면과 같은 키: 저장해 둔 가정값·진행 단계를 그대로 이어받음
const LAST = STAGES.length - 1;

type Decision = "y" | "n";
type Saved = { G: Settings; R: Offer[]; stage: number; dec: Record<string, Decision> };

const won = (n: number) => Math.round(n).toLocaleString("ko-KR") + "원";
const num = (n: number) => Number(n).toLocaleString();
const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v));
const reduced = () => matchMedia("(prefers-reduced-motion:reduce)").matches;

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
  const [sel, setSel] = useState("");
  const [stage, setStage] = useState(0);
  const [cat, setCat] = useState("all");
  const [dec, setDec] = useState<Record<string, Decision>>({});
  const [err, setErr] = useState("");
  const [json, setJson] = useState("");
  const [jmsg, setJmsg] = useState("");
  const [gen, setGen] = useState(0); // 가정값을 되돌리면 입력칸을 새로 그림
  const detRef = useRef<HTMLElement>(null);
  const evalSeq = useRef(0);

  // 처음 불러오기: 서버 예시 데이터 + 이 기기에 저장해 둔 값
  useEffect(() => {
    api
      .offers()
      .then((d) => {
        const s = loadSaved();
        const g = { ...d.settings, ...(s?.G ?? {}) };
        const r = Array.isArray(s?.R) && s.R.length ? s.R : clone(d.offers);
        setBase({ G: d.settings, R: d.offers, CAT: d.categories });
        setG(g);
        setR(r);
        setStage(s?.stage ?? 0);
        setDec(s?.dec ?? {});
        setSel(r[0]?.id ?? "");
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

  const cs = useMemo(() => R.map((x) => [x, RES[x.id]] as const), [R, RES]);
  const pass = cs.filter(([, c]) => c?.passed);

  const go = (s: number) => {
    const next = Math.max(0, Math.min(LAST, s));
    setStage(next);
    if (next >= 3 && !RES[sel]?.passed) {
      const p = R.find((x) => RES[x.id]?.passed);
      if (p) setSel(p.id);
    }
  };

  const pick = (id: string) => {
    setSel(id);
    if (matchMedia("(max-width:980px)").matches) {
      requestAnimationFrame(() => detRef.current?.scrollIntoView({ behavior: reduced() ? "auto" : "smooth" }));
    }
  };

  const status = (x: Offer, c?: Result): [string, string] => {
    if (stage < 2 || !c) return ["na", stage < 1 ? "수집됨" : "짝지음"];
    if (!c.passed) return ["fail", "미달"];
    if (stage < 3) return ["pass", "통과"];
    if (stage < 4) return ["wait", "초안 작성"];
    const d = dec[x.id];
    return d === "y" ? ["pass", "발송 대기"] : d === "n" ? ["fail", "반려"] : ["wait", "컨펌 대기"];
  };

  const setOffer = (id: string, k: keyof Offer, v: number) => setR((rs) => rs.map((r) => (r.id === id ? { ...r, [k]: v } : r)));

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
      setSel(a[0].id);
      setDec({});
      setStage(0);
      setGen((n) => n + 1);
      setJmsg(`${a.length}건 적용`);
    } catch {
      setJmsg("형식을 확인해 주세요 (id와 숫자 p가 있는 객체 배열)");
    }
  };

  const CAT = base?.CAT ?? {};
  const cur = R.find((r) => r.id === sel) ?? R[0];
  const vis = cs.filter(([x]) => cat === "all" || x.cat === cat);
  const ap = pass.filter(([x]) => dec[x.id] === "y").length;
  const rj = pass.filter(([x]) => dec[x.id] === "n").length;
  const kpis: [number, string][] = [[R.length, "수집한 구매오퍼"]];
  if (stage >= 1) kpis.push([R.length, "소매가와 짝지음"]);
  if (stage >= 2) kpis.push([pass.length, "마진 통과"], [pass.filter(([x]) => x.flag).length, "통과 중 규제 확인 필요"]);
  if (stage >= 4) kpis.push([ap, "승인"], [pass.length - ap - rj, "컨펌 대기"]);

  return (
    <div className="demo">
      <header className="hero">
        <div className="mass" aria-hidden="true" />
        <div className="wrap">
          <h1>중국·일본·미국 구매오퍼 9건을 한 사이클로 판정합니다</h1>
          <p>
            여성 속옷, 화장품, 청과물 구매오퍼를 모아 현지 소매가와 짝짓고, 소매가에서 거꾸로 빼 내려와 공급가 상한을 구해 마진을
            판정합니다. 통과한 건만 제안서 초안이 되고, 대표가 승인해야 발송 대기로 넘어갑니다.
          </p>
          <div className="flow">
            {STAGES.map(([a, b], i) => (
              <div key={a} className={i < stage ? "done" : i === stage ? "now" : ""}>
                <b>
                  {i + 1}. {a}
                </b>
                {b}
              </div>
            ))}
          </div>
          <div className="ctrl">
            <p>{STAGES[stage][2]}</p>
            <button type="button" disabled={stage === 0} onClick={() => go(stage - 1)}>
              이전
            </button>
            <button type="button" className="pri" disabled={stage === LAST} onClick={() => go(stage + 1)}>
              {stage === LAST ? "사이클 완료" : `${stage + 2}단계: ${STAGES[stage + 1][0]} 실행`}
            </button>
            <button
              type="button"
              onClick={() => {
                setDec({});
                go(0);
              }}
            >
              처음부터
            </button>
          </div>
          <div className="kpis">
            {kpis.map(([n, l]) => (
              <div key={l}>
                <span className="big">{n}</span>
                <span>{l}</span>
              </div>
            ))}
          </div>
        </div>
      </header>

      <div className="wrap">
        {err && <div className="err">{err}</div>}
        <main>
          <section>
            <h2>{stage >= 3 ? "구매오퍼와 제안서" : "구매오퍼"}</h2>
            <div className="filters">
              {[["all", "전체"], ...Object.entries(CAT)].map(([k, l]) => (
                <button key={k} type="button" aria-pressed={k === cat} onClick={() => setCat(k)}>
                  {l}
                </button>
              ))}
            </div>
            <table className="stack">
              <thead>
                <tr>
                  <th>국가·바이어</th>
                  <th>품목</th>
                  <th>소매가 샘플</th>
                  <th>FOB 상한</th>
                  <th>마진</th>
                  <th>상태</th>
                </tr>
              </thead>
              <tbody>
                {!base && !err ? (
                  <tr>
                    <td colSpan={6}>불러오는 중…</td>
                  </tr>
                ) : vis.length === 0 ? (
                  <tr>
                    <td colSpan={6}>해당 품목이 없습니다</td>
                  </tr>
                ) : (
                  vis.map(([x, c]) => {
                    const [k, t] = status(x, c);
                    const show = stage >= 2 && c;
                    return (
                      <tr
                        key={x.id}
                        tabIndex={0}
                        className={x.id === sel ? "sel" : ""}
                        onClick={() => pick(x.id)}
                        onKeyDown={(e: KeyboardEvent) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            pick(x.id);
                          }
                        }}
                      >
                        <td data-l="국가·바이어">
                          {x.cty}
                          <span className="sub">
                            {x.buyer} · ~{x.due}
                          </span>
                        </td>
                        <td data-l="품목">
                          {x.item}
                          <span className="sub">{CAT[x.cat] || ""}</span>
                          {stage >= 2 && x.flag && <span className="flag">{x.flag}</span>}
                        </td>
                        <td data-l="소매가 샘플" className="n">
                          {stage >= 1 ? `${x.cur} ${num(x.p)}` : "-"}
                        </td>
                        <td data-l="FOB 상한" className="n">
                          {show ? won(c.fob_cap) : "-"}
                        </td>
                        <td data-l="마진" className="n">
                          {show ? Math.round(c.margin_pct) + "%" : "-"}
                        </td>
                        <td data-l="상태">
                          <span className={`tag ${k}`}>{t}</span>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
            <p className="note">예시 데이터입니다. 바이어, 수량, 소매가, 관세, 환율, 매입가는 모두 시연용 가정값이며 실제 거래가 아닙니다.</p>
          </section>
          <aside className="panel" ref={detRef} aria-live="polite">
            {G && (
              <Detail
                x={cur}
                c={cur && RES[cur.id]}
                R={R}
                G={G}
                stage={stage}
                dec={dec}
                gen={gen}
                onDecide={(id, v) =>
                  setDec((d) => {
                    const n = { ...d };
                    if (v) n[id] = v;
                    else delete n[id];
                    return n;
                  })
                }
                onEdit={setOffer}
              />
            )}
          </aside>
        </main>
      </div>

      {stage >= 5 && G && <Brief cs={cs} R={R} G={G} dec={dec} />}

      <section className="band">
        <div className="wrap">
          <h2>공통 가정값</h2>
          <p className="note">
            계산식과 기준은 수주 확정 뒤 고객에게 받을 예정이라 지금은 예시값입니다. 값을 바꾸면 서버가 다시 판정하고, 바꾼 값은 이 기기에만
            저장됩니다.
          </p>
          <div className="grid">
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
          <p>
            <button type="button" onClick={reset}>
              가정값 되돌리기
            </button>
          </p>
        </div>
      </section>

      <footer>
        <div className="wrap">
          <div className="cols">
            <div>
              <h2>역산 순서 (예시 계산식)</h2>
              <ol style={{ fontSize: 15, paddingLeft: 20 }}>
                <li>현지 소매가 P를 원화로 환산</li>
                <li>부가세 제거: P ÷ (1 + 부가세율)</li>
                <li>소매 마진·플랫폼 수수료 제거</li>
                <li>바이어 마진 제거 = 도착원가 상한</li>
                <li>통관·내륙비 빼고 관세로 나눔 = CIF 상한</li>
                <li>국제운임 제거 = FOB 공급가 상한</li>
                <li>FOB 상한 − 실질 매입가 − 국내물류 = 마진</li>
              </ol>
              <p className="note">
                청과물은 운송 중 손실률만큼 매입가를 올려 계산합니다. 제안 공급가는 목표 마진을 맞추는 최저가와 FOB 상한의 중간값입니다.
              </p>
            </div>
            <div>
              <h2>데이터 출처와 한계</h2>
              <p style={{ fontSize: 15 }}>
                수집 테스트: 2026-12-15 tradeKorea 공개 구매오퍼 8건을 로그인 없이 열람했습니다. 그날 목록에 중국·일본·미국의
                속옷·화장품·청과물 오퍼가 없어서, 이 화면은 같은 형식의 예시 오퍼로 시연합니다.
              </p>
              <p style={{ fontSize: 15 }}>
                소매가: Amazon·Qoo10 약관이 자동 수집을 금지해 가정값을 썼습니다. 실제 운영에서는 사람이 열람하거나 유료 데이터를 씁니다.
              </p>
              <p style={{ fontSize: 15 }}>규제 표시는 1차 체크리스트입니다. 화장품 등록, 식물검역, 관세율은 관세사·KOTRA 확인이 필요합니다.</p>
            </div>
          </div>
          <details>
            <summary>내 데이터 붙여넣기 (JSON)</summary>
            <p className="note">같은 형식의 배열로 바꿔 넣고 적용을 누르면 사이클이 처음부터 다시 시작됩니다.</p>
            <textarea spellCheck={false} aria-label="데이터 JSON" value={json} onChange={(e) => setJson(e.target.value)} />
            <p>
              <button type="button" onClick={apply}>
                적용
              </button>{" "}
              <span className="note">{jmsg}</span>
            </p>
          </details>
        </div>
      </footer>
    </div>
  );
}

type DetailProps = {
  x?: Offer;
  c?: Result;
  R: Offer[];
  G: Settings;
  stage: number;
  dec: Record<string, Decision>;
  gen: number;
  onDecide: (id: string, v: Decision | "") => void;
  onEdit: (id: string, k: keyof Offer, v: number) => void;
};

function Detail({ x, c, R, G, stage, dec, gen, onDecide, onEdit }: DetailProps) {
  if (!x) return null;
  const head = (
    <>
      <h2>{x.item}</h2>
      <div className="rfq">
        <b>
          {x.cty} · {x.buyer}
        </b>
        <br />
        요청 수량: {x.qty} · 마감 {x.due} · 출처 {x.src} (예시)
      </div>
    </>
  );
  if (stage < 1)
    return (
      <>
        {head}
        <p className="note">다음 단계에서 현지 소매가 샘플을 붙입니다.</p>
      </>
    );
  const cmp = (
    <p className="note">
      비교 상품: {x.cmp} = {x.cur} {num(x.p)} (가정값)
    </p>
  );
  if (stage < 2 || !c)
    return (
      <>
        {head}
        {cmp}
        <p className="note">다음 단계에서 역산 마진을 판정합니다.</p>
      </>
    );
  const max = c.retail_krw || 1;
  const fx = (R.find((r) => r.cur === "USD") ?? { fx: 1400 }).fx;
  const d = dec[x.id];
  return (
    <>
      {head}
      {cmp}
      <div className="res">
        <div>
          <span className="big" style={{ color: `var(${c.passed ? "--ok" : "--no"})` }}>
            {Math.round(c.margin_pct)}%
          </span>
          <span className="sub">공급가 대비 마진 (목표 {G.target}%)</span>
        </div>
        <div>
          <span className="big">{won(c.margin)}</span>
          <span className="sub">개당 마진</span>
        </div>
      </div>
      {x.flag && (
        <p className="flag" style={{ fontSize: 15 }}>
          규제 확인: {x.flag}
        </p>
      )}
      <div className="steps">
        {c.steps.map((s, i) => (
          <div key={s.label} className={`st${i === 5 ? " key" : ""}`}>
            <span>
              {s.label}
              <span className="sub">{s.note}</span>
            </span>
            <div className="bar">
              <i style={{ width: `${Math.max(0, Math.min(100, (s.value / max) * 100)).toFixed(1)}%` }} />
            </div>
            <b>{won(s.value)}</b>
          </div>
        ))}
      </div>
      {stage >= 3 && c.passed && (
        <>
          <div className="doc">
            <h3>제안서 초안 · {x.buyer}</h3>
            <dl>
              <dt>제안 품목</dt>
              <dd>{x.item} (한국산)</dd>
              <dt>제안 공급가</dt>
              <dd>
                FOB 부산 개당 {won(c.offer_price)} (약 USD {(c.offer_price / fx).toFixed(2)})
              </dd>
              <dt>근거</dt>
              <dd>
                현지 소매가 {x.cur} {num(x.p)} 기준, 귀사 마진 {Math.round((x.b ?? G.b) * 100)}% 확보 가능
              </dd>
              <dt>수량</dt>
              <dd>{x.qty}</dd>
              <dt>납기·결제</dt>
              <dd>공급처 확인 후 기재</dd>
              {x.flag && (
                <>
                  <dt>인증·규제</dt>
                  <dd>{x.flag}. 발송 전 서류 준비</dd>
                </>
              )}
            </dl>
            <p className="note">봇이 쓴 초안입니다. 단가·납기는 실제 공급처 견적으로 바꿔야 합니다.</p>
          </div>
          {stage >= 4 && (
            <div className="row">
              <button type="button" className="pri" onClick={() => onDecide(x.id, "y")}>
                {d === "y" ? "승인됨" : "대표 승인"}
              </button>
              <button type="button" onClick={() => onDecide(x.id, "n")}>
                {d === "n" ? "반려됨" : "반려"}
              </button>
              {d && (
                <button type="button" onClick={() => onDecide(x.id, "")}>
                  되돌리기
                </button>
              )}
            </div>
          )}
        </>
      )}
      {stage >= 3 && !c.passed && (
        <p className="note">목표 마진 미달이라 제안서를 만들지 않았습니다. 소매가나 매입가를 바꿔 다시 판정해 보세요.</p>
      )}
      <details>
        <summary>이 건의 가정값 바꾸기</summary>
        <div className="grid">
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
                  if (!isNaN(v)) onEdit(x.id, k, v);
                }}
              />
            </label>
          ))}
        </div>
      </details>
    </>
  );
}

function Brief({ cs, R, G, dec }: { cs: (readonly [Offer, Result | undefined])[]; R: Offer[]; G: Settings; dec: Record<string, Decision> }) {
  const pass = cs.filter((e): e is readonly [Offer, Result] => !!e[1]?.passed);
  const ap = pass.filter(([x]) => dec[x.id] === "y");
  const rj = pass.filter(([x]) => dec[x.id] === "n");
  const wt = pass.filter(([x]) => !dec[x.id]);
  const best = [...pass].sort((a, b) => b[1].margin_pct - a[1].margin_pct)[0];
  const ctys = [...new Set(R.map((x) => x.cty))]
    .map((t) => {
      const a = cs.filter(([x]) => x.cty === t);
      return `${t} ${a.filter(([, c]) => c?.passed).length}/${a.length}`;
    })
    .join(", ");
  const li = (a: (readonly [Offer, Result])[]) =>
    a.length ? (
      a.map(([x, c]) => (
        <li key={x.id}>
          {x.cty} {x.item} · 마진 {Math.round(c.margin_pct)}%
        </li>
      ))
    ) : (
      <li>없음</li>
    );
  return (
    <section className="brief">
      <div className="wrap">
        <h2>주간 브리핑</h2>
        <p>
          구매오퍼 {cs.length}건 중 {pass.length}건이 목표 마진 {G.target}%를 넘었습니다. 국가별 통과: {ctys}.
          {best && ` 가장 높은 건은 ${best[0].cty} ${best[0].item}(${Math.round(best[1].margin_pct)}%)입니다.`}
        </p>
        <div className="cols">
          <div>
            <b>발송 대기 {ap.length}건</b>
            <ul>{li(ap)}</ul>
          </div>
          <div>
            <b>컨펌 대기 {wt.length}건</b>
            <ul>{li(wt)}</ul>
          </div>
          <div>
            <b>반려 {rj.length}건</b>
            <ul>{li(rj)}</ul>
          </div>
        </div>
        <p className="note">4단계에서 고른 승인·반려가 그대로 반영됩니다. 실제 운영에서는 매주 월요일 아침 이 요약을 보냅니다.</p>
      </div>
    </section>
  );
}
