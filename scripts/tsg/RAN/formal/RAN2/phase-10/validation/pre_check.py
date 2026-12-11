#!/usr/bin/env python3
"""
Phase-10 사전 검사 모듈. Spec §4.1 V-1 · V-4 구현.

V-1: KG(Neo4j)·VDB(Qdrant) 연결 가능 여부 확인.
파이프라인 실행 전 필수 검사. 연결 실패 시 실행 거부.

V-4: Task 4 가 벡터를 싣는 tdoc 컬렉션의 실제 차원이 그 컬렉션에 선언된 인코더의
차원과 같은지 확인. Task 4 가 들어 있는 실행에서만 부른다.

Spec: docs/tsg/RAN/formal/RAN2/phase-10/design-spec/new_meeting_update.md §4.1.
Ontology: WG의 KG·VDB 연결 대상과 선언된 인코더 차원을 대조한다.
Cycle: 연결 확인 → 컬렉션 설정 조회 → 차원 대조 → 실행 허용 여부.
배경: HTTP 오류 응답도 연결 확인에 사용한 자원으로 정리한다.
사용: MeetingPipeline.validate에서 선택한 Task의 사전 조건을 확인한다.
LLM: 연결 상태와 차원은 실제 응답·인코더 레지스트리로 판정한다.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from neo4j import GraphDatabase
from qdrant_client import QdrantClient

import sys
from pathlib import Path

PHASE10_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PHASE10_DIR))

from core.config_loader import PROJECT_ROOT, PipelineConfig  # noqa: E402

# 컬렉션 → 인코더 선언의 정본은 scripts/common/common/embedding_registry.py 한 곳이다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.embedding_registry import encoder_for  # noqa: E402

logger = logging.getLogger(__name__)


@dataclass
class PreCheckResult:
    """V-1 검사 결과."""
    neo4j_ok: bool
    qdrant_ok: bool
    neo4j_error: str = ""
    qdrant_error: str = ""

    @property
    def all_ok(self) -> bool:
        return self.neo4j_ok and self.qdrant_ok


def check_neo4j(config: PipelineConfig) -> tuple[bool, str]:
    """Neo4j 연결 확인. Cypher `RETURN 1` 실행."""
    driver = None
    outcome = (False, "")
    primary_error = None
    try:
        driver = GraphDatabase.driver(
            config.neo4j_uri,
            auth=(config.neo4j_user, config.neo4j_password),
        )
        with driver.session(database=config.neo4j_database,
                            default_access_mode="READ") as session:
            record = session.execute_read(lambda tx: tx.run("RETURN 1 AS n").single())
            if record and record["n"] == 1:
                outcome = (True, "")
            else:
                outcome = (False, "RETURN 1 실행 실패: 예상 결과 없음")
    except Exception as e:
        outcome = (False, f"Neo4j 연결 실패: {e}")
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
                    detail = f"Neo4j 정리 실패: {error}"
                    outcome = (False, f"{outcome[1]}; {detail}" if outcome[1] else detail)
    return outcome


def check_qdrant(config: PipelineConfig) -> tuple[bool, str]:
    """Qdrant 연결 확인. get_collections() 호출."""
    client = None
    outcome = (False, "")
    primary_error = None
    try:
        client = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port,
        )
        client.get_collections()
        outcome = (True, "")
    except Exception as e:
        outcome = (False, f"Qdrant 연결 실패: {e}")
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
                    detail = f"Qdrant 정리 실패: {error}"
                    outcome = (False, f"{outcome[1]}; {detail}" if outcome[1] else detail)
    return outcome


def check_embedding_space(config: PipelineConfig,
                          timeout: float = 15.0) -> tuple[bool, str]:
    """V-4 검사. Task 4 의 적재 대상 컬렉션 차원을 선언된 인코더 차원과 견준다.

    견주는 두 값은 모두 지금의 실물이다. 하나는 `embedding_registry` 가 config 의
    `qdrant.collections.tdoc_chunks` 이름에 선언한 인코더의 `dim`, 다른 하나는 Qdrant 가
    그 컬렉션에 대해 돌려주는 `config.params.vectors.size` 다.

    차원이 같다는 것은 같은 모델이라는 증거가 아니다. 차원이 같은 다른 모델로 지은
    벡터는 이 검사로 가려지지 않는다. 이 검사가 막는 것은 차원이 다른 벡터를 한
    컬렉션에 섞어 싣는 일이다.

    판정:
      - 컬렉션 이름이 레지스트리에 선언되지 않음 → 실패
      - Qdrant 에 닿지 못함 → 실패
      - 컬렉션이 없음(HTTP 404) → 통과. 견줄 실제 차원이 없다는 것을 로그에 남긴다.
        Phase-6 `02_load_qdrant.py` 는 없는 컬렉션을 선언된 인코더 차원으로 만든다.
      - 단일 벡터 설정이 아니어서 차원을 읽을 수 없음 → 실패
      - 차원 불일치 → 실패

    Returns: (ok, reason)
    """
    name = config.qdrant_tdoc_collection
    try:
        enc = encoder_for(name)
    except ValueError as e:
        return False, f"V-4 실패: 선언 없음 — {e}"

    base = f"http://{config.qdrant_host}:{config.qdrant_port}"
    url = f"{base}/collections/{urllib.parse.quote(name, safe='')}"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            body = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        with e:
            if e.code == 404:
                logger.info(
                    "[V-4] %s 컬렉션이 %s 에 없음 — 견줄 실제 차원이 없어 재지 못함. "
                    "선언된 인코더는 %s (dim %d). 통과.",
                    name, base, enc.key, enc.dim)
                return True, ""
            return False, f"V-4 실패: Qdrant 가 {name} 조회에 HTTP {e.code} 를 돌려줌"
    except (urllib.error.URLError, OSError) as e:
        return False, f"V-4 실패: Qdrant({base}) 에 닿지 못함 — {e}"
    except ValueError as e:
        return False, f"V-4 실패: Qdrant 의 {name} 응답을 JSON 으로 읽지 못함 — {e}"

    params = body
    for field in ("result", "config", "params"):
        params = params.get(field) if isinstance(params, dict) else None
    vectors = params.get("vectors") if isinstance(params, dict) else None
    if not (isinstance(vectors, dict) and "size" in vectors):
        return False, (
            f"V-4 실패: {name} 의 vectors 설정이 단일 벡터가 아니어서 차원을 읽을 수 없음 "
            f"(vectors={vectors!r})")
    size = vectors["size"]
    if type(size) is not int or size <= 0:
        return False, f"V-4 실패: {name} 의 차원이 양의 정수가 아님"
    if size != enc.dim:
        return False, (
            f"V-4 실패: {name} 의 실제 차원 {size} ≠ 선언된 인코더 "
            f"{enc.key} 의 차원 {enc.dim}")
    logger.info("[V-4] %s: 실제 차원 %d = 선언된 인코더 %s 의 차원 %d",
                name, size, enc.key, enc.dim)
    return True, ""


def run_pre_check(config: PipelineConfig, skip_connections: bool = False) -> PreCheckResult:
    """V-1 사전 검사 실행.

    Args:
        config: 파이프라인 설정.
        skip_connections: True이면 연결 확인 건너뜀 (검증 모드 옵션 — step5_orchestrator-validation.md 'Spec 대응' 의 §4.1 검증 모드 행).
    """
    if skip_connections:
        logger.info("[V-1] 연결 확인 건너뜀 (검증 모드)")
        return PreCheckResult(neo4j_ok=True, qdrant_ok=True)

    logger.info("[V-1] KG·VDB 연결 확인")

    neo4j_ok, neo4j_err = check_neo4j(config)
    if neo4j_ok:
        logger.info("  Neo4j: OK (%s)", config.neo4j_uri)
    else:
        logger.error("  Neo4j: FAIL — %s", neo4j_err)

    qdrant_ok, qdrant_err = check_qdrant(config)
    if qdrant_ok:
        logger.info("  Qdrant: OK (%s:%d)", config.qdrant_host, config.qdrant_port)
    else:
        logger.error("  Qdrant: FAIL — %s", qdrant_err)

    return PreCheckResult(
        neo4j_ok=neo4j_ok,
        qdrant_ok=qdrant_ok,
        neo4j_error=neo4j_err,
        qdrant_error=qdrant_err,
    )
