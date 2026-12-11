#!/usr/bin/env python3
"""RAN1~5 TR 영향 매핑과 TS 본문 검색 후보를 대조하는 읽기 전용 감사.

입력은 WG별 tr_impact_mapping.csv와 적재된 TR·최신 TS 절입니다.
TSG_RAN Phase-5의 build_pack·adjudicate_tr을 재사용해 (TR, spec) 후보의
교집합과 차집합을 집계합니다. SOURCE_COLLECTION은 감사할 WG로 선택하며
TS 검색 대상은 공용 모듈의 cross-WG 선언을 따릅니다.

주제적 검색 후보와 편집 결과 타입(NewTS·NewSection·ExtendSection·NoChange)은
서로 다른 정보입니다. 이 감사는 후보의 중첩을 측정하며 편집 종류의 판정은
원본의 변경 근거를 함께 검토하는 단계에서 수행합니다. Neo4j는 변경하지 않고
근거 팩과 보고서를 logs/common/tr-impact-grounding-audit/에 저장합니다.

Spec: docs/tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md
Ontology: TRImpact / TechnicalReport / Spec / IMPACTS_SPEC.
Cycle: 매핑 CSV → 본문 근거 검색 → 주제 후보 대조.
LLM 호출: 없음. 검색 질의 임베딩은 대상 컬렉션의 로컬 모델로 생성합니다.

사용:
  python3 scripts/common/validation/audit_tr_impact_grounding.py --wg RAN2
인자를 생략하면 RAN1~5를 검사합니다.
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import csv
import sys
import importlib.util
import json
import logging
from collections import Counter
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_text_atomic

# CSV 매핑과 재사용할 Stage A/B 모듈이 있는 TSG.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)
DOCTRINE_TSG = COVERED_TSGS[0]
PARSER_DIR = (PROJECT_ROOT / "scripts" / "tsg" / DOCTRINE_TSG / "formal"
              / axis.plenary_of(DOCTRINE_TSG) / "phase-5" / "tr-parser")
sys.path.insert(0, str(PARSER_DIR))
OUT_DIR = PROJECT_ROOT / "logs" / "common" / "tr-impact-grounding-audit"
PACK_DIR = OUT_DIR / "packs"

EDITING_TYPES = {"NewTS", "NewSection", "ExtendSection"}


def _load_module(filename: str, modname: str):
    """digit-prefixed 모듈을 파일경로로 import (TSG_RAN Stage A/B 재사용, 수정 없음)."""
    spec = importlib.util.spec_from_file_location(modname, PARSER_DIR / filename)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    spec.loader.exec_module(mod)
    return mod


M03 = _load_module("03_build_impact_evidence.py", "tsgran_build_impact")
M05 = _load_module("05_adjudicate_grounded_impact.py", "tsgran_adjudicate")


def load_titles(wg: str) -> dict[str, str]:
    """parsed_tr에서 {trNumber: trTitle}. shape이 WG별로 다름:
    RAN1=dict{technicalReports}, RAN2~3=dict{documents}, RAN4~5=bare list."""
    base = (PROJECT_ROOT / "ontology" / "output" / "tsg" / axis.tsg_of(wg) / "formal"
            / "parsed_tr" / wg)
    for fn in ("tr_metadata.json", "tr_documents.json"):
        p = base / fn
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(d, dict):
            recs = d.get("technicalReports") or d.get("documents") or []
        elif isinstance(d, list):
            recs = d
        else:
            recs = []
        return {r.get("trNumber", ""): (r.get("trTitle") or r.get("title") or "")
                for r in recs if r.get("trNumber")}
    return {}


def load_hand_csv(wg: str) -> list[dict]:
    p = (PROJECT_ROOT / "ontology" / "input" / "tsg" / axis.tsg_of(wg) / "formal" / "TR"
         / wg / "tr_impact_mapping.csv")
    with p.open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def tr_in_corpus(qc: QdrantClient, coll: str, tr_number: str) -> bool:
    pts, _ = qc.scroll(
        collection_name=coll,
        scroll_filter=Filter(must=[FieldCondition(key="trNumber", match=MatchValue(value=tr_number))]),
        limit=1, with_payload=False,
    )
    return len(pts) > 0


def _stale_reason(pack: dict, null, tr: dict) -> str | None:
    """저장된 팩이 이번 실행의 입력으로 만든 것이 아니면 그 까닭을, 같으면 None 을 돌려준다.

    대조하는 입력은 팩이 스스로 적어 둔 셋이다 — TR 제목(A1 구조 probe 의 입력), 컬렉션별 임베딩 모델,
    귀무 모형의 isLatest 청크 수와 familySize(05 판정 임계값 산출에 사용). 옛 팩의 문자열 모델 하나는
    이번 컬렉션들이 모두 그 모델일 때만 같다고 본다. 청크 수가 같아도 내용이 바뀌었을 수 있어
    이 대조는 내용 지문이 아니다 — 내용만 바뀐 경우는 PACK_DIR 을 비우고 다시 돌려야 한다.
    """
    method = pack.get("method", {})
    if pack.get("trTitle", "") != tr.get("trTitle", ""):
        return "trTitle 다름"
    want = {c: M03.encoder_for(c).model for c in [M03.SOURCE_COLLECTION, *M03.TS_COLLECTIONS.values()]}
    have = method.get("embedModel")
    if isinstance(have, str):
        if set(want.values()) != {have}:
            return "embedModel 다름(옛 문자열 메타데이터)"
    elif have != want:
        return "embedModel 다름" if have else "embedModel 메타데이터 없음"
    cur = null.describe()
    old = method.get("nullModel") or {}
    if old.get("latestChunks") != cur["latestChunks"] or old.get("familySize") != cur["familySize"]:
        return (f"nullModel 다름(familySize {old.get('familySize')} → {cur['familySize']})"
                if old else "nullModel 메타데이터 없음")
    return None


def grounded_pack(qc, emb, null, wg: str, tr: dict) -> dict:
    """resume: 이번 실행의 입력으로 만든 팩만 재사용하고, 없거나 낡았으면 Stage A 회수 후 저장한다.

    파일이 있다는 것만으로 재사용하면, 이전 실행의 팩이 모두 같은 가족 크기를 들고 있을 때
    05 null_floors의 일관성 검사를 통과해 이전 입력의 임계값으로 판정할 수 있다. 그래서 `_stale_reason` 으로 대조한다.
    """
    pack_path = PACK_DIR / wg / f"{tr['trNumber']}.json"
    if pack_path.exists():
        cached = json.loads(pack_path.read_text(encoding="utf-8"))
        reason = _stale_reason(cached, null, tr)
        if reason is None:
            return cached
        logger.info(f"  {wg} {tr['trNumber']}: 저장된 팩을 다시 만든다 — {reason}")
    pack = M03.build_pack(qc, emb, null, tr)
    pack_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(pack_path, json.dumps(pack, ensure_ascii=False, indent=2, allow_nan=False))
    return pack


def audit_wg(qc, emb, null, wg: str) -> dict:
    coll = axis.qdrant_collection(wg, "tr_sections")
    M03.SOURCE_COLLECTION = coll  # ← Stage A source endpoint을 이 WG로 교체 (TS 타깃은 cross-WG 유지)
    titles = load_titles(wg)
    rows = load_hand_csv(wg)

    hand_pairs: dict[tuple, str] = {}        # (trNumber, spec) → impactType (1:1)
    for r in rows:
        key = (r["trNumber"].strip(), r["impactsSpec"].strip())
        impact_type = (r.get("impactType") or "").strip()
        if (not key[0] or impact_type not in EDITING_TYPES | {"NoChange"}
                or (impact_type in EDITING_TYPES and not key[1])):
            raise ValueError(f"{wg}: TR 영향 매핑의 식별자·impactType을 확인하세요")
        if key in hand_pairs and hand_pairs[key] != impact_type:
            raise ValueError(f"{wg}: {key}에 서로 다른 impactType이 있어 pair 단위 집계가 모호합니다")
        hand_pairs[key] = impact_type
    hand_trs = sorted({tr for tr, _ in hand_pairs})

    absent_trs, grounded_pairs, grounded_meta = [], {}, {}
    packs: dict[str, dict] = {}
    for tr_number in hand_trs:
        if not tr_in_corpus(qc, coll, tr_number):
            absent_trs.append(tr_number)
            continue
        tr = {"trNumber": tr_number, "trTitle": titles.get(tr_number, ""), "trStatus": "", "targetRelease": ""}
        packs[tr_number] = grounded_pack(qc, emb, null, wg, tr)

    # 판정 임계값은 전체 팩의 familySize에서 한 번 계산한다(TSG_RAN 05 main과 같은 방식).
    # 이전 실행이 남긴 팩이 섞여 familySize 가 갈리면 null_floors 가 멈추고 팩 재생성을 요구한다.
    floors = M05.null_floors(list(packs.values())) if packs else None
    for tr_number, pack in packs.items():
        edges, _ = M05.adjudicate_tr(pack, floors)
        for e in edges:
            key = (e["trNumber"], e["impactsSpec"])
            prev = grounded_meta.get(key)
            sc = e["provenance"]["cosineScore"]
            if prev is None or sc > prev["score"]:
                grounded_meta[key] = {"score": sc, "confidence": e["confidence"],
                                      "wg": e["wg"], "section": e["affectedSection"]}
            grounded_pairs[key] = grounded_meta[key]
        logger.info(f"  {wg} {tr_number}: grounded edges {len(edges)}")

    hand_set, grounded_set = set(hand_pairs), set(grounded_pairs)
    corroborated = sorted(hand_set & grounded_set)
    hand_only = sorted(hand_set - grounded_set)
    grounded_only = sorted(grounded_set - hand_set)

    # CSV에만 있는 쌍을 원본 적재 여부와 매핑 타입으로 나눈다.
    ho_class = Counter()
    for key in hand_only:
        if key[0] in absent_trs:
            ho_class["corpus-absent-TR"] += 1
        elif hand_pairs[key] == "NoChange":
            ho_class["negative-claim-NoChange"] += 1
        else:
            ho_class["editing-type-no-topical-match"] += 1

    # corroborated 중 NoChange = topical match가 났지만 hand-CSV는 '변경없음'이라 단언(둘은 양립) → topical≠editing 예시
    corro_nochange = [k for k in corroborated if hand_pairs[k] == "NoChange"]
    # 재현-eligible 분모 = corpus 존재 & 편집타입(NoChange/absent 제외)
    eligible = [k for k in hand_set if k[0] not in absent_trs and hand_pairs[k] in EDITING_TYPES]
    eligible_corroborated = [k for k in eligible if k in grounded_set]

    return {
        "wg": wg,
        "handRows": len(rows),
        "handDistinctTR": len(hand_trs),
        "handTypeDist": dict(Counter(hand_pairs.values())),
        "corpusAbsentTR": absent_trs,
        "groundedPairs": len(grounded_set),
        "corroborated": len(corroborated),
        "handOnly": len(hand_only),
        "groundedOnly": len(grounded_only),
        "handOnlyByClass": dict(ho_class),
        "corroboratedNoChange": len(corro_nochange),
        "eligibleEditingPairs": len(eligible),
        "eligibleCorroborated": len(eligible_corroborated),
        "topicalCorroborationRate": round(len(eligible_corroborated) / len(eligible), 4) if eligible else None,
        "_corroborated_keys": corroborated,
        "_grounded_only_keys": grounded_only,
        "_grounded_meta": {f"{k[0]}|{k[1]}": v for k, v in grounded_pairs.items()},
    }


def write_report(results: list[dict]) -> None:
    L = ["# RAN1~5 TR 영향 매핑과 본문 검색 후보 대조", "",
         "TSG_RAN Phase-5의 근거 수집·후보 판정 모듈을 재사용합니다.",
         "WG별 TR 원본 컬렉션에서 출발해 기존 최신 TS 절과의 주제적 관련성을 조회합니다.",
         "Neo4j는 읽기 전용으로 유지합니다. 표의 중첩 비율은 편집 결과 타입의 정확도와 구분합니다.", "",
         "## 요약", "",
         "| WG | CSV행 | 고유TR | corpus부재TR | 검색후보짝 | 중첩짝 | 편집타입짝 | 편집타입∩후보 | 주제후보 중첩률 |",
         "|----|-------:|-----------:|------------:|----------:|-------------:|-----------------:|------------------:|------------:|"]
    tot = Counter()
    for r in results:
        rate = r["topicalCorroborationRate"]
        L.append(f"| {r['wg']} | {r['handRows']} | {r['handDistinctTR']} | {len(r['corpusAbsentTR'])} | "
                 f"{r['groundedPairs']} | {r['corroborated']} | {r['eligibleEditingPairs']} | "
                 f"{r['eligibleCorroborated']} | {rate if rate is not None else '—'} |")
        for k in ("handRows", "eligibleEditingPairs", "eligibleCorroborated", "corroborated", "groundedPairs"):
            tot[k] += r[k]
        tot["corpusAbsentTR"] += len(r["corpusAbsentTR"])
    overall = round(tot["eligibleCorroborated"] / tot["eligibleEditingPairs"], 4) if tot["eligibleEditingPairs"] else None
    L += [f"| **합계** | {tot['handRows']} | — | {tot['corpusAbsentTR']} | {tot['groundedPairs']} | "
          f"{tot['corroborated']} | {tot['eligibleEditingPairs']} | {tot['eligibleCorroborated']} | **{overall}** |", ""]

    L += ["## 검색 후보와 중첩되지 않은 CSV 매핑", "",
          "CSV에 있는 (TR, spec)을 원본 적재 여부와 매핑 타입으로 구분합니다:", "",
          "| WG | corpus부재TR | NoChange(부정 주장) | editing타입-주제매칭없음 |",
          "|----|------------:|-------------------:|------------------------:|"]
    for r in results:
        c = r["handOnlyByClass"]
        L.append(f"| {r['wg']} | {c.get('corpus-absent-TR',0)} | {c.get('negative-claim-NoChange',0)} | "
                 f"{c.get('editing-type-no-topical-match',0)} |")
    L += ["", "## 해석", "",
          "- 교집합은 CSV 매핑과 주제적 검색 후보가 같은 (TR, spec)을 가리킨 수입니다.",
          "- 편집 타입과 변경 대상 절은 원본의 변경 근거를 함께 확인해 해석합니다.",
          f"- NoChange 매핑과 주제적 검색 후보의 중첩은 {sum(r['corroboratedNoChange'] for r in results)}건입니다.",
          "  주제적 관련성과 실제 변경 여부는 별개의 관측입니다.",
          "- corpus 부재 TR은 이번 검색 대조의 입력에서 구분해 집계합니다.", "",
          "## CSV에 없는 추가 주제 후보", ""]
    for r in results:
        if not r["_grounded_only_keys"]:
            continue
        L.append(f"### {r['wg']} — {len(r['_grounded_only_keys'])}건")
        for k in r["_grounded_only_keys"][:30]:
            m = r["_grounded_meta"].get(f"{k[0]}|{k[1]}", {})
            L.append(f"- TR {k[0]} → TS {k[1]} §{m.get('section','?')} "
                     f"({m.get('wg','?')}, {m.get('confidence','?')}, cos {m.get('score','?')})")
        L.append("")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_text_atomic(OUT_DIR / "report.md", "\n".join(L))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", choices=WGS, help="단일 WG만 감사")
    args = ap.parse_args()

    qc = QdrantClient(host="localhost", port=6333)
    try:
        return run_audit(qc, args.wg)
    finally:
        qc.close()


def run_audit(qc, selected_wg: str | None = None):
    emb = M03.Embedder()
    null = M03.NullModel(qc)
    wgs = [selected_wg] if selected_wg else list(WGS)

    results = []
    for wg in wgs:
        logger.info("=" * 60)
        logger.info(f"{wg} grounding audit 시작 (source={axis.qdrant_collection(wg, 'tr_sections')})")
        logger.info("=" * 60)
        results.append(audit_wg(qc, emb, null, wg))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_text_atomic(OUT_DIR / "_audit_summary.json",
                      json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False))
    if len(wgs) == len(WGS):
        write_report(results)
        logger.info(f"\n✅ 감사 완료 → {OUT_DIR}/report.md + _audit_summary.json")
    else:
        logger.info(f"\n✅ {wgs[0]} 부분 감사 → {OUT_DIR}/_audit_summary.json "
                    f"(report는 {len(WGS)} WG 전체 시 생성)")


if __name__ == "__main__":
    main()
