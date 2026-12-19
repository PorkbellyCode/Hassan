"""참고 자료(고객이 쓰던 제안서 PPT·PDF·이미지·워드) 보관함. 데모라 메모리에만 저장합니다(서버 재시작 시 사라짐).

PPTX는 표준 라이브러리(zipfile + xml)로 슬라이드 제목 순서(구성)와 테마 색·글꼴을 뽑아 둡니다.
"""
from __future__ import annotations

import io
import logging
import posixpath
import threading
import zipfile
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

from pydantic import BaseModel, Field

log = logging.getLogger(__name__)

MAX_BYTES = 20 * 1024 * 1024  # 파일 하나 최대 20MB
MAX_KEEP = 20  # 보관 최대 개수 (넘으면 오래된 것부터 지움)
MAX_MEMBER = 10 * 1024 * 1024  # zip 안의 파일 하나가 이보다 크면 분석 안 함 (zip 폭탄 방지)
MAX_TOTAL = 200 * 1024 * 1024  # zip 전체 풀린 크기 한도
MAX_SLIDES = 200
KINDS = {".pptx": "pptx", ".pdf": "pdf", ".docx": "docx", ".png": "image", ".jpg": "image", ".jpeg": "image"}
MEDIA = {
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
}
NS = {
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


class RefAnalysis(BaseModel):
    slides: list[str] = Field(default_factory=list)  # 슬라이드 제목 순서
    colors: list[str] = Field(default_factory=list)  # "#RRGGBB", 최대 8
    fonts: list[str] = Field(default_factory=list)  # 최대 4


class Reference(BaseModel):
    id: str
    name: str
    kind: str  # pptx | pdf | docx | image
    size: int
    uploaded_at: str
    analysis: RefAnalysis


class TooLarge(Exception):
    pass


class BadType(Exception):
    pass


# ---- PPTX 분석 ----

def _ext(name: str) -> str:
    return posixpath.splitext(name.lower())[1]


def _read(z: zipfile.ZipFile, name: str) -> bytes:
    info = z.getinfo(name)
    if info.file_size > MAX_MEMBER:
        raise ValueError(f"{name}: 너무 큼")
    return z.read(info)


def _xml(z: zipfile.ZipFile, name: str) -> ET.Element:
    return ET.fromstring(_read(z, name))


def _rels(z: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """part 의 관계 파일 → {rId: (type, 절대 경로)}."""
    d, f = posixpath.split(part)
    try:
        root = _xml(z, posixpath.join(d, "_rels", f + ".rels"))
    except KeyError:
        return {}
    out = {}
    for r in root.findall("rel:Relationship", NS):
        t = r.get("Target", "")
        path = t.lstrip("/") if t.startswith("/") else posixpath.normpath(posixpath.join(d, t))
        out[r.get("Id", "")] = (r.get("Type", ""), path)
    return out


def _text(el: ET.Element) -> str:
    paras = [" ".join(t.text or "" for t in p.iter(f"{{{NS['a']}}}t")).strip() for p in el.iter(f"{{{NS['a']}}}p")]
    return " ".join(p for p in paras if p).strip()


def _slide_title(root: ET.Element) -> str:
    first = ""
    for sp in root.iter(f"{{{NS['p']}}}sp"):
        txt = _text(sp)
        ph = sp.find("p:nvSpPr/p:nvPr/p:ph", NS)
        if ph is not None and ph.get("type") in ("title", "ctrTitle") and txt:
            return txt
        if txt and not first:
            first = txt
    return first


def _theme_path(z: zipfile.ZipFile, pres_rels: dict) -> str:
    for typ, path in pres_rels.values():
        if typ.endswith("/slideMaster"):
            for t2, p2 in _rels(z, path).values():
                if t2.endswith("/theme"):
                    return p2
            break
    return "ppt/theme/theme1.xml"


def analyze_pptx(data: bytes) -> RefAnalysis:
    """슬라이드 제목 순서·테마 색·글꼴. 망가진 파일이면 빈 분석."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_TOTAL:
                raise ValueError("풀린 크기가 너무 큼")
            pres = _xml(z, "ppt/presentation.xml")
            rels = _rels(z, "ppt/presentation.xml")
            slides = []
            for s in pres.findall("p:sldIdLst/p:sldId", NS)[:MAX_SLIDES]:
                rid = s.get(f"{{{NS['r']}}}id")
                if rid in rels:
                    title = _slide_title(_xml(z, rels[rid][1]))
                    if title:
                        slides.append(title[:200])
            colors: list[str] = []
            fonts: list[str] = []
            try:
                theme = _xml(z, _theme_path(z, rels))
            except KeyError:
                theme = None
            if theme is not None:
                scheme = theme.find(".//a:clrScheme", NS)
                for tag in ("accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "dk2", "lt2"):
                    el = scheme.find(f"a:{tag}", NS) if scheme is not None else None
                    if el is None:
                        continue
                    srgb, sys = el.find("a:srgbClr", NS), el.find("a:sysClr", NS)
                    v = srgb.get("val") if srgb is not None else sys.get("lastClr") if sys is not None else None
                    if v and len(v) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in v):
                        c = "#" + v.upper()
                        if c not in colors:
                            colors.append(c)
                fs = theme.find(".//a:fontScheme", NS)
                for kind in ("majorFont", "minorFont"):
                    for script in ("latin", "ea"):
                        el = fs.find(f"a:{kind}/a:{script}", NS) if fs is not None else None
                        f = (el.get("typeface") or "").strip() if el is not None else ""
                        if f and f not in fonts:
                            fonts.append(f[:100])
            return RefAnalysis(slides=slides, colors=colors[:8], fonts=fonts[:4])
    except Exception:
        log.info("PPTX 분석 실패: 빈 분석으로 저장합니다", exc_info=True)
        return RefAnalysis()


# ---- 보관함 ----

class Store:
    def __init__(self):
        self.items: dict[str, tuple[Reference, bytes]] = {}  # 넣은 순서 유지
        self.seq = 0
        self.lock = threading.Lock()

    def add(self, filename: str, data: bytes) -> Reference:
        name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()[:200]
        ext = _ext(name)
        if ext not in KINDS:
            raise BadType("허용 안 된 파일 형식입니다 (pptx, pdf, docx, png, jpg 만 가능)")
        if len(data) > MAX_BYTES:
            raise TooLarge(f"파일이 너무 큽니다 (최대 {MAX_BYTES // (1024 * 1024)}MB)")
        kind = KINDS[ext]
        analysis = analyze_pptx(data) if kind == "pptx" else RefAnalysis()
        with self.lock:
            self.seq += 1
            ref = Reference(id=f"R{self.seq:03d}", name=name, kind=kind, size=len(data),
                            uploaded_at=datetime.now(timezone.utc).isoformat(), analysis=analysis)
            self.items[ref.id] = (ref, data)
            while len(self.items) > MAX_KEEP:
                del self.items[next(iter(self.items))]
            return ref

    def list(self) -> list[Reference]:
        with self.lock:
            return [r for r, _ in reversed(self.items.values())]

    def get(self, rid: str) -> Reference | None:
        with self.lock:
            v = self.items.get(rid)
            return v[0] if v else None

    def file(self, rid: str) -> tuple[Reference, bytes, str] | None:
        with self.lock:
            v = self.items.get(rid)
            return (v[0], v[1], MEDIA[_ext(v[0].name)]) if v else None

    def delete(self, rid: str) -> bool:
        with self.lock:
            return self.items.pop(rid, None) is not None


_store: Store | None = None
_init = threading.Lock()


def store() -> Store:
    global _store
    with _init:
        if _store is None:
            _store = Store()
        return _store
