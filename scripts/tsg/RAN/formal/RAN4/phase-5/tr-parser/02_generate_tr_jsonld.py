#!/usr/bin/env python3
"""
Phase-5 Step-1: RAN4 TR JSON-LD 인스턴스 생성
# Spec Step 7 (§6 · §7) — parsed JSON + impact CSV → JSON-LD

입력: ontology/output/tsg/RAN/formal/parsed_tr/RAN4/tr_documents.json
      ontology/input/tsg/RAN/formal/TR/RAN4/tr_impact_mapping.csv
출력: ontology/output/tsg/RAN/formal/instances/phase-5/RAN4/tr_ontology.jsonld

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: TRImpact는 근거 상태를 갖는 주장 기록이며 검증된 주장만 인과 대상으로 연결한다.
Cycle: 원래 매핑/후보 보존 → 출처검증 게이트 → 정식 인과관계.
배경: 절의 존재와 주제 대응만으로 완료 반영을 단정하지 않는다.
사용: 기존 CLI를 사용하며 검증된 주장과 명시적 후보를 함께 생성한다.
LLM 호출: 없음.
"""
import json, csv
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import assess_impacts, evidence_instance, write_study_assertions_document  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
PARSED_JSON = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN4" / "tr_documents.json"
IMPACT_CSV = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN4" / "tr_impact_mapping.csv"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "RAN4"


def load_parsed_trs() -> list:
    with open(PARSED_JSON, encoding="utf-8") as f:
        return json.load(f)


def _check_columns(row: dict, path) -> None:
    """열 수가 머리줄보다 많은 행을 멈춘다. 따옴표 없는 쉼표가 낀 행은 csv 가 남는 칸을
    None 키로 떼어 두므로, 그대로 읽으면 마지막 열(impactDescription)이 잘린 채 나간다."""
    if None in row:
        raise SystemExit(f"{path}: 머리줄보다 열이 많은 행(따옴표 없는 쉼표?) — {row}")


def load_impact_mapping() -> list:
    """Spec §7.2 — tr_impact_mapping.csv 로드"""
    impacts = []
    with open(IMPACT_CSV, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            _check_columns(row, IMPACT_CSV)
            impacts.append({
                "trNumber": row["trNumber"].strip(),
                "impactType": row["impactType"].strip(),
                "impactsSpec": row.get("impactsSpec", "").strip(),
                "impactsSection": row.get("impactsSection", "").strip(),
                "impactDescription": row.get("impactDescription", "").strip(),
            })
    return impacts


def build_impact_id(tr_number: str, spec_number: str, section: str) -> str:
    """Spec §4.2 — trImpactId 생성: {trNumber}-{specNumber}[-S{section}]"""
    base = f"{tr_number}-{spec_number}"
    if section:
        return f"{base}-S{section}"
    return base


def generate_jsonld(trs: list, impacts: list) -> dict:
    """JSON-LD @graph 생성"""
    assess_impacts(PROJECT_ROOT, "RAN4", impacts)
    # TRImpact 노드 생성 + ID 추적
    impact_nodes = []
    impact_ids_by_tr = {}  # trNumber → [impact_id, ...]
    seen_ids = set()

    for imp in impacts:
        # impactsSpec 이 비었거나 trImpactId 가 겹치는 행은 CSV 결함이다. 그대로 두면
        # 대상 없는 "spec:" 참조가 나가거나 적재기 MERGE 에서 영향 하나가 사라진다
        if not imp["impactsSpec"] and imp["impactType"] != "NoChange":
            raise SystemExit(f"impactsSpec 이 빈 {imp['impactType']} 행: {imp}")
        impact_id = build_impact_id(imp["trNumber"], imp["impactsSpec"] or "NoChange", imp["impactsSection"])
        if impact_id in seen_ids:
            raise SystemExit(f"trImpactId 가 겹치는 행: {impact_id} ({imp})")
        seen_ids.add(impact_id)
        node = {
            "@type": "TRImpact",
            "@id": f"impact:{impact_id}",
            "trImpactId": impact_id,
            "impactType": imp["impactType"],
            "impactDescription": imp["impactDescription"] or None,
            "affectedSection": imp["impactsSection"] or None,
            "impactOfTR": {"@id": f"tr:{imp['trNumber']}"},
            "impactsSpec": {"@id": f"spec:{imp['impactsSpec']}"},
        }
        if not imp.get("impactsSpec"):
            node.pop("impactsSpec", None)
        impact_nodes.append(evidence_instance(PROJECT_ROOT, "RAN4", node))
        impact_ids_by_tr.setdefault(imp["trNumber"], []).append(impact_id)

    # TechnicalReport 노드 생성
    tr_nodes = []
    for tr in trs:
        tr_num = tr["trNumber"]
        impact_refs = [{"@id": f"impact:{iid}"} for iid in impact_ids_by_tr.get(tr_num, [])]
        tr_ref_list = [{"@id": f"tr:{ref}"} for ref in tr.get("referencesTR", [])]

        node = {
            "@type": "TechnicalReport",
            "@id": f"tr:{tr_num}",
            "trNumber": tr_num,
            "trVersion": tr["trVersion"],
            "trTitle": tr["trTitle"],
            "trStatus": tr["trStatus"],
            "scope": tr["scope"],
            "conclusions": tr["conclusions"],
            "studyItemRpNumber": tr.get("studyItemRpNumber"),
            "workItemRpNumber": tr.get("workItemRpNumber"),
            "targetRelease": {"@id": f"rel:{tr['targetRelease']}"},
            "hasTRImpact": impact_refs,
            "referencesTR": tr_ref_list,
        }
        tr_nodes.append(node)

    graph = tr_nodes + impact_nodes

    return {
        "@context": {
            "tr": "https://w3id.org/spectra#tr/",
            "impact": "https://w3id.org/spectra#trimpact/",
            "spec": "https://w3id.org/spectra#spec/",
            "rel": "https://w3id.org/spectra#release/",
        },
        "@graph": graph,
    }


def main():
    print("=" * 60)
    print("RAN4 Phase-5 Step-1: JSON-LD Generation")
    print("=" * 60)

    trs = load_parsed_trs()
    if not isinstance(trs, list) or not trs or any(not isinstance(tr, dict) for tr in trs):
        raise ValueError("Selected TR input requires report objects")
    numbers = [tr.get("trNumber") for tr in trs]
    if any(not isinstance(n, str) or not n.strip() for n in numbers) or len(set(numbers)) != len(numbers):
        raise ValueError("Selected TR identifiers must be nonempty and unique")
    selected = set(numbers)
    impacts = [row for row in load_impact_mapping() if row.get("trNumber") in selected]

    print(f"Parsed TRs: {len(trs)}")
    print(f"Impact mappings: {len(impacts)}")

    jsonld = generate_jsonld(trs, impacts)
    graph = jsonld["@graph"]

    tr_count = sum(1 for n in graph if n["@type"] == "TechnicalReport")
    impact_count = sum(1 for n in graph if n["@type"] == "TRImpact")

    print("\nJSON-LD nodes:")
    print(f"  TechnicalReport: {tr_count}")
    print(f"  TRImpact: {impact_count}")
    print(f"  Total: {len(graph)}")

    # 저장
    write_study_assertions_document(PROJECT_ROOT, "RAN4")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUT_DIR / "tr_ontology.jsonld"
    write_text_atomic(out_path, json.dumps(canonical_document(jsonld, wg='RAN4'), ensure_ascii=False, indent=2))
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
