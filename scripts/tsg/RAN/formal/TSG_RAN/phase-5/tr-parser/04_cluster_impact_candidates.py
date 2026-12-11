#!/usr/bin/env python3
"""04_cluster_impact_candidates.py — 두-홉 evidence pack을 spec 단위로 군집화한 검토용 진단표 생성.

Spec: docs/tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md (grounded TRImpact 레이어)
Ontology: tdoc-ontology.ttl TRImpact (impactsSpec→Spec, impactType=TopicalCandidate)
Cycle: TSG_RAN 현재 증거 manifest → 군집 → 고정 topical 판정.
배경:
    03_build_impact_evidence.py가 만든 per-TR evidence pack(impactSections + tsCandidates)을
    (wg, specNumber) 단위로 군집화해, 사람이 검토할 compact 진단표를
    만든다. 05는 03의 원문 자료 묶음을 직접 읽고 내부에서 군집화한다. 이 스크립트는 **결정적 집계만** 수행한다 — 어떤 컷오프도 적용하지 않으며(§0.1 임의
    임계값 금지), 엣지 채택 판단은 Stage B의 명시된 점수·수렴 규칙으로 수행한다.
    per-spec 신호: nSections(매칭된 distinct 절 수), maxZ(질의별 귀무로 보정한 z 의 최대 — 05 가 판정에
    쓰는 척도), maxScore(원 코사인), meanTop3,
    nDrivingImpactSecs(per-절 최대치를 구동한 distinct TR impact 절 수 = 수렴 신호),
    bestSection(최고점 절의 sectionNumber/title/chunkId/score).
사용: python3 scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/04_cluster_impact_candidates.py
LLM 호출: 없음 (순수 집계; 의미검색/임베딩은 03, 고정 규칙 판정은 05).
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from impact_evidence_contract import load_packs, atomic_json

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
EVID_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "TSG_RAN" / "phase-5" / "impact-evidence"
OUT_PATH = EVID_DIR / "_clusters.json"


def cluster_one(pack: dict) -> dict:
    """한 TR pack의 tsCandidates를 (wg, specNumber)로 군집화."""
    buckets: dict[tuple, list] = defaultdict(list)
    for c in pack.get("tsCandidates", []):
        buckets[(c["wg"], c["specNumber"])].append(c)

    clusters = []
    for (wg, spec), cands in buckets.items():
        cands_sorted = sorted(cands, key=lambda x: x["z"], reverse=True)
        scores = sorted((c["score"] for c in cands_sorted), reverse=True)
        top3 = scores[:3]
        driving = {c.get("drivenBy", {}).get("trSectionId") for c in cands_sorted}
        driving.discard(None)
        best = cands_sorted[0]
        clusters.append({
            "wg": wg,
            "specNumber": spec,
            "nSections": len(cands_sorted),
            "maxZ": round(best["z"], 4),
            "maxScore": round(max(scores), 4),
            "meanTop3": round(sum(top3) / len(top3), 4),
            "nDrivingImpactSecs": len(driving),
            "drivingImpactSecs": sorted(driving),
            "bestSection": {
                "sectionNumber": best["sectionNumber"],
                "sectionTitle": best["sectionTitle"],
                "chunkId": best["chunkId"],
                "specReleases": best.get("specReleases", []),
                "score": best["score"],
                "z": best["z"],
                "drivenBy": best.get("drivenBy", {}),
            },
        })
    # 강한 근거 우선: maxZ desc, 동률 시 수렴(nDrivingImpactSecs) desc, 절수 desc
    clusters.sort(key=lambda x: (x["maxZ"], x["nDrivingImpactSecs"], x["nSections"]), reverse=True)
    return {
        "trNumber": pack["trNumber"],
        "trTitle": pack["trTitle"],
        "trStatus": pack["trStatus"],
        "targetRelease": pack["targetRelease"],
        "impactSections": [
            {"trSectionId": s["trSectionId"], "sectionTitle": s["sectionTitle"],
             "selectedBy": s.get("selectedBy"), "text_preview": s.get("text_preview", "")[:240]}
            for s in pack.get("impactSections", [])
        ],
        "specClusters": clusters,
    }


def main() -> None:
    packs, manifest = load_packs(PROJECT_ROOT, EVID_DIR)
    out = {"trCount": len(packs), "sourceEvidenceManifest": manifest, "trs": []}
    for pack in packs:
        out["trs"].append(cluster_one(pack))

    atomic_json(OUT_PATH, out)

    # compact 표 (상위 spec만; 전체는 _clusters.json)
    for tr in out["trs"]:
        clusters = tr["specClusters"]
        print(f"\n### {tr['trNumber']} ({tr['targetRelease']}) — {tr['trTitle'][:54]}")
        print(f"    impactSecs={len(tr['impactSections'])}  distinctSpecs={len(clusters)}")
        for c in clusters[:10]:
            bs = c["bestSection"]
            print(f"    {c['wg']:5} {c['specNumber']:9} z={c['maxZ']:.2f} max={c['maxScore']:.3f} "
                  f"meanT3={c['meanTop3']:.3f} nSec={c['nSections']:2} "
                  f"conv={c['nDrivingImpactSecs']} | §{bs['sectionNumber']} {bs['sectionTitle'][:40]}")
    print(f"\n✅ wrote {OUT_PATH.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
