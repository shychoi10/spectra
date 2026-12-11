#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Step 5b — 제어 아티팩트 이름으로 코퍼스의 정의 절을 조회한다.

Spec: docs/capability/feature-planning/steps/step_5_synthesis.md
      docs/capability/feature-planning/steps/layer_axis_map.yaml §control_artifact_map
LLM 호출: 0 (Qdrant lexical 조회만)
산출: logs/capability/feature-planning/{case_id}/step5_definition_sites.json

Step 2 조인 결과의 anchor와 synthesis.json 절차의 trigger·steps.text에서
백틱 식별자를 모은다. 각 이름을 artifact_kinds에 선언된 컬렉션·필드로 조회하고,
조회 결과에 따라 종류별 정의 절과 조회 경로를 기록한다. 후보의 출처는 별도로 남긴다.

제목 조회는 양끝 공백을 제거한 제목이 선언된 형식과 정확히 일치해야 한다.
정확 필드 조회는 해당 필드와 선택적 member_field를 사용하며, member_field가
선언되면 defines_member 또는 출처 없는 capability.feature 일치로 결과를 확인한다.
본문 조회에서 field_definition 확인이 선언되면 필드 선언 줄을 대조하고,
선언에 따라 release 접미사를 허용한다. spec과 절 번호 prefix도 결과에 적용한다.
기본 조회에 결과가 없으면 해당 종류에 선언된 대체 조회를 사용한다.
primary_over_fallback이 참이고 기본 조회 결과가 하나라도 있으면 대체 조회 결과를 제외한다.

각 조회는 최대 64개 payload를 회수한 뒤 추가 필터를 적용한다. 결과가 없다는
사실만으로 전체 코퍼스에 정의가 없다고 판정하지 않는다. 조회 예외는 errors에
기록하고 해당 이름을 identifiers와 미해석·합성 입력 전용 집계에서 제외한다.

## Changelog
- 신설. 제어 아티팩트 대응표(control_artifact_map)의 정의 자리 공급자."""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common
import plan_doc
from planning_common import PROJECT_ROOT, log_dir
sys.path.insert(0, str(PROJECT_ROOT / 'scripts/common/common'))
from capability_members import defines_member

SCHEMA_VERSION = "1.0"
OUT_NAME = "step5_definition_sites.json"
JOIN_NAME = "step2_cross_layer_join.json"
SYNTHESIS_NAME = "synthesis.json"
BACKTICK = re.compile(r"`([^`]+)`")
SCROLL_LIMIT = 64


def artifact_kinds() -> list:
    """축 지도의 artifact_kinds를 반환한다. 목록이나 종류별 resolution이 없으면 ValueError."""
    cfg = planning_common.load_axis_map().get("control_artifact_map") or {}
    kinds = cfg.get("artifact_kinds") or []
    if not kinds:
        raise ValueError("축 지도 control_artifact_map.artifact_kinds 미선언 — "
                         "되짚을 종류를 코드가 만들지 않는다")
    for k in kinds:
        if not k.get("resolution"):
            raise ValueError(f"artifact_kinds[{k.get('id')}].resolution 미선언 — "
                             "해석 방식을 코드가 고르지 않는다")
    return kinds


def suffix_key() -> re.Pattern:
    """대조용 이름에서 release 접미사를 제거할 정규식을 반환한다. 원래 이름은 유지한다."""
    return re.compile(_suffix_pattern())


def _suffix_pattern() -> str:
    cfg = (planning_common.load_axis_map().get("control_artifact_map") or {}).get("release_suffix_key") or {}
    pat = cfg.get("pattern")
    if not pat:
        raise ValueError("control_artifact_map.release_suffix_key.pattern 미선언")
    return pat


def _optional_suffix() -> str:
    """선언된 접미사 정규식의 끝 $를 제거하고 선택적 비포획 그룹으로 감싸 반환한다."""
    return "(?:" + _suffix_pattern().rstrip("$") + ")?"


def precedence() -> dict:
    """축 지도에 선언된 kind_precedence를 반환한다. 선언이 없으면 빈 dict를 반환한다."""
    return (planning_common.load_axis_map().get("control_artifact_map") or {}).get("kind_precedence") or {}


def candidates(case_id: str, case_dir: Path) -> list:
    """조인 anchor와 합성 절차의 백틱 식별자를 이름별로 합쳐 정렬해 반환한다.

    각 항목의 from에 join_anchor·step_text 출처를 정렬해 기록한다.
    조인 파일은 필수이며, synthesis.json은 있을 때 procedure_lanes의 trigger와
    steps.text를 읽는다. 빈 이름은 제외하고 같은 이름의 출처는 중복을 제거한다."""
    src: dict = {}
    p = log_dir(case_id) / JOIN_NAME
    if not p.is_file():
        raise FileNotFoundError(f"{p} 부재 — 되짚을 앵커를 이 파일에서 읽는다")
    for j in json.loads(p.read_text(encoding="utf-8")).get("cross_layer_joins") or []:
        a = str(j.get("anchor") or "").strip()
        if a:
            src.setdefault(a, set()).add("join_anchor")
    sp = case_dir / SYNTHESIS_NAME
    if sp.is_file():
        doc = json.loads(sp.read_text(encoding="utf-8"))
        for lane in doc.get("procedure_lanes") or []:
            texts = [str(lane.get("trigger") or "")]
            texts += [str(s.get("text") or "") for s in (lane.get("steps") or [])]
            for t in texts:
                for tok in BACKTICK.findall(t):
                    tok = tok.strip()
                    if tok:
                        src.setdefault(tok, set()).add("step_text")
    return [{"name": n, "from": sorted(v)} for n, v in sorted(src.items())]


def _hits_for(kind: dict, name: str, res: dict | None = None) -> list:
    """한 종류의 정의 자리 조회. 선언된 제목·정확 필드·본문 대조를 적용한다.

    제목은 양끝 공백을 제거한 값이 선언된 제목 형식과 같아야 한다. 본문 조회는
    field_definition 확인이 선언된 경우에만 필드 선언 줄을 추가로 대조한다.
    회수 상한 뒤에 spec·절 번호 prefix·본문 확인을 적용하므로 결과 수는 완전성 지표가 아니다.
    """
    res = res or kind["resolution"]
    site = kind.get("definition_site") or {}
    coll = site.get("collection")
    if not coll:
        return []
    specs = site.get("spec")
    specs = specs if isinstance(specs, list) else ([specs] if specs else [])
    out = []
    if res["by"] == "exact_field":
        must = [{"key": res["field"], "match": {"value": name}}]
        if res.get('member_field'):
            must = [{'should': must + [{'key': res['member_field'], 'match': {'value': name}}]}]
        rows = planning_common.qscroll(coll, must, limit=SCROLL_LIMIT)
        if res.get('member_field'):
            rows = [r for r in rows if defines_member(r, name) or
                    (not (r.get('capability') or {}).get('source') and
                     (r.get('capability') or {}).get('feature') == name)]
    elif res["by"] == "body_text":
        if res.get("identifier_form") == "single_token" and re.search(r"\s", name):
            # single_token 규칙에서는 공백이 포함된 후보를 조회하지 않는다.
            return []
        # 본문 검색 결과에 다른 식별자가 포함될 수 있으므로 field_definition이
        # 선언된 경우 아래 정규식으로 후보 이름의 필드 선언 줄을 확인한다.
        rows = planning_common.qscroll(coll, [{"key": res["field"], "match": {"text": name}}],
                              limit=SCROLL_LIMIT)
        if res.get("confirm") == "field_definition":
            # 줄 시작의 후보 이름 뒤에 공백과 다음 토큰이 있는지 확인한다.
            # release_suffix_tolerant가 참이면 선언된 release 접미사도 허용한다.
            tail = _optional_suffix() if res.get("release_suffix_tolerant") else ""
            pat = re.compile(r"(?m)^\s*(" + re.escape(name) + tail + r")\s+\S")
            kept = []
            for r in rows:
                m = pat.search(str(r.get(res["field"]) or "")) or pat.search(str(r.get("asn1") or ""))
                if m:
                    # 정규식에 일치한 이름을 저장해 결과에 원문의 release 접미사를 보존한다.
                    r = dict(r)
                    r["_definedName"] = m.group(1)
                    kept.append(r)
            rows = kept
    else:
        must = [{"key": res["field"], "match": {"text": name}}]
        rows = planning_common.qscroll(coll, must, limit=SCROLL_LIMIT)
        want = res["title_form"].replace("{식별자}", name)
        rows = [r for r in rows if str(r.get(res["field"]) or "").strip() == want]
    pref = res.get("section_number_prefix") or {}
    for r in rows:
        spec = str(r.get("specNumber") or "")
        if specs and spec not in specs:
            continue
        # spec별 절 번호 prefix가 선언되어 있으면 해당 prefix의 결과만 유지한다.
        if pref.get(spec) and not str(r.get("sectionNumber") or "").startswith(pref[spec]):
            continue
        dkind, dval = plan_doc.destination_of(r)
        hit = {"chunkId": str(r.get("chunkId") or ""), "collection": coll,
               "spec": spec, "sectionNumber": str(r.get("sectionNumber") or ""),
               "destinationKind": dkind, "destination": dval,
               "sectionTitle": str(r.get("sectionTitle") or "")}
        if r.get("_definedName") and r["_definedName"] != name:
            hit["definedName"] = r["_definedName"]
        if defines_member(r, name):
            hit['capability'] = r['capability']
            hit['text'] = r['text']
            hit['parentSectionId'] = r['parentSectionId']
            hit['specReleases'] = r['specReleases']
        out.append(hit)
    return out


def resolve(name: str, kinds: list) -> tuple[dict, dict]:
    """이름을 각 종류의 조회 규칙으로 검색하고 종류별 결과와 조회 경로 dict를 반환한다.

    각 종류의 기본 조회에 결과가 없고 resolution_fallback이 선언되어 있으면
    대체 조회를 수행한다. 결과가 있는 종류만 found와 via에 기록한다.
    primary_over_fallback이 참이고 기본 조회 결과가 하나라도 있으면
    모든 종류의 대체 조회 결과를 두 dict에서 제거한다."""
    found, via = {}, {}
    for k in kinds:
        hits = _hits_for(k, name)
        path = "resolution"
        if not hits and k.get("resolution_fallback"):
            hits = _hits_for(k, name, k["resolution_fallback"])
            path = "resolution_fallback"
        if hits:
            found[k["id"]] = hits
            via[k["id"]] = path
    if precedence().get("primary_over_fallback") and \
            any(v == "resolution" for v in via.values()):
        for kid in [k for k, v in via.items() if v == "resolution_fallback"]:
            del found[kid], via[kid]
    return found, via


def run(case_id: str, case_dir: Path) -> dict:
    kinds = artifact_kinds()
    suf = suffix_key()
    cands = candidates(case_id, case_dir)
    recs, errors = [], []
    for c in cands:
        try:
            found, via = resolve(c["name"], kinds)
        except Exception as exc:                      # noqa: BLE001 — 조회 실패는 기록하고 계속
            errors.append({"name": c["name"], "error": str(exc)})
            continue
        # 조회 결과의 definedName이 하나이면 display에 사용하고, 없거나 여러 개이면 후보 이름을 사용한다.
        defined = sorted({h["definedName"] for hits in found.values()
                          for h in hits if h.get("definedName")})
        rec = {"name": c["name"], "key": suf.sub("", c["name"]), "from": c["from"],
               "kinds": sorted(found), "via": via, "sites": found,
               "display": defined[0] if len(defined) == 1 else c["name"]}
        if len(found) > 1:
            rec["ambiguous"] = True
        recs.append(rec)
    resolved = [r for r in recs if r["kinds"]]
    by_kind: dict = {}
    for r in resolved:
        for k in r["kinds"]:
            by_kind[k] = by_kind.get(k, 0) + 1
    return {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "rule": "정의 자리 = 그 식별자를 제목으로 세운 절 (capability 는 이름 자리 정확 일치)",
        "candidates": len(cands),
        "totals": {
            "resolved": len(resolved),
            "unresolved": len(recs) - len(resolved),
            "ambiguous": sum(1 for r in resolved if r.get("ambiguous")),
            "by_kind": by_kind,
            "probe_errors": len(errors),
            "from_step_text_only": sum(1 for r in recs if r["from"] == ["step_text"]),
        },
        "errors": errors,
        "identifiers": recs,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Step 5b — 제어 아티팩트 정의 자리 되짚기")
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--case-dir", default="")
    args = ap.parse_args()
    case_dir = Path(args.case_dir) if args.case_dir else planning_common.case_dir_for(args.case_id)
    if not case_dir.is_absolute():
        case_dir = (PROJECT_ROOT / case_dir).resolve()
    rec = run(args.case_id, case_dir)
    out = log_dir(args.case_id) / OUT_NAME
    planning_common.write_json(out, rec)
    t = rec["totals"]
    print(f"후보        : {rec['candidates']}개 (합성 본문에서만 온 것 {t['from_step_text_only']})")
    print(f"해석        : {t['resolved']}개  미해석 {t['unresolved']}  종류 겹침 {t['ambiguous']}")
    print(f"종류별      : {t['by_kind']}")
    print(f"조회 오류   : {t['probe_errors']}건")
    print(f"-> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
