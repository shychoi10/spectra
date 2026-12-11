#!/usr/bin/env python3
"""케이스 게이트 3종(layer_coverage · corpus_boundary · wi_binding)의 반증력 시험.

무엇을 확인하는가
  게이트가 exit 0 을 내는 것은 무결성의 근거가 아니다. 규칙 하나를 고의로 깨면
  그 규칙에 대응하는 검사가 FAIL 로 뒤집히고 exit 1 + BLOCKING 토큰이 나오는지를
  규칙별로 확인해야 그 게이트가 반증 가능하다고 말할 수 있다.

자기 점검 의무 (memory lesson_replay_fixture_must_selfcheck)
  각 변이는 "무엇을 어떻게 깼는가" 와 "그래서 어느 검사가 깨져야 하는가" 를 함께
  선언하고, 변이 적용 후 baseline 과 실제로 달라졌는지(=변이가 먹었는지)를 먼저 단언한다.
  변이가 baseline 과 동일하면 그 확인은 무효로 처리한다.

실행: python3 scripts/capability/feature-planning/test_case_gates.py
exit 0 = 변이·가드 검사가 모두 기대와 일치, exit 1 = 기대 판정 불일치 또는 검사 전제 미충족.
실제 케이스 디렉토리는 건드리지 않는다 — 임시 디렉토리에 합성 픽스처를 새로 쓴다.
성공·실패·중단 뒤에는 이 실행이 만든 임시 픽스처를 정리한다.
"""
from __future__ import annotations

import contextlib
import copy
import importlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE_DIR = HERE
WORK: Path

sys.path.insert(0, str(GATE_DIR))
import planning_common  # noqa: E402
import plan_doc  # noqa: E402
import check_feature_wi_binding as wi_gate  # noqa: E402
import check_feature_corpus_boundary as _boundary  # noqa: E402

GATES = {
    "coverage": (GATE_DIR / "check_feature_layer_coverage.py", "FEATURE-LAYER-COVERAGE"),
    "boundary": (GATE_DIR / "check_feature_corpus_boundary.py", "FEATURE-CORPUS-BOUNDARY"),
    "wi": (GATE_DIR / "check_feature_wi_binding.py", "FEATURE-WI-BINDING"),
}

WI_CODES = ["NR_Mob_enh2-Core", "NR_Mob_enh2-Perf", "NR_Mob_enh2-UEConTest"]
RELEASE = "Rel-18"
FEATURE_KEYWORD = "LTM"

# release 를 걸쳐 이어지는 feature 의 확장 층. 층을 하나만 두면 'release별 WI 대응' 검사가 baseline
# 에서 SKIP 으로만 지나가 반증 확인이 성립하지 않으므로, 픽스처는 두 release의 WI 대응을 포함한다.
RELEASE_EXT = "Rel-19"
WI_CODES_EXT = ["NR_Mob_Ph4-Core", "NR_Mob_Ph4-Perf"]
WI_CODES_ALL = WI_CODES + WI_CODES_EXT

# 층을 연 근거 어휘. 게이트는 이 목록을 믿지 않고 문자열에서 `-rNN` 을 다시 뽑아 층 번호와
# 대조하므로, 접미사를 떼면(변이) 같은 층이 근거 없이 열린 것으로 잡혀야 한다.
RELEASE_ANCHORS = {
    RELEASE: ["ltm-Config-r18", "cellSwitchCommand-r18"],
    RELEASE_EXT: ["cltm-ExecutionConditionL1-r19", "subsequentLTM-r19"],
}

# SoT 카탈로그가 이 feature 에 달아 둔 시드. 하네스가 리터럴로 들고 있으면 카탈로그가
# 바뀔 때 픽스처만 조용히 낡으므로 게이트와 같은 SoT 에서 읽는다.
SEED_WIDS = wi_gate.catalog_seed_wids(FEATURE_KEYWORD)
# 자격 표기 문장도 마찬가지다. 하네스가 문장을 따로 지어 두면 SoT 쪽 문구를 다듬는 순간
# 픽스처만 낡은 문장을 들고 남아, 변이 앵커가 조용히 어긋난다(실제로 어긋난 적이 있다).
SEED_DISCLOSURE = str((planning_common.wi_matching().get("catalog_seed") or {})
                      .get("unvalidated_note") or "").strip()

# 픽스처 본문이 '미적재' 마커와 함께 인용하는 두 spec. 회수 기록 유무가 게이트 면제 순서를
# 가르므로 변이(마커 제거)와 대조군을 각각 어느 줄에 걸지 결정한다. 앞의 것은 이 케이스가
# 회수한 chunk·census 어디에도 나오지 않아야 성립한다 — main() 이 실행 전에 단언한다.
FOREIGN_UNRECEIPTED = "26.501"                                                     # 회수 기록 없음
FOREIGN_RECEIPTED = str((planning_common.axis("multi_rat_dc") or {}).get("specs", [""])[0])  # CR 파티션 회수 기록 보유

# 픽스처 census·프로브가 쓰는 컬렉션. 이름을 리터럴로 박으면 계약이 바뀔 때 픽스처만 낡으므로
# 계약 SoT 에서 spec 조건이 서는 kind 를 뽑아 이름 규칙(`ran{n}_{kind}`)으로 만든다.
def _kinds_with_spec_field(want: bool) -> list:
    cc = planning_common.load_axis_map()["collection_contracts"]
    return [k for k in planning_common.contract_kinds() if bool((cc[k] or {}).get("spec_field")) is want]


_SPEC_KINDS = _kinds_with_spec_field(True)
CENSUS_COLLECTION = f"ran2_{_SPEC_KINDS[0]}" if _SPEC_KINDS else ""
CENSUS_COLLECTION_2 = f"ran2_{_SPEC_KINDS[1]}" if len(_SPEC_KINDS) > 1 else CENSUS_COLLECTION

# 결손 근거는 식별 어휘 census 로만 판정된다. 그래서 픽스처는 두 갈래를 다 태운다 —
# 식별 어휘 행(matched=0)과 이웃 어휘 행(matched>0). 후자가 있어도 baseline 이 PASS 여야
# "이웃 어휘가 세어졌다고 부재가 뒤집히지 않는다" 는 규칙이 반증 가능하게 확인된다.
NEIGHBOUR_TERM = "handover"

# census `total` 은 행마다 달라야 한다. 서로 다른 spec 이 같은 계수를 받는 것 자체가
# spec 조건 결함의 신호이므로, 정상 픽스처가 그 신호를 내면 baseline 이 깨진다.
_TOTAL_SEQ = [0]


def census_row(spec, collection, term, identity, matched, total=None):
    _TOTAL_SEQ[0] += 1
    return {"spec": spec, "collection": collection, "term": term,
            "identity": identity, "lane": "abbreviation" if identity else "expanded_or_descriptive",
            "matched": matched,
            "total": _TOTAL_SEQ[0] * 37 + 100 if total is None else total,
            "method": "fixture count(exact)"}


def cover_partitions(entry: dict, specs: list) -> None:
    """대상 spec의 모든 적재 파티션이 census에 포함되도록 합성 행을 추가한다.

    이미 있는 (컬렉션, spec) 행은 유지해 회수·부재 변이의 matched 기대값을 보존한다.
    전체 파티션을 포함하는 대조군이 있어야 파티션 누락 변이를 검사할 수 있다."""
    have = {(str(r.get("collection")), str(r.get("spec"))) for r in entry["census"]}
    for s in specs:
        for col, _kind, _total in planning_common.spec_partitions(s):
            if (col, s) not in have:
                entry["census"].append(census_row(s, col, FEATURE_KEYWORD, True, 0))


# 생산 장치가 남기는 기계 판정 사유의 자리표. 독자 지면에 이 문자열이 그대로 실리면
# 독자 어휘 계약이 데이터 경로로 우회된 것이다.
MACHINE_REASON = "fixture machine verdict_reason: {verdict} / {aid}"

# 축별 baseline verdict. 네 어휘를 전부 태워야 각 분기의 판정 로직이 실제로 실행된다.
VERDICT_PLAN = {
    "stage2_overall": "recovered",
    "rrc": "recovered",
    "mac": "recovered",
    "phy_procedures": "recovered",
    "phy_channels": "recovered",
    "ue_capability": "recovered",
    "rrm": "recovered",
    "ng_ran_interfaces": "recovered",
    "architecture": "recovered",
    "conformance": "recovered",
    "l2_rlc_pdcp": "recovered",
    "multi_rat_dc": "recovered",      # TS 본문 미적재 + CR 파티션 근거
    "idle_mobility": "absent",
    "core_network": "absent",
    "measurements": "inconclusive",
    "security": "out_of_corpus",      # 33.501 = spec_chapter_map 미적재
}


def semantic_probe(axis_id: str, klass: str, hits: list, spec: str = "",
                   collection: str = "") -> dict:
    """조회 조건인 spec과 실제 hit의 spec을 구분하는 합성 프로브를 반환한다.

    조회 조건과 다른 spec의 hit가 반환된 경우를 별도 변이로 검사한다."""
    return {
        "kind": "semantic",
        "collection": collection or CENSUS_COLLECTION,
        "spec": spec,
        "query": f"{axis_id} {klass} probe",
        "lexical_class": klass,
        "hits": hits,
    }


# 범-축 컬렉션에서만 근거가 선 spec 의 자리. 축 본문 컬렉션에는 회수가 없는데 CR/TDoc/TR
# 한 건이 그 spec 을 떠받쳐 축 판정이 recovered 로 서는 갈래다. 픽스처가 이 갈래를 태우지
# 않으면 `axis.cross_axis_only_disclosed` 는 늘 대상 0건으로만 지나가고, 그 자리가 조용해도
# 픽스처는 알아채지 못한다. 컬렉션 kind 는 계약 SoT 의 cross_cutting 선언에서만 읽는다.
_CROSS_KINDS = sorted(planning_common.cross_axis_kinds())
CROSS_COLLECTION = f"ran2_{_CROSS_KINDS[0]}" if _CROSS_KINDS else ""


def _cross_axis_pick() -> tuple:
    """적재 spec이 둘 이상인 recovered 축과 두 번째 spec을 반환한다.

    첫 번째 spec의 축 본문 근거는 유지하고 두 번째 spec만 공통 자료 컬렉션에서
    회수한 상태를 구성한다. 적합한 축이 없으면 빈 문자열 두 개를 반환한다."""
    for aid in planning_common.axis_ids():
        if VERDICT_PLAN.get(aid) != planning_common.VERDICT_RECOVERED:
            continue
        inc = [str(x) for x in (planning_common.axis(aid) or {}).get("specs") or []
               if planning_common.spec_registry.is_in_corpus(str(x))]
        if len(inc) >= 2:
            return aid, inc[1]
    return "", ""


CROSS_AXIS, CROSS_SPEC = _cross_axis_pick()


# 서술이 서지 않는 축 1건. 축 이름을 픽스처에 박지 않고 선언 순서에서 고른다.
# 이 자리가 없으면 `axis.absence_stated` 는 늘 "판정 대상 0건" 으로만 지나가고,
# 결손을 결손으로 적으라는 계약이 한 번도 실행되지 않은 채 통과로 세어진다.
CLAIM_EMPTY_AXIS = [a for a in planning_common.axis_ids()
                    if VERDICT_PLAN.get(a) == planning_common.VERDICT_RECOVERED and a != CROSS_AXIS][-1]
# 서술 자리를 실제로 만드는 축 — 변이가 인용을 갈아 끼울 대상이다.
CLAIM_AXIS = [a for a in planning_common.axis_ids()
              if VERDICT_PLAN.get(a) == planning_common.VERDICT_RECOVERED and a != CLAIM_EMPTY_AXIS][0]
CLAIM_ACTOR = "UE"
CLAIM_TEXT = "단말은 이 레이어 규정에 따라 설정을 적용한다"


def claim_chunk(aid: str) -> str:
    """해당 축의 조회 기록에서 used로 표시하는 합성 chunkId를 반환한다."""
    return f"{[str(s) for s in (planning_common.axis(aid) or {}).get('specs') or []][0]}-Rel-18-{aid}-001"


def build_log() -> dict:
    axes = []
    for aid in planning_common.axis_ids():
        ax = planning_common.axis(aid)
        specs = [str(s) for s in ax.get("specs") or []]
        verdict = VERDICT_PLAN[aid]
        entry = {"axis_id": aid, "verdict": verdict, "specs": specs, "probes": [], "census": [],
                 # 기계 판정 사유 — 지면은 이 문자열이 아니라 구조 필드로부터 다시 지어야 한다.
                 # 픽스처가 이 자리를 비워 두면 그 계약을 되짚는 검사가 늘 대상 0건이 된다.
                 "verdict_reason": MACHINE_REASON.format(aid=aid, verdict=verdict)}

        if verdict == "recovered":
            entry["probes"].append(semantic_probe(aid, "abbreviation", [
                {"chunkId": f"{specs[0]}-Rel-18-{aid}-001", "score": 0.71,
                 "spec": specs[0], "disposition": "used", "sectionNumber": "1.1"},
                {"chunkId": f"{specs[0]}-Rel-18-{aid}-002", "score": 0.48,
                 "spec": specs[0], "disposition": "dropped",
                 "reason": "동명 표현이 다른 절차(셀 재선택)를 가리켜 본문 판독 후 기각"},
            ], spec=specs[0]))
            entry["census"].append(census_row(specs[0], CENSUS_COLLECTION,
                                              FEATURE_KEYWORD, True, 3))
            if aid == CROSS_AXIS and CROSS_COLLECTION:
                entry["probes"].append(semantic_probe(aid, "descriptive", [
                    {"chunkId": f"{CROSS_SPEC}-Rel-18-{aid}-cross-001", "score": 0.66,
                     "spec": CROSS_SPEC, "disposition": "used", "sectionNumber": "1.1"},
                ], spec=CROSS_SPEC, collection=CROSS_COLLECTION))
        elif verdict == "absent":
            for klass in ("abbreviation", "descriptive", "anchor_identifier"):
                entry["probes"].append(semantic_probe(aid, klass, [], spec=specs[0]))
            for s in specs:
                entry["census"].append(census_row(s, CENSUS_COLLECTION,
                                                  FEATURE_KEYWORD, True, 0))
                entry["census"].append(census_row(s, CENSUS_COLLECTION_2,
                                                  FEATURE_KEYWORD, True, 0))
                # 이웃 어휘는 세어져 있다. 그래도 부재는 뒤집히지 않아야 한다.
                entry["census"].append(census_row(s, CENSUS_COLLECTION,
                                                  NEIGHBOUR_TERM, False, 41))
        elif verdict == "inconclusive":
            entry["probes"].append(semantic_probe(aid, "abbreviation", [], spec=specs[0]))
            entry["census"].append(census_row(specs[0], CENSUS_COLLECTION,
                                              FEATURE_KEYWORD, True, 0))
        else:  # out_of_corpus
            entry["census"].append(census_row(specs[0], CENSUS_COLLECTION,
                                              FEATURE_KEYWORD, True, 0, total=0))
        # 한눈에 보기 표의 숫자 칸이 대조하는 자리. 이 자리를 만들지 않으면 그 칸을 재는
        # 검사가 "기록에 자리가 없다" 한 줄로만 FAIL로 판정되고, 값이 어긋난 자리는 확인되지 않는다.
        entry["serialized"] = {
            "used_hits": sum(1 for pr in entry["probes"]
                             for h in pr.get("hits") or [] if h.get("disposition") == "used"),
            "dropped_hits": sum(1 for pr in entry["probes"]
                                for h in pr.get("hits") or [] if h.get("disposition") == "dropped"),
        }
        cover_partitions(entry, specs)
        axes.append(entry)

    return {
        "schema_version": wi_gate.SUPPORTED_LOG_SCHEMAS[-1],
        "feature_keyword": FEATURE_KEYWORD,
        "axes": axes,
        "web_reinforcement": [],
        "wi_binding": {
            "bound": True,
            "codes": WI_CODES_ALL,
            "release": RELEASE,
            "evidence": [{"wg": wg, "tdoc_count": 10 + i, "cr_count": 2 + i}
                         for i, wg in enumerate(planning_common.wg_labels())],
            # release별 대응 기록: 판본, 회수한 WI 코드, WG별 관측 건수.
            # 층이 회수한 코드는 codes 에 합류해야 한다(합류하지 않으면 선언만 되고
            # 산출물에서는 보이지 않는다 → 그 자체가 결함이므로 변이로 확인한다).
            "release_bindings": [
                {"release": RELEASE, "base_code": "NR_Mob_enh2",
                 "codes": list(WI_CODES), "tdocs": 40, "crs": 8},
                {"release": RELEASE_EXT, "base_code": "NR_Mob_Ph4",
                 "codes": list(WI_CODES_EXT), "tdocs": 20, "crs": 4},
            ],
            "release_attestation": {
                "releases": [RELEASE, RELEASE_EXT],
                "evidence": {k: list(v) for k, v in RELEASE_ANCHORS.items()},
            },
            # 정직한 미검증 시드. 이 상태 자체는 위반이 아니어야 한다 — baseline 이 PASS 로
            # 나오는 것이 '공시를 벌하지 않는다' 는 규칙의 반증 가능한 확인이다.
            "catalog_seed": {
                "file": "ontology/config/feature_catalog.yaml",
                "wids": list(SEED_WIDS),
                "validated": False,
                "note": SEED_DISCLOSURE,
            },
        },
    }


SCOPE_REASON = "이 레이어 대상 표준({specs})에서 규범 본문 근거가 서지 않았다"


def state_surface(log: dict, aid: str) -> str:
    """규범 본문 근거 유무를 반영한 독자용 상태 표기를 반환한다.

    recovered라도 own_body_specs가 비어 있으면 no_own_body_state의 표기를 사용한다.
    필요한 상태 표기가 선언되어 있지 않으면 픽스처 구성을 중단한다."""
    entry = axis_of(log, aid)
    key = str(entry.get("verdict"))
    if key == planning_common.VERDICT_RECOVERED and not planning_common.own_body_specs(entry):
        key = str((planning_common.axis_title_correspondence() or {}).get("no_own_body_state") or "").strip()
    out = plan_doc.verdict_text(key)
    if not out:
        raise SystemExit(f"[fixture] 상태 {key!r} 의 독자 표기가 선언에 없다 — "
                         f"픽스처가 표기를 지어내지 않는다")
    return out


def build_scope(log: dict) -> str:
    """선언된 열 구성과 상태 표기로 합성 범위 문서를 만든다.

    상태별 이유 필드 검사에 필요한 표를 포함하며 열 이름과 빈 셀 표기는 선언에서 읽는다."""
    sc = plan_doc.scope_table()
    cols = [str(c) for c in sc.get("columns") or []]
    axis_col, state_col = str(sc.get("axis_column")), str(sc.get("state_column"))
    reason_col, blank = str(sc.get("reason_column")), str(sc.get("blank_cell"))
    free = plan_doc.verdict_text(str(sc.get("reason_optional_state") or ""))
    lines = [
        "# 00 feature scope — FIXTURE", "",
        f"WI 대응: {', '.join(WI_CODES_ALL)}",
        f"release 범위: {RELEASE} 기본 / {RELEASE_EXT} 확장",
        f"카탈로그 시드: {', '.join(SEED_WIDS)} ({SEED_DISCLOSURE})", "",
        "corpus 경계: 표준 축만 다루며 사내 SW 모듈 축은 이 산출물 밖이다.", "",
        "## 답할 수 있는 범위", "",
        "| " + " | ".join(cols) + " |",
        "|" + "|".join("---" for _ in cols) + "|",
    ]
    for aid in planning_common.axis_ids():
        state = state_surface(log, aid)
        cell = {axis_col: f"{planning_common.axis(aid).get('standard_concept')} `{aid}`",
                state_col: state,
                reason_col: blank if state == free else SCOPE_REASON.format(specs=', '.join(str(x) for x in planning_common.axis(aid).get('specs') or [])),
                "경계 비고": blank}
        lines.append("| " + " | ".join(cell.get(c, blank) for c in cols) + " |")
    return "\n".join(lines) + "\n"


ABSENCE_MARKER = str((planning_common.axis_title_correspondence() or {}).get("absence_marker") or "")


def build_plan(log: dict) -> str:
    """축별 상태·근거 인용·부재 설명과 요약 표를 포함한 합성 계획 문서를 만든다.

    실제 산출물과 같은 선언에서 제목·상태·표 구성을 읽어, 표나 소절 부재가 아닌
    해당 내용의 불일치에 대해 변이 검사가 실행되도록 한다."""
    # 축 밖 참조 한 줄 — 회수 근거가 없으므로 '미적재' 마커가 유일한 정당화다. 다른 축의
    # 마커가 ±PROXIMITY_LINES 안에 들어오면 그 마커에 업혀 변이가 무효가 되므로 머리에 둔다.
    lines = ["# 01 feature plan — FIXTURE", "",
             f"대상 spec: {FOREIGN_UNRECEIPTED} (corpus 미적재 — 회수 근거 없음, 참조 표기만)", ""]
    label = plan_doc.verdict_label()
    note = str(planning_common.zero_recovery_policy().get("note") or "")
    cross_note = str(planning_common.cross_axis_only_policy().get("note") or "")
    for aid in planning_common.axis_ids():
        ax = planning_common.axis(aid)
        specs = [str(s) for s in ax.get("specs") or []]
        verdict = VERDICT_PLAN[aid]
        lines.append(f"### {ax.get('standard_concept')} `{aid}`")
        lines.append(f"{label}: {state_surface(log, aid)}")
        if aid == "multi_rat_dc":
            lines.append(f"대상 spec: {specs[0]} (TS 본문 미적재 — CR 파티션 근거로만 판정)")
        elif aid == "security":
            lines.append(f"대상 spec: {specs[0]} (corpus 미적재 — out_of_corpus)")
        else:
            lines.append("대상 spec: " + ", ".join(f"TS {s}" for s in specs))
        if verdict == planning_common.VERDICT_ABSENT:
            idents = [r for r in axis_of(log, aid)["census"] if r.get("identity")]
            lines.append("전수 확인: " + planning_common.census_claims(idents))
        owed = planning_common.zero_recovery_specs(axis_of(log, aid))
        if owed:
            lines.append("> " + note.replace("{specs}", ", ".join(owed)))
        cross = planning_common.cross_axis_only_specs(axis_of(log, aid))
        if cross:
            lines.append("> " + cross_note.replace("{specs}", ", ".join(cross)))
        # 서술 자리 — 축 이름이 약속한 규정을 이 축이 실제로 댔는가를 재는 유일한 자리다.
        # 자리를 하나도 만들지 않으면 그 검사는 대상 0건으로 조용히 지나간다.
        if verdict == planning_common.VERDICT_RECOVERED:
            if aid == CLAIM_EMPTY_AXIS:
                lines.append(f"> {ABSENCE_MARKER} — 이 소절은 그 이름이 약속하는 규정을 대지 못한다.")
            else:
                lines.append(f"- **[{CLAIM_ACTOR}]** {CLAIM_TEXT} — `{claim_chunk(aid)}`")
        lines.append("")

    # 한눈에 보기 표 — 열 구성과 숫자 칸의 출처는 축 지도가 정한다. 이 표가 없으면 숫자 칸을
    # 회수 기록과 맞대는 검사가 "표를 찾지 못했다" 로만 FAIL로 판정되어, 이름이 약속한 양이 아닌 값이
    # 실린 자리는 확인되지 않는다.
    ot = plan_doc.overview_table()
    ocols = [str(c) for c in ot.get("columns") or []]
    paths = plan_doc.overview_count_paths()
    lines += ["## 한눈에 보기", "",
              "| " + " | ".join(ocols) + " |",
              "|" + "|".join("---" for _ in ocols) + "|"]
    for aid in planning_common.axis_ids():
        ax, entry = planning_common.axis(aid), axis_of(log, aid)
        row = []
        for c in ocols:
            if c == str(ot.get("axis_column")):
                row.append(f"{ax.get('standard_concept')} `{aid}`")
            elif c == str(ot.get("state_column")):
                row.append(state_surface(log, aid))
            elif c in paths and paths[c]:
                row.append(str(int(plan_doc.log_path_value(entry, paths[c]))))
            elif c in paths:
                # 출처 선언이 없는 칸 — 렌더 시점 계수라 지면이 제 값을 적는다.
                row.append(str(1 if VERDICT_PLAN[aid] == planning_common.VERDICT_RECOVERED
                               and aid != CLAIM_EMPTY_AXIS else 0))
            else:
                row.append(", ".join(str(s) for s in ax.get("specs") or []) or "-")
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    return "\n".join(lines) + "\n"


def build_ledger() -> str:
    lines = ["# 02 evidence ledger — FIXTURE", ""]
    for aid, verdict in VERDICT_PLAN.items():
        if verdict != "recovered":
            continue
        specs = [str(s) for s in (planning_common.axis(aid) or {}).get("specs") or []]
        cid = f"{specs[0]}-Rel-18-{aid}-001"
        if aid == "multi_rat_dc":
            lines.append(f"- {aid}: chunkId `{cid}` — TS 본문 미적재 축, CR 본문 span 인용")
        else:
            lines.append(f"- {aid}: chunkId `{cid}` — 본문 span 인용")
    return "\n".join(lines) + "\n"


def write_case(dst: Path, log: dict, scope: str, plan: str, ledger: str) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "retrieval_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    (dst / "00_feature_scope.md").write_text(scope, encoding="utf-8")
    (dst / "01_feature_plan.md").write_text(plan, encoding="utf-8")
    (dst / "02_evidence_ledger.md").write_text(ledger, encoding="utf-8")


FAIL_RE = re.compile(r"^\[FAIL\]\s+(blocking|advisory)\s+\S+?/(\S+)\s")


def run_gate(gate: str, case_dir: Path) -> tuple:
    script, token = GATES[gate]
    p = subprocess.run([sys.executable, str(script), "--case-dir", str(case_dir)],
                       capture_output=True, text=True)
    fails = set()
    for line in p.stdout.splitlines():
        m = FAIL_RE.match(line.strip())
        if m and m.group(1) == "blocking":
            fails.add(m.group(2))
    return p.returncode, fails, token in p.stdout, p.stdout


def axis_of(log: dict, aid: str) -> dict:
    return next(a for a in log["axes"] if a["axis_id"] == aid)


# --- 변이 정의: (이름, 무엇을 깼는가, 대상 게이트, 깨져야 할 검사, 변형 함수) -------------

def m_schema(log, docs):
    log["schema_version"] = 99


def m_axis_missing(log, docs):
    log["axes"] = [a for a in log["axes"] if a["axis_id"] != "rrc"]


def m_verdict_vocab(log, docs):
    axis_of(log, "mac")["verdict"] = "probably_there"


def m_absent_no_census(log, docs):
    axis_of(log, "idle_mobility")["census"] = []


def m_absent_matched(log, docs):
    # 식별 어휘 행이 세어졌는데 부재라고 한 경우. 이웃 어휘 행이 아니라 식별 어휘 행을
    # 흔들어야 결손 근거 형식의 규칙을 실제로 겨눈다.
    for r in axis_of(log, "core_network")["census"]:
        if r.get("identity"):
            r["matched"] = 4


def m_absent_identity_dropped(log, docs):
    # 식별 어휘 census 를 전부 걷어내고 이웃 어휘 행만 남긴다. 행 수는 0 이 아니므로
    # "census 가 있다" 는 조건은 충족되지만, 부재를 지지하는 갈래는 사라진 상태다.
    a = axis_of(log, "core_network")
    a["census"] = [r for r in a["census"] if not r.get("identity")]


def m_census_partition_dropped(log, docs):
    """그 spec 이 적재된 파티션 하나를 분모에서 뺀다 — 실제로 났던 결함의 모양이다.

    남은 파티션만 보면 "식별 어휘 census 전량 matched=0" 이 그대로 서고, 결손 주장의 형식
    검사(census 행이 있는가 · matched 가 0인가)도 전부 그대로 통과한다. 분모를 corpus 에
    되묻는 검사만 이 상태를 잡는다. 어느 파티션을 뺄지는 이름 순 마지막으로 고정한다 —
    "선언에 없는 kind" 로 고르면 선언이 고쳐지는 날 변이가 조용히 아무것도 안 하게 된다.
    """
    a = axis_of(log, "idle_mobility")
    spec = str((planning_common.axis("idle_mobility") or {}).get("specs", [""])[0])
    parts = [c for c, _k, _t in planning_common.spec_partitions(spec)]
    drop = parts[-1] if parts else CENSUS_COLLECTION
    a["census"] = [r for r in a["census"] if str(r.get("collection")) != drop]


def m_census_identity_unmarked(log, docs):
    for r in axis_of(log, "idle_mobility")["census"]:
        r.pop("identity", None)


def m_probe_spec_mismatch(log, docs):
    # 회수된 chunk 가 다른 spec 의 것 — spec 조건이 사라져 남의 모집단에서 회수된 상태.
    a = axis_of(log, "rrc")
    other = str((planning_common.axis("mac") or {}).get("specs", [""])[0])
    a["probes"][0]["hits"][0]["spec"] = other


def m_recovered_no_semantic(log, docs):
    for p in axis_of(log, "rrm")["probes"]:
        p["kind"] = "lexical"


def m_vocab_unexhausted(log, docs):
    a = axis_of(log, "idle_mobility")
    a["probes"] = [p for p in a["probes"] if p["lexical_class"] != "anchor_identifier"]


def m_drop_no_reason(log, docs):
    for p in axis_of(log, "stage2_overall")["probes"]:
        for h in p["hits"]:
            if h["disposition"] == "dropped":
                h.pop("reason", None)


def m_zero_recovery_undisclosed(log, docs):
    """근거 0건 밝힘 줄을 본문에서 지운다.

    로그는 그대로다 — 근거를 대지 않은 대상 spec 이 그대로 있는데 본문만 그 사실을 접는다.
    소절 헤딩의 spec 나열과 "근거 있음" 이 남으므로, 독자에게는 나열된 spec 전부가 근거를
    댄 것으로 읽힌다. 이 상태가 잡히지 않으면 밝힘 규약은 렌더러의 습관일 뿐 규칙이 아니다.
    """
    marker = str(planning_common.zero_recovery_policy().get("marker") or "")
    docs["plan"] = "\n".join(ln for ln in docs["plan"].splitlines()
                             if not (marker and marker in ln)) + "\n"


def m_cross_axis_only_undisclosed(log, docs):
    """범-축에서만 근거가 선 사실을 밝힌 줄을 본문에서 지운다.

    로그는 그대로다 — 그 spec 의 used hit 은 여전히 CR/TDoc/TR 쪽 컬렉션 한 곳에서만
    왔는데 본문만 그 사실을 접는다. 소절의 판정은 "근거 있음" 이고 spec 나열도 그대로라,
    독자에게는 규범 본문이 그렇게 적혀 있다는 확인이 있는 것으로 읽힌다. 이 상태가 잡히지
    않으면 "논의·요청됐다" 와 "본문에 있다" 는 한 칸에 뭉갠 채로 배달된다.
    """
    marker = str(planning_common.cross_axis_only_policy().get("marker") or "")
    docs["plan"] = "\n".join(ln for ln in docs["plan"].splitlines()
                             if not (marker and marker in ln)) + "\n"


def m_census_claim_partial(log, docs):
    """결손 근거 묶음 하나를 본문에서 지운다.

    기록은 그대로다 — (spec, 컬렉션) 넷을 전수로 훑고도 본문에는 셋만 실린다. 남은 줄이
    전수인 것처럼 읽히므로, 접힌 하나가 마침 일치를 냈어도 독자는 알 길이 없다. 잘라 싣는
    것이 잡히지 않으면 "전수 대조" 는 표기일 뿐 근거가 아니다.
    """
    a = axis_of(log, "core_network")
    idents = [r for r in a["census"] if r.get("identity")]
    fmt = planning_common.census_claim_format()
    drop = fmt.format(**planning_common.census_groups(idents)[-1])
    docs["plan"] = docs["plan"].replace("; " + drop, "").replace(drop, "")


def m_reason_machine_echoed(log, docs):
    """기계 판정 사유를 본문에 그대로 옮긴다.

    독자 지면의 문장은 기록의 구조 필드로부터 독자 어휘로 다시 지어야 한다. 기계 문자열을
    실어도 통과한다면 독자 어휘 계약은 렌더러의 습관일 뿐이고, 생산 장치의 말이 데이터
    경로를 타고 지면으로 새는 자리가 열린 채로 남는다.
    """
    docs["plan"] += "\n판정 사유: " + str(axis_of(log, "core_network")["verdict_reason"]) + "\n"


def m_absent_out_of_corpus(log, docs):
    axis_of(log, "security")["verdict"] = "absent"


def m_ooc_receipt(log, docs):
    a = axis_of(log, "security")
    a["probes"] = [semantic_probe("security", "abbreviation", [
        {"chunkId": "33.501-Rel-18-6.1-001", "score": 0.66, "disposition": "used"}])]


def _unmark(plan: str, spec: str) -> str:
    """본문 인용줄에서 '미적재' 마커만 지운다 — spec 번호는 그대로 남긴다."""
    out = []
    for line in plan.splitlines():
        if line.startswith("대상 spec: ") and spec in line and "미적재" in line:
            line = f"대상 spec: {spec} 에 규정된다"
        out.append(line)
    return "\n".join(out) + "\n"


def m_foreign_spec_unmarked(log, docs):
    # 회수 기록이 없는 미적재 spec — 마커가 유일한 근거이므로 지우면 잡혀야 한다.
    docs["plan"] = _unmark(docs["plan"], FOREIGN_UNRECEIPTED)


def control_receipted_foreign_unmarked(log, docs):
    """대조군: 회수 기록이 있는 미적재 spec 의 마커를 지운다.

    게이트 계약은 '근거 출처 없이 앉은' 미적재 spec 만 본다. 회수 기록이 있는 spec 은
    면제가 마커 검사보다 먼저 걸리므로 현재 계약에서는 잡히지 않는 것이 정상이다.
    본문 표기 강제 여부는 계약 변경(사용자 결정 영역)이라 여기서는 관측만 출력한다.
    """
    docs["plan"] = _unmark(docs["plan"], FOREIGN_RECEIPTED)


def _corpus_loaded_recovered_axis() -> str:
    """SoT 가 적재된 spec 을 물린 recovered 축 하나 — out_of_corpus 위조 변이의 대상."""
    for aid, verdict in VERDICT_PLAN.items():
        if verdict != "recovered":
            continue
        specs = [str(x) for x in (planning_common.axis(aid) or {}).get("specs") or []]
        if specs and all(_boundary.spec_registry.is_in_corpus(x) for x in specs):
            return aid
    return ""


def m_ooc_unjustified(log, docs):
    # 적재된 spec 을 물린 축을 out_of_corpus 로 — 라벨은 미적재인데 근거는 적재다.
    aid = _corpus_loaded_recovered_axis()
    if aid:
        axis_of(log, aid)["verdict"] = "out_of_corpus"


def m_foreign_axis(log, docs):
    # 축 지도에 없는 축(사내 SW 모듈 등)을 corpus 축처럼 recovered 로 세운다.
    log["axes"].append({"axis_id": "vendor_modem_sw", "verdict": "recovered",
                        "specs": [], "probes": [], "census": []})


def m_web_unmarked(log, docs):
    # 형식은 갖췄으나 본문 어디에도 쓰이지 않은 웹 보강 — 어디에 실렸는지 되짚을 수 없다.
    log["web_reinforcement"] = [{
        "gap": "본문에 등장하지 않는 공백 문구",
        "url": "https://www.3gpp.org/ftp/not-cited-in-body",
        "verbatim": "외부 문서에서 인용한 문장",
        "retrieved_by": "web_search"}]


def m_scope_doc_empty(log, docs):
    docs["scope"] = ""


def m_wi_binding_absent(log, docs):
    log.pop("wi_binding", None)


def m_wi_codes_empty(log, docs):
    log["wi_binding"]["codes"] = []
    for b in log["wi_binding"].get("release_bindings") or []:
        b["codes"] = []


def m_web_form(log, docs):
    log["web_reinforcement"] = [{"gap": "corpus 밖 보강", "url": "ftp-3gpp-org", "verbatim": "",
                                 "retrieved_by": ""}]


def m_wi_counts_zero(log, docs):
    for e in log["wi_binding"]["evidence"]:
        e["tdoc_count"] = 0
        e["cr_count"] = 0


def m_wi_unbound_silent(log, docs):
    log["wi_binding"]["bound"] = False   # codes 는 그대로 → 유사 WI 부착 + 공시 누락


def m_wi_release(log, docs):
    # 선언 집합(1차 + release별 WI 대응) 어디에도 없고 scope 본문에도 없는 판본으로 1차 WI 대응을 바꾼다
    log["wi_binding"]["release"] = "Rel-20"


def m_wi_seed_cited_undisclosed(log, docs):
    # 미검증 시드 WID 를 자격 표기 없이 스코프 문서에 인용 = 후보가 근거로 승격되는 경로
    docs["scope"] = docs["scope"].replace(f" ({SEED_DISCLOSURE})", " (WI 대응 근거)")


def m_wi_seed_block_deleted(log, docs):
    # 시드 블록 삭제로 검사 회피 — SoT 카탈로그와 대조해 잡혀야 한다
    log["wi_binding"].pop("catalog_seed", None)


def m_wi_seed_wid_dropped(log, docs):
    log["wi_binding"]["catalog_seed"]["wids"] = list(SEED_WIDS[:-1])


def m_wi_seed_only_binding(log, docs):
    # 독립 실측 evidence 없이 미검증 시드만 근거로 사용한 WI 대응
    log["wi_binding"]["evidence"] = []


def m_wi_code_not_in_scope(log, docs):
    docs["scope"] = docs["scope"].replace(", ".join(WI_CODES_ALL), "(코드 생략)")


def m_wi_span_ungrounded(log, docs):
    # 확장 층은 그대로 두고 그 층을 연 근거 어휘에서 판본 접미사만 뗀다 —
    # '다음 release 니까' 같은 외생 기준으로 층이 열리는 경로가 이 모양이다.
    log["wi_binding"]["release_attestation"]["evidence"][RELEASE_EXT] = \
        [a.rsplit("-r", 1)[0] for a in RELEASE_ANCHORS[RELEASE_EXT]]


def m_wi_span_codes_orphan(log, docs):
    # 층은 선언하되 그 층이 회수한 코드를 wi_binding.codes 에서 뺀다 = 확장분이 선언만 되고
    # 산출물에서는 여전히 보이지 않는 상태(ROOT-C 의 원래 증상)
    log["wi_binding"]["codes"] = list(WI_CODES)


def m_wi_span_zero_tdocs(log, docs):
    log["wi_binding"]["release_bindings"][-1]["tdocs"] = 0


def m_claim_foreign_spec(log, docs):
    """소절의 서술 인용을 다른 축 spec 의 chunkId 로 갈아 끼운다.

    소절 제목·대상 spec 나열·판정은 그대로다. 바뀐 것은 그 서술이 실제로 무엇을 대고 있는가
    하나뿐인데, 독자에게는 나열된 그 레이어의 규정으로 읽힌다. 결손을 결손으로 적는 대신 남의
    근거로 칸을 채운 자리이며, 실제 산출물에서 네 소절이 이 모양으로 나왔다. 로그를 건드리지
    않는 이유는, 이 검사가 합성 입력이 아니라 산출물의 인용 자리를 재야 하기 때문이다.
    """
    docs["plan"] = docs["plan"].replace(f"`{claim_chunk(CLAIM_AXIS)}`",
                                        f"`{claim_chunk(CLAIM_EMPTY_AXIS)}`")


def m_absence_unstated(log, docs):
    """서술이 한 줄도 서지 않은 소절에서 결손 판정 줄만 지운다.

    소절은 여전히 비어 있고 제목과 '근거 있음' 판정은 남는다. 독자는 빈 소절을 "아직 안
    적혔다" 로 읽지, "이 레이어 spec 을 댄 항목이 한 건도 없다" 는 판정으로 읽지 않는다.
    결손이 판정으로 적히지 않으면 비운 소절은 검사에게도 '대상 0건' 이라 통과로 세어진다.
    """
    docs["plan"] = "\n".join(ln for ln in docs["plan"].splitlines()
                             if not (ABSENCE_MARKER and ABSENCE_MARKER in ln)) + "\n"


def _table_col_edit(text: str, cols: list, col: str, fn) -> str:
    """선언한 열 구성을 가진 표를 찾아 한 칸만 바꾼다.

    변이가 열 위치를 상수로 들면 열이 하나 늘어난 회전에 엉뚱한 칸을 건드리고, 겨냥한 행이
    아니라 다른 행이 FAIL로 판정된다. 표를 찾는 기준도 바꾸는 칸도 선언에서 읽는다.
    """
    lines, out, i = text.splitlines(), [], 0
    idx = cols.index(col)
    while i < len(lines):
        head = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        if head == cols and i + 1 < len(lines) and set(lines[i + 1].strip()) <= set("|- :"):
            out += [lines[i], lines[i + 1]]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                cells[idx] = fn(cells[idx])
                out.append("| " + " | ".join(cells) + " |")
                i += 1
            continue
        out.append(lines[i])
        i += 1
    return "\n".join(out) + "\n"


OVERVIEW_CAP = "16"


def m_overview_count_capped(log, docs):
    """한눈에 보기 표의 근거 건수 칸을 표시 상한으로 갈아 끼운다.

    열 이름은 그 레이어에서 찾은 근거 전부를 말하는데 실린 값은 본문 표시 상한이다. 수는
    실재하고 표는 단정하며 어느 문장도 거짓이 아니지만, 상한에 걸린 레이어가 전부 같은 수로
    서서 어느 레이어가 두껍고 어느 레이어가 얇은지 독자가 가릴 수 없다. 실측에서 열한
    레이어가 이 모양으로 같은 수를 이고 있었다.
    """
    ot = plan_doc.overview_table()
    cols = [str(c) for c in ot.get("columns") or []]
    col = next(c for c, path in plan_doc.overview_count_paths().items() if path)
    docs["plan"] = _table_col_edit(docs["plan"], cols, col, lambda _: OVERVIEW_CAP)


def m_state_overclaim(log, docs):
    """규범 본문 근거가 없는 레이어의 상태 표기를 기본값(근거 있음)으로 되돌린다.

    회수 판정은 그대로다 — 바뀐 것은 독자가 읽는 한 줄뿐이고, 그 줄이 말하는 것은 회수
    여부가 아니라 "이 레이어 이름이 약속하는 규정을 댔는가" 다. 실측에서 두 레이어가 머리에
    근거 있음으로 서고 바로 다음 줄이 대상 spec 을 인용한 항목이 없다고 적었다.
    """
    weak = plan_doc.verdict_text(
        str((planning_common.axis_title_correspondence() or {}).get("no_own_body_state") or "").strip())
    strong = plan_doc.verdict_text(planning_common.VERDICT_RECOVERED)
    docs["plan"] = docs["plan"].replace(weak, strong)


def m_scope_reason_blank(log, docs):
    """기본값이 아닌 상태로 선 행의 이유 칸만 비운다.

    상태 칸은 그대로 정확하다. 비는 것은 그렇게 본 까닭 하나이고, 그러면 판정만 서고 독자는
    그 판정을 확인할 자리가 없다. 상태 표기를 늘렸을 때 실제로 이 모양이 났다 — 상태만 갈아
    끼우고 이유 칸을 그대로 둔 자리다.
    """
    sc = plan_doc.scope_table()
    cols = [str(c) for c in sc.get("columns") or []]
    blank = str(sc.get("blank_cell"))
    docs["scope"] = _table_col_edit(docs["scope"], cols, str(sc.get("reason_column")),
                                    lambda _: blank)


MUTATIONS = [
    ("표시 상한을 근거 건수로", "한눈에 보기 표의 근거 건수 칸을 전부 표시 상한 값으로",
     "coverage", "overview.count_column_matches_log", m_overview_count_capped),
    ("규범 본문 없는데 근거 있음", "규범 본문 근거 0건 레이어의 상태 표기를 기본값으로 되돌림",
     "coverage", "axis.state_matches_evidence", m_state_overclaim),
    ("판정만 서고 까닭 없음", "기본값이 아닌 상태로 선 행의 이유 칸을 빈 칸 표기로",
     "coverage", "scope.state_reason_paired", m_scope_reason_blank),
    ("남의 spec 으로 소절 세움", "회수 축 소절의 서술 인용을 다른 축 spec chunkId 로",
     "coverage", "axis.declared_spec_cited", m_claim_foreign_spec),
    ("결손을 판정으로 안 적음", "서술이 서지 않은 소절에서 결손 판정 줄 제거",
     "coverage", "axis.absence_stated", m_absence_unstated),
    ("schema_version 위조", "retrieval_log.schema_version 을 99 로",
     "coverage", "artifact.retrieval_log", m_schema),
    ("SoT 축 누락", "axes 에서 rrc 축 항목 삭제",
     "coverage", "axis.universe", m_axis_missing),
    ("허용 밖 verdict", "mac 축 verdict 를 어휘 밖 값으로",
     "coverage", "axis.verdict_vocabulary", m_verdict_vocab),
    ("census 없는 absent", "idle_mobility(absent) 의 census 행 전부 삭제",
     "coverage", "axis.evidence_form", m_absent_no_census),
    ("matched>0 인 absent", "core_network(absent) census 의 matched 를 4 로",
     "coverage", "axis.evidence_form", m_absent_matched),
    ("이웃 어휘만 남은 absent", "core_network(absent) 의 식별 어휘 census 행 전부 삭제",
     "coverage", "axis.evidence_form", m_absent_identity_dropped),
    ("census 갈래 미표기", "idle_mobility census 행에서 identity 표시 제거",
     "coverage", "axis.evidence_form", m_census_identity_unmarked),
    ("분모에서 적재 파티션 누락", "idle_mobility census 에서 그 spec 이 적재된 파티션 한 개 제거",
     "boundary", "census.partitions_exhausted", m_census_partition_dropped),
    ("남의 spec 으로 회수", "rrc 프로브의 used hit 이 밝힌 spec 을 다른 축 spec 으로",
     "coverage", "probe.spec_discrimination", m_probe_spec_mismatch),
    ("lexical-only recovered", "rrm(recovered) 의 probe kind 를 semantic→lexical 로",
     "coverage", "axis.semantic_evidence", m_recovered_no_semantic),
    ("어휘 3갈래 미소진 absent", "idle_mobility 의 anchor_identifier 프로브 삭제",
     "coverage", "axis.vocabulary_exhaustion", m_vocab_unexhausted),
    ("무기록 드롭", "stage2_overall 의 dropped hit 에서 reason 제거",
     "coverage", "axis.hit_disposition", m_drop_no_reason),
    ("근거 0건 미공시", "본문에서 근거 0건 대상 spec 밝힘 줄 제거(로그는 그대로)",
     "coverage", "axis.zero_recovery_disclosed", m_zero_recovery_undisclosed),
    ("범-축 전용 근거 미공시", "본문에서 범-축에서만 근거가 선 spec 밝힘 줄 제거(로그는 그대로)",
     "coverage", "axis.cross_axis_only_disclosed", m_cross_axis_only_undisclosed),
    ("결손 근거 일부만 게재", "core_network(absent) 의 (spec, 컬렉션) 근거 한 묶음을 본문에서 제거",
     "coverage", "census.body_claim_form", m_census_claim_partial),
    ("기계 판정 사유 전재", "core_network 의 verdict_reason 을 본문에 그대로 전재",
     "coverage", "axis.reason_machine_echo", m_reason_machine_echoed),
    ("미적재를 부재로 위조", "security(33.501 미적재) verdict 를 absent 로",
     "boundary", "boundary.absent_requires_in_corpus", m_absent_out_of_corpus),
    ("out_of_corpus 에 조회 기록", "security 축에 used chunkId 부착",
     "boundary", "boundary.out_of_corpus_no_receipt", m_ooc_receipt),
    ("미적재 spec 무표기 인용", f"본문 {FOREIGN_UNRECEIPTED} 인용줄에서 '미적재' 마커 제거",
     "boundary", "boundary.foreign_spec_marked", m_foreign_spec_unmarked),
    ("웹 보강 형식 위반", "web_reinforcement 에 url 형식 위반 + verbatim 공란",
     "boundary", "boundary.web_reinforcement_form", m_web_form),
    ("실측 0건 연결", "wi_binding.evidence 의 tdoc/cr 건수를 전부 0 으로",
     "wi", "wi.evidence_counts", m_wi_counts_zero),
    ("미연결 무공시", "bound=false 로 두고 scope 문서에 공시 없음",
     "wi", "wi.unbound_disclosure", m_wi_unbound_silent),
    ("release 불일치", "wi_binding.release 를 scope 본문에 없는 Rel-20 로",
     "wi", "wi.release_scope", m_wi_release),
    ("무자격 시드 인용", "미검증 시드 WID 를 스코프 문서에 자격 표기 없이 인용",
     "wi", "wi.catalog_seed_validated", m_wi_seed_cited_undisclosed),
    ("시드 블록 삭제", "catalog_seed 블록을 통째로 제거해 검사 회피",
     "wi", "wi.catalog_seed_validated", m_wi_seed_block_deleted),
    ("SoT 시드 WID 누락", "catalog_seed.wids 에서 SoT 카탈로그 시드 1건 누락",
     "wi", "wi.catalog_seed_validated", m_wi_seed_wid_dropped),
    ("시드에 얹힌 연결", "독립 실측 evidence 를 비우고 미검증 시드만으로 연결",
     "wi", "wi.catalog_seed_validated", m_wi_seed_only_binding),
    ("scope 문서에 없는 코드", "scope 문서에서 WI 코드 문자열 제거",
     "wi", "wi.codes_in_scope_doc", m_wi_code_not_in_scope),
    ("층 근거 위조", f"{RELEASE_EXT} 층 attestation 앵커에서 판본 접미사 제거",
     "wi", "wi.release_bindings_grounded", m_wi_span_ungrounded),
    ("층 코드 미합류", f"{RELEASE_EXT} 층이 회수한 WI 코드를 wi_binding.codes 에서 제거",
     "wi", "wi.release_bindings_grounded", m_wi_span_codes_orphan),
    ("층 실측 0건", f"{RELEASE_EXT} 층의 tdocs 를 0 으로",
     "wi", "wi.release_bindings_grounded", m_wi_span_zero_tdocs),
    ("적재 spec 을 미적재로", "적재된 spec 을 문 recovered 축을 out_of_corpus 로",
     "boundary", "boundary.out_of_corpus_justified", m_ooc_unjustified),
    ("SoT 밖 축을 corpus 축처럼", "축 지도에 없는 축을 verdict=recovered 로 추가",
     "boundary", "boundary.foreign_axis_declared", m_foreign_axis),
    ("본문에 없는 웹 보강", "형식은 갖췄으나 url·gap 이 본문 어디에도 없는 보강 1건",
     "boundary", "boundary.web_marked_in_body", m_web_unmarked),
    ("스코프 문서 공란", "00_feature_scope.md 를 공란으로 — 공시 지면 소멸",
     "wi", "artifact.scope_doc", m_scope_doc_empty),
    ("연결 선언 부재", "wi_binding 블록을 통째로 제거",
     "wi", "wi.binding_declared", m_wi_binding_absent),
    ("연결 주장에 코드 공란", "bound=true 인데 codes 를 비움",
     "wi", "wi.codes_present", m_wi_codes_empty),
]


def check_axis_map_declaration_intake() -> list[str]:
    """교환 수단의 선언 건수 보존과 신원 필드 중복 거절을 확인한다.

    실제 소비자의 반환 목록을 선언과 대조하고, 선언 사본에 중복 행을 추가해
    validate_axis_map이 거절하는지 검사한다."""
    import synthesize
    bad = []

    declared = planning_common.load_axis_map().get("exchange_means") or []
    carried = synthesize.exchange_means()
    n = sum(len(v) for v in carried.values())
    if n != len(declared):
        bad.append(f"교환 수단 선언 {len(declared)}건 중 {n}건만 소비자에 실렸다 — "
                   f"축을 키로 잡아 덮어쓴 것으로 보인다")
    for axis_id, rows in carried.items():
        ids = [r["id"] for r in rows]
        if len(set(ids)) != len(ids):
            bad.append(f"축 {axis_id} 의 수단 목록에 같은 id 가 두 번 실렸다: {ids}")

    for block_name, (rows_key, key) in planning_common._IDENTITY_KEYS.items():
        doc = copy.deepcopy(planning_common.load_axis_map())
        node = doc.get(block_name)
        rows = (node.get(rows_key) if rows_key and isinstance(node, dict) else node) or []
        where = f"{block_name}{'.' + rows_key if rows_key else ''}"
        if not isinstance(rows, list) or len(rows) < 1:
            bad.append(f"{where} 선언 0건 — 중복 변이가 성립하지 않는다(무효 확인)")
            continue
        rows.append(copy.deepcopy(rows[0]))
        try:
            planning_common.validate_axis_map(doc)
        except ValueError:
            continue
        bad.append(f"{where}.{key} 를 중복시켰는데 검증이 통과했다 — 중복 검출이 반증 불가")
    return bad


def check_contract_declaration_probe() -> list:
    """collection_contracts의 spec_field 누락이 FAIL로 판정되는지 확인한다.

    이 선언은 케이스 파일 밖에 있으므로 로드된 한 항목을 임시 변경하고 실제 판정
    함수를 호출한다. finally에서 해당 항목을 복원하고 선언 캐시를 비운다."""
    import check_feature_layer_coverage as cov
    bad = []
    contracts = planning_common.load_axis_map()["collection_contracts"]

    def verdict_of(rows):
        for name, _sev, v, _msg in rows:
            if name == "contract.spec_field_declared":
                return v
        return None

    targets = [k for k, v in contracts.items() if isinstance(v, dict) and "spec_field" in v]
    if not targets:
        return ["`spec_field` 를 가진 kind 0건 — 삭제 변이가 성립하지 않는다(무효 확인)"]
    if verdict_of(cov._spec_discrimination([])) != "PASS":
        return ["baseline 에서 contract.spec_field_declared 가 PASS 가 아니다 — 변이 확인 무효"]

    kind = sorted(targets)[0]
    saved = dict(contracts[kind])
    try:
        del contracts[kind]["spec_field"]
        got = verdict_of(cov._spec_discrimination([]))
        if got != "FAIL":
            bad.append(f"kind={kind} 의 `spec_field` 선언을 지웠는데 판정이 {got} — "
                       f"계약 결손이 반증 불가")
    finally:
        contracts[kind].clear()
        contracts[kind].update(saved)
        planning_common.load_axis_map.cache_clear()
    return bad


def check_declared_marker_probe() -> list:
    """선언한 corpus 밖 표기를 게이트가 인식하지 못하면 FAIL인지 확인한다.

    임시 선언 사본만 변경하고 실제 선언 파일은 보존한다. finally에서 선언 경로를
    복원하고 캐시와 임시 디렉터리를 정리한다."""
    import yaml
    import check_feature_corpus_boundary as bnd
    bad = []
    base = bnd.declared_marker_row()
    if base[2] != "PASS":
        return [f"baseline 에서 {base[0]} 가 {base[2]} — 변이 확인 무효"]

    probe = "ZZ-PROBE-SURFACE"
    if bnd.NON_CORPUS_RE.search(probe):
        return [f"프로브 문자열 {probe!r} 을 게이트 인식 어휘가 이미 알아본다 — 변이가 무효다"]

    decl = yaml.safe_load(planning_common.AXIS_MAP_PATH.read_text(encoding="utf-8")) or {}
    hit = []

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == bnd.OUT_OF_CORPUS_KEY and isinstance(v, str) and v.strip():
                    hit.append(node)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(decl.get("audience_vocabulary") or {})
    if not hit:
        return [f"선언에 `{bnd.OUT_OF_CORPUS_KEY}` 표기가 0건 — 변이가 성립하지 않는다(무효 확인)"]
    hit[0][bnd.OUT_OF_CORPUS_KEY] = probe

    tmp = Path(tempfile.mkdtemp(prefix="declared-marker-"))
    saved = planning_common.AXIS_MAP_PATH
    try:
        fake = tmp / planning_common.AXIS_MAP_PATH.name
        fake.write_text(yaml.safe_dump(decl, allow_unicode=True, sort_keys=False),
                        encoding="utf-8")
        planning_common.AXIS_MAP_PATH = fake
        got = bnd.declared_marker_row()
        if got[2] != "FAIL":
            bad.append(f"인식 어휘 밖 표기를 선언에 심었는데 판정이 {got[2]} — "
                       f"{got[0]} 는 반증되지 않는다")
    finally:
        planning_common.AXIS_MAP_PATH = saved
        planning_common.load_axis_map.cache_clear()
        shutil.rmtree(tmp, ignore_errors=True)
    return bad


def check_harvest_repair_probe() -> list:
    """단계 기록의 값 정규화 여부를 실제 WI 게이트로 검사한다.

    repair_value가 변경하는 값과 유지하는 값을 선택해 임시 단계 기록에 쓴다.
    변경이 필요한 값은 FAIL, 이미 정규화된 값은 PASS여야 하며 로그 경로는 복원한다."""
    import check_feature_wi_binding as wi
    bad = []
    try:
        seats = plan_doc.repair_seats()
    except KeyError as e:
        return [f"되돌리기 선언을 읽지 못했다: {e} — 변이가 성립하지 않는다(무효 확인)"]
    if not seats:
        return ["되돌릴 자리가 선언되지 않았다 — 변이가 성립하지 않는다(무효 확인)"]
    seat = sorted(seats)[0]

    # 도메인 값이 아니라 꼴만 다른 일반 토큰을 넣어 보고, 선언이 손대지 않는 것과 손대는
    # 것을 각각 고른다. 어느 쪽이 정상인지 이 파일이 정하지 않는다.
    stem = "12345"
    cands = [stem, stem + ".0", stem + ".00", "0" + stem, stem + " ", "ZZPROBE"]
    good = next((c for c in cands if str(plan_doc.repair_value(seat, c)) == c), None)
    broken = next((c for c in cands if str(plan_doc.repair_value(seat, c)) != c), None)
    if good is None or broken is None:
        return [f"자리 {seat!r} 에 대해 되돌리기가 손대는 값/손대지 않는 값을 "
                f"둘 다 만들지 못했다 — 변이가 무효다"]

    saved = planning_common.log_dir_ro
    tmp = Path(tempfile.mkdtemp(prefix="harvest-repair-"))
    try:
        planning_common.log_dir_ro = lambda case_id, _t=tmp: _t
        for value, want in ((good, "PASS"), (broken, "FAIL")):
            (tmp / "step9_probe.json").write_text(
                json.dumps({"rows": [{seat: value}]}, ensure_ascii=False), encoding="utf-8")
            got = wi.harvested_repair_row(tmp)
            if got[2] != want:
                bad.append(f"자리 {seat} 에 {value!r} 을 심었을 때 판정이 {got[2]} "
                           f"(기대 {want}) — {got[0]} 는 {'반증되지 않는다' if want == 'FAIL' else '정상 입력을 통과시키지 못한다'}")
    finally:
        planning_common.log_dir_ro = saved
        shutil.rmtree(tmp, ignore_errors=True)
    return bad


GUARD_ROW_RE = re.compile(r"^\[FAIL\] blocking\s+\S+/case\.nothing_adjudicated", re.M)


def nothing_adjudicated_probe(base_dir: Path) -> list:
    """전제만 PASS이고 실질 검사 전부가 SKIP인 케이스를 진입점이 거절하는지 확인한다.

    check_case를 실행 중에만 대체하고 실제 main의 종료코드와 가드 행을 대조한다.
    같은 케이스의 원래 check_case가 exit 0인 것도 확인하며 함수와 sys.argv는 복원한다."""
    bad = []
    for key, (path, _token) in GATES.items():
        mod = importlib.import_module(path.stem)
        pre = getattr(mod, "PRECONDITION_FAMILY")
        saved = mod.check_case

        def run(fn) -> tuple:
            argv = sys.argv
            mod.check_case = fn
            sys.argv = [path.name, "--case-dir", str(base_dir)]
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    rc = mod.main()
            finally:
                mod.check_case, sys.argv = saved, argv
            out = buf.getvalue()
            return rc, bool(GUARD_ROW_RE.search(out)), out

        ctl_rc, ctl_row, ctl_out = run(saved)
        mut_rc, mut_row, mut_out = run(lambda *a, **k: [
            (f"{pre}.probe", "blocking", "PASS", "산출물이 열린다는 사실"),
            ("probe.skipped", "blocking", "SKIP", "대상 부재"),
        ])
        ok = (ctl_rc == 0 and not ctl_row) and (mut_rc == 1 and mut_row)
        if not ok:
            bad.append(key)
            print(ctl_out if (ctl_rc or ctl_row) else mut_out)
        print(f"  [{'확인' if ok else '미확인'}] {key}: 통제군 exit={ctl_rc} 가드행={ctl_row} · "
              f"전부 SKIP exit={mut_rc} 가드행={mut_row}")
    return bad


def _run_cases() -> int:
    # 픽스처 자기 점검 — 시드 변이 4종은 SoT 카탈로그가 이 feature 에 시드를 2건 이상
    # 달고 있어야 성립한다. 0건이면 '삭제/누락' 변이가 아무것도 깨지 않으므로 무효다.
    if FOREIGN_UNRECEIPTED in _boundary._log_receipts(build_log())[1]:
        print(f"픽스처 무결성: {FOREIGN_UNRECEIPTED} 이 이 케이스의 조회 기록 집합에 있다 — "
              f"마커 제거 변이가 면제로 빠져 무효다. 다른 spec 을 골라야 한다.")
        return 1
    if _boundary.spec_registry.is_in_corpus(FOREIGN_UNRECEIPTED):
        print(f"픽스처 무결성: {FOREIGN_UNRECEIPTED} 이 적재 spec 이다 — 미적재 변이가 성립하지 않는다.")
        return 1

    intake = check_axis_map_declaration_intake()
    if intake:
        for msg in intake:
            print(f"축 지도 선언 적재: {msg}")
        return 1
    print("축 지도 선언 적재: 선언 전량이 소비자에 실림 + 신원 필드 중복 검출 반증 확인")

    contract_probe = check_contract_declaration_probe()
    if contract_probe:
        for msg in contract_probe:
            print(f"계약 선언 반증: {msg}")
        return 1
    print("계약 선언 반증: `spec_field` 선언을 지우면 contract.spec_field_declared 가 FAIL 로 뒤집힘")

    marker_probe = check_declared_marker_probe()
    if marker_probe:
        for msg in marker_probe:
            print(f"선언 표기 인식 반증: {msg}")
        return 1
    print("선언 표기 인식 반증: 인식 어휘 밖 표기를 선언에 넣으면 "
          "boundary.declared_marker_recognized 가 FAIL 로 뒤집힘")

    repair_probe = check_harvest_repair_probe()
    if repair_probe:
        for msg in repair_probe:
            print(f"되돌리기 반증: {msg}")
        return 1
    print("되돌리기 반증: 되돌려지지 않은 값을 단계 기록에 심으면 "
          "cr.harvested_value_repaired 가 FAIL 로 뒤집히고, 통과한 값에서는 PASS")

    if len(SEED_WIDS) < 2:
        print(f"SoT 카탈로그 시드가 {len(SEED_WIDS)}건({SEED_WIDS}) — "
              f"시드 변이가 성립하지 않는다. 픽스처 feature 를 바꿔야 한다.")
        return 1

    # 자격 표기 문장이 실제로 자격 표기로 읽히는지 — 문장에 선언 마커가 없으면 baseline 이
    # 이미 FAIL 이라 '자격 표기 없는 인용' 변이가 아무것도 반증하지 못한다.
    _markers = wi_gate.seed_disclosure_markers()
    if not SEED_DISCLOSURE or not any(m in SEED_DISCLOSURE for m in _markers):
        print(f"SoT 자격 표기 문장 {SEED_DISCLOSURE!r} 에 선언 마커 {_markers} 가 없다 — "
              f"시드 인용 변이가 성립하지 않는다.")
        return 1

    base_log = build_log()
    base_docs = {"scope": build_scope(base_log), "plan": build_plan(base_log),
                 "ledger": build_ledger()}
    base_dir = WORK / "baseline"
    write_case(base_dir, base_log, base_docs["scope"], base_docs["plan"], base_docs["ledger"])

    print("=== baseline (전 규칙 충족 케이스) ===")
    base_fails = {}
    ok = True
    for gate in GATES:
        rc, fails, tok, out = run_gate(gate, base_dir)
        base_fails[gate] = fails
        status = "OK" if (rc == 0 and not fails) else "BROKEN"
        if status == "BROKEN":
            ok = False
            print(out)
        print(f"  [{status}] {gate}: exit={rc} blocking-FAIL={sorted(fails) or '없음'}")
    if not ok:
        print("\n베이스라인이 통과하지 못했다. 변이 확인은 무효 — 픽스처부터 고쳐야 한다.")
        return 1

    print("\n=== 변이별 반증력 ===")
    results = []
    for name, what, gate, expect_check, fn in MUTATIONS:
        d = WORK / re.sub(r"\W+", "_", name)
        log, docs = copy.deepcopy(base_log), dict(base_docs)
        fn(log, docs)
        # 변이가 실제로 먹었는지 자기 점검 — 무변화면 그 확인은 반증력 증거가 아니다.
        changed = (json.dumps(log, sort_keys=True, ensure_ascii=False)
                   != json.dumps(base_log, sort_keys=True, ensure_ascii=False)) or docs != base_docs
        write_case(d, log, docs["scope"], docs["plan"], docs["ledger"])
        rc, fails, tok, out = run_gate(gate, d)
        caught = expect_check in fails
        verdict = ("PASS" if (changed and rc == 1 and tok and caught)
                   else ("무효(변이 미적용)" if not changed else "FAIL"))
        results.append((verdict, name, gate, expect_check, rc, tok, sorted(fails)))
        print(f"  [{verdict}] {name} — {what}")
        print(f"        기대 {gate}/{expect_check} · 실제 exit={rc} token={tok} "
              f"blocking-FAIL={sorted(fails)}")
        if verdict != "PASS":
            print(out)


    guard_bad = []
    print("\n=== 케이스 이름 해소 가드 ===")
    # 케이스를 `cases/<case_id>/` 라는 경로 규약으로 짚으면, 판본을 폴더로 묶는 순간 짝이
    # 조용히 끊긴다 — 예외가 아니라 0건으로 끊기므로 부재와 구분되지 않는다. 케이스의 이름은
    # 회수 기록이 스스로 선언한 값이라는 것을 두 방향으로 확인한다. 이름은 박지 않고 트리에서
    # 읽어 온다(박으면 그 이름이 사라질 때 검사가 조용히 대상 0건이 된다).
    name_bad = []
    name_checks = 0
    declared = []
    for f in sorted(planning_common.CASES_ROOT.rglob("retrieval_log.json")):
        try:
            record = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            name_bad.append(f"기록:{f.parent}")
            print(f"  [미확인] 회수 기록을 읽을 수 없다: {f} — {exc}")
            continue
        cid = record.get("case_id") if isinstance(record, dict) else None
        if not isinstance(cid, str) or not cid.strip():
            name_bad.append(f"선언:{f.parent}")
            print(f"  [미확인] 회수 기록의 case_id 선언을 확인한다: {f}")
            continue
        declared.append((cid, f.parent))
    off = [(c, d) for c, d in declared if d.name != c]
    if not declared and not name_bad:
        print("  [SKIP] retained case logs absent — 기존 케이스 선언 대조 대상 0건; "
              "아래 임시 트리에서 이름 해소 가드를 검증한다")
    elif declared:
        for cid, d in declared:
            got = planning_common.case_dir_for(cid)
            ok = got.resolve() == d.resolve()
            name_checks += 1
            if not ok:
                name_bad.append(f"해소:{cid}")
            print(f"  [{'확인' if ok else '미확인'}] {cid}: 선언으로 물으면 {got.name}/ "
                  f"— 기대 {d.name}/ (디렉토리 이름={'다름' if d.name != cid else '같음'})")
            lab = planning_common.case_label(d)
            ok2 = lab == cid
            name_checks += 1
            if not ok2:
                name_bad.append(f"라벨:{cid}")
            print(f"  [{'확인' if ok2 else '미확인'}] {cid}: 보고 라벨 {lab!r} — 디렉토리 이름이 아니라 선언")
        print(f"  [관측] 실재 트리에서 디렉토리 이름이 선언과 갈리는 케이스 {len(off)}건 "
              f"— 합불 판정 아님(트리를 평평하게 펴면 0건이 정상이다)")
        ghost_id = "-".join(c for c, _ in declared) + "-없는케이스"
        ghost_got = planning_common.case_dir_for(ghost_id)
        ok3 = not (ghost_got / "retrieval_log.json").is_file()
        name_checks += 1
        if not ok3:
            name_bad.append("유령")
        print(f"  [{'확인' if ok3 else '미확인'}] 선언 없는 이름으로 물으면 실재 케이스가 "
              f"나오지 않는다 — {ghost_got.name}/")

    # 경로 규약과 선언이 **갈리는 자리**가 있어야 이 가드는 무엇인가를 가른다. 그 자리를
    # 실재 트리가 우연히 들고 있기를 기다리면, 트리를 평평하게 펴는 순간 가드는 예외 없이
    # 대상 0건이 되고 0건은 통과와 구분되지 않는다. 그래서 갈리는 자리를 여기서 직접 세운다
    # — 디렉토리 이름과 선언한 이름이 다른 케이스를 임시 뿌리에 만들고, 선언으로 짚으면
    # 찾아지고 경로 규약으로 짚으면 못 찾는다는 것을 두 방향으로 단언한다.
    print("  --- 경로 규약과 갈리는 자리(이 검사가 세운다) ---")
    fold_root = WORK / "divergent_tree"
    fold_dir = fold_root / "이름이-다른-폴더"
    fold_dir.mkdir(parents=True, exist_ok=True)
    (fold_dir / "retrieval_log.json").write_text(
        json.dumps({"case_id": "선언한이름"}, ensure_ascii=False), encoding="utf-8")
    saved_fold = planning_common.CASES_ROOT
    try:
        planning_common.CASES_ROOT = fold_root
        got, how = planning_common.case_dir_resolution("선언한이름")
        ok = got.resolve() == fold_dir.resolve() and how == "declared"
        name_checks += 1
        if not ok:
            name_bad.append("갈림:선언으로 못 짚음")
        print(f"  [{'확인' if ok else '미확인'}] 선언으로 물으면 {got.name}/ ({how}) "
              f"— 기대 {fold_dir.name}/ (declared)")

        by_path = fold_root / "선언한이름"
        ok2 = not (by_path / "retrieval_log.json").is_file()
        name_checks += 1
        if not ok2:
            name_bad.append("갈림:경로 규약도 통과")
        print(f"  [{'확인' if ok2 else '미확인'}] 같은 이름을 옛 경로 규약으로 짚으면 "
              f"회수 기록이 없다 — 두 방법이 실제로 갈린다")

        lab = planning_common.case_label(fold_dir)
        ok3 = lab == "선언한이름" != fold_dir.name
        name_checks += 1
        if not ok3:
            name_bad.append("갈림:라벨이 디렉토리 이름")
        print(f"  [{'확인' if ok3 else '미확인'}] 보고 라벨 {lab!r} — 디렉토리 이름 "
              f"{fold_dir.name!r} 이 아니라 선언")
    finally:
        planning_common.CASES_ROOT = saved_fold

    # 해소기가 맞게 서는 것과, 그 위에 얹힌 판정 행이 갈리는 것은 다른 확인이다.
    # `artifact.name_resolves` 가 어떤 입력에서 뒤집히는지를 다섯 가지로 직접 갈라 둔다.
    # 케이스 트리를 임시 뿌리로 바꿔 실재 케이스를 건드리지 않는다.
    nr_root = WORK / "name_rows"
    fixtures = [
        ("ok", {"case_id": "ok"}, "PASS"),
        ("v9", {"case_id": "folded"}, "PASS"),
        ("none", None, "SKIP"),
        ("nocid", {}, "FAIL"),
        ("broken", "{깨진", "FAIL"),
        ("dupA", {"case_id": "dup"}, "FAIL"),
        ("dupB", {"case_id": "dup"}, "FAIL"),
    ]
    # 트리 밖을 직접 지목한 자리 — 되물을 트리가 없으므로 통과가 아니라 SKIP 이어야 한다.
    outside = WORK / "outside_of_case_tree"
    outside.mkdir(parents=True, exist_ok=True)
    (outside / "retrieval_log.json").write_text(
        json.dumps({"case_id": "outside"}, ensure_ascii=False), encoding="utf-8")
    for nm, payload, _exp in fixtures:
        (nr_root / nm).mkdir(parents=True, exist_ok=True)
        if payload is None:
            continue
        body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        (nr_root / nm / "retrieval_log.json").write_text(body, encoding="utf-8")
    saved_root = planning_common.CASES_ROOT
    try:
        planning_common.CASES_ROOT = nr_root
        for nm, _payload, exp in fixtures:
            row = planning_common.name_resolution_row(nr_root / nm)
            got_name, got_tier, got_status = row[0], row[1], row[2]
            ok = (got_name == "artifact.name_resolves" and got_tier == "blocking"
                  and got_status == exp)
            name_checks += 1
            if not ok:
                name_bad.append(f"판정:{nm}")
            print(f"  [{'확인' if ok else '미확인'}] {nm}/ → {got_name} {got_status} "
                  f"(기대 {exp}) — {row[3][:60]}")
        row = planning_common.name_resolution_row(outside)
        ok = row[0] == "artifact.name_resolves" and row[2] == "SKIP"
        name_checks += 1
        if not ok:
            name_bad.append("판정:트리밖")
        print(f"  [{'확인' if ok else '미확인'}] 트리 밖 디렉토리 → {row[2]} (기대 SKIP) "
              f"— {row[3][:60]}")
    finally:
        planning_common.CASES_ROOT = saved_root

    guard_bad += [f"case_name/{x}" for x in name_bad]

    print("\n=== 진입점 가드(케이스 경로 부재) ===")
    ghost = WORK / "no_such_case"
    for g in GATES:
        rc, fails, tok, _out = run_gate(g, ghost)
        ok = rc == 1 and tok and "artifact.case_dir" in fails
        if not ok:
            guard_bad.append(g)
        print(f"  [{'확인' if ok else '미확인'}] {g}: 없는 경로를 지목하면 exit={rc} "
              f"blocking-FAIL={sorted(fails)} — 검사 대상 0건을 통과로 접지 않는다")

    print("\n=== 진입점 가드(판정 0건) ===")
    guard_bad += [f"{g}/nothing_adjudicated" for g in nothing_adjudicated_probe(base_dir)]

    print("\n=== 대조군(계약 관측 · 합불 판정 아님) ===")
    log, docs = copy.deepcopy(base_log), dict(base_docs)
    control_receipted_foreign_unmarked(log, docs)
    d = WORK / "control_receipted_foreign_unmarked"
    write_case(d, log, docs["scope"], docs["plan"], docs["ledger"])
    rc, fails, tok, _ = run_gate("boundary", d)
    caught = "boundary.foreign_spec_marked" in fails
    print(f"  조회 기록 보유 미적재 spec({FOREIGN_RECEIPTED}) 마커 제거 → "
          f"exit={rc} 검출={'예' if caught else '아니오(조회 기록 면제가 마커 검사에 선행)'}")

    bad = [r for r in results if r[0] != "PASS"]
    print(f"\n[요약] 변이 {len(results)}건 중 반증 확인 {len(results) - len(bad)}건, "
          f"미확인 {len(bad)}건 · 가드 {len(GATES) * 2 + name_checks}종"
          f"(진입점 {len(GATES) * 2} · 케이스 이름 해소 {name_checks}) 중 미확인 {len(guard_bad)}종")
    return 1 if (bad or guard_bad) else 0


def main() -> int:
    global WORK
    with tempfile.TemporaryDirectory(prefix="fp-case-gates-") as work:
        WORK = Path(work)
        return _run_cases()


if __name__ == "__main__":
    raise SystemExit(main())
