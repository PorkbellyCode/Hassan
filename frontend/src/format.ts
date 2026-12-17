import type { Verdict } from "./api";

/** 2026-12-17 → 12.17 */
export const md = (d: string | null) => (d ? `${d.slice(5, 7)}.${d.slice(8, 10)}` : "");

/** ISO(UTC) → 보는 사람 시간대의 "12.17 21:05" */
export function when(iso: string | null | undefined) {
  if (!iso) return "";
  const d = new Date(iso);
  if (isNaN(+d)) return "";
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(d.getMonth() + 1)}.${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** ISO(UTC) → "12.17" */
export const day = (iso: string | null | undefined) => when(iso).slice(0, 5);

export const won = (n: number) => Math.round(n).toLocaleString("ko-KR") + "원";
export const pct = (n: number) => Math.round(n) + "%";
export const tone = (v: Verdict | null | undefined) => (v === "통과" ? "t-ok" : v === "미달" ? "t-no" : "t-mut");

export const errText = (e: unknown) => {
  const m = (e as Error)?.message ?? "";
  try {
    const d = JSON.parse(m);
    if (typeof d?.detail === "string") return d.detail;
  } catch {
    /* 그대로 */
  }
  return m || "문제가 생겼어요";
};
