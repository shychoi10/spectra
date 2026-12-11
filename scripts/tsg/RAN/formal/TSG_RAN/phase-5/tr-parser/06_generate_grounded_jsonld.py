#!/usr/bin/env python3
"""Serialize source-bound topical retrieval candidates as pending TRImpact claims.

Spec: docs/tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md
Ontology: TRImpact candidateImpactsSpec with evidenceStatus pending.
Cycle: manifest-bound fresh mapping or explicit archived qualification -> JSON-LD.
Usage: python3 scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/06_generate_grounded_jsonld.py [--qualify-archived-candidates]
LLM calls: zero. Scores and original provenance remain in impactDescription.
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import sys
from impact_evidence_contract import load_packs, atomic_json, source_record, json_snapshot

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

import sys
_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import require_verified_impacts  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from ontology.jsonld_context import canonical_document  # noqa: E402
MAPPING_PATH = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "TSG_RAN" / "tr_impact_grounded.json"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-5" / "TSG_RAN"
OUTPUT_PATH = OUTPUT_DIR / "tr_grounded_impact.jsonld"


def build_description(edge: dict) -> str:
    """기존 impactDescription + provenance 꼬리(추적용)."""
    pv = edge["provenance"]
    tail = (
        f" [grounding: src={pv.get('sourceTrSectionId')} "
        f"('{(pv.get('sourceTrSectionTitle') or '')[:48]}') → target={pv.get('targetChunkId')} "
        f"@cosine {pv.get('cosineScore'):.3f}; confidence={edge.get('confidence')}]"
    )
    return (edge.get("impactDescription", "") + tail).strip()


def generate(mapping: dict, evidence_record: dict | None = None) -> tuple[list[dict], dict[str, str]]:
    require_verified_impacts(PROJECT_ROOT, "TSG_RAN", mapping["edges"])
    edges = mapping["edges"]
    spec_hubs: dict[str, str] = {}   # specNumber → wg
    instances = []
    seen_ids: set[str] = set()
    if not edges:
        raise ValueError('Topical candidate mapping is empty')
    for index, e in enumerate(edges):
        if e.get('impactType') != 'TopicalCandidate' or not e.get('provenance'):
            raise ValueError('Expected an explicit TopicalCandidate with retrieval provenance')
        spec = e["impactsSpec"]
        spec_hubs.setdefault(spec, e.get("wg", ""))
        trimpact_id = f"{e['trNumber']}-{spec}"
        # 05 는 (wg, spec) 로 묶지만 ID 에는 wg 가 없다. 같은 spec 번호가 두 WG 에서 채택되면
        # 적재기가 trImpactId 로 MERGE 하면서 하나로 합쳐지므로 여기서 멈춘다.
        if trimpact_id in seen_ids:
            raise SystemExit(f"trImpactId 가 겹치는 엣지: {trimpact_id} (wg={e.get('wg')})")
        seen_ids.add(trimpact_id)
        instances.append({
            "@id": f"trimpact:{trimpact_id}",
            "@type": "TRImpact",
            "tdoc:trImpactId": trimpact_id,
            "tdoc:impactType": e["impactType"],          # "TopicalCandidate"
            "tdoc:impactOfTR": f"tr:{e['trNumber']}",
            "tdoc:candidateImpactsSpec": f"spec:{spec}",
            "tdoc:evidenceStatus": "pending",
            "tdoc:assessmentMethod": "two_hop_topical_candidate_pending_source_disposition",
            **({"tdoc:evidencePath": evidence_record['path'],
                "tdoc:evidenceSha256": evidence_record['sha256'],
                "tdoc:evidenceLocator": f"/edges/{index}"} if evidence_record else {}),
            "tdoc:affectedSection": e["affectedSection"],
            "tdoc:impactDescription": build_description(e),
            # impactsSection 의도적 생략 (undetermined, §0.5)
        })
    # 추상 Spec 허브 (specNumber-only)
    for spec, wg in sorted(spec_hubs.items()):
        instances.append({
            "@id": f"spec:{spec}",
            "@type": "Spec",
            "tdoc:specNumber": spec,
            "tdoc:wg": wg,
        })
    return instances, spec_hubs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--qualify-archived-candidates', action='store_true',
                        help='Preserve archived retrieval candidates as pending, bound to their mapping SHA; source-disposition verification remains required for causal relations.')
    args = parser.parse_args()
    logger.info("=" * 60)
    logger.info("TSG_RAN Phase-5 Stage C-1: grounded TRImpact JSON-LD 생성")
    logger.info("=" * 60)

    mapping, mapping_record = json_snapshot(PROJECT_ROOT, MAPPING_PATH)
    if not args.qualify_archived_candidates:
        directory = PROJECT_ROOT / 'logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence'
        packs, source_manifest = load_packs(PROJECT_ROOT, directory)
        expected = {pack['trNumber'] for pack in packs}
        covered = {row['trNumber'] for row in mapping.get('edges', []) + mapping.get('undetermined', [])}
        if mapping.get('meta', {}).get('sourceEvidenceManifest') != source_manifest or covered != expected:
            raise ValueError('현재 전수 증거 manifest의 TRImpact 판정이 아님; 05부터 재생산하세요')
    instances, spec_hubs = generate(mapping, mapping_record)

    n_impact = sum(1 for i in instances if i["@type"] == "TRImpact")
    n_spec = sum(1 for i in instances if i["@type"] == "Spec")
    logger.info(f"  grounded edges: {len(mapping['edges'])} → TRImpact {n_impact}, Spec hubs {n_spec}")
    logger.info(f"  undetermined TRs: {len(mapping.get('undetermined', []))}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    jsonld = {
        "@context": {
            "tdoc": "https://w3id.org/spectra#",
            "tr": "https://w3id.org/spectra#tr/",
            "trimpact": "https://w3id.org/spectra#trimpact/",
            "spec": "https://w3id.org/spectra#spec/",
        },
        "@graph": instances,
    }
    atomic_json(OUTPUT_PATH, canonical_document(jsonld, wg='TSG_RAN'))
    logger.info(f"  저장: {OUTPUT_PATH.relative_to(PROJECT_ROOT)}")
    logger.info("\n✅ grounded TRImpact JSON-LD 생성 완료!")


if __name__ == "__main__":
    main()
