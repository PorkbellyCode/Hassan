import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import { ApiError, api, type Reference } from "../api";
import { day, errText, size } from "../format";

const KIND: Record<Reference["kind"], string> = { pptx: "PPT", pdf: "PDF", docx: "워드", image: "이미지" };

const uploadErr = (e: unknown) => {
  if (e instanceof ApiError && e.status === 413) return "20MB 이하 파일만 올릴 수 있어요.";
  if (e instanceof ApiError && e.status === 415) return "PPT·PDF·워드·이미지 파일만 올릴 수 있어요.";
  return "올리지 못했어요. " + errText(e);
};

/** 제안서 화면 위쪽 "참고 자료" 영역: 올리기·목록·삭제 */
export default function References() {
  const [items, setItems] = useState<Reference[] | null>(null);
  const [uploading, setUploading] = useState("");
  const [armed, setArmed] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [err, setErr] = useState("");
  const file = useRef<HTMLInputElement>(null);

  const load = useCallback(() => api.references().then((d) => setItems(d.items)).catch((e) => setErr(errText(e))), []);
  useEffect(() => {
    load();
  }, [load]);

  const pick = async (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    setErr("");
    setUploading(f.name);
    try {
      const r = await api.uploadReference(f);
      setItems((cur) => [r, ...(cur ?? []).filter((x) => x.id !== r.id)]);
    } catch (e) {
      setErr(uploadErr(e));
    } finally {
      setUploading("");
    }
  };

  const remove = async (id: string) => {
    if (armed !== id) {
      setArmed(id);
      return;
    }
    setDeleting(id);
    setErr("");
    try {
      await api.deleteReference(id);
      setItems((cur) => cur?.filter((x) => x.id !== id) ?? cur);
    } catch (e) {
      setErr("삭제하지 못했어요. " + errText(e));
      load();
    } finally {
      setDeleting(null);
      setArmed(null);
    }
  };

  return (
    <section className="refs" aria-labelledby="refs-h">
      <h2 id="refs-h" className="sec">참고 자료</h2>
      <p className="muted small">기존 제안서 PPT를 올리면 구성·디자인을 참고해요. PDF보다 원본 .pptx가 좋아요.</p>
      <div className="acts">
        <input ref={file} className="vh" type="file" tabIndex={-1} aria-hidden="true"
          accept=".pptx,.pdf,.docx,.png,.jpg,.jpeg" onChange={pick} />
        <button type="button" className="file-btn" disabled={!!uploading} onClick={() => file.current?.click()}>
          {uploading ? "올리는 중…" : "파일 올리기"}
        </button>
        <span className="muted small" aria-live="polite">{uploading ? uploading : "PPT·PDF·워드·이미지, 20MB까지"}</span>
      </div>
      {err && (
        <p className="err" role="alert">
          {err}
          {items === null && <button onClick={() => { setErr(""); load(); }}>다시 시도</button>}
        </p>
      )}

      {items === null && !err && <p className="empty">불러오는 중…</p>}
      {items?.length === 0 && <p className="empty">아직 올린 참고 자료가 없어요.</p>}
      {!!items?.length && (
        <ul className="cards">
          {items.map((r) => {
            const a = r.analysis;
            return (
              <li key={r.id} className="rc col">
                <div className="c-main">
                  <b>{r.name}</b>
                  <span className="muted small">{KIND[r.kind] ?? r.kind} · {size(r.size)} · {day(r.uploaded_at)}</span>
                  {r.kind === "pptx" && (a.slides.length > 0 ? (
                    <span className="small">
                      슬라이드 {a.slides.length}장: <span className="muted">{a.slides.slice(0, 4).join(" › ")}{a.slides.length > 4 ? " …" : ""}</span>
                    </span>
                  ) : (
                    <span className="muted small">구성을 읽지 못했어요.</span>
                  ))}
                  {(a.colors.length > 0 || a.fonts.length > 0) && (
                    <span className="small ref-style">
                      {a.colors.length > 0 && (
                        <span className="sw" title={a.colors.join(", ")}>
                          {a.colors.map((c, i) => (
                            <i key={i} aria-hidden="true" style={{ background: /^#[0-9a-f]{6}$/i.test(c) ? c : "transparent" }} />
                          ))}
                          <span className="vh">테마 색 {a.colors.join(", ")}</span>
                        </span>
                      )}
                      {a.fonts.length > 0 && <span className="muted">글꼴 {a.fonts.join(", ")}</span>}
                    </span>
                  )}
                </div>
                <div className="acts">
                  <a className="btn" href={api.refFileUrl(r.id)} download>받기</a>
                  <button className={armed === r.id ? "danger" : ""} disabled={deleting === r.id}
                    onClick={() => remove(r.id)} onBlur={() => armed === r.id && deleting !== r.id && setArmed(null)}>
                    {deleting === r.id ? "지우는 중…" : armed === r.id ? "정말 삭제?" : "삭제"}
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
