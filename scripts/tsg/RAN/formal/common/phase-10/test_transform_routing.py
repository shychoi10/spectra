#!/usr/bin/env python3
"""회의 문서의 실제 파일 형식에 따른 변환 대상 선택을 검사한다.

`03_transform_meeting.py`와 `MeetingPipeline._unconverted_documents`가
확장자 대신 파일 내용을 확인하는지 본다. Word 97-2003 파일의 이름이 `.docx`여도
변환 대상으로 선택해야 하며, 정상 OOXML은 다시 변환하지 않아야 한다.
IRM 암호화 OOXML과 DRM 파일은 지원 변환기로 처리할 수 없는 사유를 남겨야 한다.

RAN1~RAN5의 실제 진입점에 합성 파일을 전달하고 변환기 호출만 대체해,
실제로 변환한 파일과 제외한 파일을 각각 확인한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-10/test_transform_routing.py
"""

import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import types
import zipfile
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]
MEETING = "TSGR_900"

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

# LibreOffice 대역. 받은 파일을 기록하고 `--outdir` 에 `<stem>.docx` 를 LibreOffice 서명으로 쓴다.
FAKE_SOFFICE = """#!/usr/bin/env python3
import sys, zipfile
from pathlib import Path
args = sys.argv[1:]
out = Path(args[args.index("--outdir") + 1])
src = Path(args[-1])
with open(Path(__file__).with_name("calls.log"), "a") as fh:
    fh.write(src.name + "\\n")
with zipfile.ZipFile(out / (src.stem + ".docx"), "w") as zf:
    zf.writestr("[Content_Types].xml", "<Types/>")
    zf.writestr("word/document.xml", "<document/>")
    zf.writestr("docProps/app.xml", "<Properties><Application>LibreOffice/7.3.7.2</Application></Properties>")
"""


def phase10(wg: str) -> Path:
    return PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-10"


def load_transform(wg: str):
    """숫자로 시작하는 WG 진입점 파일을 모듈 경로로 읽는다."""
    path = phase10(wg) / "data-collection" / "03_transform_meeting.py"
    spec = importlib.util.spec_from_file_location(f"p10_transform_{wg}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_pipeline(wg: str):
    """WG 전환 전에 같은 이름의 `core`·`validation` 모듈 캐시를 비운다."""
    for key in [k for k in sys.modules if k.split(".")[0] in ("core", "validation")]:
        del sys.modules[key]
    saved = list(sys.path)
    try:
        path = phase10(wg) / "pipelines" / "meeting_pipeline.py"
        spec = importlib.util.spec_from_file_location(f"p10_pipeline_{wg}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path[:] = saved


# ── 합성 파일 생성 ──────────────────────────────────────────────────────────

def write_ole(path: Path) -> Path:
    """진짜 OLE 복합문서(옛 .doc). 매직 뒤는 변환기만 읽으므로 채우지 않는다."""
    path.write_bytes(OLE_MAGIC + b"\x00" * 512)
    return path


def write_ole_irm(path: Path) -> Path:
    """OLE 형식의 IRM 표본에 암호화 스트림 이름을 UTF-16으로 기록한다."""
    path.write_bytes(OLE_MAGIC + b"\x00" * 504 + "EncryptedPackage".encode("utf-16-le") + b"\x00" * 64)
    return path


def write_drm(path: Path) -> Path:
    """사내 DRM 래퍼. 머리에 상표 문자열이 든다."""
    path.write_bytes(b"\x00NASCA DRM FILE\x00" + b"\x00" * 256)
    return path


def write_ooxml(path: Path, generator: str = "Microsoft Office Word") -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<document/>")
        zf.writestr("docProps/app.xml", f"<Properties><Application>{generator}"
                                        "</Application></Properties>")
    return path


# ── 돌리기 ──────────────────────────────────────────────────────────────────

class Run(types.SimpleNamespace):
    """한 번 돌린 결과: 메트릭 · 표준출력 · 변환기가 받은 파일 이름."""


def run_transform(mod, d: Path) -> Run:
    """가짜 변환기를 끼워 `main` 을 한 번 돌린다. derived 자리는 `d/derived` 다."""
    bin_dir = d / "bin"
    bin_dir.mkdir(exist_ok=True)
    soffice = bin_dir / "soffice"
    if not soffice.exists():
        soffice.write_text(FAKE_SOFFICE)
        soffice.chmod(0o755)
    log = bin_dir / "calls.log"
    before = log.read_text().splitlines() if log.exists() else []

    mod._configure_wg = lambda wg: None
    mod.DERIVED_DIR = d / "derived"
    mod.check_libreoffice = lambda: str(soffice)
    saved = sys.argv
    sys.argv = ["03_transform_meeting.py", MEETING]
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            result = mod.main()
    finally:
        sys.argv = saved
    text = out.getvalue()
    line = next(x for x in text.splitlines() if x.startswith("##METRICS##"))
    after = log.read_text().splitlines() if log.exists() else []
    return Run(metrics=json.loads(line[len("##METRICS##"):]), text=text,
               calls=after[len(before):], exit_code=result)


def docs_dir(d: Path) -> Path:
    docs = d / "derived" / MEETING / "Docs"
    docs.mkdir(parents=True, exist_ok=True)
    return docs


def pending(pmod, d: Path) -> list[str]:
    """파이프라인이 "변환할 것이 남았다"고 보는 파일 이름."""
    # 생성자는 설정 파일과 상태 저장소를 요구한다. 판정이 읽는 것은 derived 자리뿐이므로
    # 그 두 속성만 채운 실제 인스턴스를 쓴다 — 판정 안의 어떤 속성도 시험이 대신 정하지 않는다.
    me = object.__new__(pmod.MeetingPipeline)
    me._config = types.SimpleNamespace(derived_dir=d / "derived")
    me._ftp_folder = MEETING
    return sorted(p.name for p in me._unconverted_documents())


# ── 판정 ────────────────────────────────────────────────────────────────────

RESULTS: list[tuple[str, bool, str]] = []
CACHE: dict[tuple[str, str], object] = {}


def module(kind: str, wg: str):
    if (kind, wg) not in CACHE:
        CACHE[(kind, wg)] = (load_transform if kind == "transform" else load_pipeline)(wg)
    return CACHE[(kind, wg)]


def check(label: str, probe, kind: str = "transform") -> None:
    """다섯 사본 전부에 같은 probe 를 돌리고, 판정이 하나로 모이는지까지 본다."""
    verdicts = {}
    for wg in WGS:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                verdicts[wg] = ("OK", repr(probe(module(kind, wg), Path(tmp))))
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


# ── 변환 단계 ────────────────────────────────────────────────────────────────

def p_ole_named_docx_converted(mod, d):
    """이름만 .docx 인 옛 문서는 변환기로 가고, 원본 옆에 `X.docx.docx` 가 생긴다.

    확장자로 가르면 변환기는 불리지 않고 `already_final` 이 1 로 셈된다.
    """
    docs = docs_dir(d)
    write_ole(docs / "T-0001.docx")
    run = run_transform(mod, d)
    eq(run.calls, ["T-0001.docx"], "변환기가 받은 파일")
    eq(sorted(p.name for p in docs.iterdir()), ["T-0001.docx", "T-0001.docx.docx"], "남은 것")
    eq(run.metrics["already_final"], 0, "변환 불필요로 셈된 수")
    eq(run.metrics["target_occupied"], 0, "배포본과 겹친 자리 수")
    assert "DOC→DOCX 1:1 대응: 1/1" in run.text, "1:1 검증에 들지 않았다"
    return eq(run.metrics["transform_success"], 1, "변환 성공 수")


def p_ole_named_docx_rerun_fixed_point(mod, d):
    """재실행은 변환기를 다시 부르지 않고 이름을 밀지 않는다."""
    docs = docs_dir(d)
    write_ole(docs / "T-0001.docx")
    run_transform(mod, d)
    run = run_transform(mod, d)
    eq(run.calls, [], "재실행에서 변환기가 받은 파일")
    return eq(sorted(p.name for p in docs.iterdir()), ["T-0001.docx", "T-0001.docx.docx"], "남은 것")


def p_unreadable_never_reach_converter(mod, d):
    """IRM · DRM 은 이름이 무엇이든 변환기에 가지 않고, 수와 경로가 기록된다."""
    docs = docs_dir(d)
    write_ole_irm(docs / "T-0002.docx")
    write_drm(docs / "T-0003.docx")
    write_drm(docs / "T-0004.doc")
    run = run_transform(mod, d)
    eq(run.calls, [], "변환기가 받은 파일")
    eq(run.metrics["irm_encrypted"], 1, "IRM 수")
    eq(run.metrics["drm_wrapped"], 2, "DRM 수")
    eq(run.metrics["already_final"], 0, "변환 불필요로 셈된 수")
    for name in ("T-0002.docx", "T-0003.docx", "T-0004.doc"):
        assert f"- Docs/{name}" in run.text, f"{name} 이 기록되지 않았다"
    return eq(sorted(p.name for p in docs.iterdir()), ["T-0002.docx", "T-0003.docx", "T-0004.doc"], "남은 것")


def p_real_docx_untouched(mod, d):
    """대조: 진짜 OOXML .docx 는 변환기에 가지 않고 변환 불필요로 셈된다."""
    docs = docs_dir(d)
    write_ooxml(docs / "T-0005.docx")
    run = run_transform(mod, d)
    eq(run.calls, [], "변환기가 받은 파일")
    return eq(run.metrics["already_final"], 1, "변환 불필요로 셈된 수")


def p_real_doc_still_converted(mod, d):
    """대조: 진짜 OLE .doc 은 그대로 변환기로 가서 `X.docx` 를 얻는다."""
    docs = docs_dir(d)
    write_ole(docs / "T-0006.doc")
    run = run_transform(mod, d)
    eq(run.calls, ["T-0006.doc"], "변환기가 받은 파일")
    return eq(sorted(p.name for p in docs.iterdir()), ["T-0006.doc", "T-0006.docx"], "남은 것")


# ── 파이프라인 판정 ──────────────────────────────────────────────────────────

def p_pending_sees_ole_named_docx(pmod, d):
    """변환물 없는 이름만 .docx 인 옛 문서는 미변환이다. 이름만 보면 0건으로 읽혀 변환 단계가 건너뛰어진다."""
    write_ole(docs_dir(d) / "T-0001.docx")
    return eq(pending(pmod, d), ["T-0001.docx"], "미변환 목록")


def p_pending_clears_after_conversion(pmod, d):
    """변환물(`X.docx.docx`)이 있으면 그 자리는 끝난 일이다."""
    docs = docs_dir(d)
    write_ole(docs / "T-0001.docx")
    write_ooxml(docs / "T-0001.docx.docx", generator="LibreOffice/7.3.7.2")
    return eq(pending(pmod, d), [], "미변환 목록")


def p_pending_keeps_unreadable(pmod, d):
    """IRM · DRM 은 산출이 끝내 생기지 않으므로 미변환으로 남는다 — 변환 단계가 매번 이유를 적는다."""
    docs = docs_dir(d)
    write_ole_irm(docs / "T-0002.docx")
    write_drm(docs / "T-0003.docx")
    return eq(pending(pmod, d), ["T-0002.docx", "T-0003.docx"], "미변환 목록")


def p_pending_ignores_real_docx(pmod, d):
    """대조: 진짜 .docx 와 변환물을 가진 .doc 은 미변환이 아니다."""
    docs = docs_dir(d)
    write_ooxml(docs / "T-0005.docx")
    write_ole(docs / "T-0006.doc")
    write_ooxml(docs / "T-0006.docx", generator="LibreOffice/7.3.7.2")
    return eq(pending(pmod, d), [], "미변환 목록")


def p_task1_source_manifest_sha256(pmod, d):
    """실제 Task1의 선택 manifest 해시와 기존 회의록 MD5 비교 계약을 확인한다."""
    from unittest.mock import patch

    manifest = d / "selection.json"
    payload = json.dumps({"scope": "selected_files", "note": "선택한 파일"},
                         ensure_ascii=False).encode("utf-8")
    manifest.write_bytes(payload)
    wg = pmod.PHASE10_DIR.parent.name
    me = object.__new__(pmod.MeetingPipeline)
    me._config = types.SimpleNamespace(
        wg=wg, source_dir=d / "source", derived_dir=d / "derived",
        source_manifest=manifest)
    me._ftp_folder, me._meeting_id, me._dry_run = MEETING, f"{wg}#900", False
    me._prepare_input_files = lambda: True
    calls = []

    def run_script(path, args, description):
        calls.append((path.name, args))
        if path.name == "01_download_meeting.py":
            assert args[-2:] == ["--source-manifest", str(manifest)]
            return {"scope": "selected_files", "selected_files": 1}
        assert path.name == "02_extract_meeting.py"
        return {}

    me._run_script = run_script
    result = me._task_1_collect()
    digest = result["source_manifest_sha256"]
    assert digest == hashlib.sha256(payload).hexdigest() and len(digest) == 64
    assert result["collection_scope"] == "selected_files"
    assert result["collection"]["selected_files"] == 1
    assert [name for name, _ in calls] == [
        "01_download_meeting.py", "02_extract_meeting.py"]
    assert pmod._file_digest(manifest) == hashlib.md5(payload).hexdigest()

    # 읽기 오류는 기존 helper 계약대로 None이며 해시 값으로 기록하지 않는다.
    with patch.object(Path, "open", side_effect=PermissionError("synthetic read failure")):
        assert pmod._file_digest(manifest) is None
        assert pmod._file_digest(manifest, algorithm="sha256") is None
        assert me._task_1_collect()["source_manifest_sha256"] is None
    manifest.unlink()
    assert pmod._file_digest(manifest) is None
    assert me._task_1_collect()["source_manifest_sha256"] is None
    return "Task1 SHA256 64자리·기존 MD5·읽기 오류 None"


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
    """다른 도구가 만든 옛 변환물은 배포 ZIP 에 없으므로 우리 산출물이다 — 다시 변환하지 않는다."""
    slot = shipped_slot(d, {"R4-2401234.doc": OLE_MAGIC})
    write_ooxml(slot / "R4-2401234.docx", generator="Microsoft Office Word")
    f = write_ole(slot / "R4-2401234.doc")
    return eq(mod.conversion_target(f).name, "R4-2401234.docx", "배포 ZIP 에 없는 다른 도구 서명 .docx 옆 OLE")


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


def output_validation(wg: str = "RAN1", *, include_pipeline: bool = True) -> None:
    """실제 진입점의 기존 산출물 검증·보존·실패 후 재시도를 확인한다."""
    from unittest.mock import patch
    mod = load_transform(wg)

    def record(label, probe):
        try:
            with tempfile.TemporaryDirectory() as temporary:
                probe(Path(temporary))
            RESULTS.append((label, True, ""))
        except Exception as error:
            RESULTS.append((label, False, f"{type(error).__name__}: {error}"))

    def invalid_existing(d, kind):
        docs = docs_dir(d)
        source = write_ole(docs / "source.doc")
        output = docs / "source.docx"
        with zipfile.ZipFile(output, "w", zipfile.ZIP_STORED) as archive:
            archive.writestr("docProps/app.xml", "<Application>LibreOffice</Application>")
            if kind != "missing_body":
                archive.writestr("word/document.xml", b"<broken" if kind == "xml" else b"<document>body</document>")
        if kind == "crc":
            output.write_bytes(output.read_bytes().replace(b">body<", b">Body<", 1))
        before = source.read_bytes(), output.read_bytes()
        run = run_transform(mod, d)
        assert run.exit_code == 1 and run.calls == [] and run.metrics["transform_fail"] == 1
        assert (source.read_bytes(), output.read_bytes()) == before
        assert "1:1 대응: 0/1" in run.text
        write_ooxml(output, generator="LibreOffice")
        run = run_transform(mod, d)
        assert run.exit_code == 0 and run.calls == []
        assert run_transform(mod, d).exit_code == 0 and source.read_bytes() == before[0]

    for kind in ("missing_body", "xml", "crc"):
        record(f"{wg} 기존 {kind} DOCX 보존·실패·유효 복구·재실행", lambda d, k=kind: invalid_existing(d, k))

    def pipeline_validation(d, kind):
        docs = docs_dir(d)
        output = docs / ("slides.pptx" if "ppt" in kind else "source.docx")
        if kind == "derivative":
            write_ole(docs / "source.doc")
        elif kind == "ppt_derivative":
            (docs / "slides.ppt").write_bytes(b"synthetic presentation")
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr("docProps/app.xml", "<Application>LibreOffice</Application>")
        before = {p.name: p.read_bytes() for p in docs.iterdir()}
        pmod = load_pipeline(wg)
        me = object.__new__(pmod.MeetingPipeline)
        me._config = types.SimpleNamespace(wg=wg, source_dir=d / "source", derived_dir=d / "derived")
        me._ftp_folder, me._meeting_id, me._dry_run = MEETING, f"{wg}#900", False
        me._find_final_report = lambda: None
        me._prepare_input_files = lambda: True
        calls = []

        def run_script(path, *args):
            calls.append(path.name)
            if path.name != "03_transform_meeting.py":
                return {}
            run = run_transform(mod, d)
            assert run.calls == []
            return run.metrics if run.exit_code == 0 else None

        me._run_script = run_script
        assert me._task_1_collect() is None
        assert calls == ["01_download_meeting.py", "02_extract_meeting.py", "03_transform_meeting.py"]
        assert {p.name: p.read_bytes() for p in docs.iterdir()} == before
        if "ppt" in kind:
            with zipfile.ZipFile(output, "w") as archive:
                archive.writestr("ppt/presentation.xml", "<presentation/>")
        else:
            write_ooxml(output, generator="LibreOffice")
        for _ in range(2):
            calls.clear()
            assert me._task_1_collect() is not None
            assert calls == ["01_download_meeting.py", "02_extract_meeting.py"]
            assert me._unconverted_documents() == []

    for kind in ("derivative", "standalone", "ppt_derivative", "ppt_standalone"):
        if include_pipeline:
            record(f"{wg} 실제 Task1→변환 {kind} 오류·보존·복구·재실행",
               lambda d, k=kind: pipeline_validation(d, k))

    def nonzip(d):
        source = write_ole(d / "source.doc")
        output = d / "output.docx"
        for data in (b"not a docx", b""):
            output.write_bytes(data)
            with patch.object(mod.subprocess, "Popen", side_effect=AssertionError("converter must stay idle")):
                assert mod.convert_to_docx(source, output, "unused") == mod.OUTCOME_ERROR
            assert output.read_bytes() == data
    record(f"{wg} 기존 비ZIP·빈 DOCX는 변환 없이 오류로 보존", nonzip)

    def empty(d):
        docs_dir(d)
        mod._configure_wg = lambda _: None
        mod.DERIVED_DIR = d / "derived"
        with patch.object(sys, "argv", ["transform", MEETING]), patch.object(mod, "check_libreoffice", return_value="unused"), contextlib.redirect_stdout(io.StringIO()):
            assert mod.main() == 1
        with patch.object(sys, "argv", ["transform", MEETING, "--dry-run"]), contextlib.redirect_stdout(io.StringIO()):
            assert mod.main() is None
    record(f"{wg} 빈 입력은 오류·dry-run은 관측만", empty)

    def docm(d):
        docs = docs_dir(d)
        source = docs / "source.docm"
        with zipfile.ZipFile(source, "w") as archive:
            archive.writestr("word/document.xml", "<broken")
        before = source.read_bytes()
        run = run_transform(mod, d)
        assert run.exit_code == 1 and not (docs / "source.docx").exists()
        assert source.read_bytes() == before and not list(docs.glob("*.part"))
        write_ooxml(source)
        assert run_transform(mod, d).exit_code == 0
        assert run_transform(mod, d).exit_code == 0
    record(f"{wg} DOCM 재포장 전 XML 검사·보존·재시도", docm)

    def ppt(d, mode):
        docs = docs_dir(d)
        source = docs / "slides.ppt"
        source.write_bytes(b"synthetic presentation")
        output = docs / "slides.pptx"
        before = source.read_bytes()
        mod._configure_wg = lambda _: None
        mod.DERIVED_DIR = d / "derived"

        class Converter:
            returncode = 0
            def __init__(self, command, **kwargs):
                self.command = command
            def wait(self, timeout=None):
                if mode == "interrupt":
                    raise KeyboardInterrupt()
                if mode == "timeout":
                    raise subprocess.TimeoutExpired(self.command, timeout)
                target = Path(self.command[self.command.index("--outdir") + 1]) / "slides.pptx"
                if mode == "invalid":
                    target.write_bytes(b"nonempty invalid output")
                else:
                    with zipfile.ZipFile(target, "w") as archive:
                        archive.writestr("ppt/presentation.xml", "<presentation/>")

        def execute():
            with patch.object(sys, "argv", ["transform", MEETING]), patch.object(mod, "check_libreoffice", return_value="unused"), patch.object(mod.subprocess, "Popen", Converter), patch.object(mod, "stop_process_group") as stopped, contextlib.redirect_stdout(io.StringIO()):
                try:
                    result = mod.main()
                except KeyboardInterrupt:
                    result = "interrupted"
                return result, stopped.call_count

        result, stops = execute()
        assert result == ("interrupted" if mode == "interrupt" else 1)
        assert stops == (1 if mode in ("interrupt", "timeout") else 0)
        assert not output.exists() and not list(docs.glob(".loout-ppt-*")) and source.read_bytes() == before
        mode = "valid"
        assert execute()[0] == 0 and mod.valid_pptx(output)
        assert execute()[0] == 0 and source.read_bytes() == before
    for mode in ("invalid", "timeout", "interrupt"):
        record(f"{wg} PPT {mode} 격리·중단 정리·재시도", lambda d, m=mode: ppt(d, m))


def main() -> int:
    RESULTS.clear()
    print("=== 회의 단위 변환 라우팅 반증 시험 (5 WG 사본 동시) ===\n")

    print("[변환 단계]")
    check("이름만 .docx 인 OLE 는 변환기로 가 `X.docx.docx` 를 얻는다", p_ole_named_docx_converted)
    check("재실행은 다시 변환하지 않는다", p_ole_named_docx_rerun_fixed_point)
    check("IRM · DRM 은 변환기로 가지 않고 기록된다", p_unreadable_never_reach_converter)
    check("[대조] 진짜 .docx 는 변환기로 가지 않는다", p_real_docx_untouched)
    check("[대조] 진짜 OLE .doc 은 그대로 변환된다", p_real_doc_still_converted)

    print("[배포 ZIP 출처]")
    check("배포 ZIP 에 없는 다른 도구 변환물 옆에서는 다시 변환하지 않는다", p_prov_unsigned_derivative)
    check("배포 ZIP 의 LibreOffice 서명 배포본 옆에서는 비켜 적는다", p_prov_libreoffice_made_distribution)
    check("안쪽 ZIP 이 풀린 자리는 안쪽 ZIP 이 판정한다", p_prov_nested_archive)
    check("안쪽 ZIP 이 derived 에 없으면 바깥 ZIP 안에서 판정한다", p_prov_nested_archive_gone)
    check("[대조] ZIP 안 보통 폴더는 안쪽 ZIP 으로 읽지 않는다", p_prov_plain_subfolder)
    check("짝 ZIP 의 확장자 대소문자는 판정을 바꾸지 않는다", p_prov_uppercase_zip_extension)
    check("이름만 .zip 인 7-Zip 짝도 구성원으로 판정한다", p_prov_seven_zip_named_zip)
    check("[대조] 짝 ZIP 이 열리지 않으면 서명으로 물러선다", p_prov_unreadable_archive_falls_back)

    print("[파이프라인 판정]")
    check("이름만 .docx 인 OLE 는 미변환으로 보인다", p_pending_sees_ole_named_docx, "pipeline")
    check("변환물이 생기면 미변환에서 빠진다", p_pending_clears_after_conversion, "pipeline")
    check("IRM · DRM 은 미변환으로 남는다", p_pending_keeps_unreadable, "pipeline")
    check("[대조] 진짜 .docx 와 변환된 .doc 은 미변환이 아니다", p_pending_ignores_real_docx, "pipeline")
    check("선택 수집 Task1은 실제 manifest SHA256을 기록한다", p_task1_source_manifest_sha256, "pipeline")
    output_validation()
    output_validation("RAN2")

    print()
    for label, ok, detail in RESULTS:
        print(f"  {'✅' if ok else '❌'} {label}" + (f" — {detail}" if not ok else ""))

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 통과")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
