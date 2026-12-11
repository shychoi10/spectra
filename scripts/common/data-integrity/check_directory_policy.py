#!/usr/bin/env python3
"""check_directory_policy.py — 디렉토리·파일 정리 정책 자동 검증.

목적:
  CLAUDE.md "🟡 디렉토리·파일 정리 정책" 의 항목들을
  자동으로 검사하여 위반 시 즉시 보고.

검사 항목:
  1. archive 디렉토리 신설 여부 (이름이 `_archive` 로 시작하는 디렉토리)
  2. 빈 디렉토리 (vectordb 파서 출력 figures/media 제외)
  3. 다버전 파일 (stem 이 `_vN` 으로 끝나거나 `_FINAL` · `_old` · `_bak` 를 담거나, `.bak` · `~` 로 끝나는 파일)
  4. 디렉토리 명명 일관성 (§7.5 kebab-case · 예외는 선언에서 전사 · 잔여는 동결 목록)
  5. spec 파일명 일관성 (COVERED_TSGS 의 WG × phase 동일 명명)
  6. 깨진 markdown link (docs)
  7. 기능 축 선언 대조 (최상위 멤버십 · 종류 층 · 뿌리 평면 문서)
  8. 저장소 뿌리 멤버십 (git 추적 항목 + 사유와 함께 선언된 로컬 자리만)
  9. 기존 연구 보존 원장의 경로·바이트 결속 (원본·원장 파손은 실패)

사용법:
  python3 scripts/common/data-integrity/check_directory_policy.py
  python3 scripts/common/data-integrity/check_directory_policy.py --strict  # 위반 시 exit 1

Spec: docs/common/standards/ — data-integrity 정책 참조.
LLM 호출: 0건 (정합 검증 / 데이터 무결성 검사 only).
"""
from __future__ import annotations
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tarfile
import urllib.parse
import zipfile
from pathlib import Path

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_json_atomic  # noqa: E402
from frozen_sources import (HISTORY_ROOTS, _archive_members, current_location,
                            historical_artifact_bindings, verify_frozen_sources)  # noqa: E402
from written_artifact_contracts import written_names  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[3]

#: 검사 5는 같은 단계 설계를 공유하는 RAN WG의 spec 파일명을 비교한다.
#: 다른 TSG를 지원할 때는 TSG별 비교군을 나누어 서로 다른 설계를 대조하지 않는다.
COVERED_TSGS = ("RAN",)

#: 명명 검사는 docs·scripts·logs/common을 깊이 제한 없이 탐색한다.
#: 다른 logs 분기는 실행기가 생성하는 회의·epoch·shard·LibreOffice 프로필 등의
#: 이름이므로 수동 작성 디렉터리와 같은 명명 규약을 적용하지 않는다.
NAMING_AREAS = ("docs", "scripts", "logs/common")

#: 기존 명명 예외의 상대 경로를 저장한다. 일반 검사는 신규 경로와 기준 파일
#: 부재·오류를 보고하며 --strict에서 실패한다. 갱신은 --freeze로 명시한다.
NAMING_BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "directory_naming_baseline.json"

#: 검사 제외 — 도구·환경이 만드는 디렉토리. 이것들은 **어느 깊이에 있어도** 같은
#: 물건이므로 이름으로 걸러내는 것이 맞다.
EXCLUDED_DIR_NAMES = {".git", ".venv", "__pycache__", "node_modules", ".serena"}

#: 대형 로컬 데이터는 저장소 루트의 해당 트리만 탐색에서 제외한다.
#: 하위 모듈의 같은 이름을 제외하면 운영 소스가 누락되거나 실제 내용이 있는
#: 부모 디렉터리를 비어 있다고 잘못 판단할 수 있다.
EXCLUDED_ROOT_TREES = {"data", "qdrant_data", "vectordb"}


def walk_project(root: Path, exclude_extra: set[str] = None):
    """도구·운영 자산을 가지치기하고 중첩 Git 프로젝트의 소유 경계를 지킨다."""
    excluded = EXCLUDED_DIR_NAMES | (exclude_extra or set())
    root = Path(root)
    def unreadable(error):
        raise error
    for dirpath, dirnames, filenames in os.walk(root, onerror=unreadable):
        if Path(dirpath) != PROJECT_ROOT and ".git" in (*dirnames, *filenames):
            dirnames[:] = []
            continue
        # 가지치기: dirnames 수정으로 하위 탐색 차단
        dirnames[:] = [d for d in dirnames if d not in excluded]
        if Path(dirpath) == PROJECT_ROOT:
            dirnames[:] = [d for d in dirnames if d not in EXCLUDED_ROOT_TREES]
        yield Path(dirpath), dirnames, filenames


def check_archive_directories() -> list[str]:
    """archive 디렉토리 신설 여부."""
    issues = []
    for dirpath, dirnames, _ in walk_project(PROJECT_ROOT):
        for d in dirnames:
            if d.startswith("_archive"):
                p = (dirpath / d).relative_to(PROJECT_ROOT)
                issues.append(f"archive 디렉토리 발견: {p}")
    return issues


def check_empty_directories() -> list[str]:
    """빈 디렉토리 (vectordb 제외 — gitignored).

    EMPTY_DIR_WHITELIST: docker bind-mount source 라 컨테이너가 root 로 자동 생성하는
    빈 dir (host 에서 제거해도 컨테이너 (재)시작 시 재생성 — 매번 rmdir 무의미).
    Neo4j compose 는 인스턴스 leaf 디렉토리를 직접 bind 하므로 auto-create 되는 빈
    bind source 가 없다. 빈 디렉토리가 다시 나타나면 compose bind 가 실데이터 경로를
    벗어났다는 신호이므로 면제하지 말고 bind 를 고칠 것.
    """
    EMPTY_DIR_WHITELIST: set[Path] = set()
    issues = []
    for dirpath, dirnames, filenames in walk_project(PROJECT_ROOT):
        # Traversal exclusions do not erase real contents. For example a
        # checkpoint whose sole child is node_modules is still nonempty.
        if not dirnames and not filenames and not any(dirpath.iterdir()):
            rel = dirpath.relative_to(PROJECT_ROOT)
            if rel in EMPTY_DIR_WHITELIST or is_empty_runtime_placeholder(dirpath):
                continue
            issues.append(f"빈 디렉토리: {rel}")
    return issues


def is_standard_pdf_edition(path: Path) -> bool:
    """Identify the standard's edition, rather than a local output iteration.

    The PDF must name the same ETSI and 3GPP specification and version on its
    title page. This classifies a filename only; it grants no execution or
    research authority to the document or its surrounding records.
    """
    match = re.fullmatch(r"etsi_[a-z0-9_]+_v([0-9]+)\.pdf", path.name)
    if match is None or path.is_symlink():
        return False
    try:
        from pypdf import PdfReader
    except ImportError:
        return False
    try:
        from pypdf.errors import PdfReadError
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                return False
            stream.seek(0)
            reader = PdfReader(stream, strict=True)
            if reader.is_encrypted or not reader.pages:
                return False
            title = reader.pages[0].extract_text()
        etsi = re.search(r"\bETSI\s+(TS|TR)\s+(1[0-9]{2})\s+([0-9]{3}(?:-[0-9]+)?)"
                         r"\s+V([0-9]+)\.([0-9]+)\.([0-9]+)\b", title)
        if etsi is None or "".join(etsi.group(i) for i in (4, 5, 6)) != match.group(1):
            return False
        spec = f"{int(etsi.group(2)) - 100}.{etsi.group(3)}"
        version = ".".join(etsi.group(i) for i in (4, 5, 6))
        return re.search(r"\b3GPP\s+" + etsi.group(1) + r"\s+" + re.escape(spec)
                         + r"\s+version\s+" + re.escape(version)
                         + r"\s+Release\s+" + re.escape(etsi.group(4)) + r"\b",
                         title) is not None
    except (PdfReadError, OSError, ValueError, TypeError, KeyError, IndexError):
        return False


def check_versioned_files() -> list[str]:
    """다버전 파일 패턴.

    화이트리스트 디렉토리 (의도된 학술 비교 실험 v1/v2 분기):
      - docs/capability/answer/cases|evaluation/     : 평가 케이스·평가 기록의 판본 분기(발행 트랙 평가 영역)
      - logs/capability/answer/improvements/ : 평가 retrieval logs
      - scripts/capability/answer/      : 평가 검색 스크립트

    False positive 패턴:
      - `final report` / `release final` : "final" 이 3GPP 용어의 일부인 자리 (판 번호가 아니다)
      - `_v\\d+\\.\\d+`        : 가이드/도구 버전 (v1.4 등)
      - `\\d{4}-\\d{2}-\\d{2}_(final|update|post|...)` : 날짜+태그 audit 파일명
    """
    patterns = [
        re.compile(r"_v\d+(?:\.[a-z]+)?$", re.IGNORECASE),
        # §7.1의 접미사다. finalize나 final_transfer 같은 기능명은 판본이 아니다.
        re.compile(r"_FINAL(?:_FINAL)*(?:_\d{4}-?\d{2}-?\d{2})?$", re.IGNORECASE),
        re.compile(r"_old(?:_|\.|$)", re.IGNORECASE),
        re.compile(r"_bak(?:_|\.|$)", re.IGNORECASE),
        re.compile(r"\.bak$", re.IGNORECASE),
        re.compile(r"~$"),
    ]
    # 도메인 단어 false positive 제외 — "final" 이 3GPP 용어의 일부인 자리.
    #   final report  = 회의 최종 보고서 · release final = 그 release 의 최종 판본 spec
    # 어느 쪽도 "같은 파일의 N번째 판"이 아니므로 다버전 술어의 대상이 아니다.
    domain_word_excludes = re.compile(
        r"final[_\s]?report|release[_\s]?final", re.IGNORECASE
    )
    # 가이드/도구 의미 버전 (v1.4, 등) — 파일 다버전 아님
    semver_in_name = re.compile(r"_v\d+\.\d+", re.IGNORECASE)
    # 날짜 prefix audit (YYYY-MM-DD_...) — 별개 audit이라 다버전 아님
    dated_audit = re.compile(r"^\d{4}-\d{2}-\d{2}_")
    # 화이트리스트 디렉토리 (의도된 v1/v2 학술 비교 보존)
    whitelist_dirs = (
        Path("docs/capability/answer/cases"),
        Path("docs/capability/answer/evaluation"),
        Path("logs/capability/answer/improvements"),
        Path("scripts/capability/answer"),
        Path("release_package/usecase"),  # 공개 릴리스 패키지 내 usecase 자료
    )
    issues = []
    extra_excludes: set[str] = set()
    for dirpath, dirnames, filenames in walk_project(PROJECT_ROOT, extra_excludes):
        # ontology/input 안 3GPP 원본 문서 제외 (FINALv5 같은 표준 문서명)
        rel = dirpath.relative_to(PROJECT_ROOT)
        if rel.parts and rel.parts[0] == "ontology" and "input" in rel.parts:
            continue
        # 판본 비교 보존은 백업 접미사를 허용하지 않는다. 경로 구성요소로
        # 경계를 비교하여 cases-extra 같은 형제가 예외를 물려받지 않게 한다.
        version_comparison = any(rel.is_relative_to(w) for w in whitelist_dirs)
        for f in filenames:
            if f.lower().endswith(".bak") or f.endswith("~"):
                issues.append(f"다버전 파일: {rel / f}")
                continue
            if version_comparison:
                continue
            stem = Path(f).stem
            # 도메인 단어 ('final report' 등) false positive 제외
            if domain_word_excludes.search(stem):
                continue
            # 가이드 의미 버전 (_v1.4 등) false positive 제외
            if semver_in_name.search(stem):
                continue
            # 날짜 prefix audit (YYYY-MM-DD_...) false positive 제외
            if dated_audit.search(stem):
                continue
            if is_standard_pdf_edition(dirpath / f):
                continue
            for pat in patterns:
                if pat.search(stem):
                    issues.append(f"다버전 파일: {rel / f}")
                    break
    return issues


def _record_json(raw: bytes):
    """Preservation coordinates cannot be supplied through ambiguous JSON."""
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError("duplicate record key")
            out[key] = value
        return out
    def nonfinite(value):
        raise ValueError("nonfinite record number: " + value)
    def finite(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("nonfinite record number")
        return number
    return json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite, parse_float=finite)


def _record_mentions(path: Path, needles: set[bytes]) -> bool:
    """Find a literal candidate without loading unrelated large records.

    This is only the existing byte prefilter. A matching record still passes
    through the full strict JSON parser and its unchanged role checks.
    """
    if not needles:
        return False
    overlap = max(map(len, needles)) - 1
    tail = b""
    with path.open("rb") as handle:
        while block := handle.read(64 * 1024):
            data = tail + block
            if any(needle in data for needle in needles):
                return True
            tail = data[-overlap:] if overlap else b""
    return False


def _record_path(root: Path, value: str) -> Path | None:
    if not isinstance(value, str) or not value or "\x00" in value:
        return None
    path = Path(value)
    if path.is_absolute():
        try:
            path = path.relative_to(root)
        except ValueError:
            return None
    if ".." in path.parts or path.as_posix() != value and not Path(value).is_absolute():
        return None
    # 제출을 마친 트랙의 기록은 제출 당시 좌표를 그대로 지닌다 — 현재 위치로 읽는다.
    path = root / current_location(path.as_posix())
    if any(p.is_symlink() for p in (path, *path.parents)):
        return None
    return path if path.resolve().is_relative_to(root.resolve()) else None


def _record_bytes(root: Path, row: dict) -> tuple[Path, bytes] | None:
    if (not isinstance(row, dict) or not isinstance(row.get("sha256"), str)
            or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None
            or "bytes" in row and (type(row["bytes"]) is not int or row["bytes"] < 0)):
        return None
    path = _record_path(root, row.get("path"))
    if path is None or not path.is_file():
        return None
    raw = path.read_bytes()
    return ((path, raw) if hashlib.sha256(raw).hexdigest() == row["sha256"]
            and ("bytes" not in row or len(raw) == row["bytes"]) else None)


def _record_scope(path: Path) -> tuple[str, ...]:
    """Asset axes share an owner; paper tracks and capabilities do not."""
    parts = path.parts
    return parts[1:5] if parts[1:3] == ("publication", "paper") else parts[1:3]


def _record_time(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp if stamp.tzinfo is not None and stamp.utcoffset() is not None else None
    except ValueError:
        return None


def _recordable_version(name: str) -> bool:
    leaf = Path(name)
    return (not leaf.name.lower().endswith(".bak") and not leaf.name.endswith("~")
            and re.search(r"_(?:old|bak)(?:_|\.|$)", leaf.stem, re.I) is None)


def _python_record_entrypoint(root: Path, command) -> Path | None:
    if (not isinstance(command, list) or not command
            or not all(isinstance(argument, str) for argument in command)):
        return None
    index = 0
    if command[index] in {"env", "/usr/bin/env", "/bin/env"}:
        index += 1
        while index < len(command) and re.match(r"[A-Za-z_][A-Za-z_0-9]*=", command[index]):
            index += 1
    if (index == len(command) or re.fullmatch(
            r"python(?:[0-9]+(?:\.[0-9]+)?)?", Path(command[index]).name) is None):
        return None
    index += 1
    while index < len(command) and command[index] in {"-B", "-I", "-u"}:
        index += 1
    if index == len(command) or command[index].startswith("-"):
        return None
    target = _record_path(root, command[index])
    return target if target is not None and target.suffix == ".py" and target.is_file() else None


def completed_command_filename_roles(root: Path, candidates: set[str]) -> dict[str, list[str]]:
    """Recognize a retained Python entrypoint from its actual guard closure.

    Launch, bridge and the SHA-bound child result must agree. This establishes
    the command argument's filename role, including failed executions; it does
    not authenticate the script's current bytes or certify scientific success.
    """
    candidates = {name for name in candidates if _recordable_version(name)}
    roles: dict[str, list[str]] = {}
    scopes = {_record_scope(Path(name)) for name in candidates if name.startswith("logs/")}
    for scope in scopes:
        base = root / "logs" / Path(*scope)
        if _record_path(root, str(base)) is None:
            continue
        for directory, children, filenames in os.walk(base):
            children[:] = [n for n in children if n not in EXCLUDED_DIR_NAMES
                           and not (Path(directory) / n).is_symlink()]
            directory = Path(directory)
            try:
                # The original resource guard predates launch/bridge wrappers.
                # Its terminal child record directly observes the program slot.
                if "result.json" in filenames and not (directory / "result.json").is_symlink():
                    source = directory / "result.json"
                    terminal = _record_json(source.read_bytes())
                    fields = {"started_utc", "command", "child_dispatched", "semantic_evaluation",
                              "child_pid", "state", "child_exit_code", "last_sample", "finished_utc", "elapsed_seconds"}
                    if (isinstance(terminal, dict) and terminal.keys() == fields
                            and terminal["child_dispatched"] is True
                            and terminal["semantic_evaluation"] == "not_performed_by_resource_guard"
                            and terminal["state"] in {"CHILD_EXITED", "CHILD_FAILED"}
                            and type(terminal["child_exit_code"]) is int
                            and type(terminal["child_pid"]) is int and terminal["child_pid"] > 0
                            and type(terminal["elapsed_seconds"]) in {int, float}
                            and math.isfinite(terminal["elapsed_seconds"]) and terminal["elapsed_seconds"] >= 0
                            and isinstance(terminal["last_sample"], dict)):
                        stamps = [_record_time(terminal[key]) for key in ("started_utc", "finished_utc")]
                        sampled = _record_time(terminal["last_sample"].get("observed_utc"))
                        target = _python_record_entrypoint(root, terminal["command"])
                        if (target is not None and sampled is not None and all(stamps)
                                and stamps[0] <= sampled <= stamps[1] <= datetime.now(timezone.utc)):
                            name = target.relative_to(root).as_posix()
                            if name in candidates and _record_scope(Path(name)) == scope:
                                roles.setdefault(name, []).append(source.relative_to(root).as_posix()
                                                                  + ":terminal-python-entrypoint")
                            # A retained packet may carry both an executed
                            # source copy and its original guard observation.
                            # The copied command still names the original; do
                            # not claim the packet copy itself was executed.
                            copied = directory.parent / target.name
                            original_guard = target.parent / (target.stem + "_guard") / "result.json"
                            copied_name = copied.relative_to(root).as_posix()
                            if (copied_name in candidates and directory.name == target.stem + "_guard"
                                    and _record_scope(target.relative_to(root)) == scope
                                    and _record_path(root, str(copied)) is not None and copied.is_file()
                                    and _record_path(root, str(original_guard)) is not None and original_guard.is_file()
                                    and copied != target and copied.read_bytes() == target.read_bytes()
                                    and source.read_bytes() == original_guard.read_bytes()):
                                roles.setdefault(copied_name, []).append(source.relative_to(root).as_posix()
                                                                         + ":retained-executed-source-copy-name")
                if not {"launch.json", "bridge-result.json"} <= set(filenames):
                    continue
                if (directory / "launch.json").is_symlink() or (directory / "bridge-result.json").is_symlink():
                    continue
                launch = _record_json((directory / "launch.json").read_bytes())
                bridge = _record_json((directory / "bridge-result.json").read_bytes())
                if not isinstance(launch, dict) or not isinstance(bridge, dict):
                    continue
                command = launch.get("command")
                if (not isinstance(command, list) or not command
                        or not all(isinstance(argument, str) for argument in command)
                        or bridge.get("command") != command
                        or launch.get("unit") != bridge.get("unit")
                        or not isinstance(launch.get("unit"), str) or not launch["unit"]
                        or bridge.get("guard_parent_dispatched") is not True
                        or type(bridge.get("returncode")) is not int):
                    continue
                bound = _record_bytes(root, bridge.get("guard_result"))
                if bound is None or bound[0] != directory / "job" / "result.json":
                    continue
                child = _record_json(bound[1])
                if (not isinstance(child, dict) or child.get("command") != command
                        or child.get("child_dispatched") is not True
                        or child.get("state") not in {"CHILD_EXITED", "CHILD_FAILED"}
                        or type(child.get("child_exit_code")) is not int
                        or child["child_exit_code"] != bridge["returncode"]):
                    continue
                stamps = [_record_time(value) for value in
                          (launch.get("started_utc"), bridge.get("started_utc"),
                           child.get("started_utc"), child.get("finished_utc"),
                           bridge.get("finished_utc"))]
                if (any(stamp is None for stamp in stamps) or stamps[0] != stamps[1]
                        or not stamps[0] <= stamps[2] <= stamps[3] <= stamps[4]
                        or stamps[4] > datetime.now(timezone.utc)):
                    continue
                # Only the Python program slot is an executed source. An input
                # argument, quoted command or `python -c` string supplies none.
                target = _python_record_entrypoint(root, command)
                if target is None:
                    continue
                relative = target.relative_to(root).as_posix()
                if relative in candidates and _record_scope(Path(relative)) == scope:
                    roles.setdefault(relative, []).append(
                        (directory / "bridge-result.json").relative_to(root).as_posix()
                        + ":completed-python-entrypoint")
            except (OSError, ValueError, TypeError, KeyError):
                continue
    return roles


def case_record_filename_roles(root: Path, candidates: set[str]) -> dict[str, list[str]]:
    """Follow current case citations, distinguishing review versions from copies.

    A case's actual review, freeze and finalization records are consumers of
    exact artifacts. Only their checked path/SHA leaves are followed. Neither
    neighboring files nor arbitrary metadata fields acquire a filename role.
    This is an operational citation relation, not research-source authority.
    """
    candidates = {name for name in candidates if _recordable_version(name)}
    roles: dict[str, list[str]] = {}
    sections = {"independent_reviews", "actual_finalization_receipt",
                "actual_preserved_first_cli_failures", "frozen_external_integrity",
                "exact_candidate_binding", "actual_source_grounded_regeneration_v2",
                "cleanup_metadata_receipt", "preserved_initial_review_failures",
                "regenerations", "raw_corpus_manifest", "raw_corpus_manifests"}
    blocked = re.compile(r"(?:^|_)(?:planned|pending|future|proposed|config|instruction|current_command)(?:_|$)")
    for kind in axis.KINDS_BY_PATH:
        if not kind.endswith("/cases"):
            continue
        case_scope = root / "docs" / kind
        owner = _record_scope(Path("docs") / kind)
        relevant = {name for name in candidates if _record_scope(Path(name)) == owner
                    and name.startswith("logs/")}
        if not relevant:
            continue
        for directory, children, filenames in os.walk(case_scope):
            children[:] = [n for n in children if n not in EXCLUDED_DIR_NAMES
                           and not (Path(directory) / n).is_symlink()]
            if "retrieval_log.json" not in filenames:
                continue
            record = Path(directory) / "retrieval_log.json"
            answer = record.parent / "01_spectra_answer.md"
            if (_record_path(root, str(record)) is None or _record_path(root, str(answer)) is None
                    or not answer.is_file()):
                continue
            try:
                payload = _record_json(record.read_bytes())
                if not isinstance(payload, dict) or not isinstance(payload.get("case"), str):
                    continue
                seen = set()
                citation_fields = {"binding", "bindings", "inputs", "outputs", "artifacts", "receipts",
                    "candidate", "candidate_binding", "prior_candidate", "diff", "streams",
                    "source_reads", "raw_source_artifacts", "source_pack_bindings", "external_frozen_manifests",
                    "version_history", "dispatch_diffs", "final_reviewed_candidate",
                    "reviewed_primary_before_and_after", "previous_142_body_artifacts", "raw_metadata_refs",
                    "removed_verified_reproducible_duplicates", "replacement"}
                def cite(row, source, role="case-cited-artifact"):
                    bound = _record_bytes(root, row)
                    if bound is None or _record_scope(bound[0].relative_to(root)) != owner:
                        return None
                    target, raw = bound
                    name = target.relative_to(root).as_posix()
                    if name in relevant and target != source:
                        roles.setdefault(name, []).append(
                            source.relative_to(root).as_posix() + ":" + role)
                    return bound
                def visit(value, source, eligible=False):
                    if isinstance(value, dict):
                        inventory_fields = {"verified_at_utc", "inventory_path", "inventory_sha256",
                            "artifact_count", "all_bytes_hashes_match", "failures", "scope"}
                        if (value.keys() == inventory_fields
                                and _record_time(value["verified_at_utc"]) is not None
                                and _record_time(value["verified_at_utc"]) <= datetime.now(timezone.utc)
                                and value["all_bytes_hashes_match"] is True and value["failures"] == []
                                and type(value["artifact_count"]) is int):
                            inventory = _record_bytes(root, {"path": value["inventory_path"],
                                                            "sha256": value["inventory_sha256"]})
                            if inventory is not None and _record_scope(inventory[0].relative_to(root)) == owner:
                                rows = _record_json(inventory[1])
                                if (isinstance(rows, list) and len(rows) == value["artifact_count"]
                                        and all(isinstance(row, dict) and row.keys() == {"file", "sha256", "bytes"}
                                                for row in rows)):
                                    indexed = {}
                                    for row in rows:
                                        local = Path(row["file"]) if isinstance(row["file"], str) else Path("..")
                                        if local.is_absolute() or ".." in local.parts or local.as_posix() != row["file"]:
                                            continue
                                        path = inventory[0].parent / local
                                        bound = _record_bytes(root, {"path": str(path), "sha256": row["sha256"], "bytes": row["bytes"]})
                                        if bound is not None:
                                            indexed[row["file"]] = bound
                                    for manifest, raw in indexed.values():
                                        if manifest.suffix != ".json":
                                            continue
                                        try:
                                            documents = _record_json(raw)
                                        except (ValueError, UnicodeError):
                                            continue
                                        if not isinstance(documents, list):
                                            continue
                                        for document in documents:
                                            if (not isinstance(document, dict) or document.keys() != {"source_id", "members"}
                                                    or not isinstance(document["members"], list)):
                                                continue
                                            for member in document["members"]:
                                                if (not isinstance(member, dict) or member.keys() != {"zip_member", "docx_file", "docx_bytes", "docx_sha256",
                                                        "word_document_xml_file", "extracted_text_file", "text_chars", "paragraphs", "method", "human_read"}
                                                        or not isinstance(member["zip_member"], str)):
                                                    continue
                                                bound = indexed.get(member["docx_file"])
                                                if (bound is None or bound[0].suffix.lower() != ".docx"
                                                        or len(bound[1]) != member["docx_bytes"]
                                                        or hashlib.sha256(bound[1]).hexdigest() != member["docx_sha256"]
                                                        or not bound[0].as_posix().endswith("/" + member["zip_member"])):
                                                    continue
                                                for archive in bound[0].parent.glob("*.zip"):
                                                    if archive.is_symlink():
                                                        continue
                                                    try:
                                                        with _archive_members(archive) as entries:
                                                            original = entries.get(member["zip_member"])
                                                            if original is not None and original[1]() == bound[1]:
                                                                cite({"path": str(bound[0]), "sha256": member["docx_sha256"],
                                                                      "bytes": member["docx_bytes"]}, manifest,
                                                                     "external-original-archive-member")
                                                    except (OSError, ValueError, zipfile.BadZipFile, tarfile.TarError):
                                                        continue
                        # The raw corpus records its completed retrieval's
                        # named inputs, rather than an arbitrary path string.
                        intake_fields = {"completed_at", "question_sha256", "probes_sha256",
                            "probes", "question_file", "service", "driver_hashes",
                            "probe_count", "fetched_count", "missing_count", "gpu_receipt_count",
                            "neo4j_preflight", "toc_sweep", "toc_scope", "note"}
                        if value.keys() == intake_fields:
                            stamp = _record_time(value["completed_at"])
                            if (stamp is not None and stamp <= datetime.now(timezone.utc)
                                    and all(type(value[k]) is int and value[k] >= 0 for k in
                                            ("probe_count", "fetched_count", "missing_count", "gpu_receipt_count"))
                                    and _record_bytes(root, {"path": value["question_file"],
                                                           "sha256": value["question_sha256"]}) is not None):
                                cite({"path": value["probes"], "sha256": value["probes_sha256"]},
                                     source, "completed-retrieval-input")
                        if (value.keys() == {"at", "reason", "moves", "scratch_snapshots"}
                                and _record_time(value["at"]) is not None
                                and _record_time(value["at"]) <= datetime.now(timezone.utc)
                                and isinstance(value["moves"], list)
                                and isinstance(value["scratch_snapshots"], list)):
                            # A snapshot's original source may have advanced;
                            # only the preserved object receives the old role.
                            for row in value["scratch_snapshots"]:
                                if (isinstance(row, dict) and row.keys() == {"source", "preserved", "sha256"}
                                        and _record_path(root, row["source"]) is not None):
                                    cite({"path": row["preserved"], "sha256": row["sha256"]},
                                         source, "preserved-first-failure-snapshot")
                        # A checked external frame owns its original data. A
                        # changed inline copy cannot borrow the original pin.
                        if value.keys() == {"binding", "record"}:
                            bound = _record_bytes(root, value["binding"])
                            if bound is None or _record_scope(bound[0].relative_to(root)) != owner:
                                return
                            original = _record_json(bound[1])
                            if original != value["record"]:
                                return
                            visit(value["binding"], source, True)
                            visit(original, bound[0], True)
                            return
                        bound = _record_bytes(root, value) if eligible else None
                        if bound is not None and _record_scope(bound[0].relative_to(root)) == owner:
                            target, raw = bound
                            name = target.relative_to(root).as_posix()
                            if name in relevant and target != source:
                                roles.setdefault(name, []).append(
                                    source.relative_to(root).as_posix() + ":case-cited-artifact")
                            identity = (target, value["sha256"])
                            if target.suffix == ".json" and identity not in seen:
                                seen.add(identity)
                                visit(_record_json(raw), target, True)
                        for key, child in value.items():
                            if isinstance(key, str) and not blocked.search(key):
                                leaf = isinstance(child, dict) and {"path", "sha256"} <= child.keys()
                                visit(child, source, key in citation_fields or eligible and leaf)
                    elif isinstance(value, list):
                        for child in value:
                            visit(child, source, eligible)
                for section in sections:
                    if section in payload:
                        visit(payload[section], record, section in {"exact_candidate_binding", "actual_finalization_receipt"})
            except (OSError, ValueError, TypeError, RecursionError, zipfile.BadZipFile, tarfile.TarError):
                continue
    # A binding sidecar identifies the cited candidate's bytes. Its own name
    # carries that candidate identity; no execution/read-completion is inferred.
    for name in candidates - roles.keys():
        path = _record_path(root, name)
        if path is None or path.suffix != ".json" or not path.is_file():
            continue
        try:
            row = _record_json(path.read_bytes())
            fields = {"path", "sha256", "bytes", "chars", "created_utc", "blind_completed_at",
                      "original_h1_exact", "primary_installed", "basis", "ledger_binding",
                      "whole_document_regeneration", "dispatch_source", "read_status", "state",
                      "h1", "blind_response_sha256", "ledger_sha256", "prior_candidate", "diff", "changes"}
            if not isinstance(row, dict) or not {"path", "sha256", "bytes"} <= row.keys() <= fields:
                continue
            bound = _record_bytes(root, row)
            if bound is None or bound[0].relative_to(root).as_posix() not in roles:
                continue
            target = bound[0]
            stem = re.sub(r"_binding(?:_initial)?(?=_v[0-9]+$)", "", path.stem)
            if stem.removesuffix(".binding") != target.stem:
                continue
            if _record_scope(path.relative_to(root)) != _record_scope(target.relative_to(root)):
                continue
            roles[name] = [target.relative_to(root).as_posix() + ":candidate-identity-sidecar"]
        except (OSError, ValueError, TypeError):
            continue
    return roles


def archived_original_filename_roles(root: Path, candidates: set[str]) -> dict[str, list[str]]:
    """Keep a cited archive member's original coordinate and exact bytes.

    The current owner's README must actually identify the archive. A loose
    retained member must keep its complete original coordinate, rather than
    borrowing another member with the same basename or content. Archive and
    member bytes are read without extraction. This supplies a filename role;
    it does not add a scientific authority root to the preservation verifier.
    """
    candidates = {name for name in candidates if _recordable_version(name)}
    roles: dict[str, list[str]] = {}
    scopes = {_record_scope(Path(name)) for name in candidates
              if Path(name).parts[1:3] == ("publication", "paper")}
    for scope in scopes:
        readme = root / "docs" / Path(*scope) / "README.md"
        if not readme.is_file() or _record_path(root, str(readme)) is None:
            continue
        try:
            text = readme.read_text(encoding="utf-8")
            references = re.findall(r"`([^`\n]+\.(?:zip|tar|tar\.gz|tgz))`", text)
            references += re.findall(r"\]\(([^)\n]+\.(?:zip|tar|tar\.gz|tgz))\)", text)
            archives = set()
            for reference in references:
                if Path(reference).is_absolute() or ":" in reference or "\x00" in reference:
                    continue
                declared = readme.parent / reference
                if any(p.is_symlink() for p in (declared, *declared.parents)):
                    continue
                path = declared.resolve()
                # README shorthand history/foo.zip names the owner's log
                # history, as does its normal docs-to-logs Markdown link.
                if not path.is_file() and not reference.startswith(("docs/", "logs/", "scripts/", "../")):
                    path = root / "logs" / Path(*scope) / reference
                if (not path.is_relative_to(root) or not path.is_file()
                        or any(p.is_symlink() for p in (path, *path.parents))
                        or _record_scope(path.relative_to(root)) != scope):
                    continue
                archives.add(path)
            eligible = {name for name in candidates if _record_scope(Path(name)) == scope}
            for archive in archives:
                with _archive_members(archive) as members:
                    for member, bound in members.items():
                        coordinate = Path(member)
                        if (bound is None or coordinate.is_absolute() or ".." in coordinate.parts
                                or coordinate.as_posix() != member
                                or _record_scope(coordinate) != scope):
                            continue
                        matches = [name for name in eligible
                                   if name == member or name.endswith("/" + member)]
                        if not matches:
                            continue
                        raw = bound[1]()
                        for name in matches:
                            target = _record_path(root, name)
                            if target is not None and target.is_file() and target.read_bytes() == raw:
                                roles.setdefault(name, []).append(
                                    archive.relative_to(root).as_posix() + ":original-member:" + member)
        except (OSError, ValueError, TypeError, zipfile.BadZipFile, tarfile.TarError):
            continue
    return roles


def reconstructed_coordinate_filename_roles(root: Path, candidates: set[str]) -> dict[str, list[str]]:
    """Read original filename coordinates from existing reconstruction records.

    The transcript source, event and original relative name explain a retained
    file's name. Matching the recorded size is a consistency check, not a SHA
    authentication of its current contents or a scientific correctness claim.
    Neither the manifest nor a new preservation baseline is written here.
    """
    roles = {}
    manifests = {}
    fields = {"bytes", "edit_miss", "events", "last_kind", "last_ln", "last_src",
              "last_ts", "later_bash_mentions"}
    for name in candidates:
        if not name.startswith("logs/") or not _recordable_version(name):
            continue
        target = _record_path(root, name)
        if target is None or not target.is_file():
            continue
        scope = _record_scope(Path(name))
        for parent in target.parents:
            if parent == root or _record_scope(parent.relative_to(root)) != scope:
                break
            source = parent / "_recovery_manifest.json"
            if _record_path(root, str(source)) is None or not source.is_file():
                continue
            try:
                if source not in manifests:
                    manifests[source] = _record_json(source.read_bytes())
                record = manifests[source]
                coordinate = target.relative_to(parent).as_posix()
                row = record.get(coordinate) if isinstance(record, dict) else None
                if (not isinstance(row, dict) or row.keys() != fields
                        or any(type(row[key]) is not int for key in
                               ("bytes", "edit_miss", "events", "last_ln", "later_bash_mentions"))
                        or row["bytes"] < 0 or row["bytes"] != target.stat().st_size
                        or row["edit_miss"] != 0 or row["events"] <= 0
                        or row["last_ln"] < 0 or row["later_bash_mentions"] < 0
                        or row["last_kind"] not in {"write", "edit", "heredoc"}
                        or not isinstance(row["last_src"], str)
                        or re.fullmatch(r"[A-Za-z0-9_-]+\.jsonl", row["last_src"]) is None):
                    continue
                stamp = _record_time(row["last_ts"])
                if stamp is not None and stamp <= datetime.now(timezone.utc):
                    roles[name] = [source.relative_to(root).as_posix()
                                   + ":recorded-transcript-filename-coordinate"]
                    break
            except (OSError, ValueError, TypeError, KeyError):
                continue
    return roles


def retained_event_filename_roles(root: Path, candidates: set[str]) -> dict[str, list[str]]:
    """Original failure, unused-candidate and readback events own named records.

    These closed, existing bookkeeping schemas prove why an exact file was
    retained. They do not promote an artifact to a frozen scientific input or
    assert that an unexecuted candidate ever ran.
    """
    candidates = {name for name in candidates if _recordable_version(name)}
    scopes = {_record_scope(Path(name)) for name in candidates if name.startswith("logs/")}
    roles = {}
    for scope in scopes:
        base = root / "logs" / Path(*scope)
        if _record_path(root, str(base)) is None:
            continue
        needles = {Path(name).name.encode() for name in candidates if _record_scope(Path(name)) == scope}
        mappings = {}
        canonical_status = None
        consolidation = base / "maintenance" / "consolidation.json"
        # Use the existing restoration entry point and its checked archive;
        # this local role reader does not add an entry to HISTORY_ROOTS.
        if consolidation.relative_to(root).as_posix() in HISTORY_ROOTS and consolidation.is_file():
            try:
                manifest = _record_json(consolidation.read_bytes())
                if (isinstance(manifest, dict) and _record_bytes(root, manifest.get("source_archive")) is not None
                        and isinstance(manifest.get("path_prefix_map"), dict)):
                    for before, after in manifest["path_prefix_map"].items():
                        a, b = _record_path(root, before), _record_path(root, after)
                        if (a is not None and b is not None and _record_scope(a.relative_to(root)) == scope
                                and _record_scope(b.relative_to(root)) == scope):
                            mappings[before] = after
                    canonical_status = _record_path(root, manifest.get("canonical_status"))
                    if canonical_status is not None and _record_scope(canonical_status.relative_to(root)) != scope:
                        canonical_status = None
            except (OSError, ValueError, TypeError):
                pass
        def located(row):
            if not isinstance(row, dict) or not isinstance(row.get("path"), str):
                return None
            name = row["path"]
            if name.startswith("logs/paper/"):
                name = "logs/publication/paper/" + name[len("logs/paper/"):]
            for before, after in sorted(mappings.items(), key=lambda pair: -len(pair[0])):
                if name == before or name.startswith(before + "/"):
                    name = after + name[len(before):]
                    break
            return _record_bytes(root, {**row, "path": name})
        def leaf_rows(value):
            if isinstance(value, dict):
                if {"path", "sha256"} <= value.keys():
                    yield value
                else:
                    for key, child in value.items():
                        if (isinstance(key, str) and re.search(
                                r"(?:^|_)(?:planned|pending|future|proposed|config|instruction|command)(?:_|$)", key) is None):
                            yield from leaf_rows(child)
            elif isinstance(value, list):
                for child in value:
                    yield from leaf_rows(child)
        for directory, children, filenames in os.walk(base):
            children[:] = [n for n in children if n not in EXCLUDED_DIR_NAMES
                           and not (Path(directory) / n).is_symlink()]
            for filename in filenames:
                source = Path(directory) / filename
                if source.suffix != ".json" or source.is_symlink():
                    continue
                try:
                    if not _record_mentions(source, needles):
                        continue
                    raw = source.read_bytes()
                    record = _record_json(raw)
                    if not isinstance(record, dict):
                        continue
                    selected = []
                    copy_fields = {"kind", "created_utc", "files", "source_path_objects", "native_source_bindings",
                                   "selected_source_ids", "human_labels", "independent_semantic_gold", "excluded"}
                    if (record.keys() == copy_fields and record["kind"] == "codex_fixed_relation_development_replay"
                            and _record_time(record["created_utc"]) is not None
                            and _record_time(record["created_utc"]) <= datetime.now(timezone.utc)
                            and isinstance(record.get("files"), dict) and isinstance(record.get("source_path_objects"), dict)):
                        for original, member in record["source_path_objects"].items():
                            if not isinstance(original, str) or not isinstance(member, str):
                                continue
                            coordinate = Path(member)
                            pin = record["files"].get(member)
                            if (coordinate.is_absolute() or ".." in coordinate.parts or coordinate.as_posix() != member
                                    or not isinstance(pin, dict) or pin.keys() != {"sha256", "bytes"}):
                                continue
                            before = {"path": original, **pin}
                            after = {"path": str(source.parent / coordinate), **pin}
                            original_bytes, copied_bytes = located(before), located(after)
                            if (original_bytes is not None and copied_bytes is not None
                                    and original_bytes[1] == copied_bytes[1]
                                    and _record_scope(original_bytes[0].relative_to(root)) == scope
                                    and _record_scope(copied_bytes[0].relative_to(root)) == scope):
                                selected.extend((pin, "manifest-original-and-copy") for pin in (before, after))
                    if source == canonical_status:
                        selected.extend((row, "current-status-cited-artifact") for row in leaf_rows(record))
                    # Fixed-contrast completion records explicitly retain the
                    # original observations. Current names still have to bind
                    # the exact bytes after the declared restoration mapping.
                    status = record.get("status")
                    if (isinstance(status, str) and (status.startswith("COMPLETE_") or status.endswith("_COMPLETE"))
                            and type(record.get("research_fits")) is int and record["research_fits"] == 0
                            and any(type(record.get(key)) is int and record[key] == 0 for key in ("active_jobs", "active_owned_jobs"))
                            and isinstance(record.get("artifacts"), list)):
                        for key in ("artifacts", "supporting_records"):
                            for row in record.get(key, []):
                                if isinstance(row, dict) and row.keys() == {"path", "sha256", "bytes"}:
                                    selected.append((row, "completed-observation-artifact"))
                    if (record.get("state") in {"PAGE_SCOPE_CAPTION_AND_RENDERING_CHECKS_PASS", "EDITORIAL_SCOPE_AND_RENDERING_CHECKS_PASS"}
                            and {"state", "created_utc", "scope", "body_last_page", "total_pages", "figure_count",
                                 "body_table_count", "appendix_table_count", "pdf", "tex", "policy", "text", "renderings",
                                 "root_visual_review", "meaning"} <= record.keys()
                            <= {"state", "created_utc", "scope", "body_last_page", "body_end_search_pages", "total_pages",
                                 "figure_count", "body_table_count", "appendix_table_count", "pdf", "tex", "policy", "text",
                                 "renderings", "root_visual_review", "meaning"}
                            and _record_time(record["created_utc"]) is not None
                            and _record_time(record["created_utc"]) <= datetime.now(timezone.utc)):
                        selected.append((record["text"], "retained-rendering-text-output"))
                    snapshot_fields = {"schema", "approved_by", "approved", "files", "explicit_live_preparation_guard_excluded",
                                       "boundary", "completed_preparation_guard_added_after_exit"}
                    if (record.get("schema") == "ROOT_APPROVED_SNAPSHOT_ADDITIONAL_FILES"
                            and {"schema", "approved_by", "approved", "files", "boundary"} <= record.keys() <= snapshot_fields
                            and record["approved"] is True and isinstance(record["approved_by"], str)
                            and isinstance(record["files"], dict)):
                        selected.extend((row, "declared-review-snapshot-input") for row in record["files"].values()
                                        if isinstance(row, dict) and row.keys() == {"path", "sha256", "bytes"})
                    revision_fields = {"schema", "series_id", "created_utc", "verdict", "review", "paper", "contract",
                        "archive", "files", "excluded_files", "historical_dependencies", "legacy_registry_unchanged",
                        "legacy_rubric_unchanged", "milestone_registration", "review_type", "scope"}
                    if (record.keys() == revision_fields
                            and record["schema"] == "KDD_INTERNAL_FIRST_REVIEW_REVISION_SNAPSHOT"
                            and _record_time(record["created_utc"]) is not None
                            and _record_time(record["created_utc"]) <= datetime.now(timezone.utc)
                            and all(isinstance(record[key], str) and record[key]
                                    for key in ("series_id", "milestone_registration", "review_type", "scope"))
                            and isinstance(record["verdict"], dict) and record["verdict"].keys() == {"label"}
                            and isinstance(record["verdict"]["label"], str) and record["verdict"]["label"]
                            and record["legacy_registry_unchanged"] is True
                            and record["legacy_rubric_unchanged"] is True
                            and isinstance(record["files"], dict) and record["files"]
                            and isinstance(record["excluded_files"], dict)
                            and isinstance(record["historical_dependencies"], dict)):
                        def declared_pin(row, same_owner=True):
                            if (not isinstance(row, dict) or row.keys() != {"path", "sha256", "bytes"}
                                    or type(row["bytes"]) is not int or row["bytes"] < 0
                                    or not isinstance(row["sha256"], str)
                                    or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None):
                                return False
                            path = _record_path(root, row["path"])
                            return path is not None and (not same_owner or _record_scope(path.relative_to(root)) == scope)
                        declared = [{"path": name, **pin} for name, pin in record["files"].items()
                                    if isinstance(pin, dict) and pin.keys() == {"sha256", "bytes"}]
                        if (len(declared) == len(record["files"])
                                and all(declared_pin(row, same_owner=False) for row in declared)
                                and all(declared_pin(record[key]) for key in ("review", "paper", "contract", "archive"))):
                            # The existing manifest declares these exact source
                            # names. Only current matching files acquire that
                            # role; neither a retired archive nor its historical
                            # dependencies are authenticated by this lookup.
                            selected.extend((row, "declared-review-snapshot-input-name") for row in declared)
                    packet_fields = {"state", "created_utc", "review_type", "track", "reviewer_count", "no_reroll",
                        "preferred_verdict_supplied", "previous_reviews_or_author_strategy_supplied", "pdf", "rubric",
                        "criteria_contract", "packet_bindings", "central_scientific_reading_paths", "total_pages",
                        "feedback_boundary", "measurement_boundary", "assessment_boundary", "publication_boundary",
                        "image_boundary", "role_boundary"}
                    if (record.keys() == packet_fields and record["state"] == "FIXED_PACKET_BEFORE_ONE_FIRST_AI_REVIEW"
                            and _record_time(record["created_utc"]) is not None
                            and _record_time(record["created_utc"]) <= datetime.now(timezone.utc)
                            and type(record["reviewer_count"]) is int and record["reviewer_count"] == 1
                            and record["no_reroll"] is True and record["preferred_verdict_supplied"] is False
                            and record["previous_reviews_or_author_strategy_supplied"] is False
                            and isinstance(record["packet_bindings"], dict)):
                        for row in record["packet_bindings"].values():
                            if (isinstance(row, dict) and row.keys() == {"source", "packet"}
                                    and isinstance(row["source"], dict) and isinstance(row["packet"], dict)
                                    and row["source"].get("sha256") == row["packet"].get("sha256")
                                    and row["source"].get("bytes") == row["packet"].get("bytes")
                                    and located(row["source"]) is not None and located(row["packet"]) is not None):
                                selected.extend((pin, "fixed-review-packet-member") for pin in row.values())
                    failure_fields = {"schema", "failed_original", "original_exit_code", "original_exception",
                                      "successor", "diff", "semantic_labels_or_original_inputs_changed", "model_calls"}
                    if (record.keys() == failure_fields and type(record["original_exit_code"]) is int
                            and record["original_exit_code"] != 0 and isinstance(record["original_exception"], str)
                            and record["semantic_labels_or_original_inputs_changed"] is False
                            and type(record["model_calls"]) is int and record["model_calls"] == 0
                            and _record_bytes(root, record["successor"]) is not None):
                        selected.append((record["failed_original"], "failed-original"))
                    preservation_fields = {"schema", "state", "created_utc", "reason", "root_review", "files",
                                           "model_calls", "guard_calls", "preparation_reservations"}
                    if (record.keys() == preservation_fields and record["state"] == "PRESERVED_UNEXECUTED_CANDIDATES"
                            and _record_time(record["created_utc"]) is not None
                            and _record_time(record["created_utc"]) <= datetime.now(timezone.utc)
                            and isinstance(record["files"], list)
                            and all(type(record[key]) is int and record[key] == 0 for key in
                                    ("model_calls", "guard_calls", "preparation_reservations"))
                            and _record_bytes(root, record["root_review"]) is not None):
                        for row in record["files"]:
                            if (not isinstance(row, dict) or row.keys() != {"original", "copy"}
                                    or not isinstance(row["original"], dict) or not isinstance(row["copy"], dict)
                                    or row["original"].keys() != {"path", "sha256", "bytes"}
                                    or row["copy"].keys() != {"path", "sha256", "bytes"}
                                    or row["original"]["sha256"] != row["copy"]["sha256"]
                                    or row["original"]["bytes"] != row["copy"]["bytes"]):
                                continue
                            original = _record_path(root, row["original"]["path"])
                            copied = _record_path(root, row["copy"]["path"])
                            if (original is not None and copied is not None and original.name == copied.name
                                    and _record_scope(original.relative_to(root)) == scope
                                    and copied.parent == source.parent):
                                selected.append((row["copy"], "preserved-unexecuted-candidate"))
                    readback_fields = {"schema", "state", "original_v8_queue", "original_v8_stop", "historical_deadline_utc",
                        "historical_codes", "explicit_completed_parents", "accepted", "artifacts", "journal_prefixes",
                        "attempt_roster", "counts", "new_model_calls", "guard_calls", "historical_success_definition_changed"}
                    if (record.keys() == readback_fields
                            and record["state"] == "STRICT_EXPLICIT_COMPLETED_PARENT_REPLAY_COMPLETED"
                            and record["historical_success_definition_changed"] is False
                            and type(record["new_model_calls"]) is int and record["new_model_calls"] == 0
                            and type(record["guard_calls"]) is int and record["guard_calls"] == 0
                            and isinstance(record["artifacts"], list)):
                        for row in record["artifacts"]:
                            if (isinstance(row, dict) and row.keys() == {"binding", "identity"}
                                    and isinstance(row["identity"], list) and len(row["identity"]) == 5
                                    and all(type(number) is int and number >= 0 for number in row["identity"])
                                    and isinstance(row["binding"], dict)
                                    and row["binding"].get("bytes") == row["identity"][2]):
                                selected.append((row["binding"], "observed-historical-artifact"))
                    for row, role in selected:
                        bound = located(row)
                        if bound is not None:
                            name = bound[0].relative_to(root).as_posix()
                            if name in candidates and bound[0] != source and _record_scope(Path(name)) == scope:
                                roles.setdefault(name, []).append(source.relative_to(root).as_posix() + ":" + role)
                except (OSError, ValueError, TypeError, KeyError, RecursionError):
                    continue
    return roles


def _retained_package_roles(root, targets, producer, checksum, raw, mappings):
    """Identify a self-described package through original source and byte pins."""
    roles = {}
    tree = ast.parse(raw)
    assignments = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            assignments.setdefault(node.targets[0].id, []).append(node.value)
    archives = set()
    receipts = set()
    kinds = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if (isinstance(key, ast.Constant) and key.value == "kind"
                        and isinstance(value, ast.Constant) and isinstance(value.value, str)):
                    kinds.add(value.value)
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        receiver = node.func.value
        if (node.func.attr == "open" and node.args and isinstance(node.args[0], ast.Constant)
                and node.args[0].value == "wb" and isinstance(receiver, ast.Name)
                and len(assignments.get(receiver.id, [])) == 1):
            path = assignments[receiver.id][0]
            if (isinstance(path, ast.BinOp) and isinstance(path.op, ast.Div)
                    and isinstance(path.right, ast.Constant) and isinstance(path.right.value, str)):
                archives.add(path.right.value)
        if (node.func.attr == "write_text" and isinstance(receiver, ast.BinOp) and isinstance(receiver.op, ast.Div)
                and isinstance(receiver.right, ast.Constant) and isinstance(receiver.right.value, str)
                and receiver.right.value.endswith(".json")):
            receipts.add(receiver.right.value)
    for name in targets:
        target = _record_path(root, name)
        if target is None or target.name not in archives or not target.name.endswith(".tar.gz") or not target.is_file():
            continue
        data = target.read_bytes()
        observed = False
        for receipt in receipts:
            path = _record_path(root, str(target.parent / receipt))
            if path is None or not path.is_file():
                continue
            record = _record_json(path.read_bytes())
            if (not isinstance(record, dict) or record.keys() != {"archive", "bytes", "outside_repository_replay", "public_upload", "external_download_tested"}
                    or not isinstance(record["archive"], dict) or record["archive"].keys() != {"path", "sha256"}
                    or type(record["bytes"]) is not int or record["bytes"] != len(data)
                    or record["public_upload"] is not False or record["external_download_tested"] is not False
                    or not isinstance(record["outside_repository_replay"], dict)):
                continue
            old = record["archive"]["path"]
            if not isinstance(old, str):
                continue
            for before, after in sorted(mappings.items(), key=lambda pair: -len(pair[0])):
                if isinstance(before, str) and isinstance(after, str) and (old == before or old.startswith(before + "/")):
                    old = after + old[len(before):]
                    break
            bound = _record_bytes(root, {**record["archive"], "path": old})
            if bound is not None and bound[0] == target:
                observed = True
                break
        if not observed:
            continue
        with _archive_members(target) as members:
            coordinate = target.name.removesuffix(".tar.gz") + "/manifest.json"
            if coordinate not in members or members[coordinate] is None:
                continue
            manifest = _record_json(members[coordinate][1]())
            if (not isinstance(manifest, dict) or manifest.keys() != {"kind", "public_upload", "producer", "files"}
                    or manifest["kind"] not in kinds or manifest["public_upload"] is not False
                    or not isinstance(manifest["producer"], dict) or manifest["producer"] != {"path": producer, "sha256": checksum}
                    or not isinstance(manifest["files"], dict) or not manifest["files"]):
                continue
            prefix = str(Path(coordinate).parent) + "/"
            expected = {coordinate}
            valid = True
            for relative, digest in manifest["files"].items():
                if (not isinstance(relative, str) or not isinstance(digest, str)
                        or re.fullmatch(r"[0-9a-f]{64}", digest) is None
                        or Path(relative).is_absolute() or ".." in Path(relative).parts
                        or Path(relative).as_posix() != relative or relative == "manifest.json"):
                    valid = False
                    break
                member = prefix + relative
                expected.add(member)
                if member not in members or members[member] is None or hashlib.sha256(members[member][1]()).hexdigest() != digest:
                    valid = False
                    break
            if valid and members.keys() == expected:
                roles[name] = [producer + ":source-bound-package-name"]
    return roles


def retained_producer_filename_roles(root: Path, candidates: set[str]) -> dict[str, list[str]]:
    """Join an existing archived writer contract with its source-bound receipt.

    The common static writer grammar supplies both the output filename and
    exact JSON selector for the output hash/size and writer's own hash. No new
    evidence roots or producer pins are introduced by this naming-only layer.
    """
    roles = {}
    candidates = {name for name in candidates if _recordable_version(name)}
    names = {Path(name).name for name in candidates}
    if not names:
        return roles
    for name in HISTORY_ROOTS:
        source = _record_path(root, name)
        if source is None or not source.is_file():
            continue
        try:
            record = _record_json(source.read_bytes())
            if not isinstance(record, dict) or not isinstance(record.get("source_archive"), dict):
                continue
            catalog = record["source_archive"]
            archive = _record_bytes(root, catalog)
            if archive is None or not isinstance(catalog.get("members"), list):
                continue
            scope = _record_scope(source.relative_to(root))
            targets = {target for target in candidates if _record_scope(Path(target)) == scope}
            if not targets:
                continue
            contracts = []
            with _archive_members(archive[0]) as members:
                for pin in catalog["members"]:
                    if (not isinstance(pin, dict) or not isinstance(pin.get("path"), str)
                            or not pin["path"].endswith(".py") or pin["path"] not in members
                            or _record_scope(Path(pin["path"])) != scope):
                        continue
                    member = members[pin["path"]]
                    if member is None:
                        continue
                    raw = member[1]()
                    if (type(pin.get("bytes")) is not int or len(raw) != pin["bytes"]
                            or hashlib.sha256(raw).hexdigest() != pin.get("sha256")
                            or not any(item.encode() in raw for item in names)):
                        continue
                    roles.update(_retained_package_roles(root, targets - roles.keys(), pin["path"], pin["sha256"], raw,
                                                         record.get("path_prefix_map", {})))
                    identities, references = {}, {}
                    outputs = written_names(raw.decode("utf-8"), identities=identities, references=references)
                    for receipt, selectors in references.items():
                        selectors = {(field, kind, target) for field, kind, target in selectors if target in names and target in outputs}
                        if receipt in outputs and identities.get(receipt) and selectors:
                            contracts.append((receipt, pin["path"], pin["sha256"], identities[receipt], selectors))
            receipts = {contract[0] for contract in contracts}
            for directory, children, files in os.walk(root / "logs" / Path(*scope)):
                children[:] = [child for child in children if child not in EXCLUDED_DIR_NAMES
                               and not (Path(directory) / child).is_symlink()]
                for receipt in set(files) & receipts:
                    path = Path(directory) / receipt
                    if _record_path(root, str(path)) is None:
                        continue
                    payload = _record_json(path.read_bytes())
                    def select(fields):
                        value = payload
                        for field in fields:
                            if not isinstance(value, dict) or field not in value:
                                return None
                            value = value[field]
                        return value
                    for expected, producer, checksum, identities, selectors in contracts:
                        if expected != receipt or not any(select(fields) == checksum for fields in identities):
                            continue
                        for target_name in {target for _, _, target in selectors}:
                            target = path.parent / target_name
                            relative = target.relative_to(root).as_posix()
                            if relative not in targets or _record_path(root, relative) is None or not target.is_file():
                                continue
                            raw = target.read_bytes()
                            selected = [(fields, kind) for fields, kind, target in selectors if target == target_name]
                            if (not any(kind == "artifact_digest" for _, kind in selected)
                                    or not all(select(fields) == hashlib.sha256(raw).hexdigest() if kind == "artifact_digest"
                                               else type(select(fields)) is int and select(fields) == len(raw)
                                               for fields, kind in selected)):
                                continue
                            roles[relative] = [path.relative_to(root).as_posix() + ":retained-writer-output:" + producer]
        except (OSError, ValueError, TypeError, KeyError, UnicodeError, SyntaxError, zipfile.BadZipFile, tarfile.TarError):
            continue
    return roles


def _pattern_capture_name(node: ast.AST) -> str | None:
    """Pattern captures bind names without an ast.Name Store node."""
    if isinstance(node, (ast.MatchAs, ast.MatchStar)):
        return node.name
    if isinstance(node, ast.MatchMapping):
        return node.rest
    return None


def _declared_path_arguments(tree: ast.AST) -> dict[int, dict[str, set[str]]]:
    """Return actual argparse Path slots per lexical function, without running it."""
    imports = [alias for node in tree.body if isinstance(node, ast.Import) for alias in node.names
               if (alias.asname or alias.name) == "argparse"]
    if len(imports) != 1 or imports[0].name != "argparse" or imports[0].asname is not None:
        return {}
    if any(isinstance(n, ast.Name) and n.id == "argparse" and isinstance(n.ctx, (ast.Store, ast.Del))
           or isinstance(n, ast.arg) and n.arg == "argparse"
           or _pattern_capture_name(n) == "argparse"
           or isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == "argparse"
           or isinstance(n, ast.ImportFrom) and any((a.asname or a.name) == "argparse" for a in n.names)
           or isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
           and n.attr in {"ArgumentParser", "add_argument", "parse_args"}
           for n in ast.walk(tree)):
        return {}
    result, scope_nodes = {}, {}
    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        nodes = []
        def collect(node):
            nodes.append(node)
            for child in ast.iter_child_nodes(node):
                if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                    collect(child)
        collect(scope)
        scope_nodes[id(scope)] = nodes
        assignments = {}
        stores = {}
        for n in nodes:
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                stores[n.id] = stores.get(n.id, 0) + 1
            elif isinstance(n, ast.arg):
                stores[n.arg] = stores.get(n.arg, 0) + 1
            elif (captured := _pattern_capture_name(n)) is not None:
                stores[captured] = stores.get(captured, 0) + 1
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                assignments[n.targets[0].id] = n.value
        parsers = {name for name, value in assignments.items() if stores.get(name) == 1
                   and isinstance(value, ast.Call) and ast.unparse(value.func) == "argparse.ArgumentParser"}
        for namespace, value in assignments.items():
            if (stores.get(namespace) != 1 or not isinstance(value, ast.Call) or not isinstance(value.func, ast.Attribute)
                    or value.func.attr != "parse_args" or not isinstance(value.func.value, ast.Name)
                    or value.func.value.id not in parsers):
                continue
            if any(isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
                   and isinstance(n.value, ast.Name) and n.value.id == namespace for n in nodes):
                continue
            flags = set()
            for n in nodes:
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "add_argument"
                        and isinstance(n.func.value, ast.Name) and n.func.value.id == value.func.value.id
                        and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)
                        and n.args[0].value.startswith("--")
                        and not any(k.arg == "dest" for k in n.keywords)
                        and any(k.arg == "type" and isinstance(k.value, ast.Name) and k.value.id == "Path" for k in n.keywords)):
                    flags.add(n.args[0].value[2:].replace("-", "_"))
            if flags:
                for n in nodes:
                    result.setdefault(id(n), {})[namespace] = flags
    functions = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.FunctionDef):
            functions.setdefault(n.name, []).append(n)
    rebound = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))}
    rebound.update(name for n in ast.walk(tree) if (name := _pattern_capture_name(n)) is not None)
    for _ in range(len(functions)):
        changed = False
        for call in ast.walk(tree):
            if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name)
                    or len(functions.get(call.func.id, [])) != 1 or call.func.id in rebound):
                continue
            function = functions[call.func.id][0]
            if function.decorator_list:
                continue
            for argument, parameter in zip(call.args, function.args.args):
                flags = result.get(id(call), {}).get(argument.id) if isinstance(argument, ast.Name) else None
                if not flags:
                    continue
                nodes = scope_nodes[id(function)]
                if any(isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)) and n.id == parameter.arg
                       or _pattern_capture_name(n) == parameter.arg
                       or isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
                       and isinstance(n.value, ast.Name) and n.value.id == parameter.arg for n in nodes):
                    continue
                for n in nodes:
                    if parameter.arg not in result.get(id(n), {}):
                        result.setdefault(id(n), {})[parameter.arg] = flags
                        changed = True
        if not changed:
            break
    return result


def current_producer_output_filename_roles(root: Path, candidates: set[str], verified_producers: set[str]) -> dict[str, list[str]]:
    """Join literal producer outputs with its proven own-source SHA selector.

    The common writer interpreter validates hash data flow and imported helper
    identities. A narrow local-writer probe additionally resolves a named Path
    argument that the main interpreter could not trace through argparse. No
    probe is executed, and no candidate is promoted to scientific authority.
    """
    roles = {}
    targets = {}
    for name in candidates:
        if _recordable_version(name) and name.endswith(".json"):
            targets.setdefault((_record_scope(Path(name)), Path(name).name), []).append(name)
    for relative in verified_producers:
        source = _record_path(root, relative)
        scope = _record_scope(Path(relative))
        if source is None or source.suffix != ".py" or not source.is_file():
            continue
        try:
            raw = source.read_bytes()
            names = {name for owner, name in targets if owner == scope and name.encode() in raw}
            if not names:
                continue
            tree = ast.parse(raw)
            modules = {}
            for node in tree.body:
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        path = source.parent / (alias.name + ".py")
                        if (path.relative_to(root).as_posix() in verified_producers
                                and _record_path(root, str(path)) is not None and path.is_file()):
                            modules[alias.name] = path.read_text(encoding="utf-8")
            identities = {}
            outputs = written_names(raw.decode("utf-8"), identities=identities, modules=modules)
            fields = set().union(*identities.values()) if identities else set()
            if not fields:
                continue
            functions = {}
            assignments = {}
            path_arguments = _declared_path_arguments(tree)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    functions.setdefault(node.name, []).append(node)
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    assignments.setdefault(node.targets[0].id, []).append(node.value)
            captured_names = {name for n in ast.walk(tree) if (name := _pattern_capture_name(n)) is not None}
            def literal_output(node, slots, seen=frozenset()):
                if (isinstance(node, ast.Name) and node.id not in seen and node.id not in captured_names
                        and len(assignments.get(node.id, [])) == 1):
                    return literal_output(assignments[node.id][0], slots, seen | {node.id})
                if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
                        and isinstance(node.right, ast.Constant) and node.right.value in names
                        and isinstance(node.left, ast.Attribute) and isinstance(node.left.value, ast.Name)
                        and node.left.attr in slots.get(node.left.value.id, set())):
                    return node.right.value
                return None
            imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
                       and (isinstance(node, ast.Import) and all(a.name in {"json", "pathlib"} for a in node.names)
                            or isinstance(node, ast.ImportFrom) and node.module == "pathlib")]
            bound_names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))}
            bound_names.update(name for n in ast.walk(tree) if (name := _pattern_capture_name(n)) is not None)
            for call in ast.walk(tree):
                if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name)
                        or len(functions.get(call.func.id, [])) != 1 or call.func.id in bound_names
                        or len(call.args) != 2 or call.keywords):
                    continue
                name = literal_output(call.args[0], path_arguments.get(id(call), {}))
                if name is None:
                    continue
                helper = functions[call.func.id][0]
                # The harness only asks whether this actual helper writes its
                # supplied path. It supplies no producer identity evidence.
                probe = ast.Module(body=imports + [helper, ast.Expr(value=ast.Call(
                    func=ast.Name(id=helper.name, ctx=ast.Load()), args=[ast.Call(
                        func=ast.Name(id="Path", ctx=ast.Load()), args=[ast.Constant(value=name)], keywords=[]),
                        ast.Dict(keys=[], values=[])], keywords=[]))], type_ignores=[])
                if name in written_names(ast.unparse(ast.fix_missing_locations(probe))):
                    outputs.add(name)
            checksum = hashlib.sha256(raw).hexdigest()
            for name in outputs & names:
                for target_name in targets.get((scope, name), []):
                    target = _record_path(root, target_name)
                    if target is None or target == source or not target.is_file():
                        continue
                    payload = _record_json(target.read_bytes())
                    def select(selector):
                        value = payload
                        for field in selector:
                            if not isinstance(value, dict) or field not in value:
                                return None
                            value = value[field]
                        return value
                    if isinstance(payload, dict) and any(select(selector) == checksum for selector in fields):
                        roles[target_name] = [relative + ":source-bound-literal-output"]
        except (OSError, ValueError, TypeError, SyntaxError, UnicodeError, RecursionError):
            continue
    return roles


def fixed_python_input_filename_roles(root: Path, candidates: set[str], verified_producers: set[str]) -> dict[str, list[str]]:
    """Read literal fixed-input coordinates from current or preserved readers.

    A local reader must consume its first path argument; the actual call must
    supply a literal SHA matching the current file. Archived readers retain
    their complete verified member coordinate and existing relocation map.
    This is an input-name role, not permission to use that input scientifically.
    """
    roles = {}
    candidates = {name for name in candidates if _recordable_version(name)}
    if not candidates:
        return roles
    sources = []
    scopes = {_record_scope(Path(name)) for name in candidates}
    for name in verified_producers:
        path = _record_path(root, name)
        if path is not None and path.suffix == ".py" and path.is_file() and _record_scope(Path(name)) in scopes:
            sources.append((name, path.read_bytes(), {}))
    for name in HISTORY_ROOTS:
        path = _record_path(root, name)
        if path is None or not path.is_file() or _record_scope(Path(name)) not in scopes:
            continue
        try:
            record = _record_json(path.read_bytes())
            catalog = record.get("source_archive", {})
            archive = _record_bytes(root, catalog)
            mappings = record.get("path_prefix_map")
            if archive is None or not isinstance(catalog.get("members"), list) or not isinstance(mappings, dict):
                continue
            with _archive_members(archive[0]) as members:
                for pin in catalog["members"]:
                    if (not isinstance(pin, dict) or not isinstance(pin.get("path"), str)
                            or not pin["path"].endswith(".py") or pin["path"] not in members
                            or _record_scope(Path(pin["path"])) != _record_scope(Path(name))):
                        continue
                    member = members[pin["path"]]
                    if member is None:
                        continue
                    raw = member[1]()
                    if type(pin.get("bytes")) is int and len(raw) == pin["bytes"] and hashlib.sha256(raw).hexdigest() == pin.get("sha256"):
                        sources.append((pin["path"], raw, mappings))
        except (OSError, ValueError, TypeError, KeyError, zipfile.BadZipFile, tarfile.TarError):
            continue
    for coordinate, raw, mappings in sources:
        owner = _record_scope(Path(coordinate))
        names = {Path(name).name for name in candidates if _record_scope(Path(name)) == owner}
        if not any(name.encode() in raw for name in names):
            continue
        try:
            tree = ast.parse(raw)
            bindings = {}
            stores = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        bindings.setdefault(alias.asname or alias.name.split(".")[0], []).append(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        bindings.setdefault(alias.asname or alias.name, []).append((node.module, alias.name))
                elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    stores[node.id] = stores.get(node.id, 0) + 1
                elif isinstance(node, ast.arg):
                    stores[node.arg] = stores.get(node.arg, 0) + 1
                elif (captured := _pattern_capture_name(node)) is not None:
                    stores[captured] = stores.get(captured, 0) + 1
            if (not any(isinstance(node, ast.ImportFrom) and node.module == "pathlib"
                        and any(a.name == "Path" and a.asname is None for a in node.names) for node in tree.body)
                    or bindings.get("Path") != [("pathlib", "Path")]
                    or any(stores.get(n) or n in bindings for n in ("__file__", "next"))
                    or stores.get("Path")
                    or any(stores.get(name) for name in bindings)
                    or any(isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
                           and n.attr in {"read_bytes", "read_text", "open", "resolve", "sha256", "hexdigest", "Path"}
                           for n in ast.walk(tree))
                    or any(isinstance(n, ast.Name) and n.id in {"eval", "exec", "setattr", "globals", "locals", "__import__"}
                           for n in ast.walk(tree))):
                continue
            assignments = {}
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    assignments.setdefault(node.targets[0].id, []).append(node.value)
            def value(node, seen=frozenset()):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    return node.value
                if isinstance(node, ast.Name):
                    if node.id == "__file__":
                        return root / coordinate
                    if node.id not in seen and len(assignments.get(node.id, [])) == 1 and stores.get(node.id) == 1:
                        return value(assignments[node.id][0], seen | {node.id})
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
                    a, b = value(node.left, seen), value(node.right, seen)
                    if isinstance(a, Path) and isinstance(b, str):
                        return a / b
                if isinstance(node, ast.Attribute) and node.attr == "parent":
                    parent = value(node.value, seen)
                    return parent.parent if isinstance(parent, Path) else None
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id == "Path" and len(node.args) == 1:
                        path = value(node.args[0], seen)
                        return Path(path) if isinstance(path, (Path, str)) else None
                    if isinstance(node.func, ast.Attribute) and node.func.attr == "resolve" and not node.args:
                        return value(node.func.value, seen)
                    if (isinstance(node.func, ast.Name) and node.func.id == "next" and len(node.args) == 1
                            and ast.dump(node.args[0]) == ast.dump(ast.parse(
                                "(p for p in Path(__file__).resolve().parents if (p / '.git').exists())", mode="eval").body)):
                        return root
                return None
            functions = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    functions.setdefault(node.name, []).append(node)
            imports = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
            hashers = set()
            for name, definitions in functions.items():
                if len(definitions) != 1 or name in bindings or stores.get(name) or definitions[0].decorator_list:
                    continue
                # The existing interpreter proves actual hash return flow;
                # a docstring mentioning sha256 supplies no evidence.
                probe = ast.Module(body=imports + [definitions[0]] + ast.parse(
                    "from pathlib import Path\nimport json\n"
                    f"Path('input-role-probe.json').write_text(json.dumps({{'digest': {name}(Path(__file__))}}))"
                ).body, type_ignores=[])
                identities = {}
                written_names(ast.unparse(ast.fix_missing_locations(probe)), identities=identities)
                if ("digest",) in identities.get("input-role-probe.json", set()):
                    hashers.add(name)
            readers = set()
            require_functions = set()
            for name, definitions in functions.items():
                if (len(definitions) == 1 and definitions[0].args.args and not definitions[0].decorator_list
                        and name not in bindings and not stores.get(name)):
                    function = definitions[0]
                    parameter = function.args.args[0].arg
                    if (len(function.body) == 1 and isinstance(function.body[0], ast.If)
                            and ast.dump(function.body[0].test) == ast.dump(ast.parse("not " + parameter, mode="eval").body)
                            and len(function.body[0].body) == 1 and isinstance(function.body[0].body[0], ast.Raise)
                            and not function.body[0].orelse):
                        require_functions.add(name)
            for name, definitions in functions.items():
                if len(definitions) != 1 or name in bindings or stores.get(name) or definitions[0].decorator_list:
                    continue
                function = definitions[0]
                if len(function.args.args) != 2:
                    continue
                first, expected = [arg.arg for arg in function.args.args]
                values = {}
                invalid = False
                for n in ast.walk(function):
                    if isinstance(n, ast.Assign):
                        if len(n.targets) != 1 or not isinstance(n.targets[0], ast.Name):
                            continue
                        key = n.targets[0].id
                        if key == first:
                            if ast.dump(n.value) != ast.dump(ast.parse(first + ".resolve()", mode="eval").body):
                                invalid = True
                        elif key == expected or key in values:
                            invalid = True
                        else:
                            values[key] = n.value
                    elif isinstance(n, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr, ast.Global, ast.Nonlocal)):
                        invalid = True
                if any(_pattern_capture_name(n) in {first, expected, *values}
                       for n in ast.walk(function)):
                    invalid = True
                if invalid:
                    continue
                def digest(node, seen=frozenset()):
                    if isinstance(node, ast.Name) and node.id in values and node.id not in seen:
                        return digest(values[node.id], seen | {node.id})
                    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in hashers
                            and len(node.args) == 1 and not node.keywords
                            and isinstance(node.args[0], ast.Name) and node.args[0].id == first)
                def comparison(node):
                    return (isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq)
                            and len(node.comparators) == 1
                            and (digest(node.left) and isinstance(node.comparators[0], ast.Name) and node.comparators[0].id == expected
                                 or digest(node.comparators[0]) and isinstance(node.left, ast.Name) and node.left.id == expected))
                for n in ast.walk(function):
                    if isinstance(n, ast.Assert) and comparison(n.test):
                        readers.add(name)
                    if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in require_functions
                            and n.args and comparison(n.args[0])):
                        readers.add(name)
            path_parameters = _declared_path_arguments(tree)
            for call in ast.walk(tree):
                if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id not in readers
                        or len(call.args) != 2 or call.keywords):
                    continue
                path, checksum = value(call.args[0]), value(call.args[1])
                if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
                    continue
                argument = call.args[0]
                slots = path_parameters.get(id(call), {})
                if (not isinstance(path, Path) and isinstance(argument, ast.BinOp) and isinstance(argument.op, ast.Div)
                        and isinstance(argument.left, ast.Attribute) and isinstance(argument.left.value, ast.Name)
                        and argument.left.attr in slots.get(argument.left.value.id, set())
                        and isinstance(argument.right, ast.Constant) and argument.right.value in names):
                    for target in candidates:
                        if (_record_scope(Path(target)) == owner and Path(target).name == argument.right.value
                                and _record_bytes(root, {"path": target, "sha256": checksum}) is not None):
                            roles.setdefault(target, []).append(coordinate + ":declared-fixed-input-name")
                    continue
                if not isinstance(path, Path) or not path.is_absolute():
                    continue
                original = path.relative_to(root).as_posix()
                for before, after in sorted(mappings.items(), key=lambda pair: -len(pair[0])):
                    if isinstance(before, str) and isinstance(after, str) and (original == before or original.startswith(before + "/")):
                        original = after + original[len(before):]
                        break
                if original not in candidates or _record_scope(Path(original)) != owner:
                    continue
                bound = _record_bytes(root, {"path": original, "sha256": checksum})
                if bound is not None:
                    roles.setdefault(original, []).append(coordinate + ":fixed-sha-read-input")
        except (OSError, ValueError, TypeError, KeyError, SyntaxError, RecursionError):
            continue
    return roles


def completed_verifier_input_filename_roles(root: Path, candidates: set[str], verified_producers: set[str]) -> dict[str, list[str]]:
    """Join a completed observation with its verified literal digest selector.

    The source's returned field identifies a hashed input basename. Its closed
    operational receipt records that digest. The role authenticates the named
    observation, not the verifier's scientific or execution-success authority.
    """
    roles = {}
    targets = {name for name in candidates if _recordable_version(name)}
    for producer in verified_producers:
        path = _record_path(root, producer)
        owner = _record_scope(Path(producer))
        names = {Path(name).name for name in targets if _record_scope(Path(name)) == owner}
        if path is None or path.suffix != ".py" or not path.is_file() or not names:
            continue
        try:
            raw = path.read_bytes()
            if not any(name.encode() in raw for name in names):
                continue
            tree = ast.parse(raw)
            imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
            bindings, rebound, definitions = {}, set(), {}
            captured_names = {name for n in ast.walk(tree) if (name := _pattern_capture_name(n)) is not None}
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        bindings.setdefault(alias.asname or alias.name.split(".")[0], []).append(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        bindings.setdefault(alias.asname or alias.name, []).append((node.module, alias.name))
                elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    rebound.add(node.id)
                elif isinstance(node, ast.arg):
                    rebound.add(node.arg)
                elif (captured := _pattern_capture_name(node)) is not None:
                    rebound.add(captured)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    definitions[node.name] = definitions.get(node.name, 0) + 1
            if (bindings.get("Path") != [("pathlib", "Path")] or bindings.get("hashlib") != ["hashlib"]
                    or any(name in rebound or name in definitions for name in bindings)
                    or "__file__" in rebound or "__file__" in bindings
                    or any(isinstance(n, ast.Name) and n.id in {"exec", "eval", "globals", "locals", "setattr", "delattr", "__import__"}
                           for n in ast.walk(tree))
                    or any(isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
                           and n.attr in {"Path", "read_bytes", "read_text", "open", "sha256", "hexdigest"}
                           for n in ast.walk(tree))):
                continue
            # Only the direct standard-library hash return is supported here.
            hashers = set()
            for function in tree.body:
                if (not isinstance(function, ast.FunctionDef) or function.decorator_list
                        or function.name in rebound or function.name in bindings or definitions.get(function.name) != 1):
                    continue
                probe = ast.Module(body=imports + [function] + ast.parse(
                    "from pathlib import Path\nimport json\n"
                    f"Path('observed-input.json').write_text(json.dumps({{'digest': {function.name}(Path(__file__))}}))"
                ).body, type_ignores=[])
                identities = {}
                written_names(ast.unparse(ast.fix_missing_locations(probe)), identities=identities)
                if ("digest",) in identities.get("observed-input.json", set()):
                    hashers.add(function.name)
            if not hashers:
                continue
            selected = {}
            for node in ast.walk(tree):
                if not isinstance(node, ast.Return) or not isinstance(node.value, ast.Dict):
                    continue
                for key, value in zip(node.value.keys, node.value.values):
                    if (isinstance(key, ast.Constant) and isinstance(key.value, str)
                            and isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in hashers
                            and len(value.args) == 1 and not value.keywords and isinstance(value.args[0], ast.BinOp)
                            and isinstance(value.args[0].op, ast.Div) and isinstance(value.args[0].right, ast.Constant)
                            and value.args[0].right.value in names
                            and not any(isinstance(item, ast.Name) and item.id in captured_names
                                        for item in ast.walk(value.args[0]))):
                        selected[key.value] = value.args[0].right.value
            if not selected:
                continue
            checksum = hashlib.sha256(raw).hexdigest()
            base = root / "logs" / Path(*owner)
            if _record_path(root, str(base)) is None:
                continue
            for directory, children, files in os.walk(base):
                children[:] = [name for name in children if name not in EXCLUDED_DIR_NAMES
                               and not (Path(directory) / name).is_symlink()]
                for filename in files:
                    source = Path(directory) / filename
                    if source.suffix != ".json" or source.is_symlink():
                        continue
                    observed = source.read_bytes()
                    if checksum.encode() not in observed:
                        continue
                    record = _record_json(observed)
                    fields = {"version", "kind", "verified_unix", "verifier_sha256", "actual_tool_chunk_id", "actual_exit_code", "verification"}
                    if (not isinstance(record, dict) or record.keys() != fields
                            or type(record["version"]) is not int or record["version"] != 1
                            or record["kind"] != "Actual completed portable-verifier execution"
                            or record["verifier_sha256"] != checksum
                            or type(record["actual_exit_code"]) is not int or record["actual_exit_code"] != 0
                            or not isinstance(record["actual_tool_chunk_id"], str) or not record["actual_tool_chunk_id"]
                            or type(record["verified_unix"]) not in (int, float) or not math.isfinite(record["verified_unix"])
                            or not 0 <= record["verified_unix"] <= datetime.now(timezone.utc).timestamp()
                            or not isinstance(record["verification"], dict) or record["verification"].get("status") != "PASS"):
                        continue
                    for field, name in selected.items():
                        for target in targets:
                            if (_record_scope(Path(target)) == owner and Path(target).name == name
                                    and _record_bytes(root, {"path": target, "sha256": record["verification"].get(field)}) is not None):
                                roles.setdefault(target, []).append(source.relative_to(root).as_posix() + ":observed-verifier-input:" + producer)
        except (OSError, ValueError, TypeError, SyntaxError, KeyError, UnicodeError, RecursionError):
            continue
    return roles


def python_reader_filename_roles(root: Path, candidates: set[str]) -> dict[str, list[str]]:
    """Recognize actual static read/import paths and canonical install inputs.

    Literal path evaluation never executes a producer. Dynamic arguments,
    prose strings, unresolved aliases and neighboring files supply no role.
    Historical log scripts require a literal copy to a canonical case file and
    matching current or closed past observed bytes. A separately typed retained
    declaration can name past input bytes after disposable outputs disappear;
    that role does not authenticate execution. A canonical file may have
    advanced since the observation. Active script readers may name inputs.
    """
    roles = {}
    candidates = {name for name in candidates if _recordable_version(name)}
    scopes = {_record_scope(Path(name)) for name in candidates}
    sources = set()
    for scope in scopes:
        base = root / "scripts" / Path(*scope)
        if _record_path(root, str(base)) is not None:
            sources.update(base.rglob("*.py"))
    for name in candidates:
        sources.update((root / name).parent.glob("*.py"))
    for source in sources:
        if _record_path(root, str(source)) is None or not source.is_file():
            continue
        try:
            raw = source.read_bytes()
            tree = ast.parse(raw)
            if not any(isinstance(node, ast.ImportFrom) and node.module == "pathlib"
                       and any(alias.name == "Path" and alias.asname is None for alias in node.names)
                       for node in tree.body):
                continue
            imports = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.setdefault(alias.asname or alias.name.split(".")[0], []).append(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    for alias in node.names:
                        imports.setdefault(alias.asname or alias.name, []).append((node.module, alias.name))
            if (imports.get("Path") != [("pathlib", "Path")]
                    or imports.get("importlib", ["importlib.util"]) != ["importlib.util"]
                    or "__file__" in imports or "next" in imports
                    or any(isinstance(n, ast.Name) and n.id in {"exec", "eval", "setattr", "delattr", "globals", "locals", "__import__"}
                           for n in ast.walk(tree))
                    or any(isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
                           and n.attr in {"read_bytes", "read_text", "write_bytes", "resolve", "Path", "spec_from_file_location"}
                           for n in ast.walk(tree))):
                continue
            stores = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                    stores[node.id] = stores.get(node.id, 0) + 1
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    stores[node.name] = stores.get(node.name, 0) + 1
                elif isinstance(node, ast.arg):
                    stores[node.arg] = stores.get(node.arg, 0) + 1
                elif (captured := _pattern_capture_name(node)) is not None:
                    stores[captured] = stores.get(captured, 0) + 1
            if any(stores.get(name) for name in ("Path", "__file__", "importlib")):
                continue
            captured_names = {name for n in ast.walk(tree) if (name := _pattern_capture_name(n)) is not None}
            assigned = {}
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    assigned.setdefault(node.targets[0].id, []).append(node.value)
            def resolve(node, local=None, seen=frozenset()):
                local = local or {}
                if isinstance(node, ast.Name):
                    if node.id == "__file__":
                        return source
                    if node.id in local and node.id not in captured_names:
                        return local[node.id]
                    if node.id not in seen and len(assigned.get(node.id, [])) == 1 and stores.get(node.id) == 1:
                        return resolve(assigned[node.id][0], local, seen | {node.id})
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    return node.value
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
                    left, right = resolve(node.left, local, seen), resolve(node.right, local, seen)
                    if isinstance(left, Path) and isinstance(right, (str, Path)):
                        return left / right
                if isinstance(node, ast.Attribute) and node.attr == "parent":
                    path = resolve(node.value, local, seen)
                    return path.parent if isinstance(path, Path) else None
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id == "Path" and len(node.args) == 1 and not node.keywords:
                        value = resolve(node.args[0], local, seen)
                        return Path(value) if isinstance(value, (str, Path)) else None
                    if isinstance(node.func, ast.Attribute) and node.func.attr == "resolve" and not node.args and not node.keywords:
                        return resolve(node.func.value, local, seen)
                    if (isinstance(node.func, ast.Name) and node.func.id == "next" and len(node.args) == 1
                            and isinstance(node.args[0], ast.GeneratorExp)):
                        generator = node.args[0]
                        if (len(generator.generators) == 1 and isinstance(generator.elt, ast.Name)):
                            clause = generator.generators[0]
                            if (isinstance(clause.target, ast.Name) and clause.target.id == generator.elt.id
                                    and isinstance(clause.iter, ast.Attribute) and clause.iter.attr == "parents"
                                    and len(clause.ifs) == 1):
                                origin = resolve(clause.iter.value, local, seen)
                                expected = ast.parse(f"({clause.target.id} / '.git').exists()", mode="eval").body
                                if isinstance(origin, Path) and ast.dump(clause.ifs[0]) == ast.dump(expected):
                                    return next((p for p in origin.parents if (p / ".git").exists()), None)
                return None
            owner = _record_scope(source.relative_to(root))
            active = source.relative_to(root).parts[0] == "scripts"
            def remember(path, role):
                if not isinstance(path, Path) or not path.is_absolute():
                    return
                safe = _record_path(root, str(path))
                if safe is None or not safe.is_file():
                    return
                relative = safe.relative_to(root).as_posix()
                if relative in candidates and safe != source and _record_scope(Path(relative)) == owner:
                    roles.setdefault(relative, []).append(source.relative_to(root).as_posix() + ":" + role)
            def observed_install(before, after, *, declaration_only=False):
                raw = before.read_bytes()
                if raw == after.read_bytes():
                    return True
                # A terminal immutable-input observation binds the old
                # canonical bytes without pretending those are current bytes.
                fields = {"schema", "started_at", "runner", "python", "case_dir", "status", "immutable_inputs",
                    "initial_log", "planned_commands", "stages", "first_failure", "integrity_failures", "seal_attempted",
                    "review_receipts", "semantic_review_status", "hash_scope", "final_log",
                    "final_answer_binding_matches_bytes", "completed_at"}
                stage_fields = {"name", "phase", "argv", "started_at", "cwd", "timeout_seconds", "timed_out",
                    "actual_process_exit_code", "exception", "completed_at", "elapsed_seconds", "stdout", "stderr",
                    "exit_code", "advisory_and_unknown_lines", "log_before", "log_after", "immutable_inputs_after",
                    "log_change_within_expected_scope"}
                for receipt in source.parent.rglob("finalization_receipt.json"):
                    if _record_path(root, str(receipt)) is None:
                        continue
                    record = _record_json(receipt.read_bytes())
                    if (not isinstance(record, dict) or record.keys() != fields
                            or record["status"] != "all_commands_exit0_and_answer_bytes_sealed"
                            or record["first_failure"] is not None or record["integrity_failures"] != []
                            or record["seal_attempted"] is not True or record["final_answer_binding_matches_bytes"] is not True
                            or _record_path(root, record["case_dir"]) != after.parent
                            or not isinstance(record["immutable_inputs"], dict)
                            or not isinstance(record["stages"], list) or not record["stages"]):
                        continue
                    start, finish = _record_time(record["started_at"]), _record_time(record["completed_at"])
                    if start is None or finish is None or not start <= finish <= datetime.now(timezone.utc):
                        continue
                    matching = [row for key, row in record["immutable_inputs"].items()
                        if isinstance(row, dict) and row.keys() == {"path", "sha256", "bytes"}
                        and _record_path(root, key) == after and _record_path(root, row["path"]) == after
                        and type(row["bytes"]) is int and row["bytes"] == len(raw)
                        and row["sha256"] == hashlib.sha256(raw).hexdigest()]
                    if len(matching) != 1:
                        continue
                    if declaration_only:
                        # A closed retained declaration still names an old
                        # canonical input when disposable stdout/stderr were
                        # removed. This role does not authenticate execution
                        # output or assert that the current canonical agrees.
                        def declared_row(row):
                            return (isinstance(row, dict) and row.keys() == {"path", "sha256", "bytes"}
                                    and _record_path(root, row["path"]) is not None
                                    and type(row["bytes"]) is int and row["bytes"] >= 0
                                    and isinstance(row["sha256"], str)
                                    and re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is not None)
                        if (record["schema"] != "spectra_unchanged_cli_finalization_v1"
                                or not declared_row(record["runner"])
                                or _record_bytes(root, record["runner"]) is None
                                or _record_scope(_record_path(root, record["runner"]["path"]).relative_to(root)) != owner
                                or not isinstance(record["python"], str) or not record["python"]
                                or not all(declared_row(row) and _record_path(root, key) == _record_path(root, row["path"])
                                           for key, row in record["immutable_inputs"].items())
                                or not declared_row(record["initial_log"]) or not declared_row(record["final_log"])
                                or not isinstance(record["review_receipts"], list)
                                or not all(declared_row(row) for row in record["review_receipts"])
                                or not isinstance(record["semantic_review_status"], str)
                                or not isinstance(record["hash_scope"], str)
                                or not isinstance(record["planned_commands"], list)
                                or len(record["planned_commands"]) != len(record["stages"])):
                            continue
                        plans = record["planned_commands"]
                        if any(not isinstance(plan, dict) or plan.keys() != {"name", "phase", "argv"}
                               for plan in plans):
                            continue
                    previous = start
                    valid = True
                    for index, stage in enumerate(record["stages"]):
                        if (not isinstance(stage, dict)
                                or not stage_fields - {"log_change_within_expected_scope"} <= stage.keys() <= stage_fields
                                or stage.get("log_change_within_expected_scope", True) is not True
                                or stage["timed_out"] is not False or stage["exception"] is not None
                                or type(stage["actual_process_exit_code"]) is not int or stage["actual_process_exit_code"] != 0
                                or type(stage["exit_code"]) is not int or stage["exit_code"] != 0
                                or stage["immutable_inputs_after"] != record["immutable_inputs"]):
                            valid = False
                            break
                        if declaration_only:
                            if (not isinstance(stage["name"], str) or not stage["name"]
                                    or stage["phase"] not in {"preseal", "seal", "postseal"}
                                    or not isinstance(stage["argv"], list) or not stage["argv"]
                                    or not all(isinstance(arg, str) and arg for arg in stage["argv"])
                                    or plans[index] != {key: stage[key] for key in ("name", "phase", "argv")}
                                    or _record_path(root, stage["cwd"]) != root
                                    or type(stage["timeout_seconds"]) not in (int, float) or not math.isfinite(stage["timeout_seconds"])
                                    or stage["timeout_seconds"] <= 0
                                    or type(stage["elapsed_seconds"]) not in (int, float) or not math.isfinite(stage["elapsed_seconds"])
                                    or stage["elapsed_seconds"] < 0
                                    or not isinstance(stage["advisory_and_unknown_lines"], list)
                                    or not all(isinstance(line, str) for line in stage["advisory_and_unknown_lines"])
                                    or not declared_row(stage["log_before"]) or not declared_row(stage["log_after"])):
                                valid = False
                                break
                            for output in (stage["stdout"], stage["stderr"]):
                                if (not declared_row(output)
                                        or _record_path(root, output["path"]).parent != receipt.parent
                                        or _record_path(root, output["path"]).exists()
                                        and _record_bytes(root, output) is None):
                                    valid = False
                                    break
                            if not valid:
                                break
                        elif _record_bytes(root, stage["stdout"]) is None or _record_bytes(root, stage["stderr"]) is None:
                            valid = False
                            break
                        first, last = _record_time(stage["started_at"]), _record_time(stage["completed_at"])
                        if first is None or last is None or not previous <= first <= last <= finish:
                            valid = False
                            break
                        previous = last
                    if valid:
                        return True
                return False
            for node in ast.walk(tree):
                if active and isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Attribute) and node.func.attr in {"read_text", "read_bytes"}:
                        remember(resolve(node.func.value), "current-python-read-input")
                    if (isinstance(node.func, ast.Attribute) and ast.unparse(node.func) == "importlib.util.spec_from_file_location"
                            and any(isinstance(item, ast.Import) and any(alias.name == "importlib.util" and alias.asname is None
                                                                        for alias in item.names) for item in tree.body)
                            and len(node.args) == 2):
                        remember(resolve(node.args[1]), "current-python-import-input")
                if (isinstance(node, ast.For) and isinstance(node.target, (ast.Tuple, ast.List))
                        and len(node.target.elts) == 2 and all(isinstance(item, ast.Name) for item in node.target.elts)
                        and isinstance(node.iter, (ast.Tuple, ast.List))):
                    for row in node.iter.elts:
                        if not isinstance(row, (ast.Tuple, ast.List)) or len(row.elts) != 2:
                            continue
                        pair = [resolve(item) for item in row.elts]
                        if not all(isinstance(item, str) for item in pair):
                            continue
                        local = dict(zip((item.id for item in node.target.elts), pair))
                        for statement in node.body:
                            if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
                                value = resolve(statement.value, local)
                                if value is not None:
                                    local[statement.targets[0].id] = value
                            if (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)
                                    and isinstance(statement.value.func, ast.Attribute) and statement.value.func.attr == "write_bytes"
                                    and len(statement.value.args) == 1 and not statement.value.keywords
                                    and isinstance(statement.value.args[0], ast.Call)
                                    and isinstance(statement.value.args[0].func, ast.Attribute)
                                    and statement.value.args[0].func.attr == "read_bytes" and not statement.value.args[0].args
                                    and not statement.value.args[0].keywords):
                                before = resolve(statement.value.args[0].func.value, local)
                                after = resolve(statement.value.func.value, local)
                                if (isinstance(before, Path) and isinstance(after, Path)
                                        and _record_path(root, str(before)) is not None and _record_path(root, str(after)) is not None
                                        and after.is_file() and before.is_file()
                                        and after.relative_to(root).parts[0] == "docs"
                                        and any(after.relative_to(root).is_relative_to(Path("docs") / kind)
                                                for kind in axis.KINDS_BY_PATH if kind.endswith("/cases"))):
                                    if observed_install(before, after):
                                        remember(before, "canonical-case-install-input")
                                    elif observed_install(before, after, declaration_only=True):
                                        remember(before, "declared-past-canonical-install-input-name")
        except (OSError, ValueError, TypeError, SyntaxError, RecursionError):
            continue
    return roles


def _declared_naming_exemptions() -> tuple[set[str], tuple[str, ...], tuple[str, ...]]:
    """명명 규약이 허용한 약어·회의 접두사·케이스 경로를 axis 선언에서 읽는다.

    예외 목록을 검사기에 중복 저장하지 않아 규약과 검사 범위가 달라지는 것을 방지한다.
    """
    #: 3GPP·표준 약어와 파티션 이름 — §7.5 「3GPP/표준 약어 = 대문자」.
    names = set(axis.ALL_PARTITIONS)
    names |= {v["ftp_root"] for v in axis.TSG_REGISTRY.values()}
    names |= {"TR", "TS", "CR"}
    #: 회의 폴더 이름(`TSGR1_118`) — 3GPP FTP 가 정한 이름이라 개명 대상이 아니다.
    prefixes = tuple(sorted({q for w in axis.WG_REGISTRY.values()
                             for q in (w.get("meeting_folder_prefixes") or ())}))
    #: 신원·케이스 자리 — §7.2 「케이스·팀 식별자 그대로」. 어느 자리가 그런
    #: 자리인지는 `axis.KINDS_BY_PATH` 가 `…/cases` 로 선언한다.
    case_roots = tuple(sorted(f"docs/{k}" for k in axis.KINDS_BY_PATH
                              if k.endswith("cases")))
    return names, prefixes, case_roots


def _load_naming_baseline() -> tuple[set[str], str | None]:
    """동결 목록을 읽는다. 부재는 빈 집합이 아니라 **결함**이다."""
    if not NAMING_BASELINE.exists():
        return set(), f"동결 목록 부재: {NAMING_BASELINE.relative_to(PROJECT_ROOT)} (--freeze 로 생성)"
    try:
        payload = json.loads(NAMING_BASELINE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeError) as exc:
        return set(), f"동결 목록을 읽지 못함: {NAMING_BASELINE.relative_to(PROJECT_ROOT)} — {exc}"
    if (not isinstance(payload, dict) or not isinstance(payload.get("frozen"), list)
            or any(not isinstance(name, str) or not name for name in payload["frozen"])):
        return set(), f"동결 목록 형식 오류: {NAMING_BASELINE.relative_to(PROJECT_ROOT)} — frozen 문자열 목록 필요"
    return set(payload["frozen"]), None


def scan_directory_naming() -> list[str]:
    """§7.5 를 벗어난 디렉토리를 **전 깊이**로 모은다(동결 대조 전)."""
    names, prefixes, case_roots = _declared_naming_exemptions()
    found: list[str] = []
    for area in NAMING_AREAS:
        area_path = PROJECT_ROOT / area
        if not area_path.exists():
            continue
        for dirpath, _dirnames, filenames in walk_project(area_path):
            if dirpath == area_path:
                continue
            name = dirpath.name
            rel = dirpath.relative_to(PROJECT_ROOT).as_posix()
            # kebab-case 또는 단일 낱말 — §7.5 일반 규칙
            if "-" in name or "_" not in name:
                continue
            # Python 모듈 자리 — §7.5 「`__init__.py` 또는 import 의존」.
            # `.py` 를 들고 있는 자리가 곧 import 경로가 닿는 자리다(실측:
            # `answer_pipeline` 은 `__init__.py` 가 없고 모듈 18벌을 들고 있다).
            if any(f.endswith(".py") for f in filenames):
                continue
            if name in names or name.startswith(prefixes):
                continue
            if any(rel.startswith(root + "/") for root in case_roots):
                continue
            found.append(rel)
    return sorted(found)


def check_directory_naming() -> list[str]:
    """디렉토리 명명 일관성 — §7.5 kebab-case + 선언된 예외 + 동결 목록."""
    issues: list[str] = []
    frozen, baseline_error = _load_naming_baseline()
    if baseline_error:
        issues.append(baseline_error)
    for rel in scan_directory_naming():
        if rel in frozen:
            continue
        issues.append(f"snake_case 디렉토리 (kebab-case 권장): {rel}")
    return issues


def check_spec_naming_consistency() -> list[str]:
    """같은 Phase의 design-spec 파일명을 현재 디렉터리가 있는 WG끼리 비교한다.

    design-spec 디렉터리 자체가 없는 WG는 파일 누락 판정에서 제외한다.
    제외한 WG/Phase는 별도로 출력하여 대조하지 않은 범위를 확인할 수 있게 한다.
    """
    issues = []
    skipped: list[str] = []
    wgs = list(axis.wgs_in(COVERED_TSGS))
    phases = range(1, 12)
    seats = len(wgs) * len(phases)
    for phase in phases:
        names_per_wg: dict[str, set[str]] = {}
        for wg in wgs:
            spec_dir = axis.tree_path("docs", wg=wg, phase=phase) / "design-spec"
            if not spec_dir.exists():
                skipped.append(f"phase-{phase}/{wg}")
                continue
            names_per_wg[wg] = {p.name for p in spec_dir.glob("*.md")}
        if not names_per_wg:
            continue
        all_names = set()
        for s in names_per_wg.values():
            all_names |= s
        # 모든 WG가 같은 spec 명명 가져야 함
        for wg, names in names_per_wg.items():
            missing = all_names - names
            if missing:
                issues.append(f"phase-{phase}/{wg} spec 누락: {missing}")
    print(f"   대조 자리 {seats - len(skipped)}/{seats} "
          f"· 자리 부재로 빠짐 {len(skipped)}"
          + (f" — 대조군에서 빠질 뿐 누락으로 세지 않는다: {skipped}" if skipped else ""))
    return issues


def check_broken_links(target_dirs: list[str]) -> list[str]:
    """markdown 깨진 link."""
    issues = []
    link_re = re.compile(r"\[([^\]]+)\]\(([^)]+\.md(?:#[^)]*)?)\)")
    for target_dir in target_dirs:
        target_path = PROJECT_ROOT / target_dir
        if not target_path.exists():
            continue
        for dirpath, dirnames, filenames in walk_project(target_path):
            for f in filenames:
                if not f.endswith(".md"):
                    continue
                md = dirpath / f
                content = md.read_text(encoding="utf-8")
                for m in link_re.finditer(content):
                    # 파일명에 괄호가 든 대상은 %28/%29로 percent-encode되므로 decode 후 존재 검사
                    link = urllib.parse.unquote(m.group(2).split("#")[0])
                    if link.startswith("http"):
                        continue
                    target = (md.parent / link).resolve()
                    if not target.is_file():
                        issues.append(f"깨진 link: {md.relative_to(PROJECT_ROOT)} -> {link}")
    return issues


def check_functional_axis() -> list[str]:
    """docs의 최상위 기능 축·경로별 종류 디렉토리·평면 문서를 선언과 대조한다.

    최상위 디렉토리는 FUNCTIONAL_AXES와 TREE_LAYOUT의 고정 접두를 기준으로 검사한다.
    KINDS_BY_PATH에 선언된 각 경로의 하위 종류를 대조하고, 종류 없이 놓인 문서는
    FLAT_EXEMPT_BY_PATH에 등록된 예외인지 확인한다. 경로 선언이 검사 깊이를 정한다.
    """
    issues = []
    docs_root = PROJECT_ROOT / "docs"
    if not docs_root.exists():
        return issues

    # TREE_LAYOUT의 첫 세그먼트가 =로 시작하면 docs 아래 고정 접두 이름으로 사용한다.
    _base, _segments = axis.TREE_LAYOUT["docs"]
    gateway = {_segments[0][1:]} if _segments and _segments[0].startswith("=") else set()

    # docs 최상위에는 기능 축과 고정 접두만 허용한다. TSG 디렉토리는 접두 아래에 둔다.
    declared = set(axis.FUNCTIONAL_AXES) | gateway
    actual = {d.name for d in docs_root.iterdir()
              if d.is_dir() and d.name not in EXCLUDED_DIR_NAMES}
    for name in sorted(actual - declared):
        issues.append(f"(a) 선언에 없는 docs 최상위: docs/{name} "
                      f"— axis.FUNCTIONAL_AXES 에 판별 질문과 함께 선언하거나 옮길 것")
    for name in sorted(declared - actual - gateway):
        issues.append(f"(a) 선언에만 있고 실물이 없는 축: docs/{name}")

    for decl in sorted(axis.KINDS_BY_PATH):
        decl_path = docs_root / decl
        if not decl_path.exists():
            continue
        kinds = set(axis.KINDS_BY_PATH[decl])
        exempt = set(axis.FLAT_EXEMPT_BY_PATH.get(decl, ())) | {"README.md"}
        for child in sorted(decl_path.iterdir(), key=lambda c: c.name):
            if child.name in EXCLUDED_DIR_NAMES:
                continue
            if child.is_dir() and child.name not in kinds:
                issues.append(f"(b) 선언되지 않은 종류: docs/{decl}/{child.name} "
                              f"— axis.KINDS_BY_PATH[{decl!r}] 에 넣거나 기존 종류로 옮길 것")
            elif child.is_file() and child.suffix == ".md" and child.name not in exempt:
                issues.append(f"(c) 뿌리 평면 문서: docs/{decl}/{child.name} "
                              f"— 종류 디렉토리로 내리거나 "
                              f"axis.FLAT_EXEMPT_BY_PATH[{decl!r}] 에 사유와 함께 선언할 것")

    # 종류 경로 선언에 대응하는 실제 디렉터리가 없는 경우도 (a)로 보고한다.
    for decl in sorted(axis.KINDS_BY_PATH):
        if "/" in decl and not (docs_root / decl).exists():
            issues.append(f"(a) 선언에만 있고 실물이 없는 종류: docs/{decl}")
    return issues


#: 검사 8이 Git 추적 밖에서 허용하는 로컬 항목과 그 사유다.
#: 무시 패턴에 일치하는 파일도 잘못된 출력 위치에 생길 수 있으므로 .gitignore와
#: 별도로 검사한다. 이 항목을 추적하기 시작하면 로컬 전용 선언을 정리해야 한다.
ROOT_LOCAL_ENTRIES = {
    ".git": "저장소 자체",
    ".env": "로컬 자격 증명(.env.example 이 추적되는 짝)",
    ".venv": "uv 가 만드는 가상환경",
    ".vscode": "편집기 로컬 설정",
    "data": "수집 원본 자료(용량 때문에 추적 밖)",
    "logs": "실행 산출물과 중간 기록물(record_keeping_standard §2)",
    "vectordb": "파서 출력과 벡터 적재 입력(용량 때문에 추적 밖)",
}

#: 개발 저장소는 로컬 지침으로, 배포 저장소는 추적되는 공통 실행 규칙으로 사용한다.
#: 두 경우 모두 허용하지만 다른 이름의 임시 지침 파일까지 예외로 확장하지 않는다.
ROOT_INSTRUCTION_ENTRIES = {"AGENTS.md": "개발 로컬 또는 배포 추적 에이전트 실행 지침"}

# 실행 환경이 권한 경계로 제공하는 빈 읽기 전용 자리다. 실제 로컬 설정이나
# 쓰기 가능한 임시 디렉터리는 이 예외에 포함하지 않는다.
ROOT_RUNTIME_PLACEHOLDERS = {".agents", ".codex", ".aws"}


def is_empty_runtime_placeholder(entry: Path) -> bool:
    """실행 환경의 빈 읽기 전용 루트 자리만 구분한다."""
    return (entry.parent == PROJECT_ROOT and entry.name in ROOT_RUNTIME_PLACEHOLDERS
            and not entry.is_symlink() and entry.is_dir()
            and not (entry.stat().st_mode & 0o222)
            and next(entry.iterdir(), None) is None)


def check_repo_root_entries() -> list[str]:
    """8. 저장소 루트의 항목을 Git 추적 목록과 명시된 로컬 예외에 대조한다.

    잘못된 상대 출력 경로로 생긴 임시 파일도 검사한다. AGENTS.md는 개발의 로컬
    지침과 배포의 추적 지침을 모두 허용하며, .env 등 로컬 전용 항목의 추적은
    여전히 오래된 예외 선언으로 보고한다.
    """
    out = subprocess.run(["git", "-C", str(PROJECT_ROOT), "ls-files", "-z"],
                         capture_output=True, check=True).stdout
    tracked = {p.split(b"/", 1)[0].decode("utf-8", "surrogateescape")
               for p in out.split(b"\0") if p}
    issues = []
    for entry in sorted(PROJECT_ROOT.iterdir(), key=lambda p: p.name):
        if (entry.name in tracked or entry.name in ROOT_LOCAL_ENTRIES
                or entry.name in ROOT_INSTRUCTION_ENTRIES):
            continue
        if is_empty_runtime_placeholder(entry):
            continue
        kind = "디렉토리" if entry.is_dir() else f"파일 {entry.stat().st_size}B"
        issues.append(f"선언 밖 뿌리 항목: {entry.name!r} ({kind}) "
                      f"— 만든 스크립트의 출력 경로를 고치고 기록 폴더로 옮기거나 지울 것. "
                      f"정말 뿌리에 둘 것이면 ROOT_LOCAL_ENTRIES 에 사유와 함께 선언")
    for name in sorted(set(ROOT_LOCAL_ENTRIES) & tracked):
        issues.append(f"선언이 낡음: {name!r} 은 이제 추적되므로 ROOT_LOCAL_ENTRIES 에서 뺄 것")
    return issues


def freeze_directory_naming() -> int:
    """명시적인 --freeze 요청에 따라 현재 명명 예외의 경로 목록을 저장한다.

    경로를 저장하므로 총건수가 같아도 신규 위반이 추가되면 일반 검사에서 구분한다.
    일반 검사는 이 함수를 호출하지 않는다.
    """
    residue = scan_directory_naming()
    NAMING_BASELINE.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(NAMING_BASELINE, {
            "gate": "check_directory_policy.check_directory_naming",
            "note": ("`naming_conventions.md` §7.5 를 벗어나 있으나 개명하지 않는 자리. "
                     "선언된 예외는 술어가 이미 걸러내므로 여기 오지 않는다 — 여기 있는 것은 "
                     "「규약 밖이지만 고치지 않기로 한 자리」다. 신규는 동결되지 않으므로 위반으로 뜬다."),
            "frozen": residue,
        })
    print(f"동결: {len(residue)}건 → {NAMING_BASELINE.relative_to(PROJECT_ROOT)}")
    for rel in residue:
        print(f"  - {rel}")
    return 0


def _main() -> int:
    parser = argparse.ArgumentParser(description="디렉토리 정리 정책 자동 검증")
    parser.add_argument("--strict", action="store_true", help="위반 발견 시 exit 1")
    parser.add_argument("--verbose", action="store_true", help="모든 검사 결과 출력")
    parser.add_argument("--root-only", action="store_true",
                        help="검사 8 만 돈다 (도구 호출 직후 훅처럼 빨라야 하는 자리용)")
    parser.add_argument("--freeze", action="store_true",
                        help="검사 4 의 현재 잔여를 동결 목록에 적는다 (손으로만 부른다)")
    args = parser.parse_args()

    if args.freeze:
        return freeze_directory_naming()

    if args.root_only:
        issues = check_repo_root_entries()
        for issue in issues:
            print(f"🔴 {issue}")
        return 1 if issues else 0

    versioned = check_versioned_files()
    paths = {issue.removeprefix("다버전 파일: ") for issue in versioned}
    preserved, preservation_errors = verify_frozen_sources(PROJECT_ROOT, additional_paths=paths)
    filename_roles = {}
    for classify in (completed_command_filename_roles, archived_original_filename_roles,
                     case_record_filename_roles, python_reader_filename_roles, retained_event_filename_roles,
                     retained_producer_filename_roles, reconstructed_coordinate_filename_roles):
        filename_roles.update(classify(PROJECT_ROOT, paths - preserved - filename_roles.keys()))
    filename_roles.update(current_producer_output_filename_roles(
        PROJECT_ROOT, paths - preserved - filename_roles.keys(), preserved))
    filename_roles.update(fixed_python_input_filename_roles(
        PROJECT_ROOT, paths - preserved - filename_roles.keys(), preserved))
    filename_roles.update(completed_verifier_input_filename_roles(
        PROJECT_ROOT, paths - preserved - filename_roles.keys(), preserved))
    # Optional history is evidence sought on demand, not a new preservation
    # obligation. The mandatory verifier above always checks its full contract.
    historical, recorded_roles, historical_errors = historical_artifact_bindings(
        PROJECT_ROOT, paths - preserved - filename_roles.keys(), verified_producers=preserved)
    byte_verified = len(preserved | historical.keys())
    preserved |= historical.keys() | recorded_roles.keys() | filename_roles.keys()
    preservation_errors += historical_errors
    preserved_versions = [issue for issue in versioned if issue.removeprefix("다버전 파일: ") in preserved]
    results = {
        "1. archive 디렉토리 신설": check_archive_directories(),
        "2. 빈 디렉토리": check_empty_directories(),
        "3. 다버전 파일": [issue for issue in versioned if issue not in preserved_versions],
        "4. 디렉토리 명명": check_directory_naming(),
        "5. spec 명명 WG 일관성": check_spec_naming_consistency(),
        "6. 깨진 link (docs)": check_broken_links(["docs"]),
        "7. 기능 축 선언 대조": check_functional_axis(),
        "8. 저장소 뿌리 멤버십": check_repo_root_entries(),
        "9. 기존 연구 보존 원장 무결성": preservation_errors,
    }

    total = sum(len(v) for v in results.values())
    print("=" * 80)
    print("디렉토리 정리 정책 검증 결과")
    print("=" * 80)
    print(f"기존 보존 원장 경로·바이트 검증: {byte_verified}개 · 보존 판본명 {len(preserved_versions)}개")
    print(f"역사 산출물: 바이트 결속 {len(historical)}개 · 기록·생산 계약 역할 {len(recorded_roles.keys() - historical.keys())}개 (바이트 검증·실행 완료와 구분)")
    print(f"원래 파일명 역할: {len(filename_roles)}개 (현재 소비·원본 좌표; 연구 권한·성공 인증과 구분)")
    for name, issues in results.items():
        status = "✅" if not issues else f"🔴 {len(issues)}건"
        print(f"\n{status} {name}")
        if issues and (args.verbose or len(issues) <= 5):
            for issue in (issues if args.verbose else issues[:10]):
                print(f"  - {issue}")
            if not args.verbose and len(issues) > 10:
                print(f"  ... +{len(issues) - 10}건")
        elif issues:
            print(f"  (--verbose 로 상세 확인)")

    print("\n" + "=" * 80)
    print(f"총 위반: {total}건")
    print("=" * 80)

    if args.strict and total > 0:
        return 1
    return 0


def main() -> int:
    try:
        return _main()
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"🔴 디렉토리 정책 검사 입력·저장 오류: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
