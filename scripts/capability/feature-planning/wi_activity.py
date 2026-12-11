#!/usr/bin/env python3
"""Step 3 — WI 활동량. 대응 WorkItem 위에서 Tdoc·CR·회의·회사·CR 임팩트를 집계한다.

Spec: docs/capability/feature-planning/steps/step_3_wi_activity.md
      docs/capability/feature-planning/steps/layer_axis_map.yaml §wi_matching
Ontology: (:Tdoc)-[:RELATED_TO]->(:WorkItem) 이 WorkItem 으로 들어가는 유일 경로.
          CR 은 `Tdoc:CR` 멀티라벨. 회의는 PRESENTED_AT, 기고 주체는 SUBMITTED_BY.
          CR 임팩트는 MODIFIES(→Spec) · MODIFIES_SECTION(→Section).
LLM 호출: 0 (Neo4j 집계만)

산출: logs/capability/feature-planning/{case_id}/step3_wi_activity.json

현재 적재된 그래프에서 연결한 WI 코드 집합에 해당하는 자료를 집계한다.
WG별 조회 오류와 라벨 존재 여부를 함께 기록해 정상 조회의 0건과 조회 실패를 구분한다.

- WI 대응이 확정되지 않으면 통째로 SKIP 한다. 비슷한 이름의 WI 로 바꿔 달아 숫자를 만들지 않는다.
- 코드 매칭은 Step 0 과 같은 식(`toLower(...) STARTS WITH toLower(...)`)을 쓴다. 대소문자
  변종이 별개 노드로 갈라져 있어 정확 매치는 조용히 일부를 누락시키고, 두 Step 이 다른
  식을 쓰면 총계 대조 자체가 성립하지 않는다. 그래서 스스로 대조 결과를 남긴다.
- 접속 실패와 실제 0건을 구분한다. 예외는 `errors` 에 남고 그 WG 의 0 은 사실이 아니다.
- 0건 WG 는 라벨 존재를 따로 확인한다. 라벨이 있는데 0이면 진짜 0, 없으면 대상이 아니다.
- 회의 시계열은 WG 별로만 성립한다. 회의번호 체계가 WG 마다 달라 한 축에 섞으면 없는
  동시성이 만들어진다. 그래서 행 정렬은 WG 로 먼저 묶고 그 안에서 최신 우선이다.
- 절 임팩트는 커버리지 비율과 함께만 의미가 있다. `MODIFIES_SECTION` 이 CR 전량에 붙어
  있지 않아, 절 목록만 내밀면 관계가 없는 CR 이 "안 바꾼 CR" 로 오독된다.

질의할 WG는 공통 wg_labels()에서 얻는다. 축 지도의 out_of_scope_instances에
선언된 TSG_RAN은 조회 대상에서 제외한다.

## Changelog
- 1.0.0: 최초 구현.
- 1.1.0: SKIP 분기 사유 키를 호출부 계약(`skip_reason`)에 맞춤 — 종전 `reason` 은
  최종 로그 직렬화에서 탈락해 SKIP 사유가 유실됐다.
- 1.2.0: 집계 모집단을 대응 base **집합**으로 넓히고(`$bases`), CR 행 목록(`cr_catalog`)을
  추가. 종전에는 1차 base 하나만 쓸어 확장 release 의 WI 계열이 통째로 빠졌고, CR 은
  건수로만 남아 "어느 CR 이 무엇을 고쳤나" 를 산출물에서 답할 수 없었다.
- 1.3.0: 절 커버리지 주의 문구의 '절 엣지' 를 '절 연결' 로 바꿨다. 그래프 용어가 원장 본문에
  그대로 실려, 빈 절 칸이 무엇을 뜻하는지 읽으려면 적재 구조를 먼저 알아야 했다.
"""
from __future__ import annotations

__version__ = "1.3.0"

import argparse
import json
import sys
from pathlib import Path

from planning_common import (bolt_uri, load_axis_map, log_dir, run_cypher, tokenize,
                    wg_labels, write_json)
from feature_resolve import title_patterns
import plan_doc

# 모든 WI 집계 질의는 같은 RELATED_TO 관계와 base 코드 집합 조건을 사용한다.
# release별로 연결한 후속 WI 계열도 포함하도록 base 하나가 아닌 전체 집합을 전달한다.
_HEAD = """
MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem)
WHERE ANY(b IN $bases WHERE toLower(w.workItemCode) STARTS WITH toLower(b))
"""

_Q_COUNTS = _HEAD + """
RETURN count(DISTINCT t) AS tdocs,
       count(DISTINCT CASE WHEN t:CR THEN t ELSE null END) AS crs,
       collect(DISTINCT w.workItemCode) AS codes
"""

_Q_PER_CODE = _HEAD + """
RETURN w.workItemCode AS code,
       count(DISTINCT t) AS tdocs,
       count(DISTINCT CASE WHEN t:CR THEN t ELSE null END) AS crs
ORDER BY tdocs DESC
"""

# WG별 회의 정렬에는 meetingNumberInt를 사용한다. 과거 개발 환경에서 RAN3의
# MADE_AT 관계는 매치 0건으로 관측됐으며, 현재 질의도 PRESENTED_AT 관계를 사용한다.
_Q_MEETINGS = _HEAD + """
MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
RETURN m.meetingNumber AS meeting, m.meetingNumberInt AS meetingNumberInt,
       m.canonicalMeetingNumber AS canonical,
       count(DISTINCT t) AS tdocs,
       count(DISTINCT CASE WHEN t:CR THEN t ELSE null END) AS crs
ORDER BY m.meetingNumberInt DESC
"""

_Q_COMPANIES = _HEAD + """
MATCH (t)-[:SUBMITTED_BY]->(c:Company)
RETURN c.companyName AS company,
       count(DISTINCT t) AS tdocs,
       count(DISTINCT CASE WHEN t:CR THEN t ELSE null END) AS crs
ORDER BY tdocs DESC
"""

# spec 종수는 노드 수가 아니라 specNumber distinct 로 센다. Spec 노드가
# (specNumber, release, version) 조합마다 갈라져 있어 노드 수는 종수를 부풀린다.
_Q_CR_SPEC = _HEAD + """
AND t:CR
MATCH (t)-[:MODIFIES]->(s:Spec)
RETURN s.specNumber AS spec, count(DISTINCT t) AS crs
ORDER BY crs DESC
"""

_Q_CR_SECTION = _HEAD + """
AND t:CR
MATCH (t)-[:MODIFIES_SECTION]->(sec:Section)
OPTIONAL MATCH (sec)-[:BELONGS_TO_SPEC]->(s:Spec)
RETURN s.specNumber AS spec, sec.sectionNumber AS section,
       sec.sectionTitle AS title, count(DISTINCT t) AS crs
ORDER BY crs DESC
"""

# 전체 CR 중 Spec/Section 관계가 있는 CR과 clausesAffected가 채워진 CR을 각각 센다.
# 절 관계의 적재 비율과 텍스트 필드의 채움 비율을 구분해 기록한다.
_Q_CR_COVERAGE = _HEAD + """
AND t:CR
RETURN count(DISTINCT t) AS crs_total,
       count(DISTINCT CASE WHEN EXISTS { (t)-[:MODIFIES]->(:Spec) } THEN t ELSE null END) AS with_spec,
       count(DISTINCT CASE WHEN EXISTS { (t)-[:MODIFIES_SECTION]->(:Section) } THEN t ELSE null END) AS with_section,
       count(DISTINCT CASE WHEN t.clausesAffected IS NOT NULL AND toString(t.clausesAffected) <> ''
                           THEN t ELSE null END) AS clauses_text
"""

# Step 0의 release별 WI 대응과 같은 제목 어휘 조건을 적용해 CR별 행을 조회한다.
# 같은 WI에 속한 다른 주제의 CR과 구분하도록 WI 코드 조건과 제목 조건을 함께 사용한다.
_Q_CR_CATALOG = _HEAD + """
AND t:CR AND ALL(pat IN $pats WHERE toLower(t.title) =~ pat)
MATCH (t)-[:MODIFIES]->(s:Spec)
OPTIONAL MATCH (t)-[:MODIFIES_SECTION]->(sec:Section)-[:BELONGS_TO_SPEC]->(section_spec:Spec)
WHERE section_spec.specNumber = s.specNumber
OPTIONAL MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
RETURN t.tdocNumber AS tdoc, t.crNumber AS cr_number, t.crCategory AS category,
       t.status AS status, t._targetRelease AS release_raw, t.title AS title,
       s.specNumber AS spec, w.workItemCode AS wi_code,
       collect(DISTINCT sec.sectionNumber) AS sections,
       collect(DISTINCT m.meetingNumber)[0] AS meeting,
       collect(DISTINCT m.meetingNumberInt)[0] AS meeting_int
"""

_Q_LABELS = "CALL db.labels() YIELD label RETURN collect(label) AS labels"

_REQUIRED_LABELS = ("WorkItem", "Tdoc", "Meeting")


def _base_codes(step0: dict) -> list[str]:
    """Step 0의 bound_bases를 우선하고, 이전 형식의 base_code·codes를 지원한다."""
    b = step0.get("wi_binding") or {}
    # bound_bases에는 release별 WI 대응에서 확인한 후속 WI 코드도 포함된다.
    # 이전 형식에만 base_code 또는 codes를 사용한다.
    if b.get("bound_bases"):
        return list(b["bound_bases"])
    if b.get("base_code"):
        return [b["base_code"]]
    return list(b.get("codes") or [])


def _q(wg: str, query: str, errors: dict, **params) -> list[dict]:
    """WG 질의. 예외는 errors 에 적고 빈 결과를 돌린다 — 접속 실패는 0건이 아니다."""
    try:
        return run_cypher(wg, query, **params)
    except Exception as exc:  # 접속 불가·인증 실패·문법 오류가 전부 여기로 온다
        errors.setdefault(wg, []).append(f"{type(exc).__name__}: {exc}")
        return []


def counts(bases: list[str], errors: dict) -> dict:
    """WG별 Tdoc/CR 건수 + 코드별 내역 + 실측된 코드 표면형(변종 포함)."""
    tdocs, crs, per_code, codes = {}, {}, {}, set()
    for wg in wg_labels():
        for row in _q(wg, _Q_COUNTS, errors, bases=bases):
            tdocs[wg] = tdocs.get(wg, 0) + int(row["tdocs"] or 0)
            crs[wg] = crs.get(wg, 0) + int(row["crs"] or 0)
            codes.update(row["codes"] or [])
        rows = _q(wg, _Q_PER_CODE, errors, bases=bases)
        per_code[wg] = [{"code": r["code"], "tdocs": int(r["tdocs"] or 0),
                         "crs": int(r["crs"] or 0)} for r in rows if r["code"]]
    # 0건 WG도 남긴다 — 현재 적재 그래프의 WI 코드·관계 조건으로 조회한 건수다.
    for wg in wg_labels():
        tdocs.setdefault(wg, 0)
        crs.setdefault(wg, 0)
        per_code.setdefault(wg, [])
    return {"tdocs": tdocs, "crs": crs, "per_code": per_code, "codes": sorted(codes)}


def zero_wg_check(tdocs: dict, errors: dict) -> dict:
    """0건 WG의 필수 라벨을 확인한다. 조회 범위의 0건과 라벨 부재를 구분한다."""
    out = {}
    for wg, n in tdocs.items():
        if n or wg in errors:
            continue
        rows = _q(wg, _Q_LABELS, errors)
        if wg not in errors and (
                not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or not isinstance(rows[0].get("labels"), list)
                or any(not isinstance(label, str) for label in rows[0]["labels"])):
            errors.setdefault(wg, []).append("ValueError: 라벨 조회 응답 형식 오류")
        if wg in errors:
            out[wg] = {"labels_present": None, "missing_labels": None,
                       "verdict": "미확정 — 라벨 조회 실패"}
            continue
        labels = set(rows[0]["labels"])
        missing = [lb for lb in _REQUIRED_LABELS if lb not in labels]
        out[wg] = {"labels_present": not missing, "missing_labels": missing,
                   "verdict": ("실제 0건 — 라벨은 존재" if not missing
                               else "대상 아님 — 라벨 부재로 0행")}
    return out


def meetings(bases: list[str], errors: dict) -> list[dict]:
    """회의 분포. WG 로 묶고 그 안에서 최신 우선.

    WG 별 회의번호 체계가 달라 한 축에 섞으면 없는 동시성이 만들어진다. 그래서 전역
    정렬을 쓰지 않고 WG 로 먼저 묶는다.
    """
    out: list[dict] = []
    for wg in wg_labels():
        rows = _q(wg, _Q_MEETINGS, errors, bases=bases)
        out.extend({"wg": wg, "meeting": r["meeting"],
                    "meetingNumberInt": r["meetingNumberInt"],
                    "canonical": r["canonical"],
                    "tdocs": int(r["tdocs"] or 0), "crs": int(r["crs"] or 0)} for r in rows)
    out.sort(key=lambda r: (r["wg"], -(r["meetingNumberInt"] or 0)))
    return out


def companies(bases: list[str], errors: dict) -> list[dict]:
    """회사 구성. 관측된 표면형 그대로 세고 WG 별 내역을 유지한다.

    표면형은 정규화돼 있지 않다. 같은 그룹의 다른 표기를 임의로 합치면 순위가 바뀌므로
    합산하지 않는다. 상위 N 컷도 여기서 하지 않는다 — 분포를 본 뒤 근거와 함께 정한다.
    """
    acc: dict[str, dict] = {}
    for wg in wg_labels():
        for row in _q(wg, _Q_COMPANIES, errors, bases=bases):
            name = row["company"]
            if not name:
                continue
            rec = acc.setdefault(name, {"company": name, "tdocs": 0, "crs": 0, "per_wg": {}})
            rec["tdocs"] += int(row["tdocs"] or 0)
            rec["crs"] += int(row["crs"] or 0)
            rec["per_wg"][wg] = int(row["tdocs"] or 0)
    return sorted(acc.values(), key=lambda r: (-r["tdocs"], r["company"]))


def cr_coverage(bases: list[str], errors: dict) -> dict:
    """WG별 CR의 Spec·Section 관계 적재 비율과 규격·절 목록을 집계한다.

    ratio_section이 1 미만이면 일부 CR에 MODIFIES_SECTION 관계가 없다.
    절 목록을 해석할 때 이 적재 비율도 함께 확인한다.
    """
    per_wg: dict[str, dict] = {}
    per_spec: dict[str, dict] = {}
    sections: list[dict] = []
    total = {"crs_total": 0, "with_spec": 0, "with_section": 0, "clauses_text": 0}
    for wg in wg_labels():
        for row in _q(wg, _Q_CR_COVERAGE, errors, bases=bases):
            n = int(row["crs_total"] or 0)
            per_wg[wg] = {
                "crs_total": n,
                "crs_with_spec_edge": int(row["with_spec"] or 0),
                "crs_with_section_edge": int(row["with_section"] or 0),
                "crs_with_clauses_text": int(row["clauses_text"] or 0),
                "ratio_section": (int(row["with_section"] or 0) / n) if n else None,
            }
            for k in total:
                total[k] += int(row[k] or 0)
        for row in _q(wg, _Q_CR_SPEC, errors, bases=bases):
            spec = row["spec"]
            if not spec:
                continue
            rec = per_spec.setdefault(spec, {"spec": spec, "crs": 0, "wgs": []})
            rec["crs"] += int(row["crs"] or 0)
            if wg not in rec["wgs"]:
                rec["wgs"].append(wg)
        for row in _q(wg, _Q_CR_SECTION, errors, bases=bases):
            sections.append({"wg": wg, "spec": row["spec"], "section": row["section"],
                             "title": row["title"], "crs": int(row["crs"] or 0)})
    sections.sort(key=lambda r: (-r["crs"], str(r["spec"]), str(r["section"])))
    n_all = total["crs_total"]
    return {
        "crs_total": n_all,
        "crs_with_spec_edge": total["with_spec"],
        "crs_with_section_edge": total["with_section"],
        "ratio_spec": (total["with_spec"] / n_all) if n_all else None,
        "ratio_section": (total["with_section"] / n_all) if n_all else None,
        "per_wg": per_wg,
        "per_spec": {k: v for k, v in sorted(per_spec.items(), key=lambda kv: -kv[1]["crs"])},
        "spec_count_distinct_specnumber": len(per_spec),
        "sections": sections,
        "clauses_affected_text": {
            "filled": total["clauses_text"], "of": n_all,
            "note": ("CR 노드의 텍스트 프로퍼티 채움 비율. MODIFIES_SECTION 의 대체물이 "
                     "아니며, 이 값을 근거로 쓸 때는 텍스트 필드 출처임을 함께 적는다"),
        },
        "note": ("절 커버리지가 1 미만이면 절 목록의 결손은 '미수정' 이 아니라 '절 연결 "
                 "부재' 일 수 있다 — 절 수준 주장은 이 비율을 붙여서만 한다"),
    }


def _release_surface(raw) -> str:
    """release 노드 ID의 마지막 경로에서 밑줄을 하이픈으로 바꾼다.

    예를 들어 tdoc:release/Rel_19는 Rel-19가 된다. 값이 없으면 설정에 선언된
    미확정 문구를 반환하며 다른 CR이나 WI의 release로 대체하지 않는다.
    """
    untagged = ((load_axis_map().get("release_attribution") or {})
                .get("label_surface") or {}).get("untagged", "release 귀속 미확정")
    if not raw:
        return untagged
    tail = str(raw).rsplit("/", 1)[-1]
    return tail.replace("_", "-") if tail else untagged


def cr_catalog(bases: list[str], vocab: dict, errors: dict) -> dict:
    """WI 대응과 제목 어휘 조건을 모두 충족한 CR 목록과 집계를 반환한다.

    vocab.abbreviation의 어휘로 제목 패턴을 만들고 WI 코드 범위 bases와 함께
    WG별 조회에 전달한다. TDoc ID로 중복을 합치며 규격별 절 번호와 일치 어휘를
    보존한다. 같은 WI 범위의 전체 CR 건수를 별도로 조회해 선별 건수·제외 건수,
    상태 분포, release·규격별 건수를 반환한다.
    """
    terms = [t for t in (vocab.get("abbreviation") or [])]
    rows: dict[str, dict] = {}
    for term in terms:
        toks = [t.lower() for t in tokenize(term)]
        if not toks:
            continue
        pats = title_patterns(toks)
        for wg in wg_labels():
            for r in _q(wg, _Q_CR_CATALOG, errors, bases=bases, pats=pats):
                td = r["tdoc"]
                if not td:
                    continue
                rec = rows.setdefault(str(td), {
                    # 선언된 cr_number 표시 복원 규칙을 적용한다. 과거 RAN1에 적재된
                    # 실수 형식 문자열(`162.0`)도 이 규칙으로 표시 번호를 복원한다.
                    "tdoc": str(td), "wg": wg,
                    "cr_number": plan_doc.repair_value("cr_number", r["cr_number"]),
                    "category": r["category"], "status": r["status"],
                    "release": _release_surface(r["release_raw"]),
                    "spec": r["spec"], "wi_code": r["wi_code"],
                    "sections": [x for x in (r["sections"] or []) if x],
                    "sections_by_spec": {},
                    "meeting": r["meeting"], "meeting_int": r["meeting_int"],
                    "title": r["title"], "matched_terms": [],
                })
                if term not in rec["matched_terms"]:
                    rec["matched_terms"].append(term)
                # 한 CR 이 여러 spec 을 고치면 spec 별로 행이 나온다. 첫 행만 두면 나머지
                # spec 이 조용히 사라지므로 합집합으로 유지한다.
                if r["spec"] and r["spec"] != rec["spec"]:
                    rec.setdefault("spec_extra", [])
                    if r["spec"] not in rec["spec_extra"]:
                        rec["spec_extra"].append(r["spec"])
                for sec in (r["sections"] or []):
                    if sec and sec not in rec["sections"]:
                        rec["sections"].append(sec)
                # 한 CR 이 여러 규격을 수정할 때 절 번호의 소속을 유지한다. 전체 sections 는
                # 이전 호출부용 합집합이며, 규격별 절 표시는 이 사전을 사용한다.
                spec_sections = rec["sections_by_spec"].setdefault(str(r["spec"]), [])
                for sec in (r["sections"] or []):
                    if sec and sec not in spec_sections:
                        spec_sections.append(sec)

    out = sorted(rows.values(), key=lambda x: (x["wg"], -(x["meeting_int"] or 0), x["tdoc"]))

    # 모집단 — 같은 WI 대응 조건에 해당하는 CR 전체. 목록과 이 값의 차이가 곧 선별로 뺀 양이다.
    pop = 0
    for wg in wg_labels():
        for r in _q(wg, _Q_CR_COVERAGE, errors, bases=bases):
            pop += int(r["crs_total"] or 0)

    status: dict[str, int] = {}
    by_rel_spec: dict[str, dict[str, int]] = {}
    with_section = 0
    for r in out:
        st = (r["status"] or "(미표기)").lower()
        status[st] = status.get(st, 0) + 1
        by_rel_spec.setdefault(r["release"], {})
        for sp in [r["spec"]] + list(r.get("spec_extra") or []):
            if sp:
                by_rel_spec[r["release"]][sp] = by_rel_spec[r["release"]].get(sp, 0) + 1
        if r["sections"]:
            with_section += 1

    # `revised` 를 목록에서 빼도 되는가 — 통념이 아니라 이 코퍼스에서 확인한다.
    # 같은 (spec, CR 번호)에 revised/agreed 상태가 공존하는 비율이다.
    # 개정 순서·후속 승계는 이 상태 집합만으로 판정하지 않는다.
    keys: dict[tuple, set] = {}
    for r in out:
        if r["cr_number"]:
            for spec in [r["spec"]] + list(r.get("spec_extra") or []):
                if spec:
                    keys.setdefault((str(spec), str(r["cr_number"])), set()).add(
                        (r["status"] or "").lower())
    revised = [k for k, v in keys.items() if "revised" in v]
    superseded = [k for k in revised if "agreed" in keys[k]]

    return {
        "rows": out,
        "selection": {
            "population_wi_bound_crs": pop,
            "identifier_matched_crs": len(out),
            "excluded": pop - len(out),
            "terms": terms,
            "term_class": 'abbreviation (식별 어휘) — Step 0의 release별 WI 조회와 같은 어휘',
            "predicate": ('WI 대응 코드와 제목의 식별 어휘 조건을 모두 충족한 CR을 선별한다.'),
            "recall_caveat": ('WI 대응과 제목 어휘 조건으로 선별한 목록이다. 전체 WI 대응 CR 건수와 선별 건수를 함께 제공한다.'),
        },
        "status_distribution": dict(sorted(status.items(), key=lambda kv: -kv[1])),
        "by_release_spec": {rel: dict(sorted(v.items(), key=lambda kv: -kv[1]))
                            for rel, v in sorted(by_rel_spec.items())},
        "section_edge": {
            "with_section": with_section, "of": len(out),
            "ratio": (with_section / len(out)) if out else None,
            "note": ("절 연결이 없는 행의 빈 절 칸은 '그 절을 안 고쳤다' 가 아니라 "
                     "'이 CR 에 절 연결이 없다' 다"),
        },
        "supersession_check": {
            "revised_keys": len(revised), "with_agreed_sibling": len(superseded),
            "ratio": (len(superseded) / len(revised)) if revised else None,
            "key": "(spec, crNumber)",
            "note": ("동일 키의 revised/agreed 상태 공존율. 개정 순서와 승계는 별도 확인한다. 비율이 1 미만이면 "
                     "agreed 상태가 함께 없는 revised 키가 남아 있으며, agreed 만 싣는 "
                     "목록은 그만큼 하한이다"),
        },
    }


def crosscheck(step0: dict, cnt: dict) -> dict:
    """Step 0 실증 행 ↔ Step 3 재계수 대조. 차이의 원인은 코드·질의·그래프 상태로 확인한다.

    총계만 맞추면 WG 사이에서 상쇄된 어긋남을 놓치므로 WG 별로 대조한다.
    """
    rows = [e for e in ((step0.get("wi_binding") or {}).get("evidence") or [])
            if isinstance(e, dict)]
    s0_t = {e.get("wg"): e.get("tdoc_count") for e in rows}
    s0_c = {e.get("wg"): e.get("cr_count") for e in rows}
    per_wg = {}
    for wg in set(s0_t) | set(cnt["tdocs"]):
        per_wg[wg] = {"step0_tdocs": s0_t.get(wg), "step3_tdocs": cnt["tdocs"].get(wg),
                      "step0_crs": s0_c.get(wg), "step3_crs": cnt["crs"].get(wg)}
    mismatched = sorted(wg for wg, v in per_wg.items()
                        if v["step0_tdocs"] != v["step3_tdocs"]
                        or v["step0_crs"] != v["step3_crs"])
    return {"step0_tdocs": sum(v for v in s0_t.values() if isinstance(v, int)),
            "step3_tdocs": sum(cnt["tdocs"].values()),
            "step0_crs": sum(v for v in s0_c.values() if isinstance(v, int)),
            "step3_crs": sum(cnt["crs"].values()),
            "per_wg": per_wg, "mismatched_wgs": mismatched,
            "match": not mismatched,
            "note": ("일치" if not mismatched else
                     f"불일치 {mismatched} — Step 0과 Step 3의 WG별 TDoc·CR 건수가 다릅니다. "
                     "WI 코드 범위·조회 조건·그래프 변경 여부를 확인합니다")}


def run(case_id: str, step0: dict | None = None) -> dict:
    d = log_dir(case_id)
    if step0 is None:
        step0 = json.loads((d / "step0_feature_resolve.json").read_text(encoding="utf-8"))
    binding = step0.get("wi_binding") or {}
    bases = _base_codes(step0)
    if not binding.get("bound") or not bases:
        return {"case_id": case_id, "skipped": True,
                # 키 이름은 호출부(synthesize._activity)가 읽는 것과 같아야 한다. 다르면
                # SKIP 사유가 최종 로그에서 조용히 사라지고 "세지 않았음" 이 "활동 없음" 처럼 남는다.
                "skip_reason": ("Step 0에서 연결할 WorkItem을 확인하지 못해 활동량 집계를 생략합니다 "
                                "(집계하지 않은 상태를 활동 0건으로 기록하지 않습니다)"),
                "binding_reason": (binding.get("binding_rule") or {}).get("reason"),
                "tdocs": {}, "crs": {}, "meetings": [], "companies": [],
                "cr_section_coverage": {}}

    errors: dict = {}
    cnt = counts(bases, errors)
    rec = {
        "case_id": case_id,
        "feature_keyword": step0.get("feature_keyword"),
        "skipped": False,
        "base_code": binding.get("base_code") or bases[0],
        "bound_bases": bases,
        "code_match": ("ANY(b IN $bases WHERE toLower(w.workItemCode) STARTS WITH toLower(b))"
                       " — 연결한 base 코드 전체를 집계 대상에 포함"),
        "entry_relation": "(:Tdoc)-[:RELATED_TO]->(:WorkItem)",
        "endpoints": {wg: bolt_uri(wg) for wg in wg_labels()},
        "codes_observed": cnt["codes"],
        "release": binding.get("release"),
        "tdocs": cnt["tdocs"],
        "crs": cnt["crs"],
        "per_code": cnt["per_code"],
        "meetings": meetings(bases, errors),
        "companies": companies(bases, errors),
        "cr_section_coverage": cr_coverage(bases, errors),
        "cr_catalog": cr_catalog(bases, step0.get("probe_vocabulary") or {}, errors),
        "count_semantics": ("CR 은 Tdoc:CR 멀티라벨이므로 crs ⊂ tdocs 다. 두 값을 더하지 "
                            "말 것. per_code 는 코드별 distinct 계수라, 한 Tdoc 이 두 코드 "
                            "변종에 걸리면 코드별 합이 WG 총계를 넘을 수 있다"),
        "denominator_caveat": ("비율의 분모에는 현재 적재 범위·조회 조건·관측 시점을 "
                               "명시한다. feature 내부 건수는 선택한 base 집합의 "
                               "관측값으로 제시한다"),
        "tail_caveat": ("마지막 회의 구간의 낮은 값은 활동 감소일 수도 수집 경계일 수도 "
                        "있다 — 둘을 구분하지 않은 채 '종료' 로 쓰지 않는다"),
    }
    rec["zero_wg_check"] = zero_wg_check(cnt["tdocs"], errors)
    rec["errors"] = errors
    rec["crosscheck"] = crosscheck(step0, cnt)
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description="Step 3 — WI 활동량(Tdoc·CR·회의·회사·CR 임팩트)")
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    rec = run(args.case_id)
    out = Path(args.out) if args.out else log_dir(args.case_id) / "step3_wi_activity.json"
    write_json(out, rec)

    if rec.get("skipped"):
        print(f"SKIP: {rec['skip_reason']}")
        print(f"-> {out}", file=sys.stderr)
        return 0
    print(f"base codes  : {rec['bound_bases']}  codes={rec['codes_observed']}")
    print(f"tdocs       : {rec['tdocs']}  (합 {sum(rec['tdocs'].values())})")
    print(f"crs         : {rec['crs']}  (합 {sum(rec['crs'].values())})")
    print(f"crosscheck  : {rec['crosscheck']}")
    print(f"errors      : {rec['errors'] or '없음'}  zero-WG {rec['zero_wg_check'] or '없음'}")
    print(f"meetings    : {len(rec['meetings'])}행  선두 {rec['meetings'][:2]}")
    print(f"companies   : {len(rec['companies'])}개  상위 "
          f"{[(c['company'], c['tdocs']) for c in rec['companies'][:5]]}")
    cov = rec["cr_section_coverage"]
    print(f"CR impact   : crs={cov['crs_total']} spec엣지={cov['crs_with_spec_edge']} "
          f"절엣지={cov['crs_with_section_edge']} (절 커버리지 {cov['ratio_section']})")
    print(f"  per_wg    : {[(k, v['crs_total'], v['crs_with_section_edge']) for k, v in cov['per_wg'].items()]}")
    print(f"  specs     : {cov['spec_count_distinct_specnumber']}종 "
          f"{[(k, v['crs']) for k, v in list(cov['per_spec'].items())[:6]]}")
    cat = rec["cr_catalog"]
    sel = cat["selection"]
    print(f"CR catalog  : WI연결 {sel['population_wi_bound_crs']} → 식별어휘 매칭 "
          f"{sel['identifier_matched_crs']}행 (제외 {sel['excluded']})")
    print(f"  status    : {cat['status_distribution']}")
    print(f"  release   : {[(k, sum(v.values())) for k, v in cat['by_release_spec'].items()]}")
    print(f"  절엣지    : {cat['section_edge']['with_section']}/{cat['section_edge']['of']} "
          f"승계확인 {cat['supersession_check']['with_agreed_sibling']}/"
          f"{cat['supersession_check']['revised_keys']}")
    print(f"-> {out}", file=sys.stderr)
    return 1 if rec["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
