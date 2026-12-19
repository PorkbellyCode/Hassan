import io
import zipfile
from urllib.parse import quote

from fastapi.testclient import TestClient

import app.main as m
from app import inquiries as inq
from app import pipeline, references

client = TestClient(m.app)

P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
RELS = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
T = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"


def sp(text, ph=None):
    nv = f'<p:nvPr><p:ph type="{ph}"/></p:nvPr>' if ph else "<p:nvPr/>"
    return f'<p:sp><p:nvSpPr><p:cNvPr id="1" name="s"/><p:cNvSpPr/>{nv}</p:nvSpPr><p:txBody><a:p><a:r><a:t>{text}</a:t></a:r></a:p></p:txBody></p:sp>'


def slide(*shapes):
    return f'<p:sld {P}><p:cSld><p:spTree>{"".join(shapes)}</p:spTree></p:cSld></p:sld>'


def make_pptx(font="맑은 고딕", accent="1F4E79"):
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        # 슬라이드 순서는 sldIdLst(rId3, rId2) 를 따름: 파일 이름 순서와 다름
        f.writestr("ppt/presentation.xml", f'<p:presentation {P}><p:sldIdLst><p:sldId id="256" r:id="rId3"/><p:sldId id="257" r:id="rId2"/>'
                   '<p:sldId id="258" r:id="rId4"/></p:sldIdLst></p:presentation>')
        f.writestr("ppt/_rels/presentation.xml.rels", f'<Relationships {RELS}><Relationship Id="rId1" Type="{T}slideMaster" Target="slideMasters/slideMaster1.xml"/>'
                   f'<Relationship Id="rId2" Type="{T}slide" Target="slides/slide2.xml"/><Relationship Id="rId3" Type="{T}slide" Target="slides/slide1.xml"/>'
                   f'<Relationship Id="rId4" Type="{T}slide" Target="slides/slide3.xml"/></Relationships>')
        f.writestr("ppt/slides/slide1.xml", slide(sp("부제", "subTitle"), sp("회사 소개", "ctrTitle")))
        f.writestr("ppt/slides/slide2.xml", slide(sp("본문 먼저"), sp("제품 &amp; 가격", "title")))
        f.writestr("ppt/slides/slide3.xml", slide())  # 빈 슬라이드는 건너뜀
        f.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", f'<Relationships {RELS}><Relationship Id="rId9" Type="{T}theme" Target="../theme/theme2.xml"/></Relationships>')
        f.writestr("ppt/theme/theme2.xml", f'<a:theme {P}><a:themeElements><a:clrScheme name="x">'
                   '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:dk2><a:srgbClr val="44546a"/></a:dk2><a:lt2><a:sysClr val="window" lastClr="E7E6E6"/></a:lt2>'
                   f'<a:accent1><a:srgbClr val="{accent}"/></a:accent1><a:accent2><a:srgbClr val="1F4E79"/></a:accent2><a:accent3><a:srgbClr val="ED7D31"/></a:accent3>'
                   '</a:clrScheme><a:fontScheme name="f">'
                   f'<a:majorFont><a:latin typeface="{font}"/><a:ea typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Arial"/><a:ea typeface="{font}"/></a:minorFont>'
                   '</a:fontScheme></a:themeElements></a:theme>')
    return z.getvalue()


def fresh(monkeypatch):
    monkeypatch.setattr(m, "_store", inq.MemoryStore())
    monkeypatch.setattr(pipeline, "_work", None)
    monkeypatch.setattr(references, "_store", None)


def up(name, data, ctype="application/octet-stream"):
    return client.post("/api/references", files={"file": (name, data, ctype)})


def test_analyze_pptx():
    a = references.analyze_pptx(make_pptx())
    assert a.slides == ["회사 소개", "제품 & 가격"]
    assert a.colors == ["#1F4E79", "#ED7D31", "#44546A", "#E7E6E6"]
    assert a.fonts == ["맑은 고딕", "Arial"]


def test_broken_pptx_gives_empty_analysis(monkeypatch):
    fresh(monkeypatch)
    assert references.analyze_pptx(b"not a zip").model_dump() == {"slides": [], "colors": [], "fonts": []}
    r = up("깨진.PPTX", b"PK\x03\x04garbage")
    assert r.status_code == 200 and r.json()["kind"] == "pptx" and r.json()["analysis"]["slides"] == []


def test_zip_member_too_large_is_not_analysed(monkeypatch):
    monkeypatch.setattr(references, "MAX_MEMBER", 100)
    assert references.analyze_pptx(make_pptx()).slides == []


def test_upload_list_download_delete(monkeypatch):
    fresh(monkeypatch)
    r = up("C:\\자료\\회사 제안서 양식.pptx", make_pptx())
    assert r.status_code == 200
    ref = r.json()
    assert ref["id"] == "R001" and ref["name"] == "회사 제안서 양식.pptx" and ref["kind"] == "pptx" and ref["size"] > 0
    assert ref["analysis"]["slides"] == ["회사 소개", "제품 & 가격"]
    img = up("logo.JPG", b"\xff\xd8\xff").json()
    assert (img["id"], img["kind"], img["analysis"]) == ("R002", "image", {"slides": [], "colors": [], "fonts": []})
    assert [x["id"] for x in client.get("/api/references").json()["items"]] == ["R002", "R001"]
    d = client.get("/api/references/R001/file")
    assert d.status_code == 200 and d.content == make_pptx()
    assert d.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.presentationml.presentation")
    cd = d.headers["content-disposition"]
    assert cd.startswith("attachment;") and f"filename*=UTF-8''{quote('회사 제안서 양식.pptx', safe='')}" in cd
    assert client.get("/api/references/R002/file").headers["content-type"] == "image/jpeg"
    assert client.delete("/api/references/R001").json() == {"ok": True}
    assert client.delete("/api/references/R001").status_code == 404
    assert client.get("/api/references/R001/file").status_code == 404
    assert [x["id"] for x in client.get("/api/references").json()["items"]] == ["R002"]
    assert up("next.pdf", b"%PDF").json()["id"] == "R003"  # 지운 번호는 다시 안 씀


def test_rejects_bad_type_and_oversize(monkeypatch):
    fresh(monkeypatch)
    assert up("run.exe", b"MZ").status_code == 415
    assert up("noext", b"x").status_code == 415
    monkeypatch.setattr(references, "MAX_BYTES", 10)
    assert up("big.pdf", b"x" * 11).status_code == 413
    assert up("ok.pdf", b"x" * 10).status_code == 200
    assert len(client.get("/api/references").json()["items"]) == 1


def test_keeps_at_most_20(monkeypatch):
    fresh(monkeypatch)
    for i in range(22):
        up(f"{i}.png", b"\x89PNG")
    ids = [x["id"] for x in client.get("/api/references").json()["items"]]
    assert len(ids) == 20 and ids[0] == "R022" and ids[-1] == "R003"


def test_preview_uses_reference_structure_and_escapes_font(monkeypatch):
    fresh(monkeypatch)
    bad_font = 'X";}</style><script>alert(1)</script>'
    ref = up("양식.pptx", make_pptx(font=bad_font.replace("<", "&lt;").replace('"', "&quot;"))).json()
    assert ref["analysis"]["fonts"][0] == bad_font
    p = client.post("/api/proposals", json={"request_id": "s02", "offer_price": 9900, "reference_id": ref["id"]}).json()
    assert p["reference_name"] == "양식.pptx"
    t = client.get(f"/proposals/{p['id']}").text
    style = t[t.index("<style>"):t.index("</style>")]
    assert "<" not in style[1:] and '";' not in style and "color:#1F4E79" in style and 'font-family:"X/stylescriptalert(1)/script"' in style
    assert t.count("<script>") == 0 and "샘플 초안입니다" in t
    assert "회사 소개" in t and "제품 &amp; 가격" in t and t.index("회사 소개") < t.index("제품 &amp; 가격")
    assert "9,900원" in t and "국내 도매몰 A" in t
    assert "부록 · 모은 자료" in t  # 맞는 슬라이드가 없던 자료는 부록으로


def test_preview_ignores_bad_colour(monkeypatch):
    fresh(monkeypatch)
    ref = up("양식.pptx", make_pptx()).json()
    p = client.post("/api/proposals", json={"request_id": "s01", "reference_id": ref["id"]}).json()
    pipeline.work().proposals[p["id"]].snapshot.reference.colors = ["red;}body{display:none"]
    t = client.get(f"/proposals/{p['id']}").text
    assert "display:none" not in t and "#ff4a1c" in t
