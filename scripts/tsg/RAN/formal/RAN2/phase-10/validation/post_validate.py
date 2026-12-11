#!/usr/bin/env python3
"""
Phase-10 사후 검증 모듈. Spec §5.3 CQ 구현.

파이프라인 실행 후 KG(Neo4j)·VDB(Qdrant) 상태를 확인하는 검증 쿼리.

Spec: docs/tsg/RAN/formal/RAN2/phase-10/design-spec/new_meeting_update.md §5.3.
Ontology: 회의·TDoc·결의와 청크의 연결 키·메타데이터를 검증한다.
Cycle: KG 조회 → VDB 조회 → 문서 번호 차이 분류 → CQ 리포트.
배경: 조회 응답의 식별자 형식과 오류 발생 시 클라이언트 종료를 확인한다.
사용: MeetingPipeline의 사후 CQ와 validate-only 모드에서 호출한다.
LLM: CQ 결과는 조회 응답과 로컬 파싱 근거로 판정한다.
"""

import io
import json
import logging
from dataclasses import dataclass, field

from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchAny

import sys
from pathlib import Path

PHASE10_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PHASE10_DIR))

from core.config_loader import (  # noqa: E402
    PipelineConfig,
    meeting_id_to_ftp_folder,
    parsed_meeting_dir_names,
)

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.qdrant_generation import check_scroll_progress  # noqa: E402

logger = logging.getLogger(__name__)


def _parser_scope_module(wg: str):
    """Phase-6 파서 모듈과 불러오기 오류 사유를 반환한다.
    문서 선택·허용 확장자는 실제 파서의 함수를 사용한다. 과거 검증기는 .docx만
    세고 파서는 .docx·.docm을 읽어 docm 전용 폴더 69건을 파서범위밖으로
    잘못 분류했다. 불러오기에 실패하면 규칙을 추정하지 않고 분류 불가로 기록한다."""
    src = (PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-6"
           / "tdoc-parser" / "03_parse_full_scope.py")
    if not src.is_file():
        return None, f"파서 소스 부재: {src}"
    import importlib.util
    saved_path = sys.path[:]
    try:
        spec = importlib.util.spec_from_file_location(f"_p6_scope_{wg}", src)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod, ""
    except Exception as e:  # noqa: BLE001 — 호출자가 반환된 오류 사유를 기록한다
        return None, f"{type(e).__name__}: {e}"
    finally:
        # 파서 모듈은 임포트 시 해당 디렉토리를 sys.path 맨 앞에 추가한다.
        # 검사 후 원래 sys.path를 복원한다.
        sys.path[:] = saved_path


def _unconverted_verdict(tdoc_dir: Path) -> str:
    """디렉토리의 .doc·.rtf를 검사해 미변환 사유를 반환한다.
    0바이트 파일, DRM 표시, 그 외 변환 실패를 구분한다. 해당 확장자의 파일이
    없으면 빈 문자열이다. 상태 기록 대신 현재 파일 앞 512바이트로 분류한다."""
    docs = [f for f in tdoc_dir.iterdir()
            if f.is_file() and f.suffix.lower() in {".doc", ".rtf"}]
    if not docs:
        return ""
    for f in docs:
        try:
            with f.open("rb") as stream:
                head = stream.read(512)
        except OSError:
            continue
        if not head:
            return "미변환(0바이트)"
        if b"NASCA" in head or head.startswith(b"%TSD-"):
            return "미변환(DRM 포장)"
    return "미변환(변환 실패)"


_OLE_MAGIC = bytes.fromhex("d0cf11e0a1b11ae1")


def _unreadable_verdict(docx: Path) -> str:
    """파일 바이트를 검사해 ZIP 형식이 아닌 파일의 분류 문자열을 반환한다.

    ZIP 형식이면 빈 문자열을 반환한다. 그 외에는 빈 파일, OLE 문서의 암호화 표시,
    Word 97-2003 형식, DRM 표시, 기타 형식을 구분한다. 읽기에 실패하면 빈 문자열이다.
    `.docx` 확장자라도 `NASCA` 또는 `%TSD-` 표시가 있으면 DRM 파일로 분류한다.
    파서는 ZIP 형식이 아닌 파일을 거부하므로 빈 본문 산출물과 구분한다.
    """
    import zipfile
    try:
        if zipfile.is_zipfile(docx):
            return ""
        with docx.open("rb") as stream:
            head = stream.read(512)
            if not head:
                return "읽기불가(0바이트)"
            if head[:8] == _OLE_MAGIC:
                marker = "EncryptedPackage".encode("utf-16-le")
                tail = b""
                block = head
                while block:
                    window = tail + block
                    if marker in window:
                        return "읽기불가(IRM 암호화)"
                    tail = window[-(len(marker) - 1):]
                    block = stream.read(io.DEFAULT_BUFFER_SIZE)
                return "미변환(.docx 이름의 Word 97-2003)"
            if b"NASCA" in head or head.startswith(b"%TSD-"):
                return "읽기불가(DRM 래퍼)"
    except OSError:
        return ""
    return "읽기불가(ZIP 아님)"


@dataclass
class CQResult:
    """개별 CQ 결과."""
    cq_id: str
    description: str
    passed: bool
    detail: str = ""
    value: int | str | None = None


@dataclass
class ValidationReport:
    """§5.3 전체 검증 리포트."""
    meeting_id: str
    results: list[CQResult] = field(default_factory=list)

    @property
    def pass_count(self) -> int:
        return sum(1 for r in self.results if r.passed)

    @property
    def fail_count(self) -> int:
        return sum(1 for r in self.results if not r.passed)

    @property
    def all_passed(self) -> bool:
        return bool(self.results) and all(r.passed for r in self.results)

    def summary(self) -> str:
        lines = [f"=== CQ 검증 결과: {self.meeting_id} ==="]
        lines.append(f"총 {len(self.results)}건: {self.pass_count} PASS / {self.fail_count} FAIL")
        for r in self.results:
            status = "PASS" if r.passed else "FAIL"
            val = f" ({r.value})" if r.value is not None else ""
            lines.append(f"  [{status}] {r.cq_id}: {r.description}{val}")
            if r.detail and not r.passed:
                lines.append(f"         → {r.detail}")
        return "\n".join(lines)


class PostValidator:
    """§5.3 CQ 검증 쿼리 실행기."""

    def __init__(self, config: PipelineConfig, meeting_id: str):
        self._config = config
        self._meeting_id = meeting_id
        self._driver = None
        self._qdrant = None
        self._vdb_names: list[str] | None = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def _get_neo4j(self):
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                self._config.neo4j_uri,
                auth=(self._config.neo4j_user, self._config.neo4j_password),
            )
        return self._driver

    def _get_qdrant(self):
        if self._qdrant is None:
            self._qdrant = QdrantClient(
                host=self._config.qdrant_host,
                port=self._config.qdrant_port,
            )
        return self._qdrant

    def _cypher(self, query: str, **params) -> list:
        """Cypher 쿼리 실행."""
        driver = self._get_neo4j()
        with driver.session(database=self._config.neo4j_database,
                            default_access_mode="READ") as session:
            return session.execute_read(
                lambda tx: [dict(record) for record in tx.run(query, **params)])

    def close(self):
        driver, self._driver = self._driver, None
        qdrant, self._qdrant = self._qdrant, None
        try:
            if driver is not None:
                driver.close()
        finally:
            if qdrant is not None:
                qdrant.close()

    # === KG 검증 (CQ-K1 ~ CQ-K6) ===

    def _cq_k1(self) -> CQResult:
        """CQ-K1: 대상 회의 Meeting 노드 존재 확인."""
        records = self._cypher(
            "MATCH (m:Meeting {canonicalMeetingNumber: $mid}) RETURN count(m) AS cnt",
            mid=self._meeting_id,
        )
        cnt = records[0]["cnt"] if records else 0
        return CQResult(
            cq_id="CQ-K1",
            description="Meeting 노드 존재",
            passed=cnt == 1,
            value=cnt,
            detail="" if cnt == 1 else f"Meeting 노드 {cnt}개 (기대: 1)",
        )

    def _cq_k2(self) -> CQResult:
        """CQ-K2: 대상 회의 TDoc 수 확인."""
        records = self._cypher(
            """
            MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {canonicalMeetingNumber: $mid})
            RETURN count(t) AS cnt
            """,
            mid=self._meeting_id,
        )
        cnt = records[0]["cnt"] if records else 0
        return CQResult(
            cq_id="CQ-K2",
            description="TDoc 수",
            passed=cnt > 0,
            value=cnt,
            detail="" if cnt > 0 else "TDoc 0건 (기대: > 0)",
        )

    def _cq_k3(self) -> CQResult:
        """CQ-K3: 대상 회의 Resolution 수와 의장보고서 상태를 확인한다.
        Meeting이 없으면 FAIL, 보고서 상태가 draft이면 N/A로 처리하며 passed=True를
        반환한다. 그 외에는 Resolution이 1건 이상이어야 통과한다. 0건이면 현재
        보고서 태그와 Report 디렉토리의 파일 목록을 상세 사유에 기록한다."""
        records = self._cypher(
            """
            MATCH (m:Meeting {canonicalMeetingNumber: $mid})
            OPTIONAL MATCH (r)-[:MADE_AT]->(m)
            WHERE r:Agreement OR r:Conclusion OR r:WorkingAssumption
            RETURN count(r) AS cnt, m._chairman_report_status AS status
            """,
            mid=self._meeting_id,
        )
        if not records:
            return CQResult(cq_id="CQ-K3", description="Resolution 수",
                            passed=False, value=0, detail="Meeting 노드 없음")
        cnt = records[0]["cnt"]
        status = records[0]["status"]
        if status == "draft":
            return CQResult(
                cq_id="CQ-K3",
                description="Resolution 수 (chairman report draft, N/A)",
                passed=True,
                value=cnt,
                detail=f"N/A: 3GPP 가 확정 의장보고서를 발행하지 않았습니다 (draft 에서 추출 {cnt}건)",
            )
        if cnt > 0:
            return CQResult(cq_id="CQ-K3", description="Resolution 수",
                            passed=True, value=cnt)
        return CQResult(
            cq_id="CQ-K3",
            description="Resolution 수",
            passed=False,
            value=cnt,
            detail=(f"Resolution 0건 (기대: > 0) · 의장보고서 태깅={status or '없음'} · "
                    f"{self._report_tree_evidence()}"),
        )

    def _report_tree_evidence(self) -> str:
        """대상 회의의 Report 또는 Reports 아래 파일을 재귀 검색해 경로 목록을 반환한다.
        경로 목록을 생략하지 않으며 디렉토리 부재·빈 디렉토리도 구분한다."""
        folder = meeting_id_to_ftp_folder(self._meeting_id, self._config.derived_dir)
        base = self._config.derived_dir / folder
        for name in ("Report", "Reports"):
            d = base / name
            if not d.is_dir():
                continue
            # Report/<문서이름>/<파일> 구조의 파일도 찾도록 재귀 검색한다.
            # 최상위 파일만 검사하면 하위 디렉토리의 보고서가 목록에서 누락된다.
            names = sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file())
            return f"{name}/ 파일 없음" if not names else f"{name}/ {len(names)}건: {names}"
        return f"Report 트리 부재: {base}"

    def _cq_k4(self) -> CQResult:
        """CQ-K4: _presentedAt가 대상 회의 ID인 TDoc의 PRESENTED_AT 연결을 검사한다.

        _presentedAt는 Meeting.id와 같은 형식의 원본 회의 참조다. 확인된 적재 산출물은
        Tdoc.meetingId 보유 0건이므로 후보 선택에 _presentedAt를 사용한다.
        후보 중 대상 회의로 PRESENTED_AT 관계가 없는 건을 unlinked로 센다.
        """
        records = self._cypher(
            """
            MATCH (m:Meeting {canonicalMeetingNumber: $mid})
            WITH collect(m.id) AS meeting_ids
            OPTIONAL MATCH (t:Tdoc) WHERE t._presentedAt IN meeting_ids
            WITH t WHERE t IS NOT NULL
            RETURN
              count(t) AS candidates,
              sum(CASE WHEN (t)-[:PRESENTED_AT]->(:Meeting {canonicalMeetingNumber: $mid}) THEN 1 ELSE 0 END) AS linked,
              sum(CASE WHEN (t)-[:PRESENTED_AT]->(:Meeting {canonicalMeetingNumber: $mid}) THEN 0 ELSE 1 END) AS unlinked
            """,
            mid=self._meeting_id,
        )
        candidates = records[0]["candidates"] if records else 0
        linked = records[0]["linked"] if records else 0
        unlinked = records[0]["unlinked"] if records else 0
        return CQResult(
            cq_id="CQ-K4",
            description="TDoc→Meeting 관계 무결성",
            passed=unlinked == 0,
            value=f"candidates={candidates}, linked={linked}, unlinked={unlinked}",
            detail="" if unlinked == 0 else f"_presentedAt가 이 회의를 가리키나 PRESENTED_AT 미연결 TDoc {unlinked}건",
        )

    def _cq_k5(self) -> CQResult:
        """CQ-K5: TDoc 중복 없음."""
        records = self._cypher(
            """
            MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {canonicalMeetingNumber: $mid})
            WITH t.tdocNumber AS tdocNum, count(*) AS cnt
            WHERE cnt > 1
            RETURN tdocNum, cnt
            """,
            mid=self._meeting_id,
        )
        dup_count = len(records)
        return CQResult(
            cq_id="CQ-K5",
            description="TDoc 중복 없음",
            passed=dup_count == 0,
            value=dup_count,
            detail="" if dup_count == 0 else f"중복 tdocNumber {dup_count}건",
        )

    def _cq_k6(self) -> CQResult:
        """CQ-K6: Resolution 중복 없음."""
        records = self._cypher(
            """
            MATCH (r)-[:MADE_AT]->(m:Meeting {canonicalMeetingNumber: $mid})
            WHERE r:Agreement OR r:Conclusion OR r:WorkingAssumption
            WITH r.resolutionId AS rid, count(*) AS cnt
            WHERE cnt > 1
            RETURN rid, cnt
            """,
            mid=self._meeting_id,
        )
        dup_count = len(records)
        return CQResult(
            cq_id="CQ-K6",
            description="Resolution 중복 없음",
            passed=dup_count == 0,
            value=dup_count,
            detail="" if dup_count == 0 else f"중복 resolutionId {dup_count}건",
        )

    # === KG 확장 검증 (CQ-K2a, CQ-K3a, CQ-K3b) ===

    def _cq_k2a(self) -> CQResult:
        """CQ-K2a: Phase-1 기타 노드 확인 (Spec §5.3).

        대상 회의 TDoc에서 파생된 Company·Contact·WorkItem·
        AgendaItem·Release·Spec 노드 적재 확인. 이 질의는 WorkingGroup 노드를 세지 않는다.
        """
        # 관계명은 TTL 스키마 기준: submittedBy→SUBMITTED_BY, hasContact→HAS_CONTACT,
        # belongsTo→BELONGS_TO(Tdoc→AgendaItem), targetRelease→TARGET_RELEASE,
        # relatedTo→RELATED_TO(Tdoc→WorkItem), modifies→MODIFIES(CR→Spec)
        records = self._cypher(
            """
            MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {canonicalMeetingNumber: $mid})
            OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(company:Company)
            OPTIONAL MATCH (t)-[:HAS_CONTACT]->(contact:Contact)
            OPTIONAL MATCH (t)-[:RELATED_TO]->(wi:WorkItem)
            OPTIONAL MATCH (t)-[:BELONGS_TO]->(ai:AgendaItem)
            OPTIONAL MATCH (t)-[:TARGET_RELEASE]->(rel:Release)
            OPTIONAL MATCH (t)-[:MODIFIES]->(spec:Spec)
            RETURN count(DISTINCT company) AS companies,
                   count(DISTINCT contact) AS contacts,
                   count(DISTINCT wi) AS workItems,
                   count(DISTINCT ai) AS agendaItems,
                   count(DISTINCT rel) AS releases,
                   count(DISTINCT spec) AS specs
            """,
            mid=self._meeting_id,
        )
        if not records:
            return CQResult(
                cq_id="CQ-K2a", description="Phase-1 기타 노드",
                passed=False, detail="쿼리 결과 없음",
            )

        r = records[0]
        total = sum(r[k] for k in r)
        return CQResult(
            cq_id="CQ-K2a",
            description="Phase-1 기타 노드",
            passed=total > 0,
            value=f"Company={r['companies']}, Contact={r['contacts']}, "
                  f"WorkItem={r['workItems']}, AgendaItem={r['agendaItems']}, "
                  f"Release={r['releases']}, Spec={r['specs']}",
            detail="" if total > 0 else "Phase-1 파생 노드 0건 (기대: > 0)",
        )

    def _cq_k3a(self) -> CQResult:
        """CQ-K3a: Summary·SessionNotes 확인. Spec §5.3 은 RAN2 에서 CQ-K3a 를 제외한다 — 코드는 실행하고 0건도 PASS 로 둔다.

        Meeting 노드에 PRESENTED_AT로 연결된 Summary·SessionNotes 노드 존재 확인.
        (Summary/SessionNotes는 TDoc 하위 타입으로 PRESENTED_AT→Meeting 경로 사용)
        """
        records = self._cypher(
            """
            MATCH (m:Meeting {canonicalMeetingNumber: $mid})
            OPTIONAL MATCH (s:Summary)-[:PRESENTED_AT]->(m)
            OPTIONAL MATCH (sn:SessionNotes)-[:PRESENTED_AT]->(m)
            RETURN count(DISTINCT s) AS summaries,
                   count(DISTINCT sn) AS sessionNotes
            """,
            mid=self._meeting_id,
        )
        if not records:
            return CQResult(
                cq_id="CQ-K3a", description="Summary·SessionNotes",
                passed=False, detail="쿼리 결과 없음",
            )

        r = records[0]
        return CQResult(
            cq_id="CQ-K3a",
            description="Summary·SessionNotes",
            passed=True,  # >= 0 허용 (해당 회의에 있는 경우)
            value=f"Summary={r['summaries']}, SessionNotes={r['sessionNotes']}",
        )

    def _cq_k3b(self) -> CQResult:
        """CQ-K3b: Embedded Content 확인. Spec §5.3 은 RAN2 에서 CQ-K3b 를 제외한다 — 코드는 실행하고 0건도 PASS 로 둔다.

        Figure·Table·Chart는 CONTAINED_IN→Meeting 직접 연결.
        (RAN1 Phase-2 03_load_embedded.py의 적재 패턴 기준 — RAN2 Phase-2 에는 이 적재기가 없다)
        """
        records = self._cypher(
            """
            MATCH (m:Meeting {canonicalMeetingNumber: $mid})
            OPTIONAL MATCH (fig:Figure)-[:CONTAINED_IN]->(m)
            OPTIONAL MATCH (tbl:Table)-[:CONTAINED_IN]->(m)
            OPTIONAL MATCH (chart:Chart)-[:CONTAINED_IN]->(m)
            RETURN count(DISTINCT fig) AS figures,
                   count(DISTINCT tbl) AS tables,
                   count(DISTINCT chart) AS charts
            """,
            mid=self._meeting_id,
        )
        if not records:
            return CQResult(
                cq_id="CQ-K3b", description="Embedded Content",
                passed=False, detail="쿼리 결과 없음",
            )

        r = records[0]
        return CQResult(
            cq_id="CQ-K3b",
            description="Embedded Content (Figure·Table·Chart)",
            passed=True,  # >= 0 허용 (해당 회의에 있는 경우)
            value=f"Figure={r['figures']}, Table={r['tables']}, Chart={r['charts']}",
        )

    # === VDB 검증 (CQ-V1 ~ CQ-V4) ===

    def _vdb_meeting_names(self) -> list[str]:
        """VDB의 meetingId 필터에 사용할 회의 이름 목록을 반환하고 캐시한다.

        Qdrant payload.meetingId는 Phase-6 로더가 파싱 산출 디렉토리 이름에서 읽는다.
        TDoc List의 표기(`RAN3#127-bis`, `RAN4#94_eBis`)가 정규화한 회의 ID와 다를 수
        있으므로 parsed_meeting_dir_names에서 실제 산출 디렉토리 이름을 찾는다.
        일치하는 이름을 찾지 못하면 self._meeting_id 하나를 사용한다. 이후 검사는
        이 필터로 조회한 포인트 수를 판정하며, 이 함수 자체는 적재 유무를 판정하지 않는다.
        """
        if self._vdb_names is None:
            self._vdb_names = parsed_meeting_dir_names(
                self._meeting_id, wg=self._config.wg) or [self._meeting_id]
        return self._vdb_names

    def _cq_v1(self) -> CQResult:
        """CQ-V1: 대상 회의 VDB 포인트 수 확인."""
        client = self._get_qdrant()
        try:
            result = client.count(
                collection_name=self._config.qdrant_tdoc_collection,
                count_filter=Filter(must=[
                    FieldCondition(key="meetingId", match=MatchAny(any=self._vdb_meeting_names())),
                ]),
                exact=True,
            )
            cnt = result.count
        except Exception as e:
            return CQResult(
                cq_id="CQ-V1",
                description="VDB 포인트 수",
                passed=False,
                detail=f"Qdrant 조회 실패: {e}",
            )

        return CQResult(
            cq_id="CQ-V1",
            description="VDB 포인트 수",
            passed=cnt > 0,
            value=cnt,
            detail="" if cnt > 0 else "포인트 0건 (기대: > 0)",
        )

    def _cq_v2(self) -> CQResult:
        """CQ-V2: 필수 메타데이터 무결성 (tdocNumber, meetingId)."""
        client = self._get_qdrant()
        try:
            # meetingId로 필터링된 포인트를 scroll
            total = missing = 0
            offset = None
            seen_offsets = set()
            while True:
                result = client.scroll(
                    collection_name=self._config.qdrant_tdoc_collection,
                    scroll_filter=Filter(must=[
                        FieldCondition(key="meetingId", match=MatchAny(any=self._vdb_meeting_names())),
                    ]),
                    limit=100,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                )
                batch, next_offset = result
                check_scroll_progress(next_offset, seen_offsets)
                for point in batch:
                    total += 1
                    payload = point.payload or {}
                    if any(not isinstance(payload.get(key), str) or not payload[key].strip()
                           for key in ("tdocNumber", "meetingId")):
                        missing += 1
                if next_offset is None:
                    break
                offset = next_offset
        except Exception as e:
            return CQResult(
                cq_id="CQ-V2",
                description="필수 메타데이터 무결성",
                passed=False,
                detail=f"Qdrant scroll 실패: {e}",
            )

        return CQResult(
            cq_id="CQ-V2",
            description="필수 메타데이터 무결성",
            passed=missing == 0,
            value=f"total={total}, missing={missing}",
            detail="" if missing == 0 else f"메타데이터 누락 포인트 {missing}건",
        )

    def _cq_v3(self) -> CQResult:
        """CQ-V3: KG와 VDB의 tdocNumber 차집합을 양방향으로 확인한다.

        KG에만 있는 번호는 문서 파일과 파싱 산출물로 사유를 분류한다.
        VDB에만 있는 번호, 사유가 없는 KG 전용 번호, 분류 불가 사유가 모두 없어야 통과한다.
        """
        # KG에서 대상 회의 TDoc 번호 목록
        kg_records = self._cypher(
            """
            MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {canonicalMeetingNumber: $mid})
            RETURN collect(t.tdocNumber) AS tdocNumbers
            """,
            mid=self._meeting_id,
        )
        kg_tdocs = set(kg_records[0]["tdocNumbers"]) if kg_records else set()

        # VDB에서 대상 회의 tdocNumber 목록
        client = self._get_qdrant()
        vdb_tdocs = set()
        try:
            offset = None
            seen_offsets = set()
            while True:
                result = client.scroll(
                    collection_name=self._config.qdrant_tdoc_collection,
                    scroll_filter=Filter(must=[
                        FieldCondition(key="meetingId", match=MatchAny(any=self._vdb_meeting_names())),
                    ]),
                    limit=100,
                    offset=offset,
                    with_payload=["tdocNumber"],
                    with_vectors=False,
                )
                batch, next_offset = result
                check_scroll_progress(next_offset, seen_offsets)
                for p in batch:
                    tdoc = (p.payload or {}).get("tdocNumber")
                    if tdoc:
                        vdb_tdocs.add(tdoc)
                if next_offset is None:
                    break
                offset = next_offset
        except Exception as e:
            return CQResult(
                cq_id="CQ-V3",
                description="KG-VDB 문서 번호 차이 분류",
                passed=False,
                detail=f"Qdrant scroll 실패: {e}",
            )

        # VDB 전용 번호와 KG 전용 번호를 각각 구한다.
        # KG 전용 번호는 현재 파일·파싱 결과로 사유를 분류하고 미분류 번호를 별도로 기록한다.
        vdb_only = vdb_tdocs - kg_tdocs
        kg_only = sorted(kg_tdocs - vdb_tdocs)
        reasons, unexplained, blind = self._explain_kg_only(kg_only)

        passed = len(vdb_only) == 0 and not unexplained and not blind
        value = (f"kg={len(kg_tdocs)}, vdb={len(vdb_tdocs)}, vdb_only={len(vdb_only)}, "
                 f"kg_only={len(kg_only)}"
                 + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(reasons.items())) + ")"
                    if reasons else ""))
        # detail에는 해당 분기에서 보고하는 번호 목록 전체를 기록한다.
        detail = ""
        if vdb_only:
            detail = f"KG에 없는 VDB tdocNumber {len(vdb_only)}건: {sorted(vdb_only)}"
        elif blind:
            detail = blind
        elif unexplained:
            detail = f"사유를 확인하지 못한 KG-only {len(unexplained)}건: {unexplained}"
        return CQResult(
            cq_id="CQ-V3",
            description="KG-VDB 문서 번호 차이 분류",
            passed=passed,
            value=value,
            detail=detail,
        )

    def _explain_kg_only(self, kg_only: list[str]) -> tuple[dict[str, int], list[str], str]:
        """KG 전용 tdocNumber를 현재 문서 파일과 파싱 결과로 분류한다.

        (사유별 건수, 사유를 확인하지 못한 번호 목록, 분류 불가 사유)를 반환한다.
        문서 디렉토리나 파서 규칙을 확인할 수 없으면 분류 불가 사유를 반환한다.
        """
        reasons: dict[str, int] = {}
        unexplained: list[str] = []
        if not kg_only:
            return reasons, unexplained, ""

        folder = meeting_id_to_ftp_folder(self._meeting_id, self._config.derived_dir)
        docs_dir = self._config.derived_dir / folder / "Docs"
        parsed_base = PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / self._config.wg
        parsed_dirs = [parsed_base / name for name in self._vdb_meeting_names()]
        if not docs_dir.is_dir():
            return reasons, unexplained, (
                f"KG-only {len(kg_only)}건을 분류할 수 없습니다 — 코퍼스 트리 부재: {docs_dir}")

        parser_mod, pick_err = _parser_scope_module(self._config.wg)
        if parser_mod is None:
            return reasons, unexplained, (
                f"KG-only {len(kg_only)}건을 분류할 수 없습니다 — "
                f"파서의 문서 선택 규칙을 읽지 못했습니다: {pick_err}")
        pick_docx = parser_mod.find_docx_file
        # 문서 번호별 디렉토리는 파서의 선택 규칙으로 찾는다(`meeting_slots`). 이름이 번호와 그대로 같지 않은
        # 폴더도 파서가 반환한 경로로 찾고, 같은 회의 다른 번호의 문서 사본으로 제외된 번호에는 그 사유를 붙인다.
        # 다른 번호의 사본으로 제외했다가 같은 폴더의 원래 번호 문서를 찾은 경우(`own`)는 해당 파일로 판정한다.
        own: dict = {}
        try:
            slots, _, foreign = parser_mod.meeting_slots(docs_dir, self._meeting_id, self._get_neo4j(), None, own)
        except Exception as e:  # noqa: BLE001 — 호출자가 반환된 오류 사유를 기록한다
            return reasons, unexplained, (
                f"KG-only {len(kg_only)}건을 분류할 수 없습니다 — "
                f"파서의 문서 번호별 디렉토리 선택 규칙을 실행하지 못했습니다: {type(e).__name__}: {e}")
        slot_dir = {n: f for f, _, n in slots}

        def bump(k: str) -> None:
            reasons[k] = reasons.get(k, 0) + 1

        for tdoc in kg_only:
            if tdoc in foreign:
                bump("남의문서사본")                  # 같은 회의 다른 번호의 문서와 바이트가 같아 파서가 해당 번호를 제외했다.
                continue
            tdoc_dir = slot_dir.get(tdoc, docs_dir / tdoc)
            if not tdoc_dir.is_dir():
                bump("미제출")                      # 선택된 문서 디렉토리가 없다.
                continue
            docx = own.get(tdoc) or pick_docx(tdoc_dir)
            if docx is None:
                # .doc·.rtf가 있으면 미변환 사유를 기록하고,
                # 해당 파일도 없으면 파서범위밖으로 분류한다.
                bump(_unconverted_verdict(tdoc_dir) or "파서범위밖")
                continue
            chunks_file = next(
                (c for c in (d / tdoc / "chunks.json" for d in parsed_dirs)
                 if c.exists()), None)
            if chunks_file is None:
                why = _unreadable_verdict(docx)
                if why:
                    bump(why)
                    continue
                unexplained.append(f"{tdoc}(docx 있으나 파싱 산출 없음)")
                continue
            try:
                raw = json.loads(chunks_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                unexplained.append(f"{tdoc}(파싱 산출을 읽지 못함: {e})")
                continue
            chunks = raw.get("chunks") if isinstance(raw, dict) else raw
            if not isinstance(chunks, list) or any(
                    not isinstance(c, dict)
                    or not any(isinstance(c.get(k), str) for k in ("content", "text"))
                    or any(c.get(k) is not None and not isinstance(c[k], str)
                           for k in ("content", "text"))
                    for c in chunks):
                unexplained.append(f"{tdoc}(파싱 산출의 청크 목록·본문 형식 오류)")
                continue
            if all(not (c.get("content") or c.get("text") or "").strip() for c in chunks):
                bump("빈본문")                       # 모든 청크의 content·text가 비어 있다.
                continue
            unexplained.append(f"{tdoc}(본문 있으나 VDB 부재)")

        return reasons, unexplained, ""

    def _cq_v4(self) -> CQResult:
        """CQ-V4: VDB 중복 포인트 없음 (chunkId 기준)."""
        client = self._get_qdrant()
        chunk_ids: set[str] = set()
        total = duplicate_count = invalid_count = 0
        try:
            offset = None
            seen_offsets = set()
            while True:
                result = client.scroll(
                    collection_name=self._config.qdrant_tdoc_collection,
                    scroll_filter=Filter(must=[
                        FieldCondition(key="meetingId", match=MatchAny(any=self._vdb_meeting_names())),
                    ]),
                    limit=100,
                    offset=offset,
                    with_payload=["chunkId"],
                    with_vectors=False,
                )
                batch, next_offset = result
                check_scroll_progress(next_offset, seen_offsets)
                for p in batch:
                    cid = (p.payload or {}).get("chunkId")
                    total += 1
                    if not isinstance(cid, str) or not cid.strip():
                        invalid_count += 1
                    elif cid in chunk_ids:
                        duplicate_count += 1
                    else:
                        chunk_ids.add(cid)
                if next_offset is None:
                    break
                offset = next_offset
        except Exception as e:
            return CQResult(
                cq_id="CQ-V4",
                description="VDB 중복 포인트 없음",
                passed=False,
                detail=f"Qdrant scroll 실패: {e}",
            )

        return CQResult(
            cq_id="CQ-V4",
            description="VDB 중복 포인트 없음",
            passed=duplicate_count == 0 and invalid_count == 0,
            value=f"total={total}, unique={len(chunk_ids)}, dup={duplicate_count}, invalid={invalid_count}",
            detail="" if duplicate_count == 0 and invalid_count == 0 else (
                f"중복 chunkId {duplicate_count}건, 누락·형식 오류 chunkId {invalid_count}건"),
        )

    # === 공개 API ===

    def run_kg_validation(self) -> list[CQResult]:
        """KG 검증 쿼리 실행 (CQ-K1 ~ CQ-K6, CQ-K2a, CQ-K3a, CQ-K3b)."""
        return [
            self._cq_k1(),
            self._cq_k2(),
            self._cq_k2a(),
            self._cq_k3(),
            self._cq_k3a(),
            self._cq_k3b(),
            self._cq_k4(),
            self._cq_k5(),
            self._cq_k6(),
        ]

    def run_vdb_validation(self) -> list[CQResult]:
        """VDB 검증 쿼리 실행 (CQ-V1 ~ CQ-V4)."""
        return [
            self._cq_v1(),
            self._cq_v2(),
            self._cq_v3(),
            self._cq_v4(),
        ]

    def run_all(self) -> ValidationReport:
        """§5.3 전체 CQ 검증 실행."""
        logger.info("[CQ] 사후 검증 시작: %s", self._meeting_id)

        report = ValidationReport(meeting_id=self._meeting_id)

        try:
            try:
                report.results.extend(self.run_kg_validation())
            except Exception as e:
                logger.error("KG 검증 실패: %s", e)
                report.results.append(CQResult(
                    cq_id="CQ-KG",
                    description="KG 검증 전체",
                    passed=False,
                    detail=f"Neo4j 접근 실패: {e}",
                ))

            try:
                report.results.extend(self.run_vdb_validation())
            except Exception as e:
                logger.error("VDB 검증 실패: %s", e)
                report.results.append(CQResult(
                    cq_id="CQ-VDB",
                    description="VDB 검증 전체",
                    passed=False,
                    detail=f"VDB 검증 실패: {e}",
                ))

            logger.info(report.summary())
            return report
        finally:
            self.close()
