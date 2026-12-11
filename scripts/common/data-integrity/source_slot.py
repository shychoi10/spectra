"""하드링크로 공유된 원본 파일을 다른 경로에 영향을 주지 않고 갱신한다.

`source` 디렉토리의 중복 파일은 하드링크로 같은 inode를 공유할 수 있다.
기존 파일을 직접 덮어쓰거나 이어받으면 다른 회의·릴리스의 링크에서도 내용이 바뀐다.
이 모듈은 수정할 경로에 별도 inode를 마련해 이러한 변경 전파를 방지한다.

- 이어받기에는 `unshare()`로 기존 내용을 복사한 후 해당 경로만 교체한다.
- 전체 교체에는 `write_bytes_atomic()`으로 임시 파일을 완성한 후 목적지를 교체한다.

임시 파일은 호출마다 고유한 형제 폴더 안에 만든다. 기존 임시 이름의 하드링크를
덮어쓰지 않으며, 겹친 호출도 서로의 임시 파일을 지우거나 교체하지 않는다.
`check_source_write_discipline.py` 는 aria2c 가드와 임시 이름 잔존을 검사한다.
파이썬 쓰기의 실제 목적지 판정은 조언으로만 남긴다.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(_ROOT / "scripts" / "common" / "common"))
import zip_names  # noqa: E402 — 플래그 없이 담긴 UTF-8 이름을 되찾아 푼다

__all__ = [
    "is_shared",
    "unshare",
    "unshare_aria2c_targets",
    "write_bytes_atomic",
    "open_atomic",
    "extractall_unshared",
]

_TMP_SUFFIX = ".unshare-tmp"


@contextmanager
def _temporary_path(path: Path):
    """목적지와 같은 파일시스템에 고유한 임시 경로를 제공한다.

    임시 파일은 현재 umask를 적용해 생성한다. 공유 파일을 분리할 때는
    copystat으로 원본 속성도 복사한다. 폴더 접미사는 중단 흔적 검사에 사용한다.
    """
    with tempfile.TemporaryDirectory(prefix=".source-slot-", suffix=_TMP_SUFFIX,
                                     dir=path.parent) as work:
        yield Path(work) / "payload"


def is_shared(path: Path) -> bool:
    """경로의 하드링크 수가 1보다 큰지 반환한다. 경로가 없으면 False다."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    return st.st_nlink > 1


def unshare(path: Path) -> bool:
    """공유 파일을 복사하여 해당 경로만 별도 inode를 사용하게 한다.

    복사와 속성 복제가 성공한 뒤 목적지를 교체한다. 그 전까지 기존 파일을 유지한다.
    공유되지 않은 파일은 변경하지 않는다.

    Returns:
        별도 inode로 교체했으면 True, 공유되지 않았으면 False.
    """
    if not is_shared(path):
        return False
    with _temporary_path(path) as tmp:
        shutil.copyfile(path, tmp)
        shutil.copystat(path, tmp)
        os.replace(tmp, path)
    return True


def unshare_aria2c_targets(input_file: Path) -> int:
    """aria2c 입력의 목적지 중 하드링크를 공유하는 파일을 별도 inode로 교체한다.

    aria2c는 이어받기 대상 파일을 직접 수정한다. 입력 파일의 `dir=`/`out=`로
    목적지를 확인하고, 실행 전에 공유 파일을 분리하여 다른 링크의 내용을 보존한다.

    Returns:
        별도 inode로 교체한 파일 수.
    """
    if not Path(input_file).exists():
        return 0
    broken = 0
    cur_dir: str | None = None
    cur_out: str | None = None

    def flush() -> None:
        nonlocal broken, cur_dir, cur_out
        if cur_dir and cur_out:
            target = Path(cur_dir) / cur_out
            if unshare(target):
                broken += 1
        cur_dir = cur_out = None

    with open(input_file, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            if line.startswith("dir="):
                cur_dir = line[4:]
            elif line.startswith("out="):
                cur_out = line[4:]
            elif not raw.startswith((" ", "\t")):
                # 들여쓰기 없는 줄 = 다음 URL. 앞 항목을 마감한다.
                flush()
    flush()
    return broken


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """새 파일을 완성한 후 목적지를 교체하여 기존 inode의 내용을 보존한다."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _temporary_path(path) as tmp:
        tmp.write_bytes(data)
        os.replace(tmp, path)


@contextmanager
def open_atomic(path: Path, mode: str = "wb", **kwargs):
    """임시 파일에 쓸 스트림을 제공하고 정상 종료 후 목적지를 교체한다.

    스트리밍 다운로드처럼 전체 내용을 메모리에 보관하지 않을 때 사용한다.
    쓰기 도중 예외가 발생하면 기존 파일을 유지하고 임시 파일을 정리한다.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _temporary_path(path) as tmp:
        with open(tmp, mode, **kwargs) as fh:
            yield fh
        os.replace(tmp, path)


def _extract_target(dest: Path, member: zipfile.ZipInfo) -> Path:
    """`zipfile` 이 이 멤버를 실제로 쓰는 경로.

    `zipfile` 은 멤버 이름의 드라이브 · 앞 '/' · 빈 요소 · '.' · '..' 를 버리고 푼다.
    `dest / member.filename` 을 그대로 쓰면 `../x` · `/x` 같은 이름에서 실제로 쓰는
    자리와 갈린다. 같은 규칙으로 목적지를 만든다.
    """
    arcname = member.filename.replace("/", os.path.sep)
    if os.path.altsep:
        arcname = arcname.replace(os.path.altsep, os.path.sep)
    arcname = os.path.splitdrive(arcname)[1]
    arcname = os.path.sep.join(
        x for x in arcname.split(os.path.sep) if x not in ("", os.path.curdir, os.path.pardir))
    return Path(os.path.normpath(os.path.join(dest, arcname)))


def extractall_unshared(zf: zipfile.ZipFile, dest: Path) -> None:
    """덮어쓸 경로의 하드링크 공유를 해제한 후 ZIP을 푼다.

    `extractall`은 기존 파일을 직접 덮어쓴다. 덮어쓸 경로의 공유를 먼저 해제하여
    다른 하드링크의 내용을 보존한다. 대상 경로는 `_extract_target`으로 계산한다.
    """
    dest = Path(dest)
    members = zip_names.members(zf)
    for member in members:
        if member.is_dir():
            continue
        unshare(_extract_target(dest, member))
    zf.extractall(dest, members=members)
