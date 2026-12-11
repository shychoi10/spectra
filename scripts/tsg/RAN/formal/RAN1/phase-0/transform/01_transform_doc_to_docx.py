#!/usr/bin/env python3
"""Phase-0 Step-6: RAN1 derived 디렉토리의 DOC/DOCX를 처리한다.
CR은 Rel-* 디렉토리별로, 회의 문서는 meetings/derived 전체를 한 번 처리한다.
과거 스크립트 통합 때 회의 문서 변환 호출이 빠져 .doc 입력이 남은 이력이 있다.

기본 8개 프로세스로 처리하며 기존 DOCX는 검증 후 재사용한다.
파일당 제한 시간은 SPECTRA_DOC_CONVERT_TIMEOUT으로 설정한다.
OOXML은 복사 또는 링크하고, 변환이 필요한 문서는 LibreOffice로 변환한다."""

import argparse
import os
import sys
import shutil
import subprocess
import tempfile
import signal
from pathlib import Path
from datetime import datetime
import json
import time
import io
import zipfile
import zlib
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor, as_completed

# Configuration
# 이 스크립트의 8단계 상위 디렉토리를 저장소 루트로 사용한다.
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from native_word_conversion import publish_validated_conversion, validate_docx  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
from atomic_io import copy_file_atomic  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/bootstrap"))
from process_stream import stop_process_group  # noqa: E402
# 입력과 출력이 같은 derived 디렉토리다.
FORMAL = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal"
CR_DERIVED_DIR = FORMAL / "change-requests" / "RAN1" / "derived"
MEETING_DERIVED_DIR = FORMAL / "meetings" / "RAN1" / "derived"
# 파일당 변환 제한 시간은 기본 600초이며 환경변수로 바꿀 수 있다.
# 기존 측정에서 851KB는 300초 초과, 1.77MB는 127초, 4.95MB는 37초였다.
# 파일 크기만으로 제한 시간을 정하지 않는다.
CONVERT_TIMEOUT_SEC = int(os.environ.get("SPECTRA_DOC_CONVERT_TIMEOUT", "600"))

LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-0" / "transform"



def cr_releases() -> list[str]:
    """CR 트리에 실제로 놓인 Release 폴더(`Rel-*`)를 번호 차례로.

    목록을 코드에 적어 두면 그 밖의 Release 는 변환되지 않는다. phase-11 증분 수집은 CR 목록의
    대상 Release 칸을 보고 묶음을 놓으므로 phase-0 초기 수집 범위 밖의 Release 폴더(Rel-20)도 생긴다.
    """
    def number(p: Path) -> int:
        tail = p.name[len("Rel-"):]
        return int(tail) if tail.isdigit() else 10**6
    return [p.name for p in sorted(CR_DERIVED_DIR.glob("Rel-*"), key=lambda p: (number(p), p.name))
            if p.is_dir()]

def fresh_stats():
    """호출마다 독립적인 집계를 시작한다."""
    return {
        'start_time': datetime.now().isoformat(),
        'total_files': 0,
        'docx_copied': 0,
        'doc_converted': 0,
        'skipped_already_converted': 0,
        'errors': [],
        'timeout_files': []
    }


stats = fresh_stats()


def link_or_copy(src: Path, dest: Path) -> None:
    """하드링크 또는 복사를 준비한 뒤 목적지를 한 번에 교체한다.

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
    """Check if LibreOffice is available"""
    try:
        result = subprocess.run(['which', 'soffice'], capture_output=True, text=True)
        if result.returncode == 0:
            print(f"✅ LibreOffice found: {result.stdout.strip()}")
            return True
        else:
            print("❌ LibreOffice not found")
            return False
    except Exception as e:
        print(f"❌ Error checking LibreOffice: {e}")
        return False


def is_libreoffice_output(docx_path: Path) -> bool:
    """DOCX의 docProps/app.xml에 LibreOffice 문자열이 있는지 반환한다.
    ZIP·파일 읽기 오류나 app.xml 부재는 False다. 이 검사는 생성 프로그램 표시를
    확인하며 배포 ZIP의 원본 여부는 shipped_in_archive로 별도 검사한다."""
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
    """디렉토리의 ZIP 파일을 소문자 파일명으로 조회할 사전을 반환한다.
    디렉토리 읽기 오류 시 빈 사전을 반환한다."""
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
    """folders에 대응하는 중첩 ZIP의 구성원 파일명을 반환한다.
    해제된 Y/ 디렉토리에 대응하는 Y.zip을 바깥 ZIP 구성원에서 찾아 내려간다.
    중첩 ZIP이 없으면 빈 집합, 필요한 ZIP을 읽지 못하면 None을 반환한다.
    과거 RAN5 R5-252974의 38.533 12.4.1.1 TT/38.533 12.4.1.1 TT.docx는
    바깥 ZIP 목록만 비교하면 배포본을 변환 산출물로 잘못 분류할 수 있었다."""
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
    """파일명이 대응하는 배포 ZIP의 구성원인지 반환한다.
    derived의 상위 디렉토리를 검색해 같은 이름의 ZIP을 찾는다. ZIP은 derived와
    source의 대응 경로에서 검색하며 확장자 대소문자를 구분하지 않는다.
    중첩 ZIP도 검사한다. derived 경로·대응 ZIP이 없거나 ZIP을 읽지 못하면 None이다."""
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
    """배포 ZIP에 없는 파일을 변환 산출물로 분류한다.
    ZIP 구성원 여부를 확인할 수 없으면 is_libreoffice_output 결과를 사용한다.
    생성 프로그램 표시만 사용하면 다른 도구의 변환물과 LibreOffice로 작성한
    배포본을 잘못 구분할 수 있어 ZIP 구성원 검사를 우선한다."""
    shipped = shipped_in_archive(docx_path)
    if shipped is None:
        return is_libreoffice_output(docx_path)
    return not shipped


def is_ooxml(path: Path) -> bool:
    """파일 앞 두 바이트가 PK이고 ZIP에 word/document.xml이 있는지 반환한다.
    확장자가 .doc인 OOXML을 재변환 없이 복사할지 판단할 때 사용한다.
    파일 또는 ZIP 읽기 오류는 False다."""
    try:
        with path.open("rb") as fh:
            if fh.read(2) != b"PK":
                return False
        with zipfile.ZipFile(path) as zf:
            return "word/document.xml" in zf.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


def is_drm_wrapped(path: Path) -> bool:
    """앞 16바이트에 NASCA가 있거나 %TSD-로 시작하는 DRM 파일인지 반환한다.
    읽기 오류는 False다. 이 표시에 해당하는 파일은 변환 대상에서 제외해
    DRM 데이터를 문서 본문으로 변환한 산출물을 만들지 않도록 한다."""
    try:
        with path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        return False
    return b"NASCA" in head or head.startswith(b"%TSD-")


def stale_drm_derivatives(path: Path) -> list[Path]:
    """DRM 파일 옆의 기존 변환 산출물 중 삭제 조건에 맞는 경로를 반환한다.
    후보는 확장자 교체·추가로 만든 DOCX이며 원본과 다른 파일이어야 한다.
    is_own_derivative와 is_libreoffice_output이 모두 참인 경우만 포함한다.
    과거 R2-1708441에서는 DRM 데이터를 본문으로 변환한 DOCX가 남았다."""
    found = []
    for cand in (path.with_suffix(".docx"), Path(str(path) + ".docx")):
        if (cand != path and cand.is_file() and not cand.samefile(path)
                and is_own_derivative(cand) and is_libreoffice_output(cand)):
            found.append(cand)
    return found


OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def ole_named_docx(path: Path) -> str | None:
    """OLE 헤더가 있으면 암호화 OOXML 표시 여부에 따라 irm 또는 word97을 반환한다.
    EncryptedPackage 문자열이 있으면 irm, 그 외 OLE는 word97로 분류한다.
    OLE 헤더가 없거나 파일을 읽지 못하면 None이다. word97은 변환 대상으로,
    irm은 변환 제외 대상으로 사용한다."""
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
    """.doc 또는 내용이 OLE·DRM인 .docx이면 True를 반환한다.

    IRM·DRM은 변환에서 제외하지만 여기서는 True로 분류한다. 대응 산출물이 없으면
    unconverted_docs에 포함해 미변환 문서로 집계한다.
    """
    suffix = path.suffix.lower()
    if suffix == ".doc":
        return True
    return suffix == ".docx" and (is_drm_wrapped(path) or ole_named_docx(path) is not None)


def conversion_target(doc_path: Path) -> Path:
    """원본을 보존하도록 변환 또는 복사할 DOCX 경로를 선택한다.
    기본은 확장자를 .docx로 바꾼 경로다. 그 경로에 별도 배포본이 있으면
    X.doc.docx 또는 X.docx.docx처럼 원래 확장자를 유지하고 .docx를 덧붙인다.
    OOXML 입력과 같은 파일이거나 기존 변환 산출물이면 기본 경로를 사용한다.
    이 함수는 파일을 복구하거나 삭제하지 않는다. 과거 배포본을 덮어쓴 파일은
    ZIP 내용과 별도 대조·복구가 필요하다. 복구 후 함께 남은 X.docx·X.doc.docx의
    파서 선택은 docx_pick.drop_shipped_twins 규칙을 확인한다."""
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
    """needs_conversion이 참이고 conversion_target 경로가 없는 파일을 반환한다.
    처리할 작업이 0건이어도 DRM·IRM 등 산출물이 없는 문서를 이 목록에서 확인한다."""
    return [f for f in derived_dir.rglob("*")
            if f.is_file() and needs_conversion(f)
            and not conversion_target(f).exists()]


def convert_doc_to_docx(doc_path: Path, output_file: Path) -> dict:
    """Convert one document, retaining its outcome and cleaning owned resources."""
    profile_dir = out_dir = None
    try:
        output_file.parent.mkdir(parents=True, exist_ok=True)
        if output_file.exists() and output_file.stat().st_size > 0:
            # 기존 산출물도 새 변환물과 같은 CRC/XML 계약을 통과해야 재사용한다.
            # 손상된 기존 파일은 보존하고 오류로 알려 원본과의 구분을 유지한다.
            validate_docx(output_file)
            return {'success': True, 'file': str(doc_path), 'skipped': True}
        profile_dir = Path(tempfile.mkdtemp(prefix="lo_RAN1_"))
        out_dir = Path(tempfile.mkdtemp(prefix="loout_RAN1_"))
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
    """원본 DOCX를 검증하고 목적지에 링크 또는 복사한다.
    기존 목적지가 원본과 같은 파일이거나 자체 LibreOffice 산출물로 확인되지 않으면
    검증 후 재사용한다. 자체 산출물은 원본의 링크 또는 복사가 준비된 뒤 교체한다.
    처리 결과는 success·skipped·copied 또는 error 필드로 반환한다."""
    try:
        validate_docx(docx_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        if output_file.exists():
            # 원본과 다르고 두 검사가 모두 자체 생성물로 판정할 때만 교체한다.
            # ZIP 검사 결과가 없으면 is_own_derivative도 LibreOffice 표시를 사용한다.
            if output_file.samefile(docx_path) or not (is_own_derivative(output_file)
                                                      and is_libreoffice_output(output_file)):
                validate_docx(output_file)
                return {"success": True, "file": str(docx_path), "skipped": True}
        link_or_copy(docx_path, output_file)
        return {"success": True, "file": str(docx_path), "copied": True}
    except Exception as e:
        return {"success": False, "file": str(docx_path), "error": str(e)}

def process_file(file_info: tuple) -> dict:
    """
    Process a single file (DOC or DOCX)

    Args:
        file_info: (file_path, output_file, file_type)

    Returns:
        dict: Processing result
    """
    file_path, output_file, file_type = file_info

    if file_type == 'docx':
        return copy_docx(file_path, output_file)
    elif file_type == 'doc':
        return convert_doc_to_docx(file_path, output_file)
    else:
        return {
            'success': False,
            'file': str(file_path),
            'error': f"Unknown file type: {file_type}"
        }


def transform_target(target_name, derived_dir, max_workers):
    """한 입력 디렉토리를 재귀 검색해 DOC 변환·DOCX 검증 및 복사를 처리한다.
    DRM·IRM은 별도 집계하고 변환 작업에서 제외한다. 최대 max_workers개
    프로세스로 작업을 실행하며 결과와 미변환 파일 수를 dict로 반환한다."""
    print(f"\n{'='*70}")
    print(f"[RAN1] {target_name} DOC→DOCX 변환")
    print(f"{'='*70}")
    print(f"  입력 디렉토리: {derived_dir} (제자리 변환)")

    if not derived_dir.exists():
        print("  [WARN] 디렉토리 없음")
        return {"target": target_name, "total": 0,
                "unconverted_doc": 0, "slot_missing": True}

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
            # OLE 내용의 .docx는 원본을 보존하도록 X.docx.docx 경로로 변환한다.
            doc_items.append((file_path, conversion_target(file_path), "doc"))
        else:
            docx_paths.append(file_path)

    # DRM 파일의 기존 변환 산출물 중 stale_drm_derivatives가 반환한 경로는
    # DOCX 처리 목록에서 제외하고 삭제한다.
    drm_stale = sorted({s for p in drm_wrapped for s in stale_drm_derivatives(p)})
    docx_paths = [p for p in docx_paths if p not in set(drm_stale)]
    for stale in drm_stale:
        stale.unlink()

    # 다른 변환 작업의 출력 경로인 DOCX는 독립 복사 작업에서 제외한다.
    # 같은 파일을 두 프로세스가 동시에 읽고 삭제하는 충돌을 줄이기 위한 조건이다.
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
    print(f"  .doc 변환: {doc_count}, .docx 복사: {docx_count}, 총: {len(files_to_process)}")

    result_stats = {
        "target": target_name, "total": len(files_to_process),
        "doc_converted": 0, "docx_copied": 0, "skipped": 0,
        "errors": [], "timeouts": [],
        "drm_wrapped": [str(p) for p in drm_wrapped],
        "drm_stale_removed": [str(p) for p in drm_stale],
        "irm_encrypted": [str(p) for p in irm_encrypted],
    }

    if not files_to_process:
        result_stats["unconverted_doc"] = len(unconverted_docs(derived_dir))
        return result_stats

    start = time.time()
    completed = 0

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process_file, fi): fi for fi in files_to_process}
        for future in as_completed(futures):
            result = future.result()
            completed += 1
            if result["success"]:
                if result.get("skipped"):
                    result_stats["skipped"] += 1
                elif result.get("copied"):
                    result_stats["docx_copied"] += 1
                else:
                    result_stats["doc_converted"] += 1
            else:
                if result.get("timeout"):
                    result_stats["timeouts"].append(result["file"])
                else:
                    result_stats["errors"].append(
                        {"file": result["file"], "error": result.get("error", "")})

            if completed % 50 == 0:
                elapsed = time.time() - start
                rate = completed / elapsed if elapsed > 0 else 0
                eta = (len(files_to_process) - completed) / rate if rate > 0 else 0
                print(f"    {completed}/{len(files_to_process)} "
                      f"({completed*100//len(files_to_process)}%) | "
                      f"{rate:.1f} f/s | ETA {eta/60:.1f}min")

    # needs_conversion이 참인 파일 중 대응 산출물이 없는 파일 수를 확인한다.
    # 변환 후에도 원본 .doc가 남으므로 .doc 파일 수 자체를 실패 수로 사용하지 않는다.
    unconverted = unconverted_docs(derived_dir)
    result_stats["unconverted_doc"] = len(unconverted)
    if unconverted:
        print(f"  [WARN] 변환물 없는 옛 형식 문서: {len(unconverted)}건")

    return result_stats


def _accumulate(target_stats):
    """입력 디렉토리 하나의 결과를 실행 전체 집계에 더한다."""
    stats['total_files'] += target_stats.get('total', 0)
    stats['docx_copied'] += target_stats.get('docx_copied', 0)
    stats['doc_converted'] += target_stats.get('doc_converted', 0)
    stats['skipped_already_converted'] += target_stats.get('skipped', 0)
    stats['errors'].extend(target_stats.get('errors', []))
    stats['timeout_files'].extend(target_stats.get('timeouts', []))


def main():
    stats.clear()
    stats.update(fresh_stats())
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    # 다섯 WG 변환기의 --target과 --workers 옵션 이름과 의미를 일치시킨다.
    # argparse로 입력 종류와 동시 변환 수를 읽어 실제 변환 호출에 전달한다.
    ap = argparse.ArgumentParser(description="Phase-0 Step-6: RAN1 DOC→DOCX 변환")
    ap.add_argument("--target", default="all",
                    choices=["all", "change-requests", "meetings"],
                    help="변환할 입력 종류 (기본: all)")
    ap.add_argument("--workers", type=int, default=8, help="동시 변환 프로세스 수 (기본: 8)")
    args = ap.parse_args()

    print("="*70)
    print("Phase-0 Step-6: RAN1 DOC→DOCX 변환")
    print("="*70)
    print()

    slots = ["change-requests", "meetings"] if args.target == "all" else [args.target]
    selected = {"change-requests": CR_DERIVED_DIR, "meetings": MEETING_DERIVED_DIR}
    missing = [selected[slot] for slot in slots if not selected[slot].is_dir()]
    releases = cr_releases() if "change-requests" in slots else []
    if missing or ("change-requests" in slots and not releases):
        for directory in missing:
            print(f"❌ 입력 디렉토리 없음: {directory}")
        if "change-requests" in slots and not releases:
            print(f"❌ CR Release 입력 없음: {CR_DERIVED_DIR}")
        return 1

    # Check LibreOffice
    if not check_libreoffice():
        print("❌ LibreOffice is required. Install with: sudo apt-get install libreoffice")
        sys.exit(1)

    print()
    print(f"📂 입력 종류: {', '.join(slots)} (제자리 변환)")
    print()

    start_time = time.time()

    # CR은 Rel-*별로 호출하고 회의 문서는 meetings/derived에서 한 번 호출한다.
    if "change-requests" in slots:
        print(f"📋 Releases: {', '.join(releases)}")
        for release in releases:
            _accumulate(transform_target(release, CR_DERIVED_DIR / release, args.workers))

    if "meetings" in slots:
        _accumulate(transform_target("meetings", MEETING_DERIVED_DIR, args.workers))

    elapsed_total = time.time() - start_time

    print()
    print("="*70)
    print("📊 Transform Summary")
    print("="*70)
    print(f"Total files:           {stats['total_files']}")
    print(f"DOCX copied:           {stats['docx_copied']}")
    print(f"DOC converted:         {stats['doc_converted']}")
    print(f"Already converted:     {stats['skipped_already_converted']}")
    print(f"Errors:                {len(stats['errors'])}")
    print(f"Timeouts:              {len(stats['timeout_files'])}")
    print(f"Processing time:       {elapsed_total/60:.1f} minutes")
    print(f"Average rate:          {stats['total_files']/elapsed_total:.1f} files/s")
    print()

    if stats['timeout_files']:
        print("⏱️  Timeout files:")
        for item in stats['timeout_files'][:10]:  # Show first 10
            print(f"  - {Path(item).name}")
        if len(stats['timeout_files']) > 10:
            print(f"  ... and {len(stats['timeout_files']) - 10} more")
        print()

    if stats['errors']:
        print("❌ Errors:")
        for item in stats['errors'][:10]:  # Show first 10
            print(f"  - {Path(item['file']).name}: {item['error']}")
        if len(stats['errors']) > 10:
            print(f"  ... and {len(stats['errors']) - 10} more")
        print()

    # Save stats
    stats['end_time'] = datetime.now().isoformat()
    stats['elapsed_minutes'] = elapsed_total / 60
    stats_file = LOG_DIR / 'transform_stats.json'
    with open(stats_file, 'w') as f:
        json.dump(stats, f, indent=2)

    print(f"📄 Stats saved: {stats_file}")
    print()

    # Verification
    print("="*70)
    print("🔍 Verification")
    print("="*70)

    # needs_conversion이 참인 파일 중 대응 산출물이 없는 파일 수를 확인한다.
    # 변환 후에도 원본 .doc가 남으므로 .doc 파일 수 자체를 실패 수로 사용하지 않는다.
    checked = [CR_DERIVED_DIR if s == "change-requests" else MEETING_DERIVED_DIR for s in slots]
    docs = [f for d in checked for f in d.rglob('*')
            if f.is_file() and needs_conversion(f)]
    unconverted = [f for f in docs if not conversion_target(f).exists()]

    print(f"Total DOC:       {len(docs)}")
    print(f"Unconverted DOC: {len(unconverted)}")
    print()

    empty_input = stats['total_files'] == 0 and not docs
    if empty_input:
        print("❌ 선택한 입력 디렉토리에 DOC/DOCX 문서가 없음")
    elif stats['errors'] or stats['timeout_files']:
        print("❌ 문서 처리 오류/시간 초과 — 개별 결과 확인 필요")
    elif not unconverted:
        print("✅ SUCCESS: every DOC has its DOCX")
    else:
        print(f"⚠️  WARNING: {len(unconverted)} DOC files have no DOCX")
        print()
        print("Unconverted DOC files:")
        for doc_file in unconverted[:10]:
            print(f"  - {doc_file.relative_to(PROJECT_ROOT)}")
        if len(unconverted) > 10:
            print(f"  ... and {len(unconverted) - 10} more")

    print()
    print("="*70)
    print("✅ Transform Complete!")
    print("="*70)
    return 1 if (stats["errors"] or stats["timeout_files"] or unconverted or empty_input) else 0


if __name__ == "__main__":
    raise SystemExit(main())
