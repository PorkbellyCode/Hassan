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

export type Verdict = "통과" | "미달" | "짝 없음";
export type Source = "buyKOREA" | "tradeKorea";
export type ProposalStatus = "초안" | "컨펌 요청" | "컨펌됨" | "반려";

export type Request = {
  id: string;
  source: Source;
  title: string;
  country: string;
  category: string;
  buyer: string;
  quantity: string | number;
  posted: string | null;
  due: string | null;
  url: string;
  sample: boolean;
};

export type Candidate = {
  product: string;
  site: string;
  currency: string;
  retail_price: number;
  supplier: string;
  buy_price: number;
  flag: string;
};

export type Attempt = { candidate: Candidate; result: Result };

export type BatchRun = {
  at: string;
  collected: number;
  hidden_expired: number;
  judged: number;
  passed: number;
  failed: number;
  no_match: number;
};

export type Judgment = {
  id: string;
  request: Request;
  verdict: Verdict;
  attempts: Attempt[];
  chosen: number | null;
  proposal_id: string | null;
  judged_at: string;
};

export type Collected = {
  last_run: BatchRun | null;
  hidden_expired: number;
  items: (Request & { verdict: Verdict | null })[];
};

export type Judgments = { last_run: BatchRun | null; constants: Settings; items: Judgment[] };

export type Proposal = {
  id: string;
  judgment_id: string;
  title: string;
  country: string;
  buyer: string;
  offer_price: number;
  url: string;
  status: ProposalStatus;
  created_at: string;
  updated_at: string;
};

async function call<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
  const res = await fetch(path, body === undefined ? undefined : {
    method,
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
  collected: () => call<Collected>("/api/collected"),
  runBatch: () => call<BatchRun>("/api/batch/run", {}),
  judgments: () => call<Judgments>("/api/judgments"),
  putConstants: (c: Settings) => call<{ constants: Settings; last_run: BatchRun | null }>("/api/constants", c, "PUT"),
  createProposal: (judgment_id: string) => call<Proposal>("/api/proposals", { judgment_id }),
  proposals: () => call<{ items: Proposal[] }>("/api/proposals"),
  setProposalStatus: (id: string, status: ProposalStatus) =>
    call<Proposal>(`/api/proposals/${encodeURIComponent(id)}/status`, { status }),
  bookmarklet: () => call<{ href: string }>("/api/bookmarklet"),
};
