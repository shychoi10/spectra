#!/usr/bin/env python3
"""
RAN2 Phase-0 Step-6: DOC→DOCX 변환

처리 폴더(`derived`)의 DOC 문서를 LibreOffice headless로 DOCX로 변환한다.
입력 문서는 유지하며 같은 폴더에 변환 결과를 저장한다. 이미 OOXML인 입력은
재변환하지 않고 DOCX 이름으로 연결하거나 복사한다. 기존 DOCX도 유효성을 확인한다.

대상: meetings + change-requests

Usage:
    # 전체 변환
    python3 scripts/tsg/RAN/formal/RAN2/phase-0/transform/01_transform_doc_to_docx.py

    # meetings만
    python3 scripts/tsg/RAN/formal/RAN2/phase-0/transform/01_transform_doc_to_docx.py --target meetings

    # CR만
    python3 scripts/tsg/RAN/formal/RAN2/phase-0/transform/01_transform_doc_to_docx.py --target change-requests
"""

import argparse
import os
import shutil
import signal
import subprocess
import tempfile
import sys
import time
import io
import zipfile
import zlib
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

# Configuration
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from native_word_conversion import publish_validated_conversion, validate_docx  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
from atomic_io import copy_file_atomic, write_json_atomic  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/bootstrap"))
from process_stream import stop_process_group  # noqa: E402
WG = "RAN2"

# 대상별 derived 폴더에서 문서를 읽고 같은 폴더에 변환 결과를 저장한다.
TARGETS = {
    "meetings": PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "meetings" / WG / "derived",
    "change-requests": PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "change-requests" / WG / "derived",
}

# 변환 예산은 문서 구조와 실행 환경에 맞춰 배치별 환경변수로 조정한다.
CONVERT_TIMEOUT_SEC = int(os.environ.get("SPECTRA_DOC_CONVERT_TIMEOUT", "600"))

LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / WG / "phase-0" / "transform"


def link_or_copy(src: Path, dest: Path) -> None:
    """하드링크 또는 복사를 준비한 뒤 한 번에 목적지에 게시한다.

    기존 파일은 교체가 성공할 때까지 유지한다. 같은 inode는 그대로 두며,
    링크를 지원하지 않는 파일시스템에서는 공용 원자적 복사를 사용한다.
    """
    if dest.is_symlink():
        raise ValueError(f"변환 출력은 심볼릭 링크를 사용할 수 없습니다: {dest}")
    if dest.exists() and dest.samefile(src):
        return
    with tempfile.TemporaryDirectory(prefix=".docx-link-", dir=dest.parent) as directory:
        prepared = Path(directory) / dest.name
        try:
            prepared.hardlink_to(src)
        except OSError:
            copy_file_atomic(src, dest)
        else:
            os.replace(prepared, dest)


def check_libreoffice():
    result = subprocess.run(["which", "soffice"], capture_output=True, text=True)
    if result.returncode == 0:
        print(f"LibreOffice: {result.stdout.strip()}")
        return True
    print("[ERROR] LibreOffice not found. Install: sudo apt-get install libreoffice")
    return False


def is_libreoffice_output(docx_path: Path) -> bool:
    """DOCX의 생성 프로그램에 LibreOffice가 기록되어 있는지 반환한다.

    docProps/app.xml을 읽으며, 해당 파일이 없거나 DOCX를 열 수 없으면 False다.
    원본과 변환 결과의 구분에는 먼저 배포 ZIP의 구성원 목록을 사용한다.
    """
    try:
        with zipfile.ZipFile(docx_path) as zf:
            return b"LibreOffice" in zf.read("docProps/app.xml")
    except (KeyError, OSError, zipfile.BadZipFile):
        return False


def seven_zip_member_names(archive: Path) -> frozenset | None:
    """`7z` 이 읽는 압축본의 구성원 파일 이름(폴더 없이, 소문자). 못 읽으면 None."""
    exe = shutil.which("7z") or shutil.which("7za")
    if exe is None:
        return None
    try:
        res = subprocess.run([exe, "l", "-slt", "-ba", str(archive)],
                             capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    out = res.stdout.decode("utf-8", "replace")
    names = {line[7:].replace("\\", "/").rsplit("/", 1)[-1].lower()
             for line in out.splitlines() if line.startswith("Path = ")}
    return frozenset(names) if names else None


@lru_cache(maxsize=64)
def zip_files_in(directory: Path) -> dict:
    """폴더의 ZIP 파일을 소문자 파일명으로 조회하는 사전을 반환한다. 읽기 실패 시 빈 사전이다."""
    try:
        return {p.name.lower(): p for p in directory.iterdir()
                if p.suffix.lower() == ".zip" and p.is_file()}
    except OSError:
        return {}


@lru_cache(maxsize=256)
def archive_member_names(zip_path: Path) -> frozenset | None:
    """배포 ZIP 구성원의 파일 이름(폴더 없이, 소문자). 열리지 않으면 None.

    이름만 `.zip` 이고 내용이 7-Zip 인 배포본이 있다(해제기도 `7z` 로 연다). ZIP 으로
    열리지 않으면 `seven_zip_member_names` 로 넘긴다.

    UTF-8 표시가 없는 구성원 이름은 zipfile 이 cp437 로 읽는다. 해제기가 다른 부호계로
    풀었을 수 있으므로 원래 바이트를 UTF-8 · CP949 · CP932 로도 읽어 함께 넣는다.
    """
    try:
        with zipfile.ZipFile(zip_path) as zf:
            infos = zf.infolist()
    except zipfile.BadZipFile:
        return seven_zip_member_names(zip_path)
    except OSError:
        return None
    return infos_member_names(infos)


def infos_member_names(infos) -> frozenset:
    """ZIP 구성원 목록의 파일 이름(폴더 없이, 소문자). 부호계 처리는 `archive_member_names` 와 같다."""
    names = set()
    for info in infos:
        base = info.filename.rsplit("/", 1)[-1]
        names.add(base.lower())
        if info.flag_bits & 0x800:
            continue
        try:
            raw = base.encode("cp437")
        except UnicodeEncodeError:
            continue
        for enc in ("utf-8", "cp949", "cp932"):
            try:
                names.add(raw.decode(enc).lower())
            except UnicodeDecodeError:
                pass
    return frozenset(names)


@lru_cache(maxsize=256)
def nested_member_names(zip_path: Path, folders: tuple) -> frozenset | None:
    """폴더 경로에 대응하는 중첩 ZIP의 구성원 파일명을 반환한다.

    해제기는 Y.zip을 Y/ 폴더에 푼다. derived에 중첩 ZIP 자체가 없을 때도 원본
    ZIP 안의 <폴더명>.zip을 따라가며 배포 파일 여부를 확인한다. 대응하는 ZIP이
    없는 폴더는 일반 폴더로 취급한다. 바깥 ZIP 목록만으로 중첩 원본을 변환
    결과로 잘못 분류하는 일을 방지한다.

    대응하는 중첩 ZIP이 없으면 빈 집합, 필요한 ZIP을 열 수 없으면 None이다.
    """
    want = [f.lower() + ".zip" for f in folders]
    outer = archive_member_names(zip_path)
    if not outer or not any(w in outer for w in want):
        return frozenset()
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError):
        return None
    opened = [zf]
    try:
        cur = zf
        for w in want:
            hit = next((i for i in cur.infolist()
                        if not i.is_dir() and w in infos_member_names([i])), None)
            if hit is not None:
                cur = zipfile.ZipFile(io.BytesIO(cur.read(hit)))
                opened.append(cur)
        return frozenset() if cur is zf else infos_member_names(cur.infolist())
    except (zipfile.BadZipFile, NotImplementedError, OSError, EOFError, zlib.error):
        return None
    finally:
        for opened_zip in reversed(opened):
            opened_zip.close()


def shipped_in_archive(path: Path) -> bool | None:
    """파일명이 대응하는 배포 ZIP의 구성원 목록에 있는지 반환한다.

    해제기는 `X.zip` 을 같은 자리의 `X/` 폴더로 푼다. 수집 원본 슬롯(`source`)의 ZIP 은
    처리 산출물 슬롯(`derived`)의 같은 상대 위치로, derived 안에서 다시 나온 ZIP 은 그
    옆 폴더로 풀린다. 대응하는 ZIP의 확장자는 대소문자를 구분하지 않는다.
    파일의 상위 폴더를 순서대로 확인하고 처음 찾은 ZIP의 구성원 이름과 비교한다.
    경로에 derived가 없거나 대응하는 ZIP을 찾거나 읽을 수 없으면 None이다.
    """
    parts = path.parts
    if "derived" not in parts:
        return None
    i = len(parts) - 1 - parts[::-1].index("derived")
    derived_root = Path(*parts[:i + 1])
    source_root = Path(*parts[:i]) / "source"
    d = path.parent
    while d != derived_root and derived_root in d.parents:
        rel = d.relative_to(derived_root)
        for archive in (zip_files_in(d.parent).get(d.name.lower() + ".zip"),
                        zip_files_in(source_root / rel.parent).get(rel.name.lower() + ".zip")):
            if archive is not None:
                names = archive_member_names(archive)
                if names is None:
                    return None
                if path.name.lower() in names:
                    return True
                inner = nested_member_names(archive, path.parent.relative_to(d).parts)
                if inner is None:
                    return None
                return path.name.lower() in inner
        d = d.parent
    return None


def is_own_derivative(docx_path: Path) -> bool:
    """배포 ZIP의 구성원 여부를 바탕으로 DOCX가 변환 결과인지 판정한다.

    배포 ZIP에 이름이 있으면 원본, 없으면 변환 결과로 분류한다. ZIP으로 확인할
    수 없는 경우에만 생성 프로그램의 LibreOffice 표기를 보조 근거로 사용한다.
    기고자가 LibreOffice로 작성한 원본도 있으므로 생성 프로그램만으로 우선
    판정하지 않는다.
    """
    shipped = shipped_in_archive(docx_path)
    if shipped is None:
        return is_libreoffice_output(docx_path)
    return not shipped


def is_ooxml(path: Path) -> bool:
    """ZIP 내부에 word/document.xml이 있는 OOXML 문서인지 확인한다.

    확장자가 DOC여도 내용이 이미 OOXML이면 재변환 대신 DOCX 이름으로 연결하거나
    복사한다. 먼저 ZIP의 시작 바이트를 검사하므로 일반 OLE 문서는 ZIP으로 열지
    않는다. DOCX 전체 유효성 검사는 저장 경계의 validate_docx가 담당한다.
    """
    try:
        with path.open("rb") as fh:
            if fh.read(2) != b"PK":
                return False
        with zipfile.ZipFile(path) as zf:
            return "word/document.xml" in zf.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def is_drm_wrapped(path: Path) -> bool:
    """파일 앞부분에 지원 대상 DRM 식별자가 있는지 확인한다.

    인식한 DRM 파일은 변환 대상에서 제외하고 미변환 목록에 남긴다. 보호된 바이트를
    일반 텍스트로 변환한 결과가 정상 본문으로 사용되는 일을 방지한다.
    """
    try:
        with path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        return False
    return b"NASCA" in head or head.startswith(b"%TSD-")


def stale_drm_derivatives(path: Path) -> list[Path]:
    """DRM 파일 옆에 남아 있는 이전 LibreOffice 변환 결과 후보를 반환한다.

    DOCX 이름 두 가지를 확인하며 입력 자체와 같은 파일은 제외한다.
    is_own_derivative와 LibreOffice 생성 프로그램 검사를 모두 통과한 파일만
    반환한다. 실제 삭제는 transform_target에서 수행한다.
    """
    found = []
    for cand in (path.with_suffix(".docx"), Path(str(path) + ".docx")):
        if (cand != path and cand.is_file() and not cand.samefile(path)
                and is_own_derivative(cand) and is_libreoffice_output(cand)):
            found.append(cand)
    return found


OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def ole_named_docx(path: Path) -> str | None:
    """OLE 문서를 감지하고 암호화 OOXML인지 일반 Word 변환 대상인지 구분한다.

    기고자가 Word 97-2003 문서를 `.docx` 이름으로 올리는 일이 있다. 확장자로 가르면 이
    파일은 이미 목적 형식으로 셈되어 변환기에 가지 않고, 하류 파서는 ZIP 이 아니라서 열지
    못한다. 이 함수는 확장자 대신 파일 시작 바이트와 스트림 이름을 확인한다.

    EncryptedPackage가 있는 암호화(IRM) OOXML은 변환기에 보내지 않는다.

    돌려주는 값: "word97" 변환 대상 · "irm" 열 수 없음 · None OLE 가 아님.
    """
    try:
        with path.open("rb") as fh:
            if fh.read(8) != OLE_MAGIC:
                return None
            marker = "EncryptedPackage".encode("utf-16-le")
            tail = b""
            while block := fh.read(io.DEFAULT_BUFFER_SIZE):
                window = tail + block
                if marker in window:
                    return "irm"
                tail = window[-(len(marker) - 1):]
    except OSError:
        return None
    return "word97"


def needs_conversion(path: Path) -> bool:
    """미변환 여부를 확인할 DOC 및 OLE·DRM 형식 DOCX인지 반환한다.

    IRM·DRM 형식 DOCX도 True다. 실제 변환기에 보내지 않은 파일까지
    unconverted_docs에서 확인할 수 있도록 검사 대상에 포함한다.
    """
    suffix = path.suffix.lower()
    if suffix == ".doc":
        return True
    return suffix == ".docx" and (is_drm_wrapped(path) or ole_named_docx(path) is not None)


def conversion_target(doc_path: Path) -> Path:
    """원본과 같은 디렉터리에서 사용할 변환 결과 경로를 반환한다.

    같은 이름의 DOCX가 변환 결과로 판정되지 않으면(`is_own_derivative`) 별도
    원본으로 취급한다. 그 파일을 덮어쓰지 않도록 확장자를 추가한다
    (`X.doc` -> `X.doc.docx`).

    이름만 .docx 인 옛 문서(`ole_named_docx`)는 그 이름을 원본 자신이 차지하고 있다.
    원본 파일을 유지하도록 확장자를 추가한다
    (`X.docx` -> `X.docx.docx`).

    내용이 이미 OOXML 인 `.doc` 은 변환이 아니라 이름만 붙이는 일이다(`is_ooxml`).
    대상이 기존 변환 결과라면 원본 OOXML 바이트로 교체할 수 있는 경로를 반환한다.
    대상이 배포 원본이면 별개의 문서로 유지하고 확장자를 추가한다.

    OOXML 입력과 대상이 이미 같은 파일이면 같은 경로를 반환한다. 재실행 때
    확장자가 불필요하게 추가되지 않도록 하는 조건이다.

    이 함수는 경로만 선택한다. 이전 실행이 덮어쓴 원본 복구나 중복 결과 삭제는
    수행하지 않는다. ZIP 구성원 이름이 같아도 바이트가 달라졌을 수 있으므로
    이전 결과의 복구 여부는 원본 ZIP과 별도로 대조해야 한다.
    """
    stem_target = doc_path.parent / (doc_path.stem + ".docx")
    if is_ooxml(doc_path):
        if not stem_target.exists():
            return stem_target
        if stem_target.samefile(doc_path):
            return stem_target
        if is_own_derivative(stem_target):
            return stem_target
        return doc_path.parent / (doc_path.name + ".docx")
    if stem_target.exists() and not is_own_derivative(stem_target):
        return doc_path.parent / (doc_path.name + ".docx")
    return stem_target

def unconverted_docs(derived_dir: Path) -> list[Path]:
    """변환 대상 중 결과 경로가 존재하지 않는 파일을 반환한다.

    DRM·IRM처럼 변환기에 보내지 않은 입력도 포함한다. 작업을 제출하지 않았다는
    이유만으로 미변환 문서가 없다고 판정하지 않는다. 결과의 내용 검증과는 별개다.
    """
    return [f for f in derived_dir.rglob("*")
            if f.is_file() and needs_conversion(f)
            and not conversion_target(f).exists()]


def convert_doc_to_docx(doc_path: Path, output_file: Path) -> dict:
    """Convert one document, retaining its outcome and cleaning owned resources."""
    profile_dir = out_dir = None
    try:
        output_file.parent.mkdir(parents=True, exist_ok=True)
        if output_file.exists() and output_file.stat().st_size > 0:
            validate_docx(output_file)
            return {'success': True, 'file': str(doc_path), 'skipped': True}
        profile_dir = Path(tempfile.mkdtemp(prefix="lo_RAN2_"))
        out_dir = Path(tempfile.mkdtemp(prefix="loout_RAN2_"))
        cmd = ['soffice', '--headless', f'-env:UserInstallation=file://{profile_dir}',
               '--convert-to', 'docx', '--outdir', str(out_dir), str(doc_path)]
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, start_new_session=(os.name == 'posix'))
        try:
            _, stderr = process.communicate(timeout=CONVERT_TIMEOUT_SEC)
        except subprocess.TimeoutExpired:
            stop_process_group(process)
            return {'success': False, 'file': str(doc_path),
                    'error': f"Timeout ({CONVERT_TIMEOUT_SEC}s)", 'timeout': True}
        except BaseException:
            stop_process_group(process)
            raise
        produced = out_dir / (doc_path.stem + '.docx')
        if process.returncode != 0:
            return {'success': False, 'file': str(doc_path),
                    'error': stderr.strip() if stderr else 'Unknown error'}
        if not produced.exists() or produced.stat().st_size == 0:
            return {'success': False, 'file': str(doc_path), 'error': 'Output file not created'}
        publish_validated_conversion(produced, output_file, doc_path,
                                     soffice="soffice", timeout=CONVERT_TIMEOUT_SEC)
        return {'success': True, 'file': str(doc_path)}
    except Exception as exc:
        return {'success': False, 'file': str(doc_path), 'error': f"Exception: {exc}"}
    finally:
        for owned_dir in (out_dir, profile_dir):
            if owned_dir is not None:
                shutil.rmtree(owned_dir, ignore_errors=True)


def copy_docx(docx_path: Path, output_file: Path) -> dict:
    """유효한 DOCX를 결과 경로에 연결하거나 복사한다.

    대상이 입력 자신이거나 배포 원본이면 유효성을 확인하고 유지한다. 기존 대상이
    이 단계의 LibreOffice 변환 결과로 판정될 때만 원본 바이트로 교체한다.
    """
    try:
        validate_docx(docx_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        if output_file.exists():
            # 변환 결과 판정과 LibreOffice 생성 프로그램 검사를 모두 통과한 대상만 교체한다.
            if output_file.samefile(docx_path) or not (is_own_derivative(output_file)
                                                      and is_libreoffice_output(output_file)):
                validate_docx(output_file)
                return {"success": True, "file": str(docx_path), "skipped": True}
        link_or_copy(docx_path, output_file)
        return {"success": True, "file": str(docx_path), "copied": True}
    except Exception as e:
        return {"success": False, "file": str(docx_path), "error": str(e)}

def process_file(file_info: tuple) -> dict:
    file_path, output_file, file_type = file_info
    if file_type == "docx":
        return copy_docx(file_path, output_file)
    elif file_type == "doc":
        return convert_doc_to_docx(file_path, output_file)
    return {"success": False, "file": str(file_path), "error": f"Unknown: {file_type}"}


def transform_target(target_name: str, derived_dir: Path, max_workers: int = 4) -> dict:
    """하나의 대상(meetings 또는 change-requests) 변환."""
    print(f"\n{'='*70}")
    print(f"[{WG}] {target_name} DOC→DOCX 변환")
    print(f"{'='*70}")
    print(f"  슬롯: {derived_dir} (제자리 변환)")

    if not derived_dir.is_dir():
        print(f"  [WARN] 디렉토리 없음: {derived_dir}")
        return {"target": target_name, "total": 0,
                "unconverted_doc": 0, "slot_missing": True}

    # 변환 대상 수집
    doc_items = []
    docx_paths = []
    drm_wrapped = []
    irm_encrypted = []
    for file_path in sorted(derived_dir.rglob("*")):
        if not file_path.is_file():
            continue
        suffix = file_path.suffix.lower()
        if suffix not in [".doc", ".docx"]:
            continue
        if suffix == ".doc":
            if is_drm_wrapped(file_path):
                drm_wrapped.append(file_path)
                continue
            output_file = conversion_target(file_path)
            kind = "docx" if is_ooxml(file_path) else "doc"
            doc_items.append((file_path, output_file, kind))
        elif is_drm_wrapped(file_path):
            drm_wrapped.append(file_path)
        elif (ole := ole_named_docx(file_path)) == "irm":
            irm_encrypted.append(file_path)
        elif ole == "word97":
            # 확장자는 DOCX이지만 내용은 OLE다. conversion_target은 원본 보존을 위해
            # 결과에 확장자를 추가한다(X.docx -> X.docx.docx).
            doc_items.append((file_path, conversion_target(file_path), "doc"))
        else:
            docx_paths.append(file_path)

    # 이전 DRM 변환 결과는 일반 DOCX 처리 목록에서 제외한 뒤 삭제한다.
    drm_stale = sorted({s for p in drm_wrapped for s in stale_drm_derivatives(p)})
    docx_paths = [p for p in docx_paths if p not in set(drm_stale)]
    for stale in drm_stale:
        stale.unlink()

    # DOC 작업의 결과 경로에 있는 DOCX는 별도 작업으로 제출하지 않는다.
    # 두 워커가 같은 파일을 읽고 교체하면서 발생하는 경쟁을 방지한다.
    claimed = {out for _, out, _ in doc_items}
    files_to_process = doc_items + [
        (p, p, "docx") for p in docx_paths if p not in claimed
    ]

    if drm_wrapped:
        print(f"  DRM 래퍼 — 변환 대상에서 제외: {len(drm_wrapped)}건")
    if drm_stale:
        print(f"  DRM 래퍼의 옛 변환물 — 코퍼스에서 지움: {len(drm_stale)}건")
    if irm_encrypted:
        print(f"  암호화(IRM) OOXML — 변환 대상에서 제외: {len(irm_encrypted)}건")

    doc_count = sum(1 for _, _, t in files_to_process if t == "doc")
    docx_count = sum(1 for _, _, t in files_to_process if t == "docx")
    print(f"  .doc 변환 대상: {doc_count}")
    print(f"  .docx 복사 대상: {docx_count}")
    print(f"  총 파일: {len(files_to_process)}")

    stats = {
        "target": target_name, "total": len(files_to_process),
        "doc_converted": 0, "docx_copied": 0, "skipped": 0,
        "errors": [], "timeouts": [],
        "drm_wrapped": [str(p) for p in drm_wrapped],
        "drm_stale_removed": [str(p) for p in drm_stale],
        "irm_encrypted": [str(p) for p in irm_encrypted],
    }

    start = time.time()
    completed = 0

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process_file, fi): fi for fi in files_to_process}
        for future in as_completed(futures):
            result = future.result()
            completed += 1

            if result["success"]:
                if result.get("skipped"):
                    stats["skipped"] += 1
                elif result.get("copied"):
                    stats["docx_copied"] += 1
                else:
                    stats["doc_converted"] += 1
            else:
                if result.get("timeout"):
                    stats["timeouts"].append(result["file"])
                else:
                    stats["errors"].append({"file": result["file"], "error": result.get("error", "")})

            if completed % 500 == 0:
                elapsed = time.time() - start
                rate = completed / elapsed if elapsed > 0 else 0
                eta = (len(files_to_process) - completed) / rate if rate > 0 else 0
                print(f"    {completed}/{len(files_to_process)} "
                      f"({completed*100//len(files_to_process)}%) | "
                      f"{rate:.1f} files/s | ETA {eta/60:.1f}min")

    elapsed = time.time() - start
    stats["elapsed_min"] = elapsed / 60

    print(f"\n  결과: 변환 {stats['doc_converted']}, 복사 {stats['docx_copied']}, "
          f"스킵 {stats['skipped']}, 에러 {len(stats['errors'])}, "
          f"타임아웃 {len(stats['timeouts'])}")
    print(f"  소요: {elapsed/60:.1f}분")

    if stats["errors"]:
        print("  에러 상위 5건:")
        for e in stats["errors"][:5]:
            print(f"    {Path(e['file']).name}: {e['error'][:60]}")

    # 원본 DOC는 변환 뒤에도 유지된다. 남은 DOC 수 대신 변환 결과 경로가
    # 없는 문서 수를 기록하고 main에서 성공 여부를 판정한다.
    unconverted = unconverted_docs(derived_dir)
    stats["unconverted_doc"] = len(unconverted)
    if unconverted:
        print(f"  [WARN] 변환물 없는 옛 형식 문서: {len(unconverted)}건")
        for f in unconverted[:10]:
            print(f"    - {f.relative_to(derived_dir)}")
        if len(unconverted) > 10:
            print(f"    ... 외 {len(unconverted) - 10}건")
    else:
        print("  변환물 없는 옛 형식 문서: 0건")

    return stats


def main():
    parser = argparse.ArgumentParser(description=f"{WG} Phase-0 Step-6: DOC→DOCX 변환")
    parser.add_argument("--target", choices=["meetings", "change-requests", "all"], default="all")
    parser.add_argument("--workers", type=int, default=4, help="병렬 워커 수 (기본: 4)")
    args = parser.parse_args()
    if args.workers <= 0:
        parser.error("--workers는 양의 정수여야 합니다")

    print("=" * 70)
    print(f"{WG} Phase-0 Step-6: DOC→DOCX Transform")
    print(f"시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Workers: {args.workers}")
    print("=" * 70)

    targets = list(TARGETS.keys()) if args.target == "all" else [args.target]
    invalid = [TARGETS[name] for name in targets
               if not TARGETS[name].is_dir()
               or not any(path.is_file() and path.suffix.lower() in {".doc", ".docx"}
                          for path in TARGETS[name].rglob("*"))]
    if invalid:
        for path in invalid:
            print(f"[ERROR] 선택한 입력 디렉토리에 DOC/DOCX 문서가 필요합니다: {path}")
        return 1
    if not check_libreoffice():
        return 1

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    all_stats = []

    for target_name in targets:
        stats = transform_target(target_name, TARGETS[target_name], args.workers)
        all_stats.append(stats)

    # 통계 저장
    stats_file = LOG_DIR / f"transform_stats_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    write_json_atomic(stats_file, all_stats)

    print(f"\n{'='*70}")
    print(f"통계 저장: {stats_file}")
    print(f"{'='*70}")

    return 1 if any(row.get("errors", 0) or row.get("timeouts", 0)
                       or row.get("unconverted_doc", 0) or row.get("slot_missing", False)
                       for row in all_stats) else 0


if __name__ == "__main__":
    raise SystemExit(main())
