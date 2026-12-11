#!/usr/bin/env python3
"""nested_zip_verification.py — 중첩 ZIP의 추출 멤버 바이트를 대조한다.

Spec: docs/common/process/implementation_process.md ZIP 원본·추출본 대조.
Ontology: 해당 없음 (파일 내용·멤버 신원 검사).
Cycle: 멤버 목록 → 전체 파일 크기·CRC·SHA → 삭제 전 재검증.
LLM 호출: 0건. 원본·추출본을 읽으며 파일을 쓰거나 삭제하지 않는다.
"""
import hashlib
from pathlib import Path, PurePosixPath
import zipfile


def _digest(stream):
    value = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        value.update(block)
    return value.digest()


def verify_extracted_zip(path: Path, *, extracted_root: Path | None = None) -> tuple[bool, str]:
    """Support in-place extraction and the older complete stem-directory layout.

    Empty folders, partial contents, unsafe members and unreadable ZIPs retain
    the source. Reading archive streams also checks their CRC values.
    """
    path = Path(path)
    try:
        if path.is_symlink():
            return False, 'source ZIP is a symlink'
        with zipfile.ZipFile(path) as archive:
            members = [i for i in archive.infolist() if not i.is_dir()
                       and not (len(PurePosixPath(i.filename).parts) > 1
                                and PurePosixPath(i.filename).parts[0] == '__MACOSX')]
            if not members or len({i.filename for i in members}) != len(members):
                return False, 'empty retained population or duplicate member names'
            for info in members:
                parts = PurePosixPath(info.filename).parts
                if (not parts or info.filename.startswith('/') or '\\' in info.filename
                        or '..' in parts or ':' in parts[0]):
                    return False, 'unsafe archive member'
            # All members must match within one complete layout.
            roots = [Path(extracted_root)] if extracted_root is not None else [path.parent, path.parent/path.stem]
            for root in roots:
                if root.is_symlink() or (extracted_root is None and not root.resolve().is_relative_to(path.parent.resolve())):
                    continue
                complete = True
                for info in members:
                    target = root/info.filename
                    if (not target.is_file() or target.is_symlink()
                            or target.resolve() == path.resolve()
                            or not target.resolve().is_relative_to(root.resolve())
                            or target.stat().st_size != info.file_size):
                        complete = False
                        break
                    with archive.open(info) as original, target.open('rb') as extracted:
                        if _digest(original) != _digest(extracted):
                            complete = False
                            break
                if complete:
                    return True, f'{len(members)} member files match size, CRC and SHA256'
        return False, 'extracted member files are missing or differ'
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError) as exc:
        return False, f'verification failed: {exc}'
