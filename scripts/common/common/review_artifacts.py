"""온톨로지 검수 파일의 저장 경로를 구성하고 기록된 SHA256과 크기를 대조합니다.

Spec: docs/common/standards/naming_conventions.md §7.4·§7.5.
현재 산출물은 WG와 작업별 경로에 쓰고, 보존된 파일은 기록된 경로와 SHA256으로 찾습니다.
LLM 호출: 0건. 경로 해석과 읽기 검증만 수행합니다.

파일을 실행하거나 작업을 재개하기 위한 조건은 호출자가 따로 검증합니다.
"""

from __future__ import annotations

from datetime import datetime
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import stat
from types import MappingProxyType

from common import axis


LEGACY_REVIEW_ROOT = PurePosixPath("logs/common/verification/ontology_system_review")
REVIEW_ROOT = PurePosixPath("logs/common/verification/ontology-system-review")

# 새 실행은 WG별 현재 경로를 사용합니다. 공통 루트의 이전 표기만 호환합니다.
# 파일·하위 디렉토리의 개별 이동 경로는 등록된 경우에만 해석합니다.
DIRECTORY_RENAMES = MappingProxyType({"": ""})
DIRECTORY_WORKGROUPS = MappingProxyType({"": None})
RECEIPT_RENAMES = MappingProxyType({})
ROOT_FILE_LAYOUT = MappingProxyType({})
NESTED_FILE_LAYOUT = MappingProxyType({})
FILE_ONLY_PARENTS = frozenset()
RECORDED_FILE_RELOCATIONS = MappingProxyType({})


def _relative(value):
    if not isinstance(value, str) or not value or "\x00" in value or "\\" in value:
        raise ValueError("canonical repository-relative path required")
    if re.match(r"^[A-Za-z]:", value):
        raise ValueError("repository-relative path required")
    relative = PurePosixPath(value)
    if (relative.is_absolute() or any(part in {".", ".."} for part in value.split("/"))
            or str(relative) != value):
        raise ValueError("canonical repository-relative path required")
    return relative


def _validate_layout(directories, receipts, workgroups=None, root_files=None, nested_files=None,
                     file_only_parents=()):
    workgroups = workgroups or {}
    if len({(workgroups.get(old), new) for old, new in directories.items()}) != len(directories):
        raise ValueError("legacy directory relocation collision")
    if len(set(receipts.values())) != len(receipts):
        raise ValueError("legacy receipt relocation collision")
    if set(receipts) & set(receipts.values()):
        raise ValueError("legacy receipt names overlap current receipt names")
    root_files = root_files or {}
    for parent in file_only_parents:
        _relative(parent)
        if parent in directories:
            raise ValueError("mixed artifact parent must not have a directory fallback")
    targets = []
    for old, (wg, name) in root_files.items():
        for component in (old, name):
            if (not isinstance(component, str) or component in {"", ".", ".."}
                    or any(mark in component for mark in ("/", "\\", "\x00"))):
                raise ValueError("root artifact basename required")
        if wg is not None and wg not in axis.WG_REGISTRY:
            raise ValueError("declared root artifact workgroup required")
        targets.append((wg, PurePosixPath(name)))
    for old, (wg, name) in (nested_files or {}).items():
        old_path, target_path = _relative(old), _relative(name)
        if len(old_path.parts) < 2 or len(target_path.parts) < 2:
            raise ValueError("nested artifact coordinate required")
        if wg is not None and wg not in axis.WG_REGISTRY:
            raise ValueError("declared nested artifact workgroup required")
        targets.append((wg, target_path))
    if len(targets) != len(set(targets)):
        raise ValueError("legacy artifact relocation collision")
    directory_targets = {(workgroups.get(old), PurePosixPath(new))
                         for old, new in directories.items()}
    for wg, path in targets:
        if any(group == wg and directory.is_relative_to(path)
               for group, directory in directory_targets):
            raise ValueError("legacy file and directory relocation collision")
        if any(group == wg and other != path and other.is_relative_to(path)
               for group, other in targets):
            raise ValueError("legacy artifact ancestor relocation collision")


_validate_layout(DIRECTORY_RENAMES, RECEIPT_RENAMES, DIRECTORY_WORKGROUPS,
                 ROOT_FILE_LAYOUT, NESTED_FILE_LAYOUT, FILE_ONLY_PARENTS)


def _without_symlinks(path):
    for part in (path, *path.parents):
        if part.is_symlink():
            raise ValueError("recorded path crosses a symlink boundary")


def _root(root):
    root = Path(root).absolute()
    _without_symlinks(root)
    if not root.is_dir():
        raise ValueError("repository root must be an existing directory")
    return root


def _workgroup(wg):
    if (not isinstance(wg, str)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*", wg)
            or wg not in axis.WG_REGISTRY
            or axis.tsg_of(wg) not in axis.TSG_REGISTRY):
        raise ValueError("declared workgroup identity required")
    return wg


def review_root(root, wg=None):
    """공유 또는 WG 전용 검수 디렉토리 경로를 반환합니다. 디렉토리는 생성하지 않습니다."""
    root = _root(root)
    path = (root.joinpath(*REVIEW_ROOT.parts) if wg is None else
            axis.tree_path("logs_common", wg=_workgroup(wg), root=root)
            / "verification" / "ontology-system-review")
    _without_symlinks(path)
    return path


def review_role(root, role, wg=None):
    """새 실행에 사용할 역할 디렉토리를 구성합니다."""
    if not isinstance(role, str) or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", role):
        raise ValueError("kebab-case review role required")
    path = review_root(root, wg) / role
    _without_symlinks(path)
    return path


def review_run_name(stamp, wg=None, *, variant=None):
    """UTC 시각과 선택한 WG·변형 이름으로 실행 디렉토리명을 구성합니다."""
    if (not isinstance(stamp, str)
            or not re.fullmatch(r"\d{8}T\d{6}\.\d{6}Z", stamp)):
        raise ValueError("UTC run stamp required")
    try:
        datetime.strptime(stamp, "%Y%m%dT%H%M%S.%fZ")
    except ValueError as exc:
        raise ValueError("valid UTC run stamp required") from exc
    pieces = [stamp]
    if wg is not None:
        pieces.append(_workgroup(wg).replace("_", "-"))
    if variant is not None:
        if not isinstance(variant, str) or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", variant):
            raise ValueError("kebab-case run variant required")
        pieces.append(variant)
    return "-".join(pieces)


def review_run(root, role, stamp, wg=None, *, variant=None):
    """WG별 작업 경로 아래에 UTC 시각과 변형 이름을 반영한 실행 경로를 반환합니다."""
    path = review_role(root, role, wg) / review_run_name(stamp, variant=variant)
    _without_symlinks(path)
    return path


def relocated_coordinate(recorded_path):
    """등록된 옛 경로를 현재 경로로 변환합니다. 파일을 열거나 생성하지 않습니다."""
    relative = _relative(recorded_path)
    if recorded_path in RECORDED_FILE_RELOCATIONS:
        return _relative(RECORDED_FILE_RELOCATIONS[recorded_path])
    if not relative.is_relative_to(LEGACY_REVIEW_ROOT):
        return relative
    suffix = relative.relative_to(LEGACY_REVIEW_ROOT)
    if not suffix.parts:
        raise ValueError("recorded artifact file required")
    parent = str(suffix.parent)
    parent = "" if parent == "." else parent
    if str(suffix) in NESTED_FILE_LAYOUT:
        wg, name = NESTED_FILE_LAYOUT[str(suffix)]
        base = (REVIEW_ROOT if wg is None else PurePosixPath(
            axis.tree_path("logs_common", wg=wg, root=Path(".")).as_posix())
            / "verification" / "ontology-system-review")
        return base / name
    if parent not in DIRECTORY_RENAMES:
        raise ValueError("unknown legacy review directory")
    target_parent = DIRECTORY_RENAMES[parent]
    wg = DIRECTORY_WORKGROUPS[parent]
    name = suffix.name
    if not parent and name in ROOT_FILE_LAYOUT:
        wg, name = ROOT_FILE_LAYOUT[name]
    base = (REVIEW_ROOT if wg is None else PurePosixPath(
        axis.tree_path("logs_common", wg=wg, root=Path(".")).as_posix())
        / "verification" / "ontology-system-review")
    return base / target_parent / name


def current_review_input(root, relative_name, *, wg=None):
    """현재 입력의 이관 전후 주소를 선택합니다. 과거 바이트 증명은 하지 않습니다.

    이 함수는 현재 경로와 이관 목록에 등록된 옛 경로 중 하나를 선택합니다.
    두 경로에 파일이 함께 있으면 거절합니다. SHA256 대조는 resolve_recorded_path가 수행합니다.
    양쪽 모두 없으면 현재 주소를 반환하여 기존 선택 입력의 존재 검사와 필수
    입력의 일반적인 읽기 실패를 유지합니다. 파일이나 디렉토리는 생성하지 않습니다.
    """
    relative = _relative(relative_name)
    parent = str(relative.parent)
    parent = "" if parent == "." else parent
    if not parent and relative.name in ROOT_FILE_LAYOUT:
        if ROOT_FILE_LAYOUT[relative.name] != (wg, relative.name):
            raise ValueError("current artifact coordinate required instead of legacy alias")
    if str(relative) in NESTED_FILE_LAYOUT:
        if NESTED_FILE_LAYOUT[str(relative)] != (wg, str(relative)):
            raise ValueError("current artifact coordinate required instead of legacy alias")
    root = _root(root)
    current = review_root(root, wg).joinpath(*relative.parts)
    original = None
    reverse_directories = {(DIRECTORY_WORKGROUPS[old], new): old
                           for old, new in DIRECTORY_RENAMES.items()}
    reverse_files = {new: old for old, new in ROOT_FILE_LAYOUT.items()}
    reverse_nested = {new: old for old, new in NESTED_FILE_LAYOUT.items()}
    if (wg, str(relative)) in reverse_nested:
        original = root.joinpath(*LEGACY_REVIEW_ROOT.parts, reverse_nested[wg, str(relative)])
    elif not parent and (wg, relative.name) in reverse_files:
        original = root.joinpath(*LEGACY_REVIEW_ROOT.parts, reverse_files[wg, relative.name])
    elif (wg, parent) in reverse_directories:
        old_parent = reverse_directories[wg, parent]
        old_suffix = str(PurePosixPath(old_parent) / relative.name)
        if (old_suffix in NESTED_FILE_LAYOUT
                and NESTED_FILE_LAYOUT[old_suffix] != (wg, str(relative))):
            raise ValueError("current artifact scope and coordinate must match its exact declaration")
        original = root.joinpath(*LEGACY_REVIEW_ROOT.parts, old_suffix)
    for path in (current, original):
        if path is not None:
            _without_symlinks(path)
    current_exists = os.path.lexists(current)
    original_exists = original is not None and os.path.lexists(original)
    if current_exists and original_exists:
        raise ValueError("ambiguous old and current input coordinates")
    selected = original if original_exists else current
    if os.path.lexists(selected) and not stat.S_ISREG(selected.lstat().st_mode):
        raise ValueError("current input must be a regular file")
    return selected


def _verified_file(path, expected_sha256, expected_bytes):
    _without_symlinks(path)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("recorded artifact must be a regular file")
    # A path may change to a FIFO after lstat. Open without blocking so fstat
    # can reject that replacement; regular-file reads retain their usual behavior.
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("recorded artifact must be a regular file")
        digest = hashlib.sha256()
        size = 0
        while chunk := os.read(descriptor, 1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
        after = os.fstat(descriptor)
        _without_symlinks(path)
        named = path.lstat()
        identity = lambda value: (
            value.st_dev, value.st_ino, value.st_size,
            value.st_mtime_ns, value.st_ctime_ns,
        )
        if identity(before) != identity(after) or identity(after) != identity(named):
            raise ValueError("recorded artifact changed while reading")
        if digest.hexdigest() != expected_sha256:
            raise ValueError("recorded artifact SHA256 mismatch")
        if expected_bytes is not None and size != expected_bytes:
            raise ValueError("recorded artifact byte count mismatch")
    finally:
        os.close(descriptor)
    return path


def resolve_recorded_path(root, recorded_path, expected_sha256, *, expected_bytes=None):
    """원래 또는 이관된 동일 바이트 파일을 찾습니다. 실행 재개를 허가하지 않습니다.

    옛 주소와 새 주소가 함께 존재하면 어느 쪽도 선택하지 않습니다. 기존 주소의
    변조를 다른 사본으로 회피하지 않으며, 등록되지 않은 옛 디렉토리는 이동 경로를
    추정하지 않습니다. 현재 코드 등 일반 파일은 기록된 경로에서 그대로 검증합니다.
    반환값은 이 함수가 읽은 시점의 바이트 검증 결과입니다. 이후 경로를 다시 여는
    호출까지 원자적으로 묶지 않으며, 실행/재개 계약은 호출자가 따로 검증합니다.
    """
    relative = _relative(recorded_path)
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("lowercase SHA256 binding required")
    if expected_bytes is not None and (type(expected_bytes) is not int or expected_bytes < 0):
        raise ValueError("nonnegative integer byte count required")
    root = _root(root)
    original = root.joinpath(*relative.parts)
    _without_symlinks(original)
    try:
        relocated = relocated_coordinate(recorded_path)
    except ValueError:
        if os.path.lexists(original):
            return _verified_file(original, expected_sha256, expected_bytes)
        raise
    target = root.joinpath(*relocated.parts)
    _without_symlinks(target)
    original_exists = os.path.lexists(original)
    target_exists = os.path.lexists(target)
    if original != target and original_exists and target_exists:
        raise ValueError("ambiguous old and relocated artifact coordinates")
    selected = original if original_exists else target
    if not os.path.lexists(selected):
        raise FileNotFoundError("bound recorded artifact is absent")
    return _verified_file(selected, expected_sha256, expected_bytes)
