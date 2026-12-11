#!/usr/bin/env python3
"""
RAN4 Phase-0 Step-6: DOC→DOCX 변환

`derived` 폴더의 .doc 파일을 LibreOffice headless로 같은 폴더의 .docx로 변환한다.
이미 DOCX 형식인 파일은 검증 후 재사용하거나 필요한 출력명으로 링크·복사한다.

대상: meetings + change-requests

Usage:
    python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py
    python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --target meetings
    python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --target change-requests
    python3 scripts/tsg/RAN/formal/RAN4/phase-0/transform/01_transform_doc_to_docx.py --workers 4
"""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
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
from atomic_io import copy_file_atomic  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/bootstrap"))
from process_stream import stop_process_group  # noqa: E402
WG = "RAN4"

# 회의 자료와 CR 자료는 각 derived 폴더 안에 변환 결과를 저장한다.
TARGETS = {
    "meetings": PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "meetings" / WG / "derived",
    "change-requests": PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "change-requests" / WG / "derived",
}

# 문서 크기만으로 LibreOffice 변환 시간을 예측하기 어렵다. 과거 측정에서는
# 851KB 문서가 300초를 초과했고, 1.77MB와 4.95MB 문서는 각각 127초와 37초가 걸렸다.
# 표·필드·삽입 객체 등의 구조에 따라 시간이 달라질 수 있으므로 파일당 제한 시간을
# SPECTRA_DOC_CONVERT_TIMEOUT 환경변수로 조정한다.
CONVERT_TIMEOUT_SEC = int(os.environ.get("SPECTRA_DOC_CONVERT_TIMEOUT", "600"))

LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / WG / "phase-0" / "transform"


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
    result = subprocess.run(["which", "soffice"], capture_output=True, text=True)
    if result.returncode == 0:
        print(f"LibreOffice: {result.stdout.strip()}")
        return True
    print("[ERROR] LibreOffice not found. Install: sudo apt-get install libreoffice")
    return False


def is_libreoffice_output(docx_path: Path) -> bool:
    """docProps/app.xml에 LibreOffice 생성기 표시가 있는지 반환한다.

    이 표시만으로 원본 여부를 확정하지 않는다. ZIP 구성원 여부를 확인할 수
    없을 때 is_own_derivative의 보조 판정으로 사용한다.
    """
    try:
        with zipfile.ZipFile(docx_path) as zf:
            return b"LibreOffice" in zf.read("docProps/app.xml")
    except (KeyError, OSError, zipfile.BadZipFile):
        return False


def seven_zip_member_names(archive: Path) -> frozenset | None:
    """7z로 구성원 파일의 소문자 기본 이름을 읽는다. 실패하면 None을 반환한다."""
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
    """일반 ZIP 파일을 소문자 이름으로 조회하는 사전을 만든다. 읽기 실패 시 빈 사전을 반환한다."""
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

    UTF-8 표시가 없는 구성원 이름은 zipfile 이 cp437 로 읽는다. 해제기가 다른 인코딩으로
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
    """ZIP 구성원의 소문자 기본 이름과 지원하는 인코딩별 이름을 반환한다."""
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
    """상대 폴더 경로에 대응하는 중첩 ZIP의 구성원 이름을 반환한다.

    해제기는 Y.zip을 Y/에 푼다. 중첩 ZIP 파일이 derived에 남지 않은 경우에는
    바깥 ZIP에서 <폴더>.zip 구성원을 찾아 순서대로 연다. 이 확인을 통해 중첩
    ZIP의 원본 DOCX를 자체 변환 결과로 잘못 분류하는 일을 방지한다.
    대응하는 ZIP이 없는 폴더는 ZIP 내부의 일반 폴더로 취급한다.

    중첩 ZIP이 없으면 빈 집합, 필요한 ZIP을 열 수 없으면 None을 반환한다.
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
    """해제된 파일의 이름이 대응하는 원본 ZIP의 구성원 목록에 있는지 반환한다.

    해제기는 X.zip을 같은 위치의 X/ 폴더로 푼다. source의 ZIP은 derived의 같은
    상대 경로에, derived의 중첩 ZIP은 옆 폴더에 해제한다. 확장자 대소문자를
    구분하지 않고 대응하는 ZIP을 찾는다. 파일의 부모 폴더부터 상위로 탐색하고,
    처음 찾은 ZIP의
    구성원 이름에 이 파일 이름이 있는지를 돌려준다. 경로에 `derived` 가 없거나, 짝 ZIP 이
    없거나, 짝 ZIP 이 열리지 않으면 None 이다.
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
    """DOCX가 원본 ZIP에 포함되지 않은 변환 산출물인지 판정한다.

    ZIP 구성원 여부를 우선한다. 원본도 LibreOffice로 작성될 수 있고 다른 도구가
    변환한 파일에는 LibreOffice 표시가 없을 수 있으므로, 생성기 표시는 대응하는
    ZIP을 찾지 못하거나 열지 못할 때만 사용한다.
    """
    shipped = shipped_in_archive(docx_path)
    if shipped is None:
        return is_libreoffice_output(docx_path)
    return not shipped


def is_ooxml(path: Path) -> bool:
    """ZIP 형식이며 word/document.xml이 있는 파일인지 확인한다.

    확장자가 .doc이어도 내용이 OOXML이면 재변환하지 않고 원본 바이트를 필요한
    DOCX 출력명에 연결한다. 먼저 두 바이트를 확인해 ZIP 형식이 아닌 파일은
    ZIP으로 열지 않는다. 전체 DOCX 무결성 검사는 별도 validate_docx가 담당한다.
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
    """첫 16바이트에서 지원하는 DRM 파일 식별자를 확인한다.

    이런 파일을 LibreOffice에 전달하면 암호화된 바이트를 본문처럼 변환할 수
    있으므로 일반 변환에서 제외한다. 원본을 유지하고 미변환 파일 목록에 남긴다.
    """
    try:
        with path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        return False
    return b"NASCA" in head or head.startswith(b"%TSD-")


def stale_drm_derivatives(path: Path) -> list[Path]:
    """DRM 파일 옆의 기존 LibreOffice 변환 결과 중 제거 가능한 파일을 반환한다.

    DRM 식별을 도입하기 전에 생성된 DOCX가 일반 입력에 섞이지 않도록 찾는다.
    원본과 다른 일반 파일이며, ZIP 구성원 판정이 자체 산출물을 가리키고
    LibreOffice 생성기 표시도 있는 경우만 포함한다. 이 함수는 직접 삭제하지 않는다.
    """
    found = []
    for cand in (path.with_suffix(".docx"), Path(str(path) + ".docx")):
        if (cand != path and cand.is_file() and not cand.samefile(path)
                and is_own_derivative(cand) and is_libreoffice_output(cand)):
            found.append(cand)
    return found


OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def ole_named_docx(path: Path) -> str | None:
    """OLE 파일을 일반 Word 문서와 IRM 암호화 문서로 구분한다.

    .docx 이름의 Word 97-2003 문서도 변환 대상에 포함하기 위해 내용을 확인한다.
    EncryptedPackage 표시가 있으면 일반 변환 대상에서 제외한다.
    반환값은 일반 OLE 문서의 "word97", 암호화 문서의 "irm", 그 외 None이다.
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
    """모든 DOC와 OLE·DRM 형식의 DOCX를 미변환 검사 대상으로 분류한다.

    일반 변환에서 제외한 IRM·DRM 파일도 미변환 파일 목록에 남도록 True를 반환한다.
    """
    suffix = path.suffix.lower()
    if suffix == ".doc":
        return True
    return suffix == ".docx" and (is_drm_wrapped(path) or ole_named_docx(path) is not None)


def conversion_target(doc_path: Path) -> Path:
    """입력과 같은 폴더에서 원본과 충돌하지 않는 DOCX 출력 경로를 선택한다.

    기본 경로 X.docx가 별도 원본이면 X.doc.docx를 사용한다. 입력 이름이
    X.docx인 OLE 파일도 원본을 보존하기 위해 X.docx.docx로 변환한다.
    내용이 이미 OOXML인 DOC 파일은 기본 경로가 자체 산출물일 때 해당 경로를
    재사용하고, 원본과 같은 파일일 때도 같은 경로를 반환한다.

    과거 실행이 원본을 덮어썼거나 다른 이름으로 변환 결과를 중복 생성한 경우를
    이 함수가 복구하지는 않는다. 원본 손상은 ZIP 구성원 바이트와 대조해야 하며,
    중복 결과 정리는 파서의 docx_pick.drop_shipped_twins 정책과 함께 확인한다.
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
    """변환 검사 대상 중 대응하는 출력 파일이 없는 문서를 반환한다.

    변환 대상 작업 수와 별도로 계산해 DRM·IRM 등 처리할 수 없는 입력도 기록한다.
    """
    return [f for f in derived_dir.rglob("*")
            if f.is_file() and needs_conversion(f)
            and not conversion_target(f).exists()]


def convert_doc_to_docx(doc_path: Path, output_file: Path) -> dict:
    """문서 하나를 변환하고 결과를 검증하며 생성한 임시 폴더와 프로세스를 정리한다."""
    profile_dir = out_dir = None
    try:
        output_file.parent.mkdir(parents=True, exist_ok=True)
        if output_file.exists() and output_file.stat().st_size > 0:
            validate_docx(output_file)
            return {'success': True, 'file': str(doc_path), 'skipped': True}
        profile_dir = Path(tempfile.mkdtemp(prefix="lo_RAN4_"))
        out_dir = Path(tempfile.mkdtemp(prefix="loout_RAN4_"))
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

    원본과 같은 파일이거나 자체 LibreOffice 산출물로 확인되지 않은 목적지는
    검증 후 재사용한다. 자체 산출물은 새 링크 또는 복사가 준비된 뒤 교체한다.
    """
    try:
        validate_docx(docx_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        if output_file.exists():
            # ZIP 구성원 검사와 LibreOffice 생성기 표시가 모두 자체 생성물을 가리켜야 교체한다.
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


def transform_target(target_name, derived_dir, max_workers):
    print(f"\n{'='*70}")
    print(f"[{WG}] {target_name} DOC→DOCX 변환")
    print(f"{'='*70}")
    print(f"  슬롯: {derived_dir} (제자리 변환)")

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
            # 이름은 .docx 이나 내용은 옛 .doc 이다. 산출 이름의 자리를 원본 자신이 차지하고
            # 있으므로 `conversion_target` 이 확장자를 겹쳐 적는다(`X.docx` -> `X.docx.docx`).
            doc_items.append((file_path, conversion_target(file_path), "doc"))
        else:
            docx_paths.append(file_path)

    # 자체 LibreOffice 산출물로 확인된 DRM 변환 결과만 입력 목록과 derived에서 제거한다.
    drm_stale = sorted({s for p in drm_wrapped for s in stale_drm_derivatives(p)})
    docx_paths = [p for p in docx_paths if p not in set(drm_stale)]
    for stale in drm_stale:
        stale.unlink()

    # DOC의 출력 경로와 같은 DOCX는 별도 작업으로 제출하지 않는다.
    # 같은 경로를 두 워커가 동시에 읽거나 교체하는 상황을 방지한다.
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
                      f"{rate:.1f} f/s | ETA {eta/60:.1f}min")

    elapsed = time.time() - start
    stats["elapsed_min"] = round(elapsed / 60, 1)

    print(f"\n  결과: 변환 {stats['doc_converted']}, 복사 {stats['docx_copied']}, "
          f"스킵 {stats['skipped']}, 에러 {len(stats['errors'])}, "
          f"타임아웃 {len(stats['timeouts'])}")
    print(f"  소요: {elapsed/60:.1f}분")

    if stats["errors"]:
        print("  에러 상위 5건:")
        for e in stats["errors"][:5]:
            print(f"    {Path(e['file']).name}: {e['error'][:60]}")

    # 원본은 변환 후에도 유지하므로 남은 DOC 수 대신 대응 출력이 없는 문서를 센다.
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
    parser = argparse.ArgumentParser(description=f"{WG} Phase-0 Step-6: DOC→DOCX")
    parser.add_argument("--target", choices=["meetings", "change-requests", "all"], default="all")
    parser.add_argument("--workers", type=int, default=4, help="병렬 워커 수 (기본: 4)")
    args = parser.parse_args()

    print("=" * 70)
    print(f"{WG} Phase-0 Step-6: DOC→DOCX Transform")
    print(f"시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Workers: {args.workers}")
    print("=" * 70)

    if not check_libreoffice():
        sys.exit(1)

    targets = list(TARGETS.keys()) if args.target == "all" else [args.target]
    all_stats = []
    for target_name in targets:
        stats = transform_target(target_name, TARGETS[target_name], args.workers)
        all_stats.append(stats)

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stats_file = LOG_DIR / f"transform_stats_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(stats_file, "w") as f:
        json.dump(all_stats, f, indent=2, default=str)
    print(f"\n통계: {stats_file}")
    return 1 if any(s.get("errors") or s.get("timeouts") or s.get("unconverted_doc")
                       or s.get("slot_missing") for s in all_stats) else 0


if __name__ == "__main__":
    raise SystemExit(main())
