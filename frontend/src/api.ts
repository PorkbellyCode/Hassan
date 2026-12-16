// 서버(FastAPI)와 주고받는 값의 모양. 계산은 모두 서버가 합니다.

export type Settings = { r: number; f: number; b: number; target: number; dom: number };

export type Offer = {
  id: string;
  cty: string;
  cat: string;
  buyer: string;
  src: string;
  due: string;
  item: string;
  qty: string;
  cmp: string;
  cur: string;
  p: number;
  fx: number;
  vat?: number;
  tar?: number;
  clr?: number;
  frt?: number;
  buy: number;
  loss?: number;
  flag?: string;
  r?: number;
  f?: number;
  b?: number;
};

export type Step = { label: string; value: number; note: string };

export type Result = {
  id: string;
  retail_krw: number;
  fob_cap: number;
  cost: number;
  margin: number;
  margin_pct: number;
  offer_price: number;
  passed: boolean;
  steps: Step[];
};

export type OffersData = { settings: Settings; categories: Record<string, string>; offers: Offer[] };

export type Inquiry = {
  sn: number;
  title: string;
  country: string;
  ctgry: string;
  start: string | null;
  end: string | null;
  msgs: number;
  favs: number;
  views: number;
  is_beauty: boolean;
  url: string;
};

export type IncomingInquiry = Pick<Inquiry, "sn" | "title" | "country" | "ctgry" | "msgs" | "favs" | "views"> & {
  start: string;
  end: string;
};

export type InquiryList = { storage: "neon" | "memory"; notion: boolean; items: Inquiry[] };

export type SaveResult = {
  storage: string;
  saved: number;
  new: number;
  notion_synced: number;
  notion_enabled: boolean;
  notion_errors: string[];
};

async function call<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, body === undefined ? undefined : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(data ? JSON.stringify(data).slice(0, 200) : String(res.status));
  return data as T;
}

export const api = {
  offers: () => call<OffersData>("/api/offers"),
  evaluate: (settings: Settings, offers: Offer[]) => call<Result[]>("/api/evaluate", { settings, offers }),
  inquiries: () => call<InquiryList>("/api/inquiries"),
  saveInquiries: (items: IncomingInquiry[]) => call<SaveResult>("/api/inquiries", { items }),
  bookmarklet: () => call<{ href: string }>("/api/bookmarklet"),
};
