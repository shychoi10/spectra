#!/usr/bin/env python3
"""
Phase-11 사후 검증 모듈. Spec §5.3 CQ 구현.

파이프라인 실행 후 수집(DOCX)·KG(Neo4j)·VDB(Qdrant) 상태를 확인하는 검증 쿼리.
TS 11개·CR 7개·TR 10개, 총 28개의 CQ를 제공하며 실행한 Task에 맞춰 선택한다.
멱등성 CQ 5개는 설계에만 있으므로 이 모듈의 검증 범위와 구분한다.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue

import sys

PHASE11_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PHASE11_DIR))

from core.config_ext import Phase11Config  # noqa: E402

logger = logging.getLogger(__name__)


@dataclass
class CQResult:
    """개별 CQ 결과."""
    cq_id: str
    description: str
    passed: bool
    detail: str = ""
    value: int | str | None = None
    status: str = ""  # "SKIP" → 검증 불가 항목, 집계에서 제외


@dataclass
class ValidationReport:
    """§5.3 전체 검증 리포트."""
    pipeline: str
    target: str
    results: list[CQResult] = field(default_factory=list)

    @property
    def skip_count(self) -> int:
        return sum(1 for r in self.results if r.status == "SKIP")

    @property
    def pass_count(self) -> int:
        return sum(1 for r in self.results if r.passed and r.status != "SKIP")

    @property
    def fail_count(self) -> int:
        return sum(1 for r in self.results if not r.passed and r.status != "SKIP")

    @property
    def all_passed(self) -> bool:
        checked = [r for r in self.results if r.status != "SKIP"]
        return bool(checked) and all(r.passed for r in checked)

    def summary(self) -> str:
        lines = [f"=== CQ 검증 결과: {self.pipeline} / {self.target} ==="]
        skip_info = f" / {self.skip_count} SKIP" if self.skip_count else ""
        lines.append(
            f"총 {len(self.results)}건: "
            f"{self.pass_count} PASS / {self.fail_count} FAIL{skip_info}"
        )
        for r in self.results:
            if r.status == "SKIP":
                tag = "SKIP"
            elif r.passed:
                tag = "PASS"
            else:
                tag = "FAIL"
            val = f" ({r.value})" if r.value is not None else ""
            lines.append(f"  [{tag}] {r.cq_id}: {r.description}{val}")
            if r.detail and (not r.passed or r.status == "SKIP"):
                lines.append(f"         → {r.detail}")
        return "\n".join(lines)

    def to_list(self) -> list[dict]:
        """logging_ext.save_validation_report()에 전달할 형식."""
        return [
            {"cq_id": r.cq_id, "description": r.description,
             "passed": r.passed, "status": r.status,
             "detail": r.detail, "value": r.value}
            for r in self.results
        ]


class Phase11PostValidator:
    """§5.3 CQ 검증 쿼리 실행기."""

    def __init__(self, config: Phase11Config):
        self._config = config
        self._driver = None
        self._qdrant = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def close(self):
        driver, self._driver = self._driver, None
        qdrant, self._qdrant = self._qdrant, None
        try:
            if driver is not None:
                driver.close()
        finally:
            if qdrant is not None:
                qdrant.close()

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
                check_compatibility=False,
            )
        return self._qdrant

    def _cypher(self, query: str, **params) -> list:
        driver = self._get_neo4j()
        with driver.session(database=self._config.neo4j_database,
                            default_access_mode="READ") as session:
            return session.execute_read(
                lambda tx: [dict(r) for r in tx.run(query, **params)]
            )

    def _qdrant_count(self, collection: str,
                      field: str, value: str) -> int:
        client = self._get_qdrant()
        result = client.count(
            collection_name=collection,
            count_filter=Filter(
                must=[FieldCondition(key=field, match=MatchValue(value=value))]
            ),
        )
        return result.count

    # =====================================================================
    # TS CQ (11개): C1-C2, K1-K5, V1-V3, E1
    # =====================================================================

    def cq_ts_c1(self, spec_number: str) -> CQResult:
        """CQ-TS-C1: 수집 파일 존재 확인."""
        docx_dir = self._config.get_ts_docx_dir(spec_number)
        docx_files = [
            f for f in docx_dir.iterdir()
            if f.is_file() and f.suffix.lower() == ".docx"
        ] if docx_dir.exists() else []
        passed = len(docx_files) > 0
        return CQResult(
            cq_id="CQ-TS-C1", passed=passed,
            description=f"[{spec_number}] DOCX 파일 존재",
            value=len(docx_files),
            detail="" if passed else f"경로: {docx_dir}",
        )

    def cq_ts_c2(self, spec_number: str) -> CQResult:
        """CQ-TS-C2: 로컬 파일명을 기록하고 FTP 버전 대조는 SKIP으로 남긴다."""
        docx_dir = self._config.get_ts_docx_dir(spec_number)
        docx_files = [
            f for f in docx_dir.iterdir()
            if f.is_file() and f.suffix.lower() == ".docx"
        ] if docx_dir.exists() else []
        # 버전 대조 자료는 수집 기록에 따로 있으므로 로컬 존재 확인과 구분한다.
        fnames = [f.name for f in docx_files[:3]]
        return CQResult(
            cq_id="CQ-TS-C2", passed=True, status="SKIP",
            detail="로컬 파일 목록을 기록했습니다. 수집 시점 FTP 버전 목록과의 비교 자료가 필요합니다.",
            description=f"[{spec_number}] DOCX 파일 버전 확인",
            value=", ".join(fnames) if fnames else "없음",
        )

    def cq_ts_k1(self, spec_number: str) -> CQResult:
        """CQ-TS-K1: 대상 TS Section 수 확인."""
        rows = self._cypher(
            "MATCH (s:Section)-[:BELONGS_TO_SPEC]->(sp:Spec {specNumber: $spec}) "
            "RETURN count(s) AS cnt",
            spec=spec_number,
        )
        cnt = rows[0]["cnt"] if rows else 0
        return CQResult(
            cq_id="CQ-TS-K1", passed=cnt > 0,
            description=f"[{spec_number}] Section 노드 수",
            value=cnt,
        )

    def cq_ts_k2(self, spec_number: str) -> CQResult:
        """CQ-TS-K2: Section 계층 무결성."""
        # parentSection 없는 Section 중 level != 1인 것 찾기
        rows = self._cypher(
            "MATCH (s:Section)-[:BELONGS_TO_SPEC]->(sp:Spec {specNumber: $spec}) "
            "WHERE NOT (s)-[:PARENT_SECTION]->() AND s.level <> 1 "
            "RETURN count(s) AS cnt",
            spec=spec_number,
        )
        cnt = rows[0]["cnt"] if rows else 0
        return CQResult(
            cq_id="CQ-TS-K2", passed=cnt == 0,
            description=f"[{spec_number}] Section 계층 무결성",
            value=cnt,
            detail=f"PARENT_SECTION 없는 비최상위 Section {cnt}건" if cnt > 0 else "",
        )

    def cq_ts_k3(self, spec_number: str) -> CQResult:
        """CQ-TS-K3: Section 중복 없음."""
        rows = self._cypher(
            "MATCH (s:Section)-[:BELONGS_TO_SPEC]->(sp:Spec {specNumber: $spec}) "
            "WITH s.sectionId AS sid, count(*) AS cnt "
            "WHERE cnt > 1 RETURN count(sid) AS dupes",
            spec=spec_number,
        )
        dupes = rows[0]["dupes"] if rows else 0
        return CQResult(
            cq_id="CQ-TS-K3", passed=dupes == 0,
            description=f"[{spec_number}] Section 중복 없음",
            value=dupes,
        )

    def cq_ts_k4(self, spec_number: str) -> CQResult:
        """CQ-TS-K4: TSTable → Section 관계 무결성."""
        rows = self._cypher(
            "MATCH (t:TSTable) "
            "WHERE t.tableId STARTS WITH $prefix "
            "OPTIONAL MATCH (t)-[:TABLE_IN_SECTION]->(s:Section) "
            "WITH t, s WHERE s IS NULL "
            "RETURN count(t) AS orphans",
            prefix=spec_number + "-",
        )
        orphans = rows[0]["orphans"] if rows else 0
        return CQResult(
            cq_id="CQ-TS-K4", passed=orphans == 0,
            description=f"[{spec_number}] TSTable→Section 관계",
            value=orphans,
            detail=f"TABLE_IN_SECTION 없는 TSTable {orphans}건" if orphans > 0 else "",
        )

    def cq_ts_k5(self, spec_number: str) -> CQResult:
        """CQ-TS-K5: TSFigure → Section 관계 무결성."""
        rows = self._cypher(
            "MATCH (f:TSFigure) "
            "WHERE f.figureId STARTS WITH $prefix "
            "OPTIONAL MATCH (f)-[:FIGURE_IN_SECTION]->(s:Section) "
            "WITH f, s WHERE s IS NULL "
            "RETURN count(f) AS orphans",
            prefix=spec_number + "-",
        )
        orphans = rows[0]["orphans"] if rows else 0
        return CQResult(
            cq_id="CQ-TS-K5", passed=orphans == 0,
            description=f"[{spec_number}] TSFigure→Section 관계",
            value=orphans,
            detail=f"FIGURE_IN_SECTION 없는 TSFigure {orphans}건" if orphans > 0 else "",
        )

    def cq_ts_e1(self, spec_number: str) -> CQResult:
        """CQ-TS-E1: 대상 TS 엔터티의 필수 정의 연결과 연결 대상 절을 검사한다."""
        from common.update_finalization import entity_section_link_counts
        count, invalid = entity_section_link_counts(self._cypher, spec_number)
        return CQResult(
            cq_id="CQ-TS-E1", passed=invalid == 0,
            description=f"[{spec_number}] item 엔터티의 원문 Section 연결",
            value=f"엔터티 {count}건, 연결 위반 {invalid}건",
            detail="CapabilityItem·Procedure는 정의 연결이 필요하며, 정의 연결은 같은 TS의 Section을 가리켜야 합니다" if invalid else "",
        )

    def cq_ts_v1(self, spec_number: str) -> CQResult:
        """CQ-TS-V1: 대상 TS VDB 포인트 수 확인."""
        cnt = self._qdrant_count(self._config.ts_collection, "specNumber", spec_number)
        return CQResult(
            cq_id="CQ-TS-V1", passed=cnt > 0,
            description=f"[{spec_number}] VDB 포인트 수",
            value=cnt,
        )

    def cq_ts_v2(self, spec_number: str) -> CQResult:
        """CQ-TS-V2: 최대 10개 표본의 sectionId·specNumber 존재 여부를 검사한다."""
        client = self._get_qdrant()
        # 샘플 조회로 메타데이터 확인
        points = client.scroll(
            collection_name=self._config.ts_collection,
            scroll_filter=Filter(
                must=[FieldCondition(
                    key="specNumber", match=MatchValue(value=spec_number)
                )]
            ),
            limit=10,
        )[0]
        missing = 0
        for p in points:
            payload = p.payload or {}
            if not payload.get("sectionId") or not payload.get("specNumber"):
                missing += 1
        return CQResult(
            cq_id="CQ-TS-V2", passed=missing == 0,
            description=f"[{spec_number}] VDB 메타데이터 무결성",
            value=f"샘플 {len(points)}건 중 미비 {missing}건",
        )

    def cq_ts_v3(self, spec_number: str) -> CQResult:
        """CQ-TS-V3: 최대 100개 표본의 sectionId가 KG Section에 연결되는지 검사한다."""
        # VDB에서 sectionId 목록 추출 (샘플)
        client = self._get_qdrant()
        points = client.scroll(
            collection_name=self._config.ts_collection,
            scroll_filter=Filter(
                must=[FieldCondition(
                    key="specNumber", match=MatchValue(value=spec_number)
                )]
            ),
            limit=100,
        )[0]
        vdb_ids = {p.payload.get("sectionId") for p in points if p.payload}
        vdb_ids.discard(None)

        if not vdb_ids:
            return CQResult(
                cq_id="CQ-TS-V3", passed=True, status="SKIP",
                description=f"[{spec_number}] orphan 포인트 검사",
                value="포인트 0건",
                detail="포인트 0건 — orphan 검사 불가",
            )

        # KG에서 해당 sectionId 존재 확인.
        # release-aware 전환(TTL hybrid) 후 KG Section은 release-키 형식
        # ({spec}-Rel-N-{절번호})이고 VDB legacy 포인트는 {spec}-{절번호} 형식 —
        # 어느 한 release 변형이라도 존재하면 orphan 아님 (둘 다 exact 매칭 허용).
        rows = self._cypher(
            "UNWIND $ids AS sid "
            "OPTIONAL MATCH (s:Section) "
            "WHERE s.sectionId = sid "
            "   OR (s.sectionId STARTS WITH ($spec + '-Rel-') "
            "       AND s.sectionId ENDS WITH ('-' + substring(sid, size($spec) + 1))) "
            "RETURN sid, count(s) > 0 AS exists",
            ids=list(vdb_ids), spec=spec_number,
        )
        # UNWIND는 요청한 sectionId마다 정확히 한 판정 행을 돌려줘야 한다.
        # 누락·중복·다른 ID·비논리값은 orphan 0건으로 해석하지 않는다.
        seen = set()
        for row in rows:
            sid = row.get("sid")
            if sid not in vdb_ids or sid in seen or type(row.get("exists")) is not bool:
                raise ValueError("orphan 조회 응답의 sectionId/exists 계약 불일치")
            seen.add(sid)
        if seen != vdb_ids:
            raise ValueError("orphan 조회 응답에 요청 sectionId 누락")
        orphans = [r["sid"] for r in rows if not r["exists"]]
        return CQResult(
            cq_id="CQ-TS-V3", passed=len(orphans) == 0,
            description=f"[{spec_number}] orphan 포인트 없음",
            value=len(orphans),
            detail=f"KG 미존재: {orphans[:5]}" if orphans else "",
        )

    # =====================================================================
    # CR CQ (7개): C1-C2, K1-K3, V1-V2
    # =====================================================================

    def cq_cr_c1(self, meeting_id: str) -> CQResult:
        """CQ-CR-C1: 수집 파일 존재 확인."""
        cr_dir = self._config.cr_docx_input_dir
        # CR DOCX는 Release별 하위 디렉토리에 분산 (case-insensitive)
        docx_count = 0
        if cr_dir.exists():
            for f in cr_dir.rglob("*"):
                if f.is_file() and f.suffix.lower() in (".docx", ".doc"):
                    docx_count += 1
        return CQResult(
            cq_id="CQ-CR-C1", passed=docx_count > 0,
            description=f"[{meeting_id}] CR DOCX 파일 존재",
            value=docx_count,
        )

    def cq_cr_c2(self, meeting_id: str) -> CQResult:
        """CQ-CR-C2: 수집 커버리지 확인."""
        # Portal에서 수집 가능 CR 수 vs 실제 수집 수는 실행 시 메트릭으로 확인
        # 여기서는 로컬 TSG 디렉터리 수만 기록하고 수집 커버리지는 SKIP 처리한다.
        cr_dir = self._config.cr_docx_input_dir
        tsg_dirs = list(cr_dir.rglob("TSG")) if cr_dir.exists() else []
        return CQResult(
            cq_id="CQ-CR-C2", passed=True, status="SKIP",
            detail="로컬 TSG 폴더를 기록했습니다. 회의별 수집 가능 CR 목록과의 대조 자료가 필요합니다.",
            description=f"[{meeting_id}] CR 수집 커버리지",
            value=f"TSG 디렉토리 {len(tsg_dirs)}개",
        )

    def _parse_meeting_num(self, meeting_id: str) -> int | None:
        """RAN3#130 → 130, ALL → None."""
        import re
        m = re.search(r"#(\d+)", meeting_id)
        return int(m.group(1)) if m else None

    def cq_cr_k1(self, meeting_id: str) -> CQResult:
        """CQ-CR-K1: CR 확장 속성 확인."""
        meeting_num = self._parse_meeting_num(meeting_id)

        # 주의: 모수는 CRPack 에 실린 CR 이다. Phase-4 는 TSG 팩에 실린 CR 서식만 읽으므로 회의 TDoc 목록에서만
        # 온 CR 노드에는 확장 속성이 처음부터 없다. 모수를 CR 전체로 잡으면 비율이 늘 낮고, 0 을 정상으로 보면
        # 확장 속성을 통째로 잃은 적재를 놓친다.
        if meeting_num is not None:
            rows = self._cypher(
                "MATCH (cp:CRPack)-[:HAS_CR]->(cr:CR)-[:PRESENTED_AT]->(m:Meeting) "
                "WHERE coalesce(m.canonicalMeetingNumber, m.meetingNumber) = $meeting "
                "WITH DISTINCT cr "
                "RETURN count(cr) AS pack, count(cr.reasonForChange) AS cnt",
                meeting=meeting_id,
            )
        else:
            rows = self._cypher(
                "MATCH (cp:CRPack)-[:HAS_CR]->(cr:CR) "
                "WITH DISTINCT cr "
                "RETURN count(cr) AS pack, count(cr.reasonForChange) AS cnt",
            )
        pack = rows[0]["pack"] if rows else 0
        cnt = rows[0]["cnt"] if rows else 0
        if pack == 0:
            return CQResult(
                cq_id="CQ-CR-K1", passed=True, status="SKIP",
                description=f"[{meeting_id}] CR 확장 속성 (reasonForChange)",
                value="0/0",
                detail="대상 회의 CR 이 실린 CRPack 없음",
            )
        return CQResult(
            cq_id="CQ-CR-K1", passed=cnt > 0,
            description=f"[{meeting_id}] CR 확장 속성 (reasonForChange)",
            value=f"{cnt}/{pack}",
        )

    def cq_cr_k2(self, meeting_id: str) -> CQResult:
        """CQ-CR-K2: modifiesSection 관계 확인."""
        meeting_num = self._parse_meeting_num(meeting_id)

        if meeting_num is not None:
            rows = self._cypher(
                "MATCH (cr:CR)-[:PRESENTED_AT]->(m:Meeting) "
                "WHERE coalesce(m.canonicalMeetingNumber, m.meetingNumber) = $meeting "
                "AND cr.clausesAffected IS NOT NULL "
                "OPTIONAL MATCH (cr)-[:MODIFIES_SECTION]->(s:Section) "
                "WITH cr, count(s) AS rel "
                "RETURN count(cr) AS total_with_clauses, "
                "count(CASE WHEN rel > 0 THEN 1 END) AS with_relation",
                meeting=meeting_id,
            )
        else:
            rows = self._cypher(
                "MATCH (cr:CR) "
                "WHERE cr.clausesAffected IS NOT NULL "
                "OPTIONAL MATCH (cr)-[:MODIFIES_SECTION]->(s:Section) "
                "WITH cr, count(s) AS rel "
                "RETURN count(cr) AS total_with_clauses, "
                "count(CASE WHEN rel > 0 THEN 1 END) AS with_relation",
            )
        total = rows[0]["total_with_clauses"] if rows else 0
        with_rel = rows[0]["with_relation"] if rows else 0
        # 값은 MODIFIES_SECTION 이 있는 CR 수 / 영향 절(clausesAffected)이 있는 CR 수다.
        passed = total == 0 or with_rel > 0
        return CQResult(
            cq_id="CQ-CR-K2", passed=passed,
            description=f"[{meeting_id}] modifiesSection 관계",
            value=f"{with_rel}/{total}",
        )

    def cq_cr_k3(self, meeting_id: str) -> CQResult:
        """CQ-CR-K3: CRPack 노드 확인."""
        meeting_num = self._parse_meeting_num(meeting_id)

        if meeting_num is not None:
            rows = self._cypher(
                "MATCH (cp:CRPack)-[:HAS_CR]->(cr:CR)-[:PRESENTED_AT]->(m:Meeting) "
                "WHERE coalesce(m.canonicalMeetingNumber, m.meetingNumber) = $meeting "
                "RETURN count(DISTINCT cp) AS cnt",
                meeting=meeting_id,
            )
        else:
            rows = self._cypher(
                "MATCH (cp:CRPack)-[:HAS_CR]->(cr:CR) "
                "RETURN count(DISTINCT cp) AS cnt",
            )
        cnt = rows[0]["cnt"] if rows else 0
        # CRPack이 없을 수도 있음 — SKIP 처리
        return CQResult(
            cq_id="CQ-CR-K3", passed=True, status="SKIP",
            description=f"[{meeting_id}] CRPack 노드",
            value=cnt,
            detail="CRPack 존재 여부만 보고 — 없을 수 있음",
        )

    def cq_cr_v1(self, meeting_id: str) -> CQResult:
        """CQ-CR-V1: CR VDB 포인트 수 확인."""
        # cr_chunks 컬렉션은 meetingId payload가 없을 수 있으므로
        # 전체 포인트 수로 검증 (회의별 필터는 정보 제공 목적)
        # 접근 실패는 0 건으로 바꾸지 않고 올려 보내, 사후 검증 단계에서 완료를 보류한다.
        client = self._get_qdrant()
        info = client.get_collection(self._config.cr_collection)
        cnt = info.points_count

        return CQResult(
            cq_id="CQ-CR-V1", passed=cnt > 0,
            description=f"[{meeting_id}] CR VDB 포인트 수 (전체)",
            value=cnt,
        )

    def cq_cr_v2(self, meeting_id: str) -> CQResult:
        """CQ-CR-V2: 최대 10개 표본의 tdocNumber 존재 여부를 검사한다."""
        # 접근 실패는 예외로 올려 보내고, 검증 결과의 FAIL과 함께 상위 파이프라인에서 완료를 보류한다.
        client = self._get_qdrant()
        points = client.scroll(
            collection_name=self._config.cr_collection,
            limit=10,
        )[0]

        missing = 0
        for p in points:
            payload = p.payload or {}
            if not payload.get("tdocNumber"):
                missing += 1
        return CQResult(
            cq_id="CQ-CR-V2", passed=missing == 0,
            description=f"[{meeting_id}] CR VDB 메타데이터 무결성",
            value=f"샘플 {len(points)}건 중 미비 {missing}건",
        )

    # =====================================================================
    # TR CQ (10개): C1-C3, K1-K4, V1-V3
    # =====================================================================

    def cq_tr_c1(self, tr_number: str) -> CQResult:
        """CQ-TR-C1: 수집 파일 존재 확인."""
        docx_dir = self._config.get_tr_docx_dir(tr_number)
        docx_files = []
        if docx_dir.exists():
            docx_files = [f for f in docx_dir.iterdir()
                          if f.is_file() and f.suffix.lower() in (".docx", ".doc")]
        return CQResult(
            cq_id="CQ-TR-C1", passed=len(docx_files) > 0,
            description=f"[{tr_number}] TR DOCX 파일 존재",
            value=len(docx_files),
            detail="" if docx_files else f"경로: {docx_dir}",
        )

    def cq_tr_c2(self, tr_number: str) -> CQResult:
        """CQ-TR-C2: 로컬 파일명을 기록하고 FTP 버전 대조는 SKIP으로 남긴다."""
        docx_dir = self._config.get_tr_docx_dir(tr_number)
        docx_files = []
        if docx_dir.exists():
            docx_files = [f for f in docx_dir.iterdir()
                          if f.is_file() and f.suffix.lower() in (".docx", ".doc")]
        fnames = [f.name for f in docx_files[:3]]
        return CQResult(
            cq_id="CQ-TR-C2", passed=True, status="SKIP",
            detail="로컬 파일 목록을 기록했습니다. 수집 시점 FTP 버전 목록과의 비교 자료가 필요합니다.",
            description=f"[{tr_number}] TR DOCX 버전 확인",
            value=", ".join(fnames) if fnames else "없음",
        )

    def cq_tr_c3(self, tr_number: str) -> CQResult:
        """CQ-TR-C3: 신규 TR 감지 보고 확인 (로그 기반)."""
        # 이 CQ는 --auto 모드에서만 의미 있음. 파일 기반으로는 확인 불가.
        return CQResult(
            cq_id="CQ-TR-C3", passed=True, status="SKIP",
            description=f"[{tr_number}] 신규 TR 감지 보고 (로그 확인 필요)",
            value="N/A",
            detail="--auto 모드 전용, 파일 기반 확인 불가",
        )

    def cq_tr_k1(self, tr_number: str) -> CQResult:
        """CQ-TR-K1: TechnicalReport 노드 확인."""
        rows = self._cypher(
            "MATCH (tr:TechnicalReport {trNumber: $num}) "
            "RETURN tr.trNumber AS num, tr.trTitle AS title, "
            "tr.trVersion AS ver, tr.trStatus AS status",
            num=tr_number,
        )
        if not rows:
            return CQResult(
                cq_id="CQ-TR-K1", passed=False,
                description=f"[{tr_number}] TechnicalReport 노드",
                value=0,
                detail="노드 미존재",
            )
        r = rows[0]
        missing_props = []
        for prop in ["num", "title", "ver", "status"]:
            if not r.get(prop):
                missing_props.append(prop)
        return CQResult(
            cq_id="CQ-TR-K1", passed=len(missing_props) == 0,
            description=f"[{tr_number}] TechnicalReport 노드 + 필수 속성",
            value=f"누락: {missing_props}" if missing_props else "완전",
        )

    def cq_tr_k2(self, tr_number: str) -> CQResult:
        """CQ-TR-K2: TRImpact 관계 확인."""
        rows = self._cypher(
            "MATCH (tr:TechnicalReport {trNumber: $num})-[:HAS_TR_IMPACT]->(ti:TRImpact) "
            "RETURN count(ti) AS cnt",
            num=tr_number,
        )
        cnt = rows[0]["cnt"] if rows else 0
        # TRImpact CSV에 해당 TR이 없을 수 있음 — SKIP 처리
        return CQResult(
            cq_id="CQ-TR-K2", passed=True, status="SKIP",
            description=f"[{tr_number}] TRImpact 관계",
            value=cnt,
            detail="TRImpact CSV 미등록 TR 허용",
        )

    def cq_tr_k3(self, tr_number: str) -> CQResult:
        """CQ-TR-K3: impactsSpec 관계 확인."""
        rows = self._cypher(
            "MATCH (tr:TechnicalReport {trNumber: $num})-[:HAS_TR_IMPACT]->(ti:TRImpact {evidenceStatus: 'source_verified'})"
            "-[:IMPACTS_SPEC]->(sp:Spec) "
            "RETURN count(DISTINCT sp) AS cnt",
            num=tr_number,
        )
        cnt = rows[0]["cnt"] if rows else 0
        return CQResult(
            cq_id="CQ-TR-K3", passed=True, status="SKIP",
            description=f"[{tr_number}] impactsSpec 관계",
            value=cnt,
            detail="impactsSpec 존재 여부만 보고",
        )

    def cq_tr_k4(self, tr_number: str) -> CQResult:
        """CQ-TR-K4: TR 중복 없음."""
        rows = self._cypher(
            "MATCH (tr:TechnicalReport {trNumber: $num}) "
            "RETURN count(tr) AS cnt",
            num=tr_number,
        )
        cnt = rows[0]["cnt"] if rows else 0
        return CQResult(
            cq_id="CQ-TR-K4", passed=cnt <= 1,
            description=f"[{tr_number}] TR 중복 없음",
            value=cnt,
            detail=f"중복 노드 {cnt}개" if cnt > 1 else "",
        )

    def cq_tr_v1(self, tr_number: str) -> CQResult:
        """CQ-TR-V1: TR VDB 포인트 수 확인."""
        cnt = self._qdrant_count(self._config.tr_collection, "trNumber", tr_number)
        return CQResult(
            cq_id="CQ-TR-V1", passed=cnt > 0,
            description=f"[{tr_number}] VDB 포인트 수",
            value=cnt,
        )

    def cq_tr_v2(self, tr_number: str) -> CQResult:
        """CQ-TR-V2: 최대 10개 표본의 trNumber·trSectionId 존재 여부를 검사한다."""
        client = self._get_qdrant()
        points = client.scroll(
            collection_name=self._config.tr_collection,
            scroll_filter=Filter(
                must=[FieldCondition(
                    key="trNumber", match=MatchValue(value=tr_number)
                )]
            ),
            limit=10,
        )[0]
        missing = 0
        for p in points:
            payload = p.payload or {}
            if not payload.get("trNumber") or not payload.get("trSectionId"):
                missing += 1
        return CQResult(
            cq_id="CQ-TR-V2", passed=missing == 0,
            description=f"[{tr_number}] VDB 메타데이터 무결성",
            value=f"샘플 {len(points)}건 중 미비 {missing}건",
        )

    def cq_tr_v3(self, tr_number: str) -> CQResult:
        """CQ-TR-V3: orphan 포인트 없음."""
        # KG에 해당 TR 노드가 존재하는지 확인
        rows = self._cypher(
            "MATCH (tr:TechnicalReport {trNumber: $num}) RETURN count(tr) AS cnt",
            num=tr_number,
        )
        kg_exists = (rows[0]["cnt"] if rows else 0) > 0

        cnt = self._qdrant_count(self._config.tr_collection, "trNumber", tr_number)
        # VDB에 포인트가 있는데 KG에 노드가 없으면 orphan
        orphan = cnt > 0 and not kg_exists
        return CQResult(
            cq_id="CQ-TR-V3", passed=not orphan,
            description=f"[{tr_number}] orphan 포인트 없음",
            value=f"VDB={cnt}, KG={'있음' if kg_exists else '없음'}",
        )

    # =====================================================================
    # 멱등성 CQ (5개)
    # =====================================================================


    # =====================================================================
    # 실행 API
    # =====================================================================

    def run_ts(self, spec_number: str,
               tasks_run: list[str] | None = None) -> ValidationReport:
        """TS 파이프라인 CQ 실행. tasks_run에 해당하는 CQ만 선택."""
        if spec_number == "ALL":
            report = ValidationReport(pipeline="TS", target="ALL")
            report.results.append(CQResult(
                cq_id="SKIP-ALL", passed=True, status="SKIP",
                description="ALL 타겟 — 호출측에서 개별 Spec으로 분리해야 함",
                value="N/A",
            ))
            return report

        report = ValidationReport(pipeline="TS", target=spec_number)
        tasks = set(["TS-0", "TS-1", "TS-2", "TS-3"] if tasks_run is None else tasks_run)

        if "TS-0" in tasks:
            report.results.append(self.cq_ts_c1(spec_number))
            report.results.append(self.cq_ts_c2(spec_number))
        if "TS-1" in tasks:
            report.results.extend([
                self.cq_ts_k1(spec_number),
                self.cq_ts_k2(spec_number),
                self.cq_ts_k3(spec_number),
                self.cq_ts_k4(spec_number),
                self.cq_ts_k5(spec_number),
            ])
        if "TS-2" in tasks:
            report.results.extend([
                self.cq_ts_v1(spec_number),
                self.cq_ts_v2(spec_number),
                self.cq_ts_v3(spec_number),
            ])

        if "TS-3" in tasks:
            if "TS-1" not in tasks:
                report.results.append(self.cq_ts_k1(spec_number))
            report.results.append(self.cq_ts_e1(spec_number))

        return report

    def run_cr(self, meeting_id: str,
               tasks_run: list[str] | None = None) -> ValidationReport:
        """CR 파이프라인 CQ 실행."""
        report = ValidationReport(pipeline="CR", target=meeting_id)
        tasks = set(["CR-0", "CR-1", "CR-2"] if tasks_run is None else tasks_run)

        if "CR-0" in tasks:
            report.results.append(self.cq_cr_c1(meeting_id))
            report.results.append(self.cq_cr_c2(meeting_id))
        if "CR-1" in tasks:
            report.results.extend([
                self.cq_cr_k1(meeting_id),
                self.cq_cr_k2(meeting_id),
                self.cq_cr_k3(meeting_id),
            ])
        if "CR-2" in tasks:
            report.results.extend([
                self.cq_cr_v1(meeting_id),
                self.cq_cr_v2(meeting_id),
            ])

        return report

    def run_tr(self, tr_number: str,
               tasks_run: list[str] | None = None) -> ValidationReport:
        """TR 파이프라인 CQ 실행."""
        report = ValidationReport(pipeline="TR", target=tr_number)
        tasks = set(["TR-0", "TR-1", "TR-2"] if tasks_run is None else tasks_run)

        if "TR-0" in tasks:
            report.results.extend([
                self.cq_tr_c1(tr_number),
                self.cq_tr_c2(tr_number),
                self.cq_tr_c3(tr_number),
            ])
        if "TR-1" in tasks:
            report.results.extend([
                self.cq_tr_k1(tr_number),
                self.cq_tr_k2(tr_number),
                self.cq_tr_k3(tr_number),
                self.cq_tr_k4(tr_number),
            ])
        if "TR-2" in tasks:
            report.results.extend([
                self.cq_tr_v1(tr_number),
                self.cq_tr_v2(tr_number),
                self.cq_tr_v3(tr_number),
            ])

        return report

    def run_all(self, pipeline: str, target: str,
                tasks_run: list[str] | None = None) -> ValidationReport:
        """파이프라인별 CQ 실행 통합 API."""
        if pipeline.lower() == "ts":
            return self.run_ts(target, tasks_run)
        elif pipeline.lower() == "cr":
            return self.run_cr(target, tasks_run)
        elif pipeline.lower() == "tr":
            return self.run_tr(target, tasks_run)
        else:
            raise ValueError(f"지원하지 않는 파이프라인: {pipeline}")
