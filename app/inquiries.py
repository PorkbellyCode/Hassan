"""buyKOREA 인콰이어리 저장소: Neon(원본) + 노션(보기용 사본).

- DATABASE_URL 이 있으면 Neon(Postgres)에, 없으면 메모리에 저장합니다(데모용, 재시작하면 사라짐).
- NOTION_TOKEN 과 NOTION_DATABASE_ID 가 있으면 저장할 때 노션 데이터베이스에도 같은 행을 만들거나 고칩니다.
- 바이어 이름·이메일·연락처 같은 개인정보는 받지도 저장하지도 않습니다. 목록 화면에 보이는 값만 다룹니다.
"""
from __future__ import annotations

import os
import re
from datetime import date, datetime, timezone
from typing import Protocol

import httpx
from pydantic import BaseModel, Field, field_validator

DETAIL_URL = "https://buykorea.org/seller/ec/inq/inqryDetail.do?inqrySn={sn}"
BEAUTY_PREFIX = "003"  # buyKOREA 카테고리 코드: 003 = 일반상품 > 미용
NOTION_VERSION = "2022-06-28"  # database_id 부모로 페이지를 만드는 가장 호환성 높은 버전


DETAIL_FIELDS = ("inquiry_no", "company", "city", "biz_type", "category_path", "usage", "import_countries", "website", "quantity", "detail", "attachments")


def redact(text: str) -> str:
    """본문에 섞인 이메일·전화번호·담당자 이름 줄을 가립니다."""
    text = re.sub(r"(담당자|Contact person|担当者)\s*[:：][^\n]*", r"\1: [삭제]", text, flags=re.I)
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[이메일 삭제]", text)
    return re.sub(r"\+?\d[\d ().-]{7,}\d", lambda m: m[0] if re.match(r"\d{4}\.\d{2}\.\d{2}", m[0]) else "[전화 삭제]", text)


class InquiryIn(BaseModel):
    """북마클릿이 목록 화면에서 읽어 보내는 한 줄."""

    sn: int = Field(gt=0, description="buyKOREA 인콰이어리 일련번호(inqrySn)")
    title: str = Field(min_length=1, max_length=500)
    country: str = Field(default="", max_length=60)
    ctgry: str = Field(default="", max_length=20, pattern=r"^\d*$")
    start: date | None = None
    end: date | None = None
    msgs: int = 0
    favs: int = 0
    views: int = 0
    # 상세 화면 값 (없으면 None: 목록만 저장할 때 기존 상세를 지우지 않음)
    inquiry_no: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    biz_type: str | None = Field(default=None, max_length=100)
    category_path: str | None = Field(default=None, max_length=300)
    usage: str | None = Field(default=None, max_length=1000)
    import_countries: str | None = Field(default=None, max_length=300)
    website: str | None = Field(default=None, max_length=300)
    quantity: str | None = Field(default=None, max_length=1000)
    detail: str | None = Field(default=None, max_length=20000)
    attachments: list[str] | None = None

    @field_validator("detail")
    @classmethod
    def _redact(cls, v):
        return redact(v) if v else v

    @field_validator("start", "end", mode="before")
    @classmethod
    def _dotted_date(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return None
            m = re.fullmatch(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})\.?", v)
            if m:
                return date(int(m[1]), int(m[2]), int(m[3]))
        return v


class Inquiry(InquiryIn):
    is_beauty: bool
    url: str
    first_seen: datetime
    last_seen: datetime
    notion_page_id: str | None = None


def enrich(i: InquiryIn, now: datetime, first_seen: datetime | None = None, notion_page_id: str | None = None) -> Inquiry:
    return Inquiry(
        **i.model_dump(),
        is_beauty=i.ctgry.startswith(BEAUTY_PREFIX),
        url=DETAIL_URL.format(sn=i.sn),
        first_seen=first_seen or now,
        last_seen=now,
        notion_page_id=notion_page_id,
    )


class Store(Protocol):
    kind: str

    def upsert(self, items: list[InquiryIn]) -> tuple[list[Inquiry], int]: ...
    def all(self) -> list[Inquiry]: ...
    def set_notion_id(self, sn: int, page_id: str) -> None: ...


class MemoryStore:
    kind = "memory"

    def __init__(self) -> None:
        self.rows: dict[int, Inquiry] = {}

    def upsert(self, items):
        now = datetime.now(timezone.utc)
        out, new = [], 0
        for i in items:
            old = self.rows.get(i.sn)
            new += old is None
            if old:
                i = i.model_copy(update={k: getattr(old, k) for k in DETAIL_FIELDS if getattr(i, k) is None})
            row = enrich(i, now, old.first_seen if old else None, old.notion_page_id if old else None)
            self.rows[i.sn] = row
            out.append(row)
        return out, new

    def all(self):
        return sorted(self.rows.values(), key=lambda r: (r.start or date.min, r.sn), reverse=True)

    def set_notion_id(self, sn, page_id):
        if sn in self.rows:
            self.rows[sn].notion_page_id = page_id


SCHEMA = """
create table if not exists buykorea_inquiry (
  sn             bigint primary key,
  title          text not null,
  country        text not null default '',
  ctgry          text not null default '',
  is_beauty      boolean not null default false,
  post_start     date,
  post_end       date,
  msgs           integer not null default 0,
  favs           integer not null default 0,
  views          integer not null default 0,
  url            text not null,
  first_seen     timestamptz not null default now(),
  last_seen      timestamptz not null default now(),
  notion_page_id text
);
alter table buykorea_inquiry
  add column if not exists inquiry_no text,
  add column if not exists company text,
  add column if not exists city text,
  add column if not exists biz_type text,
  add column if not exists category_path text,
  add column if not exists usage text,
  add column if not exists import_countries text,
  add column if not exists website text,
  add column if not exists quantity text,
  add column if not exists detail text,
  add column if not exists attachments text[];
"""

BASE_COLS = "sn,title,country,ctgry,is_beauty,post_start,post_end,msgs,favs,views,url,first_seen,last_seen,notion_page_id"
COLS = BASE_COLS + "," + ",".join(DETAIL_FIELDS)


class PostgresStore:
    kind = "neon"

    def __init__(self, dsn: str) -> None:
        import psycopg  # 설치돼 있어야 함 (requirements.txt)

        self._psycopg = psycopg
        self.dsn = dsn
        with self._conn() as c:
            c.execute(SCHEMA)

    def _conn(self):
        return self._psycopg.connect(self.dsn, autocommit=True)

    @staticmethod
    def _row(r) -> Inquiry:
        sn, title, country, ctgry, _beauty, start, end, msgs, favs, views, _url, fs, ls, nid = r[:14]
        det = dict(zip(DETAIL_FIELDS, r[14:]))
        i = InquiryIn.model_construct(sn=sn, title=title, country=country, ctgry=ctgry, start=start, end=end, msgs=msgs, favs=favs, views=views, **det)
        return enrich(i, ls, fs, nid)

    def upsert(self, items):
        now = datetime.now(timezone.utc)
        out, new = [], 0
        with self._conn() as c:
            for i in items:
                e = enrich(i, now)
                r = c.execute(
                    f"""insert into buykorea_inquiry ({COLS})
                        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,null,{",".join(["%s"] * len(DETAIL_FIELDS))})
                        on conflict (sn) do update set
                          title=excluded.title, country=excluded.country, ctgry=excluded.ctgry,
                          is_beauty=excluded.is_beauty, post_start=excluded.post_start, post_end=excluded.post_end,
                          msgs=excluded.msgs, favs=excluded.favs, views=excluded.views, last_seen=excluded.last_seen,
                          {", ".join(f"{k}=coalesce(excluded.{k}, buykorea_inquiry.{k})" for k in DETAIL_FIELDS)}
                        returning {COLS}, (xmax = 0) as inserted""",
                    (e.sn, e.title, e.country, e.ctgry, e.is_beauty, e.start, e.end, e.msgs, e.favs, e.views, e.url, now, now,
                     *[getattr(e, k) for k in DETAIL_FIELDS]),
                ).fetchone()
                new += bool(r[-1])
                out.append(self._row(r[:-1]))
        return out, new

    def all(self):
        with self._conn() as c:
            rows = c.execute(f"select {COLS} from buykorea_inquiry order by post_start desc nulls last, sn desc").fetchall()
        return [self._row(r) for r in rows]

    def set_notion_id(self, sn, page_id):
        with self._conn() as c:
            c.execute("update buykorea_inquiry set notion_page_id=%s where sn=%s", (page_id, sn))


def make_store() -> Store:
    dsn = os.environ.get("DATABASE_URL", "")
    return PostgresStore(dsn) if dsn else MemoryStore()


# ---------------------------------------------------------------- 노션 사본

def notion_properties(i: Inquiry) -> dict:
    """노션 데이터베이스 열 이름은 README의 표와 같아야 합니다."""
    d = lambda v: {"date": {"start": v.isoformat()} if v else None}  # noqa: E731
    props = {
        "제목": {"title": [{"text": {"content": i.title[:1900]}}]},
        "국가": {"select": {"name": i.country} if i.country else None},
        "미용": {"checkbox": i.is_beauty},
        "게시시작": d(i.start),
        "게시종료": d(i.end),
        "조회수": {"number": i.views},
        "관심": {"number": i.favs},
        "메시지": {"number": i.msgs},
        "SN": {"number": i.sn},
        "링크": {"url": i.url},
        "수집일": {"date": {"start": i.last_seen.date().isoformat()}},
    }
    rt = lambda v: {"rich_text": [{"text": {"content": v[:1900]}}] if v else []}  # noqa: E731
    for name, key in (("인콰이어리번호", "inquiry_no"), ("회사명", "company"), ("도시", "city"), ("수량", "quantity"), ("상세", "detail")):
        if getattr(i, key) is not None:
            props[name] = rt(getattr(i, key))
    return props


class Notion:
    def __init__(self, token: str, database_id: str, client: httpx.Client | None = None) -> None:
        self.database_id = database_id
        self.http = client or httpx.Client(
            base_url="https://api.notion.com/v1",
            headers={"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION},
            timeout=20,
        )

    def find_page(self, sn: int) -> str | None:
        r = self.http.post(f"/databases/{self.database_id}/query", json={"filter": {"property": "SN", "number": {"equals": sn}}, "page_size": 1})
        r.raise_for_status()
        res = r.json().get("results", [])
        return res[0]["id"] if res else None

    def upsert(self, i: Inquiry) -> str:
        page_id = i.notion_page_id or self.find_page(i.sn)
        props = notion_properties(i)
        if page_id:
            r = self.http.patch(f"/pages/{page_id}", json={"properties": props})
        else:
            r = self.http.post("/pages", json={"parent": {"database_id": self.database_id}, "properties": props})
        r.raise_for_status()
        return r.json()["id"]


def make_notion() -> Notion | None:
    token, db = os.environ.get("NOTION_TOKEN", ""), os.environ.get("NOTION_DATABASE_ID", "")
    return Notion(token, db) if token and db else None
