#!/usr/bin/env python3
"""
Phase-11 사전 검증. V-0 대상 일치 및 Spec §4.1 V-1~V-7 구현.

실행 전 자동 검증으로, 실패 시 파이프라인 실행을 거부한다.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# Phase-10 StateManager (importlib으로 namespace 충돌 방지)
_p10_loader_path = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-10" / "core" / "config_loader.py"
_spec = importlib.util.spec_from_file_location("p10_config_loader_pre", _p10_loader_path)
_p10_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_p10_mod)
Phase10StateManager = _p10_mod.StateManager

# Phase-11 모듈
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN3" / "phase-11"))
from core.config_ext import Phase11Config  # noqa: E402
from core.state_ext import Phase11StateManager  # noqa: E402

# 컬렉션 → 인코더 선언의 정본은 scripts/common/common/embedding_registry.py 한 곳이다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.embedding_registry import encoder_for  # noqa: E402
from common.operation_targets import phase11_target_errors, qdrant_http_url  # noqa: E402


@dataclass
class CheckResult:
    """개별 검사 결과."""
    check_id: str
    passed: bool
    description: str
    message: str = ""


@dataclass
class PreCheckReport:
    """사전 검증 전체 결과."""
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        return bool(self.checks) and all(c.passed for c in self.checks)

    @property
    def blocking_failures(self) -> list[CheckResult]:
        """실행 거부 대상 실패 항목."""
        return [c for c in self.checks if not c.passed]

    def print_report(self) -> None:
        print("=" * 60)
        print("Phase-11 Pre-flight Checks")
        print("=" * 60)
        for c in self.checks:
            marker = "PASS" if c.passed else "FAIL"
            print(f"  [{marker}] {c.check_id}: {c.description}")
            if c.message:
                print(f"         {c.message}")
        print()
        if self.all_passed:
            print("  All checks passed.")
        else:
            fails = self.blocking_failures
            print(f"  {len(fails)} check(s) FAILED — 실행 거부.")
        print("=" * 60)


def check_v1_connectivity(config: Phase11Config, pipeline: str) -> CheckResult:
    """V-1: KG·VDB 연결 가능 여부. Spec §4.1."""
    errors = []

    # Neo4j 연결 (KG Task가 있는 모든 파이프라인)
    driver = None
    primary_error = None
    try:
        from neo4j import GraphDatabase
        driver = GraphDatabase.driver(
            config.neo4j_uri,
            auth=(config.neo4j_user, config.neo4j_password),
        )
        driver.verify_connectivity()
    except Exception as e:
        errors.append(f"Neo4j 연결 실패: {e}")
    except BaseException as error:
        primary_error = error
        raise
    finally:
        if driver is not None:
            try:
                driver.close()
            except BaseException as error:
                if primary_error is None:
                    if not isinstance(error, Exception):
                        raise
                    errors.append(f"Neo4j 정리 실패: {error}")

    # Qdrant 연결 (VDB Task가 있는 모든 파이프라인)
    client = None
    primary_error = None
    try:
        from qdrant_client import QdrantClient
        client = QdrantClient(host=config.qdrant_host, port=config.qdrant_port,
                              check_compatibility=False)
        client.get_collections()
    except Exception as e:
        errors.append(f"Qdrant 연결 실패: {e}")
    except BaseException as error:
        primary_error = error
        raise
    finally:
        if client is not None:
            try:
                client.close()
            except BaseException as error:
                if primary_error is None:
                    if not isinstance(error, Exception):
                        raise
                    errors.append(f"Qdrant 정리 실패: {error}")

    if errors:
        return CheckResult(
            check_id="V-1",
            passed=False,
            description="KG·VDB 연결 확인",
            message=" / ".join(errors),
        )
    return CheckResult(
        check_id="V-1", passed=True,
        description="KG·VDB 연결 확인",
    )


def check_v2_params(
    config: Phase11Config,
    pipeline: str,
    targets: list[str] | None = None,
) -> CheckResult:
    """V-2: 실행 파라미터 유효성. Spec §4.1."""
    if pipeline not in ("ts", "cr", "tr"):
        return CheckResult(
            check_id="V-2", passed=False,
            description="실행 파라미터 유효성",
            message=f"알 수 없는 파이프라인: {pipeline}",
        )
    if targets is None:
        return CheckResult(
            check_id="V-2", passed=True,
            description="실행 파라미터 유효성",
            message="전체 대상 실행 (파라미터 생략)",
        )
    if not isinstance(targets, list) or any(not isinstance(t, str) or not t for t in targets):
        return CheckResult(
            check_id="V-2", passed=False,
            description="실행 파라미터 유효성",
            message="대상은 비어 있지 않은 문자열의 목록이어야 합니다.",
        )

    invalid = []
    if pipeline == "ts":
        for t in targets:
            ok, reason = config.validate_spec_number(t)
            if not ok:
                invalid.append(reason)
    elif pipeline == "cr":
        for t in targets:
            ok, reason = config.base.validate_meeting_id(t)
            if not ok:
                invalid.append(reason)
    # TR: 형식만 검사 (숫자.숫자 뒤에 -숫자 묶음이 0개 이상. 예: 38.716-01-01)
    elif pipeline == "tr":
        import re
        for t in targets:
            if not re.fullmatch(r'\d+\.\d+(-\d+)*', t):
                invalid.append(f"잘못된 TR 번호 형식: {t}. 예: 38.799")

    if invalid:
        return CheckResult(
            check_id="V-2", passed=False,
            description="실행 파라미터 유효성",
            message=" / ".join(invalid),
        )
    return CheckResult(
        check_id="V-2", passed=True,
        description="실행 파라미터 유효성",
    )


def check_v3_prerequisite_task(
    state: Phase11StateManager,
    pipeline: str,
    target: str,
    task_num: int,
) -> CheckResult:
    """V-3: 선행 Task 완료 여부. Spec §4.1.

    Task 단독 실행 시 해당 대상의 선행 Task가 완료되었는지 확인.
    예: TS-2 실행 시 해당 specNumber의 TS-1 완료 필요.
    """
    if task_num <= 1:
        return CheckResult(
            check_id="V-3", passed=True,
            description="선행 Task 완료 여부",
            message="첫 번째 Task — 선행 조건 없음",
        )

    prev_task = task_num - 1
    if pipeline == "ts":
        completed = state.is_ts_task_completed(target, prev_task)
    elif pipeline == "cr":
        completed = state.is_cr_task_completed(target, prev_task)
    elif pipeline == "tr":
        completed = state.is_tr_task_completed(target, prev_task)
    else:
        completed = False

    if not completed:
        return CheckResult(
            check_id="V-3", passed=False,
            description="선행 Task 완료 여부",
            message=f"{target}: Task {prev_task} 미완료. Task {task_num} 실행 불가.",
        )
    return CheckResult(
        check_id="V-3", passed=True,
        description="선행 Task 완료 여부",
    )


def check_v4_pipeline_dependency(
    state: Phase11StateManager,
    pipeline: str,
    config: Phase11Config | None = None,
) -> CheckResult:
    """V-4: 파이프라인 간 선행 조건. Spec §4.1.

    CR: Task TS-1 완료 필요 (Section 노드 존재해야 modifiesSection 가능)
    TR: Task TS-1 완료 필요 (impactsSection 대상 Section 존재)
    """
    if pipeline == "ts":
        return CheckResult(
            check_id="V-4", passed=True,
            description="파이프라인 간 선행 조건",
            message="TS 파이프라인 — 선행 조건 없음",
        )

    if pipeline in ("cr", "tr"):
        if not state.has_any_ts_completed():
            return CheckResult(
                check_id="V-4", passed=False,
                description="파이프라인 간 선행 조건",
                message="TS-1 완료된 TS가 없음. TS 파이프라인을 먼저 실행하세요.",
            )

    # CR: Phase-10 완료도 확인 (CR TDoc 노드 존재 필요)
    if pipeline == "cr":
        try:
            # 해당 WG의 Phase-10 처리 이력을 확인한다.
            if config is not None:
                p10_state = Phase10StateManager(state_path=config.phase10_state_path)
            else:
                p10_state = Phase10StateManager()
            processed = p10_state.get_processed_meetings()
            if not processed:
                return CheckResult(
                    check_id="V-4", passed=False,
                    description="파이프라인 간 선행 조건",
                    message="Phase-10 처리 완료된 회의가 없음. Meeting 파이프라인을 먼저 실행하세요.",
                )
        except Exception as exc:
            return CheckResult(
                check_id="V-4", passed=False,
                description="파이프라인 간 선행 조건",
                message=f"Phase-10 처리 상태를 확인할 수 없음: {exc}",
            )

    return CheckResult(
        check_id="V-4", passed=True,
        description="파이프라인 간 선행 조건",
    )


def check_v5_embedding_space(
    config: Phase11Config,
    pipeline: str,
    task_num: int | None = None,
    timeout: float = 15.0,
) -> CheckResult:
    """V-5: 컬렉션의 실제 벡터 차원과 등록된 인코더 차원을 비교한다. Spec §4.1.

    embedding_registry에서 선택 컬렉션의 인코더 dim을 읽고, Qdrant 응답의
    config.params.vectors.size와 비교한다. 상태 파일에 저장된 값은 사용하지 않는다.
    이 검사는 차원 불일치를 검출하며, 차원이 같은 다른 모델의 벡터까지 구분하지는 않는다.

    task_num이 None(전체 실행·--auto) 또는 2일 때 검사한다. TS-2·CR-2·TR-2 이외의
    단독 Task에서는 조회를 생략한다. 파이프라인·컬렉션 선언 오류, 연결·응답 오류,
    단일 벡터 차원 해석 실패와 차원 불일치는 실패로 반환한다.

    컬렉션이 없는 HTTP 404는 생성 전 상태로 허용하고 비교를 생략했음을 기록한다.
    TS-2·TR-2 및 CR-2가 호출하는 Phase-8 적재기는 등록된 차원으로 컬렉션을 생성한다.
    """
    description = "VDB 컬렉션 차원 = 선언된 인코더 차원"
    if task_num is not None and task_num != 2:
        return CheckResult(
            check_id="V-5", passed=True, description=description,
            message=f"Task {task_num} — VDB 적재가 없어 재지 않음",
        )

    name = {
        "ts": config.ts_collection,
        "cr": config.cr_collection,
        "tr": config.tr_collection,
    }.get(pipeline)
    if name is None:
        return CheckResult(
            check_id="V-5", passed=False, description=description,
            message=f"알 수 없는 파이프라인: {pipeline}",
        )
    try:
        enc = encoder_for(name)
    except ValueError as e:
        return CheckResult(
            check_id="V-5", passed=False, description=description,
            message=f"선언 없음 — {e}",
        )

    base = qdrant_http_url(config.qdrant_host, config.qdrant_port)
    url = f"{base}/collections/{urllib.parse.quote(name, safe='')}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return CheckResult(
                check_id="V-5", passed=True, description=description,
                message=(
                    f"{name} 컬렉션이 {base} 에 없음 — 견줄 실제 차원이 없어 재지 못함. "
                    f"선언된 인코더는 {enc.key} (dim {enc.dim})"
                ),
            )
        return CheckResult(
            check_id="V-5", passed=False, description=description,
            message=f"Qdrant 가 {name} 조회에 HTTP {e.code} 를 돌려줌",
        )
    except (urllib.error.URLError, OSError) as e:
        return CheckResult(
            check_id="V-5", passed=False, description=description,
            message=f"Qdrant({base}) 에 닿지 못함 — {e}",
        )
    except ValueError as e:
        return CheckResult(
            check_id="V-5", passed=False, description=description,
            message=f"Qdrant 의 {name} 응답을 JSON 으로 읽지 못함 — {e}",
        )

    try:
        vectors = (body.get("result") or {}).get("config", {}).get("params", {}).get("vectors")
    except (AttributeError, TypeError):
        vectors = None
    if not (isinstance(vectors, dict) and "size" in vectors):
        return CheckResult(
            check_id="V-5", passed=False, description=description,
            message=(
                f"{name} 의 vectors 설정이 단일 벡터가 아니어서 차원을 읽을 수 없음 "
                f"(vectors={vectors!r})"
            ),
        )
    try:
        raw_size = vectors["size"]
        if type(raw_size) is not int:
            raise ValueError("정수 차원 아님")
        size = int(raw_size)
        if size <= 0:
            raise ValueError("양수 차원 아님")
    except (TypeError, ValueError) as e:
        return CheckResult(
            check_id="V-5", passed=False, description=description,
            message=f"{name} 의 벡터 차원을 읽을 수 없음 — {e}",
        )
    if size != enc.dim:
        return CheckResult(
            check_id="V-5", passed=False, description=description,
            message=f"{name} 의 실제 차원 {size} ≠ 선언된 인코더 {enc.key} 의 차원 {enc.dim}",
        )
    return CheckResult(
        check_id="V-5", passed=True, description=description,
        message=f"{name}: 실제 차원 {size} = 선언된 인코더 {enc.key} 의 차원 {enc.dim}",
    )


def check_v6_tr_impact_csv(
    config: Phase11Config,
    pipeline: str,
) -> CheckResult:
    """V-6: TRImpact CSV 존재 여부. Spec §4.1.

    TR 파이프라인 실행 시만 검사.
    """
    if pipeline != "tr":
        return CheckResult(
            check_id="V-6", passed=True,
            description="TRImpact CSV 존재",
            message=f"{pipeline.upper()} 파이프라인 — 검사 불필요",
        )

    if not config.tr_impact_csv.is_file():
        return CheckResult(
            check_id="V-6", passed=False,
            description="TRImpact CSV 존재",
            message=f"파일 없음: {config.tr_impact_csv}",
        )
    return CheckResult(
        check_id="V-6", passed=True,
        description="TRImpact CSV 존재",
    )


def check_v7_ftp_portal(
    config: Phase11Config,
    pipeline: str,
    task_num: int | None = None,
) -> CheckResult:
    """V-7: FTP/Portal 접근 가능 여부. Spec §4.1.

    수집 Task (task_num == 0 또는 전체 파이프라인 실행) 시만 검사.
    TS-0/TR-0: FTP 접근 확인 (FTPScanner.check_connectivity).
    CR-0: 설정한 Portal 크롤러 파일과 TSG FTP 접근 확인.
    """
    # 수집 Task가 아니면 검사 불필요
    if task_num is not None and task_num != 0:
        return CheckResult(
            check_id="V-7", passed=True,
            description="FTP/Portal 접근 가능",
            message=f"Task {task_num} — 수집이 아니므로 검사 불필요",
        )

    if pipeline in ("ts", "tr"):
        errors = []
        scanner = None
        primary_error = None
        try:
            from core.ftp_scanner import FTPScanner
            scanner = FTPScanner(
                ftp_root_url=config.ftp_root_url,
                timeout=config.ftp_timeout,
                verify_ssl=config.ftp_verify_ssl,
            )
            if not scanner.check_connectivity():
                errors.append(f"FTP 접근 불가: {config.ftp_root_url}")
        except Exception as e:
            errors.append(f"FTP 접근 확인 실패: {e}")
        except BaseException as error:
            primary_error = error
            raise
        finally:
            if scanner is not None:
                try:
                    scanner.close()
                except BaseException as error:
                    if primary_error is None:
                        if not isinstance(error, Exception):
                            raise
                        errors.append(f"FTP 정리 실패: {error}")

        if errors:
            return CheckResult(
                check_id="V-7", passed=False,
                description="FTP/Portal 접근 가능",
                message=" / ".join(errors),
            )

    elif pipeline == "cr":
        errors = []
        downloader = None
        primary_error = None
        try:
            from tasks.cr_collect import TSGDownloader
            # CR-0이 첫 실행에서 CSV를 생성하므로 수집기의 준비 상태를 확인한다.
            if not config.cr_crawler_script.is_file():
                errors.append(f"CR 크롤러 파일 없음: {config.cr_crawler_script}")
            # TSG FTP 접근 확인
            downloader = TSGDownloader(
                tsg_ftp_url=config.cr_tsg_ftp_url,
                timeout=config.ftp_timeout,
                verify_ssl=config.ftp_verify_ssl,
            )
            if not downloader.check_tsg_ftp_connectivity():
                errors.append(f"TSG FTP 접근 불가: {config.cr_tsg_ftp_url}")
        except Exception as e:
            errors.append(f"접근 확인 실패: {e}")
        except BaseException as error:
            primary_error = error
            raise
        finally:
            if downloader is not None:
                try:
                    downloader.close()
                except BaseException as error:
                    if primary_error is None:
                        if not isinstance(error, Exception):
                            raise
                        errors.append(f"TSG FTP 정리 실패: {error}")

        if errors:
            return CheckResult(
                check_id="V-7", passed=False,
                description="CR 수집기 준비 및 TSG FTP 접근 가능",
                message=" / ".join(errors),
            )

    return CheckResult(
        check_id="V-7", passed=True,
        description="FTP/Portal 접근 가능",
    )


def run_pre_checks(
    config: Phase11Config,
    state: Phase11StateManager,
    pipeline: str,
    targets: list[str] | None = None,
    task_num: int | None = None,
) -> PreCheckReport:
    """V-0~V-7 사전 검증 실행.

    Args:
        config: Phase-11 설정
        state: Phase-11 상태 관리자
        pipeline: "ts" | "cr" | "tr"
        targets: 대상 목록 (None이면 전체)
        task_num: 단독 실행 Task 번호 (None이면 전체 파이프라인)

    Returns:
        PreCheckReport: 전체 검사 결과
    """
    report = PreCheckReport()

    # V-0: 조회·삭제·하위 적재가 같은 대상인지 연결 전에 확인한다.
    errors = phase11_target_errors(config, pipeline, task_num, targets=targets)
    report.checks.append(CheckResult(
        check_id="V-0", passed=not errors, description="하위 적재기 DB 대상 일치",
        message=" / ".join(errors),
    ))
    if errors:
        return report

    # V-2: 잘못된 대상은 외부 연결 전에 거부한다.
    params = check_v2_params(config, pipeline, targets)
    report.checks.append(params)
    if not params.passed:
        return report

    # V-1: 연결 확인
    report.checks.append(check_v1_connectivity(config, pipeline))

    # V-3: 선행 Task (Task 단독 실행 시)
    if task_num is not None and targets:
        for t in targets:
            report.checks.append(
                check_v3_prerequisite_task(state, pipeline, t, task_num)
            )

    # V-4: 파이프라인 간 선행 조건
    report.checks.append(check_v4_pipeline_dependency(state, pipeline, config))

    # V-5: VDB 적재 대상 컬렉션의 실제 차원
    report.checks.append(check_v5_embedding_space(config, pipeline, task_num))

    # V-6: TR Impact CSV
    report.checks.append(check_v6_tr_impact_csv(config, pipeline))

    # V-7: FTP/Portal 접근 (수집 Task 시)
    report.checks.append(check_v7_ftp_portal(config, pipeline, task_num))

    return report
