#!/usr/bin/env python3
"""
Phase-10 작업 1, 단계 1-4: DOC→DOCX 변환

회의 파생 디렉토리(derived)의 DOC/PPT 를 LibreOffice headless 로 DOCX/PPTX 로
제자리 변환한다. derived 는 ZIP 해제 산출과 변환 산출을 함께 담는다.

Usage:
    python3 scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/03_transform_meeting.py TSGR2_123

    # 변환 없이 통계만 확인
    python3 scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/03_transform_meeting.py TSGR2_123 --dry-run

Spec 참조: Phase-0 Step-6 Stage 6-1
주의: 파일 확장자 매칭은 항상 case-insensitive (.DOCX 파일 존재)
Spec: docs/tsg/RAN/formal/RAN2/phase-10/design-spec/new_meeting_update.md §3.1.
Ontology: 후속 문서 파싱을 위한 DOCX/PPTX 본문과 출처 바이트를 확인한다.
Cycle: 입력 분류 → 기존 산출물 검증 → 격리 변환 → 검증 후 게시.
배경: 검증된 산출물을 완료로 세며 기존 파일을 보존한다.
사용: 위 CLI로 회의 한 건을 처리한다.
LLM: 사용하지 않는다.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import posixpath
import io
import zipfile
import zlib
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

from lxml import etree
from xml.etree import ElementTree as ET

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from native_word_conversion import publish_validated_conversion, validate_docx  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/bootstrap"))
from process_stream import stop_process_group  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
from atomic_io import copy_file_atomic  # noqa: E402

# 런타임 전역 (main에서 --wg 인자로 설정)
DERIVED_DIR = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "meetings" / "RAN2" / "derived"

VALID_WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]


def _configure_wg(wg: str) -> None:
    """WG에 따라 전역 경로 재설정."""
    global DERIVED_DIR
    if wg not in VALID_WGS:
        raise ValueError(f"Unknown WG: {wg}. 허용: {VALID_WGS}")
    DERIVED_DIR = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "meetings" / wg / "derived"


# 변환 예산. LibreOffice 의 .doc 변환 비용은 문서 크기로 예측되지 않는다 — 크기별로
# 짝을 지어 재 보면 851KB 가 300초를 넘기는 동안 1.77MB 는 127초에, 4.95MB 는 37초에
# 끝난다. 비용을 정하는 것은 바이트 수가 아니라 문서 안의 구조(표·필드·삽입 객체)다.
# 짧게 잡으면 어떤 부류가 통째로 잘려 나가는지 알 수 없는 채로 "변환 실패 N건" 한 줄만
# 남는다. 넉넉히 잡되 실행마다 다른 예산을 줄 수 있게 환경변수로 연다.
CONVERT_TIMEOUT_SEC = int(os.environ.get("SPECTRA_DOC_CONVERT_TIMEOUT", "600"))

# 원본 확장자별 출력 확장자. 파이프라인도 이 표를 읽어 변환 대상을 확인한다.
# 두 곳에 별도 표를 두면 새 확장자의 변환 단계가 실행되지 않을 수 있다.
CONVERT_TARGETS = {".doc": ".docx", ".docm": ".docx", ".rtf": ".docx",
                   ".ppt": ".pptx"}

# 표의 모든 확장자는 main()에서 처리해야 한다. 실행 전에 이 집합과 표의 일치를
# 검사하므로 확장자를 추가·제거할 때 처리 분기와 집합도 함께 갱신한다.
_HANDLED_EXTENSIONS = {".doc", ".docm", ".rtf", ".ppt"}


def check_libreoffice() -> str | None:
    """LibreOffice 설치 확인. 경로 반환 또는 None."""
    for cmd in ["soffice", "libreoffice"]:
        path = shutil.which(cmd)
        if path:
            return path
    return None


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


def is_libreoffice_output(docx_path: Path) -> bool:
    """DOCX의 생성 프로그램 정보에 LibreOffice가 있는지 확인한다.

    ZIP 구성원 목록을 확인할 수 없을 때 변환 산출물을 구별하는 보조 근거로 사용한다.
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
    """폴더 안 `.zip` 파일을 확장자 대소문자를 접은 이름으로 찾는 표. 폴더가 없으면 빈 표."""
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
    """`folders` 경로에 대응하는 중첩 ZIP의 구성원 파일명을 반환한다.

    해제기는 `Y.zip`을 같은 폴더의 `Y/`에 해제한다. 경로의 각 폴더와 대응하는
    `<폴더>.zip` 구성원이 있으면 해당 내부 ZIP을 열고, 없으면 일반 폴더로 처리한다.
    이를 통해 바깥 ZIP뿐 아니라 내부 ZIP에 포함된 배포 DOCX도 구별한다.

    대응하는 내부 ZIP이 없으면 빈 집합, 내부 ZIP을 읽지 못하면 None을 반환한다.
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
    """파일이 원본 ZIP에 포함된 구성원인지 확인한다.

    `source`의 `X.zip`은 같은 상대 경로의 `derived/X/`로 해제된다.
    `derived` 안의 중첩 ZIP은 해당 ZIP과 같은 폴더의 확장자 없는 하위 폴더로 해제된다.
    상위 폴더를 순서대로 검사해 처음 발견한 대응 ZIP의 구성원 이름과 비교하며,
    ZIP 확장자는 대소문자를 구분하지 않는다. `derived` 경로나 대응 ZIP이 없거나
    ZIP을 읽지 못하면 None을 반환한다."""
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
    """DOCX가 배포 ZIP의 원본인지, 로컬에서 만든 변환 산출물인지 판별한다.

    대응 ZIP을 읽을 수 있으면 구성원 목록에 없는 파일을 변환 산출물로 본다.
    ZIP을 확인할 수 없을 때만 LibreOffice 생성 정보를 사용한다. 생성 정보만으로는
    다른 도구의 변환 산출물과 LibreOffice로 작성된 원본을 구별할 수 없기 때문이다."""
    shipped = shipped_in_archive(docx_path)
    if shipped is None:
        return is_libreoffice_output(docx_path)
    return not shipped


def is_ooxml(path: Path) -> bool:
    """확장자와 관계없이 Word OOXML 패키지인지 확인한다.

    시작 바이트가 ZIP 형식이고 `word/document.xml`이 있어야 한다. `.doc` 이름으로
    배포된 OOXML은 재변환 대신 후속 파서가 읽을 DOCX 경로에 원본 바이트를 연결한다.
    """
    try:
        with path.open("rb") as fh:
            if fh.read(2) != b"PK":
                return False
        with zipfile.ZipFile(path) as zf:
            return "word/document.xml" in zf.namelist()
    except (OSError, zipfile.BadZipFile):
        return False


OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def is_drm_wrapped(path: Path) -> bool:
    """기고자가 사내 DRM 으로 감싸 올린 파일인가.

    NASCA 또는 TSD 식별자가 있으면 DRM 파일로 분류한다. LibreOffice의 텍스트 변환을
    정상 문서 변환으로 오인하지 않도록 변환 대상에서 제외한다.
    """
    try:
        with path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        return False
    return b"NASCA" in head or head.startswith(b"%TSD-")


def stale_drm_derivatives(path: Path) -> list[Path]:
    """DRM 파일과 같은 이름으로 생성된 이전 DOCX 변환 산출물을 찾는다.

    `.docx`와 원래 확장자 뒤에 `.docx`를 붙인 두 경로를 확인한다. 원본과 다른 일반
    파일이며, 배포 구성원 판정상 변환 산출물이고 LibreOffice 생성 정보도 있을 때만
    반환한다. main은 반환된 파일을 파싱 대상에서 제외하고 삭제한다.
    """
    found = []
    for cand in (path.with_suffix(".docx"), Path(str(path) + ".docx")):
        if (cand != path and cand.is_file() and not cand.samefile(path)
                and is_own_derivative(cand) and is_libreoffice_output(cand)):
            found.append(cand)
    return found


def ole_named_docx(path: Path) -> str | None:
    """DOCX 이름의 파일이 OLE 형식인지, 암호화된 패키지인지 구분한다.

    OLE 식별자가 없거나 파일을 읽지 못하면 None, `EncryptedPackage` 표기가 있으면
    "irm", 그 외 OLE 파일이면 "word97"을 반환한다. main은 "word97"을 변환하고
    "irm"은 암호화 입력으로 집계하여 변환 대상에서 제외한다.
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


def legacy_content_docx(path: Path) -> bool:
    """DOCX 이름의 파일이 OLE 또는 DRM 입력인지 반환한다.

    상위 파이프라인에서 변환 확인 대상을 찾을 때 사용한다. IRM·DRM도 이 함수는
    True로 반환하지만 main은 해당 파일을 변환 대상에서 제외하고 별도로 집계한다.
    """
    return (path.suffix.lower() == ".docx"
            and (is_drm_wrapped(path) or ole_named_docx(path) is not None))


# 성공·제한 시간 초과·변환 오류를 구분한다. 시간 초과는 실행 시간 설정을,
# 변환 오류는 입력 형식과 오류 내용을 확인할 수 있도록 각각 집계한다.
OUTCOME_OK = "ok"
OUTCOME_TIMEOUT = "timeout"
OUTCOME_ERROR = "error"

_VBA_PARTS = ("word/vbaproject.bin", "word/vbadata.xml",
              "word/_rels/vbaproject.bin.rels")
_MACRO_MAIN_TYPE = "application/vnd.ms-word.document.macroEnabled.main+xml"
_PLAIN_MAIN_TYPE = ("application/vnd.openxmlformats-officedocument"
                    ".wordprocessingml.document.main+xml")


def same_document_body(a: Path, b: Path) -> bool:
    """기존 공개 함수명으로 DOCM 재포장 결과의 전체 파트 구성을 비교한다.

    VBA 파트를 제외하고, 내용 유형과 관계 XML에는 재포장기의 변환을 적용한다.
    나머지 파트는 이름과 바이트가 모두 같아야 한다. ZIP 메타데이터는 비교하지
    않으며 일반 파트는 고정 크기로 읽는다. 중복 파트 이름은 동일로 판정하지 않는다.
    """
    def same_stream(left, right) -> bool:
        while True:
            chunk = left.read(1 << 20)
            if chunk != right.read(1 << 20):
                return False
            if not chunk:
                return True

    try:
        with zipfile.ZipFile(a) as za, zipfile.ZipFile(b) as zb:
            source = za.infolist()
            target = zb.infolist()
            for infos in (source, target):
                names = [info.filename for info in infos]
                if (len(names) != len(set(names))
                        or len(names) != len({name.casefold() for name in names})):
                    return False
            dropped = {info.filename for info in source
                       if info.filename.lower() in _VBA_PARTS}
            expected = {info.filename for info in source} - dropped
            targets = {info.filename: info for info in target}
            if "word/document.xml" not in expected or expected != set(targets):
                return False
            for info in source:
                if info.filename in dropped:
                    continue
                low = info.filename.lower()
                replacement = None
                if low == "[content_types].xml":
                    replacement = _rewrite_content_types(za.read(info), dropped)
                elif low.endswith(".rels"):
                    replacement = _drop_relationships_to(
                        za.read(info), info.filename, dropped)
                with zb.open(targets[info.filename]) as right:
                    if replacement is not None:
                        with io.BytesIO(replacement) as left:
                            if not same_stream(left, right):
                                return False
                    else:
                        if info.file_size != targets[info.filename].file_size:
                            return False
                        with za.open(info) as left:
                            if not same_stream(left, right):
                                return False
            return True
    except (OSError, KeyError, ValueError, RuntimeError, NotImplementedError,
            zipfile.BadZipFile, zlib.error, etree.XMLSyntaxError):
        return False


def docm_target(docm_path: Path) -> Path:
    """DOCM과 같은 폴더에서 재포장 출력 경로를 선택한다.

    같은 이름의 DOCX가 있으면 VBA 제거와 내용 유형·관계 변환 후의 전체 패키지와
    비교한다. 파트 이름과 내용이 모두 같을 때만 기존 DOCX를 재사용한다.
    다르면 `.docm.docx` 경로를 사용하며, 그 경로에도 다른 문서가 있으면 거절한다."""
    stem_target = docm_path.parent / (docm_path.stem + ".docx")
    if not stem_target.exists():
        return stem_target
    if same_document_body(docm_path, stem_target):
        return stem_target
    fallback = docm_path.parent / (docm_path.name + ".docx")
    if fallback.exists() and not same_document_body(docm_path, fallback):
        raise FileExistsError(f"DOCM 산출 자리의 다른 문서를 보존합니다: {fallback}")
    return fallback


_CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_XML_DECL_RE = re.compile(rb"^\s*<\?xml[^>]*\?>\s*")
_XML_PARSER = etree.XMLParser(resolve_entities=False)


def _xml_out(original: bytes, root) -> bytes:
    """고친 패키지 XML 을 원본의 XML 선언과 함께 적는다."""
    decl = _XML_DECL_RE.match(original)
    return (decl.group(0) if decl else b"") + etree.tostring(root, encoding="UTF-8")


def _rewrite_content_types(data: bytes, dropped: set[str]) -> bytes:
    """주 파트의 내용 유형을 일반형으로 적고, 뺀 파트의 Override 를 지운다.

    XML 요소와 속성으로 고른다 — 따옴표 종류 · 속성 순서 · 공백은 같은 뜻이므로 표기 모양에 기대지 않는다.
    파트 이름은 대소문자를 가리지 않는다.
    `Default` 항목은 지우지 않는다 — `bin` 확장자 Default 는 OLE 개체 파트도
    함께 덮으므로 매크로 하나 때문에 지우면 남은 파트가 유형을 잃는다.
    """
    root = etree.fromstring(data, _XML_PARSER)
    gone = {"/" + p.lower() for p in dropped}
    for el in list(root):
        if el.tag == f"{{{_CT_NS}}}Override" and (el.get("PartName") or "").lower() in gone:
            root.remove(el)
        elif el.get("ContentType") == _MACRO_MAIN_TYPE:
            el.set("ContentType", _PLAIN_MAIN_TYPE)
    return _xml_out(data, root)


def _drop_relationships_to(data: bytes, rels_name: str, dropped: set[str]) -> bytes | None:
    """관계 파트에서 뺀 파트를 가리키는 내부 관계를 지운다. 지울 것이 없으면 `None` — 원본 바이트를 그대로 쓴다.

    대상은 관계 파트가 딸린 파트의 자리에서 푼 경로로 맞댄다(`word/_rels/document.xml.rels` 의 `vbaProject.bin`
    은 `word/vbaProject.bin`). 외부 관계(`TargetMode="External"`)는 패키지 파트가 아니므로 건드리지 않는다.
    """
    root = etree.fromstring(data, _XML_PARSER)
    base = posixpath.dirname(posixpath.dirname(rels_name))
    gone = {p.lower() for p in dropped}
    hit = []
    for el in root.iter(f"{{{_REL_NS}}}Relationship"):
        if el.get("TargetMode") == "External":
            continue
        target = unquote(el.get("Target") or "")
        path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(base, target))
        if path.lower() in gone:
            hit.append(el)
    if not hit:
        return None
    for el in hit:
        el.getparent().remove(el)
    return _xml_out(data, root)


def repackage_docm_to_docx(src: Path, output_file: Path) -> bool:
    """매크로 사용 문서를 일반 Word 문서로 다시 포장한다.

    DOCM은 OOXML 패키지이므로 LibreOffice로 다시 렌더링하지 않는다. VBA 파트를
    제거하고 내용 유형 및 VBA 관계를 변환해 python-docx가 읽을 수 있는 DOCX로 만든다.
    `word/document.xml`과 그림·스타일·삽입 객체 등 나머지 파트의 내용은 유지한다.
    `docm_target`은 이 변환을 적용한 전체 파트 구성과 내용으로 기존 출력을 비교한다.

    고유한 임시 파일에 완성한 뒤 출력 경로로 교체한다. 중단되면 이 호출의 임시 파일을 정리한다."""
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=f".{output_file.name}.", suffix=".part",
                                     dir=output_file.parent, delete=False) as temporary:
        tmp = Path(temporary.name)
    try:
        with zipfile.ZipFile(src) as zin:
            if "word/document.xml" not in {n.lower() for n in zin.namelist()}:
                return False
            drop = {n for n in zin.namelist() if n.lower() in _VBA_PARTS}
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    if info.filename in drop:
                        continue
                    data = zin.read(info.filename)
                    low = info.filename.lower()
                    if low == "[content_types].xml":
                        data = _rewrite_content_types(data, drop)
                    elif low.endswith(".rels"):
                        data = _drop_relationships_to(data, info.filename, drop) or data
                    zout.writestr(info, data)

        if not valid_docx(tmp):
            return False
        copy_file_atomic(tmp, output_file)
        return True
    except (OSError, zipfile.BadZipFile, etree.XMLSyntaxError):
        return False
    finally:
        tmp.unlink(missing_ok=True)


def conversion_target(doc_path: Path) -> Path:
    """원본 파일과 같은 폴더에서 DOCX 출력 경로를 선택한다.

    기본 출력은 `<stem>.docx`다. 그 경로에 변환 산출물이 아닌 다른 파일이 있으면
    원래 파일명에 `.docx`를 붙여 원본을 보존한다(`X.doc.docx`, `X.docx.docx`).
    OOXML 원본과 출력이 같은 파일이면 기존 경로를 그대로 사용한다.

    이 함수는 출력 이름만 선택한다. 이전 실행이 원본을 덮었는지 확인하거나
    원본을 복구하거나 오래된 다른 출력 경로를 삭제하지 않는다.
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

def valid_docx(path: Path) -> bool:
    """완성된 본문과 모든 XML·CRC를 확인하고 기존 파일은 그대로 둔다."""
    try:
        validate_docx(path)
        return True
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError,
            RuntimeError, NotImplementedError, zlib.error):
        return False


def valid_pptx(path: Path) -> bool:
    """배포·변환 프레젠테이션의 본문, CRC와 XML을 확인한다."""
    try:
        with zipfile.ZipFile(path) as archive:
            if "ppt/presentation.xml" not in archive.namelist() or archive.testzip() is not None:
                return False
            for name in archive.namelist():
                if name.endswith((".xml", ".rels")):
                    ET.fromstring(archive.read(name))
        return True
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError,
            RuntimeError, NotImplementedError, zlib.error):
        return False


def convert_to_docx(doc_path: Path, output_file: Path, soffice_path: str) -> str:
    """레거시 Word 문서를 임시 폴더에서 DOCX로 변환하고 검증 후 게시한다.

    LibreOffice가 고정 이름 `<stem>.docx`로 쓰는 동안 기존 파일을 덮지 않도록
    별도 출력 폴더를 사용한다. 목표 파일이 이미 있으면 검증 결과만 반환한다.
    """
    output_file.parent.mkdir(parents=True, exist_ok=True)
    if output_file.exists():
        return OUTCOME_OK if valid_docx(output_file) else OUTCOME_ERROR

    profile_dir = out_dir = None
    try:
        profile_dir = Path(tempfile.mkdtemp(prefix="lo_p10_"))
        out_dir = Path(tempfile.mkdtemp(prefix="loout_p10_"))
        cmd = [
            soffice_path,
            "--headless",
            f"-env:UserInstallation=file://{profile_dir}",
            "--convert-to", "docx",
            "--outdir", str(out_dir),
            str(doc_path),
        ]
        process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, start_new_session=(os.name == "posix"),
        )
        try:
            process.communicate(timeout=CONVERT_TIMEOUT_SEC)
        except subprocess.TimeoutExpired:
            stop_process_group(process)
            return OUTCOME_TIMEOUT
        except BaseException:
            stop_process_group(process)
            raise
        produced = out_dir / (doc_path.stem + ".docx")
        if process.returncode == 0 and produced.exists() and produced.stat().st_size > 0:
            publish_validated_conversion(produced, output_file, doc_path,
                        soffice=soffice_path, timeout=CONVERT_TIMEOUT_SEC)
            return OUTCOME_OK
        return OUTCOME_ERROR
    except (OSError, ValueError, TimeoutError):
        return OUTCOME_ERROR
    finally:
        if profile_dir is not None:
            shutil.rmtree(profile_dir, ignore_errors=True)
        if out_dir is not None:
            shutil.rmtree(out_dir, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="Phase-10: DOC→DOCX 변환")
    parser.add_argument("meeting_id", help="미팅 식별자 (예: TSGR2_123, TSGR2_131)")
    parser.add_argument("--wg", default="RAN2", choices=VALID_WGS,
                        help="Working Group (기본: RAN2)")
    parser.add_argument("--dry-run", action="store_true", help="통계만 확인, 변환 안 함")
    args = parser.parse_args()

    _configure_wg(args.wg)

    meeting_id = args.meeting_id
    if (Path(meeting_id).name != meeting_id or meeting_id in ("", ".", "..")
            or "\\" in meeting_id or "\x00" in meeting_id):
        parser.error("meeting_id는 회의 폴더 이름 하나여야 합니다.")
    derived_dir = DERIVED_DIR / meeting_id

    if not derived_dir.is_dir():
        print(f"[ERROR] derived 폴더 없음: {derived_dir}")
        sys.exit(1)

    print(f"=== Phase-10 작업 1: {meeting_id} DOC→DOCX 변환 ===\n")

    # 1. LibreOffice 확인
    soffice = check_libreoffice()
    if not soffice and not args.dry_run:
        print("[ERROR] LibreOffice가 설치되어 있지 않습니다.")
        print("  설치: sudo apt install -y libreoffice")
        sys.exit(1)

    # 2. 파일 통계 수집
    # case-insensitive 매칭 (Critical Coding Patterns)
    all_files = list(derived_dir.rglob("*"))
    all_files = [f for f in all_files if f.is_file()]

    if set(CONVERT_TARGETS) != _HANDLED_EXTENSIONS:
        raise RuntimeError(
            "변환 표와 처리 갈래가 어긋난다: "
            f"표만 {sorted(set(CONVERT_TARGETS) - _HANDLED_EXTENSIONS)} · "
            f"갈래만 {sorted(_HANDLED_EXTENSIONS - set(CONVERT_TARGETS))}")

    by_ext: dict[str, list[Path]] = {ext: [] for ext in CONVERT_TARGETS}
    for f in all_files:
        suffix = f.suffix.lower()
        if suffix in by_ext:
            by_ext[suffix].append(f)

    # `.docx` 라는 이름도 형식의 증거가 아니다(`ole_named_docx`). 내용이 옛 .doc 인 것은
    # 변환기로 보내고, 어떤 도구로도 열리지 않는 것(IRM · DRM)은 보내지 않고 따로 센다.
    docx_named = [f for f in all_files if f.suffix.lower() == ".docx"]
    drm_wrapped = [f for f in by_ext[".doc"] + docx_named if is_drm_wrapped(f)]
    drm_set = set(drm_wrapped)
    ole_kind = {f: ole_named_docx(f) for f in docx_named if f not in drm_set}
    ole_docx = [f for f, kind in ole_kind.items() if kind == "word97"]
    irm_encrypted = [f for f, kind in ole_kind.items() if kind == "irm"]
    # 이전 DRM 변환 산출물은 일반 DOCX에서 제외하고 실제 실행 시 삭제한다.
    drm_stale = sorted({s for f in drm_wrapped for s in stale_drm_derivatives(f)})
    docx_files = [f for f in docx_named if f not in drm_set and ole_kind[f] is None
                  and f not in set(drm_stale)]
    # `.doc` 입력의 실제 형식이 OOXML이면 재변환하지 않고 DOCX 경로를 연결한다.
    doc_named = [f for f in by_ext[".doc"] if f not in drm_set]
    named_ooxml = [f for f in doc_named if is_ooxml(f)]
    # 내용이 옛 .doc 인 `.docx` 는 `.doc` 과 같은 갈래로 변환한다. 산출 이름의 자리를 원본
    # 자신이 차지하고 있으므로 `conversion_target` 이 확장자를 겹쳐 적는다(`X.docx.docx`).
    doc_files = [f for f in doc_named if f not in set(named_ooxml)] + ole_docx
    pptx_files = [f for f in all_files if f.suffix.lower() == ".pptx"]
    ppt_files = by_ext[".ppt"]
    # DOCM은 OOXML 패키지를 재포장하고, RTF는 LibreOffice로 변환한다.
    # 두 형식으로 제출된 회의록도 이후 파서에 전달되도록 각각 처리한다.
    docm_files = by_ext[".docm"]
    rtf_files = by_ext[".rtf"]
    other_files = [f for f in all_files if f.suffix.lower() not in
                   set(CONVERT_TARGETS) | {".docx", ".pptx", ".zip"}]
    zip_files = [f for f in all_files if f.suffix.lower() == ".zip"]

    print(f"[통계] derived/{meeting_id}/")
    print(f"  DOCX: {len(docx_files)} (변환 불필요)")
    print(f"  DOC:  {len(doc_files)} (변환 필요)")
    print(f"  DOC(내용은 docx): {len(named_ooxml)} (이름만 붙임)")
    print(f"  DOCX(내용은 옛 doc): {len(ole_docx)} (변환 필요, DOC 에 포함)")
    print(f"  IRM 암호화: {len(irm_encrypted)} (열 수 없음, 변환 제외)")
    print(f"  DRM 래퍼: {len(drm_wrapped)} (열 수 없음, 변환 제외)")
    print(f"  DRM 래퍼의 옛 변환물: {len(drm_stale)} (지움)")
    print(f"  DOCM: {len(docm_files)} (재포장)")
    print(f"  RTF:  {len(rtf_files)} (변환 필요)")
    print(f"  PPTX: {len(pptx_files)} (변환 불필요)")
    print(f"  PPT:  {len(ppt_files)} (변환 필요)")
    print(f"  ZIP:  {len(zip_files)} (nested, 보존)")
    print(f"  기타: {len(other_files)}")
    print(f"  합계: {len(all_files)}")

    if args.dry_run:
        print("\n[DRY RUN] 변환 생략.")
        return

    if not all_files:
        print("[ERROR] 변환·확인할 파일이 없습니다.")
        return 1

    for stale in drm_stale:
        stale.unlink()

    # 3. 변환 실행 (제자리 — DOCX/PPTX 는 이미 최종 형식이라 손대지 않는다)
    success_count = 0
    invalid_final = ({f for f in docx_files if not valid_docx(f)}
                     | {f for f in pptx_files if not valid_pptx(f)})
    fail_count = len(invalid_final)
    for f in sorted(invalid_final):
        print(f"  [WARN] 기존 OOXML 검증 실패·파일 보존: {f.relative_to(derived_dir)}")
    timeout_count = 0
    occupied_count = 0
    named_count = 0
    already_final = len(docx_files) + len(pptx_files) - len(invalid_final)

    def index_sibling_names(paths: list[Path]) -> dict[Path, dict[str, Path]]:
        """대상 파일이 놓인 디렉토리별 소문자 이름과 실제 경로.

        PPT 쪽은 아직 이름 충돌을 건너뛰기로 처리한다. 파일마다 디렉토리를 다시
        훑으면 같은 디렉토리를 수백 번 읽으므로 한 번만 읽어 둔다.
        """
        index: dict[Path, dict[str, Path]] = {}
        for p in paths:
            if p.parent not in index:
                index[p.parent] = {c.name.lower(): c for c in p.parent.iterdir()
                                   if c.is_file()}
        return index

    sibling_names = index_sibling_names(ppt_files)

    def target_occupied(src: Path, suffix: str) -> Path | None:
        """변환 결과가 쓸 이름을 이미 다른 파일이 쓰고 있는가 (case-insensitive)."""
        return sibling_names[src.parent].get(f"{src.stem}{suffix}".lower())

    # 3-0. 이름만 .doc 인 docx — 변환할 것이 없다. 하류가 찾을 이름만 붙인다.
    if named_ooxml:
        print(f"\n[0/4] 이름만 붙이기: {len(named_ooxml)} files")
        for f in sorted(named_ooxml):
            if not valid_docx(f):
                fail_count += 1
                print(f"  [WARN] OOXML 검증 실패: {f.relative_to(derived_dir)}")
                continue
            target = conversion_target(f)
            if target.exists():
                # 같은 원본 파일은 재사용한다. 다른 파일은 변환 산출물 판정과
                # LibreOffice 생성 정보가 모두 일치할 때만 원본 바이트로 교체한다.
                if target.samefile(f) or not (is_own_derivative(target)
                                              and is_libreoffice_output(target)):
                    continue
            try:
                link_or_copy(f, target)
                named_count += 1
            except OSError as e:
                fail_count += 1
                print(f"  [WARN] 이름 붙이기 실패: {f.relative_to(derived_dir)} — {e}")

    # 3-1. DOCM → DOCX 재포장 (렌더 없이 본문 바이트를 그대로 옮긴다)
    print(f"\n[1/4] DOCM→DOCX 재포장: {len(docm_files)} files")
    for f in sorted(docm_files):
        target = docm_target(f)
        if target.name != f.stem + ".docx":
            occupied_count += 1
        if target.exists():
            if valid_docx(target) and same_document_body(f, target):
                continue
            if target not in invalid_final:
                fail_count += 1
            print(f"  [WARN] 기존 재포장 산출물을 보존합니다: {target.relative_to(derived_dir)}")
            continue
        if repackage_docm_to_docx(f, target):
            success_count += 1
        else:
            fail_count += 1
            print(f"  [WARN] 재포장 실패: {f.relative_to(derived_dir)}")

    # 3-2. DOC → DOCX 변환
    print(f"\n[2/4] DOC→DOCX 변환: {len(doc_files)} files")
    for i, f in enumerate(sorted(doc_files), 1):
        target = conversion_target(f)
        # OLE 형식의 `.docx`는 원본 경로와 출력 경로를 분리하기 위해 확장자를 추가한다.
        if target.name != f.stem + ".docx" and f.suffix.lower() != ".docx":
            occupied_count += 1
        outcome = convert_to_docx(f, target, soffice)
        if outcome == OUTCOME_OK:
            success_count += 1
        elif outcome == OUTCOME_TIMEOUT:
            timeout_count += 1
            print(f"  [WARN] 시간초과({CONVERT_TIMEOUT_SEC}s): "
                  f"{f.relative_to(derived_dir)}")
        else:
            if target not in invalid_final:
                fail_count += 1
            print(f"  [WARN] 열지 못함: {f.relative_to(derived_dir)}")

        if i % 50 == 0:
            print(f"  진행: {i}/{len(doc_files)}")

    # 3-3. RTF → DOCX 변환
    print(f"\n[3/4] RTF→DOCX 변환: {len(rtf_files)} files")
    for f in sorted(rtf_files):
        target = conversion_target(f)
        if target.name != f.stem + ".docx":
            occupied_count += 1
        outcome = convert_to_docx(f, target, soffice)
        if outcome == OUTCOME_OK:
            success_count += 1
        elif outcome == OUTCOME_TIMEOUT:
            timeout_count += 1
            print(f"  [WARN] 시간초과({CONVERT_TIMEOUT_SEC}s): "
                  f"{f.relative_to(derived_dir)}")
        else:
            if target not in invalid_final:
                fail_count += 1
            print(f"  [WARN] 열지 못함: {f.relative_to(derived_dir)}")

    # 3-4. PPT → PPTX 변환
    print(f"\n[4/4] PPT→PPTX 변환: {len(ppt_files)} files")
    for f in ppt_files:
        occupied = target_occupied(f, ".pptx")
        if occupied is not None:
            occupied_count += 1
            if occupied not in invalid_final and not valid_pptx(occupied):
                fail_count += 1
            continue

        # 워드 갈래와 같이 변환마다 사용자 프로필을 따로 준다. 주지 않으면 같은 때 도는
        # 다른 soffice 와 기본 프로필 하나를 함께 쓰는데, phase-0 변환을 작업자 여럿으로
        # 그렇게 돌렸을 때 stderr 없이 실패한 문서가 나왔다.
        profile_dir = Path(tempfile.mkdtemp(prefix="lo_p10_"))
        out_dir = None
        try:
            out_dir = Path(tempfile.mkdtemp(prefix=".loout-ppt-", dir=f.parent))
        except BaseException:
            shutil.rmtree(profile_dir, ignore_errors=True)
            raise
        cmd = [soffice, "--headless", f"-env:UserInstallation=file://{profile_dir}",
               "--convert-to", "pptx", "--outdir", str(out_dir), str(f)]
        # Word 변환과 같은 CONVERT_TIMEOUT_SEC 제한 시간을 적용한다.
        try:
            # 시간 초과 때는 프로세스 그룹째 끝낸다. soffice 는 oosplash 아래에
            # soffice.bin 을 자식 프로세스로 띄우므로, 바깥 프로세스만 죽이면
            # soffice.bin 이 남아 메모리를 계속 잡는다.
            process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, start_new_session=(os.name == "posix"))
            try:
                process.wait(timeout=CONVERT_TIMEOUT_SEC)
            except subprocess.TimeoutExpired:
                stop_process_group(process)
                raise
            except BaseException:
                stop_process_group(process)
                raise
            expected = out_dir / (f.stem + ".pptx")
            if process.returncode == 0 and valid_pptx(expected):
                (f.parent / expected.name).hardlink_to(expected)
                success_count += 1
            else:
                fail_count += 1
                print(f"  [WARN] 열지 못함: {f.relative_to(derived_dir)}")
        except subprocess.TimeoutExpired:
            timeout_count += 1
            print(f"  [WARN] 시간초과({CONVERT_TIMEOUT_SEC}s): "
                  f"{f.relative_to(derived_dir)}")
        except Exception:
            fail_count += 1
            print(f"  [WARN] 열지 못함: {f.relative_to(derived_dir)}")
        finally:
            shutil.rmtree(profile_dir, ignore_errors=True)
            shutil.rmtree(out_dir, ignore_errors=True)

    # 4. 결과 요약
    total_transformed = sum(1 for _ in derived_dir.rglob("*") if _.is_file())
    print("\n=== 완료 ===")
    print(f"  경로: {derived_dir}")
    print(f"  변환 불필요: {already_final}")
    print(f"  변환 성공: {success_count}")
    print(f"  이름만 붙임: {named_count}")
    print(f"  변환 실패(열지 못함): {fail_count}")
    print(f"  변환 실패(시간초과): {timeout_count}")
    print(f"  총 파일: {total_transformed}")
    if occupied_count:
        print(f"  같은 이름을 배포본이 쓰고 있어 확장자를 겹쳐 적음: {occupied_count}건")
        print("         (`X.doc` -> `X.doc.docx`) 배포본을 덮지 않고 둘 다 남긴다.")

    # 5. 1:1 대응 검증 (Critical Coding Patterns)
    # 산출 이름은 `conversion_target` 이 정한다. `stem + .docx` 만 보면 충돌 자리와
    # 이름만 .doc 인 자리를 미변환으로 잘못 센다.
    checked = doc_files + named_ooxml
    raw_doc_count = len(checked)
    transformed_docx_from_doc = sum(1 for f in checked if valid_docx(conversion_target(f)))
    print(f"\n[검증] DOC→DOCX 1:1 대응: {transformed_docx_from_doc}/{raw_doc_count}")
    if transformed_docx_from_doc < raw_doc_count:
        print(f"  [WARN] {raw_doc_count - transformed_docx_from_doc}건 미변환")
    if drm_wrapped or irm_encrypted:
        print(f"  [WARN] 열 수 없어 변환하지 않음: DRM {len(drm_wrapped)}건 · IRM {len(irm_encrypted)}건")
        for f in sorted(drm_wrapped + irm_encrypted):
            print(f"    - {f.relative_to(derived_dir)}")

    # PPT 입력마다 유효한 PPTX가 있는지 확인한다. 기존 출력과 새 출력 모두
    # 변환 단계에서 사용한 같은 파일명 색인과 검증 함수로 확인한다.
    if ppt_files:
        transformed_pptx = sum(
            1 for f in ppt_files
            if valid_pptx(target_occupied(f, ".pptx") or (f.parent / (f.stem + ".pptx"))))
        print(f"[검증] PPT→PPTX 1:1 대응: {transformed_pptx}/{len(ppt_files)}")
        if transformed_pptx < len(ppt_files):
            print(f"  [WARN] {len(ppt_files) - transformed_pptx}건 미변환(PPT)")

    # Phase-10 §4.2: 파이프라인 메트릭 수집용
    import json as _json
    print("##METRICS##" + _json.dumps({
        "collected_files": len(all_files),
        "transform_success": success_count,
        "transform_named_only": named_count,
        "transform_fail": fail_count,
        "transform_timeout": timeout_count,
        "already_final": already_final,
        "target_occupied": occupied_count,
        "drm_wrapped": len(drm_wrapped),
        "irm_encrypted": len(irm_encrypted),
        "total_transformed": total_transformed,
    }))

    return 1 if (fail_count or timeout_count) else 0


if __name__ == "__main__":
    raise SystemExit(main())
