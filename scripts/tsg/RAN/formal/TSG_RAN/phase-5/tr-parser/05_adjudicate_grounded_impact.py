#!/usr/bin/env python3
"""05_adjudicate_grounded_impact.py — 두 단계 검색 근거를 코퍼스 근거에 따른 TRImpact 엣지로 판정(Stage B).

Spec: docs/tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md (grounded TRImpact 레이어)
Ontology: tdoc-ontology.ttl TRImpact (impactsSpec→Spec; impactType="TopicalCandidate")
Cycle: TSG_RAN 현재 증거 manifest → 고정 topical 판정 → JSON-LD.
배경:
    본 스크립트는 03/04의 corpus 의미검색 근거를 고정된 규칙으로 판정한다.
    현재 증거 manifest와 원문 자료 묶음의 해시를 확인하고 TopicalCandidate 또는 undetermined를 기록한다.
    런타임 LLM 호출은 없다(§1.2).

    판정 규칙(generalizable, §0.5 honesty):
      A2는 *기존* isLatest TS 절과의 의미매칭이므로 주제상 관련성만 뒷받침한다 — 역사적
      편집 결과(NewTS/NewSection/ExtendSection)는 관측 불가 → impactType="TopicalCandidate"로
      정직히 표기(날조 금지). 한 (TR,spec) 군집을 grounded 엣지로 채택하는 기준:
        (0) 관측 가능성(Draft TR 만): 승인 전 TR 의 targetRelease 는 연구가 진행 중인 release 다.
            그 spec 의 corpus 판본이 모두 그보다 앞서면 해당 TR에 따른 편집 결과는 corpus 에 아직 존재할
            수 없으므로, 어떤 매칭도 영향의 근거가 되지 못한다. 완료된 TR 의 targetRelease 는 TR
            최신 판본의 번호일 뿐 연구가 겨냥한 release 가 아니므로(예: 38.912 = 19.0.0) 이 조건을
            걸지 않는다. 판본 release 를 모르는 spec 도 이 조건으로 판정하지 않는다.
        (1) anchor = 그 spec의 best NON-GENERIC 매칭 절(framing 절 = Scope/General/Abbreviations/
            Relationship with other specifications/Applicability 등은 판정 대상에서 제외; GENERIC_RE).
        (2) 단일 강매칭: anchor.z ≥ STRONG 임계값
          OR 수렴: SCORE 임계값 이상인 non-generic 후보를 구동한 서로 다른 TR impact 절 ≥2개.
      점수는 코사인이 아니라 03 이 적은 z(질의 × 컬렉션별 귀무 표본으로 보정한 코사인)다.
      코사인의 기준선은 질의마다 달라서(무작위 isLatest 청크에 대한 평균이 TR 절에 따라
      0.48~0.53) 고정 임계값은 기준선이 낮은 TR 의 적중을 통째로 떨어뜨린다.
      임계값은 상수가 아니라 비교 대상 청크 수 M(한 질의가 훑는 isLatest 청크 수, 팩의 nullModel)에서
      유도한다: STRONG = Φ⁻¹(1 − 1/M), SCORE = Φ⁻¹(1 − 1/√M).
      이 값은 비교 대상 청크 수에 맞춘 고정 점수 휴리스틱이다. 서로 다른 구동 절의 수렴은
      반복 근거의 지표이며, 독립 사건으로 검증한 확률 곱이나 실제 FPR 상한을 뜻하지 않는다.
      귀무 표본의 p99는 관측된 분포 진단으로 기록한다.
      framing 절의 점수 분포는 귀무로 쓰지 않는다 — Scope 절은 연구 주제를 요약하므로
      내용 절보다 오히려 높게 매칭된다(AUC 0.45; 귀무의 전제가 측정으로 기각됨).
      채택 못한 spec/TR은 undetermined 로, 어느 조건에서 멈췄는지와 함께 정직히 기록한다.
      confidence: 수렴≥3 & z≥STRONG → high, 그 외 채택분 → medium.
사용: python3 scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/05_adjudicate_grounded_impact.py
LLM 호출: 없음 (고정 규칙 판정; 의미검색·임베딩은 03에서 완료).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from statistics import NormalDist
from pathlib import Path
from impact_evidence_contract import load_packs, atomic_json

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
EVID_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "TSG_RAN" / "phase-5" / "impact-evidence"
OUT_MAPPING = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "TSG_RAN" / "tr_impact_grounded.json"
OUT_REPORT = EVID_DIR / "_adjudication_report.md"

# framing/boilerplate 절(도메인 내용신호 0) — 매칭돼도 topical impact 근거 아님.
# Operating bands·NG Architecture·UE Capabilities·BandNR parameters·Cell Selection 등 content 절과
# 시험 절차의 Test purpose·Initial conditions·Test requirement 처럼 그 아래 내용이 사는 절은
# 일부러 제외하지 않는다(실제 impact 타깃이므로). 제목 전체가 framing 일 때만 걸리도록 양끝을 고정하고,
# "Relationship with other ..." · "Applicability of ..." 처럼 뒤에 말이 붙는 framing 은 꼬리까지 받는다.
GENERIC_RE = re.compile(
    r"^\s*(scope|scope\s+and\s+definitions|general|general\s+aspects|general\s+principles?|"
    r"general\s+requirements?|overview|introduction|foreword|references?|definitions?|symbols?|"
    r"abbreviations?|conventions?|other\b.*\bspecifications?|relationship\s+(with|between)\b.*|"
    r"applicability\b.*|(test|requirement\s+set|protocol\s+conformance\s+test\s+cases)\s+applicability"
    r"(\s+conditions)?|specification\s+suffix\s+information|regional\s+requirements|void|"
    r"editor'?s?\s+note)\s*$",
    re.IGNORECASE,
)



def is_generic(title: str) -> bool:
    return bool(GENERIC_RE.match((title or "").strip()))


def _release_num(rel: str) -> int | None:
    m = re.match(r"Rel-(\d+)$", rel or "")
    return int(m.group(1)) if m else None


def null_floors(packs: list[dict]) -> dict:
    """비교 대상 청크 수 M에서 두 z 임계값을 유도한다(판정 규칙 (2)).

    M 은 03 이 팩마다 적은 nullModel.familySize 다. 팩들이 서로 다른 M 을 들고 있으면
    한 실행 안에서 다른 컬렉션 상태를 섞었다는 뜻이라 판정하지 않는다.
    """
    sizes = {pk.get("method", {}).get("nullModel", {}).get("familySize") for pk in packs}
    if len(sizes) != 1 or not all(isinstance(m, int) and m > 1 for m in sizes):
        raise SystemExit(f"증거 팩의 nullModel.familySize 가 하나로 모이지 않는다({sizes}) — 03 부터 다시 돌릴 것")
    m = sizes.pop()
    inv = NormalDist().inv_cdf
    return {
        "familySize": m,
        "scoreFloor": round(inv(1 - 1 / m ** 0.5), 4),
        "strongFloor": round(inv(1 - 1 / m), 4),
    }


def adjudicate_tr(pack: dict, floors: dict) -> tuple[list, dict]:
    """한 TR pack → (grounded edges, 판정 기록)."""
    tr = pack["trNumber"]
    score_floor, strong_floor = floors["scoreFloor"], floors["strongFloor"]
    # 승인 전 TR 만 targetRelease 가 연구 release 를 뜻한다(doctrine (0)).
    target = _release_num(pack.get("targetRelease", "")) if pack.get("trStatus") == "Draft" else None
    # (wg, spec) → non-generic 후보 절 리스트
    by_spec: dict[tuple, list] = defaultdict(list)
    for c in pack.get("tsCandidates", []):
        if is_generic(c.get("sectionTitle", "")):
            continue
        by_spec[(c["wg"], c["specNumber"])].append(c)

    edges = []
    stop = defaultdict(int)   # 어느 조건에서 멈췄는가 → spec 수
    for (wg, spec), cands in by_spec.items():
        rels = [r for c in cands for r in (_release_num(x) for x in c.get("specReleases", [])) if r]
        if target is not None and rels and max(rels) < target:
            stop["unobservableRelease"] += 1
            continue
        cands.sort(key=lambda x: x["z"], reverse=True)
        anchor = cands[0]
        conv = len({c["drivenBy"].get("trSectionId") for c in cands
                    if c.get("drivenBy") and c["z"] >= score_floor})
        strong = anchor["z"] >= strong_floor
        converged = conv >= 2
        if not (strong or converged):
            stop["belowNullFloor"] += 1
            continue
        confidence = "high" if (conv >= 3 and strong) else "medium"
        db = anchor.get("drivenBy", {})
        edges.append({
            "trNumber": tr,
            "impactsSpec": spec,
            "wg": wg,
            "impactType": "TopicalCandidate",
            "affectedSection": anchor["sectionNumber"],
            "confidence": confidence,
            "impactDescription": (
                f"TR {tr} conclusions ({db.get('sectionTitle','?')}) are topically grounded in "
                f"TS {spec} §{anchor['sectionNumber']} '{anchor['sectionTitle'][:60]}' "
                f"(cosine {anchor['score']:.3f}, z {anchor['z']:.2f} over the query's null; "
                f"{len(cands)} matched sections, {conv} converging conclusion sections above the "
                f"null floor). Outcome type "
                f"undetermined: a match to an existing latest section cannot distinguish new vs. "
                f"extended (§0.5)."
            ),
            "provenance": {
                "sourceTrSectionId": db.get("trSectionId"),
                "sourceTrSectionTitle": db.get("sectionTitle"),
                "targetChunkId": anchor["chunkId"],
                "cosineScore": anchor["score"],
                "z": anchor["z"],
                "null": anchor.get("null"),
                "nDrivingImpactSecs": conv,
                "nMatchedSections": len(cands),
                "specReleases": anchor.get("specReleases", []),
            },
        })
    edges.sort(key=lambda e: (e["provenance"]["z"]), reverse=True)
    note = {
        "trNumber": tr,
        "trTitle": pack["trTitle"],
        "trStatus": pack.get("trStatus"),
        "targetRelease": pack["targetRelease"],
        "groundedEdges": len(edges),
        "candidateSpecs": len({(c["wg"], c["specNumber"]) for c in pack.get("tsCandidates", [])}),
        "contentSpecs": len(by_spec),
        "stoppedAt": dict(stop),
    }
    return edges, note


def _undetermined_reason(note: dict) -> str:
    stop = note["stoppedAt"]
    parts = []
    if not note["candidateSpecs"]:
        parts.append("the semantic search returned no TS section for this TR")
    elif not note["contentSpecs"]:
        parts.append("every matched TS section is a framing section (no content signal)")
    if stop.get("unobservableRelease"):
        parts.append(f"{stop['unobservableRelease']} candidate specs exist in the corpus only in releases "
                     f"earlier than this draft TR's study release {note['targetRelease']}, so the edits this TR could "
                     f"cause cannot exist in the corpus yet")
    if stop.get("belowNullFloor"):
        parts.append(f"{stop['belowNullFloor']} candidate specs do not rise above what chance matches "
                     f"reach for the same query (below the null-derived z floor)")
    return "No corpus-grounded impact edge: " + "; ".join(parts) + ". Fabrication avoided (§0.5)."


def _pack_embed_models(pack: dict) -> list[str]:
    """팩의 `method.embedModel` 은 컬렉션→모델 사전이다(03 이 `encoder_for` 로 적는다).
    옛 팩은 문자열 하나만 들고 있을 수 있어 둘 다 받는다 — 없으면 비워 둔다(모르는 것을 적지 않는다).
    """
    em = pack.get("method", {}).get("embedModel")
    if isinstance(em, dict):
        return sorted(set(em.values()))
    return [em] if isinstance(em, str) else []


def main() -> None:
    packs, source_manifest = load_packs(PROJECT_ROOT, EVID_DIR)
    floors = null_floors(packs)
    all_edges, notes, undetermined = [], [], []
    for pack in packs:
        edges, note = adjudicate_tr(pack, floors)
        all_edges.extend(edges)
        notes.append(note)
        if not edges:
            undetermined.append({
                "trNumber": pack["trNumber"],
                "trTitle": pack["trTitle"],
                "reason": _undetermined_reason(note),
                "stoppedAt": note["stoppedAt"],
            })

    # 어느 공간에서 만든 증거인지는 03 이 팩에 적어 둔 것이 유일한 정본이다.
    embed_models = sorted({m for pk in packs for m in _pack_embed_models(pk)})

    mapping = {
        "meta": {
            "source": "Deterministic corpus-grounded two-hop adjudication",
            "sourceEvidenceManifest": source_manifest,
            "method": "Stage A1 TR impact/conclusion sections (semantic) → Stage A2 5×ran{N}_ts_sections "
                      "isLatest (semantic, cross-WG) → Stage B grounding doctrine.",
            "impactTypeNote": "TopicalCandidate = corpus-grounded topical impact; historical outcome type "
                              "(NewTS/NewSection/ExtendSection) is undetermined because matching an existing "
                              "latest section cannot prove the edit kind. impactsSection left UNSET (no Section "
                              "nodes in 7692 + precise edit site unproven); affectedSection = corpus anchor only.",
            "scoreFloor": floors["scoreFloor"],
            "strongFloor": floors["strongFloor"],
            "floorDerivation": (f"scores are z = (cosine - null mean) / null sd per query x collection "
                                f"(03 nullModel); M = {floors['familySize']} isLatest chunks searched per "
                                f"query; strongFloor = inv_normal(1 - 1/M), scoreFloor = "
                                f"inv_normal(1 - 1/sqrt(M)); convergence counts only driving TR sections "
                                f"whose candidate clears scoreFloor"),
            "observabilityRule": ("Draft TRs only: skip (TR, spec) when every corpus release of the spec "
                                  "precedes the TR targetRelease"),
            "genericSectionFilter": GENERIC_RE.pattern,
            "embedModel": embed_models,   # 05 는 임베딩하지 않는다 — 팩이 들고 온 출처를 옮긴다
            "humanHand": False,
        },
        "edges": all_edges,
        "undetermined": undetermined,
    }
    OUT_MAPPING.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(OUT_MAPPING, mapping)

    # 투명성 리포트
    lines = ["# TSG_RAN grounded TRImpact — Stage B adjudication report", "",
             f"Total grounded edges: **{len(all_edges)}** across {sum(1 for n in notes if n['groundedEdges'])} TRs; "
             f"undetermined TRs: **{len(undetermined)}**.", "",
             f"Doctrine: observable release + non-generic anchor + (≥2 driving sections with z ≥ "
             f"{floors['scoreFloor']} [1 − 1/√M]) OR anchor z ≥ {floors['strongFloor']} [1 − 1/M], "
             f"M={floors['familySize']}. "
             f"impactType=TopicalCandidate (outcome undetermined, §0.5).", ""]
    for n in notes:
        lines.append(f"## {n['trNumber']} ({n['targetRelease']}) — {n['trTitle'][:60]}")
        lines.append(f"- candidate specs: {n['candidateSpecs']} → grounded edges: **{n['groundedEdges']}**")
        for e in [e for e in all_edges if e["trNumber"] == n["trNumber"]]:
            pv = e["provenance"]
            lines.append(f"  - `{e['impactsSpec']}` §{e['affectedSection']} ({e['wg']}, {e['confidence']}, "
                         f"cos {pv['cosineScore']:.3f}, z {pv['z']:.2f}, conv {pv['nDrivingImpactSecs']}, → {pv['targetChunkId']})")
        if n["groundedEdges"] == 0:
            lines.append(f"  - **undetermined** — {_undetermined_reason(n)}")
        elif n["stoppedAt"]:
            lines.append(f"  - not adopted: {n['stoppedAt']}")
        lines.append("")
    OUT_REPORT.write_text("\n".join(lines), encoding="utf-8")

    print(f"✅ grounded edges: {len(all_edges)} | undetermined TRs: {len(undetermined)}")
    print(f"   mapping → {OUT_MAPPING.relative_to(PROJECT_ROOT)}")
    print(f"   report  → {OUT_REPORT.relative_to(PROJECT_ROOT)}")
    by_tr = defaultdict(int)
    for e in all_edges:
        by_tr[e["trNumber"]] += 1
    for n in notes:
        print(f"   {n['trNumber']} ({n['targetRelease']:>6}): {by_tr[n['trNumber']]:2} edges "
              f"(of {n['candidateSpecs']} candidate specs)")


if __name__ == "__main__":
    main()
