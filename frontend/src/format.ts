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

/** 바이트 → "820KB", "3.4MB" */
export function size(bytes: number) {
  if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + "KB";
  return (bytes / 1024 / 1024).toFixed(1).replace(/\.0$/, "") + "MB";
}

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
