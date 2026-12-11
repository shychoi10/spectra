#!/usr/bin/env python3
"""
Phase-5 Step-2: Neo4j 적재
- 입력: ontology/output/tsg/RAN/formal/instances/phase-5/ (3개 JSON-LD)
- 적재 순서 (phase-5 step2_neo4j_loading.md '적재 순서'; 관계가 걸릴 노드를 먼저 만든다):
  1. 인덱스 생성
  2. TechnicalReport 노드 생성
  3. TRImpact 노드 생성
  4. 동적 Spec 노드 생성 (Phase-1에 없는 impactsSpec)
  5. Release 노드 생성
  6. 관계 생성:
     - TR --HAS_TR_IMPACT--> TRImpact (+ IMPACT_OF_TR)
     - TRImpact --IMPACTS_SPEC--> Spec (+ SPEC_IMPACTED_BY)
     - TRImpact --IMPACTS_SECTION--> Section (+ SECTION_IMPACTED_BY)
     - TR --TARGET_RELEASE--> Release
     - TR --RELATED_TO_WORK_ITEM--> WorkItem (+ HAS_RELATED_TR)
     - TR --REFERENCES_TR--> TR (+ REFERENCED_BY_TR)

Spec: docs/tsg/RAN/formal/RAN1/phase-5/design-spec/tdoc_ontology_specs(TR).md
Neo4j 관계명: UPPER_SNAKE_CASE (Phase-2/3/4 패턴 준수)

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: TRImpact는 근거 상태를 갖는 주장 기록이며 검증된 주장만 인과 대상으로 연결한다.
Cycle: 원래 매핑/후보 보존 → 출처검증 게이트 → 정식 인과관계.
배경: 절의 존재와 주제 대응만으로 완료 반영을 단정하지 않는다.
사용: 기존 CLI를 사용하며 검증된 주장과 명시적 후보를 함께 적재한다.
LLM 호출: 없음.
"""

import csv
import json
import os
import re
import sys
from pathlib import Path
from neo4j import GraphDatabase

# === 경로 설정 ===
PROJECT_ROOT = Path(__file__).resolve().parents[7]

_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import assess_impacts, load_assessed_impact_nodes, link_assessed_impact_targets, load_study_assertions  # noqa: E402

# 공용 credentials 모듈이 저장소 루트의 .env와 환경변수에서 자격증명을 읽는다.
# 각 적재기에는 별도의 평문 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from ontology.jsonld_context import reference_identifier  # noqa: E402
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "RAN1"
TR_WORKITEM_CSV = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN1" / "tr_workitem_mapping.csv"

# Neo4j 연결
from common.operation_targets import child_neo4j_uri  # noqa: E402

NEO4J_URI = child_neo4j_uri("RAN1", axis.bolt_uri("RAN1"))
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()

BATCH_SIZE = 500


def load_jsonld(filename: str, optional: bool = False) -> list[dict]:
    """JSON-LD @graph에서 인스턴스 로드.

    optional=True인 파일(예: spec_section_dynamic.jsonld)은 부재 시 []를 반환한다.
    이 파일은 동적 인스턴스가 있을 때만 생성되므로 부재가 정상이다.

    읽은 파일에 `@graph` 목록이 없으면 멈춘다. 빈 목록으로 넘어가면 노드를 하나도 MERGE 하지
    않고도 적재 완료를 찍고 정상 종료한다.
    """
    path = INSTANCES_DIR / filename
    if optional and not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    graph = data.get("@graph") if isinstance(data, dict) else None
    if not isinstance(graph, list):
        print(f"   ❌ {path}: @graph 목록을 읽지 못함")
        sys.exit(1)
    return graph


def uri_to_id(uri: str) -> str:
    """URI에서 ID 추출: tr:38.769 → 38.769, trimpact:38.769-38.211 → 38.769-38.211"""
    return reference_identifier(uri)


def to_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def validate_input_graphs(trs, impacts, dynamic):
    """필수 TR 신원과 각 그래프의 레코드 형태를 쓰기 전에 확인한다."""
    if not trs:
        raise ValueError("technical_reports.jsonld: empty TechnicalReport input")
    for name, rows, key in (("TechnicalReport", trs, "trNumber"),
                            ("TRImpact", impacts, "trImpactId"),
                            ("dynamic Spec", dynamic, None)):
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f"{name}: record must be an object")
            if key is None:
                continue
            identity = row.get(key)
            if not isinstance(identity, str) or not identity.strip() or identity != identity.strip():
                raise ValueError(f"{name}: {key} must be a nonempty trimmed string")
            if identity in seen:
                raise ValueError(f"{name}: duplicate {key}: {identity}")
            seen.add(identity)


# ---------------------------------------------------------------------------
# Step 1: Indexes
# ---------------------------------------------------------------------------
def create_indexes(session):
    """Phase-5 전용 인덱스 생성."""
    indexes = [
        "CREATE INDEX IF NOT EXISTS FOR (tr:TechnicalReport) ON (tr.trNumber)",
        "CREATE INDEX IF NOT EXISTS FOR (ti:TRImpact) ON (ti.trImpactId)",
    ]
    for idx in indexes:
        session.run(idx)
    print(f"  ✅ Ensured {len(indexes)} indexes (IF NOT EXISTS)")


# ---------------------------------------------------------------------------
# Step 2: TechnicalReport 노드
# ---------------------------------------------------------------------------
def load_tr_nodes(session, trs: list[dict]) -> int:
    """TechnicalReport 노드 생성.
    Spec §3.1: studyItemRpNumber, workItemRpNumber 포함."""
    count = 0
    for i in range(0, len(trs), BATCH_SIZE):
        batch = trs[i : i + BATCH_SIZE]
        params = []
        for tr in batch:
            params.append({
                "trNumber": tr.get("trNumber", ""),
                "trVersion": tr.get("trVersion", ""),
                "trTitle": tr.get("trTitle", ""),
                "trStatus": tr.get("trStatus", ""),
                "scope": tr.get("scope", ""),
                "conclusions": tr.get("conclusions", ""),
                "studyItemRpNumber": tr.get("studyItemRpNumber", ""),
                "workItemRpNumber": tr.get("workItemRpNumber", ""),
            })
        result = session.run(
            """
            UNWIND $batch AS tr
            MERGE (t:TechnicalReport {trNumber: tr.trNumber})
            SET t.trVersion = CASE WHEN tr.trVersion <> '' THEN tr.trVersion ELSE null END,
                t.trTitle = CASE WHEN tr.trTitle <> '' THEN tr.trTitle ELSE null END,
                t.trStatus = CASE WHEN tr.trStatus <> '' THEN tr.trStatus ELSE null END,
                t.scope = CASE WHEN tr.scope <> '' THEN tr.scope ELSE null END,
                t.conclusions = CASE WHEN tr.conclusions <> '' THEN tr.conclusions ELSE null END,
                t.studyItemRpNumber = CASE WHEN tr.studyItemRpNumber <> '' THEN tr.studyItemRpNumber ELSE null END,
                t.workItemRpNumber = CASE WHEN tr.workItemRpNumber <> '' THEN tr.workItemRpNumber ELSE null END
            RETURN count(t) AS cnt
            """,
            batch=params,
        )
        count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Step 3: TRImpact 노드
# ---------------------------------------------------------------------------
def load_trimpact_nodes(session, impacts: list[dict]) -> int:
    """Persist reviewed and pending assertion records with their evidence state."""
    count = load_assessed_impact_nodes(session, PROJECT_ROOT, "RAN1", impacts)
    return count



# ---------------------------------------------------------------------------
# Step 4: 동적 Spec 노드 (Phase-1에 없는 것)
# ---------------------------------------------------------------------------
def load_dynamic_specs(session, dynamic: list[dict]) -> int:
    """Phase-1 에 없는 impactsSpec 의 대표 Spec 노드를 만든다 (Spec §5.1).

    생성기는 Phase-1 목록에 없는 impactsSpec 만 `spec_section_dynamic.jsonld` 에 싣는다.
    대표(`specRelease` 없음)가 이미 있으면 건드리지 않고, 없을 때만 Phase-1 loader
    (`MERGE (s:Spec {id: item['@id']})`)와 같은 `id` 로 만든다. id 가 없으면 뒤에 그 번호가
    Phase-1 목록에 들어올 때 Phase-1 이 이 허브를 못 찾고 둘째 허브를 만든다.
    이번 실행에 새로 만든 수만 센다.

    Section 은 이 파일에 오지 않는다. 생성기는 release 키가 없는 Section 을 만들지 않고,
    IMPACTS_SECTION 은 release-aware 코퍼스에서 찾은 기존 Section 에만 건다.
    """
    others = [d for d in dynamic if d.get("@type") != "Spec"]
    if others:
        print(f"   ⚠️ Spec 이 아닌 동적 인스턴스 {len(others)}건은 적재하지 않는다 "
              "(생성기를 다시 돌려 파일을 새로 만들 것)")
    count = 0
    for sp in dynamic:
        if sp.get("@type") != "Spec" or not sp.get("specNumber"):
            continue
        sn = sp["specNumber"]
        result = session.run(
            """
            OPTIONAL MATCH (h:Spec {specNumber: $specNumber}) WHERE h.specRelease IS NULL
            WITH h WHERE h IS NULL
            MERGE (s:Spec {id: $specId})
            ON CREATE SET s._dynamicCreated = true, s._createdBy = 'Phase-5'
            SET s.specNumber = $specNumber,
                s.specTitle = coalesce(s.specTitle, $specTitle)
            RETURN count(s) AS cnt
            """,
            specNumber=sn,
            specId=f"tdoc:spec/{sn.replace('.', '_')}",
            specTitle=sp.get("specTitle"),
        )
        count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Step 5: Release 노드 생성 (CQ4-1 지원)
# ---------------------------------------------------------------------------
def _release_name(tr: dict) -> str:
    """`release:Rel-18` → `Rel-18`. `Rel-NN` 꼴이 아니면 빈 문자열."""
    name = uri_to_id(tr.get("targetRelease", ""))
    return name if re.fullmatch(r"Rel-\d+", name) else ""


def _release_id(release_name: str) -> str:
    """Phase-1 Release `@id` 규약: `Rel-18` → `tdoc:release/Rel_18`."""
    return f"tdoc:release/{release_name.replace('-', '_')}"


def create_release_nodes(session, trs: list[dict]) -> int:
    """TR의 targetRelease에서 Release 노드를 찾거나 만든다.

    Phase-1 loader(`MERGE (r:Release {id: item['@id']})`)와 같은 `id` 로 MERGE 한다. 이름으로
    MERGE 하면 Phase-1 에 없는 Release 가 `id` 없이 생기고, 뒤에 Phase-1 이 그 Release 를
    적재할 때 둘째 노드를 만든다. `Rel-NN` 꼴이 아닌 값은 Release 가 아니므로 만들지 않는다.
    """
    releases = {_release_name(tr) for tr in trs} - {""}
    if not releases:
        return 0

    params = [{"releaseId": _release_id(r), "releaseName": r} for r in releases]
    result = session.run(
        """
        UNWIND $batch AS rel
        MERGE (r:Release {id: rel.releaseId})
        ON CREATE SET r.releaseName = rel.releaseName
        RETURN count(r) AS cnt
        """,
        batch=params,
    )
    return result.single()["cnt"]


# ---------------------------------------------------------------------------
# Step 6: 관계 생성
# ---------------------------------------------------------------------------
def create_tr_impact_relations(session, trs: list[dict]) -> int:
    """TR --HAS_TR_IMPACT--> TRImpact 관계 생성."""
    count = 0
    for tr in trs:
        tr_number = tr.get("trNumber", "")
        impact_ids = to_list(tr.get("hasTRImpact", []))

        for impact_id in impact_ids:
            # trimpact:38.769-38.211 → 38.769-38.211
            impact_id_clean = uri_to_id(impact_id)
            result = session.run(
                """
                MATCH (tr:TechnicalReport {trNumber: $trNumber})
                MATCH (ti:TRImpact {trImpactId: $impactId})
                MERGE (tr)-[:HAS_TR_IMPACT]->(ti)
                MERGE (ti)-[:IMPACT_OF_TR]->(tr)
                RETURN count(*) AS cnt
                """,
                trNumber=tr_number,
                impactId=impact_id_clean,
            )
            count += result.single()["cnt"]
    return count


def create_impact_spec_relations(session, impacts: list[dict]) -> int:
    """Link verified causal targets and explicit candidate targets separately."""
    return link_assessed_impact_targets(session, PROJECT_ROOT, "RAN1", impacts, target="spec")



def create_impact_section_relations(session, impacts: list[dict]) -> int:
    """Link verified causal targets and explicit candidate targets separately."""
    return link_assessed_impact_targets(session, PROJECT_ROOT, "RAN1", impacts, target="section")



def create_tr_release_relations(session, trs: list[dict]) -> int:
    """유효한 Release를 찾은 뒤 선택 TR의 TARGET_RELEASE를 최신 값으로 맞춘다."""
    count = 0
    for tr in trs:
        tr_number = tr.get("trNumber", "")
        release_name = _release_name(tr)

        if release_name:
            # Phase-1 MERGE 키(`id`)로 찾는다.
            result = session.run(
                """
                MATCH (tr:TechnicalReport {trNumber: $trNumber})
                MATCH (r:Release {id: $releaseId})
                OPTIONAL MATCH (tr)-[previous:TARGET_RELEASE]->(previousRelease)
                WHERE previousRelease <> r
                DELETE previous
                WITH DISTINCT tr, r
                MERGE (tr)-[:TARGET_RELEASE]->(r)
                RETURN count(*) AS cnt
                """,
                trNumber=tr_number,
                releaseId=_release_id(release_name),
            )
            count += result.single()["cnt"]
    return count


def load_tr_workitem_mapping() -> dict[str, list[str]]:
    """tr_workitem_mapping.csv 로드 → {trNumber: [workItemCode, ...]}

    CSV 가 없으면 멈춘다. 건너뛰면 RELATED_TO_WORK_ITEM 이 말없이 0 이 되고
    그 관계에 기대는 CQ 만 뒤늦게 NO_DATA 로 드러난다."""
    mapping: dict[str, list[str]] = {}
    if not TR_WORKITEM_CSV.exists():
        print(f"   ❌ {TR_WORKITEM_CSV} not found")
        sys.exit(1)
    with open(TR_WORKITEM_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or not {"trNumber", "workItemCode"}.issubset(reader.fieldnames):
            raise ValueError(f"{TR_WORKITEM_CSV}: trNumber/workItemCode columns required")
        for row in reader:
            if None in row or any(not isinstance(row.get(key), str)
                                  for key in ("trNumber", "workItemCode")):
                raise ValueError(f"{TR_WORKITEM_CSV}: malformed TR/WorkItem row")
            tr = row["trNumber"].strip()
            wi = row["workItemCode"].strip()
            if tr and wi:
                mapping.setdefault(tr, []).append(wi)
    return mapping


def create_tr_workitem_relations(session, trs: list[dict], *, mapping=None) -> int:
    """TR --RELATED_TO_WORK_ITEM--> WorkItem 관계 생성.
    Spec §7 OP: relatedToWorkItem / hasRelatedTR
    사람이 만든 tr_workitem_mapping.csv 의 workItemCode 로 WorkItem 을 찾는다.
    CSV 내용이 맞는지는 여기서 점검하지 않는다(만드는 스크립트가 없다)."""
    if mapping is None:
        mapping = load_tr_workitem_mapping()
    if not mapping:
        return 0

    # 진단: Neo4j WorkItem 노드 수 확인
    wi_result = session.run("MATCH (wi:WorkItem) RETURN count(wi) AS cnt")
    wi_total = wi_result.single()["cnt"]
    print(f"   [diag] Neo4j WorkItem 노드: {wi_total}개, CSV 매핑: {len(mapping)}개 TR")

    count = 0
    missed = []
    for tr in trs:
        tr_number = tr.get("trNumber", "")
        wi_codes = mapping.get(tr_number, [])

        for wi_code in wi_codes:
            result = session.run(
                """
                MATCH (tr:TechnicalReport {trNumber: $trNumber})
                MATCH (wi:WorkItem {workItemCode: $workItemCode})
                MERGE (tr)-[:RELATED_TO_WORK_ITEM]->(wi)
                MERGE (wi)-[:HAS_RELATED_TR]->(tr)
                RETURN count(*) AS cnt
                """,
                trNumber=tr_number,
                workItemCode=wi_code,
            )
            cnt = result.single()["cnt"]
            if cnt == 0:
                missed.append((tr_number, wi_code))
            count += cnt

    if missed:
        print(f"   [diag] 매칭 실패 {len(missed)}건:")
        for tr_num, wi_code in missed[:5]:
            print(f"          TR={tr_num}, WI={wi_code}")
    return count


def create_tr_reference_relations(session, trs: list[dict]) -> int:
    """TR --REFERENCES_TR--> TR, TR <--REFERENCED_BY_TR-- TR 관계 생성.
    TTL OP: referencesTR / referencedByTR (owl:inverseOf)
    JSON-LD referencesTR 필드 기반. 자기 자신을 인용한 경우는 잇지 않는다."""
    count = 0
    for tr in trs:
        refs = tr.get("referencesTR", [])
        if isinstance(refs, str):
            refs = [refs]

        tr_number = tr.get("trNumber", "")
        for ref_tr in refs:
            # ref_tr 형식: "tr:38.xxx" → trNumber "38.xxx" 추출
            ref_number = uri_to_id(ref_tr)
            result = session.run(
                """
                MATCH (src:TechnicalReport {trNumber: $srcNumber})
                MATCH (tgt:TechnicalReport {trNumber: $tgtNumber})
                WHERE src <> tgt
                MERGE (src)-[:REFERENCES_TR]->(tgt)
                MERGE (tgt)-[:REFERENCED_BY_TR]->(src)
                RETURN count(*) AS cnt
                """,
                srcNumber=tr_number,
                tgtNumber=ref_number,
            )
            count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    print("=" * 60)
    print("Phase-5 Step-2: Neo4j Loading")
    print("=" * 60)
    print(f"Input: {INSTANCES_DIR}")
    print(f"Neo4j: {NEO4J_URI}")
    print()

    # JSON-LD 로드
    print("📂 Loading JSON-LD files...")
    trs = load_jsonld("technical_reports.jsonld")
    impacts = load_jsonld("tr_impacts.jsonld")
    dynamic = load_jsonld("spec_section_dynamic.jsonld", optional=True)
    validate_input_graphs(trs, impacts, dynamic)
    mapping = load_tr_workitem_mapping()
    print(f"   TechnicalReport: {len(trs)}")
    print(f"   TRImpact: {len(impacts)}")
    print(f"   Dynamic Spec: {len(dynamic)}")

    # Neo4j 연결
    assess_impacts(PROJECT_ROOT, "RAN1", impacts)
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    try:
        with driver.session() as session:
            # Step 1: 인덱스
            print("\n📋 Step 1: Creating indexes...")
            create_indexes(session)

            with session.begin_transaction() as transaction:
                # Step 2: TechnicalReport 노드
                print("\n📋 Step 2: Loading TechnicalReport nodes...")
                tr_count = load_tr_nodes(transaction, trs)
                print(f"   ✅ MERGE {tr_count} TechnicalReport nodes (기존 노드 포함)")

                # Step 3: TRImpact 노드
                print("\n📋 Step 3: Loading TRImpact nodes...")
                impact_count = load_trimpact_nodes(transaction, impacts)
                print(f"   ✅ MERGE {impact_count} TRImpact nodes (기존 노드 포함)")

                # Step 4: 동적 Spec 노드
                print("\n📋 Step 4: Loading dynamic Spec nodes...")
                spec_count = load_dynamic_specs(transaction, dynamic)
                print(f"   ✅ Created {spec_count} dynamic Spec nodes")

                # Step 5: Release 노드 (CQ4-1 지원)
                print("\n📋 Step 5: Loading Release nodes...")
                release_count = create_release_nodes(transaction, trs)
                print(f"   ✅ MERGE {release_count} Release nodes (Phase-1 에 있던 노드 포함)")

                # Step 6: 관계 생성
                print("\n📋 Step 6: Creating relationships...")

                rel1 = create_tr_impact_relations(transaction, trs)
                print(f"   ✅ TR --HAS_TR_IMPACT--> TRImpact: {rel1}")

                rel2 = create_impact_spec_relations(transaction, impacts)
                print(f"   ✅ TRImpact --IMPACTS_SPEC--> Spec: {rel2}")

                rel3 = create_impact_section_relations(transaction, impacts)
                print(f"   ✅ TRImpact --IMPACTS_SECTION--> Section: {rel3}")

                rel4 = create_tr_release_relations(transaction, trs)
                expected_releases = sum(bool(_release_name(tr)) for tr in trs)
                if rel4 != expected_releases:
                    raise RuntimeError("TARGET_RELEASE endpoints do not cover the selected reports")
                print(f"   ✅ TR --TARGET_RELEASE--> Release: {rel4}")

                rel5 = create_tr_workitem_relations(transaction, trs, mapping=mapping)
                print(f"   ✅ TR --RELATED_TO_WORK_ITEM--> WorkItem: {rel5}")

                rel6 = create_tr_reference_relations(transaction, trs)
                print(f"   ✅ TR --REFERENCES_TR--> TR: {rel6}")

                if tr_count != len(trs):
                    raise RuntimeError(f"TechnicalReport count mismatch: {tr_count} != {len(trs)}")
                transaction.commit()

                # 통계
                print("\n" + "=" * 60)
                print("📊 Loading Statistics")
                print("=" * 60)
                print("   Nodes:")
                print(f"     - TechnicalReport: {tr_count}")
                print(f"     - TRImpact: {impact_count}")
                print(f"     - Dynamic Spec: {spec_count}")
                print(f"     - Release: {release_count}")
                print("   Relationships:")
                print(f"     - HAS_TR_IMPACT: {rel1}")
                print(f"     - IMPACTS_SPEC: {rel2}")
                print(f"     - IMPACTS_SECTION: {rel3}")
                print(f"     - TARGET_RELEASE: {rel4}")
                print(f"     - RELATED_TO_WORK_ITEM: {rel5}")
                print(f"     - REFERENCES_TR: {rel6}")
                total_rels = rel1 + rel2 + rel3 + rel4 + rel5 + rel6
                # MERGE 가 찾은 수와 만든 수를 함께 세므로 「이번에 새로 생긴 수」가 아니다.
                print(f"   Total (MERGE): {tr_count + impact_count + spec_count + release_count} nodes, {total_rels} rels")

                print("\n✅ Neo4j loading complete!")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        sys.exit(1)
    finally:
        driver.close()


if __name__ == "__main__":
    main()
