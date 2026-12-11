"""`docx_text.repair_tag_balance`의 XML 태그 복구와 문서 열기, 읽을 수 없는 파일의 거절 사유를 검사한다.

합성 XML과 python-docx로 만든 합성 문서를 사용한다. 파일은 검사 후 삭제되는 임시 폴더에만
작성하며 실제 코퍼스는 변경하지 않는다.

사용:
    python3 scripts/tsg/RAN/formal/common/phase-6/test_package_repair.py
"""
import io
import sys
import zipfile
from pathlib import Path

from lxml import etree

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/tsg/RAN/formal/common"))
import docx_text  # noqa: E402

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = f'xmlns:w="{W}"'


def parses(raw: bytes) -> bool:
    try:
        etree.fromstring(raw)
    except etree.XMLSyntaxError:
        return False
    return True


def texts(raw: bytes) -> list[str]:
    return [t.text or "" for t in etree.fromstring(raw).iter(f"{{{W}}}t")]


ORPHAN = (f'<w:p {NS}><w:pPr><w:rPr></w:ins></w:rPr></w:pPr>'
          '<w:r><w:t>a</w:t></w:r></w:p>').encode()
SKIPPED = (f'<w:body {NS}><w:p><w:hyperlink w:anchor="x"><w:del w:id="1"><w:r><w:t>a</w:t></w:r>'
           '<w:ins w:id="2"><w:r><w:t>b</w:t></w:r></w:ins><w:r><w:t>c</w:t></w:r></w:hyperlink></w:p>'
           '<w:p><w:r><w:t>d &amp; e</w:t></w:r></w:p></w:body>').encode()
BOTH = SKIPPED.replace(b"<w:p><w:r><w:t>d", b"<w:p></w:del><w:r><w:t>d")
WHOLE = (f'<w:p {NS}><w:r><w:t>a</w:t></w:r></w:p>').encode()


def cases():
    yield "합성 XML 셋은 엄격한 해석기가 거절한다", not any(map(parses, (ORPHAN, SKIPPED, BOTH)))

    fixed, n = docx_text.repair_tag_balance(ORPHAN)
    yield "짝 없는 닫는 태그만 뺀다", (parses(fixed), n, texts(fixed)) == (True, 1, ["a"])

    fixed, n = docx_text.repair_tag_balance(SKIPPED)
    yield "건너뛴 요소를 바깥 요소의 닫는 태그 앞에서 닫는다", (
        parses(fixed) and n == 1 and b"<w:t>c</w:t></w:r></w:del></w:hyperlink>" in fixed)
    yield "글 · 차례는 그대로다", texts(fixed) == ["a", "b", "c", "d & e"]
    root = etree.fromstring(fixed)
    dels = root.findall(f".//{{{W}}}del")
    yield "닫은 w:del 은 w:hyperlink 안에 머문다", (
        len(dels) == 1 and dels[0].getparent().tag == f"{{{W}}}hyperlink")

    fixed, n = docx_text.repair_tag_balance(BOTH)
    yield "두 결함이 함께 있어도 고친다", (parses(fixed), n, texts(fixed)) == (True, 2, ["a", "b", "c", "d & e"])

    rec = etree.fromstring(SKIPPED, etree.XMLParser(recover=True))
    yield "판별력: 해석기 복구 모드는 고장 자리 뒤의 엔티티 글자를 잃는다", (
        [t.text for t in rec.iter(f"{{{W}}}t")][-1] == "d  e")

    fixed, n = docx_text.repair_tag_balance(WHOLE)
    yield "온전한 XML 은 바꾸지 않는다", (fixed, n) == (WHOLE, 0)

    yield from open_cases()
    yield from reason_cases()
    yield from encoded_relationship_cases()


def encoded_relationship_cases():
    """ZIP 부품 이름은 URI 인코딩된 관계 대상을 실제 파일 이름으로 푼다."""
    import tempfile
    from unittest.mock import patch
    import ole_equation

    rels = (b'<Relationships><Relationship Id="image" Type="urn:test/image" '
            b'Target="media/equation%20one.emf"/>'
            b'<Relationship Id="ole" Type="urn:test/oleObject" '
            b'Target="/word/embeddings/equation%20one.bin"/>'
            b'<Relationship Id="external" Type="urn:test/image" '
            b'TargetMode="External" Target="https://example.invalid/equation.emf"/>'
            b'</Relationships>')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "encoded.docx"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("word/_rels/document.xml.rels", rels)
            z.writestr("word/media/equation one.emf", b"synthetic image")
            z.writestr("word/embeddings/equation one.bin", b"synthetic OLE")
        with patch.object(docx_text, "equation_image_data", return_value=True) as classify:
            found = docx_text.equation_images(path)
            yield "URI 인코딩된 그림 관계는 수식 그림으로 판정한다", found("image")
            yield "외부 그림 관계는 패키지 부품으로 읽지 않는다", not found("external") and classify.call_count == 1
        observed = {}

        def annotate(_root, blob):
            observed.update({rid: blob(rid) for rid in ("image", "ole", "external", "missing")})
            return 0

        with zipfile.ZipFile(path) as z, patch.object(ole_equation, "annotate", side_effect=annotate):
            docx_text._equation_part(z, "word/document.xml", WHOLE)
        yield "수식 주석도 상대 · 절대 URI 인코딩 관계를 같은 부품으로 푼다", observed == {
            "image": b"synthetic image", "ole": b"synthetic OLE", "external": None, "missing": None}


def synthetic_docx(body_xml: bytes) -> io.BytesIO:
    from docx import Document
    buf = io.BytesIO()
    Document().save(buf)
    buf.seek(0)
    out = io.BytesIO()
    with zipfile.ZipFile(buf) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "word/document.xml":
                head = data[:data.index(b"<w:body>")]
                data = head + body_xml + b"</w:document>"
            dst.writestr(info, data)
    out.seek(0)
    return out


def open_cases():
    import tempfile
    body = SKIPPED.replace(f"<w:body {NS}>".encode(), b"<w:body>")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "R9-9990001.docx"
        path.write_bytes(synthetic_docx(body).getvalue())
        from docx import Document
        try:
            Document(str(path))
            rejected = False
        except etree.XMLSyntaxError:
            rejected = True
        yield "판별력: python-docx 는 합성 문서를 거절한다", rejected
        before = docx_text.REPAIRED_OPENED
        doc = docx_text.open_document(path)
        got = [docx_text.paragraph_text(p._p, deleted=docx_text.KEEP) for p in doc.paragraphs]
        yield "open_document 가 고쳐 연다", docx_text.REPAIRED_OPENED == before + 1
        yield "고쳐 연 문서의 글(삭제 표시 포함)", got == ["abc", "d & e"]
        for wg in WGS:
            root = load_lib(wg)._load_part(path, "word/document.xml")
            got = [t.text for t in root.iter(f"{{{W}}}t")] if root is not None else None
            yield f"{wg} phase-6 `_load_part` 가 고쳐 읽는다(복구 모드를 거치지 않는다)", (
                got == ["a", "b", "c", "d & e"] and len(root.findall(f".//{{{W}}}del")) == 1)


OLE = bytes.fromhex("d0cf11e0a1b11ae1")


def reason_cases():
    """ZIP 으로 열리지 않는 파일은 내용에 따른 사유를 달고 거절된다."""
    import tempfile
    whole = synthetic_docx(WHOLE.replace(f"<w:body {NS}>".encode(), b"<w:body>")).getvalue()
    samples = [
        ("빈 파일", b"", "빈 파일"),
        ("이름만 .docx 인 Word 97-2003", OLE + bytes(64), "변환 대상"),
        ("IRM 암호화", OLE + "EncryptedPackage".encode("utf-16-le"), "IRM"),
        ("%TSD-Header 머리 DRM", b"%TSD-Header-###%" + bytes(64), "DRM"),
        ("NASCA 머리 DRM", b"<## NASCA DRM FILE" + bytes(64), "DRM"),
        ("중간에서 끊긴 ZIP", whole[:len(whole) // 2], "중앙 디렉토리"),
        ("그 밖의 바이트", b"\x01\x02 not a document", "Word 문서 형식이 아님"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        for why, data, want in samples:
            path = Path(tmp) / "R9-9990002.docx"
            path.write_bytes(data)
            try:
                docx_text.open_document(path)
                got = None
            except ValueError as e:
                got = str(e)
            except Exception as e:  # noqa: BLE001
                got = f"{type(e).__name__}: {e}"
            yield f"거절 사유 — {why}", got is not None and want in got
        path = Path(tmp) / "R9-9990003.docx"
        path.write_bytes(whole)
        yield "온전한 문서에는 사유가 없다", docx_text._unreadable_reason(path) is None


WGS = ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5")


def load_lib(wg: str):
    import importlib.util
    live = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-6/tdoc-parser"
    sys.path.insert(0, str(live))
    try:
        spec = importlib.util.spec_from_file_location(f"parse_tdoc_lib_{wg}", live / "parse_tdoc_lib.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(live))
    return mod


def main() -> int:
    fails = total = 0
    for why, ok in cases():
        total += 1
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'} {why}")
    print(f"{total - fails}/{total} 통과")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
