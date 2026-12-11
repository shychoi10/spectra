#!/usr/bin/env python3
"""
Phase-4 Step 2-1: Neo4j 적재
- 입력: ontology/output/tsg/RAN/formal/instances/phase-4/RAN1/ 의 JSON-LD 셋
  (crpacks · cr_extensions · spec_dynamic. 같은 자리의 section_extensions 는 읽지 않는다)
- 적재 순서 (Spec §9 생성 순서에 흡수·정합화를 더한 것):
  1. 인덱스 생성
  2. CRPack 노드
  3. 동적 Spec 노드 (id 키, id 없는 허브는 받아들임)
  4. CR 레이블 보장
  5. 동일 문서의 backfill 노드를 기존 Tdoc 노드에 병합
  6. CR 속성 확장 (backfill CR 에는 CR 서식의 제목 · MODIFIES · RELATED_TO 도)
  7. belongsToCRPack/hasCR 양방향
  8. affectsCore/Test/OMSpec
  9. modifiesSection/modifiedByCR 양방향
  10. 정합화(reconcile)

Spec: tdoc_ontology_specs(CR).md
Neo4j 관계명: UPPER_SNAKE_CASE (Phase-2/3 패턴 준수)

이 적재기가 만드는 것(CRPack 노드 · BELONGS_TO_CR_PACK/HAS_CR · AFFECTS_*_SPEC ·
CR 발 MODIFIES_SECTION/MODIFIED_BY_CR · `_createdBy='phase-4-backfill'` CR 노드 · CR 의
CR-Form 속성 reasonForChange/summaryOfChange/consequencesIfNotApproved)은 이 적재기가
관리한다. 적재 뒤 이 노드·간선·속성을 입력 JSON-LD와 일치시킨다(reconcile).
MERGE만 수행하면 이전 입력에서 생성한 값이 남으므로, 현재 입력에 없는 소유 데이터도 정리한다.
`--dry-run`은 데이터를 쓰지 않고 병합·삭제 대상을 센다.

backfill CR 노드에는 Phase-1 의 신원(`:Tdoc` 라벨 · `id`)이 없어, 뒤에 Phase-1 이 같은 tdocNumber 의
Tdoc 을 적재하면 `MERGE (t:Tdoc {id})` 가 이 노드를 못 찾고 둘째 노드를 만든다. 그러면
`MATCH (c:CR {tdocNumber})` 가 둘을 함께 잡아 간선·속성이 두 벌이 된다. 적재 전에 그런 backfill
노드를 기존 Tdoc 노드에 병합한다. 다른 생성 코드의 간선(Email 층 ANCHORS 등)은 같은
tdocNumber의 Tdoc 노드로 옮기고, 이 적재기가 관리하는 간선·속성은 현재 입력으로 다시 쓴다.

AFFECTS_*_SPEC 은 release-blind 인 허브 Spec(`specRelease IS NULL`)에만 단다. `specNumber` 로만
MATCH 하면 같은 번호의 release-키 Spec 변형에도 모두 붙어, CR 이 적지 않은 release 를 고쳤다는
거짓 간선이 된다. 정합화는 허브가 아닌 Spec 으로 간 이 간선을 입력과 무관하게 지운다.

Phase-1 입력에 없는 CR은 backfill 노드로 생성되므로, Phase-1이 Tdoc List에서 채우는 제목과
MODIFIES(→ Spec) · RELATED_TO(→ WorkItem) 간선이 없다. 그 CR 에는 Phase-4 파서 산출
(`parsed_cr/RAN1/cr_documents.json`)의 CR 서식 값으로 셋을 채운다(`cr_backfill_form`). Phase-1 노드의
값은 덮어쓰지 않고, 채운 제목에는 `titleSource='cr-form'`, 단 간선에는 `_createdBy='phase-4-backfill'` 를
적는다. 대상 Spec · WorkItem 노드가 없으면 만들지 않고 센다.
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from neo4j import GraphDatabase

# === 경로 설정 ===
PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 자격증명은 공통 credentials 모듈이 저장소 루트의 `.env`와 환경변수에서 읽는다.
# 개별 적재기에는 평문 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-4" / "RAN1"
CR_DOCUMENTS = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_cr" / "RAN1" / "cr_documents.json"
_FORMAL_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_FORMAL_COMMON) not in sys.path:
    sys.path.append(str(_FORMAL_COMMON))
from cr_backfill_form import fill_backfill_form, load_form_records, reconcile_backfill_form  # noqa: E402
from cr_number_sheet import REPORT_NAME, load_number_records, reconcile_cr_numbers  # noqa: E402

# Neo4j 연결
from common.operation_targets import child_neo4j_uri  # noqa: E402

NEO4J_URI = child_neo4j_uri("RAN1", axis.bolt_uri("RAN1"))
CRNUMBER_REPORT = axis.tree_path("logs", wg="RAN1", phase=4) / REPORT_NAME
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()

BATCH_SIZE = 500


def _input_graph(data, label):
    """빈 목록과 잘못된 JSON-LD 구조를 구분한다."""
    if not isinstance(data, dict) or not isinstance(data.get("@graph"), list):
        raise ValueError(f"{label}: @graph 목록이 필요합니다")
    graph = data["@graph"]
    if any(not isinstance(row, dict) for row in graph):
        raise ValueError(f"{label}: 각 항목은 객체여야 합니다")
    return graph


def _input_rows(rows, label):
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"{label}: 객체 목록이 필요합니다")
    return rows


def _input_text(value, label, allow_none=False):
    if allow_none and value is None:
        return
    if not isinstance(value, str):
        raise ValueError(f"{label}: 문자열이 필요합니다")


def _input_key(value, label):
    """현재 입력과 기존 노드를 대조할 수 있도록 비어 있지 않은 문자열 키를 요구한다."""
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label}: 빈 문자열이 아닌 키가 필요합니다")


def _input_refs(value, label, allow_none=False):
    if allow_none and value is None:
        return
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
        raise ValueError(f"{label}: 문자열 또는 문자열 목록이 필요합니다")


def _input_property(value, label):
    """기존 nullable/scalar 속성을 보존하고 JSON 객체·중첩 목록을 거부한다."""
    scalar = (str, int, float, bool)
    if value is None or isinstance(value, scalar):
        return
    if isinstance(value, list) and all(isinstance(v, scalar) for v in value):
        return
    raise ValueError(f"{label}: 스칼라 속성 또는 스칼라 목록이 필요합니다")


def _accept_cr_inputs(crpacks, cr_exts, specs_dyn):
    for rows, label in ((crpacks, "crpacks"), (cr_exts, "cr_extensions"), (specs_dyn, "spec_dynamic")):
        _input_rows(rows, label)
    # 정합화는 이 두 목록 밖의 팩 · 소속 간선 · CR-Form 속성 · backfill CR 을 지운다. 빈 목록을 정상 입력으로
    # 받으면 이 적재기가 소유한 것이 모두 지워진다. Spec 은 CRPack 마다 hasCR 1..* 이고 CR 확장 수가 0 이 아니라
    # (Appendix P4-V03 · P4-V04) 빈 목록은 입력이 망가진 것이다. 동적 Spec 은 Phase-1 밖 번호가 없으면 빌 수 있다.
    for rows, label in ((crpacks, "crpacks"), (cr_exts, "cr_extensions")):
        if not rows:
            raise ValueError(f"{label}: 빈 목록이라 정합화가 소유 노드를 모두 지웁니다")
    for cp in crpacks:
        _input_key(cp.get("tdoc:crPackId"), "crPackId")
        _input_refs(cp.get("hasCR", []), "hasCR")
        _input_property(cp.get("tdoc:tsgMeeting"), "tsgMeeting")
    for cr in cr_exts:
        _input_key(cr.get("@id"), "CR @id")
        if cr.get("belongsToCRPack"):
            _input_text(cr["belongsToCRPack"], "belongsToCRPack")
        for _, field, _ in AFFECTS_FIELDS:
            _input_refs(cr.get(field), field, allow_none=True)
        _input_refs(cr.get("modifiesSection"), "modifiesSection", allow_none=True)
        for field in ("tdoc:reasonForChange", "tdoc:summaryOfChange", "tdoc:consequencesIfNotApproved"):
            _input_property(cr.get(field), field)
    for spec in specs_dyn:
        number = spec.get("tdoc:specNumber", "")
        if spec.get("@id"):
            _input_text(spec["@id"], "Spec @id")
            _input_property(number, "specNumber")
            if isinstance(number, list):
                raise ValueError("specNumber 는 집합 키가 될 수 있어야 합니다")
        else:
            _input_text(number, "specNumber")


def load_jsonld(filename: str) -> list[dict]:
    """JSON-LD @graph에서 인스턴스 로드."""
    path = INSTANCES_DIR / filename
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return _input_graph(data, filename)


def uri_to_id(uri: str) -> str:
    """URI에서 ID 추출: tdoc:crpack/RP-180200 → RP-180200"""
    if "/" in uri:
        return uri.rsplit("/", 1)[-1]
    # tdoc:R1-2308734 → R1-2308734
    return uri.replace("tdoc:", "")


def to_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


# ---------------------------------------------------------------------------
# Step 0: CR 레이블 보장
# ---------------------------------------------------------------------------
def ensure_cr_labels(session, cr_exts: list[dict]) -> int:
    """Phase-1에서 :CR 미분류된 Tdoc에 :CR 레이블 추가.

    Phase-1 @type 분류에서 일부 CR 이 'tdoc:Tdoc' 으로만 분류되면 :CR 레이블이 없어, 이어지는
    `MATCH (c:CR ...)` 가 그 CR 을 말없이 건너뛴다. 그래서 속성 확장 전에 입력 JSON-LD 기준으로
    레이블을 붙인다.
    """
    tdoc_numbers = [uri_to_id(cr["@id"]) for cr in cr_exts]

    # :CR 레이블이 없지만 :Tdoc으로 존재하는 노드에 :CR 추가
    result = session.run(
        """
        UNWIND $tdocs AS num
        MATCH (t:Tdoc {tdocNumber: num})
        WHERE NOT t:CR
        SET t:CR
        RETURN count(t) AS cnt
        """,
        tdocs=tdoc_numbers,
    )
    fixed = result.single()["cnt"]
    if fixed > 0:
        print(f"  [ensure_cr_labels] {fixed}개 Tdoc에 :CR 레이블 추가 (Phase-1 미분류 보정)")
    return fixed


# ---------------------------------------------------------------------------
# Step 1: Indexes
# ---------------------------------------------------------------------------
def create_indexes(session):
    """CRPack 인덱스 생성."""
    indexes = [
        "CREATE INDEX IF NOT EXISTS FOR (cp:CRPack) ON (cp.crPackId)",
    ]
    for idx in indexes:
        session.run(idx)
    print(f"  Created {len(indexes)} indexes")


# ---------------------------------------------------------------------------
# Step 2: CRPack 노드
# ---------------------------------------------------------------------------
def load_crpack_nodes(session, crpacks: list[dict]) -> int:
    """CRPack 노드 생성."""
    count = 0
    for i in range(0, len(crpacks), BATCH_SIZE):
        batch = crpacks[i : i + BATCH_SIZE]
        params = []
        for cp in batch:
            params.append({
                "crPackId": cp.get("tdoc:crPackId", ""),
                "tsgMeeting": cp.get("tdoc:tsgMeeting", ""),
            })
        result = session.run(
            """
            UNWIND $batch AS cp
            MERGE (pack:CRPack {crPackId: cp.crPackId})
            SET pack.tsgMeeting = CASE WHEN cp.tsgMeeting <> '' THEN cp.tsgMeeting ELSE null END
            RETURN count(pack) AS cnt
            """,
            batch=params,
        )
        count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Step 3: 동적 Spec 노드
# ---------------------------------------------------------------------------
def load_dynamic_specs(session, specs: list[dict]) -> int:
    """Phase-1에 없는 Spec 허브 노드 생성.

    MERGE 키는 Phase-1 loader(`MERGE (s:Spec {id: item['@id']})`)와 같은 `id` 다. specNumber 를
    키로 쓰면 id 없는 허브가 생기고, 뒤에 그 번호가 Phase-1 목록에 들어오면 Phase-1 이 그 허브를
    찾지 못해 허브 노드를 중복 생성하고 같은 spec의 간선이 두 노드에 분산된다.
    앞선 적재나 specNumber 로 MERGE 하는 다른 생성 코드가 남긴 id 없는 허브가 있으면 새로 만들지
    않고 그 노드에 id를 부여한다. 곧바로 id로 MERGE하면 기존 노드와 별도로 중복 노드가 생성된다.
    입력 레코드에 @id 가 없을 때만 정본 규약대로 재구성한다.
    """
    if not specs:
        return 0
    params = []
    for s in specs:
        spec_number = s.get("tdoc:specNumber", "")
        spec_id = s.get("@id") or f"tdoc:spec/{spec_number.replace('.', '_')}"
        params.append({"specId": spec_id, "specNumber": spec_number})
    result = session.run(
        """
        UNWIND $batch AS s
        OPTIONAL MATCH (h:Spec {specNumber: s.specNumber})
          WHERE h.specRelease IS NULL AND h.id IS NULL
            AND NOT EXISTS { MATCH (:Spec {id: s.specId}) }
        WITH s, head(collect(h)) AS h
        FOREACH (x IN CASE WHEN h IS NULL THEN [] ELSE [h] END | SET x.id = s.specId)
        WITH s
        MERGE (sp:Spec {id: s.specId})
        SET sp.specNumber = s.specNumber
        RETURN count(sp) AS cnt
        """,
        batch=params,
    )
    return result.single()["cnt"]


# ---------------------------------------------------------------------------
# Step 4: CR 속성 확장 (Data Properties)
# ---------------------------------------------------------------------------
def load_cr_extensions(session, cr_exts: list[dict]) -> int:
    """기존 CR 노드에 Data Property 추가."""
    count = 0
    for i in range(0, len(cr_exts), BATCH_SIZE):
        batch = cr_exts[i : i + BATCH_SIZE]
        params = []
        for cr in batch:
            tdoc_number = uri_to_id(cr["@id"])
            params.append({
                "tdocNumber": tdoc_number,
                "reasonForChange": cr.get("tdoc:reasonForChange"),
                "summaryOfChange": cr.get("tdoc:summaryOfChange"),
                "consequencesIfNotApproved": cr.get("tdoc:consequencesIfNotApproved"),
            })
        # MATCH 가 아니라 MERGE 다. Phase-1 Tdoc List 가 다루지 않는 CR 은 Phase-1 노드가 없어,
        # MATCH 면 그 CR 의 속성·간선이 말없이 빠진다. 없는 CR 은 backfill 노드로 만든다.
        result = session.run(
            """
            UNWIND $batch AS cr
            MERGE (c:CR {tdocNumber: cr.tdocNumber})
            ON CREATE SET c._createdBy = 'phase-4-backfill'
            SET c.reasonForChange = cr.reasonForChange,
                c.summaryOfChange = cr.summaryOfChange,
                c.consequencesIfNotApproved = cr.consequencesIfNotApproved
            RETURN count(c) AS cnt
            """,
            batch=params,
        )
        count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Step 5: belongsToCRPack / hasCR
# ---------------------------------------------------------------------------
def crpack_pairs(cr_exts: list[dict], crpacks: list[dict]) -> tuple[set[tuple[str, str]], int]:
    """(tdocNumber, crPackId) — 입력이 요구하는 팩 소속 전부와 hasCR 보완 수.

    소스 2개:
    1. cr_extensions.jsonld의 belongsToCRPack (CR → CRPack)
    2. crpacks.jsonld의 hasCR (CRPack → CR) — CR 문서 없이 Cover Sheet 에만 실린 CR 은 CR 확장이
       없어 belongsToCRPack 도 없다. 그런 CR 의 소속을 hasCR 로 채운다
    """
    # 1) cr_extensions 기반
    pairs = set()
    for cr in cr_exts:
        pack_ref = cr.get("belongsToCRPack")
        if pack_ref:
            pairs.add((uri_to_id(cr["@id"]), uri_to_id(pack_ref)))

    # 2) crpacks.jsonld hasCR 기반 보완
    # Spec Step 6 §4 · §10: belongsToCRPack Functional — CR은 최대 1개 Pack에만 속함
    # 이미 다른 Pack에 속한 CR은 skip
    cr_already_assigned = {t for t, p in pairs}
    hasCR_added = 0
    for cp in crpacks:
        pack_id = cp.get("tdoc:crPackId", "")
        has_cr = cp.get("hasCR", [])
        if isinstance(has_cr, str):
            has_cr = [has_cr]
        for ref in has_cr:
            tdoc = ref.replace("tdoc:", "")
            if tdoc not in cr_already_assigned:
                pairs.add((tdoc, pack_id))
                cr_already_assigned.add(tdoc)
                hasCR_added += 1
    return pairs, hasCR_added


def load_crpack_relationships(session, cr_exts: list[dict], crpacks: list[dict]) -> int:
    """CR ↔ CRPack 양방향 관계 생성. 입력 쌍 가운데 두 끝이 KG 에 있는 수를 센다."""
    pairs, hasCR_added = crpack_pairs(cr_exts, crpacks)
    if hasCR_added:
        print(f"  [hasCR 보완] {hasCR_added}개 CR 추가 연결")

    pairs_list = [{"tdocNumber": t, "crPackId": p} for t, p in pairs]

    count = 0
    for i in range(0, len(pairs_list), BATCH_SIZE):
        batch = pairs_list[i : i + BATCH_SIZE]
        result = session.run(
            """
            UNWIND $batch AS p
            MATCH (c:CR {tdocNumber: p.tdocNumber})
            MATCH (pack:CRPack {crPackId: p.crPackId})
            MERGE (c)-[:BELONGS_TO_CR_PACK]->(pack)
            MERGE (pack)-[:HAS_CR]->(c)
            RETURN count(*) AS cnt
            """,
            batch=batch,
        )
        count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Step 6: affectsCore/Test/OMSpec
# ---------------------------------------------------------------------------
AFFECTS_FIELDS = [
    ("AFFECTS_CORE_SPEC", "affectsCoreSpec", "core"),
    ("AFFECTS_TEST_SPEC", "affectsTestSpec", "test"),
    ("AFFECTS_OM_SPEC", "affectsOMSpec", "om"),
]


def desired_affects(cr_exts: list[dict]) -> set[tuple[str, str, str]]:
    """(tdocNumber, 관계 타입, specNumber) — 입력이 요구하는 교차 spec 간선 전부."""
    want = set()
    for rel_type, prop, _ in AFFECTS_FIELDS:
        for cr in cr_exts:
            for ref in to_list(cr.get(prop)):
                want.add((uri_to_id(cr["@id"]), rel_type, uri_to_id(ref).replace("_", ".")))
    return want


def load_affects_spec(session, cr_exts: list[dict]) -> dict:
    counts = {"core": 0, "test": 0, "om": 0}
    want = desired_affects(cr_exts)

    for rel_type, _, label in AFFECTS_FIELDS:
        pairs = [{"tdocNumber": t, "specNumber": sn} for t, r, sn in sorted(want) if r == rel_type]

        if not pairs:
            continue

        for i in range(0, len(pairs), BATCH_SIZE):
            batch = pairs[i : i + BATCH_SIZE]
            result = session.run(
                f"""
                UNWIND $batch AS p
                MATCH (c:CR {{tdocNumber: p.tdocNumber}})
                MATCH (sp:Spec {{specNumber: p.specNumber}}) WHERE sp.specRelease IS NULL
                MERGE (c)-[:{rel_type}]->(sp)
                RETURN count(*) AS cnt
                """,
                batch=batch,
            )
            counts[label] += result.single()["cnt"]

    return counts


# ---------------------------------------------------------------------------
# Step 7: modifiesSection / modifiedByCR
# ---------------------------------------------------------------------------
def desired_sections(cr_exts: list[dict]) -> set[tuple[str, str]]:
    """(tdocNumber, sectionId) — 입력이 요구하는 CR→Section 간선 전부."""
    return {
        (uri_to_id(cr["@id"]), uri_to_id(ref))
        for cr in cr_exts for ref in to_list(cr.get("modifiesSection"))
    }


def load_modifies_section(session, cr_exts: list[dict]) -> int:
    pairs = [{"tdocNumber": t, "sectionId": sid} for t, sid in sorted(desired_sections(cr_exts))]

    count = 0
    for i in range(0, len(pairs), BATCH_SIZE):
        batch = pairs[i : i + BATCH_SIZE]
        result = session.run(
            """
            UNWIND $batch AS p
            MATCH (c:CR {tdocNumber: p.tdocNumber})
            MATCH (sec:Section {sectionId: p.sectionId})
            MERGE (c)-[:MODIFIES_SECTION]->(sec)
            MERGE (sec)-[:MODIFIED_BY_CR]->(c)
            RETURN count(*) AS cnt
            """,
            batch=batch,
        )
        count += result.single()["cnt"]
    return count


OWNED_CR_PROPS = ["reasonForChange", "summaryOfChange", "consequencesIfNotApproved"]
#: Phase-1 이 :CR 로 분류하는 Tdoc 목록 Type(`phase-1/jsonld/03_tdoc_instances.py` 의 `CR_TYPES`).
PHASE1_CR_TYPES = ("CR", "draftCR", "pCR")
OWNED_REL_TYPES = ["BELONGS_TO_CR_PACK", "HAS_CR", "AFFECTS_CORE_SPEC", "AFFECTS_TEST_SPEC",
                   "AFFECTS_OM_SPEC", "MODIFIES_SECTION", "MODIFIED_BY_CR"]


def absorb_backfill_twins(session, dry_run: bool) -> dict[str, int]:
    """같은 tdocNumber의 backfill CR 노드를 기존 Tdoc 노드에 병합한다.

    대상 Tdoc에 :CR 라벨이 없어도 병합한다. 입력 CR에는 앞선 단계가 라벨을 붙이며,
    입력에 없는 문서는 Phase-1이 분류한 Tdoc 노드를 유지한다. `Tdoc:CR`로만 검색하면
    후자의 backfill 노드가 중복으로 남는다. 정합화는 다른 생성 코드의 간선이 붙은
    backfill 노드를 삭제하지 않기 때문이다.

    다른 생성 코드의 간선은 대상 Tdoc으로 옮긴다. 같은 타입·상대 노드·속성의 간선이
    대상에 이미 있으면 중복 간선을 삭제한다. 소유 간선과 CR-Form 속성은 제거하고
    이어지는 적재에서 다시 쓴다. 대상 Tdoc이 둘 이상이면 변경하지 않고 모호한 사례로 센다.
    """
    pairs, ambiguous = [], 0
    for r in session.run("""
            MATCH (bf:CR {_createdBy: 'phase-4-backfill'}) WHERE NOT bf:Tdoc
            MATCH (tw:Tdoc {tdocNumber: bf.tdocNumber})
            RETURN elementId(bf) AS bf, collect(elementId(tw)) AS tws
        """):
        if len(r["tws"]) == 1:
            pairs.append({"bf": r["bf"], "tw": r["tws"][0]})
        else:
            ambiguous += 1
    moved = dropped = 0
    if pairs:
        cnt = lambda q: sum(
            session.run(q, pairs=pairs[i:i + BATCH_SIZE], owned=OWNED_REL_TYPES).single()["n"]
            for i in range(0, len(pairs), BATCH_SIZE)
        )
        # CR 서식 간선(`_createdBy='phase-4-backfill'` 인 MODIFIES · RELATED_TO)은 옮기지 않고 bf 와 함께
        # 지운다. 짝인 Phase-1 노드에는 Tdoc List 가 단 같은 뜻의 간선이 있다.
        match = ("UNWIND $pairs AS p MATCH (bf) WHERE elementId(bf) = p.bf "
                 "MATCH (tw) WHERE elementId(tw) = p.tw ")
        same_in = ("EXISTS { MATCH (x)-[r2]->(tw) WHERE type(r2) = type(r) "
                   "AND properties(r2) = properties(r) }")
        same_out = ("EXISTS { MATCH (tw)-[r2]->(x) WHERE type(r2) = type(r) "
                    "AND properties(r2) = properties(r) }")
        if dry_run:
            dropped = cnt(match + "MATCH (x)-[r]->(bf) WHERE NOT type(r) IN $owned AND coalesce(r._createdBy, '') <> 'phase-4-backfill' AND x <> bf "
                          f"AND {same_in} RETURN count(r) AS n")
            dropped += cnt(match + "MATCH (bf)-[r]->(x) WHERE NOT type(r) IN $owned AND coalesce(r._createdBy, '') <> 'phase-4-backfill' AND x <> bf "
                           f"AND {same_out} RETURN count(r) AS n")
            moved = cnt(match + "MATCH (bf)-[r]-(x) WHERE NOT type(r) IN $owned AND coalesce(r._createdBy, '') <> 'phase-4-backfill' AND x <> bf "
                        "RETURN count(r) AS n") - dropped
        else:
            dropped = cnt(match + "MATCH (x)-[r]->(bf) WHERE NOT type(r) IN $owned AND coalesce(r._createdBy, '') <> 'phase-4-backfill' AND x <> bf "
                          f"AND {same_in} DELETE r RETURN count(*) AS n")
            dropped += cnt(match + "MATCH (bf)-[r]->(x) WHERE NOT type(r) IN $owned AND coalesce(r._createdBy, '') <> 'phase-4-backfill' AND x <> bf "
                           f"AND {same_out} DELETE r RETURN count(*) AS n")
            moved = cnt(match + "MATCH (x)-[r]->(bf) WHERE NOT type(r) IN $owned AND coalesce(r._createdBy, '') <> 'phase-4-backfill' AND x <> bf "
                        "CALL apoc.refactor.to(r, tw) YIELD output RETURN count(output) AS n")
            moved += cnt(match + "MATCH (bf)-[r]->(x) WHERE NOT type(r) IN $owned AND coalesce(r._createdBy, '') <> 'phase-4-backfill' AND x <> bf "
                         "CALL apoc.refactor.from(r, tw) YIELD output RETURN count(output) AS n")
            cnt(match + "DETACH DELETE bf RETURN count(*) AS n")
    return {"backfill twin absorbed": len(pairs), "foreign edges moved to twin": moved,
            "foreign edges already on twin (dropped)": dropped, "backfill twin ambiguous (left)": ambiguous}


def _delete_rels(session, rel_ids: list[str], dry_run: bool) -> int:
    if not dry_run:
        for i in range(0, len(rel_ids), BATCH_SIZE):
            session.run(
                "UNWIND $ids AS rid MATCH ()-[r]->() WHERE elementId(r) = rid DELETE r",
                ids=rel_ids[i:i + BATCH_SIZE],
            )
    return len(rel_ids)


def reconcile(session, cr_exts: list[dict], crpacks: list[dict], specs_dyn: list[dict],
              dry_run: bool, phase1_spec_numbers=None, form_records=None) -> dict[str, int]:
    """이 적재기가 소유한 KG 부분을 입력과 같게 맞춘다. 지운(또는 지울) 수를 돌려준다."""
    _accept_cr_inputs(crpacks, cr_exts, specs_dyn)
    if phase1_spec_numbers is None:
        phase1_spec_numbers = load_phase1_spec_numbers()
    if form_records is None:
        form_records = load_form_records(CR_DOCUMENTS)
    out: dict[str, int] = {}
    pack_ids = {cp.get("tdoc:crPackId", "") for cp in crpacks}
    want_member, _ = crpack_pairs(cr_exts, crpacks)
    want_affects = desired_affects(cr_exts)
    want_sections = desired_sections(cr_exts)
    tdocs = {uri_to_id(cr["@id"]) for cr in cr_exts}

    # CRPack 노드: 입력에 없는 팩은 간선째 지운다.
    stale_packs = [
        r["id"] for r in session.run("MATCH (p:CRPack) RETURN p.crPackId AS id")
        if r["id"] not in pack_ids
    ]
    if stale_packs and not dry_run:
        session.run("MATCH (p:CRPack) WHERE p.crPackId IN $ids DETACH DELETE p", ids=stale_packs)
    out["CRPack"] = len(stale_packs)

    # 팩 소속 간선: 양방향 모두.
    for rel_type, pattern in [
        ("BELONGS_TO_CR_PACK", "(cr:CR)-[r:BELONGS_TO_CR_PACK]->(p:CRPack)"),
        ("HAS_CR", "(p:CRPack)-[r:HAS_CR]->(cr:CR)"),
    ]:
        ids = [
            r["rid"] for r in session.run(
                f"MATCH {pattern} RETURN elementId(r) AS rid, cr.tdocNumber AS t, p.crPackId AS p"
            )
            if (r["t"], r["p"]) not in want_member
        ]
        out[rel_type] = _delete_rels(session, ids, dry_run)

    # 교차 spec 간선 — 허브가 아닌 Spec 으로 간 것은 입력에 있어도 틀린 간선이다.
    for rel_type, _, _ in AFFECTS_FIELDS:
        ids = [
            r["rid"] for r in session.run(
                f"MATCH (cr:CR)-[r:{rel_type}]->(sp:Spec) "
                "RETURN elementId(r) AS rid, cr.tdocNumber AS t, sp.specNumber AS sn, "
                "sp.specRelease IS NULL AS hub"
            )
            if not r["hub"] or (r["t"], rel_type, r["sn"]) not in want_affects
        ]
        out[rel_type] = _delete_rels(session, ids, dry_run)

    # CR 발 Section 간선.
    for rel_type, pattern in [
        ("MODIFIES_SECTION", "(cr:CR)-[r:MODIFIES_SECTION]->(s:Section)"),
        ("MODIFIED_BY_CR", "(s:Section)-[r:MODIFIED_BY_CR]->(cr:CR)"),
    ]:
        ids = [
            r["rid"] for r in session.run(
                f"MATCH {pattern} RETURN elementId(r) AS rid, cr.tdocNumber AS t, s.sectionId AS sid"
            )
            if (r["t"], r["sid"]) not in want_sections
        ]
        out[rel_type] = _delete_rels(session, ids, dry_run)

    # CR-Form 속성: 입력에 없는 CR에 남은 값은 이전 입력의 값이다. 간선만 제거하고 두면
    # 보고서·답변이 그 값을 이 CR 의 변경 이유로 읽는다.
    stale_prop = [
        r["id"] for r in session.run(
            "MATCH (cr:CR) WHERE " + " OR ".join(f"cr.{p} IS NOT NULL" for p in OWNED_CR_PROPS)
            + " RETURN elementId(cr) AS id, cr.tdocNumber AS t"
        )
        if r["t"] not in tdocs
    ]
    if stale_prop and not dry_run:
        session.run(
            "UNWIND $ids AS nid MATCH (cr) WHERE elementId(cr) = nid REMOVE "
            + ", ".join(f"cr.{p}" for p in OWNED_CR_PROPS),
            ids=stale_prop,
        )
    out["CR-Form 속성 (입력 밖 CR)"] = len(stale_prop)

    # CR 서식 값(backfill CR 의 제목 · MODIFIES · RELATED_TO) 가운데 입력이 요구하지 않는 것. 아래에서
    # 다른 생성 코드의 간선 때문에 유지하는 backfill 노드에서도 이전 입력의 값을 제거한다.
    out.update(reconcile_backfill_form(session, form_records, tdocs, dry_run))

    # 입력 밖 backfill CR 노드. 다른 생성 코드의 간선(예: Email 층 ANCHORS)이 붙은 노드는 그 생성 코드의
    # 것이기도 하므로 남기고(소유 간선·속성은 위에서 이미 제거했다) 따로 센다.
    stale_cr, kept = [], []
    for r in session.run("""
            MATCH (cr:CR {_createdBy: 'phase-4-backfill'}) WHERE NOT cr:Tdoc
            OPTIONAL MATCH (cr)-[x]-() WHERE NOT type(x) IN $owned
                AND coalesce(x._createdBy, '') <> 'phase-4-backfill'
            RETURN elementId(cr) AS id, cr.tdocNumber AS t, count(x) AS foreign
        """, owned=OWNED_REL_TYPES):
        if r["t"] not in tdocs:
            (kept if r["foreign"] else stale_cr).append(r["id"])
    if stale_cr and not dry_run:
        session.run("UNWIND $ids AS nid MATCH (n) WHERE elementId(n) = nid DETACH DELETE n", ids=stale_cr)
    out["backfill CR node (입력 밖)"] = len(stale_cr)
    out["backfill CR node kept (foreign edges)"] = len(kept)

    # 동적 Spec 노드. 동적 Spec 은 Phase-1 목록에 없는 번호를 이 적재기가 만든 허브라, 입력의 읽기가
    # 바뀌어 그 번호가 사라지면(예: 옛 읽기의 `38.101-01` → `38.101-1`) 간선만 걷히고 노드가 남는다.
    # Phase-1 목록에도 이번 입력에도 없고 간선이 하나도 없는 허브만 지운다 — 간선이 있으면 다른
    # 생성 코드(예: Email 층 ANCHORS)가 쓰는 노드다. dry-run 은 위 간선을 걷지 않으므로 지금 고아인 것만 센다.
    keep = phase1_spec_numbers | {s.get("tdoc:specNumber", "") for s in specs_dyn}
    stale_spec = [
        r["id"] for r in session.run(
            "MATCH (sp:Spec) WHERE sp.specRelease IS NULL AND NOT (sp)--() "
            "RETURN elementId(sp) AS id, sp.specNumber AS sn"
        )
        if r["sn"] not in keep
    ]
    if stale_spec and not dry_run:
        session.run("UNWIND $ids AS nid MATCH (n) WHERE elementId(n) = nid DELETE n", ids=stale_spec)
    out["동적 Spec node (입력 밖 · 간선 0)"] = len(stale_spec)

    # :CR 레이블. 주의: `ensure_cr_labels` 가 붙인 :CR 은 입력이 바뀌어도 남는다. Tdoc 목록 Type 이 `PHASE1_CR_TYPES`
    # 밖인 Tdoc 은 이 적재기의 입력이 CR 로 받을 때만 :CR 이므로, 입력 CR 문서에도 입력 팩 소속에도 없으면 걷는다.
    # 예: CR 서식이 없어 Phase-4 기록에서 빠진 문서(`cr_attachments.split_no_form`), 옛 입력이 CR 로 잘못 받은
    # `LS in` · `other` · `discussion` 문서. 입력 안의 문서는 Type 이 `other` 여도 CR 로 둔다(Tdoc 목록의 Type 이 틀린
    # CR 이 있다). 소속 간선 · CR-Form 속성은 위에서 `(cr:CR)` 로 걷었으므로 레이블은 맨 끝에 걷는다.
    keep_cr = tdocs | {t for t, _ in want_member}
    stale_label = [
        r["id"] for r in session.run(
            "MATCH (t:Tdoc:CR) WHERE t.type IS NULL OR NOT t.type IN $types "
            "RETURN elementId(t) AS id, t.tdocNumber AS t",
            types=list(PHASE1_CR_TYPES),
        )
        if r["t"] not in keep_cr
    ]
    if stale_label and not dry_run:
        session.run("UNWIND $ids AS nid MATCH (t) WHERE elementId(t) = nid REMOVE t:CR", ids=stale_label)
    out[":CR 레이블 (입력 밖 · Phase-1 비 CR Type)"] = len(stale_label)
    return out


def load_phase1_spec_numbers() -> set[str]:
    """Phase-1 이 적재한 Spec 번호. 동적 Spec 은 이 목록 밖 번호라 정합화가 둘을 가른다."""
    path = INSTANCES_DIR.parent.parent / "phase-1" / INSTANCES_DIR.name / "specs.jsonld"
    with open(path, encoding="utf-8") as f:
        graph = _input_graph(json.load(f), "Phase-1 specs")
    for spec in graph:
        value = spec.get("tdoc:specNumber", "")
        if not (value is None or isinstance(value, (str, int, float, bool))):
            raise ValueError("Phase-1 specNumber 는 스칼라 키여야 합니다")
    numbers = {s.get("tdoc:specNumber", "") for s in graph} - {""}
    # Phase-1 Spec 목록은 비지 않는다. 빈 목록을 받으면 keep 에 이번 동적 번호만 남아 정합화가 간선 없는
    # Phase-1 Spec 허브를 동적 Spec 으로 보고 지우므로, 드라이버를 열기 전에 멈춘다.
    if not numbers:
        raise ValueError("Phase-1 specs: specNumber 가 하나도 없습니다")
    return numbers


# === 메인 ===

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="쓰지 않고 흡수·reconcile 로 바꿀 수만 센다")
    args = ap.parse_args()

    print("=" * 60)
    print("Phase-4 Step 2-1: Neo4j 적재 시작")
    print("=" * 60)

    # JSON-LD 로드
    crpacks = load_jsonld("crpacks.jsonld")
    cr_exts = load_jsonld("cr_extensions.jsonld")
    specs_dyn = load_jsonld("spec_dynamic.jsonld")
    _accept_cr_inputs(crpacks, cr_exts, specs_dyn)
    phase1_spec_numbers = load_phase1_spec_numbers()
    form_records = load_form_records(CR_DOCUMENTS)
    number_records = load_number_records(CR_DOCUMENTS)
    input_tdocs = {uri_to_id(cr["@id"]) for cr in cr_exts}

    print(f"  CRPack: {len(crpacks)}개")
    print(f"  CR extensions: {len(cr_exts)}개")
    print(f"  Dynamic Spec: {len(specs_dyn)}개")
    print(f"  CR 서식 기록: {len(form_records)}개")

    # Neo4j 연결
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    if args.dry_run:
        try:
            with driver.session() as session:
                print("\n[dry-run] 흡수·reconcile 가 바꿀 것:")
                for k, v in absorb_backfill_twins(session, dry_run=True).items():
                    print(f"  {k}: {v}")
                for k, v in reconcile(session, cr_exts, crpacks, specs_dyn, dry_run=True, phase1_spec_numbers=phase1_spec_numbers,
                                      form_records=form_records).items():
                    print(f"  {k}: {v}")
                print("\n[dry-run] backfill CR 에 채울 CR 서식 값:")
                for k, v in fill_backfill_form(session, form_records, input_tdocs, dry_run=True).items():
                    print(f"  {k}: {v}")
                print("\n[dry-run] crNumber 를 CR 시트가 확인한 번호로:")
                for k, v in reconcile_cr_numbers(session, number_records, dry_run=True).items():
                    print(f"  {k}: {v}")
        finally:
            driver.close()
        return 0

    try:
        CRNUMBER_REPORT.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.crnumber-', dir=CRNUMBER_REPORT.parent) as report_work, \
                driver.session() as session:
            staged_report = Path(report_work) / CRNUMBER_REPORT.name
            # Step 1: Indexes
            print("\n[1/8] 인덱스 생성...")
            create_indexes(session)

            db = session.begin_transaction()
            print("[2/8] CRPack 노드 생성...")
            cnt = load_crpack_nodes(db, crpacks)
            print(f"  Created/updated: {cnt} CRPack nodes")

            print("[3/8] 동적 Spec 노드 생성...")
            cnt = load_dynamic_specs(db, specs_dyn)
            print(f"  Created/updated: {cnt} dynamic Spec nodes")

            print("[4/8] CR 레이블 보장...")
            ensure_cr_labels(db, cr_exts)

            print("  backfill 쌍둥이 흡수...")
            for k, v in absorb_backfill_twins(db, dry_run=False).items():
                print(f"    {k}: {v}")

            print("[5/8] CR 속성 확장...")
            cnt = load_cr_extensions(db, cr_exts)
            print(f"  Updated: {cnt} CR nodes")
            print("  backfill CR 에 CR 서식 값(제목 · MODIFIES · RELATED_TO)...")
            for k, v in fill_backfill_form(db, form_records, input_tdocs, dry_run=False).items():
                print(f"    {k}: {v}")
            print("  crNumber 를 CR 시트가 확인한 번호로(바꾼 노드 · 충돌은 {})...".format(CRNUMBER_REPORT.name))
            for k, v in reconcile_cr_numbers(db, number_records, dry_run=False, report_path=staged_report).items():
                print(f"    {k}: {v}")

            print("[6/8] CRPack 관계 생성...")
            cnt = load_crpack_relationships(db, cr_exts, crpacks)
            expected_members, _ = crpack_pairs(cr_exts, crpacks)
            if cnt != len(expected_members):
                raise RuntimeError(f"CRPack membership differs from input: {cnt} != {len(expected_members)}")
            print(f"  Created: {cnt} BELONGS_TO_CR_PACK + HAS_CR pairs")

            print("[7/8] Cross-Spec 관계 생성...")
            counts = load_affects_spec(db, cr_exts)
            expected_affects = desired_affects(cr_exts)
            for relation, _, label in AFFECTS_FIELDS:
                expected = sum(kind == relation for _, kind, _ in expected_affects)
                if counts[label] != expected:
                    raise RuntimeError(f"{relation} differs from input: {counts[label]} != {expected}")
            print(f"  AFFECTS_CORE_SPEC: {counts['core']}")
            print(f"  AFFECTS_TEST_SPEC: {counts['test']}")
            print(f"  AFFECTS_OM_SPEC: {counts['om']}")

            print("[8/8] modifiesSection 관계 생성...")
            cnt = load_modifies_section(db, cr_exts)
            expected_sections = len(desired_sections(cr_exts))
            if cnt != expected_sections:
                raise RuntimeError(f"CR Section relationships differ from input: {cnt} != {expected_sections}")
            print(f"  Created: {cnt} MODIFIES_SECTION + MODIFIED_BY_CR pairs")

            print("\n[reconcile] 입력에 없는 소유 노드·간선·속성 제거...")
            # 적재와 정합화를 한 트랜잭션으로 묶는다. 관계 누락이나 정합화 실패가 나면
            # 노드·속성·양방향 간선을 함께 되돌리고 기존 그래프를 보존한다.
            def reconcile_unit(tx):
                removed = reconcile(tx, cr_exts, crpacks, specs_dyn, dry_run=False,
                                    phase1_spec_numbers=phase1_spec_numbers, form_records=form_records)
                result = tx.run("""
                    MATCH (cp:CRPack)
                    WHERE NOT EXISTS { MATCH (cp)-[:HAS_CR]->() }
                    DETACH DELETE cp
                    RETURN count(cp) AS cnt
                """)
                return removed, result.single()["cnt"]

            removed, deleted = reconcile_unit(db)
            db.commit()
            write_text_atomic(CRNUMBER_REPORT, staged_report.read_text(encoding='utf-8'))
            for k, v in removed.items():
                print(f"  {k}: {v}")

            # Spec §13.1 hasCR 최소 1개 — 빈 CRPack 삭제
            print("\n[검증] 빈 CRPack 삭제 (Spec §13.1)...")
            if deleted:
                print(f"  Deleted: {deleted} empty CRPack nodes")

            # 검증 쿼리
            print("\n" + "=" * 60)
            print("적재 검증")
            print("=" * 60)

            verify_queries = [
                ("CRPack 노드 수", "MATCH (cp:CRPack) RETURN count(cp) AS cnt"),
                ("CR with reasonForChange", "MATCH (c:CR) WHERE c.reasonForChange IS NOT NULL RETURN count(c) AS cnt"),
                ("BELONGS_TO_CR_PACK 관계", "MATCH ()-[r:BELONGS_TO_CR_PACK]->() RETURN count(r) AS cnt"),
                ("HAS_CR 관계", "MATCH ()-[r:HAS_CR]->() RETURN count(r) AS cnt"),
                ("AFFECTS_CORE_SPEC 관계", "MATCH ()-[r:AFFECTS_CORE_SPEC]->() RETURN count(r) AS cnt"),
                ("AFFECTS_TEST_SPEC 관계", "MATCH ()-[r:AFFECTS_TEST_SPEC]->() RETURN count(r) AS cnt"),
                ("AFFECTS_OM_SPEC 관계", "MATCH ()-[r:AFFECTS_OM_SPEC]->() RETURN count(r) AS cnt"),
                ("MODIFIES_SECTION 관계", "MATCH ()-[r:MODIFIES_SECTION]->() RETURN count(r) AS cnt"),
                ("MODIFIED_BY_CR 관계", "MATCH ()-[r:MODIFIED_BY_CR]->() RETURN count(r) AS cnt"),
            ]

            for label, query in verify_queries:
                result = session.run(query)
                cnt = result.single()["cnt"]
                print(f"  {label}: {cnt}")

    finally:
        driver.close()

    print("\n✅ Neo4j 적재 완료!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
