#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning 산출물 — 판정 가능성 게이트.

주체 태그, 제약값의 하한·상한, 완료 기준을 선언과 검색 기록의 본문에 대조합니다.
주체·표 열·허용 어휘는 `docs/capability/feature-planning/steps/layer_axis_map.yaml`에서
읽고, 마크다운 파싱은 `plan_doc`을 사용합니다.

규약
- blocking FAIL이 하나라도 있으면 exit 1입니다. 대상 케이스가 0건이면 SKIP으로
  exit 0이므로, 실제 검증 여부는 판정 행과 함께 확인합니다.
- `adjudicated`는 `artifact.*` 전량을 제외합니다. 존재 확인뿐 아니라
  `artifact.linked_in_step_evidence`도 집계에서 제외합니다. blocking FAIL 없이
  집계된 판정 수가 0이면 `case.nothing_adjudicated`를 추가합니다.

## Changelog
- 1.0.0: 신설. 주체 태그 존재/어휘/축 대응 · 제약값 표 형태/칸 부류/미회수의 검색 기록 ·
  완료 판정 블록/항목 형태/실패 짝/두 독해/칸 어휘.
- 1.1.0: 완료 판정 2행(`completion.anchored_to_lane_step` · `completion.rows_distinguishable`)
  을 더했다. 판정 문장이 서로 달라도 어느 시점의 판정인지가 없으면 독자에게는 같은 말이고,
  축 이름만 바뀐 되풀이는 블록을 형식으로만 채운다. 같은 손질에서 표 셀을 위치 인덱스(`cols[n]`)로
  참조하던 코드를 전부 선언된 역할 이름으로 바꿨다 — 연결 근거 열을 추가하자 관측 칸 검사가
  판정 칸을 읽었고, 표는 그대로인데 판정만 어긋나 있었다.
- 1.2.0: 주체 대조 행(`actor.cue_in_evidence_body`)을 더했다. 앞선 세 행은 선언과 선언을
  맞대므로 렌더러가 같은 선언으로 태그를 붙이는 한 어긋날 수 없고, 외부 검수가 잡은 레이어
  오배정은 셋 다 통과한 채로 나갔다. 이 행만 선언 밖 자료 — 회수 기록의 청크 본문 — 에 대고
  본다. 태그가 서는 길은 셋(직접 주어 · 소유 축 인용 · 시험 목적 틀)이고 전부 선언에서 오며,
  어느 길도 밟지 못한 항목은 미대조로 세어 보고에 남긴다. 대조 대상 0건은 통과가 아니다.
- 1.3.0: `completion.table_header` 추가. 완료 판정 표의 머리글이 선언과 한 칸이라도 다르면
  `plan_doc.block_tables` 가 그 표를 0건으로 돌려주고, 표를 읽는 여섯 행(`entry_form` ·
  `failure_paired` · `both_readings` · `anchored_to_lane_step` · `rows_distinguishable` ·
  `cell_vocabulary`)이 모두 '대조 대상 없음(SKIP)' 으로 처리된다. 그 상태에서는 게이트가
  실패하지 않으므로 표의 결손을 검출하지 못한다. 이 검사는 '표가 없어 적용 대상이 아닌 경우' 와 '표는 있는데
  머리글이 달라 검사에서 제외된 경우' 를 구분한다. 같은 손질에서 `completion.recovered_axis_block` 의
  FAIL 메시지를 둘로 갈랐다 — 블록이 없는 경우와 블록은 있으나 머리글이 다른 경우는
  고칠 곳이 다른데 한 문장으로 적혀 오진을 냈다.
- 1.4.0: `actor.axis_correspondence` 가 허용하는 축을 선언(`normative_actors[].axes`)과 회수
  본문 실측의 합집합으로 넓혔다. 선언은 수동으로 관리하는 목록으로 corpus를 측정하지 않고 판정
  기준으로 사용되었고, 그래서 이 행이 `logical_ownership_not_stack_layer` 가 명령하는 태그를
  막았다 — 해당 규칙은 "MAC 축에 실린 RRC 동작을 UE-MAC 으로 태그하지 말라" 고 적는데,
  `UE-RRC.axes` 에 `mac` 이 없어 옳은 태그가 blocking FAIL 로 떨어진다. 이 케이스의 회수
  본문 1408건을 재니 유한 축 주체 10종 중 5종이 선언 밖 축에서 규범 주어로 서 있었다
  (UE-RRC→mac 2 · UE-MAC→conformance 49 · UE-PHY→rrm 8 · UE-PDCP→conformance 14 ·
  시험 시스템→ue_capability 3). 선언은 기본 허용 축을 정하고 corpus 에서 관찰한 축으로 이를 보완한다. 앞선 판(1.2.0)이 같은
  결함을 `actor.cue_in_evidence_body` 로 한 번 다뤘으나 그 행은 항목의 인용 본문을 보고,
  이 행은 축을 본다 — 두 자리가 달라 한쪽만 고쳐서는 옳은 태그가 계속 막힌다.
  같은 손질에서 `__version__` 을 1.2.0 에서 올렸다 — 1.3.0 손질이 체인지로그만 적고 값을
  올리지 않아, 파일의 버전 값이 두 판 전의 값으로 남아 있었다.
- 1.5.0: `artifact.linked_in_step_evidence` 를 더했다. 제어 아티팩트 표는 절차마다 무엇으로
  그 동작을 하는지를 세우는 표인데, 선언은 "검사가 셀을 원문에 대조한다" 고 적어 두고 정작
  그 대조를 어느 게이트도 하지 않았다 — 규칙 문서에 문장은 있고 집행은 없는 자리였다.
  이 행은 그중 연결 주장을 되짚는다(정의 주장은 corpus 를 열어야 해서
  `check_feature_span_provenance.py` 가 맡는다).
- 1.6.0: `actor.uncontrasted_subject_absent`(advisory)를 더했다. 앞 행들은 배정된 태그가
  선언 어휘인지·근거 본문에 단서가 있는지를 보므로, 규범 주어가 선언 어휘 **밖**에 있어
  태그를 배정할 수 없는 항목은 어느 검사도 집계하지 않았다 — 그런 항목은 태그가 비거나 가장 가까운
  선언 어휘의 태그가 배정되며, 후자의 결과는 올바른 태그와 표기만으로 구분되지 않는다. 이 행은 회수 본문의
  규범 주어 가운데 선언 어휘 어느 것과도 대조되지 않는 것을 세어 공시한다. advisory 인 이유는
  수리가 어휘 선언의 확장이라 사용자 결정 영역이기 때문이다(CLAUDE.md §3.1). blocking 으로
  올릴 조건: 선언 어휘가 그 주어를 담게 되면.
- 1.7.0: `completion.anchor_lane_discriminated`(advisory)를 더했다. `anchored_to_lane_step`
  은 연결 칸이 존재하는 갈래·단계를 가리키는지만 보므로, 다른 갈래를 골라도 같은 근거로 같은
  판정이 적히는 행은 통과한다 — 연결 표기만 있으며 실제 판정은 구분되지 않는 경우다. 이 행은
  단계 표의 근거 칸이 갈래마다 세우는 chunkId 를 모아 두고, 완료 판정 행의 인용 가운데 연결한
  갈래에서만 회수된 chunkId가 하나라도 있는지 확인한다. 단계 표에 없는 인용만 포함한 행은 이 검사로
  판정할 수 없으므로 건수를 판정문에 함께 적는다. advisory 인 이유는 둘이다 — 규격이
  두 갈래를 함께 규정하는 자리를 적을 표기가 `completion_criteria.table` 에 아직 없고, 두 표가
  모두 같은 합성 주체의 산물이라 대조가 회수 본문 밖으로 나가지 못한다. blocking으로 전환할
  조건: 해당 표기가 추가되면.
"""
from __future__ import annotations

__version__ = "1.7.0"

import argparse
import json
import stat
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common    # noqa: E402
import plan_doc  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"

BLOCKING_TOKEN = "FEATURE-DECIDABILITY"
# 회수 기록 경로의 청크 본문을 대조 자료로 읽는다. 이 게이트는 파일 내용의 원문 출처나
# 회수 경위, 생성기와의 독립성 자체를 검증하지 않는다. 합성 시험 본문도 같은 경로로 읽힌다.
BODIES_NAME = planning_common.BODIES_NAME
PRECONDITION_FAMILY = "artifact"

# 수치는 고정 문자열 대신 부류로 판정한다(`cell_domain_rule`). 숫자가 포함되어 있으면 수치로 본다.


# ---------------------------------------------------------------------------
# 공통 — 소절과 항목 블록
# ---------------------------------------------------------------------------

# 소절·항목 블록·표 셀의 파싱은 `plan_doc` 한 곳에서 수행한다 — 같은 산출물을 두 게이트가 다르게
# 파싱하면 한쪽만 형식 변경을 반영했을 때 다른 쪽은 대상을 0건으로 집계할 수 있다.
axis_heads = plan_doc.axis_heads
item_blocks = plan_doc.item_blocks
block_tables = plan_doc.block_tables
_cell = plan_doc.cell


# ---------------------------------------------------------------------------
# 검사 — 누가 하는가
# ---------------------------------------------------------------------------

def _action_bullets(doc, heads) -> list:
    """(소절, 줄번호, 원문, 파싱 결과) — 행위 항목 블록 안의 최상위 항목만."""
    out = []
    for s, blk in item_blocks(doc, heads, "normative_actor_rules"):
        for b in plan_doc.bullets(blk["body"], blk["line"] + 1):
            out.append((s, b["line"] + 1, b["text"], plan_doc.parse_actor_bullet(b["text"])))
    return out


def check_actor_present(doc, heads) -> tuple:
    label = plan_doc.item_label("normative_actor_rules")
    if not label:
        return ("actor.tag_present", "blocking", "SKIP",
                "normative_actor_rules.item_label 선언 없음 — 블록을 특정할 수 없음(SKIP)")
    blocks = item_blocks(doc, heads, "normative_actor_rules")
    if not blocks:
        return ("actor.tag_present", "blocking", "SKIP",
                f"'{label}' 블록 0건 — 대조 대상 없음(SKIP)")
    items = _action_bullets(doc, heads)
    if not items:
        return ("actor.tag_present", "blocking", "FAIL",
                f"'{label}' 블록 {len(blocks)}건에 행위 항목 0건 — "
                "누가 하는 동작인지 이전에 무엇을 하는 동작인지조차 적히지 않았다. "
                "채우지 않은 자리는 통과가 아니다")
    bad = [(l, t) for _, l, t, a in items if a is None]
    if bad:
        return ("actor.tag_present", "blocking", "FAIL",
                f"주체 태그 없는 행위 항목 {len(bad)}건 / {len(items)}건 — "
                + " · ".join(f"{l}행 \"{t[:32]}…\"" for l, t in bad[:5])
                + " — 주체가 없으면 구현자가 자기 몫인지 판정할 수 없다")
    return ("actor.tag_present", "blocking", "PASS",
            f"행위 항목 {len(items)}건 전부 주체 태그 보유")


def check_actor_vocabulary(doc, heads) -> tuple:
    actors = plan_doc.normative_actors()
    if not actors:
        return ("actor.tag_vocabulary", "blocking", "SKIP",
                "normative_actors 선언 없음 — 대조 불가(SKIP)")
    items = [(s, l, a) for s, l, _, a in _action_bullets(doc, heads) if a is not None]
    if not items:
        return ("actor.tag_vocabulary", "blocking", "SKIP",
                "주체 태그가 달린 행위 항목 0건 — 대조 대상 없음(SKIP)")
    bad = [(l, a["surface"]) for _, l, a in items if a["surface"] not in actors]
    if bad:
        return ("actor.tag_vocabulary", "blocking", "FAIL",
                f"선언에 없는 주체 {len(bad)}건 / {len(items)}건 — "
                + " · ".join(f"{l}행 [{s}]" for l, s in bad[:5])
                + f" — 허용 주체 {len(actors)}종은 layer_axis_map.yaml 이 정한다")
    return ("actor.tag_vocabulary", "blocking", "PASS",
            f"주체 태그 {len(items)}건 전부 선언된 {len(actors)}종 안")


def check_actor_axis(doc, heads, log, *, bodies: dict | None = None) -> tuple:
    """주체 태그의 축이 선언 또는 회수 본문에서 확인된 허용 축에 속하는지 검사한다.

    `axes`에 `*`가 있거나 항목의 축이 없으면 해당 항목은 이 검사에서 제외한다.
    선언된 축을 기본으로 사용하고 `_observed_actor_axes`의 관측 축을 추가한다."""
    actors = plan_doc.normative_actors()
    if not actors:
        return ("actor.axis_correspondence", "blocking", "SKIP",
                "normative_actors 선언 없음 — 대조 불가(SKIP)")
    items = [(s, l, a) for s, l, _, a in _action_bullets(doc, heads)
             if a is not None and a["surface"] in actors]
    if not items:
        return ("actor.axis_correspondence", "blocking", "SKIP",
                "선언된 주체 태그를 가진 행위 항목 0건 — 대조 대상 없음(SKIP)")
    case_id = str((log or {}).get("case_id") or "")
    observed = _observed_actor_axes(case_id, bodies=bodies)
    bad, widened = [], []
    for s, l, a in items:
        aid = s.get("axis_id")
        surf = a["surface"]
        allowed = [str(x) for x in ((actors.get(surf) or {}).get("axes") or [])]
        if not aid or "*" in allowed:
            continue
        if aid in allowed:
            continue
        if aid in observed.get(surf, frozenset()):
            widened.append((l, surf, aid))
            continue
        bad.append((l, surf, aid))
    tail = ("" if observed else
            " — 회수 본문에서 확인된 주체·축 대응이 없어 선언 밖 축을 넓히지 못했다")
    if bad:
        return ("actor.axis_correspondence", "blocking", "FAIL",
                f"주어가 선 적 없는 축에 배정한 항목 {len(bad)}건 / {len(items)}건 — "
                + " · ".join(f"{l}행 [{s}] ← `{aid}`" for l, s, aid in bad[:5])
                + " — 선언에도 없고 회수 본문에서 그 축의 주어로 선 적도 없다" + tail)
    ok = (f"행위 항목 {len(items)}건 전부 주체가 맡을 수 있는 레이어에 배정")
    if widened:
        ok += (f" (선언 밖이나 회수 본문이 그 축의 주어로 세운 자리 {len(widened)}건: "
               + " · ".join(f"[{s}]←`{aid}`" for _l, s, aid in widened[:5]) + ")")
    return ("actor.axis_correspondence", "blocking", "PASS", ok + tail)


def _item_citations(text: str) -> list:
    """행위 항목에서 body_citation 선언의 위치·표기 규칙에 맞는 chunkId를 수집한다."""
    tail = str(plan_doc.body_citation().get("tail") or "")
    if not tail or tail not in text:
        return []
    return [c.strip() for c in plan_doc.INLINE_CODE_RE.findall(text.rsplit(tail, 1)[1]) if c.strip()]


def _optional_input_file(path: Path) -> bool:
    """선택 입력의 실제 부재와 읽을 수 없는 경로를 구분한다."""
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        if path.is_symlink():
            raise ValueError(f"{path.name}: 깨진 심볼릭 링크")
        return False
    if not stat.S_ISREG(mode):
        raise ValueError(f"{path.name}: 일반 파일이어야 함")
    return True


def _load_bodies(case_id: str) -> dict:
    """회수 기록 경로에서 청크 본문과 회수 축을 읽는다.

    주체 태그를 합성 입력에 대고 비교하는 대신 별도 로그 파일의 본문을 읽는다.
    파일 위치를 나누는 것만으로 원문 회수나 생성기와의 독립성이 입증되지는 않는다.
    이 로더는 본문의 출처를 인증하지 않으며 합성 시험 픽스처도 같은 방식으로 읽는다.

    한 chunkId 가 여러 컬렉션에서 회수됐으면 항목도 여럿이다. 항목을 하나로 합치지 않는다 —
    본문을 이어 붙이면 A 컬렉션에서 확인한 주어를 B 항목의 축에서도 확인한 것으로 집계하여,
    실제 회수 기록보다 허용 축을 과도하게 확장한다.
    """
    if not case_id:
        return {}
    p = planning_common.log_dir_ro(case_id) / BODIES_NAME
    if not _optional_input_file(p):
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{BODIES_NAME}: 최상위 값은 객체여야 함")
    src = raw.get("bodies") if "bodies" in raw else raw
    if not isinstance(src, dict):
        raise ValueError(f"{BODIES_NAME}: bodies는 객체여야 함")
    out = {}
    for cid, v in src.items():
        if not isinstance(v, (str, dict, list)) or (
                isinstance(v, list) and any(not isinstance(e, dict) for e in v)):
            raise ValueError(f"{BODIES_NAME}: {cid!r}의 본문 항목 형식 오류")
        entries = planning_common.body_entries(v)
        if any("axis_id" in e and not isinstance(e["axis_id"], str) for e in entries):
            raise ValueError(f"{BODIES_NAME}: {cid!r}의 axis_id는 문자열이어야 함")
        rows = [{"body": planning_common.body_text(e), "axis_id": str(e.get("axis_id") or "")}
                for e in entries]
        rows = [r for r in rows if r["body"]]
        if rows:
            out[str(cid)] = rows
    return out


def _observed_actor_axes(case_id: str, *, bodies: dict | None = None) -> dict:
    """주체별로 선언된 주어 패턴이 일치한 회수 본문의 축 집합을 반환한다.

    패턴은 `cue_form`에서 읽고, 본문과 축이 모두 있는 항목을 집계한다."""
    if bodies is None:
        bodies = _load_bodies(case_id)
    if not bodies:
        return {}
    actors = plan_doc.normative_actors()
    res = {surf: plan_doc.actor_subject_res(a) for surf, a in actors.items()}
    out: dict = {}
    for entries in bodies.values():
        for v in entries:
            aid = str(v.get("axis_id") or "")
            body = str(v.get("body") or "")
            if not aid or not body:
                continue
            for surf, rl in res.items():
                if rl and any(r.search(body) for r in rl):
                    out.setdefault(surf, set()).add(aid)
    return out


def _attribution_walk(doc, heads, log, *, bodies: dict | None = None) -> tuple:
    """세 가지 귀속 근거를 대조하고 분류 결과 전체를 반환한다.

    오귀속 검사와 미대조 분류의 적절성 검사가 같은 분류 로직을 공유한다.
    이 로직을 각각 복사하면 한쪽만 수정되었을 때 두 검사가 서로 다른 분류 결과를 사용할 수 있다.
    반환 튜플의 첫 번째 값은 판정 불가 사유(status, message)이고, 그 값이 비어 있으면 두 번째 값에
    분류 결과를 담는다.
    """
    actors = plan_doc.normative_actors()
    form = plan_doc.actor_cue_form()
    if not actors or not (form.get("patterns") or []):
        return (("SKIP", "normative_actors.cue_form 선언 없음 — 대조할 꼴이 없다(SKIP)"), {})
    res = {surf: plan_doc.actor_subject_res(a) for surf, a in actors.items()}
    broken = sorted(s for s, r in res.items() if not r)
    if broken:
        return (("FAIL",
                 f"주어 꼴이 정규식으로 서지 않는 주체 {len(broken)}건: {' · '.join(broken[:5])} — "
                 "선언은 있는데 대조가 성립하지 않으면 그 주체를 단 항목은 전부 검사 없이 나간다"),
                {})
    case_id = str((log or {}).get("case_id") or "")
    if bodies is None:
        bodies = _load_bodies(case_id)
    if not bodies:
        return (("SKIP",
                 f"회수 본문 기록({BODIES_NAME}) 부재 — 합성 입력을 대신 읽지 않는다(SKIP)"), {})

    coarse = {}          # side → 총칭 주체 표기들
    for surf, a in actors.items():
        if "*" in [str(x) for x in (a.get("axes") or [])]:
            coarse.setdefault(str(a.get("side") or ""), []).append(surf)

    items = [(s, l, t, a) for s, l, t, a in _action_bullets(doc, heads)
             if a is not None and a["surface"] in actors]
    if not items:
        return (("SKIP", "선언된 주체 태그를 가진 행위 항목 0건 — 대조 대상 없음(SKIP)"), {})

    fr_side, fr_res = plan_doc.verification_frame_res()
    direct, owned, framed, uncontrasted, unrecorded, bad = 0, 0, 0, [], [], []
    for s, line, text, a in items:
        surf = a["surface"]
        decl = actors[surf]
        cids = _item_citations(text)
        seen = [(c, e) for c in cids if c in bodies for e in bodies[c]]
        if not seen:
            (unrecorded if cids else uncontrasted).append((line, surf, []))
            continue
        own_axes = {str(x) for x in (decl.get("owning_axes") or [])}
        hit_self = any(rx.search(b["body"]) for _c, b in seen for rx in res[surf])
        if hit_self:
            direct += 1
            continue
        side = str(decl.get("side") or "")
        peers = [p for p in coarse.get(side, []) if p != surf]
        hit_peer = [p for p in peers
                    if any(rx.search(b["body"]) for _c, b in seen for rx in res[p])]
        on_owned = [c for c, b in seen if b["axis_id"] in own_axes]
        if own_axes and hit_peer and on_owned:
            owned += 1
            continue
        if fr_res and side == fr_side and own_axes and any(
                rx.search(b["body"]) for _c, b in seen
                if b["axis_id"] in own_axes for rx in fr_res):
            framed += 1
            continue
        others = [o for o in actors
                  if o != surf and any(rx.search(b["body"]) for _c, b in seen for rx in res[o])]
        if others:
            bad.append((line, surf, sorted(others)[:3], sorted({c for c, _b in seen})[:2]))
        else:
            uncontrasted.append((line, surf, [c for c, _b in seen]))
    return (None, {"direct": direct, "owned": owned, "framed": framed,
                   "uncontrasted": uncontrasted, "unrecorded": unrecorded, "bad": bad,
                   "items": items, "bodies": bodies})


def check_actor_cue(doc, heads, log, *, attribution: tuple | None = None) -> tuple:
    """인용한 회수 본문을 세 가지 귀속 조건과 대조한다.

    직접 주어, 같은 편 총칭 주어와 소유 축 인용, 시험 목적 틀을 검사한다.
    각 조건은 `_attribution_walk`와 선언이 정한다. 어느 조건도 충족하지 못한
    항목은 다른 주체가 확인되는 경우와 미대조인 경우로 나누어 보고한다."""
    name = "actor.cue_in_evidence_body"
    err, data = _attribution_walk(doc, heads, log) if attribution is None else attribution
    if err:
        return (name, "blocking", err[0], err[1])
    direct, owned, framed = data["direct"], data["owned"], data["framed"]
    uncontrasted, unrecorded, bad = data["uncontrasted"], data["unrecorded"], data["bad"]
    items = data["items"]
    tallies = (f"직접 {direct} · 소유 축 {owned} · 시험 틀 {framed} · 미대조 {len(uncontrasted)}"
               + (f" · 인용이 회수 기록 밖 {len(unrecorded)}" if unrecorded else ""))
    if bad:
        return (name, "blocking", "FAIL",
                f"근거 본문이 다른 주체를 규정하는 항목 {len(bad)}건 / {len(items)}건 — "
                + " · ".join(f"{l}행 [{s}] ← 본문 주어 {'/'.join(o)} (`{ids[0]}`)"
                             for l, s, o, ids in bad[:5])
                + f" — 태그를 본문의 주어로 옮기거나 그 주체의 규범 서술을 회수한다 ({tallies})")
    if direct + owned + framed == 0:
        return (name, "blocking", "SKIP",
                f"행위 항목 {len(items)}건 중 주어가 선 근거를 인용한 항목 0건 — "
                f"대조 대상 0건은 통과가 아니다 ({tallies})")
    return (name, "blocking", "PASS",
            f"행위 항목 {len(items)}건 중 주체가 근거 본문에서 선 것 {direct + owned + framed}건"
            f"({tallies}) — 오귀속 0")


def check_actor_uncontrasted(doc, heads, log, *, attribution: tuple | None = None) -> tuple:
    """귀속 대조에서 미대조로 분류된 항목의 근거 본문에 규범 주어 패턴이 있는지 검사한다.

    규범 주어 후보가 있으면 advisory FAIL, 없으면 PASS를 반환한다. 미대조 항목이나
    open_subject 선언이 없으면 SKIP이며 선행 귀속 대조의 오류·부재 판정은 그대로
    전달한다. 패턴 일치를 집계하며 주체의 의미적 귀속을 확정하는 검사는 아니다."""
    name = "actor.uncontrasted_subject_absent"
    err, data = _attribution_walk(doc, heads, log) if attribution is None else attribution
    if err:
        return (name, "advisory", err[0], err[1])
    opens = plan_doc.actor_open_subject_res()
    if not opens:
        return (name, "advisory", "SKIP",
                "cue_form 에 이름 자리를 연 꼴(open_subject) 선언 없음 — 두 상태를 가를 자리가 없다(SKIP)")
    unc, bodies = data["uncontrasted"], data["bodies"]
    if not unc:
        return (name, "advisory", "SKIP",
                "미대조 항목 0건 — 분류 확인 대상 없음(SKIP)")
    hits = []
    for line, surf, cids in unc:
        spans = [m.group(0).strip() for c in cids for e in (bodies.get(c) or [])
                 for rx in opens for m in rx.finditer(e["body"])]
        if spans:
            hits.append((line, surf, cids[0] if cids else "", spans[0][:60]))
    if hits:
        return (name, "advisory", "FAIL",
                f"미대조 {len(unc)}건 중 근거에 규범 주어가 서는 항목 {len(hits)}건 — "
                + " · ".join(f"{l}행 [{s}] ← \"{sp}\" (`{c}`)" for l, s, c, sp in hits[:4])
                + " — 이 항목들은 주어가 없는 것이 아니라 그 이름이 선언 어휘 밖이다. "
                  "주체 표기를 넓히거나, 그 주체의 규범 서술을 담은 근거를 회수하거나, 결손으로 적는다")
    return (name, "advisory", "PASS",
            f"미대조 {len(unc)}건 전부 근거에 규범 주어가 서지 않음 — 미대조 분류의 정의와 실제 근거가 일치")


# ---------------------------------------------------------------------------
# 검사 — 얼마까지인가
# ---------------------------------------------------------------------------

_bounds_cfg = plan_doc.bounds_table_cfg


def check_bounds_form(doc, heads) -> tuple:
    cols, _, _ = _bounds_cfg()
    label = plan_doc.item_label("constraint_bounds")
    if not cols or not label:
        return ("bounds.table_form", "blocking", "SKIP",
                "constraint_bounds.table.columns / item_label 선언 없음 — 대조 불가(SKIP)")
    blocks = item_blocks(doc, heads, "constraint_bounds")
    if not blocks:
        return ("bounds.table_form", "blocking", "SKIP",
                f"'{label}' 블록 0건 — 대조 대상 없음(SKIP)")
    seen, bad = 0, []
    for s, blk in blocks:
        for t in plan_doc.tables(blk["body"], blk["line"] + 1):
            seen += 1
            got = [str(c) for c in t["columns"]]
            if got != cols:
                bad.append((t["line"] + 1, s.get("axis_id") or s["title"], got))
    if not seen:
        return ("bounds.table_form", "blocking", "SKIP",
                f"'{label}' 블록 {len(blocks)}건에 표 0건 — 대조 대상 없음(SKIP)")
    if bad:
        return ("bounds.table_form", "blocking", "FAIL",
                f"선언된 열 구성이 아닌 제약값 표 {len(bad)}건 / {seen}건 — "
                + " · ".join(f"{l}행 `{a}` {g}" for l, a, g in bad[:4])
                + f" — 선언은 {cols} — 양끝 칸이 없는 표는 한쪽 끝만 적는 것을 허용한다")
    return ("bounds.table_form", "blocking", "PASS",
            f"제약값 표 {seen}건 전부 선언된 열 {len(cols)}칸 구성")


def check_bounds_domain(doc, heads) -> tuple:
    """값 칸은 선언된 부류이거나 선언된 표기 그대로여야 한다.

    어느 항목이 부류이고 어느 것이 리터럴인지를 이 검사가 이름으로 알고 있으면(종전 `numeric`
    하드코딩), 선언이 부류를 하나 더 두었을 때 검사는 그것을 리터럴로 대조해 정상 칸을 전부
    위반으로 만든다. 그래서 갈래 구분도 선언(`cell_domain_forms`)에서 읽는다.
    """
    cols, bcols, dom = _bounds_cfg()
    if not cols or not bcols or not dom:
        return ("bounds.cell_domain", "blocking", "SKIP",
                "constraint_bounds.table.bound_columns / cell_domain 선언 없음 — 대조 불가(SKIP)")
    forms = plan_doc.cell_domain_form_res()
    literals = {v for k, v in dom.items() if k not in forms and v}
    seen, bad = 0, []
    for s, blk in item_blocks(doc, heads, "constraint_bounds"):
        for t in block_tables(doc, blk, cols):
            for r in t["rows"]:
                for c in bcols:
                    v = _cell(t, r, c)
                    seen += 1
                    if v in literals:
                        continue
                    if any(rx.search(v) for rx in forms.values()):
                        continue
                    bad.append((t["line"] + 1, s.get("axis_id") or s["title"], c, v or "(빈칸)"))
    if not seen:
        return ("bounds.cell_domain", "blocking", "SKIP",
                "양끝 칸 0건 — 대조 대상 없음(SKIP)")
    if bad:
        return ("bounds.cell_domain", "blocking", "FAIL",
                f"수치도 선언된 표기도 아닌 양끝 칸 {len(bad)}건 / {seen}건 — "
                + " · ".join(f"{l}행 `{a}` {c}=\"{v}\"" for l, a, c, v in bad[:5])
                + f" — 허용은 부류 {sorted(forms)} 이거나 표기 {sorted(literals)} — "
                "빈칸·물결표·'해당 없음' 은 끝을 정했는지 못 찾았는지를 감춘다")
    return ("bounds.cell_domain", "blocking", "PASS",
            f"양끝 칸 {seen}건 전부 선언된 부류 {sorted(forms)} 이거나 표기 {sorted(literals)}")


def _probe_queries(log: dict) -> list:
    """axes[].probes와 bounds_probes에 기록된 query 값을 모두 반환한다.

    제약값의 식별자로 검색한 기록은 bounds_probes에 저장되므로 두 목록을 함께 읽는다.
    """
    out = []
    for a in (log.get("axes") or []):
        for p in (a.get("probes") or []):
            q = p.get("query") if isinstance(p, dict) else None
            if q:
                out.append(str(q))
    for p in (log.get("bounds_probes") or []):
        q = p.get("query") if isinstance(p, dict) else None
        if q:
            out.append(str(q))
    return out


def check_bounds_probe(doc, heads, log) -> tuple:
    """근거를 찾지 못했다고 표시한 제약값에 해당 식별자의 검색 기록이 있는지 검사한다.

    항목 셀의 인라인 코드 중 identifier_form에 맞는 식별자만 대조한다.
    해당 식별자가 없거나 검색 기록에 없으면 FAIL이다. 규격에 제약값이 없는 경우는
    no_bound_in_spec 표기로 구분하며, 그 값 자체를 미회수 표기로 세지 않는다.
    """
    cols, bcols, dom = _bounds_cfg()
    nr = dom.get("not_recovered", "")
    if not cols or not bcols or not nr:
        return ("bounds.unrecovered_requires_probe", "blocking", "SKIP",
                "constraint_bounds.table.cell_domain.not_recovered 선언 없음 — 대조 불가(SKIP)")
    if plan_doc.bounds_identifier_re() is None:
        return ("bounds.unrecovered_requires_probe", "blocking", "SKIP",
                "constraint_bounds.identifier_form 선언 없음 — 되물을 자리 미지정(SKIP)")
    if log is None:
        return ("bounds.unrecovered_requires_probe", "blocking", "SKIP",
                f"{plan_doc.LOG_NAME} 를 읽지 못함 — 검색 기록 대조 불가(SKIP)")
    if not plan_doc.bounds_item_column():
        return ("bounds.unrecovered_requires_probe", "blocking", "SKIP",
                "constraint_bounds.table.item_column 선언 없음 — 항목 칸을 집을 수 없다(SKIP)")
    item_col = plan_doc.bounds_item_column()
    no_bound = dom.get("no_bound_in_spec", "")
    claims = []
    for s, blk in item_blocks(doc, heads, "constraint_bounds"):
        for t in block_tables(doc, blk, cols):
            for r in t["rows"]:
                if any(_cell(t, r, c) == nr for c in bcols):
                    claims.append((t["line"] + 1, s.get("axis_id") or s["title"],
                                   _cell(t, r, item_col)))
    if not claims:
        return ("bounds.unrecovered_requires_probe", "blocking", "SKIP",
                f"'{nr}' 를 주장한 칸 0건 — 대조 대상 없음(SKIP)")
    queries = " \n".join(_probe_queries(log)).lower()
    bad, checked = [], 0
    for line, aid, raw in claims:
        ids = plan_doc.bounds_identifiers(raw)
        item = plan_doc.strip_inline_code(raw).strip()
        if not ids:
            bad.append((line, aid, item,
                        f"항목 칸에 되물을 표준 표기가 없음 — 표준이 그 값을 두지 않았다면 '{no_bound}'"))
            continue
        checked += len(ids)
        miss = [i for i in ids
                if next(plan_doc.identifier_occurrences(i.lower(), queries), None) is None]
        if miss:
            bad.append((line, aid, item, f"검색 기록에 {miss[:3]} 없음"))
    if bad:
        return ("bounds.unrecovered_requires_probe", "blocking", "FAIL",
                f"찾아본 기록 없이 '{nr}' 를 주장한 칸 {len(bad)}건 / {len(claims)}건 — "
                + " · ".join(f"{l}행 `{a}` \"{i[:24]}\" ({w})" for l, a, i, w in bad[:4])
                + f" — '{nr}' 는 검색했는데 없더라는 주장이므로 그 항목이 단 표기로 되물은 기록이 있어야 한다")
    return ("bounds.unrecovered_requires_probe", "blocking", "PASS",
            f"'{nr}' 주장 {len(claims)}건이 단 표기 {checked}건 전부 검색 기록에 있음 "
            f"(검색 {len(_probe_queries(log))}건 대조)")


# ---------------------------------------------------------------------------
# 검사 — 언제 끝인가
# ---------------------------------------------------------------------------

def _completion_cfg() -> tuple:
    cc = plan_doc.completion_criteria()
    tbl = cc.get("table") or {}
    cols = [str(c) for c in (tbl.get("columns") or [])]
    readings = {str(v).strip() for v in (tbl.get("reading_surface") or {}).values() if str(v).strip()}
    outcomes = {str(k): str(v).strip() for k, v in (tbl.get("outcome_surface") or {}).items()}
    return cols, readings, outcomes


def _own_body_axes(log: dict) -> set:
    """대상 spec의 본문을 회수했다고 기록된 `own_body_specs` 축을 반환한다.

    축 프로브의 `recovered`는 다른 spec이나 범축 컬렉션의 회수도 포함할 수 있어
    이 검사에서는 대상 본문 회수 여부를 기준으로 삼는다."""
    out = set()
    for a in (log.get("axes") or []):
        if planning_common.own_body_specs(a):
            out.add(str(a.get("axis_id")))
    return out


def check_completion_block(doc, heads, log) -> tuple:
    cols, _, _ = _completion_cfg()
    label = plan_doc.item_label("completion_criteria")
    if not cols or not label:
        return ("completion.recovered_axis_block", "blocking", "SKIP",
                "completion_criteria.table.columns / item_label 선언 없음 — 대조 불가(SKIP)")
    if log is None:
        return ("completion.recovered_axis_block", "blocking", "SKIP",
                f"{plan_doc.LOG_NAME} 를 읽지 못함 — 소절이 제 spec 으로 서는지 대조 불가(SKIP)")
    own = _own_body_axes(log)
    rec = [s for s in heads if str(s.get("axis_id")) in own]
    if not rec:
        return ("completion.recovered_axis_block", "blocking", "SKIP",
                "제 대상 spec 의 규범 본문으로 선 레이어 소절 0건 — 대조 대상 없음(SKIP)")
    have, seated = set(), set()
    for s, blk in item_blocks(doc, heads, "completion_criteria"):
        seated.add(s.get("axis_id"))
        if block_tables(doc, blk, cols):
            have.add(s.get("axis_id"))
    want = {s.get("axis_id") for s in rec}
    missing = sorted(want - have)
    if missing:
        # 블록이 없는 경우와, 블록은 있으나 표 머리글이 선언과 달라 검출되지 않는
        # 경우는 수정 대상이 다르다. 후자를 '완료 판정이 없다' 로 적으면 오진이 된다.
        none_at_all = [a for a in missing if a not in seated]
        drifted = [a for a in missing if a in seated]
        parts = []
        if none_at_all:
            parts.append(f"완료 판정 블록 자체가 없는 레이어 {len(none_at_all)}건 — "
                         + " · ".join(f"`{a}`" for a in none_at_all[:6]))
        if drifted:
            parts.append(f"블록은 섰으나 선언 머리글(`{' | '.join(cols)}`)의 표가 없는 "
                         f"레이어 {len(drifted)}건 — "
                         + " · ".join(f"`{a}`" for a in drifted[:6])
                         + " (머리글 불일치는 `completion.table_header`에서 확인한다)")
        return ("completion.recovered_axis_block", "blocking", "FAIL",
                f"제 spec 근거로 섰는데 완료 판정을 읽을 수 없는 레이어 {len(missing)}건 — "
                + " / ".join(parts)
                + " — 근거가 있는데 끝을 못 적었다면 그 레이어는 구현 착수는 되어도 "
                "종료 판정이 안 된다")
    return ("completion.recovered_axis_block", "blocking", "PASS",
            f"제 대상 spec 본문으로 선 레이어 {len({s.get('axis_id') for s in rec})}건 전부 완료 판정 표 보유 "
            f"(recovered {sum(1 for s in heads if s.get('verdict') == planning_common.VERDICT_RECOVERED)}건 중)")


def _completion_tables(doc, heads) -> list:
    cols, _, _ = _completion_cfg()
    out = []
    for s, blk in item_blocks(doc, heads, "completion_criteria"):
        for t in block_tables(doc, blk, cols):
            out.append((s, t))
    return out


def check_completion_header(doc, heads) -> tuple:
    """완료 판정 표의 머리글이 선언과 어긋나면 그 표를 읽는 여섯 검사에서 제외된다.

    `_completion_tables` 는 선언된 열로 **끝나는** 표만 반환한다. 머리글이 한 칸이라도
    다르면 문서에 표가 있어도 0건으로 집계하고, entry_form · failure_paired ·
    both_readings · anchored_to_lane_step · rows_distinguishable · vocab 여섯 검사가
    '대조 대상 없음(SKIP)' 으로 처리한다. 표가 없는 경우(적용 대상 아님)와
    표는 있으나 머리글이 달라 제외된 경우(계약 위반)를 구분한다.
    """
    cid = "completion.table_header"
    cols, _, _ = _completion_cfg()
    label = plan_doc.item_label("completion_criteria")
    if not cols or not label:
        return (cid, "blocking", "SKIP",
                "completion_criteria.table.columns / item_label 선언 없음 — 대조 불가(SKIP)")
    n = len(cols)
    blocks, ok, drift = 0, 0, []
    for s, blk in item_blocks(doc, heads, "completion_criteria"):
        blocks += 1
        for t in plan_doc.tables(blk["body"], blk["line"] + 1):
            got = [str(c) for c in t["columns"]]
            if len(got) >= n and got[len(got) - n:] == cols:
                ok += 1
            else:
                drift.append((t["line"] + 1, s.get("axis_id") or s["title"], got))
    if not blocks:
        return (cid, "blocking", "SKIP",
                f"'{label}' 블록 0건 — 대조 대상 없음(SKIP)")
    if drift:
        return (cid, "blocking", "FAIL",
                f"완료 판정 블록 안인데 선언 머리글로 끝나지 않는 표 {len(drift)}건 — "
                + " · ".join(f"{l}행 `{a}` {g}" for l, a, g in drift[:4])
                + f" — 선언은 `{' | '.join(cols)}` 다. 머리글이 어긋나면 이 표를 읽는 "
                "여섯 검사가 '대조 대상 없음' 으로 비켜가므로, 표를 실었다는 사실만으로는 "
                "완료 판정이 검사된 것이 아니다")
    if not ok:
        return (cid, "blocking", "FAIL",
                f"완료 판정 블록 {blocks}건 어디에도 선언 머리글의 표가 없음 — "
                "블록만 있고 판정 표가 한 건도 없으면 이 표를 읽는 여섯 검사가 "
                "모두 제외되어 검증하지 않은 상태가 성공으로 해석될 수 있다")
    return (cid, "blocking", "PASS",
            f"완료 판정 블록 {blocks}건이 실은 표 {ok}건 전부 선언 머리글 "
            f"`{' | '.join(cols)}` 로 끝남 — 표를 읽는 여섯 검사가 비켜가지 않는다")


def check_completion_entry(doc, heads) -> tuple:
    cols, _, _ = _completion_cfg()
    _, _, dom = _bounds_cfg()
    nr = dom.get("not_recovered", "")
    obs_col = plan_doc.completion_column("observation")
    ev_col = plan_doc.completion_column("evidence")
    if not cols or not obs_col or not ev_col:
        return ("completion.entry_form", "blocking", "SKIP",
                "completion_criteria.table 에 observation_column / evidence_column 선언 없음"
                " — 어느 칸을 볼지 정해지지 않았다(SKIP)")
    tabs = _completion_tables(doc, heads)
    if not tabs:
        return ("completion.entry_form", "blocking", "SKIP",
                "완료 판정 표 0건 — 대조 대상 없음(SKIP)")
    seen, bad = 0, []
    for s, t in tabs:
        for r in t["rows"]:
            seen += 1
            obs, ev = _cell(t, r, obs_col), _cell(t, r, ev_col)
            aid = s.get("axis_id") or s["title"]
            if not obs or plan_doc.UNFILLED_RE.search(obs) or obs == "-":
                bad.append((t["line"] + 1, aid, f"'{obs_col}' 비어 있음"))
            elif nr and obs == nr:
                continue
            elif not plan_doc.INLINE_CODE_RE.findall(ev):
                bad.append((t["line"] + 1, aid, f"'{ev_col}' 에 근거 chunkId 없음"))
    if not seen:
        return ("completion.entry_form", "blocking", "FAIL",
                f"완료 판정 표 {len(tabs)}건에 판정 행 0건 — 머리글만으로는 완료 기준을 제시하지 못한다")
    if bad:
        return ("completion.entry_form", "blocking", "FAIL",
                f"판정할 수 없는 완료 항목 {len(bad)}건 / {seen}건 — "
                + " · ".join(f"{l}행 `{a}` {w}" for l, a, w in bad[:5])
                + f" — 무엇을 보고 판정하는지와 그 근거가 없으면 '완료' 는 합의 불가한 말이 된다")
    return ("completion.entry_form", "blocking", "PASS",
            f"완료 항목 {seen}건에 관찰 대상·근거 형식 위반 없음"
            "(선언된 미회수 관측 표기는 근거 인용 검사 제외)")


def check_completion_vocab(doc, heads) -> tuple:
    cols, readings, outcomes = _completion_cfg()
    rd_col = plan_doc.completion_column("reading")
    oc_col = plan_doc.completion_column("outcome")
    if not rd_col or not oc_col or not readings or not outcomes:
        return ("completion.cell_vocabulary", "blocking", "SKIP",
                "completion_criteria 의 reading/outcome 열 이름 또는 표기 선언 없음 — 대조 불가(SKIP)")
    vals = {v for v in outcomes.values() if v}
    tabs = _completion_tables(doc, heads)
    if not tabs:
        return ("completion.cell_vocabulary", "blocking", "SKIP",
                "완료 판정 표 0건 — 대조 대상 없음(SKIP)")
    seen, bad = 0, []
    for s, t in tabs:
        for r in t["rows"]:
            seen += 1
            aid = s.get("axis_id") or s["title"]
            rd, oc = _cell(t, r, rd_col), _cell(t, r, oc_col)
            if rd not in readings:
                bad.append((t["line"] + 1, aid, f"'{rd_col}'=\"{rd or '(빈칸)'}\""))
            if oc not in vals:
                bad.append((t["line"] + 1, aid, f"'{oc_col}'=\"{oc or '(빈칸)'}\""))
    if bad:
        return ("completion.cell_vocabulary", "blocking", "FAIL",
                f"선언에 없는 낱말이 든 칸 {len(bad)}건 / 행 {seen}건 — "
                + " · ".join(f"{l}행 `{a}` {w}" for l, a, w in bad[:5])
                + f" — 허용은 {sorted(readings)} × {sorted(vals)} — 두 독해와 성공·실패를 "
                "자유 문장으로 쓰면 짝이 맞는지 기계도 사람도 셀 수 없다")
    return ("completion.cell_vocabulary", "blocking", "PASS",
            f"완료 항목 {seen}건 전부 선언된 낱말 {sorted(readings)} × {sorted(vals)}")


def check_completion_failure(doc, heads) -> tuple:
    _, _, outcomes = _completion_cfg()
    succ, fail = outcomes.get("success", ""), outcomes.get("failure", "")
    rd_col = plan_doc.completion_column("reading")
    oc_col = plan_doc.completion_column("outcome")
    if not rd_col or not oc_col or not succ or not fail:
        return ("completion.failure_paired", "blocking", "SKIP",
                "completion_criteria 의 reading/outcome 열 이름 또는 outcome_surface 선언 없음"
                " — 대조 불가(SKIP)")
    per: dict = {}
    for s, t in _completion_tables(doc, heads):
        key = (s["line"], s.get("axis_id") or s["title"])
        for r in t["rows"]:
            per.setdefault(key, []).append((_cell(t, r, rd_col), _cell(t, r, oc_col), t["line"] + 1))
    if not per:
        return ("completion.failure_paired", "blocking", "SKIP",
                "완료 판정 표 0건 — 대조 대상 없음(SKIP)")
    bad = []
    for (line, aid), rows in per.items():
        for rd in {r for r, o, _ in rows if o == succ}:
            if not any(r == rd and o == fail for r, o, _ in rows):
                bad.append((rows[0][2], aid, rd))
    if bad:
        return ("completion.failure_paired", "blocking", "FAIL",
                f"성공만 적고 짝인 실패를 적지 않은 독해 {len(bad)}건 / 소절 {len(per)}건 — "
                + " · ".join(f"{l}행 `{a}` '{rd}'" for l, a, rd in bad[:5])
                + f" — 실패({fail}) 가 없으면 타이머 만료·재시도 소진에서 무엇을 해야 하는지가 "
                "구현자 판단에 맡겨진다")
    return ("completion.failure_paired", "blocking", "PASS",
            f"소절 {len(per)}건 — '{succ}' 를 적은 독해 전부 '{fail}' 짝 보유")


def check_completion_readings(doc, heads) -> tuple:
    _, readings, _ = _completion_cfg()
    rd_col = plan_doc.completion_column("reading")
    if not rd_col or len(readings) < 2:
        return ("completion.both_readings", "blocking", "SKIP",
                "completion_criteria 의 reading 열 이름 또는 두 독해 표기 선언 없음 — 대조 불가(SKIP)")
    per: dict = {}
    for s, t in _completion_tables(doc, heads):
        key = (s["line"], s.get("axis_id") or s["title"])
        per.setdefault(key, set()).update(_cell(t, r, rd_col) for r in t["rows"])
    if not per:
        return ("completion.both_readings", "blocking", "SKIP",
                "완료 판정 표 0건 — 대조 대상 없음(SKIP)")
    bad = [(line, aid, sorted(readings - got)) for (line, aid), got in per.items()
           if readings - got]
    if bad:
        return ("completion.both_readings", "blocking", "FAIL",
                f"한쪽 독해만 적은 소절 {len(bad)}건 / {len(per)}건 — "
                + " · ".join(f"{l}행 `{a}` 빠짐 {m}" for l, a, m in bad[:5])
                + " — 절차가 성공하는 시점과 구현이 끝나는 시점은 서로 다른 질문이고, "
                "하나만 적으면 나머지 하나는 각자 다르게 읽는다")
    return ("completion.both_readings", "blocking", "PASS",
            f"소절 {len(per)}건 전부 두 독해 {sorted(readings)} 보유")


def _step_number(value: str) -> int | None:
    """10진 정수로 읽히는 단계 번호. 위첨자·변환 한도 초과는 유효 번호로 세지 않는다."""
    if value.isdecimal():
        try:
            return int(value)
        except ValueError:
            pass
    return None


def _lane_steps(doc) -> dict:
    """갈래별 단계 표에 있는 단계 번호 집합을 반환한다. 열 이름은 절차 선언에서 읽는다."""
    cols = [str(c) for c in ((plan_doc.procedure_order().get("step_table") or {}).get("columns") or [])]
    num_col = plan_doc.step_column("number")
    if not cols or not num_col:
        return {}
    out = {}
    for ln in plan_doc.lane_sections(doc):
        h = ln["head"]
        nums = set()
        for t in plan_doc.tables(doc.lines[h["line"]:h["end"]], h["line"]):
            if [c.strip() for c in t["columns"]] != cols:
                continue
            for r in t["rows"]:
                v = _cell(t, r, num_col).strip()
                number = _step_number(v)
                if number is not None:
                    nums.add(number)
        out[ln["name"]] = nums
    return out


def check_completion_anchor(doc, heads) -> tuple:
    """완료 판정 행의 갈래·단계 연결이 실제 단계 표를 가리키는지 검사한다.

    필수 연결 여부와 구분자는 completion_criteria 선언에서 읽는다."""
    cid = "completion.anchored_to_lane_step"
    tbl = (plan_doc.completion_criteria().get("table") or {})
    anc_col = plan_doc.completion_column("anchor")
    rd_col = plan_doc.completion_column("reading")
    absent = plan_doc.completion_anchor_absent()
    sep = str(tbl.get("anchor_separator") or "")
    surf = (tbl.get("reading_surface") or {})
    need = {str(surf.get(k) or k) for k in (tbl.get("anchor_required_readings") or [])}
    if not anc_col or not rd_col or not absent or not sep or not need:
        return (cid, "blocking", "SKIP",
                "completion_criteria.table 의 연결 열·구분자·의무 독해 선언 없음 — 대조 불가(SKIP)")
    tabs = _completion_tables(doc, heads)
    if not tabs:
        return (cid, "blocking", "SKIP", "완료 판정 표 0건 — 대조 대상 없음(SKIP)")
    lanes = _lane_steps(doc)
    if not lanes:
        return (cid, "blocking", "FAIL",
                "절차 단계가 적힌 절을 찾지 못함 — 절 제목과 단계 표의 형식을 선언과 대조한다")
    bound, bad = 0, []
    for s, t in tabs:
        for r in t["rows"]:
            aid = s.get("axis_id") or s["title"]
            line = t["line"] + 1
            cell, rd = _cell(t, r, anc_col).strip(), _cell(t, r, rd_col).strip()
            if cell == absent:
                if rd in need:
                    bad.append((line, aid, f"'{rd}' 독해인데 '{absent}'"))
                continue
            if not cell:
                bad.append((line, aid, f"'{anc_col}' 빈칸"))
                continue
            name, _, steps = cell.partition(sep)
            name = name.strip()
            if name not in lanes:
                bad.append((line, aid, f"갈래 '{name}' 없음"))
                continue
            nums = [x.strip() for x in steps.split(",") if x.strip()]
            if not nums:
                bad.append((line, aid, f"'{name}' 의 단계 번호 없음"))
                continue
            miss = [n for n in nums if (number := _step_number(n)) is None or number not in lanes[name]]
            if miss:
                bad.append((line, aid, f"'{name}' 에 없는 단계 {miss}"))
                continue
            bound += 1
    if bad:
        return (cid, "blocking", "FAIL",
                f"연결을 확인할 수 없는 완료 판정 {len(bad)}건 — "
                + " · ".join(f"{l}행 `{a}` {w}" for l, a, w in bad[:5])
                + " — 연결 없는 판정은 준비·실행·복구 중 어느 시점을 말하는지 본문만으로 "
                "알 수 없다")
    if not bound:
        return (cid, "blocking", "FAIL",
                f"모든 완료 판정 행의 연결 값이 '{absent}'임 — 각 행에 연결할 절차와 단계 번호를 기록한다")
    return (cid, "blocking", "PASS",
            f"완료 판정 {bound}건이 갈래 {len(lanes)}종의 실제 단계 번호로 되짚어짐")


def _lane_evidence(doc) -> dict:
    """갈래별 단계 표의 근거 열에서 chunkId 집합을 수집한다. 열 이름은 절차 선언에서 읽는다."""
    st = (plan_doc.procedure_order().get("step_table") or {})
    cols = [str(c) for c in (st.get("columns") or [])]
    ev_col = plan_doc.step_column("evidence")
    if not cols or not ev_col:
        return {}
    out = {}
    for ln in plan_doc.lane_sections(doc):
        h = ln["head"]
        cids = set()
        for t in plan_doc.tables(doc.lines[h["line"]:h["end"]], h["line"]):
            if [c.strip() for c in t["columns"]] != cols:
                continue
            for r in t["rows"]:
                cids.update(c.strip() for c in
                            plan_doc.INLINE_CODE_RE.findall(_cell(t, r, ev_col)) if c.strip())
        out[ln["name"]] = cids
    return out


def check_completion_anchor_discriminated(doc, heads) -> tuple:
    """완료 판정 행의 chunkId가 연결한 갈래의 단계 표에서만 사용되는지 대조한다.

    갈래별 단계 표의 chunkId 집합과 완료 판정 표의 연결·근거 열을 비교한다. 알려진
    chunkId 중 연결한 갈래에서만 사용하는 ID가 하나라도 있으면 해당 행을 허용한다.
    그런 ID가 없으면 다른 갈래와 공유하는 경우와 연결한 갈래에 없는 경우를 FAIL로
    보고한다. 단계 표에 없는 인용만 있는 행은 별도로 세며 이 대조에서 판정하지 않는다.

    선언·단계 근거·완료 표·대조 가능한 행이 없으면 SKIP이다. 결과는 advisory이며,
    산출물 안의 두 표를 비교한다. corpus 본문의 의미나 연결의 정당성을 판정하지 않는다."""
    cid = "completion.anchor_lane_discriminated"
    tbl = (plan_doc.completion_criteria().get("table") or {})
    anc_col = plan_doc.completion_column("anchor")
    ev_col = plan_doc.completion_column("evidence")
    absent = plan_doc.completion_anchor_absent()
    sep = str(tbl.get("anchor_separator") or "")
    if not anc_col or not ev_col or not absent or not sep:
        return (cid, "advisory", "SKIP",
                "completion_criteria.table 의 연결·근거 열 또는 구분자 선언 없음 — 대조 불가(SKIP)")
    lane_ev = _lane_evidence(doc)
    if not lane_ev:
        return (cid, "advisory", "SKIP",
                "갈래별 단계 근거를 하나도 모으지 못함 — 가를 자리가 없다(SKIP)")
    owner: dict = {}
    for lane, cids in lane_ev.items():
        for c in cids:
            owner.setdefault(c, set()).add(lane)
    if not owner:
        return (cid, "advisory", "SKIP", "단계 표 근거 칸의 chunkId 0건 — 가를 자리가 없다(SKIP)")
    tabs = _completion_tables(doc, heads)
    if not tabs:
        return (cid, "advisory", "SKIP", "완료 판정 표 0건 — 대조 대상 없음(SKIP)")
    anchored, outside, hits = 0, 0, []
    for s, t in tabs:
        for r in t["rows"]:
            a = _cell(t, r, anc_col).strip()
            if not a or a == absent:
                continue
            lane = a.partition(sep)[0].strip()
            if lane not in lane_ev:
                continue
            anchored += 1
            known = [c.strip() for c in plan_doc.INLINE_CODE_RE.findall(_cell(t, r, ev_col))
                     if c.strip() in owner]
            if not known:
                outside += 1
                continue
            if any(owner[c] == {lane} for c in known):
                continue
            spread = set().union(*(owner[c] for c in known))
            hits.append((t["line"] + 1, s.get("axis_id") or s["title"], lane,
                         sorted(spread - {lane})[:2], known[0], lane in spread))
    tail = (f" · 단계 표에 없는 인용만 포함한 행 {outside}건은 이 검사로 판정하지 않는다"
            if outside else "")
    if not anchored:
        return (cid, "advisory", "SKIP", "갈래에 연결된 완료 판정 행 0건 — 대조 대상 없음(SKIP)")
    if hits:
        shared = sum(1 for h in hits if h[5])
        return (cid, "advisory", "FAIL",
                f"연결 {anchored}건 중 인용 근거로 연결한 절차를 구분할 수 없는 행 {len(hits)}건"
                f"(다른 절차와 공유하는 인용 {shared} · 연결한 절차에 없는 인용 "
                f"{len(hits) - shared}) — "
                + " · ".join(f"{l}행 `{a}`의 연결 절차는 '{ln[:22]}'이지만 `{c}` 인용은 '{o[0][:22]}'에서 사용한다"
                             for l, a, ln, o, c, _sh in hits[:3] if o)
                + " — 다른 절차의 근거와 구분할 수 있는 인용을 확인한다" + tail)
    if anchored == outside:
        return (cid, "advisory", "SKIP", "대조 가능한 완료 판정 행 0건 — 대상 밖 인용만 존재" + tail)
    return (cid, "advisory", "PASS",
            f"연결 {anchored}건 중 대조 가능한 {anchored - outside}건이 "
            "연결한 절차에서만 사용하는 인용을 하나 이상 포함" + tail)


def check_completion_distinct(doc, heads) -> tuple:
    """완료 판정 문구의 중복을 같은 축 내부와 축 사이에서 검사한다.

    중복된 행은 연결된 갈래와 단계가 실제로 다른지 검토할 대상이다."""
    cid = "completion.rows_distinguishable"
    rd_col = plan_doc.completion_column("reading")
    oc_col = plan_doc.completion_column("outcome")
    obs_col = plan_doc.completion_column("observation")
    anc_col = plan_doc.completion_column("anchor")
    if not (rd_col and oc_col and obs_col and anc_col):
        return (cid, "blocking", "SKIP",
                "completion_criteria.table 의 역할 열 선언 부족 — 대조 불가(SKIP)")
    tabs = _completion_tables(doc, heads)
    if not tabs:
        return (cid, "blocking", "SKIP", "완료 판정 표 0건 — 대조 대상 없음(SKIP)")
    seen: dict = {}
    for s, t in tabs:
        for r in t["rows"]:
            aid = s.get("axis_id") or s["title"]
            key = (_cell(t, r, rd_col).strip(), _cell(t, r, oc_col).strip(),
                   " ".join(_cell(t, r, obs_col).split()),
                   " ".join(_cell(t, r, anc_col).split()))
            seen.setdefault(key, []).append((t["line"] + 1, aid))
    dup = {k: v for k, v in seen.items() if len(v) > 1}
    if dup:
        head = " · ".join(f"'{k[2][:24]}' → {sorted(a for _l, a in v)}"
                          for k, v in list(dup.items())[:4])
        return (cid, "blocking", "FAIL",
                f"판정이 같은 행 {len(dup)}종 / 행 {sum(len(v) for v in seen.values())}건"
                f" — {head} — 연결된 갈래·단계가 정말 같다면 행을 합친다")
    return (cid, "blocking", "PASS",
            f"완료 판정 {sum(len(v) for v in seen.values())}건 전부 "
            f"(독해 · 판정 · 관측 · 연결) 조합이 서로 겹치지 않음(같은 축 안도 포함)")


# ---------------------------------------------------------------------------
# 케이스 단위 실행
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# 검사 — 무엇으로 하는가
# ---------------------------------------------------------------------------

def check_artifact_linkage(doc, log, *, bodies: dict | None = None) -> tuple:
    """아티팩트 표의 이름을 같은 단계 번호의 근거 청크 본문에서 대조한다.

    전달받은 bodies 또는 _load_bodies의 본문에 식별자 경계·대소문자 규칙과 release
    접미사 정규화를 적용한다. 단계 표에 없는 번호, 만들 수 없는 이름 패턴, 읽은 근거에서
    찾지 못한 이름은 FAIL이다. 본문 없는 칸은 미대조로 집계하며 대조 성공이 0건이면
    SKIP다. 이름의 정의 위치는 별도 검사 대상이다."""
    name = "artifact.linked_in_step_evidence"
    if not plan_doc.artifact_kinds():
        return (name, "blocking", "SKIP",
                "control_artifact_map.artifact_kinds 선언 없음 — 셀 자리가 정해지지 않는다(SKIP)")
    entries = plan_doc.artifact_tables(doc)
    if not entries:
        return (name, "blocking", "SKIP",
                "제어 아티팩트 표 0건 — 대조 대상 없음(SKIP)")
    case_id = str((log or {}).get("case_id") or "")
    if bodies is None:
        bodies = _load_bodies(case_id)
    if not bodies:
        return (name, "blocking", "SKIP",
                f"회수 본문 기록({BODIES_NAME}) 부재 — 합성 입력을 대신 읽지 않는다(SKIP)")

    cells = [c for e in entries for c in plan_doc.artifact_cells(e)]
    if not cells:
        return (name, "blocking", "SKIP",
                f"표 {len(entries)}건이 싣는 이름 0건 — 대조 대상 없음(SKIP)")

    ok, uncontrasted, bad, orphan = 0, [], [], []
    for c in cells:
        if not c["has_step"]:
            orphan.append((c["line"], c["number"], c["name"]))
            continue
        rx = plan_doc.artifact_name_re(plan_doc.artifact_match_key(c["name"]), c["kind"])
        if rx is None:
            bad.append((c["number"], c["name"], "대조 꼴을 세우지 못함"))
            continue
        seen = [i for i in c["step_ids"] if i in bodies]
        if not seen:
            uncontrasted.append((c["number"], c["name"]))
            continue
        if any(rx.search(e["body"]) for i in seen for e in bodies[i]):
            ok += 1
        else:
            bad.append((c["number"], c["name"], f"`{seen[0]}` 외 {len(seen) - 1}건"))

    tallies = (f"칸 {len(cells)} · 연결 확인 {ok} · 미대조 {len(uncontrasted)}"
               + (f" · 단계 표에 없는 번호 {len(orphan)}" if orphan else ""))
    if orphan:
        return (name, "blocking", "FAIL",
                f"단계 표에 같은 번호 행이 없는 아티팩트 행 {len(orphan)}건 — "
                + " · ".join(f"{l}행 #{n} `{nm}`" for l, n, nm in orphan[:5])
                + f" — 번호가 두 표를 잇는 계약이 깨지면 되짚을 자리가 없다 ({tallies})")
    if bad:
        return (name, "blocking", "FAIL",
                f"단계 근거 본문에서 확인되지 않는 이름 {len(bad)}건 / {len(cells)}건 — "
                + " · ".join(f"#{n} `{nm}` ← {why}" for n, nm, why in bad[:5])
                + f" — 원문에 없는 이름은 해당 인용 원문을 추적할 수 없게 한다 ({tallies})")
    if ok == 0:
        return (name, "blocking", "SKIP",
                f"칸 {len(cells)}건 중 근거 본문이 회수 기록에 있는 칸 0건 — "
                f"대조 대상 0건은 통과가 아니다 ({tallies})")
    return (name, "blocking", "PASS",
            f"제어 아티팩트 표 {len(entries)}건의 칸 {len(cells)}건 중 연결이 근거 본문에서 "
            f"확인된 것 {ok}건({tallies}) — 원문에 서지 않는 이름 0")


def _validate_log(log) -> None:
    """이 게이트가 순회하는 기록 필드의 타입을 확인한다. 생략된 선택 필드는 허용한다."""
    if not isinstance(log, dict):
        raise ValueError("회수 기록의 최상위 값은 객체여야 함")
    if "case_id" in log and not isinstance(log["case_id"], str):
        raise ValueError("case_id는 문자열이어야 함")

    def records(obj, key):
        rows = obj.get(key, [])
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError(f"{key}는 객체 목록이어야 함")
        return rows

    def strings(obj, *keys):
        for key in keys:
            if key in obj and obj[key] is not None and not isinstance(obj[key], str):
                raise ValueError(f"{key}는 문자열이어야 함")

    for entry in records(log, "axes"):
        strings(entry, "axis_id")
        if "specs" in entry and (not isinstance(entry["specs"], list)
                                 or any(not isinstance(spec, str) for spec in entry["specs"])):
            raise ValueError("specs는 문자열 목록이어야 함")
        for probe in records(entry, "probes"):
            strings(probe, "query", "collection", "kind")
            for hit in records(probe, "hits"):
                strings(hit, "spec")
    for probe in records(log, "bounds_probes"):
        strings(probe, "query")


def check_case(case_dir: Path) -> list:
    rows = []
    plan_path = case_dir / plan_doc.PLAN_NAME
    if not plan_path.is_file():
        rows.append(("artifact.plan_doc", "blocking", "FAIL", f"산출물 부재: {_rel(plan_path)}"))
        return rows
    try:
        doc = plan_doc.Doc(plan_path.read_text(encoding="utf-8"), plan_path)
    except (OSError, UnicodeError) as e:
        rows.append(("artifact.plan_doc", "blocking", "FAIL", f"산출물을 열지 못함: {e}"))
        return rows
    log = None
    log_path = case_dir / plan_doc.LOG_NAME
    try:
        if _optional_input_file(log_path):
            log = json.loads(log_path.read_text(encoding="utf-8"))
            _validate_log(log)
        bodies = _load_bodies(str((log or {}).get("case_id") or ""))
    except (OSError, ValueError) as e:
        return [("artifact.case_inputs", "blocking", "FAIL", f"회수 기록·본문 캐시 입력 오류: {e}")]
    heads = axis_heads(doc)
    rows.append(("artifact.plan_doc", "blocking", "PASS",
                 f"{_rel(plan_path)} 레이어 소절 {len(heads)}건"
                 + ("" if log is not None else f" · {plan_doc.LOG_NAME} 읽기 실패/부재")))
    rows.append(("artifact.case_inputs", "blocking", "PASS",
                 "존재하는 회수 기록·본문 캐시의 읽기·형식 확인 완료"
                 + (f" · 본문 키 {len(bodies)}개" if bodies else " · 대조용 본문 없음")))

    attribution = _attribution_walk(doc, heads, log, bodies=bodies)
    rows.append(check_actor_present(doc, heads))
    rows.append(check_actor_vocabulary(doc, heads))
    rows.append(check_actor_axis(doc, heads, log, bodies=bodies))
    rows.append(check_actor_cue(doc, heads, log, attribution=attribution))
    rows.append(check_actor_uncontrasted(doc, heads, log, attribution=attribution))
    rows.append(check_bounds_form(doc, heads))
    rows.append(check_bounds_domain(doc, heads))
    rows.append(check_bounds_probe(doc, heads, log))
    rows.append(check_completion_block(doc, heads, log))
    rows.append(check_completion_header(doc, heads))
    rows.append(check_completion_entry(doc, heads))
    rows.append(check_completion_failure(doc, heads))
    rows.append(check_completion_readings(doc, heads))
    rows.append(check_completion_anchor(doc, heads))
    rows.append(check_completion_anchor_discriminated(doc, heads))
    rows.append(check_completion_distinct(doc, heads))
    rows.append(check_completion_vocab(doc, heads))
    rows.append(check_artifact_linkage(doc, log, bodies=bodies))
    return rows


# ---------------------------------------------------------------------------
# 러너
# ---------------------------------------------------------------------------

# 입력 경로의 하위 디렉터리에서 계약 파일을 찾으며, 계약 파일이 하나라도 있으면 케이스로 선택한다.
# 계약 파일이 없으면 더 아래를 탐색하고, 그곳에도 케이스가 없으면 해당 하위 디렉터리를 반환한다.
# 계약 파일의 내용이 손상되었거나 누락된 경우도 선택 대상에 포함하여 각 게이트에서 검사한다.
_walk_cases = planning_common.walk_case_dirs

def iter_cases(case_dir: str | None) -> list:
    if case_dir:
        p = Path(case_dir)
        if not p.is_absolute():
            p = (CASES_ROOT / case_dir) if not p.exists() else p.resolve()
        return [p]
    if not CASES_ROOT.is_dir():
        return []
    return _walk_cases(CASES_ROOT)


def _rel(p: Path) -> str:
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def adjudicated(case_rows: list) -> int:
    return sum(1 for check, tier, status, _ in case_rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning 산출물 판정 가능성 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_decidability v{__version__} ===")
    print(f"선언 SoT : {_rel(planning_common.AXIS_MAP_PATH)}")
    print(f"케이스   : {_rel(CASES_ROOT)}")

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking  (전체) — 검사 대상 없음(SKIP): "
              f"{_rel(CASES_ROOT)} 가 없거나 케이스 디렉토리 0건. "
              f"이 실행은 아무것도 검증하지 않았다(무결성 근거 아님).")
        print("\n[요약] 케이스 0건 / 검사 0건 — 검사 대상 없음(SKIP), exit 0")
        return 0

    rows: list = []
    for cd in cases:
        if not cd.is_dir():
            print(f"[FAIL] blocking  {cd.name}/artifact.case_dir — 디렉토리 부재: {cd}")
            rows.append(("blocking", "FAIL"))
            continue
        label = planning_common.case_label(cd)
        print(f"\n--- case: {label} ---")
        case_rows = check_case(cd)
        case_rows.insert(0, planning_common.name_resolution_row(cd))
        for check, tier, status, detail in case_rows:
            print(f"[{status}] {tier:<8s} {label}/{check} — {detail}")
            rows.append((tier, status))
        has_fail = any(t == "blocking" and s == "FAIL" for _, t, s, _ in case_rows)
        if not has_fail and not adjudicated(case_rows):
            n_blocking = sum(1 for _, t, _, _ in case_rows if t == "blocking")
            print(f"[FAIL] blocking  {label}/case.nothing_adjudicated — "
                  f"blocking 검사 {n_blocking}건이 전부 SKIP 이거나 산출물 존재 확인뿐 — "
                  f"이 케이스는 아무것도 검증되지 않았다. 무검증은 통과가 아니다.")
            rows.append(("blocking", "FAIL"))

    blocking_fail = sum(1 for t, s in rows if t == "blocking" and s == "FAIL")
    adv_fail = sum(1 for t, s in rows if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 케이스 {len(cases)}건 / 검사 {len(rows)}건 — "
          f"PASS {sum(1 for _, s in rows if s == 'PASS')}, "
          f"FAIL {blocking_fail + adv_fail} (blocking {blocking_fail} / advisory {adv_fail}), "
          f"SKIP {sum(1 for _, s in rows if s == 'SKIP')}")
    if blocking_fail:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {blocking_fail}건, exit 1")
    return 1 if blocking_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
