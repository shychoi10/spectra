#!/usr/bin/env python3
"""feature_resolve.py — Step 0: feature 키워드 → 카탈로그 시드 · 프로브 어휘 · WI 대응.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml §7 wi_matching (discovery_procedure 4단계)
      docs/capability/feature-planning/steps/glossary.md §5 (WI 매칭 규칙)
Ontology: (:Tdoc)-[:RELATED_TO]->(:WorkItem) 관계로 조회하며 Feature 클래스를 경유하지 않는다
LLM 호출: 0 (Neo4j 질의 + YAML/JSON 로드만)

산출: {case_id}/step0_feature_resolve.json (logs/capability/feature-planning/)

## Changelog
- 초판: 카탈로그 시드 검증, 3갈래 프로브 어휘 팬아웃, WI 후보 발견·대응, Tdoc/CR 건수 실증.
- 1.1.0: 제목 어휘 매칭을 부분문자열 → 어절 경계로 교체(짧은 약어가 더 긴 낱말에 삼켜져
  WI 대응 판정이 달라지던 결함). 시드 WID 항목이 아예 없을 때의 공허한 부정 진술 제거.
  호출자 없는 코드-부분문자열 질의 상수 삭제.
- 1.2.0: release 를 걸쳐 이어지는 feature 의 후속 WI 가 구조적으로 보이지 않던 결함 수리.
  단일 WI 유일최댓값 대응은 유지하되(1차 WI 대응), 앵커 어휘가 실증하는 release 집합 안에서
  release별로 WI를 추가로 선택해 `release_bindings` 로 싣는다.
- 1.4.0: 시드 검증 상태 문장을 SoT `catalog_seed.*_note` 에서 읽는다. 문장은 본문에 실리고
  자격 표기는 게이트가 SoT 마커로 대조하는데, 문장을 코드가 따로 지으면 같은 사실이 두
  자리에서 각각 리터럴로 살아 한쪽만 다듬으면 어긋난다 — 실제로 어긋나 잡혔다.
- 1.5.0: 제목 일치 규칙 문장을 읽는 사람의 말로 바꿨다(토큰·부분문자열 매칭 → 낱말·낱말 일부).
  이 문장은 범위 문서에 그대로 실려 "이 feature 를 무엇으로 특정했는가" 를 설명하는 자리다.
- 1.6.0: 그 문장에서 `낱말` 을 걷어내고 `검색어의 각 단어` 로 적었다. 1.5.0 은 파이프라인
  용어를 국어로 옮기는 데서 멈춰, 옮긴 국어가 이 분야에서 실제로 쓰이는 말인지는 묻지
  않았다 — 읽는 사람이 필요한 것은 "제목에 검색어가 통째로 나올 때만 셌다" 하나다.
"""
from __future__ import annotations

__version__ = "1.6.0"

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

from planning_common import (PROJECT_ROOT, run_cypher, tokenize, wg_labels, wi_matching,
                    write_json, validate_case_id)

CATALOG_PATH = PROJECT_ROOT / "ontology/config/feature_catalog.yaml"
SYNONYMS_PATH_TEMPLATE = PROJECT_ROOT / "ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json"

# 카탈로그 앵커 필드는 이름에 규격 번호를 포함한다(related_ies_38_331 등).
# spec 번호 리터럴을 코드에 두지 않기 위해 접두사로만 인식한다.
_ANCHOR_FIELD_PREFIXES = ("related_ies_", "capability_items_")


def load_catalog() -> dict:
    return yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8")) or {}


def match_features(keyword: str, catalog: dict) -> list[dict]:
    """키워드와 spec_body_terms 또는 name이 서로 부분 문자열로 일치하는 카탈로그 항목을 반환한다."""
    if not isinstance(keyword, str) or not keyword.strip():
        raise ValueError("feature 키워드는 비어 있지 않은 문자열이어야 합니다")
    kw = keyword.lower()
    out = []
    for feat in catalog.get("features", []) or []:
        terms = list(feat.get("spec_body_terms") or []) + [feat.get("name") or ""]
        if any(t and (kw in t.lower() or t.lower() in kw) for t in terms):
            out.append(feat)
    return out


def _synonym_terms(keyword: str) -> list[str]:
    """키워드가 그룹명 또는 ts_terms와 부분 문자열로 일치하는 동의어 그룹의 ts_terms를 반환한다."""
    kw = keyword.lower()
    out: list[str] = []
    for n in range(1, 6):
        p = Path(str(SYNONYMS_PATH_TEMPLATE).format(N=n))
        if not p.exists():
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        for group, body in (doc.get("synonyms") or {}).items():
            terms = list(body.get("ts_terms") or [])
            activators = terms + [group]
            if any(a and (kw in a.lower() or a.lower() in kw) for a in activators):
                out += terms
    return list(dict.fromkeys(out))


def probe_vocabulary(keyword: str, features: list[dict],
                     extra_anchors: list[str] | None = None) -> dict:
    """검색어를 abbreviation·descriptive·anchor 세 종류로 분류한다.

    🔴 약어 단독 프로브는 거짓 결손을 만든다(실측). Rel-18 L1/L2 mobility 의 WID 원본
    RP-233970 본문에 "LTM" 문자열은 0회, "L1/L2" 는 12회다 — 약어는 후발 관용어라 규범
    본문에 없을 수 있다. 실제로 약어만으로 프로브했을 때 phy_channels 축을 결손으로 오판했고,
    앵커 식별자(EarlyUL-SyncConfig)로 걸면 38.212 §7.3.1.2.1 이 즉시 회수됐다.
    따라서 세 갈래를 모두 소진하기 전에는 verdict=absent 를 쓰지 않는다.

    갈래 분류는 표면형 구조로 결정한다(길이 임계 같은 임의 기준 금지):
      abbreviation — 공백 없는 단일 표면형 (키워드 자신 포함)
      descriptive  — 공백/슬래시를 포함한 서술형 (풀네임·동의어 사전 ts_terms)
      anchor       — 카탈로그의 IE·capability 식별자 + 케이스가 공급한 추가 앵커
    """
    abbrev, descriptive, anchors = [keyword], [], list(extra_anchors or [])
    for feat in features:
        name = feat.get("name") or ""
        if name:
            descriptive.append(re.sub(r"\s*\(.*?\)\s*", " ", name).strip())
        for t in feat.get("spec_body_terms") or []:
            (descriptive if re.search(r"[\s/]", t) else abbrev).append(t)
        for k, v in feat.items():
            if k.startswith(_ANCHOR_FIELD_PREFIXES) and isinstance(v, list):
                anchors += [x for x in v if isinstance(x, str)]
    descriptive += _synonym_terms(keyword)
    dedup = lambda xs: [x for x in dict.fromkeys(x.strip() for x in xs if x and x.strip())]
    return {
        "abbreviation": dedup(abbrev),
        "descriptive": dedup(descriptive),
        "anchor": dedup(anchors),
    }


# ---------------------------------------------------------------------------
# WI 대응
# ---------------------------------------------------------------------------

_Q_SEED = """
MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem)
WHERE toLower(t.id) = toLower($wid) OR toLower(t.tdocNumber) = toLower($wid)
RETURN DISTINCT w.workItemCode AS code
"""

_Q_TITLE = """
MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem)
WHERE ALL(pat IN $pats WHERE toLower(t.title) =~ pat)
RETURN w.workItemCode AS code, collect(DISTINCT elementId(t)) AS ids
"""

_Q_COUNTS = """
MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem)
WHERE toLower(w.workItemCode) STARTS WITH toLower($base)
RETURN count(DISTINCT t) AS tdocs,
       count(DISTINCT CASE WHEN t:CR THEN t ELSE null END) AS crs,
       collect(DISTINCT w.workItemCode) AS codes
"""

_Q_COUNTS_MULTI = """
MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem)
WHERE ANY(b IN $bases WHERE toLower(w.workItemCode) STARTS WITH toLower(b))
RETURN count(DISTINCT t) AS tdocs,
       count(DISTINCT CASE WHEN t:CR THEN t ELSE null END) AS crs,
       collect(DISTINCT w.workItemCode) AS codes
"""

_Q_RELEASE = """
MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem)
WHERE toLower(w.workItemCode) STARTS WITH toLower($base)
MATCH (t)-[:TARGET_RELEASE]->(r:Release)
RETURN coalesce(r.releaseName, r.id) AS release, count(DISTINCT t) AS n
ORDER BY n DESC
"""


def _suffixes() -> list[str]:
    return list((wi_matching().get("suffix_axes") or {}).keys())


def base_code(code: str) -> str:
    for suf in _suffixes():
        if code.lower().endswith(suf.lower()):
            return code[: -len(suf)]
    return code


def _seed_note(key: str, *, require_marker: bool = False) -> str:
    """wi_matching.catalog_seed에 선언된 시드 검증 상태 문장을 반환한다.

    이 문장은 산출물 본문에 사용한다. require_marker=True이면 같은 설정의
    unvalidated_disclosure_markers 중 하나를 포함해야 하며, 문장이나 필수 마커가 없으면 예외를 발생시킨다.
    """
    seed = wi_matching().get("catalog_seed") or {}
    note = str(seed.get(key) or "").strip()
    if not note:
        raise ValueError(f"SoT wi_matching.catalog_seed.{key} 미선언 — 시드 검증 문장을 "
                         "코드가 대신 짓지 않는다")
    if require_marker:
        markers = [str(m).strip() for m in
                   (seed.get("unvalidated_disclosure_markers") or []) if str(m).strip()]
        if not any(m in note for m in markers):
            raise ValueError(f"SoT catalog_seed.{key} 에 자격 표기 마커 부재 "
                             f"(선언 마커 {markers}) — 미검증 시드를 자격 표기 없이 적을 수 없다")
    return note


def validate_seed_wids(features: list[dict]) -> dict:
    """카탈로그 시드 WID 를 그래프로 검증한다 — 검증 없이 신뢰하지 않는다.

    시드가 다른 WI 를 가리키는 사례가 실재하므로(LTM 시드 RP-234059 는 후속 WI),
    WI 대응 근거로는 '그래프가 확인해 준 코드'만 쓴다.
    """
    wids: list[str] = []
    for feat in features:
        wids += [w for w in (feat.get("related_wids") or []) if isinstance(w, str)]
    wids = list(dict.fromkeys(wids))
    resolved: dict[str, list[str]] = {}
    for wid in wids:
        codes: list[str] = []
        for wg in wg_labels():
            codes += [r["code"] for r in run_cypher(wg, _Q_SEED, wid=wid) if r["code"]]
        resolved[wid] = sorted(set(codes))
    unresolved_wids = [wid for wid in wids if not resolved[wid]]
    validated = bool(wids) and not unresolved_wids
    # 검증 대상이 0건인 것과 검증에 실패한 것은 다르다. 둘을 같은 문장으로 덮으면
    # "시드 없음"과 "시드가 안 풀림"이 기록에서 구별되지 않는다(공허한 부정 진술).
    if not wids:
        note = _seed_note("empty_note")
    elif validated:
        note = _seed_note("validated_note")
    else:
        note = ("미확인 WID (" + ", ".join(unresolved_wids) + "): "
                + _seed_note("unvalidated_note", require_marker=True))
    return {"file": str(CATALOG_PATH.relative_to(PROJECT_ROOT)), "wids": wids,
            "resolved": resolved, "unresolved_wids": unresolved_wids,
            "validated": validated, "note": note}


def title_patterns(toks: list[str]) -> list[str]:
    """산문 제목 매칭용 어절 경계 정규식(Java regex — Neo4j `=~`).

    🔴 부분문자열 매칭은 짧은 약어를 더 긴 낱말 **안에서** 잡아 WI 대응 판정에 영향을 준다.
    실측: 어휘 `BFD` 가 `SBFD`(Sub-band Full Duplex) 제목을 전부 삼켜 NR_duplex_evo 에
    1,894건을 몰아줬다(그중 낱말 `bfd` 단독은 0건). 건수 자체가 근거인 구조라
    술어가 한 낱말이라도 헐거우면 결론이 조용히 뒤집힌다.

    식별자 필드에는 쓰지 않는다 — 정규식에서 `_` 는 낱말 문자라 `FS_NR_newRAT` 안의
    `newrat` 이 경계 매칭에서 빠진다. 경계 술어는 산문 필드(title) 전용이다.
    """
    return [f"(?s).*\\b{re.escape(t)}\\b.*" for t in toks]


def discover_candidates(vocab: dict) -> dict:
    """Tdoc title 어휘 매칭 → base 코드별 합집합 건수. (discovery_procedure ③④)"""
    per_code: dict[str, set] = {}
    evidence: list[dict] = []
    terms = vocab["abbreviation"] + vocab["descriptive"]
    for term in terms:
        toks = [t.lower() for t in tokenize(term)]
        if not toks:
            continue
        hits: dict[str, set] = {}
        for wg in wg_labels():
            for row in run_cypher(wg, _Q_TITLE, pats=title_patterns(toks)):
                if row["code"]:
                    hits.setdefault(row["code"], set()).update((wg, str(i)) for i in row["ids"])
        if hits:
            evidence.append({"term": term, "tokens": toks,
                             "codes": sorted(((k,len(v)) for k,v in hits.items()), key=lambda kv: -kv[1])[:5]})
        for code, ids in hits.items():
            per_code.setdefault(base_code(code), set()).update(ids)
    ranked = sorted(((k,len(v)) for k,v in per_code.items()), key=lambda kv: (-kv[1], kv[0]))
    # 무엇을 셌는지는 건수와 함께 남긴다 — 술어를 모르면 건수는 검증 불가능한 숫자다.
    return {"ranked": ranked, "title_evidence": evidence,
            "title_match_predicate": "제목에 검색어의 각 단어가 통째로 나올 때만 센다 — "
                                     "더 긴 단어 속에 들어 있는 경우는 세지 않는다"}


# 앵커 식별자의 release 접미사. 3GPP ASN.1 명명 규약상 어느 release 에서 도입된 IE·필드는
# 이름에 `-rNN` 을 달고 나오므로, feature 자신의 앵커 어휘가 곧 그 feature 가 걸쳐 있는
# release 집합의 1차 증거다. 뒤에 숫자가 더 붙는 경우를 배제한다(`-r1` 이 `-r18` 을 삼키지 않도록).
_ANCHOR_RELEASE_RE = re.compile(r"-r(\d{2})(?![0-9])", re.IGNORECASE)

_UNTAGGED_RELEASE = "release 미표기"

_Q_TITLE_BY_RELEASE = """
MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem)
WHERE ALL(pat IN $pats WHERE toLower(t.title) =~ pat)
OPTIONAL MATCH (t)-[:TARGET_RELEASE]->(r:Release)
RETURN w.workItemCode AS code, coalesce(r.releaseName, r.id) AS release,
       collect(DISTINCT elementId(t)) AS ids
"""


def attested_releases(vocab: dict) -> dict:
    """앵커 어휘의 `-rNN` 접미사로 release별 WI 조회 대상과 해당 앵커 목록을 반환한다.

    조회 대상은 입력 앵커에 명시된 release로 정한다. 접미사가 없으면 빈 집합을 반환하며,
    이 경우 호출자는 release별 WI 대응을 시도하지 않는다. 모든 지원 release를 추론하는 함수는 아니다.
    """
    per: dict[str, list[str]] = {}
    for a in vocab.get("anchor") or []:
        for m in _ANCHOR_RELEASE_RE.finditer(a):
            per.setdefault(f"Rel-{int(m.group(1))}", []).append(a)
    return {
        "releases": sorted(per, key=lambda r: int(r.split("-")[1])),
        "evidence": {r: sorted(set(v)) for r, v in per.items()},
        "rule": "앵커 식별자 접미사 `-rNN` → Rel-NN. 앵커에 없는 release 는 층을 열지 않는다",
    }


def discover_by_release(vocab: dict,
                        classes: tuple[str, ...] = ("abbreviation",)) -> dict:
    """제목 검색으로 일치한 TDoc을 release와 WI base 코드별로 중복 제거해 집계한다.

    classes의 기본값은 식별 어휘(abbreviation)이며, 호출자가 다른 종류를 지정할 수 있다.
    다음은 기본값을 정할 때 확인한 과거 사례다. 서술 어휘(descriptive)는 feature 의 이름이
    아니라 그 feature 가 속한 **도메인**의 낱말이라(mobility·handover·CHO …) 같은 도메인의
    모든 WI 가 함께 걸린다. 실측(LTM): 식별 어휘만이면 Rel-18 층 NR_Mob_enh2 1763 ·
    2위 15(117배), Rel-19 층 NR_Mob_Ph4 1278 · 2위 150(8.5배). 서술 어휘까지 넣으면 같은
    Rel-18 층 값이 6226 으로 부풀고(4463건은 제목에 feature 이름이 없는 Tdoc), Rel-19 층
    간격은 2977 대 655(4.5배)로 좁아진다. 1·2위 순서는 두 경우 모두 같으므로 이 선택은
    답을 바꾸려는 것이 아니라 **근거로 세는 것과 세지 않는 것을 가르는 것**이다.

    release 엣지가 없는 Tdoc 은 버리지 않고 `release 미표기` 층에 남긴다 — 층화 분모의
    결손을 0 으로 위장하지 않기 위해서다.
    """
    strata: dict[str, dict[str, set]] = {}
    terms = [t for c in classes for t in (vocab.get(c) or [])]
    for term in terms:
        toks = [t.lower() for t in tokenize(term)]
        if not toks:
            continue
        pats = title_patterns(toks)
        for wg in wg_labels():
            for row in run_cypher(wg, _Q_TITLE_BY_RELEASE, pats=pats):
                if not row["code"]:
                    continue
                rel = row["release"] or _UNTAGGED_RELEASE
                b = base_code(row["code"])
                strata.setdefault(rel, {})
                strata[rel].setdefault(b, set()).update((wg, str(i)) for i in row["ids"])
    return {
        "strata": {r: sorted(((k,len(ids)) for k,ids in v.items()), key=lambda kv: (-kv[1], kv[0]))
                   for r, v in strata.items()},
        "vocabulary_classes": list(classes),
        "terms": terms,
        "predicate": "제목 어절 경계 AND 매칭 ∧ (:Tdoc)-[:TARGET_RELEASE]->(:Release) 층화",
        "untagged_note": (f"`{_UNTAGGED_RELEASE}` 층은 release 엣지가 없는 Tdoc 이다. "
                          "그 건수는 어느 release 층에도 더하지 않았다"),
    }


def _wi_counts(base: str) -> dict:
    """base 코드 하나에 대한 WG 별 Tdoc/CR 건수 · 코드 변형 · release 분포."""
    codes: set[str] = set()
    per_wg: list[dict] = []
    for wg in wg_labels():
        t = c = 0
        for row in run_cypher(wg, _Q_COUNTS, base=base):
            t += int(row["tdocs"])
            c += int(row["crs"])
            codes.update(row["codes"] or [])
        # 0건도 남긴다. 현재 데이터와 코드 접두사 조건에서 조회된 Tdoc 수다.
        per_wg.append({"wg": wg, "tdoc_count": t, "cr_count": c})
    rel: dict[str, int] = {}
    for wg in wg_labels():
        for row in run_cypher(wg, _Q_RELEASE, base=base):
            if row["release"]:
                rel[row["release"]] = rel.get(row["release"], 0) + int(row["n"])
    return {"codes": sorted(codes), "per_wg": per_wg,
            "tdocs": sum(e["tdoc_count"] for e in per_wg),
            "crs": sum(e["cr_count"] for e in per_wg),
            "release_distribution": sorted(rel.items(), key=lambda kv: -kv[1])}


def bind_release_span(vocab: dict) -> dict:
    """어휘의 attested_releases별로 제목 검색 건수가 유일하게 가장 큰 WI를 선택한다.

    release 표기가 없으면 applied=False와 빈 bindings를 반환한다. 각 release에서 후보가
    없거나 최다 건수가 동점이면 skipped에 사유를 기록한다. 선택한 WI의 코드·WG별 근거·
    Tdoc/CR 수와 release 분포는 bindings에, 검색 요약은 discovery와 strata_top에 반환한다."""
    att = attested_releases(vocab)
    if not att["releases"]:
        return {"applied": False, "attested": att, "bindings": [], "skipped": [],
                "reason": "앵커 어휘에 `-rNN` 접미사 0건 — release 층을 열 근거가 없다"}
    disc = discover_by_release(vocab)
    bindings: list[dict] = []
    skipped: list[dict] = []
    for rel in att["releases"]:
        ranked = disc["strata"].get(rel) or []
        if not ranked:
            skipped.append({"release": rel,
                            "reason": "그 release 로 표기된 Tdoc 중 제목 검색어 일치 0건"})
            continue
        top_n = ranked[0][1]
        tops = [c for c, n in ranked if n == top_n]
        if len(tops) > 1:
            skipped.append({"release": rel, "tied_candidates": tops,
                            "reason": f"층 안 최다 건수 동점 {len(tops)}건 — 임의 부착 금지"})
            continue
        cnt = _wi_counts(tops[0])
        bindings.append({"release": rel, "base_code": tops[0], "codes": cnt["codes"],
                         "evidence": cnt["per_wg"], "tdocs": cnt["tdocs"], "crs": cnt["crs"],
                         "title_match_total": top_n,
                         "runner_up": ranked[1] if len(ranked) > 1 else None,
                         "release_distribution": cnt["release_distribution"]})
    return {"applied": True, "attested": att, "bindings": bindings, "skipped": skipped,
            "discovery": {k: v for k, v in disc.items() if k != "strata"},
            "strata_top": {r: v[:5] for r, v in disc["strata"].items()},
            "rule": "release 층 = 앵커 어휘 실증 집합 · 층 안 연결 = 식별 어휘 건수의 유일 최댓값"}


def bind_work_item(vocab: dict, seed: dict) -> dict:
    """WI 대응 = title 어휘 실증 건수의 유일 최댓값. 동점이면 대응을 확정하지 않는다(임의 부착 금지)."""
    disc = discover_candidates(vocab)
    ranked = disc["ranked"]
    if not ranked:
        return {"bound": False, "codes": [], "release": None, "evidence": [],
                "binding_rule": {"reason": "Tdoc title 어휘 매칭 0건 — WI 미연결", **disc},
                "catalog_seed": seed}
    top_n = ranked[0][1]
    tops = [c for c, n in ranked if n == top_n]
    if len(tops) > 1:
        return {"bound": False, "codes": [], "release": None, "evidence": [],
                "binding_rule": {"reason": f"최다 건수 동점 {len(tops)}건 — 임의 부착 금지",
                                 "tied_candidates": tops, **disc},
                "catalog_seed": seed}
    base = tops[0]
    # release별 WI 대응을 먼저 세운다 — 실증 집계의 모집단이 1차 base 하나가 아니라
    # 대응이 확정된 base 전체이기 때문이다(순서를 뒤집으면 확장 release 가 집계에서 빠진다).
    span = bind_release_span(vocab)
    bases = sorted({base} | {b["base_code"] for b in span["bindings"]})

    codes: set[str] = set()
    per_wg: list[dict] = []
    for wg in wg_labels():
        t = c = 0
        for row in run_cypher(wg, _Q_COUNTS_MULTI, bases=bases):
            t += int(row["tdocs"])
            c += int(row["crs"])
            codes.update(row["codes"] or [])
        # 0건도 남긴다. 현재 데이터와 코드 접두사 조건에서 조회된 Tdoc 수다.
        per_wg.append({"wg": wg, "tdoc_count": t, "cr_count": c})
    tdocs = sum(e["tdoc_count"] for e in per_wg)
    crs = sum(e["cr_count"] for e in per_wg)
    # base 를 걸친 합집합은 base 별 건수의 덧셈이 아니다 — 두 WI 계열에 동시에
    # 걸린 Tdoc 이 두 번 세어지므로, DISTINCT 집계를 base 집합 위에서 한 번만 돌린다.
    prim = _wi_counts(base)
    rel = dict(prim["release_distribution"])
    release = max(rel.items(), key=lambda kv: kv[1])[0] if rel else None
    return {
        "bound": True,
        "base_code": base,
        "bound_bases": bases,
        "codes": sorted(codes),
        "release": release,
        "release_bindings": span["bindings"],
        "release_span": {k: v for k, v in span.items() if k != "bindings"},
        # 계약 형태 — WG 별 실증 행. 진단 정보는 아래 binding_rule 로 분리한다.
        "evidence": per_wg,
        "binding_rule": {
            "rule": wi_matching().get("code_match"),
            "title_match_total": top_n,
            "runner_up": ranked[1] if len(ranked) > 1 else None,
            "tdocs": tdocs, "crs": crs,
            # WI 대응 판정 자체는 1차 base 의 단독 건수로 내려졌다 — 합집합 건수(위)와
            # 구분해 남겨야 "왜 이 코드가 뽑혔나" 를 나중에 되짚을 수 있다.
            "primary_base_only": {"tdocs": prim["tdocs"], "crs": prim["crs"]},
            "release_distribution": sorted(rel.items(), key=lambda kv: -kv[1]),
            **disc,
        },
        "catalog_seed": seed,
    }


def resolve(keyword: str, extra_anchors: list[str] | None = None) -> dict:
    if not isinstance(keyword, str) or not keyword.strip():
        raise ValueError("feature 키워드는 비어 있지 않은 문자열이어야 합니다")
    catalog = load_catalog()
    feats = match_features(keyword, catalog)
    vocab = probe_vocabulary(keyword, feats, extra_anchors)
    seed = validate_seed_wids(feats)
    binding = bind_work_item(vocab, seed)
    return {
        "feature_keyword": keyword,
        "catalog": {
            "path": str(CATALOG_PATH.relative_to(PROJECT_ROOT)),
            "validation_status": (catalog.get("curation_metadata") or {}).get("validation_status")
            or catalog.get("validation_status"),
            "matched_features": [f.get("name") for f in feats],
        },
        "probe_vocabulary": vocab,
        "wi_binding": binding,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Step 0 — feature 키워드 해석 + WI 연결")
    ap.add_argument("--feature", required=True, help="feature 키워드 (예: LTM)")
    ap.add_argument("--case-id", default=None, help="케이스 id (기본: feature 키워드)")
    ap.add_argument("--anchor", action="append", default=[],
                    help="추가 앵커 식별자 (반복 지정 가능)")
    ap.add_argument("--out", default=None, help="출력 JSON 경로")
    args = ap.parse_args()

    case_id = args.case_id or args.feature
    try:
        validate_case_id(case_id)
        if not args.feature.strip():
            raise ValueError("feature 키워드는 비어 있지 않은 문자열이어야 합니다")
    except ValueError as exc:
        ap.error(str(exc))
    res = resolve(args.feature, args.anchor)
    from planning_common import log_dir
    out = Path(args.out) if args.out else log_dir(case_id) / "step0_feature_resolve.json"
    write_json(out, res)

    b = res["wi_binding"]
    v = res["probe_vocabulary"]
    print(f"feature        : {res['feature_keyword']}")
    print(f"catalog match  : {res['catalog']['matched_features']} "
          f"(validation_status={res['catalog']['validation_status']})")
    print(f"vocab          : abbrev {len(v['abbreviation'])} / descriptive {len(v['descriptive'])} "
          f"/ anchor {len(v['anchor'])}")
    print(f"seed wids      : {b['catalog_seed']['wids']} validated={b['catalog_seed']['validated']}")
    if b["bound"]:
        r = b["binding_rule"]
        print(f"WI bound       : {b['base_code']}  codes={b['codes']}")
        print(f"  title match  : {r['title_match_total']}  runner_up={r['runner_up']}")
        print(f"  tdocs        : {r['tdocs']}   crs: {r['crs']}   release: {b['release']}")
        print(f"  per WG       : " + "  ".join(
            f"{e['wg']} {e['tdoc_count']}/{e['cr_count']}" for e in b["evidence"]))
        for rb in b.get("release_bindings") or []:
            print(f"  release span : {rb['release']} -> {rb['base_code']}  "
                  f"title {rb['title_match_total']} (2위 {rb['runner_up']})  "
                  f"tdocs {rb['tdocs']} / crs {rb['crs']}")
        for sk in (b.get("release_span") or {}).get("skipped") or []:
            print(f"  release span : {sk['release']} 미연결 — {sk['reason']}")
    else:
        rule = b["binding_rule"]
        print(f"WI UNBOUND     : {rule['reason']}  "
              f"tied={rule.get('tied_candidates') or []}")
    print(f"-> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
