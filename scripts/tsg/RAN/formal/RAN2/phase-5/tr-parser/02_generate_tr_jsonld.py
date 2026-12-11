#!/usr/bin/env python3
"""
RAN2 Phase-5 Step 1-2: JSON-LD 생성
- TR 파싱 결과 + CSV 매핑 → TechnicalReport + TRImpact JSON-LD
- Cross-Reference: 영향받은 Spec 은 적재기가 대표 Spec(`specRelease` 없음)을 찾아 잇고,
  없을 때만 Phase-1 과 같은 `id` 로 만든다. 그래서 여기서는 Spec 목록을 따로 내지 않는다.

Spec 참조: docs/tsg/RAN/formal/RAN2/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7 §6~§8

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: TRImpact는 근거 상태를 갖는 주장 기록이며 검증된 주장만 인과 대상으로 연결한다.
Cycle: 원래 매핑/후보 보존 → 출처검증 게이트 → 정식 인과관계.
배경: 절의 존재와 주제 대응만으로 완료 반영을 단정하지 않는다.
사용: 기존 CLI를 사용하며 검증된 주장과 명시적 후보를 함께 생성한다.
LLM 호출: 없음.
"""

import csv
import json
import re
import logging
from pathlib import Path
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[7]

_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import assess_impacts, evidence_instance, write_study_assertions_document  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
TR_PARSED = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN2" / "tr_documents.json"
CSV_PATH = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN2" / "tr_impact_mapping.csv"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "RAN2"


def load_tr_documents() -> list[dict]:
    with open(TR_PARSED, encoding='utf-8') as f:
        return json.load(f)["documents"]


def _check_columns(row: dict, path) -> None:
    """열 수가 머리줄보다 많은 행을 멈춘다. 따옴표 없는 쉼표가 낀 행은 csv 가 남는 칸을
    None 키로 떼어 두므로, 그대로 읽으면 마지막 열(impactDescription)이 잘린 채 나간다."""
    if None in row:
        raise SystemExit(f"{path}: 머리줄보다 열이 많은 행(따옴표 없는 쉼표?) — {row}")


def load_csv_mapping() -> list[dict]:
    with open(CSV_PATH, encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        _check_columns(row, CSV_PATH)
    return rows


def generate_tr_instances(documents: list[dict]) -> list[dict]:
    """Spec §7 §6: TechnicalReport 인스턴스 생성"""
    instances = []
    for doc in documents:
        inst = {
            "@id": f"tr:{doc['trNumber']}",
            "@type": "TechnicalReport",
            "tdoc:trNumber": doc["trNumber"],
            "tdoc:trVersion": doc["trVersion"],
            "tdoc:trTitle": doc["trTitle"],
            "tdoc:trStatus": doc["trStatus"],
            "tdoc:targetRelease": doc["targetRelease"],
        }
        if doc.get("scope"):
            inst["tdoc:scope"] = doc["scope"]
        if doc.get("conclusions"):
            inst["tdoc:conclusions"] = doc["conclusions"]
        if doc.get("referencesTR"):
            inst["tdoc:referencesTR"] = [f"tr:{n}" for n in doc["referencesTR"]]
        for field in ("studyItemRpNumber", "workItemRpNumber"):
            rp_number = doc.get(field)
            if isinstance(rp_number, str) and re.fullmatch(r"RP-\d{6}", rp_number):
                inst[f"tdoc:{field}"] = rp_number
        instances.append(inst)
    return instances


def generate_impact_instances(csv_rows: list[dict]) -> list[dict]:
    """
    Spec Step 7 §7: TRImpact 인스턴스 생성
    - NoChange를 포함한 주장과 근거 상태를 보존하고 검증 상태에 따라 인과/후보 대상을 구분
    - NoChange 가 아닌데 impactsSpec 이 비었거나 trImpactId 가 겹치는 행은
      CSV 결함이다. 건너뛰거나 덮어쓰면 영향 하나가 소리 없이 사라지므로
      (적재기는 trImpactId 로 MERGE 한다) 행을 밝히고 멈춘다.
    """
    assess_impacts(PROJECT_ROOT, "RAN2", csv_rows)
    instances = []
    seen_ids = set()
    for row in csv_rows:
        if not row.get("impactsSpec") and row["impactType"] != "NoChange":
            raise SystemExit(f"impactsSpec 이 빈 {row['impactType']} 행: {row}")

        # Keep separate assertions for distinct clauses of the same TR/TS pair.
        impact_id = f"{row['trNumber']}-{row['impactsSpec'] or 'NoChange'}"
        if row.get("impactsSection"):
            impact_id += f"-S{row['impactsSection']}"
        if impact_id in seen_ids:
            raise SystemExit(f"trImpactId 가 겹치는 행: {impact_id} ({row})")
        seen_ids.add(impact_id)

        inst = {
            "@id": f"impact:{impact_id}",
            "@type": "TRImpact",
            "tdoc:trImpactId": impact_id,
            "tdoc:impactType": row["impactType"],
            "tdoc:impactOfTR": f"tr:{row['trNumber']}",
            "tdoc:impactsSpec": f"spec:{row['impactsSpec']}",
        }
        if row.get("impactsSection"):
            inst["tdoc:affectedSection"] = row["impactsSection"]
        if row.get("impactDescription"):
            inst["tdoc:impactDescription"] = row["impactDescription"]

        if not row.get("impactsSpec"):
            inst.pop("tdoc:impactsSpec", None)
        instances.append(evidence_instance(PROJECT_ROOT, "RAN2", inst))
    return instances


def build_hasTRImpact(tr_instances: list, impact_instances: list) -> list:
    """TR 인스턴스에 hasTRImpact 참조 추가"""
    # TR별 impact 수집
    tr_impacts = {}
    for imp in impact_instances:
        tr_ref = imp["tdoc:impactOfTR"]
        tr_impacts.setdefault(tr_ref, []).append(imp["@id"])

    for tr in tr_instances:
        refs = tr_impacts.get(tr["@id"], [])
        if refs:
            tr["tdoc:hasTRImpact"] = refs

    return tr_instances


def main():
    logger.info("=" * 60)
    logger.info("RAN2 Phase-5 Step 1-2: JSON-LD 생성 시작")
    logger.info("=" * 60)

    documents = load_tr_documents()
    if not isinstance(documents, list) or not documents:
        raise ValueError("선택한 TR documents 목록이 비었거나 올바르지 않습니다")
    numbers = [doc.get("trNumber") for doc in documents if isinstance(doc, dict)]
    if (len(numbers) != len(documents) or any(not isinstance(n, str) or not n.strip() for n in numbers)
            or len(numbers) != len(set(numbers))):
        raise ValueError("TR documents에는 고유한 trNumber 문자열이 필요합니다")
    selected = set(numbers)
    csv_rows = [row for row in load_csv_mapping() if row.get("trNumber") in selected]

    logger.info(f"  TR 문서: {len(documents)}개")
    logger.info(f"  CSV 매핑: {len(csv_rows)}행")

    # 1. TechnicalReport 인스턴스
    tr_instances = generate_tr_instances(documents)
    logger.info(f"  TechnicalReport: {len(tr_instances)}개")

    # 2. NoChange를 포함한 TRImpact 주장 인스턴스
    impact_instances = generate_impact_instances(csv_rows)
    logger.info(f"  TRImpact: {len(impact_instances)}개 (NoChange 포함)")

    # 3. hasTRImpact 연결
    tr_instances = build_hasTRImpact(tr_instances, impact_instances)

    spec_numbers = {str(target).replace("spec:", "") for imp in impact_instances
                    if (target := imp.get("tdoc:impactsSpec", imp.get("tdoc:candidateImpactsSpec", "")))}
    logger.info(f"  참조 Spec: {len(spec_numbers)}개")

    # JSON-LD 저장
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    jsonld = {
        "@context": {
            "tdoc": "https://w3id.org/spectra#",
            "tr": "https://w3id.org/spectra#tr/",
            "impact": "https://w3id.org/spectra#trimpact/",
            "spec": "https://w3id.org/spectra#spec/",
        },
        "@graph": tr_instances + impact_instances,
    }

    out_path = OUTPUT_DIR / "tr_ontology.jsonld"
    serialized = json.dumps(canonical_document(jsonld, wg='RAN2'), ensure_ascii=False, indent=2)
    write_study_assertions_document(PROJECT_ROOT, "RAN2")
    write_text_atomic(out_path, serialized)

    logger.info(f"  저장: {out_path}")

    # 검증 통계
    no_impact_trs = [tr for tr in tr_instances if "tdoc:hasTRImpact" not in tr]
    logger.info(f"  hasTRImpact 없는 TR: {len(no_impact_trs)}개 "
                f"({[tr['tdoc:trNumber'] for tr in no_impact_trs]})")

    logger.info("\n✅ JSON-LD 생성 완료!")


if __name__ == "__main__":
    main()
