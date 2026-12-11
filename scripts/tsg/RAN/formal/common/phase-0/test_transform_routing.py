#!/usr/bin/env python3
"""실제 파일 형식에 따라 문서 복사와 변환을 선택하는지 검사한다.

`01_transform_doc_to_docx.py`의 `is_ooxml`은 확장자 대신 파일 내용을 확인한다.
이름이 `.doc`인 정상 OOXML은 원본 바이트를 복사하고, OLE 형식의 `.doc`는
변환기로 처리해야 한다. 정상 OOXML을 다시 변환하면 원본 바이트가 바뀌고,
변환이 중단될 경우 후속 파서가 읽을 산출물도 생성되지 않을 수 있다.

RAN1~RAN5의 실제 진입점에 합성 파일을 전달해 복사·변환 선택과 실패 처리를
각각 확인한다. 공유 구현의 존재와 별개로 각 WG 진입점의 실제 호출 결과를 검사한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-0/test_transform_routing.py
"""

import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def load(wg: str):
    """숫자로 시작하는 WG 진입점 파일을 모듈 경로로 읽는다."""
    path = (PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-0" /
            "transform" / "01_transform_doc_to_docx.py")
    name = f"transform_{wg}"
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod          # 자식 프로세스가 fork 로 그대로 물려받는다
    spec.loader.exec_module(mod)
    return mod


# ── 합성 입력 파일 ──────────────────────────────────────────────────────────

def write_ole(path: Path) -> Path:
    """진짜 OLE 복합문서(옛 .doc). 매직 뒤는 변환기만 읽으므로 채우지 않는다."""
    path.write_bytes(OLE_MAGIC + b"\x00" * 512)
    return path


def write_ooxml(path: Path, generator: str | None = None) -> Path:
    """OOXML 워드 문서. 이름은 호출자가 정한다 — 그것이 이 시험의 요점이다."""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<document/>")
        if generator:
            zf.writestr("docProps/app.xml", f"<Properties><Application>{generator}"
                                            "</Application></Properties>")
    return path


def write_xlsx(path: Path) -> Path:
    """PK 로 시작하는 OOXML 이지만 워드가 아니다. 매직만 보면 넘어가는 자리."""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/workbook.xml", "<workbook/>")
    return path


def write_drm(path: Path, flavor: str = "NASCA") -> Path:
    """기고자 사내 DRM 으로 감싼 파일. 머리만 진짜와 같게 둔다."""
    head = b"<## NASCA DRM FILE - VER1.00 ##>" if flavor == "NASCA" else b"%TSD-Header-##"
    path.write_bytes(head + bytes(range(256)) * 40)
    return path


def write_rtf(path: Path) -> Path:
    """이름은 .doc 이나 내용이 RTF. CFB 도 ZIP 도 아니지만 Word 가 읽는 형식이다."""
    path.write_bytes(rb"{\rtf1\ansi\deff0 {\fonttbl{\f0 Times;}}3GPP TSG-RAN\par}")
    return path


# ── 판정 ────────────────────────────────────────────────────────────────────

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, probe) -> None:
    """다섯 사본 전부에 같은 probe 를 돌리고, 판정이 하나로 모이는지까지 본다."""
    verdicts = {}
    for wg in WGS:
        mod = load(wg)
        with tempfile.TemporaryDirectory() as tmp:
            try:
                verdicts[wg] = ("OK", repr(probe(mod, Path(tmp))))
            except AssertionError as e:
                verdicts[wg] = ("FAIL", str(e))
            except Exception as e:                     # 시험 자체가 깨진 경우
                verdicts[wg] = ("ERROR", f"{type(e).__name__}: {e}")

    bad = {wg: v for wg, (s, v) in verdicts.items() if s != "OK"}
    seen = {v for s, v in verdicts.values() if s == "OK"}
    if bad:
        detail = " · ".join(f"{wg}: {msg}" for wg, msg in list(bad.items())[:2])
        RESULTS.append((label, False, detail))
    elif len(seen) > 1:
        RESULTS.append((label, False, f"사본끼리 어긋남: {sorted(seen)}"))
    else:
        RESULTS.append((label, True, str(next(iter(seen), ""))[:60]))


def eq(actual, expected, what: str):
    assert actual == expected, f"{what} — 기대 {expected}, 실제 {actual}"
    return expected


# ── 내용 대 이름 (양방향) ────────────────────────────────────────────────────

def p_ooxml_named_doc(mod, d):
    f = write_ooxml(d / "R4-2401234.doc")
    return eq(mod.is_ooxml(f), True, "이름만 .doc 인 OOXML")


def p_real_ole(mod, d):
    f = write_ole(d / "R4-2401234.doc")
    return eq(mod.is_ooxml(f), False, "진짜 OLE .doc")


def p_not_word(mod, d):
    f = write_xlsx(d / "R4-2401234.doc")
    return eq(mod.is_ooxml(f), False, "PK 지만 워드가 아닌 것")


def p_empty(mod, d):
    f = d / "R4-2401234.doc"
    f.write_bytes(b"")
    return eq(mod.is_ooxml(f), False, "0바이트")


def p_truncated(mod, d):
    """PK 로 시작하지만 중앙 디렉토리가 없는 잘린 파일."""
    f = d / "R4-2401234.doc"
    f.write_bytes(b"PK\x03\x04" + b"\x00" * 64)
    return eq(mod.is_ooxml(f), False, "잘린 ZIP")


# ── 산출 이름 (원본을 가리지 않는가) ─────────────────────────────────────────

def p_target_ooxml(mod, d):
    """빈 자리면 올바른 이름을 그대로 쓴다. 기고자가 확장자를 잘못 붙였을 뿐이다."""
    f = write_ooxml(d / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.docx", "빈 자리 OOXML 의 산출 이름")


def p_target_ole(mod, d):
    f = write_ole(d / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.docx", "OLE 자리의 산출 이름")


def p_target_ole_beside_distribution(mod, d):
    """배포 ZIP 에 .doc 과 .docx 가 함께 온 자리 — 파생물이 원본을 덮으면 안 된다."""
    write_ooxml(d / "R4-2401234.docx", generator="Microsoft Office Word")
    f = write_ole(d / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.doc.docx", "배포본 옆 OLE")


def p_target_ole_beside_own_output(mod, d):
    """우리 산출물 옆이면 이름은 그대로여야 한다. 아니면 실행마다 이름이 밀린다."""
    write_ooxml(d / "R4-2401234.docx", generator="LibreOffice")
    f = write_ole(d / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.docx", "자기 산출물 옆 OLE")


def p_target_ooxml_beside_distribution(mod, d):
    """이름만 .doc 인 문서와 진짜 .docx 가 나란히 있는 자리 — 둘 다 남아야 한다."""
    write_ooxml(d / "R4-2401234.docx", generator="Microsoft Office Word")
    f = write_ooxml(d / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.doc.docx", "배포본 옆 OOXML-이름 .doc")


def p_rerun_stable(mod, d):
    """두 번 돌려도 산출이 하나여야 한다. 이름이 밀리면 재실행마다 사본이 는다."""
    f = write_ooxml(d / "R4-2401234.doc")
    first = mod.conversion_target(f)
    mod.copy_docx(f, first)
    second = mod.conversion_target(f)
    assert second == first, f"재실행에서 이름이 밀림 — {first.name} → {second.name}"
    r = mod.copy_docx(f, second)
    assert r.get("skipped"), f"재실행이 다시 씀 — {r}"
    made = sorted(p.name for p in d.iterdir())
    return eq(made, ["R4-2401234.doc", "R4-2401234.docx"], "재실행 뒤 남은 것")


def p_target_ooxml_beside_own_output(mod, d):
    """우리 재인코딩본이 그 이름을 차지한 자리 — 원본 바이트가 되찾아야 한다.

    배포본 옆(`p_target_ooxml_beside_distribution`)과 반대 방향이다. 두 경우가 같은
    답을 내면 판별기는 '누구 것이냐'를 실제로는 보고 있지 않은 것이다.
    """
    write_ooxml(d / "R4-2401234.docx", generator="LibreOffice")
    f = write_ooxml(d / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.docx", "자기 재인코딩본 옆 OOXML")


def p_reclaim_replaces_own_reencode(mod, d):
    """되찾기가 이름 계산에서 그치지 않고 실제로 바이트를 바꾸는가."""
    write_ooxml(d / "R4-2401234.docx", generator="LibreOffice")
    f = write_ooxml(d / "R4-2401234.doc")
    mod.copy_docx(f, mod.conversion_target(f))
    assert (d / "R4-2401234.docx").samefile(f), "이름만 맞고 재인코딩본이 그대로 남았다"
    made = sorted(p.name for p in d.iterdir())
    assert made == ["R4-2401234.doc", "R4-2401234.docx"], f"남은 것 {made}"
    r = mod.copy_docx(f, mod.conversion_target(f))
    return eq(bool(r.get("skipped")), True, "되찾은 자리를 다시 씀")


def p_copy_docx_never_deletes_distribution(mod, d):
    """되찾기 갈래를 `copy_docx` 에 직접 물어본다.

    `conversion_target` 이 배포본 자리를 미리 비켜 주므로 파이프라인을 타고서는 이
    갈래에 닿지 않는다 — 닿지 않는 보호는 있어도 반증되지 않는다(R45). 그래서 여기서만
    목표 이름을 손으로 넘겨 배포본을 직접 겨눈다. 지우면 원본이 트리에서 사라진다.
    """
    dist = write_ooxml(d / "R4-2401234.docx", generator="Microsoft Office Word")
    before = dist.read_bytes()
    f = write_ooxml(d / "R4-2401234.doc")
    r = mod.copy_docx(f, dist)
    assert dist.exists() and dist.read_bytes() == before, "배포본을 지우고 그 위에 걸었다"
    return eq(bool(r.get("skipped")), True, "배포본 자리를 건너뛰었는가")


def p_reclaim_spares_distribution(mod, d):
    """대조: 배포본은 되찾기의 대상이 아니다. 지우면 원본이 사라진다."""
    dist = write_ooxml(d / "R4-2401234.docx", generator="Microsoft Office Word")
    before = dist.read_bytes()
    f = write_ooxml(d / "R4-2401234.doc")
    mod.copy_docx(f, mod.conversion_target(f))
    assert (d / "R4-2401234.docx").read_bytes() == before, "배포본을 덮어썼다"
    made = sorted(p.name for p in d.iterdir())
    return eq(made, ["R4-2401234.doc", "R4-2401234.doc.docx", "R4-2401234.docx"],
              "배포본 옆에 비켜 적은 뒤 남은 것")


# ── 배포 ZIP 출처 (생성기 서명이 아니라 구성원 여부) ─────────────────────────

def shipped_slot(d: Path, members: dict) -> Path:
    """`derived/M/Docs/R4-2401234/` 와 그 짝 `source/M/Docs/R4-2401234.zip` 을 만든다."""
    slot = d / "derived" / "M" / "Docs" / "R4-2401234"
    slot.mkdir(parents=True)
    src = d / "source" / "M" / "Docs"
    src.mkdir(parents=True)
    with zipfile.ZipFile(src / "R4-2401234.zip", "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return slot


def p_prov_unsigned_derivative(mod, d):
    """서명 없는 옛 변환물은 배포 ZIP 에 없으므로 우리 산출물이다 — 다시 변환하지 않는다."""
    slot = shipped_slot(d, {"R4-2401234.doc": OLE_MAGIC})
    write_ooxml(slot / "R4-2401234.docx", generator=None)
    f = write_ole(slot / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.docx", "배포 ZIP 에 없는 무서명 .docx 옆 OLE")


def p_prov_libreoffice_made_distribution(mod, d):
    """기고자가 LibreOffice 로 만든 배포본은 배포 ZIP 의 구성원이다 — 비켜 적는다."""
    slot = shipped_slot(d, {"R4-2401234.doc": OLE_MAGIC, "R4-2401234.docx": b"PK"})
    write_ooxml(slot / "R4-2401234.docx", generator="LibreOffice")
    f = write_ole(slot / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.doc.docx", "배포 ZIP 의 LibreOffice 서명 .docx 옆 OLE")


def p_prov_nested_archive(mod, d):
    """derived 안에서 다시 나온 ZIP 이 그 옆 폴더로 풀린 자리는 그 ZIP 이 판정한다."""
    slot = shipped_slot(d, {"inner.zip": b"PK"})
    with zipfile.ZipFile(slot / "inner.zip", "w") as zf:
        zf.writestr("R4-2401234.doc", OLE_MAGIC)
        zf.writestr("R4-2401234.docx", b"PK")
    inner = slot / "inner"
    inner.mkdir()
    write_ooxml(inner / "R4-2401234.docx", generator="LibreOffice")
    f = write_ole(inner / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.doc.docx", "안쪽 ZIP 의 구성원 옆 OLE")


def p_prov_nested_archive_gone(mod, d):
    """안쪽 ZIP 이 derived 에 남지 않은 자리는 바깥 ZIP 안의 안쪽 ZIP 으로 내려가 판정한다.

    바깥 ZIP 의 구성원 목록만 보면 안쪽 배포본이 우리 산출물로 읽혀 변환물이 그 이름을 덮는다.
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("R4-2401234.doc", OLE_MAGIC)
        zf.writestr("R4-2401234.docx", b"PK")
    slot = shipped_slot(d, {"inner.zip": buf.getvalue()})
    inner = slot / "inner"
    inner.mkdir()
    write_ooxml(inner / "R4-2401234.docx", generator="LibreOffice")
    f = write_ole(inner / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.doc.docx", "지워진 안쪽 ZIP 의 구성원 옆 OLE")


def p_prov_plain_subfolder(mod, d):
    """[대조] ZIP 안의 보통 폴더는 안쪽 ZIP 이 아니다 — 배포되지 않은 .docx 는 우리 산출물이다."""
    slot = shipped_slot(d, {"sub/R4-2401234.doc": OLE_MAGIC})
    sub = slot / "sub"
    sub.mkdir()
    write_ooxml(sub / "R4-2401234.docx", generator="LibreOffice")
    f = write_ole(sub / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.docx", "ZIP 안 보통 폴더의 OLE")


def p_prov_uppercase_zip_extension(mod, d):
    """짝 ZIP 의 확장자가 `.ZIP` 이어도 구성원 여부로 판정한다(서명으로 물러서지 않는다)."""
    slot = shipped_slot(d, {"R4-2401234.doc": OLE_MAGIC, "R4-2401234.docx": b"PK"})
    src = d / "source" / "M" / "Docs"
    (src / "R4-2401234.zip").rename(src / "R4-2401234.ZIP")
    write_ooxml(slot / "R4-2401234.docx", generator="LibreOffice")
    f = write_ole(slot / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.doc.docx", "`.ZIP` 짝의 LibreOffice 서명 구성원 옆 OLE")


def p_prov_seven_zip_named_zip(mod, d):
    """이름만 `.zip` 인 7-Zip 배포본도 구성원 여부로 판정한다."""
    exe = shutil.which("7z") or shutil.which("7za")
    assert exe, "7z 실행 파일 없음 — 이 시험을 돌릴 수 없다"
    slot = shipped_slot(d, {})
    stage = d / "stage"
    stage.mkdir()
    (stage / "R4-2401234.doc").write_bytes(OLE_MAGIC)
    (stage / "R4-2401234.docx").write_bytes(b"PK")
    archive = d / "source" / "M" / "Docs" / "R4-2401234.zip"
    archive.unlink()
    subprocess.run([exe, "a", "-t7z", str(archive), str(stage / "R4-2401234.doc"),
                    str(stage / "R4-2401234.docx")], capture_output=True, check=True)
    write_ooxml(slot / "R4-2401234.docx", generator="LibreOffice")
    f = write_ole(slot / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.doc.docx", "7-Zip 짝의 LibreOffice 서명 구성원 옆 OLE")


def p_prov_unreadable_archive_falls_back(mod, d):
    """[대조] 짝 ZIP 이 열리지 않으면 서명으로 물러선다."""
    slot = shipped_slot(d, {})
    (d / "source" / "M" / "Docs" / "R4-2401234.zip").write_bytes(b"PK\x03\x04" + bytes(32))
    write_ooxml(slot / "R4-2401234.docx", generator="LibreOffice")
    f = write_ole(slot / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.docx", "열리지 않는 짝 ZIP 옆 LibreOffice 서명")


def p_prov_reclaim_spares_libreoffice_distribution(mod, d):
    """`copy_docx` 가 배포 ZIP 의 LibreOffice 서명 배포본을 직접 받아도 지우지 않는다."""
    slot = shipped_slot(d, {"R4-2401234.doc": b"PK", "R4-2401234.docx": b"PK"})
    dist = write_ooxml(slot / "R4-2401234.docx", generator="LibreOffice")
    before = dist.read_bytes()
    f = write_ooxml(slot / "R4-2401234.doc")
    r = mod.copy_docx(f, dist)
    assert dist.read_bytes() == before, "배포본을 지우고 그 위에 걸었다"
    return eq(bool(r.get("skipped")), True, "배포본 자리를 건너뛰었는가")


# ── 파이프라인 (라우팅 줄까지 포함) ──────────────────────────────────────────

def run_without_converter(mod, d, derived, label, workers=1):
    """soffice 를 찾을 수 없게 둔 채 한 자리를 돌린다. 변환기로 간 일감은 반드시 실패로 남는다."""
    saved = os.environ.get("PATH", "")
    os.environ["PATH"] = str(d / "빈-PATH")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return mod.transform_target(label, derived, workers)
    finally:
        os.environ["PATH"] = saved


def p_pipeline_no_converter(mod, d):
    """이름만 .doc 인 문서는 변환기 없이도 산출을 얻는다.

    `PATH` 를 비워 soffice 를 찾을 수 없게 두고 돌린다. 라우팅이 확장자로 갈랐다면
    이 자리는 변환기로 가서 실패로 남고, 내용으로 갈랐다면 복사로 끝난다 — 결정량
    (`unconverted_doc`)이 두 경우를 가른다.
    """
    derived = d / "derived"
    (derived / "TSGR4_100" / "Docs").mkdir(parents=True)
    write_ooxml(derived / "TSGR4_100" / "Docs" / "R4-2401234.doc")
    write_ooxml(derived / "TSGR4_100" / "Docs" / "R4-2405678.doc")
    write_ooxml(derived / "TSGR4_100" / "Docs" / "R4-2409999.docx",
                generator="Microsoft Office Word")

    stats = run_without_converter(mod, d, derived, "시험", 2)

    assert stats["unconverted_doc"] == 0, \
        f"변환물 없는 .doc {stats['unconverted_doc']}건 — 라우팅이 변환기로 보냈다"
    assert not stats["errors"], f"에러 {len(stats['errors'])}건 — {stats['errors'][:1]}"
    docs = derived / "TSGR4_100" / "Docs"
    for stem in ("R4-2401234", "R4-2405678"):
        assert (docs / f"{stem}.docx").exists(), f"{stem}.docx 없음"
        assert (docs / f"{stem}.docx").samefile(docs / f"{stem}.doc"), \
            f"{stem}.docx 가 원본이 아니다 — 변환기를 거쳤다"
        assert not (docs / f"{stem}.doc.docx").exists(), \
            f"{stem}.doc.docx 까지 생겨 폴더에 후보가 둘이다"
    # 진짜 .docx 는 이미 제자리에 있으므로 건너뛴다 — 복사로 끝나는 것은 두 자리다.
    assert stats["skipped"] == 1, f"제자리 .docx 를 다시 씀 — skipped={stats['skipped']}"
    return eq(stats["docx_copied"], 2, "복사로 끝난 수")


def p_pipeline_ole_routes_to_converter(mod, d):
    """대조: 진짜 OLE 는 변환기로 가야 한다.

    같은 조건에서 soffice 를 찾을 수 없으면 이 자리는 반드시 실패로 남는다. 남지
    않는다면 판별기가 OLE 를 docx 로 오인해 복사한 것이고, 그 산출은 열리지 않는다.
    """
    derived = d / "derived"
    (derived / "TSGR4_100" / "Docs").mkdir(parents=True)
    write_ole(derived / "TSGR4_100" / "Docs" / "R4-2401234.doc")

    stats = run_without_converter(mod, d, derived, "대조")

    assert stats["docx_copied"] == 0, "OLE 를 복사 경로로 보냈다 — 산출이 열리지 않는다"
    assert stats["unconverted_doc"] == 1, \
        f"변환기가 없는데 변환물이 생겼다 — unconverted_doc={stats['unconverted_doc']}"
    return eq(len(stats["errors"]) + len(stats["timeouts"]), 1, "변환 시도 실패 수")


def p_claimed_docx_not_enqueued(mod, d):
    """산출 자리를 claim 당한 `.docx` 는 따로 일감이 되지 않는다.

    제자리 처리라 한 항목의 산출 자리가 다른 항목의 입력 자리다. `X.doc` 이
    `X.docx` 를 되찾는 자리에서 그 `.docx` 를 따로 보내면, 한 워커가 비우는 자리를
    다른 워커가 읽어 `[Errno 2]` 또는 `SameFileError` 가 난다 — 파일은 옳게 끝나므로
    아무도 들여다보지 않는 실패다. 결정량은 **에러 0 이면서 되찾기가 성립**이다.
    워커를 여럿 두어야 경합이 재현되므로 넉넉히 준다.
    """
    derived = d / "derived"
    docs = derived / "TSGR4_100" / "Docs"
    docs.mkdir(parents=True)
    for stem in ("R4-2401234", "R4-2405678", "R4-2409999"):
        write_ooxml(docs / f"{stem}.doc")
        write_ooxml(docs / f"{stem}.docx", generator="LibreOffice/7.3.7.2")

    stats = run_without_converter(mod, d, derived, "경합", 8)

    assert not stats["errors"], \
        f"경합으로 남은 거짓 실패 {len(stats['errors'])}건 — {stats['errors'][:1]}"
    for stem in ("R4-2401234", "R4-2405678", "R4-2409999"):
        assert (docs / f"{stem}.docx").samefile(docs / f"{stem}.doc"), \
            f"{stem}: 원본이 이름을 되찾지 못했다"
    # 세 쌍은 세 일감이다 — 여섯이면 `.docx` 를 따로 보낸 것이다.
    return eq(stats["total"], 3, "일감 수")


def p_drm_never_reaches_converter(mod, d):
    """DRM 래퍼는 변환기로 가지 않는다.

    LibreOffice 는 이 컨테이너 앞에서 멈추지 않는다 — 열지 못한 바이트를 텍스트로
    옮겨 적고 종료코드 0 으로 끝내므로, 이름도 크기도 정상인 `.docx` 가 남고 그 안은
    DRM 헤더를 UTF-16 으로 읽은 글자 수만 자다. 실패가 성공한 산출물의 모습으로
    남는 자리라 계수는 아무 말도 하지 못한다.

    결정량은 **일감 수 0** 이다. soffice 가 없는데도 오류가 나지 않아야 하며(보내지
    않았으므로), 그 자리는 미변환으로 남아 원장이 이유를 적을 수 있어야 한다.
    """
    derived = d / "derived"
    docs = derived / "TSGR4_100" / "Docs"
    docs.mkdir(parents=True)
    write_drm(docs / "R4-2401234.doc", "NASCA")
    write_drm(docs / "R4-2405678.doc", "TSD")

    stats = run_without_converter(mod, d, derived, "DRM")

    assert not stats["errors"] and not stats["timeouts"], \
        "변환기로 보냈다 — 열리지 않는 것에 예산을 쓴다"
    for stem in ("R4-2401234", "R4-2405678"):
        assert not (docs / f"{stem}.docx").exists(), \
            f"{stem}: 열지 못한 것의 산출물이 남았다"
    eq(len(stats["drm_wrapped"]), 2, "DRM 기록 수")
    assert stats["unconverted_doc"] == 2, \
        f"미변환으로 남지 않았다 — unconverted_doc={stats['unconverted_doc']}"
    return eq(stats["total"], 0, "일감 수")


def p_rtf_still_reaches_converter(mod, d):
    """대조: CFB 도 ZIP 도 아니지만 Word 가 읽는 것은 그대로 변환기로 간다.

    `.doc` 이름의 RTF 가 그렇다. "머리가 OLE 가 아니다"를 그대로 배제 규칙으로 쓰면
    이 자리가 함께 잘려 멀쩡한 문서가 코퍼스에서 빠진다 — 배제는 DRM 래퍼에만
    걸려야 한다. soffice 가 없으면 이 자리는 반드시 실패로 남는다.
    """
    derived = d / "derived"
    docs = derived / "TSGR4_100" / "Docs"
    docs.mkdir(parents=True)
    write_rtf(docs / "R4-2409999.doc")

    stats = run_without_converter(mod, d, derived, "대조")

    assert not stats["drm_wrapped"], "RTF 를 DRM 으로 오인해 배제했다"
    eq(len(stats["errors"]) + len(stats["timeouts"]), 1, "변환 시도 실패 수")
    return eq(stats["total"], 1, "일감 수")


def write_ole_irm(path: Path) -> Path:
    """암호화(IRM)된 OOXML 을 담은 OLE 그릇. 디렉토리 항목에 스트림 이름이 UTF-16 으로 든다."""
    path.write_bytes(OLE_MAGIC + b"\x00" * 504 + "EncryptedPackage".encode("utf-16-le") + b"\x00" * 64)
    return path


def p_ole_named_docx_routes_to_converter(mod, d):
    """이름만 .docx 인 옛 문서는 변환기로 간다.

    확장자로 가르면 이 자리는 복사(제자리 건너뜀)로 끝나 일감이 성공으로 셈되고, 하류 파서는
    ZIP 이 아니라서 열지 못한다. 변환기가 없을 때 실패로 남아야 변환기로 보낸 것이다.
    """
    derived = d / "derived"
    docs = derived / "TSGR4_100" / "Docs"
    docs.mkdir(parents=True)
    f = write_ole(docs / "R4-2401234.docx")
    eq(mod.conversion_target(f).name, "R4-2401234.docx.docx", "원본이 이름을 차지한 자리의 산출 이름")
    stats = run_without_converter(mod, d, derived, "OLE-이름 .docx")
    assert stats["skipped"] == 0 and stats["docx_copied"] == 0, \
        f"복사 경로로 보냈다 — skipped={stats['skipped']} copied={stats['docx_copied']}"
    eq(len(stats["errors"]) + len(stats["timeouts"]), 1, "변환 시도 실패 수")
    return eq(stats["unconverted_doc"], 1, "미변환으로 남은 수")


def p_ole_named_docx_converted_is_fixed_point(mod, d):
    """변환본(`X.docx.docx`)이 있으면 그 자리는 끝난 일이다 — 재실행이 다시 변환하거나 이름을 밀지 않는다."""
    derived = d / "derived"
    docs = derived / "TSGR4_100" / "Docs"
    docs.mkdir(parents=True)
    write_ole(docs / "R4-2401234.docx")
    write_ooxml(docs / "R4-2401234.docx.docx", generator="LibreOffice/7.3.7.2")
    stats = run_without_converter(mod, d, derived, "재실행")
    assert not stats["errors"] and not stats["timeouts"], f"다시 변환하려 했다 — {stats['errors'][:1]}"
    eq(stats["unconverted_doc"], 0, "미변환 수")
    made = sorted(p.name for p in docs.iterdir())
    eq(made, ["R4-2401234.docx", "R4-2401234.docx.docx"], "남은 것")
    # 변환본은 OLE 원본이 claim 한 자리라 따로 일감이 되지 않는다.
    return eq(stats["total"], 1, "일감 수")


def p_irm_docx_never_reaches_converter(mod, d):
    """암호화(IRM) OOXML 은 변환기에 가지 않고, 미변환으로 남아 이유가 기록된다."""
    derived = d / "derived"
    docs = derived / "TSGR4_100" / "Docs"
    docs.mkdir(parents=True)
    write_ole_irm(docs / "R4-2401234.docx")
    stats = run_without_converter(mod, d, derived, "IRM")
    assert not stats["errors"] and not stats["timeouts"], "변환기로 보냈다"
    eq(len(stats["irm_encrypted"]), 1, "IRM 기록 수")
    eq(stats["unconverted_doc"], 1, "미변환으로 남은 수")
    return eq(stats["total"], 0, "일감 수")


def p_drm_docx_never_reaches_converter(mod, d):
    """DRM 래퍼가 .docx 이름을 달고 와도 변환기에 가지 않고 미변환으로 남는다."""
    derived = d / "derived"
    docs = derived / "TSGR4_100" / "Docs"
    docs.mkdir(parents=True)
    write_drm(docs / "R4-2401234.docx", "NASCA")
    stats = run_without_converter(mod, d, derived, "DRM-.docx")
    assert not stats["errors"] and not stats["timeouts"], "변환기로 보냈다"
    eq(len(stats["drm_wrapped"]), 1, "DRM 기록 수")
    eq(stats["unconverted_doc"], 1, "미변환으로 남은 수")
    return eq(stats["total"], 0, "일감 수")


def p_real_docx_not_counted_unconverted(mod, d):
    """대조: 진짜 OOXML .docx 는 변환 대상이 아니다. 판정이 확장자만 보면 이 자리도 미변환으로 셈된다."""
    derived = d / "derived"
    docs = derived / "TSGR4_100" / "Docs"
    docs.mkdir(parents=True)
    write_ooxml(docs / "R4-2401234.docx", generator="Microsoft Office Word")
    eq(mod.ole_named_docx(docs / "R4-2401234.docx"), None, "OOXML 의 OLE 판정")
    stats = run_without_converter(mod, d, derived, "대조")
    eq(stats["unconverted_doc"], 0, "미변환 수")
    return eq(stats["skipped"], 1, "제자리 건너뜀 수")


def main() -> int:
    print("=== 변환 라우팅 반증 시험 (5 WG 사본 동시) ===\n")

    print("[내용 대 이름]")
    check("이름만 .doc 인 OOXML 을 내용으로 알아본다", p_ooxml_named_doc)
    check("진짜 OLE .doc 는 OOXML 이 아니다", p_real_ole)
    check("PK 지만 워드가 아닌 것은 넘어가지 않는다", p_not_word)
    check("0바이트는 문서가 아니다", p_empty)
    check("잘린 ZIP 은 문서가 아니다", p_truncated)

    print("\n[산출 이름]")
    check("OOXML 이름 .doc 의 산출은 원본을 가리지 않는다", p_target_ooxml)
    check("OLE .doc 의 산출은 stem 이름을 쓴다", p_target_ole)
    check("배포본 옆 OLE 는 확장자를 겹쳐 적는다", p_target_ole_beside_distribution)
    check("자기 산출물 옆 OLE 는 이름이 그대로다", p_target_ole_beside_own_output)
    check("배포본 옆 OOXML-이름 .doc 도 겹쳐 적는다", p_target_ooxml_beside_distribution)
    check("자기 재인코딩본 옆이면 원본이 이름을 되찾는다", p_target_ooxml_beside_own_output)
    check("재실행해도 산출이 하나다", p_rerun_stable)

    print("\n[되찾기]")
    check("재인코딩본을 원본 바이트로 바꾼다", p_reclaim_replaces_own_reencode)
    check("[대조] 배포본은 건드리지 않는다", p_reclaim_spares_distribution)
    check("[대조] copy_docx 는 배포본을 직접 받아도 지우지 않는다",
          p_copy_docx_never_deletes_distribution)

    print("\n[배포 ZIP 출처]")
    check("배포 ZIP 에 없는 무서명 변환물 옆에서는 다시 변환하지 않는다", p_prov_unsigned_derivative)
    check("배포 ZIP 의 LibreOffice 서명 배포본 옆에서는 비켜 적는다", p_prov_libreoffice_made_distribution)
    check("안쪽 ZIP 이 풀린 자리는 안쪽 ZIP 이 판정한다", p_prov_nested_archive)
    check("안쪽 ZIP 이 derived 에 없으면 바깥 ZIP 안에서 판정한다", p_prov_nested_archive_gone)
    check("[대조] ZIP 안 보통 폴더는 안쪽 ZIP 으로 읽지 않는다", p_prov_plain_subfolder)
    check("짝 ZIP 의 확장자 대소문자는 판정을 바꾸지 않는다", p_prov_uppercase_zip_extension)
    check("이름만 .zip 인 7-Zip 짝도 구성원으로 판정한다", p_prov_seven_zip_named_zip)
    check("[대조] 짝 ZIP 이 열리지 않으면 서명으로 물러선다", p_prov_unreadable_archive_falls_back)
    check("copy_docx 는 LibreOffice 서명 배포본도 지우지 않는다",
          p_prov_reclaim_spares_libreoffice_distribution)

    print("\n[파이프라인]")
    check("이름만 .doc 인 문서는 변환기 없이 산출을 얻는다", p_pipeline_no_converter)
    check("[대조] 진짜 OLE 는 변환기로 간다", p_pipeline_ole_routes_to_converter)
    check("claim 당한 .docx 는 따로 일감이 되지 않는다", p_claimed_docx_not_enqueued)
    check("DRM 래퍼는 변환기로 가지 않는다", p_drm_never_reaches_converter)
    check("[대조] .doc 이름의 RTF 는 그대로 변환기로 간다", p_rtf_still_reaches_converter)

    print("\n[이름만 .docx 인 옛 문서]")
    check("이름만 .docx 인 OLE 는 변환기로 간다", p_ole_named_docx_routes_to_converter)
    check("변환본이 있으면 재실행이 다시 변환하지 않는다", p_ole_named_docx_converted_is_fixed_point)
    check("암호화(IRM) .docx 는 변환기로 가지 않고 미변환으로 남는다", p_irm_docx_never_reaches_converter)
    check("DRM 래퍼 .docx 는 변환기로 가지 않고 미변환으로 남는다", p_drm_docx_never_reaches_converter)
    check("[대조] 진짜 .docx 는 미변환으로 셈되지 않는다", p_real_docx_not_counted_unconverted)

    print()
    for label, ok, detail in RESULTS:
        print(f"  {'✅' if ok else '❌'} {label}" + (f" — {detail}" if not ok else ""))

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 통과")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
