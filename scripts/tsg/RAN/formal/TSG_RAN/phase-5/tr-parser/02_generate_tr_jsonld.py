#!/usr/bin/env python3
"""02_generate_tr_jsonld.py — TSG_RAN TR 파싱 결과 → TechnicalReport JSON-LD.

본 스크립트는 base TechnicalReport 인스턴스만 산출한다
(trNumber/trVersion/trTitle/trStatus/targetRelease + 선택 scope/conclusions).
grounded TRImpact 레이어(TRImpact/HAS_TR_IMPACT/IMPACTS_SPEC)는 별도 파이프라인이 만든다 —
03_build_impact_evidence의 corpus-grounded 두-홉 의미검색 근거를
05_adjudicate_grounded_impact의 고정 점수·수렴 규칙으로 판정하고,
06_generate_grounded_jsonld → neo4j/02_load_grounded_impact로 변환·적재한다.
04_cluster_impact_candidates는 별도 진단표를 만든다.

Spec 참조: docs/tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md Step 2 (인스턴스화 범위) · TechnicalReport 속성 스키마는 docs/tsg/RAN/formal/RAN2/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7 §6
Ontology: ontology/schema/tdoc-ontology.ttl — TechnicalReport
Cycle: TSG_RAN TR ingestion — base 인스턴스 산출(grounded impact는 03~06/neo4j 02 체인).
LLM 호출: 0건. 순수 변환 (impact 판정은 05 Stage B 고정 규칙으로 별도 수행).

사용:
  python3 scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/02_generate_tr_jsonld.py
"""
from __future__ import annotations

__version__ = "1.0.0"

import json
import logging
from pathlib import Path
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
TR_PARSED = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "TSG_RAN" / "tr_documents.json"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "TSG_RAN"


def load_tr_documents() -> list[dict]:
    with open(TR_PARSED, encoding='utf-8') as f:
        return json.load(f)["documents"]


def generate_tr_instances(documents: list[dict]) -> list[dict]:
    """TechnicalReport 인스턴스 생성."""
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
        instances.append(inst)
    return instances


def main():
    logger.info("=" * 60)
    logger.info("TSG_RAN Phase-5 Step 1-2: JSON-LD 생성 시작")
    logger.info("=" * 60)

    documents = load_tr_documents()
    logger.info(f"  TR 문서: {len(documents)}개")

    tr_instances = generate_tr_instances(documents)
    logger.info(f"  TechnicalReport: {len(tr_instances)}개")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    jsonld = {
        "@context": {
            "tdoc": "https://w3id.org/spectra#",
            "tr": "https://w3id.org/spectra#tr/",
        },
        "@graph": tr_instances,
    }

    out_path = OUTPUT_DIR / "tr_ontology.jsonld"
    write_text_atomic(out_path, json.dumps(canonical_document(jsonld, wg='TSG_RAN'), ensure_ascii=False, indent=2))

    logger.info(f"  저장: {out_path}")
    logger.info(f"  Status 분포: "
                f"Completed {sum(1 for r in documents if r['trStatus']=='Completed')}, "
                f"Draft {sum(1 for r in documents if r['trStatus']=='Draft')}")
    logger.info("\n✅ JSON-LD 생성 완료!")


if __name__ == "__main__":
    main()
