// 서버(FastAPI)와 주고받는 값의 모양. 판정은 사람이 직접 하고, 서버는 자료 수집·제안서만 맡습니다.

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

/** 에이전트가 모은 자료 한 건 (현지 소매가 후보 + 국내 매입처) */
export type Material = {
  product: string;
  site: string;
  currency: string;
  retail_price: number;
  supplier: string;
  buy_price: number;
  flag: string;
};

export type Research = {
  id: string;
  request: Request;
  materials: Material[];
  proposal_id: string | null;
  collected_at: string;
};

export type BatchRun = {
  at: string;
  collected: number;
  hidden_expired: number;
  with_materials: number;
  no_materials: number;
};

export type Collected = { last_run: BatchRun | null; hidden_expired: number; items: Research[] };

export type RefAnalysis = { slides: string[]; colors: string[]; fonts: string[] };

export type Reference = {
  id: string;
  name: string;
  kind: "pptx" | "pdf" | "docx" | "image";
  size: number;
  uploaded_at: string;
  analysis: RefAnalysis;
};

export type Proposal = {
  id: string;
  request_id: string;
  title: string;
  country: string;
  buyer: string;
  offer_price: number | null;
  reference_id: string | null;
  reference_name: string | null;
  url: string;
  status: ProposalStatus;
  created_at: string;
  updated_at: string;
};

/** 서버가 돌려준 HTTP 상태를 같이 담아 둔 오류 (413·415 등 구분용) */
export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function parse<T>(res: Response): Promise<T> {
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(data ? JSON.stringify(data).slice(0, 200) : String(res.status), res.status);
  return data as T;
}

async function call<T>(path: string, body?: unknown, method = "POST"): Promise<T> {
  const res = await fetch(path, body === undefined ? undefined : {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return parse<T>(res);
}

export const api = {
  inquiries: () => call<InquiryList>("/api/inquiries"),
  saveInquiries: (items: IncomingInquiry[]) => call<SaveResult>("/api/inquiries", { items }),
  collected: () => call<Collected>("/api/collected"),
  runBatch: () => call<BatchRun>("/api/batch/run", {}),
  createProposal: (request_id: string, offer_price: number | null, reference_id: string | null) =>
    call<Proposal>("/api/proposals", { request_id, offer_price, reference_id }),
  proposals: () => call<{ items: Proposal[] }>("/api/proposals"),
  setProposalStatus: (id: string, status: ProposalStatus) =>
    call<Proposal>(`/api/proposals/${encodeURIComponent(id)}/status`, { status }),
  references: () => call<{ items: Reference[] }>("/api/references"),
  uploadReference: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    // Content-Type은 브라우저가 boundary와 함께 붙이게 둡니다.
    return fetch("/api/references", { method: "POST", body: fd }).then((r) => parse<Reference>(r));
  },
  deleteReference: (id: string) =>
    fetch(`/api/references/${encodeURIComponent(id)}`, { method: "DELETE" }).then((r) => parse<{ ok: true }>(r)),
  refFileUrl: (id: string) => `/api/references/${encodeURIComponent(id)}/file`,
  bookmarklet: () => call<{ href: string }>("/api/bookmarklet"),
};
