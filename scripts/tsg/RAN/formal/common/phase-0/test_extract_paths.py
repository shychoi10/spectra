#!/usr/bin/env python3
"""phase-0 추출 · 재다운로드가 함께 쓰는 `extract_paths` 를 합성 자료로 시험한다.

붙드는 결함: 다시 받은 원본을 크기로만 판정해 앞부분만 받은 ZIP 을 성공으로 세는 것.
`zip_is_whole` 은 끝 표지와 중앙 디렉토리를 요구하고, 항목 CRC 는 보지 않는다(서버
원본부터 CRC 가 틀린 문서를 끝없이 다시 받지 않게). 산출물을 만들지 않는다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-0/test_extract_paths.py
"""
import io
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "extract"))
import extract_paths as ep  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def whole_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("D-0001.docx", bytes(range(256)) * 64)
    return buf.getvalue()


def main() -> int:
    data = whole_zip()
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        cases = {
            "온전한 ZIP": (data, True),
            "앞부분만 받은 ZIP": (data[: len(data) // 2], False),
            "0바이트": (b"", False),
            "ZIP 이 아님": (b"<## NASCA DRM FILE" + bytes(64), False),
        }
        # 로컬 헤더와 중앙 디렉토리의 CRC 값만 같은 값으로 바꾼다.
        # 파일명·압축 스트림·목록은 온전하므로 CRC만 판별하는 대조 표본이다.
        crc_bad = bytearray(data)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.infolist()[0]
        crc_bad[info.header_offset + 14] ^= 0x01
        central_offset = data.index(b"PK\x01\x02")
        crc_bad[central_offset + 16] ^= 0x01
        cases["CRC 만 틀린 ZIP"] = (bytes(crc_bad), True)
        for label, (blob, want) in cases.items():
            f = d / f"{len(RESULTS)}.zip"
            f.write_bytes(blob)
            got = ep.zip_is_whole(f)
            check(f"zip_is_whole: {label}", got is want, f"got={got} want={want}")
        with zipfile.ZipFile(d / f"{len(RESULTS) - 1}.zip") as z:
            check("표본 판별력: CRC 틀린 표본은 testzip 에서 걸린다", z.testzip() is not None)

    src = ep.CORPUS_FORMAL / "meetings/RAN9/source/TSGR9_900/Docs/R9-9990001.zip"
    want = ep.CORPUS_FORMAL / "meetings/RAN9/derived/TSGR9_900/Docs/R9-9990001"
    check("derived_dir_of: source → derived", ep.derived_dir_of(src) == want, str(ep.derived_dir_of(src)))
    rel = src.relative_to(ep.WORKSPACE_ROOT)
    check("derived_dir_of: 저장소 상대 경로", ep.derived_dir_of(rel) == want, str(ep.derived_dir_of(rel)))
    nested = want / "inner.zip"
    check("derived_dir_of: derived 안 중첩 ZIP 은 제자리", ep.derived_dir_of(nested) == want / "inner")
    out = Path("/nonexistent/x/a.zip")
    check("derived_dir_of: 코퍼스 밖은 제자리", ep.derived_dir_of(out) == out.parent / "a")

    fails = [r for r in RESULTS if not r[1]]
    for label, ok, detail in RESULTS:
        if not ok:
            print(f"FAIL {label}: {detail}")
    print(f"{len(RESULTS) - len(fails)}/{len(RESULTS)} 통과")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
