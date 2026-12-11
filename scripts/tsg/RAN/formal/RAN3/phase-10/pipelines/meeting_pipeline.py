#!/usr/bin/env python3
"""
Phase-10 Meeting Pipeline. Spec §3.0~§3.4 구현.

시나리오 A: 전체 실행 (Task 1→2→3→4)
시나리오 B: 특정 Task만 재실행
시나리오 C: 자동 감지 후 전체 실행

Usage:
    # 시나리오 A: 신규 미팅 전체 처리
    python -m pipelines.meeting_pipeline RAN3#130

    # 시나리오 B: 특정 Task만 재실행
    python -m pipelines.meeting_pipeline RAN3#130 --task 3

    # 시나리오 C: 자동 감지
    python -m pipelines.meeting_pipeline --auto

    # 검증 모드: 하위 처리·상태 저장 없이 설정·벡터 차원 확인
    python -m pipelines.meeting_pipeline RAN3#130 --dry-run
"""

import argparse
from contextlib import closing, contextmanager
import hashlib
import importlib.util
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Phase-10 모듈 경로
PHASE10_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PHASE10_DIR))

from core import minutes_recognizer  # noqa: E402
from core.config_loader import (  # noqa: E402
    PipelineConfig,
    StateManager,
    canonicalize_meeting_id,
    extract_meeting_number,
    load_config,
    load_state,
    state_path_for_config,
    meeting_id_to_ftp_folder,
    normalize_meeting_id,
    parsed_meeting_dir_names,
    write_json_atomic,
)
from core.change_detector import ChangeDetector  # noqa: E402
from common.operation_targets import explicit_meeting_folder, phase10_target_errors  # noqa: E402
from common.company_scope import recorded_company_min_tdocs  # noqa: E402
from common.phase1_identity import tdoc_ids as phase1_tdoc_ids  # noqa: E402
from common.atomic_io import copy_file_atomic  # noqa: E402
from validation.pre_check import check_embedding_space, run_pre_check  # noqa: E402
from validation.post_validate import PostValidator  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[7]
# LOG_BASE는 _init_log_base()에서 config 기반으로 설정
LOG_BASE: Path = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-10"  # 기본값 (config 로드 전)
HISTORY_PATH: Path = LOG_BASE / "update_history.json"


def _init_log_base(config, *, create: bool = True) -> None:
    """config.logs_dir 기반으로 LOG_BASE/HISTORY_PATH 설정."""
    global LOG_BASE, HISTORY_PATH
    LOG_BASE = config.logs_dir
    if create:
        LOG_BASE.mkdir(parents=True, exist_ok=True)
    HISTORY_PATH = LOG_BASE / "update_history.json"

from common.update_runtime import (  # noqa: E402
    update_execution_lock, UpdateInProgress, validate_auto_arguments,
)

logger = logging.getLogger(__name__)

# 미발행 보류는 종료 코드 3으로 구분해 수집 실패와 별도로 기록한다.
EXIT_NOT_READY = 3
_NOT_READY_MARKER = "[NOT_READY]"


class _NotReady:
    """공식 회의록이 아직 발행되지 않아 수집을 보류한 상태."""

    def __init__(self, reason: str) -> None:
        self.reason = reason


def _not_ready_reason(stdout: str) -> str:
    """하위 스크립트가 남긴 대기 사유를 읽는다. 없으면 빈 문자열."""
    for line in (stdout or "").splitlines():
        if line.startswith(_NOT_READY_MARKER):
            return line[len(_NOT_READY_MARKER):].strip()
    return ""


# === §4.2 실행 로그·이력 유틸 ===

def _make_run_dir(meeting_id: str) -> Path:
    """LOG_BASE 아래에 날짜와 회의 ID로 실행 디렉토리를 생성한다.

    config를 읽기 전에는 RAN3의 기본 로그 경로를 사용한다.
    """
    date_str = datetime.now().strftime("%Y%m%d")
    safe_id = meeting_id.replace("#", "_")
    run_dir = LOG_BASE / f"{date_str}_{safe_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def _setup_file_logging(run_dir: Path) -> logging.FileHandler:
    """Spec §4.2: pipeline.log 파일 핸들러 추가.

    파일에는 DEBUG 레벨 이상 기록 (subprocess stdout/stderr 전체 포함).
    콘솔은 INFO 레벨 유지 (마지막 10줄만 출력).
    """
    log_path = run_dir / "pipeline.log"
    handler = logging.FileHandler(log_path, encoding="utf-8")
    root = logging.getLogger()
    previous_level = root.level
    try:
        handler.setLevel(logging.DEBUG)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        root.addHandler(handler)
        # 콘솔 핸들러는 INFO를 유지하고 파일은 DEBUG 메시지도 받는다.
        root.setLevel(logging.DEBUG)
        logger.info("로그 저장 경로: %s", log_path)
        return handler
    except BaseException:
        root.removeHandler(handler)
        try:
            handler.close()
        finally:
            root.setLevel(previous_level)
        raise


@contextmanager
def _file_logging_scope(run_dir: Path | None):
    """회의 로그 핸들러와 로그 수준을 정상·오류·중단 경로에서 정리한다."""
    root = logging.getLogger()
    previous_level = root.level
    handler = None
    try:
        if run_dir is not None:
            handler = _setup_file_logging(run_dir)
        yield
    finally:
        try:
            if handler is not None:
                root.removeHandler(handler)
                handler.close()
        finally:
            root.setLevel(previous_level)


def _save_validation_report(run_dir: Path, report, task_results: dict,
                           filename: str = "validation_report.json") -> None:
    """Spec §4.2: validation_report.json 저장."""
    cq_results = []
    for r in report.results:
        cq_results.append({
            "cq_id": r.cq_id,
            "description": r.description,
            "passed": r.passed,
            "detail": r.detail,
            "value": r.value,
        })

    data = {
        "meeting_id": report.meeting_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cq_summary": f"{report.pass_count}/{len(report.results)} PASS",
        "cq_results": cq_results,
        "metrics": task_results,
    }

    path = run_dir / filename
    # validate-only는 같은 이름으로 재검증한다. 저장 실패 시 이전 보고서를 유지한다.
    write_json_atomic(path, data)
    logger.info("검증 리포트 저장: %s", path)


def _append_history(meeting_id: str, duration_seconds: int, scenario: str,
                    tasks_run: list[int], status: str, cq_result: str,
                    metrics: dict) -> None:
    """Spec §4.2: update_history.json 누적 append."""
    date_str = datetime.now().strftime("%Y%m%d")
    safe_id = meeting_id.replace("#", "_")

    record = {
        "run_id": f"{date_str}_{safe_id}",
        "pipeline": "meeting",
        "target": meeting_id,
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": duration_seconds,
        "scenario": scenario,
        "tasks_run": tasks_run,
        "status": status,
        "cq_result": cq_result,
        "metrics": metrics,
    }

    # 기존 이력 로드 + append
    HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    history = []
    if HISTORY_PATH.exists():
        with open(HISTORY_PATH, encoding="utf-8") as f:
            history = json.load(f)

    history.append(record)

    write_json_atomic(HISTORY_PATH, history)
    logger.info("업데이트 이력 기록: %s (run_id=%s)", HISTORY_PATH.name, record["run_id"])



_P1_EXTRACT = None


def _phase1_meeting_id(filename: str) -> str | None:
    """Phase-1의 extract_meeting_from_filename으로 파일명에서 회의 ID를 읽는다.
    파일명 해석 규칙을 이 모듈에서 별도로 정의하지 않는다."""
    global _P1_EXTRACT
    if _P1_EXTRACT is None:
        import importlib.util
        src = Path(__file__).resolve().parents[2] / "phase-1" / "jsonld" / "meeting_id.py"
        spec = importlib.util.spec_from_file_location("_p1_meeting_id", src)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _P1_EXTRACT = mod.extract_meeting_from_filename
    return _P1_EXTRACT(filename)


def _reads_as(filename: str, meeting_id: str, wg: str) -> bool:
    """파일명에서 읽은 Phase-1 회의 ID가 대상 회의와 같은지 반환한다."""
    read = _phase1_meeting_id(filename)
    if not read:
        return False
    return canonicalize_meeting_id(read, wg=wg) == canonicalize_meeting_id(meeting_id, wg=wg)


_P1_IDS_CACHE: dict[tuple[str, str, str | None], frozenset[str]] = {}


def _phase1_module():
    """Phase-1의 03_tdoc_instances 모듈을 새로 불러온다.
    process_file의 전역 중복 제거 상태가 다음 검사에 영향을 주지 않도록
    검사마다 모듈을 새로 생성하고 WG별 모듈 이름을 사용한다."""
    import importlib.util
    src = (Path(__file__).resolve().parents[2]
           / "phase-1" / "jsonld" / "03_tdoc_instances.py")
    # WG마다 다른 Phase-1 구현을 구분하도록 모듈 이름에 WG를 포함한다.
    # 같은 이름을 재사용하면 이전 WG 모듈이 선택되어 문서 ID를 찾지 못할 수 있다.
    spec = importlib.util.spec_from_file_location(
        f"_p1_tdoc_instances_{src.parents[2].name}", src)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _phase1_input_suffixes() -> tuple[str, ...]:
    """Phase-1 소스의 f.suffix.lower() in (...) 조건에서 허용 확장자를 읽는다.
    AST에서 문자열 목록을 추출하며 해당 조건을 찾지 못하면 RuntimeError를 낸다.
    확장자 목록을 따로 복사하면 .xlsm 입력을 누락하거나 지원하지 않는 .xls를
    기존 입력으로 판단할 수 있어 실제 읽기 조건을 사용한다."""
    import ast
    src = (Path(__file__).resolve().parents[2]
           / "phase-1" / "jsonld" / "03_tdoc_instances.py")
    tree = ast.parse(src.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare) or len(node.ops) != 1:
            continue
        if not isinstance(node.ops[0], ast.In):
            continue
        left = node.left
        if not (isinstance(left, ast.Call)
                and isinstance(left.func, ast.Attribute)
                and left.func.attr == "lower"
                and isinstance(left.func.value, ast.Attribute)
                and left.func.value.attr == "suffix"):
            continue
        right = node.comparators[0]
        if isinstance(right, (ast.Tuple, ast.List, ast.Set)):
            values = [e.value for e in right.elts
                      if isinstance(e, ast.Constant) and isinstance(e.value, str)]
            if values:
                return tuple(values)
    raise RuntimeError(
        f"phase-1 입력 확장자 식을 {src} 에서 찾지 못했습니다. "
        "허용 확장자는 Phase-1의 실제 조건에서 읽어야 하므로 기본값 없이 중단합니다.")


def _phase1_tdoc_ids(path: Path, as_name: str | None = None) -> frozenset[str]:
    """공통 신원 probe로 대상 파일명의 문서 ID 집합을 읽고 캐시한다.
    as_name은 입력 승격 후 사용할 실제 파일명이다. 캐시 키는 경로·대체 이름·MD5이며,
    읽기 실패는 로그에 남기고 빈 frozenset을 반환한다.
    """
    key = (str(path), as_name or path.name, _file_digest(path))
    if key in _P1_IDS_CACHE:
        return _P1_IDS_CACHE[key]
    ids: frozenset[str] = frozenset()
    try:
        import contextlib
        import tempfile
        mod = _phase1_module()
        with contextlib.ExitStack() as stack:
            target = path
            if as_name and as_name != path.name:
                tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
                target = tmp / as_name
                shutil.copy2(path, target)
            ids = phase1_tdoc_ids(mod, target)
    except Exception as exc:  # 읽을 수 없는 파일은 0건으로 다룬다 (기록은 남긴다)
        logger.debug("  phase-1 이 %s 를 읽지 못했습니다: %s", path.name, exc)
    _P1_IDS_CACHE[key] = ids
    return ids


def _phase1_tdoc_yield(path: Path, as_name: str | None = None) -> int:
    """이 파일을 `as_name` 이라는 이름으로 놓았을 때 phase-1 이 얻는 TDoc 수."""
    return len(_phase1_tdoc_ids(path, as_name))


def _tdoc_list_files(tdoc_dir: Path, meeting_id: str, wg: str) -> list[Path]:
    """기존 파일 중 Phase-1 파일명 규칙상 이 회의에 해당하는 목록을 반환한다.
    예: TDoc_List_TSGR1_100.xlsx, TDoc_List_Meeting_RAN2#101.xlsx,
    3GPPRAN3#123-bis_TDoc_List_Meeting_v2024-04-23.xlsx,
    R4-2105177 TDoc_List_Meeting_RAN4#98-bis-e ....xlsx.
    디렉토리의 실제 파일명과 Phase-1이 허용하는 확장자를 검사한다."""
    if not tdoc_dir.is_dir():
        return []
    suffixes = _phase1_input_suffixes()
    return [p for p in sorted(tdoc_dir.iterdir())
            if p.is_file() and p.suffix.lower() in suffixes
            and _reads_as(p.name, meeting_id, wg)]


_RANK_NOT_MINUTES = 0  # derived에서 확인했으나 회의록으로 분류되지 않은 문서
_RANK_UNIDENTIFIED = -1  # 검색한 후보 중 내용 해시가 같은 파일을 찾지 못한 상태
_RANK_NOT_OURS = -2  # 회의록이되 이 회의의 것이 아니다

_RANK_LABELS = {
    _RANK_NOT_OURS: "남의회의",
    _RANK_UNIDENTIFIED: "정체불명",
    _RANK_NOT_MINUTES: "회의록아님",
    minutes_recognizer.RANK_DRAFT: "초안",
    minutes_recognizer.RANK_PUBLISHED: "발행",
    minutes_recognizer.RANK_FINAL: "확정",
}


def _rank_name(rank: int | None) -> str:
    """판본 등급에 대응하는 이름을 반환한다. 미등록 등급은 숫자 문자열로 반환한다."""
    return _RANK_LABELS.get(rank, str(rank))


def _file_digest(path: Path, *, algorithm: str = "md5") -> str | None:
    """파일 해시를 반환한다. 회의록 비교의 기본값은 MD5이며 읽기 실패 시 None이다."""
    try:
        h = hashlib.new(algorithm)
        with path.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
    except OSError:
        return None
    return h.hexdigest()

def _final_report_files(report_dir: Path, folder_name: str, wg: str,
                        fold: bool = False) -> list[Path]:
    """기존 Final Report 파일명에서 회의 ID를 읽어 대상 회의와 비교한다.
    Final_Report_RAN3-121-bis, Final_Report_RAN3-101Bis,
    Final_Report_RAN2-109_e처럼 다른 표기도 Phase-1 파일명 규칙으로 읽는다.
    fold=True이면 개최 형식 표시를 제거한 normalize_meeting_id 결과를 비교한다.
    이 옵션은 기존 파일 검색에만 쓰며 새 파일명을 생성하지 않는다."""
    if not report_dir.is_dir():
        return []
    def read(name: str) -> str | None:
        return (normalize_meeting_id(name, wg=wg) if fold
                else _phase1_meeting_id(name))

    target = read(folder_name)
    if not target:
        return []
    prefix = f"TSGR{wg[-1]}_"
    found = []
    for path in sorted(report_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() not in (".docx", ".docm"):
            continue
        match = re.match(rf"^Final_Report_{wg}-(.+)$", path.stem)
        if match and read(f"{prefix}{match.group(1)}") == target:
            found.append(path)
    return found


def _echo_folded(lines: list[str], tag: str, log) -> None:
    """하위 프로세스의 서로 다른 출력 줄을 각각 한 번 로그에 기록한다.
    동일한 줄의 반복 횟수를 합산해 마지막 요약에 기록한다."""
    seen: dict[str, int] = {}
    for line in lines:
        n = seen.get(line, 0)
        seen[line] = n + 1
        if n == 0:
            log("    [%s] %s", tag, line)
    folded = sum(c - 1 for c in seen.values())
    if folded:
        log('    [%s] 중복 출력 %d줄 생략, 서로 다른 %d줄 기록',
            tag, folded, len(seen))


def _load_transform():
    """03_transform_meeting 모듈에서 실제 변환 대상 확장자와 변환 함수를 읽는다.
    확장자 규칙을 따로 복사해 변환 대상 판정과 실제 변환이 달라지는 일을 줄인다."""
    path = PHASE10_DIR / "data-collection" / "03_transform_meeting.py"
    spec = importlib.util.spec_from_file_location("_phase10_transform", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MeetingPipeline:
    """단일 회의에 대한 Task 1~4 파이프라인 (Spec §3.0).

    Task 1: 원시 데이터 수집·파싱 (§3.1)
    Task 2: TDoc 메타데이터 KG 반영 (§3.2)
    Task 3: 결의사항 KG 반영 (§3.3)
    Task 4: TDoc 벡터 검색 반영 (§3.4)
    """

    def __init__(self, config: PipelineConfig, state: StateManager,
                 meeting_id: str, dry_run: bool = False,
                 ftp_folder: str | None = None):
        self._config = config
        self._state = state
        self._meeting_id = meeting_id
        # 폴더명은 ID 에서 되돌려지지 않는다(하이픈 bis · RAN5 개최지 접미사).
        # 감지기가 실제로 본 이름이 있으면 그것을 쓰고, 없으면 이미 받아 둔
        # source 디렉토리에서 같은 ID 로 정규화되는 이름을 찾는다.
        if getattr(config, "source_manifest", None) is not None:
            from collection_sources import load_meeting_sources
            selected = json.loads(config.source_manifest.read_text(encoding="utf-8"))
            selected_folder = selected.get("meeting", "")
            if normalize_meeting_id(selected_folder, wg=config.wg) != meeting_id:
                raise ValueError("selected source manifest belongs to another meeting")
            load_meeting_sources(config.source_manifest, wg=config.wg,
                                 meeting=selected_folder, base_url=config.ftp_base_url)
            if ftp_folder is not None and ftp_folder != selected_folder:
                raise ValueError("discovered and selected source meeting folders differ")
            ftp_folder = selected_folder
        self._ftp_folder = ftp_folder or meeting_id_to_ftp_folder(
            meeting_id, base_dir=config.source_dir)
        self._meeting_num = str(extract_meeting_number(meeting_id))
        self._dry_run = dry_run
        self._deferred: tuple[int, str] | None = None  # (task, 대기 사유)

        # bis 접미사 추출 (RAN3#131bis → "bis", RAN3#131 → "")
        self._bis_suffix = meeting_id.split("#")[1][len(self._meeting_num):]

    # === 경로 상수 ===

    @property
    def _source_dir(self) -> Path:
        return self._config.source_dir / self._ftp_folder

    @property
    def _derived_dir(self) -> Path:
        return self._config.derived_dir / self._ftp_folder

    # 변환 모듈의 입력·출력 확장자 설정을 사용한다.
    _TRANSFORM = _load_transform()
    _CONVERT_TARGETS = dict(_TRANSFORM.CONVERT_TARGETS)

    def _unconverted_documents(self) -> list[Path]:
        """실제 변환기가 고르는 목표 이름의 유효한 산출물이 없는 입력을 찾는다."""
        if not self._derived_dir.exists():
            return []
        pending: list[Path] = []
        validity: dict[Path, bool] = {}
        for dirpath, _, names in os.walk(self._derived_dir):
            siblings: dict[str, str] = {}
            for name in names:
                siblings.setdefault(name.lower(), name)
            for name in names:
                source = Path(dirpath) / name
                ext = source.suffix.lower()
                suffix = self._CONVERT_TARGETS.get(ext)
                if ext == ".docx":
                    target = (self._TRANSFORM.conversion_target(source)
                              if self._TRANSFORM.legacy_content_docx(source)
                              else source)
                elif ext == ".pptx":
                    target = source
                elif ext == ".docm":
                    target = self._TRANSFORM.docm_target(source)
                elif suffix == ".docx":
                    target = self._TRANSFORM.conversion_target(source)
                elif suffix:
                    target = source.with_suffix(suffix)
                    target = source.parent / siblings.get(target.name.lower(), target.name)
                else:
                    continue
                if target not in validity:
                    validate = (self._TRANSFORM.valid_pptx if target.suffix.lower() == ".pptx"
                                else self._TRANSFORM.valid_docx)
                    validity[target] = validate(target)
                if not validity[target]:
                    pending.append(source)
        return pending

    @property
    def _ontology_input_dir(self) -> Path:
        return PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "meetings" / self._config.wg

    # === 공통 유틸 ===

    # §4.2 메트릭 마커 — subprocess stdout에서 파싱
    _METRICS_MARKER = "##METRICS##"

    def _run_script(self, script_path: Path, args: list[str] | None = None,
                    description: str = "") -> dict | _NotReady | None:
        """하위 스크립트를 실행하고 메트릭을 반환한다.
        dry-run은 실행 없이 빈 dict를 반환한다. 종료 코드 3은 _NotReady,
        그 외 오류는 None을 반환한다. 성공 출력의 메트릭 JSON을 수집한다."""
        cmd = [sys.executable, str(script_path)] + (args or [])
        logger.info("  실행: %s %s", script_path.name, " ".join(args or []))

        if self._dry_run:
            logger.info("  [DRY RUN] 건너뜀: %s", description or script_path.name)
            return {}

        result = subprocess.run(
            cmd,
            cwd=str(script_path.parent),
            capture_output=True,
            text=True,
        )

        if result.returncode == EXIT_NOT_READY:
            if result.stdout:
                _echo_folded(result.stdout.strip().split("\n"), "stdout", logger.debug)
            if result.stderr:
                _echo_folded(result.stderr.strip().split("\n"), "stderr", logger.debug)
            reason = _not_ready_reason(result.stdout) or "공식 회의록 미발행"
            logger.info("  [대기] %s — %s", description or script_path.name, reason)
            return _NotReady(reason)

        if result.returncode != 0:
            logger.error("  [FAIL] %s (exit=%d)", description or script_path.name,
                         result.returncode)
            if result.stdout:
                _echo_folded(result.stdout.strip().split("\n"), "stdout", logger.error)
            if result.stderr:
                _echo_folded(result.stderr.strip().split("\n"), "stderr", logger.error)
            return None

        # §4.2: subprocess stdout/stderr 전체를 로그에 기록
        # 콘솔에는 마지막 10줄만 출력하되, FileHandler가 있으면 전체가 pipeline.log에 기록됨
        metrics: dict = {}
        if result.stdout:
            all_lines = result.stdout.strip().split("\n")
            body: list[str] = []
            for line in all_lines:
                if line.startswith(self._METRICS_MARKER):
                    try:
                        metrics = json.loads(line[len(self._METRICS_MARKER):])
                    except json.JSONDecodeError:
                        logger.warning("  메트릭 파싱 실패: %s", line)
                else:
                    body.append(line)
            # 전체 stdout을 logger.debug로 기록 (pipeline.log에 저장)
            _echo_folded(body, "stdout", logger.debug)
            # 콘솔용: 마지막 10줄만 INFO 레벨로 출력
            for line in all_lines[-10:]:
                if not line.startswith(self._METRICS_MARKER):
                    logger.info("    %s", line)
        if result.stderr:
            _echo_folded(result.stderr.strip().split("\n"), "stderr", logger.debug)
        return metrics

    # === Task 1: 원시 데이터 수집·파싱 (Spec §3.1) ===

    def _task_1_collect(self, *, tdoc_only: bool = False) -> dict | None:
        """Task 1: 자료 다운로드·압축 해제·변환 후 Phase-1/2 입력을 준비한다.
        성공 시 메트릭 dict, 미발행 보류 시 _NotReady, 실패 시 None을 반환한다."""
        logger.info("[Task 1] 원시 데이터 수집·파싱 — %s", self._meeting_id)

        scripts_dir = PHASE10_DIR / "data-collection"
        wg = self._config.wg
        wg_args = ["--wg", wg]

        # 1-1. 다운로드
        # 기존 디렉토리가 있어도 01_download_meeting으로 FTP 목록과 비교한다.
        # 기존 derived 파일과 선택 가능한 회의록이 있으면 --skip-report-check로
        # 공식 회의록 발행 확인만 생략한다. 다운로드의 누락 파일 비교는 계속 수행한다.
        download_args = [self._ftp_folder, *wg_args]
        if tdoc_only:
            # TDoc 전용 추가 구축은 결정 KG를 만들지 않으므로 회의록 발행을 기다리지 않는다.
            download_args.append("--skip-report-check")
        if getattr(self._config, "source_manifest", None) is not None:
            download_args += ["--source-manifest", str(self._config.source_manifest)]
        if (not tdoc_only and self._derived_dir.exists()
                and any(p.is_file() for p in self._derived_dir.rglob("*"))
                and self._find_final_report() is not None):
            download_args.append("--skip-report-check")
            logger.info(
                '  기존 derived 자료와 선택 가능한 회의록이 있어 공식 회의록 발행 확인을 생략합니다 (재실행).')

        download_result = self._run_script(
            scripts_dir / "01_download_meeting.py",
            download_args,
            "FTP 다운로드",
        )
        if isinstance(download_result, _NotReady):
            # _NotReady를 호출자에게 반환해 미발행 보류를 실패(None)와 구분한다.
            return download_result
        if download_result is None:
            return None

        # 1-2. ZIP 해제
        # 같은 이유로 디렉토리 존재로 건너뛰지 않는다. 해제 스크립트가 ZIP 하나하나
        # 결과를 보고 이미 풀린 것만 건너뛴다 (1-3 이 변환 결과로 판정하는 것과 같다).
        if self._run_script(
            scripts_dir / "02_extract_meeting.py",
            [self._ftp_folder, *wg_args],
            "ZIP 해제",
        ) is None:
            return None

        # 1-3. DOC→DOCX 변환
        # 1-2 와 같은 디렉토리에 쓰므로 디렉토리 존재로는 건너뛸 수 없다.
        # 변환 결과가 남아 있는지로 판정한다.
        transform_metrics: dict = {}
        pending = self._unconverted_documents()
        if not pending:
            logger.info("  변환 건너뜀: 미변환 문서 0건 (%s)", self._derived_dir)
        else:
            logger.info("  미변환 문서 %d건", len(pending))
            transform_metrics = self._run_script(
                scripts_dir / "03_transform_meeting.py",
                [self._ftp_folder, *wg_args],
                "DOC→DOCX 변환",
            )
            if transform_metrics is None:
                return None
            if not self._dry_run:
                # DRM·IRM은 변환기가 사유와 메트릭을 남기는 제외 항목이다.
                remaining = [
                    path for path in self._unconverted_documents()
                    if not (
                        (path.suffix.lower() in {".doc", ".docx"}
                         and self._TRANSFORM.is_drm_wrapped(path))
                        or (path.suffix.lower() == ".docx"
                            and self._TRANSFORM.ole_named_docx(path) == "irm")
                    )
                ]
                if remaining:
                    logger.error("  변환 후 유효한 산출물이 없는 문서 %d건", len(remaining))
                    return None

        # 1-4. Phase-1/2 입력 파일 준비
        prepared = (self._prepare_input_files(require_final_report=False)
                    if tdoc_only else self._prepare_input_files())
        if not prepared:
            return None

        # §4.2 메트릭: Spec §4.2 Task 1 — 수집 파일 수, 변환 성공·실패 수
        transformed_count = (
            sum(1 for _ in self._derived_dir.rglob("*") if _.is_file())
            if self._derived_dir.exists() and not self._dry_run else 0
        )

        metrics = {"transformed_files": transformed_count}
        if getattr(self._config, "source_manifest", None) is not None:
            metrics["collection_scope"] = "selected_files"
            metrics["collection"] = download_result
            metrics["source_manifest_sha256"] = _file_digest(
                self._config.source_manifest, algorithm="sha256")
        if transform_metrics:
            metrics.update(transform_metrics)

        logger.info("[Task 1] 완료")
        return metrics

    def _prepare_input_files(self, *, require_final_report: bool = True) -> bool:
        """TDoc 목록을 준비하고 전체 회의 경로에서는 회의록도 준비한다."""
        logger.info("  입력 파일 준비 중...")

        # --- TDoc_List Excel → Phase-1 입력 ---
        wg = self._config.wg
        tdoc_dir = self._ontology_input_dir / "TDoc_List"

        # 기존 파일명뿐 아니라 Phase-1에서 문서 ID를 한 건 이상 읽는지도 검사한다.
        named_lists = [
            p for p in _tdoc_list_files(tdoc_dir, self._meeting_id, wg)
            if p.name not in self._sibling_seat_names()]
        read_lists = [p for p in named_lists if _phase1_tdoc_yield(p) > 0]
        empty_lists = [p for p in named_lists if p not in read_lists]
        # 문서 ID를 읽은 목록도 실제 Docs와 비교해 회의 소속을 확인한다.
        foreign_lists = [p for p in read_lists
                         if self._list_covers_this_meeting(p) is False]
        existing_lists = [p for p in read_lists if p not in foreign_lists]
        if empty_lists:
            logger.warning(
                '  파일명은 대상 회의에 해당하지만 Phase-1에서 문서 ID를 읽지 못했습니다: %s. 기존 목록에서 제외합니다.',
                ", ".join(p.name for p in empty_lists))
        if foreign_lists:
            logger.warning(
                '  파일명은 대상 회의에 해당하지만 문서 ID 소속 검사를 통과하지 못했습니다: %s. 대상 Docs와 일치하는 ID가 없거나, 같은 정규화 ID의 다른 회의와 일치하는 ID가 더 많습니다. 기존 파일을 대상 회의 목록으로 교체합니다.',
                ", ".join(p.name for p in foreign_lists))
        # 다른 회의의 목록은 교체한다. 같은 회의의 목록도 후보에만 있는 문서 ID가
        # 있으면 교체 필요성을 검사한다. Phase-1은 대상 회의로 읽히는 모든 파일을
        # 처리하므로 잘못된 기존 목록을 남기지 않도록 각 파일을 확인한다.
        best_src = self._find_tdoc_list()
        gap = self._uncovered_by_placed(existing_lists, best_src)
        if gap and existing_lists:
            best_ids, placed_ids = gap
            union: set[str] = set()
            for ids in placed_ids.values():
                union |= ids
            logger.warning(
                '  기존 TDoc_List에 후보 목록의 문서 ID가 빠져 있습니다: %s. 후보 %s에만 있는 ID %d건(기존·후보 합집합/기존 ID의 실제 문서 수 %d/%d). 기존 파일을 교체합니다.',
                ", ".join(f"{p.name}({len(ids)})" for p, ids in placed_ids.items()),
                best_src.name, len(best_ids - union),
                self._physical_tdoc_count(best_ids | union),
                self._physical_tdoc_count(union))
        if existing_lists and not foreign_lists and not gap:
            logger.info("  TDoc_List 이미 존재: %s",
                        ", ".join(p.name for p in existing_lists))
        else:
            # 소스 탐색: Report/ 내 (final) 버전 우선, 없으면 Docs/ 버전
            tdoc_list_src = best_src
            if not tdoc_list_src:
                logger.error("  [FAIL] TDoc_List Excel을 찾을 수 없습니다.")
                return False

            # 원본 확장자를 유지해 .xlsm 내용을 .xlsx 이름으로 복사하지 않는다.
            src_suffix = tdoc_list_src.suffix.lower()
            if src_suffix not in _phase1_input_suffixes():
                src_suffix = ".xlsx"

            # 다른 회의의 목록은 기존 파일을 교체한다. 새 파일만 추가하면 Phase-1이
            # 잘못된 기존 목록까지 함께 처리할 수 있다.
            reusable = [p for p in foreign_lists if p.suffix.lower() == src_suffix]
            blocked = [p for p in foreign_lists if p.suffix.lower() != src_suffix]
            if blocked:
                logger.error(
                    '  [FAIL] 다른 회의의 기존 목록과 원본의 확장자가 다릅니다: %s (원본 %s). 내용과 확장자 불일치 및 목록 중복을 피하도록 기존 파일을 확인한 후 다시 실행하세요.',
                    ", ".join(p.name for p in blocked), src_suffix)
                return False
            tdoc_list_dest = (
                reusable[0] if reusable
                else tdoc_dir / f"TDoc_List_{self._ftp_folder}{src_suffix}")

            # 복사할 파일명이 Phase-1에서 대상 회의로 읽히는지 먼저 검사한다.
            # 과거 RAN3·RAN5 추출기는 여기서 사용한 FTP 폴더명 형태를 읽지 못했다
            # (각 57/57, 35/35). 이 경우 복사를 중단한다.
            if not _reads_as(tdoc_list_dest.name, self._meeting_id, wg):
                logger.error(
                    "  [FAIL] 넣으려는 이름을 phase-1 이 이 회의로 읽지 못합니다: %s "
                    "(읽은 값=%s, 기대=%s). Phase-1에서 처리되지 않으므로 복사하지 않습니다.",
                    tdoc_list_dest.name, _phase1_meeting_id(tdoc_list_dest.name),
                    self._meeting_id)
                return False

            # 기존 파일에만 있는 문서 ID가 하나라도 있으면 교체를 중단한다.
            # 전체 문서 수가 늘어도 기존 ID가 유실될 수 있어 집합 차이를 검사한다.
            if gap and tdoc_list_dest.exists():
                best_ids, placed_ids = gap
                seated_ids = placed_ids.get(tdoc_list_dest)
                if seated_ids and not seated_ids <= best_ids:
                    logger.error(
                        '  [FAIL] 기존 목록에만 있는 문서 ID %d건이 교체 시 유실됩니다: %s. 기존 목록과 후보를 확인한 후 다시 실행하세요.',
                        len(seated_ids - best_ids), tdoc_list_dest.name)
                    return False

            if not self._dry_run:
                tdoc_list_dest.parent.mkdir(parents=True, exist_ok=True)
                copy_file_atomic(tdoc_list_src, tdoc_list_dest)
            logger.info("  TDoc_List 복사: %s → %s",
                         tdoc_list_src.name, tdoc_list_dest.name)

            # 새 목록의 ID 집합에 포함되는 기존 목록만 삭제한다.
            # 기존 목록에만 있는 문서 ID가 있으면 해당 파일은 유지한다.
            if gap:
                best_ids, placed_ids = gap
                for stale, ids in placed_ids.items():
                    if stale == tdoc_list_dest or not stale.exists():
                        continue
                    if not ids <= best_ids:
                        logger.info(
                            '  기존 TDoc_List 유지: %s. 후보 목록에 없는 문서 ID %d건이 있습니다.', stale.name, len(ids - best_ids))
                        continue
                    if not self._dry_run:
                        stale.unlink()
                    logger.info('  새 목록에 포함되는 기존 TDoc_List 제거: %s (기존 ID %d ⊆ 새 ID %d)',
                                stale.name, len(ids), len(best_ids))

        if not require_final_report:
            return True

        # --- Final Report → Phase-2 입력 ---
        # 출처 폴더명을 Phase-1 규칙으로 읽어 보고서 파일명을 만든다.
        # 개최 형식 표시를 제거한 정규화 ID로 만들면 다른 회의 파일명과 겹칠 수 있다.
        read_id = _phase1_meeting_id(self._ftp_folder)
        meeting_label = (read_id.split("#", 1)[1] if read_id
                         else f"{self._meeting_num}{self._bis_suffix}")
        report_dir = self._ontology_input_dir / "Final_Report"
        report_dest = (
            report_dir / f"Final_Report_{self._config.wg}-{meeting_label}.docx"
        )

        # 기존 보고서의 실제 파일명에서 대상 회의 ID를 읽어 존재 여부를 확인한다.
        existing_reports = _final_report_files(
            report_dir, self._ftp_folder, self._config.wg)
        reports_are_folded = False
        if not existing_reports:
            # 개최 형식 표시를 제거한 ID로만 일치하는 기존 파일이 있으면
            # 이를 재사용하고 새 이름의 파일은 만들지 않는다.
            folded = _final_report_files(
                report_dir, self._ftp_folder, self._config.wg, fold=True)
            if folded:
                logger.warning(
                    '  개최 형식 표시를 제거한 회의 ID로만 일치하는 기존 보고서: %s. 대상 파일명은 %s입니다. 기존 파일을 재사용합니다.',
                    ", ".join(p.name for p in folded), report_dest.name)
                existing_reports = folded
                reports_are_folded = True
        report_src = self._find_final_report()

        if existing_reports:
            # 기존 파일도 후보와 내용·등급·소속을 비교해 교체 필요성을 검사한다.
            stale = self._reports_below_best(
                existing_reports, report_src, ask_belonging=not reports_are_folded)
            if not stale:
                logger.info("  Final Report 이미 존재: %s",
                            ", ".join(p.name for p in existing_reports))
            else:
                best_rank = minutes_recognizer.classify(str(report_src))
                for placed, placed_rank in stale:
                    if not self._dry_run:
                        copy_file_atomic(report_src, placed)
                    logger.info(
                        "  Final Report 교체: %s ← %s (판본 %s → %s)",
                        placed.name, report_src.name,
                        _rank_name(placed_rank), _rank_name(best_rank))
        else:
            if not report_src:
                logger.error("  [FAIL] Final Report DOCX를 찾을 수 없습니다.")
                return False

            if not self._dry_run:
                report_dest.parent.mkdir(parents=True, exist_ok=True)
                copy_file_atomic(report_src, report_dest)
            logger.info("  Final Report 복사: %s → %s",
                        report_src.name, report_dest.name)

        return True

    def _sibling_folders(self) -> list[str]:
        """normalize_meeting_id 결과가 대상 회의와 같은 다른 derived 폴더명을 반환한다.
        취소·대체 회의 폴더처럼 정규화된 ID는 같아도 원래 폴더명은 다를 수 있다.
        해당 디렉토리나 일치하는 다른 폴더가 없으면 빈 목록을 반환한다."""
        base = self._config.derived_dir
        if not base.is_dir():
            return []
        wg = self._config.wg
        mine = normalize_meeting_id(self._ftp_folder, wg=wg)
        return [d.name for d in sorted(base.iterdir())
                if d.is_dir() and d.name != self._ftp_folder
                and normalize_meeting_id(d.name, wg=wg) == mine]

    def _sibling_seat_names(self) -> frozenset[str]:
        """같은 정규화 ID의 다른 회의 폴더가 사용할 TDoc_List 파일명을 반환한다.
        다른 폴더의 이름으로 현재 회의 목록을 덮어쓰면 Phase-1이 문서를 다른 회의에
        연결할 수 있어 해당 이름을 교체 대상에서 제외한다."""
        return frozenset(
            f"TDoc_List_{sibling}{suffix}"
            for sibling in self._sibling_folders()
            for suffix in _phase1_input_suffixes())

    def _list_covers_this_meeting(self, path: Path) -> bool | None:
        """목록의 문서 ID와 대상·동일 정규화 ID 회의의 Docs 디렉토리명을 비교한다.
        대상 Docs가 없거나 비었으면 판단하지 않고 None을 반환한다. 다른 회의와의
        교집합이 대상 회의의 교집합보다 크면 False, 그 외에는 대상 교집합의 존재 여부를
        반환한다. 문서 ID는 Phase-1 process_file로 읽는다."""
        docs_dir = self._derived_dir / "Docs"
        if not docs_dir.is_dir():
            return None
        real = {d.name for d in docs_dir.iterdir() if d.is_dir()}
        if not real:
            return None
        listed = _phase1_tdoc_ids(path)
        mine = listed & real
        # 같은 정규화 ID의 다른 회의에도 일부 문서가 공통으로 있을 수 있다.
        # 목록 ID와 각 회의 Docs의 교집합을 비교해 다른 회의와의 교집합이
        # 더 크면 대상 회의의 목록으로 사용하지 않는다.
        for sibling in self._sibling_folders():
            sib_docs = self._config.derived_dir / sibling / "Docs"
            if not sib_docs.is_dir():
                continue
            theirs = listed & {d.name for d in sib_docs.iterdir() if d.is_dir()}
            if len(theirs) > len(mine):
                return False
        return bool(mine)

    def _physical_tdoc_count(self, ids: set[str]) -> int:
        """문서 ID 집합과 대상 회의 Docs 하위 디렉토리명의 교집합 크기를 반환한다.
        로그에 사용하는 수치이며 Docs 디렉토리가 없으면 -1을 반환한다."""
        docs = self._derived_dir / "Docs"
        if not docs.is_dir():
            return -1
        return len(ids & {d.name.upper() for d in docs.iterdir() if d.is_dir()})

    def _uncovered_by_placed(self, placed: list[Path],
                             best_src: Path | None
                             ) -> tuple[set[str], dict[Path, set[str]]] | None:
        """후보 목록에만 있는 문서 ID가 있으면 후보와 기존 목록의 ID 집합을 반환한다.

        회의 이름·귀속 검사만으로는 목록에 회의 문서가 모두 있는지 확인할 수 없다.
        후보 best_src의 문서 ID 집합과 기존 placed 목록들의 ID 합집합을 비교한다.
        문서 수가 아닌 집합 포함 여부를 사용해 기존 목록에만 있는 문서도 구분한다.
        후보가 없거나 후보에서 ID를 읽지 못했거나 후보 ID가 기존 합집합에 모두 있으면
        None을 반환한다. 이 함수는 파일을 교체하지 않는다.
        """
        if best_src is None:
            return None
        best_name = f"TDoc_List_{self._ftp_folder}{best_src.suffix.lower()}"
        best_ids = {i.upper() for i in _phase1_tdoc_ids(best_src, best_name)}
        if not best_ids:
            return None
        placed_ids = {p: {i.upper() for i in _phase1_tdoc_ids(p)} for p in placed}
        union: set[str] = set()
        for ids in placed_ids.values():
            union |= ids
        if best_ids <= union:
            return None
        return best_ids, placed_ids

    def _tdoc_list_candidates(self) -> list[tuple[int, Path]]:
        """TDoc 목록 후보를 (검색 경로 우선순위, 파일 경로)로 반환한다.
        0: derived의 Report/Reports 아래 final 포함 목록, 1: 같은 경로의 나머지 목록,
        2: derived/Docs의 목록, 3: source/Docs의 목록 순으로 수집한다.
        보고서 경로는 재귀 검색한다. Docs는 기고문 내부의 첨부 목록을 제외하도록
        바로 아래 파일만 검사한다. 허용 확장자는 Phase-1의 조건에서 읽는다."""
        def _candidates(directory: Path, must_contain: str = "",
                        recursive: bool = False) -> list[Path]:
            """Phase-1 허용 확장자, TDoc_List 이름, must_contain 조건에 맞는 파일을 찾는다."""
            if not directory.is_dir():
                return []
            suffixes = _phase1_input_suffixes()
            walk = directory.rglob("*") if recursive else directory.iterdir()
            return sorted(
                p for p in walk
                if p.is_file() and p.suffix.lower() in suffixes
                and "tdoc_list" in p.name.lower()
                and must_contain in p.name.lower())

        report_dirs = sorted(
            p for p in self._derived_dir.iterdir()
            if p.is_dir() and minutes_recognizer.is_report_dir(p.name)
        ) if self._derived_dir.is_dir() else []
        tiers = [
            [p for directory in report_dirs
             for p in _candidates(directory, "final", recursive=True)],
            [p for directory in report_dirs
             for p in _candidates(directory, recursive=True)],
            _candidates(self._derived_dir / "Docs"),
            _candidates(self._source_dir / "Docs"),
        ]
        pool: list[tuple[int, Path]] = []
        seen: set[Path] = set()
        for rank, paths in enumerate(tiers):
            for p in paths:
                if p in seen:
                    continue
                seen.add(p)
                pool.append((rank, p))
        return pool

    def _find_tdoc_list(self) -> Path | None:
        """4개 검색 경로의 후보를 문서 ID 읽기 여부, 회의명 일치, 경로 우선순위, ID 수 순으로 정렬한다.
        대상 파일명으로 읽었을 때 문서 ID가 있는 최상위 후보를 반환한다.
        읽을 수 있는 후보가 없으면 첫 검색 경로 후보를 반환한다. 후보 자체가 없으면 None이다."""
        def _dest_name(p: Path) -> str:
            """Phase-1 입력 디렉토리에 복사할 파일명. 이 이름으로 문서 ID를 읽어 순위를 정한다."""
            return f"TDoc_List_{self._ftp_folder}{p.suffix.lower()}"

        pool = self._tdoc_list_candidates()
        if not pool:
            return None
        ranked = sorted(
            pool,
            key=lambda rp: (_phase1_tdoc_yield(rp[1], _dest_name(rp[1])) > 0,
                            _reads_as(rp[1].name, self._meeting_id, self._config.wg),
                            -rp[0],
                            _phase1_tdoc_yield(rp[1], _dest_name(rp[1]))),
            reverse=True)
        best = ranked[0][1]
        return best if _phase1_tdoc_yield(best, _dest_name(best)) > 0 else pool[0][1]

    def _reports_below_best(self, placed: list[Path],
                            best_src: Path | None,
                            ask_belonging: bool = True) -> list[tuple[Path, int]]:
        """후보 보고서로 교체할 기존 파일과 그 등급을 반환한다.
        후보가 없거나 등급을 분류하지 못하면 빈 목록을 반환한다. 내용의 MD5가 같으면
        교체하지 않는다. ask_belonging이 참이고 후보가 소속 조건을 만족하면 기존 파일의
        TDoc 포함률도 검사한다. 기존 등급은 derived 회의록과 WG의 제출 문서에서
        내용 해시로 찾는다. 등급 미확인 파일은 후보가 초안보다 높은 경우에만 교체한다.
        등급을 확인한 파일은 후보 등급 이하일 때 교체 대상이다. 분류·포함률 기준은
        minutes_recognizer를 사용한다."""
        if best_src is None:
            return []
        best_rank = minutes_recognizer.classify(str(best_src))
        if best_rank is None:
            return []

        # derived 회의록 DOCX의 내용 해시별 최고 등급을 저장한다.
        # 회의록이 아닌 문서는 등급 0으로 저장하며 등급 미확인과 구분한다.
        by_digest: dict[str, int] = {}
        for raw, _depth in minutes_recognizer.walk_report_files(self._derived_dir):
            path = Path(raw)
            if path.suffix.lower() != ".docx":
                continue
            rank = minutes_recognizer.classify(raw) or _RANK_NOT_MINUTES
            digest = _file_digest(path)
            if digest and rank > by_digest.get(digest, -1):
                by_digest[digest] = rank

        # 기존 파일과 후보의 내용 해시가 같으면 추가 등급 검색 없이 유지한다.
        # 후보가 다른 회의의 Docs에서 선택된 승인본일 수도 있다.
        best_digest = _file_digest(best_src)

        # 후보가 소속 기준을 충족할 때만 기존 파일의 소속을 비교한다.
        # 포함률을 계산하지 못한 경우 belongs는 True를 반환한다.
        docs_dir = self._derived_dir / "Docs"

        def belongs(path: Path) -> bool:
            covered = minutes_recognizer.tdoc_coverage(path, docs_dir)
            return covered is None or covered >= minutes_recognizer.COVERAGE_MIN

        ask_belonging = ask_belonging and belongs(best_src)

        # 대상 회의록에서 등급을 찾지 못하면 WG 제출 문서의 내용 해시도 검색한다.
        # 대상 회의록에서 찾은 경우에는 WG 추가 검색을 생략한다.
        foreign_by_digest: dict[str, int] | None = None

        def foreign_rank(digest: str) -> int | None:
            nonlocal foreign_by_digest
            if foreign_by_digest is None:
                foreign_by_digest = {}
                for raw in minutes_recognizer.find_submitted_candidates(
                        self._config.derived_dir,
                        self._meeting_id.split("#")[-1], [".docx"]):
                    rank = minutes_recognizer.classify(raw)
                    if rank is None:
                        continue
                    other = _file_digest(Path(raw))
                    if other is not None and rank > foreign_by_digest.get(other, -1):
                        foreign_by_digest[other] = rank
            return foreign_by_digest.get(digest)

        out: list[tuple[Path, int]] = []
        for path in placed:
            digest = _file_digest(path)
            if digest is not None and digest == best_digest:
                continue
            if ask_belonging and not belongs(path):
                logger.warning(
                    '  기존 보고서의 대상 회의 TDoc 포함률이 기준 미만입니다: %s', path.name)
                out.append((path, _RANK_NOT_OURS))
                continue
            rank = by_digest.get(digest) if digest else None
            if rank is None and digest is not None:
                rank = foreign_rank(digest)
            if rank is None:
                # 어느 후보와도 내용 해시가 일치하지 않아 기존 등급을 확인할 수 없다.
                # 선택한 후보가 초안 이하이면 기존 파일을 유지하고, 그보다 높으면 교체한다.
                if best_rank <= minutes_recognizer.RANK_DRAFT:
                    logger.warning(
                        '  기존 보고서의 등급을 확인할 수 없고 후보가 %s이므로 교체하지 않습니다: %s', _rank_name(best_rank), path.name)
                    continue
                logger.warning(
                    '  기존 보고서와 내용 해시가 일치하는 후보가 없습니다: %s. 등급을 확인한 %s 후보로 교체합니다.', path.name, _rank_name(best_rank))
                out.append((path, _RANK_UNIDENTIFIED))
                continue
            # 내용이 다르고 기존 등급이 후보 이하이면 교체한다. 같은 등급의 세부 순서는
            # 선택자가 정한다. 과거 RAN3#118은 _cl 대신 _rev_mark가 복사돼 있었다.
            # 기존 파일의 등급이 더 높으면 유지한다.
            if rank <= best_rank:
                out.append((path, rank))
        return out

    def _find_final_report(self) -> Path | None:
        """minutes_recognizer.find_report로 이 회의의 DOCX 보고서를 선택한다.
        대상 derived 회의록과 WG 전체 Docs의 제출 보고서를 검색하며 내용으로 소속을
        검사한다. 과거 Report만 한 단계 검색하던 방식에서는 RAN4의 Report/Reports,
        RAN2의 Report/History 및 ZIP 하위 폴더 등을 누락했고, 보유 약 270회 중
        2회에서만 회의록을 찾았다. 이후 회의에 제출된 승인본도 WG 전체에서 검색한다."""

        return minutes_recognizer.find_report(
            self._derived_dir,
            wg_root=self._config.derived_dir,
            meeting_number=self._meeting_id.split("#")[-1],
            suffixes=[".docx"],
            log=logger)

    # === Task 2: TDoc 메타데이터 KG 반영 (Spec §3.2) ===

    def _task_2_kg_tdoc(self, *, before_load=None) -> dict | None:
        """Task 2: Phase-1 KG 적재 (전체 재실행, MERGE 멱등).

        Returns:
            성공 시 메트릭 dict, 실패 시 None.
        """
        logger.info("[Task 2] TDoc 메타데이터 KG 반영 — %s", self._meeting_id)

        # WG-first 구조: scripts/tsg/RAN/formal/{wg}/phase-{N}/{기능}/
        wg = self._config.wg
        phase1_ontology = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-1" / "jsonld"
        phase1_neo4j = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-1" / "neo4j"

        # 2-0. 회사명 별칭표 갱신 (Meeting, Company 등의 정규화 기준)
        # 02·03이 읽는 company_aliases.json을 01에서 먼저 갱신한다.
        # 새 회의에 추가된 회사 표기를 같은 별칭 규칙으로 처리하기 위한 순서다.
        if self._run_script(
            phase1_ontology / "01_company_normalization.py",
            args=["--min-company-tdocs", str(recorded_company_min_tdocs(PROJECT_ROOT))],
            description="Phase-1 회사명 별칭표 갱신",
        ) is None:
            return None

        # 2-1. 참조 클래스 JSON-LD 생성 (Meeting, Company 등)
        if self._run_script(
            phase1_ontology / "02_reference_classes.py",
            description="Phase-1 참조 클래스 JSON-LD 생성",
        ) is None:
            return None

        # 2-2. TDoc JSON-LD 생성 (전체 재실행)
        if self._run_script(
            phase1_ontology / "03_tdoc_instances.py",
            description="Phase-1 TDoc JSON-LD 생성",
        ) is None:
            return None

        # 2-3. 현재 JSON-LD의 SHACL 값 제약 검사. 기존 기대수 계약은 변경하지 않는다.
        if self._run_script(
            PROJECT_ROOT / "scripts" / "common" / "bootstrap" / "validate_formal_shacl.py",
            args=["--wg", wg, "--phase", "1"],
            description="Phase-1 SHACL 적재 입력 검사",
        ) is None:
            return None

        # 2-4. Neo4j 적재 (MERGE 멱등) — 메트릭 수집 대상
        if before_load is not None:
            # 제한 회의 추가는 누적 JSON-LD의 연결 제약까지 적재 전에 검사한다.
            before_load()
        neo4j_metrics = self._run_script(
            phase1_neo4j / "01_load_kg.py",
            description="Phase-1 Neo4j 적재",
        )
        if neo4j_metrics is None:
            return None

        logger.info("[Task 2] 완료")
        return neo4j_metrics

    # === Task 3: 결의사항 KG 반영 (Spec §3.3) ===

    def _task_3_kg_resolution(self) -> dict | None:
        """Task 3: 대상 회의의 보고서를 파싱한 뒤 WG의 Phase-2 적재기를 실행한다.

        --meetings로 대상 회의를 파싱한다. ontology 디렉토리가 있으면
        01_generate_jsonld.py를 실행하고, 이어 01_load_decisions.py를 실행한다.
        roles·embedded 적재 스크립트는 해당 파일이 있을 때 실행한다.
        기존 parsed_reports 보존과 삭제 대상 검사는 각 하위 스크립트의 조건을 따른다.

        Returns:
            성공 시 메트릭 dict, 실패 시 None.
        """
        logger.info("[Task 3] 결의사항 KG 반영 — %s", self._meeting_id)

        # WG-first 구조: scripts/tsg/RAN/formal/{wg}/phase-{N}/{기능}/
        wg = self._config.wg
        phase2_parser = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-2" / "report-parser"
        phase2_ontology = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-2" / "ontology"
        phase2_neo4j = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-2" / "neo4j"

        # 3-1. 보고서 파싱 (증분: 대상 회의만 파싱, 기존 JSON 보존)
        if self._run_script(
            phase2_parser / "01_parse_all.py",
            args=["--meetings", self._meeting_id],
            description="Phase-2 Report 파싱 (증분)",
        ) is None:
            return None

        # 3-2. RAN1은 별도 생성기를 실행한다. 이 WG는 3-1 파서가 JSON-LD도 생성한다.
        if phase2_ontology.exists():
            if self._run_script(
                phase2_ontology / "01_generate_jsonld.py",
                description="Phase-2 JSON-LD 생성",
            ) is None:
                return None

        # 3-3. Neo4j 적재 (Resolution) — 메트릭 수집
        decision_metrics = self._run_script(
            phase2_neo4j / "01_load_decisions.py",
            description="Phase-2 Resolution 적재",
        )
        if decision_metrics is None:
            return None

        # 3-4. Neo4j 적재 (Roles: Summary, SessionNotes) — RAN1만
        role_metrics = {}
        roles_script = phase2_neo4j / "02_load_roles.py"
        if roles_script.exists():
            role_metrics = self._run_script(
                roles_script,
                description="Phase-2 Roles 적재",
            )
            if role_metrics is None:
                return None

        # 3-5. Neo4j 적재 (Embedded Content): RAN1 만 별도 스크립트를 둔다. 이 WG 는 3-3 의
        #      01_load_decisions.py 가 Table · Figure 를 함께 적재하므로 아래 스크립트가 없다
        embedded_metrics = {}
        embedded_script = phase2_neo4j / "03_load_embedded.py"
        if embedded_script.exists():
            embedded_metrics = self._run_script(
                embedded_script,
                description="Phase-2 Embedded Content 적재",
            )
            if embedded_metrics is None:
                return None

        # §4.2 메트릭 통합
        logger.info("[Task 3] 완료")
        return {**decision_metrics, **role_metrics, **embedded_metrics}

    # === Task 4: TDoc 벡터 검색 반영 (Spec §3.4) ===

    def _task_4_vdb_tdoc(self, *, workers: int | None = None) -> dict | None:
        """Task 4: Phase-6 파싱(03) → 그림·수식 보강과 청크 정리(04~07) → Qdrant 적재(02).

        세 단계 모두 대상 회의만 처리한다 (03 은 --meetings, 04~07 은 --meeting, 02 는 --meetings).

        Returns:
            성공 시 메트릭 dict, 실패 시 None.
        """
        logger.info("[Task 4] TDoc 벡터 검색 반영 — %s", self._meeting_id)

        # Phase-6은 WG-first 구조 (RAN별 독립 스크립트)
        wg = self._config.wg
        phase6_parser = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-6" / "tdoc-parser"
        phase6_qdrant = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-6" / "qdrant"

        # 4-1. TDoc 파싱·청킹 (증분: 대상 미팅만)
        # --wg 를 명시해 넘긴다. 03 의 기본값(parse_tdoc_lib.DEFAULT_WG)에 기대면
        # 그 값이 다른 WG 로 바뀌었을 때 다른 WG 의 입력 트리를 읽는다.
        parse_args = ["--meetings", self._ftp_folder, "--resume", "--wg", wg]
        if workers is not None:
            if type(workers) is not int or workers < 1:
                raise ValueError("파싱 worker 수는 양의 정수여야 합니다")
            parse_args += ["--workers", str(workers)]
        if self._run_script(
            phase6_parser / "03_parse_full_scope.py",
            parse_args,
            "Phase-6 TDoc 파싱",
        ) is None:
            return None

        # 4-2. 대상 회의의 파싱 산출 디렉토리 이름 — 4-3 의 --meeting 과 4-4 의 --meetings 가 함께 쓴다.
        # Qdrant 적재도 --meetings로 대상 회의만 처리한다.
        # 파서는 FTP 폴더명을 사용하고 적재기는 파싱 산출 디렉토리명을 사용한다.
        # 후자는 TDoc List의 회의 표기(`RAN3#127-bis`)를 따르므로 정규화 ID와 다를 수 있다.
        # 실제 파싱 디렉토리명을 찾아 넘겨 bis·e 접미사를 포함한 대상 이름을 유지한다.
        dir_names = parsed_meeting_dir_names(self._meeting_id, wg=wg)
        if not dir_names:
            logger.error("  [FAIL] 파싱 산출 트리에 %s 의 디렉토리가 없습니다: %s",
                         self._meeting_id,
                         PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / wg)
            return None

        # 4-3. 그림 · 수식 보강, 청크 갱신, 다시 청킹 (04 → 05 → 06 → 07, 대상 회의만)
        # 03 은 그림 색인에 'media/…' 경로만 적고 그림 파일은 복사하지 않으며(복사는 04),
        # equations.json 의 latex 는 빈 글로 둔다(변환은 05). 06 은 04 · 05 의 결과를 읽어
        # chunks.json 에 figure_summary · equation_summary 를 적으므로 04 · 05 뒤에 온다.
        # 07 은 청크를 최소 100 · 최대 2000 토큰으로 다시 나누고 chunkId · chunkIndex 를 새로
        # 매긴다. Qdrant 포인트 ID 가 md5(tdocNumber_chunkIndex) 이고 02 의 --resume 은 이미 있는
        # 포인트를 건너뛰므로, 07 이 적재 뒤에 돌면 실린 포인트와 chunks.json 이 어긋난다.
        # 그래서 네 단계 모두 4-4 적재 전에 끝낸다.
        # 04~07 의 --meeting 은 파싱 산출 디렉토리 이름 하나와 글자 그대로 견준다
        # (`RAN3#131-bis` 형태). 한 회의가 디렉토리 둘로 갈릴 수 있어 4-2 에서 찾은 이름마다 따로 부른다.
        # --meeting 이 디렉토리 하나로 좁히므로 다른 회의의 문서는 처리하지 않는다.
        # 04 · 05 · 06 은 --resume 으로 이미 보강한 문서를 건너뛴다. 07 에는 --resume 이 없고,
        # 기본 동작이 이미 다시 청킹한 문서(chunk_version '3.0')를 건너뛰는 것이다.
        # 04~07 은 문서 오류가 하나라도 있으면 exit 1 을 반환하므로 Task 4 가 여기서 멈춘다.
        # 오류 문서는 각 단계가 남기는 리포트(logs/tsg/RAN/formal/RAN3/phase-6/*.json 의 errors)에 이름이 남는다.
        # --wg 는 03 · 02 와 같이 명시해 넘긴다.
        enhance_worker_args = [] if workers is None else ["--workers", str(workers)]
        enhance_steps = (
            ("04_enhance_figures.py", ["--resume"], "Phase-6 그림 보강"),
            ("05_enhance_equations.py", ["--resume"], "Phase-6 수식 보강"),
            ("06_update_chunks.py", ["--resume"], "Phase-6 청크 갱신"),
            ("07_rechunk_all.py", [], "Phase-6 다시 청킹"),
        )
        for script_name, extra_args, description in enhance_steps:
            for dir_name in dir_names:
                if self._run_script(
                    phase6_parser / script_name,
                    ["--meeting", dir_name, *extra_args, *enhance_worker_args, "--wg", wg],
                    f"{description} ({dir_name})",
                ) is None:
                    return None

        # 4-4. Qdrant 적재 (4-2 에서 찾은 이름으로 좁히고, 4-3 이 끝난 청크를 싣는다)
        # --collection 에 config 의 qdrant.collections.tdoc_chunks 를 넘긴다. V-4 가 차원을
        # 잰 컬렉션과 적재기가 쓰는 컬렉션이 같은 설정값 하나에서 나오게 하려는 것이다.
        qdrant_metrics = self._run_script(
            phase6_qdrant / "02_load_qdrant.py",
            ["--resume", "--meetings", ",".join(dir_names),
             "--collection", self._config.qdrant_tdoc_collection,
             "--wg", wg],
            "Phase-6 Qdrant 적재",
        )
        if qdrant_metrics is None:
            return None

        logger.info("[Task 4] 완료")
        return qdrant_metrics

    # === 실행 제어 (Spec §4.1) ===

    def validate(self, skip_connections: bool = False,
                 tasks: tuple[int, ...] = (1, 2, 3, 4)) -> tuple[bool, str]:
        """실행 전 적재 대상 일치와 Spec §4.1 V-1 · V-2 · V-4 검사. V-3은 validate_task().

        Args:
            skip_connections: True이면 V-1 연결 확인 건너뜀 (검증 모드 옵션).
            tasks: 이번 실행이 돌릴 Task 번호. V-4 는 4 가 들어 있을 때만 잰다.
        """
        if 2 in tasks:
            try:
                recorded_company_min_tdocs(PROJECT_ROOT)
            except (OSError, ValueError) as exc:
                return False, f"회사 구축 범위 오류: {exc}"

        # V-0: 조회 설정과 하위 적재기의 실제 대상 일치. 연결·수집·상태 저장 전에 검사한다.
        target_errors = phase10_target_errors(self._config, tasks)
        if target_errors:
            return False, f"V-0 실패: {'; '.join(target_errors)}"

        # V-1: KG·VDB 연결 확인
        if not skip_connections:
            pre = run_pre_check(self._config, skip_connections=self._dry_run)
            if not pre.all_ok:
                errors = []
                if not pre.neo4j_ok:
                    errors.append(f"Neo4j: {pre.neo4j_error}")
                if not pre.qdrant_ok:
                    errors.append(f"Qdrant: {pre.qdrant_error}")
                return False, f"V-1 실패: {'; '.join(errors)}"

        # V-2: 실행 파라미터 유효성
        valid, reason = self._config.validate_meeting_id(self._meeting_id)
        if not valid:
            return False, f"V-2 실패: {reason}"

        # V-4: Task 4 가 벡터를 싣는 컬렉션의 실제 차원 = 선언된 인코더 차원.
        # Task 4 가 없는 실행은 Qdrant 에 쓰지 않으므로 재지 않는다.
        # dry-run 에서도 잰다. Qdrant 에 GET 한 번이고 아무것도 쓰지 않는다.
        if 4 in tasks:
            ok, reason = check_embedding_space(self._config)
            if not ok:
                return False, reason

        return True, ""

    def validate_task(self, task_num: int) -> tuple[bool, str]:
        """Task 단독 실행 유효성 검사 (Spec §4.1 V-3)."""
        # V-3: 선행 Task 완료 여부
        prerequisites = {
            1: [],
            2: [1],
            3: [1, 2],
            4: [1, 2],
        }

        for prereq in prerequisites.get(task_num, []):
            if not self._state.is_task_completed(self._meeting_id, prereq):
                return False, f"V-3 실패: Task {prereq} 미완료. Task {task_num} 실행 불가."

        return True, ""

    def run_task(self, task_num: int) -> bool:
        """단일 Task를 실행하고 성공 여부를 반환한다(Spec §4.1·§3.0).
        메트릭 dict는 완료로, None은 실패로 기록한다. _NotReady는 대기 상태로
        기록하고 False를 반환한다. dry-run은 상태 파일을 갱신하지 않는다."""
        task_funcs = {
            1: self._task_1_collect,
            2: self._task_2_kg_tdoc,
            3: self._task_3_kg_resolution,
            4: self._task_4_vdb_tdoc,
        }

        func = task_funcs.get(task_num)
        if not func:
            logger.error("잘못된 Task 번호: %d (1~4)", task_num)
            return False

        if not self._dry_run:
            self._state.reopen_meeting(self._meeting_id)

        try:
            result = func()
        except Exception as e:
            logger.exception("Task %d 예외 발생", task_num)
            if not self._dry_run:
                self._state.fail_task(self._meeting_id, task_num, str(e))
            return False

        if isinstance(result, _NotReady):
            self._deferred = (task_num, result.reason)
            if not self._dry_run:
                self._state.defer_task(self._meeting_id, task_num, result.reason)
            logger.info("Task %d 대기 → 상태 기록 (%s)", task_num, result.reason)
            return False

        success = result is not None

        if self._dry_run:
            logger.info("Task %d [DRY RUN] 완료", task_num)
            return success

        if success:
            # §4.2: 메트릭을 state에 기록
            self._state.complete_task(self._meeting_id, task_num, results=result)
            logger.info("Task %d 완료 → 상태 기록 (메트릭: %s)", task_num, result)
        else:
            self._state.fail_task(self._meeting_id, task_num, "subprocess 실패")
            logger.error("Task %d 실패 → 상태 기록", task_num)

        return success

    def run_all(self, skip_validate: bool = False,
                scenario: str = "A", run_dir: Path | None = None) -> bool:
        """전체 실행: Task 1→2→3→4 (Spec §3.0 의존성 규칙).

        Task 3 실패 시 파이프라인 중단 (Task 4 자동 진행 안 함).

        Args:
            skip_validate: True이면 유효성 검사 건너뜀 (호출 측에서 이미 검사 완료 시).
            scenario: 실행 시나리오 ("A"/"B"/"C"). §4.2 이력 기록용.
            run_dir: §4.2 로그 저장 디렉토리. None이면 자동 생성.
        """
        t_start = time.time()
        tasks_run = [1, 2, 3, 4]

        # §4.2: 로그 디렉토리 생성
        if run_dir is None and not self._dry_run:
            run_dir = _make_run_dir(self._meeting_id)

        # 유효성 검사
        if not skip_validate:
            valid, reason = self.validate(tasks=tuple(tasks_run))
            if not valid:
                logger.error(reason)
                return False

        # 상태 시작 기록
        if not self._dry_run:
            self._state.start_meeting(self._meeting_id)

        # Task 1→2→3 순차 실행
        failed_task = None
        for task_num in [1, 2, 3]:
            if not self.run_task(task_num):
                if self._deferred is not None:
                    logger.info("Task %d 대기 → 파이프라인 보류", task_num)
                else:
                    logger.error("Task %d 실패 → 파이프라인 중단", task_num)
                failed_task = task_num
                break

        # Task 4: Task 1~3이 모두 성공했을 때 실행
        if failed_task is None and not self.run_task(4):
            logger.error("Task 4 실패")
            failed_task = 4

        # 상태 결정
        if failed_task is not None:
            completed_tasks = [t for t in tasks_run if t < failed_task]
            if self._deferred is not None:
                status = "not_ready"
            else:
                status = "partial" if completed_tasks else "failed"
            # §4.2 이력 기록
            if not self._dry_run:
                duration = int(time.time() - t_start)
                _append_history(
                    self._meeting_id, duration, scenario, completed_tasks,
                    status, "N/A", self._get_task_results(),
                )
            return False

        # 완료 표시는 사후 CQ와 리포트 저장을 마친 뒤 기록한다.
        cq_result = "N/A"
        if not self._dry_run:
            cq_passed, cq_result = self._run_post_validation(run_dir=run_dir)
            if not cq_passed:
                logger.error("%s 사후 CQ 미통과: %s", self._meeting_id, cq_result)
                _append_history(
                    self._meeting_id, int(time.time() - t_start), scenario,
                    tasks_run, "partial", cq_result, self._get_task_results(),
                )
                return False
            self._state.complete_meeting(self._meeting_id)
        logger.info("=== %s 전체 처리 완료 ===", self._meeting_id)

        # §4.2 이력 기록
        if not self._dry_run:
            duration = int(time.time() - t_start)
            _append_history(
                self._meeting_id, duration, scenario, tasks_run,
                "success", cq_result, self._get_task_results(),
            )

        # 범위 설정 갱신 필요 여부 안내
        num = extract_meeting_number(self._meeting_id)
        if num >= self._config.meeting_end:
            logger.info(
                "참고: meeting_end=%d 도달. 다음 미팅 처리 전 범위 갱신 필요.",
                self._config.meeting_end,
            )

        return True

    def _get_task_results(self) -> dict:
        """현재 회의의 task_results를 state에서 조회."""
        detail = self._state.get_meeting_detail(self._meeting_id)
        if detail:
            return detail.task_results
        return {}

    def _run_post_validation(self, run_dir: Path | None = None) -> tuple[bool, str]:
        """§5.3 CQ 사후 검증 실행 + §4.2 validation_report.json 저장.

        Returns:
            (전수 PASS 여부, CQ 요약). 빈 검사·검증 오류·리포트 저장 오류는 False.
        """
        try:
            with PostValidator(self._config, self._meeting_id) as validator:
                report = validator.run_all()
                cq_summary = f"{report.pass_count}/{len(report.results)} PASS"
                passed = bool(report.results) and report.all_passed
                if not passed:
                    logger.warning("CQ 검증 일부 실패: %s", cq_summary)
                else:
                    logger.info("CQ 검증 완료: %s", cq_summary)

                # §4.2: validation_report.json 저장
                if run_dir:
                    _save_validation_report(
                        run_dir, report, self._get_task_results(),
                    )

            # 컨텍스트 종료까지 성공해야 완료로 인정한다.
            return passed, cq_summary
        except Exception as e:
            logger.warning("CQ 사후 검증 실행 실패: %s", e)
            return False, "ERROR"


def main():
    parser = argparse.ArgumentParser(
        description="Phase-10 Meeting Pipeline (Spec §3.0~§3.4)",
    )
    parser.add_argument(
        "meeting_id", nargs="?",
        help="대상 회의 식별자 (예: RAN3#130). --auto 사용 시 생략 가능",
    )
    parser.add_argument(
        "--task", type=int, choices=[1, 2, 3, 4],
        help="특정 Task만 재실행 (시나리오 B)",
    )
    parser.add_argument(
        "--auto", action="store_true",
        help="자동 감지 모드 (시나리오 C)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="하위 처리·상태 저장 없이 설정·벡터 차원 확인 (Spec §4.1)",
    )
    parser.add_argument(
        "--validate-only", action="store_true",
        help="CQ 사후 검증만 실행 (파이프라인 실행 없음)",
    )
    parser.add_argument(
        "--config", type=str, default=None,
        help="RAN3의 config 디렉토리 (절대 경로 또는 phase-10 기준 상대 경로)",
    )
    parser.add_argument(
        "--ftp-folder",
        help="수동 지정 회의의 정확한 FTP 폴더 이름(전자회의·bis·개최지 표기 유지)",
    )
    args = parser.parse_args()
    validate_auto_arguments(parser, args, args.meeting_id)
    if args.ftp_folder is not None and (
            args.auto or args.validate_only or not args.meeting_id):
        parser.error("--ftp-folder는 수동 meeting_id와 함께 사용하며 --auto·--validate-only와 분리합니다.")

    # 로깅 설정 (콘솔: INFO, 파일: DEBUG — _setup_file_logging에서 조정)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    # basicConfig이 생성한 콘솔 핸들러에 명시적 레벨 설정
    # (root logger 레벨이 DEBUG로 변경되어도 콘솔은 INFO 유지)
    for h in logging.getLogger().handlers:
        if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler):
            h.setLevel(logging.INFO)

    # WG별 config 로드 (args.config 활성화)
    config_dir = None
    if args.config:
        # 절대 경로 또는 PHASE10_DIR 기준 상대 경로 모두 지원
        config_dir = Path(args.config)
        if not config_dir.is_absolute():
            config_dir = PHASE10_DIR / config_dir
        if not config_dir.exists():
            logger.error("Config 디렉토리 없음: %s", config_dir)
            sys.exit(1)
        logger.info("Config 디렉토리 사용: %s", config_dir)

    config_path = (config_dir / "pipeline_config.json") if config_dir else None
    config = load_config(config_path)
    if args.ftp_folder is not None:
        try:
            explicit_meeting_folder(args.ftp_folder, meeting_id=args.meeting_id,
                                    wg=config.wg, normalize=normalize_meeting_id)
        except ValueError as exc:
            parser.error(str(exc))
    try:
        with update_execution_lock(PROJECT_ROOT, config.wg):
            # 회의 ID는 로그 파일명에도 사용된다. 경로·상태 접근 전에 형식을 확인한다.
            # validate-only는 현재 증분 범위 밖의 기존 회의도 재검증할 수 있다.
            if args.meeting_id and not re.fullmatch(
                    rf"{re.escape(config.wg)}#\d+[a-z]{{0,3}}", args.meeting_id):
                parser.error(f"잘못된 회의 식별자: {args.meeting_id!r}. 예: {config.wg}#123")
            state_path = state_path_for_config(config_path, wg=config.wg)
            _init_log_base(config, create=not args.dry_run)
            state = load_state(state_path)

            # === CQ 사후 검증만 실행 ===
            if args.validate_only:
                if not args.meeting_id:
                    parser.error("--validate-only에는 meeting_id가 필요합니다.")
                logger.info("=== CQ 사후 검증: %s ===", args.meeting_id)
                with PostValidator(config, args.meeting_id) as validator:
                    report = validator.run_all()
                # 재검증 결과를 현재 로그 파일에 저장한다. 이전 판정 파일을 그대로 두면
                # 현재 검사 결과와 저장된 결과가 달라질 수 있다.
                safe_id = args.meeting_id.replace("#", "_")
                if not args.dry_run:
                    _save_validation_report(LOG_BASE, report, {},
                                            filename=f"validation_{safe_id}.json")
                if not report.results or not report.all_passed:
                    sys.exit(1)
                return

            # === 시나리오 C: 자동 감지 ===
            if args.auto and not args.meeting_id:
                logger.info("=== 시나리오 C: 자동 감지 모드 ===")
                with closing(ChangeDetector(config, state)) as detector:
                    try:
                        new_meetings = detector.scan_new_meetings(check_reports=True)
                    except RuntimeError as exc:
                        logger.error("새 회의 감지 실패: %s", exc)
                        sys.exit(1)

                if not new_meetings:
                    logger.info("처리 대상 신규 회의 없음. 정상 종료.")
                    return

                logger.info("감지된 신규 회의: %d개", len(new_meetings))
                for m in new_meetings:
                    logger.info("  %s (%s) — %s", m.meeting_id, m.ftp_folder, m.report_status)

                # D-4: 오래된 회의 우선 순차 처리
                all_success = True
                for m in new_meetings:
                    # §4.2: 회의별 로그 디렉토리 + 파일 핸들러
                    run_dir = None if args.dry_run else _make_run_dir(m.meeting_id)
                    with _file_logging_scope(run_dir):
                        pipeline = MeetingPipeline(config, state, m.meeting_id,
                                                   dry_run=args.dry_run,
                                                   ftp_folder=m.ftp_folder)
                        if not pipeline.run_all(scenario="C", run_dir=run_dir):
                            logger.error("%s 처리 실패. 후속 미팅 처리 중단.", m.meeting_id)
                            all_success = False
                            break

                if all_success:
                    logger.info("=== 시나리오 C 완료: %d개 회의 처리 ===", len(new_meetings))
                else:
                    sys.exit(EXIT_NOT_READY if pipeline._deferred else 1)
                return

            # === 시나리오 A/B: 수동 지정 ===
            if not args.meeting_id:
                parser.error("meeting_id 또는 --auto 중 하나를 지정해주세요.")

            meeting_id = args.meeting_id
            pipeline = MeetingPipeline(config, state, meeting_id, dry_run=args.dry_run,
                                       ftp_folder=args.ftp_folder)

            # §4.2: 로그 디렉토리 + 파일 핸들러
            run_dir = None if args.dry_run else _make_run_dir(meeting_id)
            with _file_logging_scope(run_dir):
                # 유효성 검사 (V-4 는 이번 실행에 Task 4 가 들어 있을 때만 잰다)
                valid, reason = pipeline.validate(
                    tasks=(args.task,) if args.task else (1, 2, 3, 4))
                if not valid:
                    logger.error(reason)
                    sys.exit(1)

                if args.task:
                    # 시나리오 B: 특정 Task만 재실행
                    logger.info("=== 시나리오 B: Task %d 재실행 — %s ===", args.task, meeting_id)
                    valid, reason = pipeline.validate_task(args.task)
                    if not valid:
                        logger.error(reason)
                        sys.exit(1)

                    t_start = time.time()
                    success = pipeline.run_task(args.task)

                    # §4.2: 시나리오 B 이력 기록
                    if not args.dry_run:
                        duration = int(time.time() - t_start)
                        _append_history(
                            meeting_id, duration, "B", [args.task],
                            "success" if success
                            else ("not_ready" if pipeline._deferred else "failed"),
                            "N/A", pipeline._get_task_results(),
                        )

                    if not success:
                        sys.exit(EXIT_NOT_READY if pipeline._deferred else 1)
                else:
                    # 시나리오 A: 전체 실행 (validate() 이미 완료 → skip_validate)
                    logger.info("=== 시나리오 A: 전체 실행 — %s ===", meeting_id)
                    if not pipeline.run_all(skip_validate=True, scenario="A",
                                            run_dir=run_dir):
                        sys.exit(EXIT_NOT_READY if pipeline._deferred else 1)
    except UpdateInProgress as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
