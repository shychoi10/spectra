#!/usr/bin/env python3
"""Step 6 — 케이스 산출물 합성. retrieval_log.json과 범위·계획·근거 원장 생성.

이 모듈은 **새 회수를 하지 않는다**. Step 0~5b 가 남긴 로그만 읽어서
`docs/capability/feature-planning/cases/<CASE>/` 의 계약 4파일을 만든다.

- `00_feature_scope.md` — 다루는 범위(feature 특정 근거 · release 범위 · 답할 수 있는 범위 · 시드 검증)
- `01_feature_plan.md` — 역할 챕터(단말 · 망 · 검증) 안에 레이어 소절(첫머리 근거 상태 + 일곱 항목)
- `02_evidence_ledger.md` — 주장 ↔ 근거 원장(chunk · graph · web 열 분리)
- `retrieval_log.json` — 기계 기록(스키마 그대로)

판단이 필요한 서술(레이어가 해야 하는 동작 · 제약값 양끝 · 완료 판정 · 구현 전제)은
코드가 지어내지 않는다. 자리를 PENDING 마커로 남기고 합성 주체가 근거를 읽고 채운다. `--close`
는 마커가 남아 있으면 닫지 않는다.

직렬화 절단은 임의 수치를 쓰지 않는다. hit 절단 상한은 축 지도
`retrieval.fanout_rules.release_variants` 가 선언한 유효 top 값을 파싱해서 쓰고,
잘라낸 몫은 건수·사유·원본 경로·sha256 으로 `truncation` 에 남긴다(무기록 드롭 금지).

corpus 밖 표기 어휘는 경계 게이트의 선언(`check_feature_corpus_boundary.NON_CORPUS_RE`)
을 그대로 가져다 자가점검에 쓴다 — 표기 어휘를 두 벌로 두면 산출물과 게이트가 갈린다.

## Changelog
- 1.29.0: 현행 판본 계약 확인. schema_version 4의 회수 기록과 범위·본문·원장을 생성한다.
  본문 표·서술 인용의 합집합을 원장으로 연결하며, 같은 chunkId의 컬렉션·본문이 모호하면
  명시한 used 회수 기록과 본문 SHA256을 대조한다. 이 항목은 현행 계약 요약이다.
"""
from __future__ import annotations

__version__ = "1.29.0"

import argparse
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

import planning_common
from planning_common import (PROJECT_ROOT, ANSWER_PIPELINE, log_dir, sha256_bytes,
                    sha256_file, write_json)

import spec_registry  # noqa: E402  (common 이 answer_pipeline 경로를 sys.path 에 넣어 둔다)

import check_feature_corpus_boundary as boundary_gate  # noqa: E402
import layer_sweep  # noqa: E402
import plan_doc  # noqa: E402  (원장 표 계약의 단일 출처)
import plan_split  # noqa: E402  (본문 생성 후 섹션별 읽기 뷰도 생성)
import release_registry  # noqa: E402  (식별자 이름이 싣고 있는 release 의 단일 출처)

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
SCOPE_NAME = "00_feature_scope.md"
PLAN_NAME = "01_feature_plan.md"
LEDGER_NAME = "02_evidence_ledger.md"
LOG_NAME = "retrieval_log.json"
LOG_SCHEMA_VERSION = 4
SYNTHESIS_NAME = "synthesis.json"
SYNTHESIS_SCHEMA_VERSION = "2.0"

# 합성 주체가 채워야 하는 자리. 코드는 근거를 나열만 하고 서술을 지어내지 않는다.
PENDING = "〔합성 대기〕"

STEP_FILES = {
    "step0": ("step0_feature_resolve.json", "feature_resolve.py"),
    "step1": ("step1_layer_sweep.json", "layer_sweep.py"),
    "step2": ("step2_cross_layer_join.json", "cross_layer_join.py"),
    "step3": ("step3_wi_activity.json", "wi_activity.py"),
    "step4": ("step4_study_web.json", "study_web.py"),
    "step5": ("step5_bounds_probe.json", "bounds_probe.py"),
    "step5b": ("step5_definition_sites.json", "definition_sites.py"),
}
BODIES_FILE = planning_common.BODIES_NAME

_TOP_RE = re.compile(r"top\s*[≥>=]+\s*(\d+)")
# 서술 안의 백틱 토큰. chunkId 판정은 이 패턴이 아니라 로그의 실제 chunkId 집합이 한다.
_TICK_RE = re.compile(r"`([^`\n]+)`")
_BARE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\-]*")


def load_synthesis(case_dir: Path, case_id: str) -> dict:
    """합성 입력 synthesis.json을 읽고 case_id와 schema_version을 확인한다. 파일이 없으면 빈 dict를 반환한다."""
    p = case_dir / SYNTHESIS_NAME
    if not p.is_file():
        return {}
    doc = json.loads(p.read_text(encoding="utf-8"))
    got = str(doc.get("case_id") or "")
    if got != case_id:
        raise SystemExit(f"{p} case_id={got!r} — 이 케이스({case_id!r})의 지속층이 아니다")
    ver = str(doc.get("schema_version") or "")
    if ver != SYNTHESIS_SCHEMA_VERSION:
        raise SystemExit(f"{p} schema_version={ver!r} — 지원 {SYNTHESIS_SCHEMA_VERSION!r}")
    return doc


def _synth_block(synth: dict, aid: str, key: str) -> list:
    """레이어 하나의 산문 블록. 지속층에 없으면 빈 리스트 — 호출부가 PENDING 을 남긴다."""
    block = ((synth.get("axes") or {}).get(aid) or {}).get(key) or []
    if isinstance(block, str):
        block = [block]
    return [str(x) for x in block]


def _synth_rows(synth: dict, aid: str, key: str) -> list:
    """레이어 하나의 구조화 블록(행위 항목 · 제약값 · 완료 판정). 행은 dict 여야 한다.

    산문 블록과 달리 이쪽은 렌더러가 칸으로 쪼개므로, 문자열 항목은
    결과에서 제외한다 — 어긋남은 게이트가 결손으로 잡는다.
    """
    block = ((synth.get("axes") or {}).get(aid) or {}).get(key) or []
    return [r for r in block if isinstance(r, dict)]


def effective_top() -> int:
    """축 지도가 선언한 유효 top 값. 코드에 상한을 새로 만들지 않는다."""
    rules = (planning_common.load_axis_map().get("retrieval") or {}).get("fanout_rules") or {}
    text = str(rules.get("release_variants") or "")
    m = _TOP_RE.search(text)
    if not m:
        raise ValueError("축 지도 retrieval.fanout_rules.release_variants 에서 유효 top 값을 읽지 못함")
    return int(m.group(1))


def exchange_means() -> dict:
    """선언된 교환 수단을 {axis_id: [{id, direction}, ...]} 형식으로 반환한다.

    축 하나에 선언된 여러 수단과 각 방향을 목록으로 보존한다."""
    out: dict = {}
    for e in planning_common.load_axis_map().get("exchange_means") or []:
        out.setdefault(e["axis"], []).append({"id": e["id"], "direction": e.get("direction", "")})
    return out


def procedure_order() -> dict:
    """절차 순서를 어느 축에서 읽는지의 선언. 코드가 축 리터럴을 갖지 않는다."""
    d = planning_common.load_axis_map().get("procedure_order") or {}
    if not d.get("sources"):
        raise ValueError("축 지도 procedure_order.sources 미선언 — 순서 근거 축을 코드가 고르지 않는다")
    return d


@lru_cache(maxsize=1)
def _axis_map() -> dict:
    """축 지도 1회 적재. 아래 접근자들이 렌더 루프 안에서 반복 호출되기 때문이다."""
    return planning_common.load_axis_map()


def document_skeleton() -> dict:
    """산출물 챕터 골격. 챕터 구성·순서·블록 목록을 코드가 갖지 않고 선언에서 읽는다."""
    d = _axis_map().get("document_skeleton") or {}
    if not d.get("chapters"):
        raise ValueError("축 지도 document_skeleton.chapters 미선언 — 챕터 구성을 코드가 고르지 않는다")
    return d


def normative_actors() -> dict:
    """규범적 주체 정본 — {surface: 선언}. 태그 어휘와 역할 귀속이 여기서만 나온다."""
    d = _axis_map().get("normative_actors") or {}
    rows = d.get("actors") if isinstance(d, dict) else d
    out = {str(a["surface"]): a for a in (rows or [])}
    if not out:
        raise ValueError("축 지도 normative_actors.actors 미선언 — 주체 어휘를 코드가 만들지 않는다")
    return out


def owner_groups() -> dict:
    """담당 그룹을 id별로 읽고 소속 주체의 owning_axes 합집합으로 소유 축을 계산한다."""
    d = _axis_map().get("owner_groups") or {}
    rows = d.get("groups") or []
    if not rows:
        raise ValueError("축 지도 owner_groups.groups 미선언 — 담당 축을 코드가 만들지 않는다")
    by_id = {str(a.get("id")): a for a in normative_actors().values()}
    out = {}
    for g in sorted(rows, key=lambda x: x.get("order") or 0):
        gid = str(g["id"])
        axes, surfaces, generic = [], [], []
        for aid in (g.get("actors") or []):
            a = by_id.get(str(aid))
            if a is None:
                raise ValueError(f"담당 그룹 `{gid}` 이 선언에 없는 주체 `{aid}` 를 든다 — "
                                 "normative_actors 와 owner_groups 가 갈렸다")
            surfaces.append(str(a.get("surface")))
            if "*" in [str(x) for x in (a.get("axes") or [])]:
                generic.append(str(a.get("surface")))
            for ax in (a.get("owning_axes") or []):
                if str(ax) not in axes:
                    axes.append(str(ax))
        out[gid] = dict(g, owning_axes=axes, actor_surfaces=surfaces, generic_surfaces=generic)
    fb = str(d.get("fallback") or "")
    if fb and fb not in out:
        raise ValueError(f"owner_groups.fallback `{fb}` 이 그룹 목록에 없다")
    return out


def owner_fallback() -> str:
    fb = str((_axis_map().get("owner_groups") or {}).get("fallback") or "")
    if not fb:
        raise ValueError("축 지도 owner_groups.fallback 미선언 — 소유 없는 축의 행선을 코드가 고르지 않는다")
    return fb


def judgments() -> dict:
    """판정 선언. 판정의 종류·열·판정어·도출 규칙을 코드가 갖지 않는다."""
    d = _axis_map().get("judgments") or {}
    if not d.get("kinds"):
        raise ValueError("축 지도 judgments.kinds 미선언 — 판정 종류를 코드가 만들지 않는다")
    return d


def judgment_kind(kid: str) -> dict:
    for k in judgments()["kinds"]:
        if str(k.get("id")) == kid:
            return k
    raise ValueError(f"축 지도 judgments.kinds 에 `{kid}` 미선언 — 판정을 코드가 짓지 않는다")


def audience_vocabulary() -> dict:
    """독자 어휘 선언. 금지어와 그 대체 표기, 판정의 독자 표기가 들어 있다."""
    return _axis_map().get("audience_vocabulary") or {}


def _token_surface(key: str) -> dict:
    """선언된 기계 토큰을 독자 표기에 대응시킨다. 빈 표기는 제외하고 dict가 아니면 빈 dict를 반환한다."""
    d = audience_vocabulary().get(key) or {}
    return {str(k): str(v).strip() for k, v in d.items() if str(v).strip()} \
        if isinstance(d, dict) else {}


def _machine_surface(key: str, tok: str) -> str:
    """선언된 독자 표기를 반환한다. 어휘 사전이나 해당 토큰의 표기가 없으면 ValueError를 발생시킨다."""
    surf = _token_surface(key)
    if not surf:
        raise ValueError(f"축 지도 audience_vocabulary.{key} 미선언 — 표기를 코드가 짓지 않는다")
    out = surf.get(str(tok))
    if not out:
        raise ValueError(f"`{tok}` 의 독자 표기가 audience_vocabulary.{key} 에 없다 — "
                         "선언에 올린다(렌더러가 임의 표기를 짓지 않는다)")
    return out


def _census_display() -> dict:
    """결손 census 의 지면 계약(열 이름 · 붙임말). 렌더러와 게이트가 같은 선언을 읽는다."""
    return planning_common.census_display()


def _census_groups(rows) -> list:
    """census 행을 (spec, collection) 으로 합친 묶음. 합치는 규칙은 planning_common 이 정본이다."""
    return planning_common.census_groups(rows)


def _census_partial(a: dict) -> bool:
    """이 축의 census 가 기록에 대표 행만 남았는가.

    absent 축은 전수를 그대로 싣지만 그 밖의 축은 (collection, spec) 당 한 행으로 줄여
    싣는다. 줄어든 census 로 전수 표기를 쓰면 세지 않은 어휘 종수가 센 것처럼 읽힌다.
    """
    return int((a.get("serialized") or {}).get("census_omitted") or 0) > 0


def _census_claims(rows, partial: bool = False) -> str:
    """합친 census 를 선언된 표기로 잇는다. 자르지 않는다 — 결손 주장의 근거 전량이다."""
    return planning_common.census_claims(rows, partial=partial)


def _ledger_table(name: str) -> dict:
    """원장 표 한 종의 계약(열 이름 · 정렬). 렌더러와 게이트가 같은 선언을 읽는다."""
    return plan_doc.ledger_table(name)


def _ledger_placeholder(key: str) -> str:
    """인용을 만들지 못한 항목에 사용할 선언 문구를 반환한다. 선언이 없으면 중단한다."""
    v = plan_doc.ledger_placeholder().get(key)
    if not v:
        raise ValueError(f"원장 placeholder `{key}` 미선언 — evidence_ledger.placeholder 에 올린다")
    return v


def _gap_surfaces() -> dict:
    return _token_surface("gap_surface")


def _gap_status_surfaces() -> dict:
    return _token_surface("gap_status_surface")


def verdict_surface() -> dict:
    """기계 판정값 → 독자 표기. 기계 토큰은 retrieval_log.json 에만 남는다."""
    d = audience_vocabulary().get("verdict_surface") or {}
    if not d:
        raise ValueError("축 지도 audience_vocabulary.verdict_surface 미선언 — "
                         "판정 표기를 코드가 짓지 않는다")
    return d


def lane_surface() -> dict:
    """검색 어휘 갈래 id별 독자 표기를 읽는다. 선언이 없으면 ValueError를 발생시킨다."""
    d = audience_vocabulary().get("lane_surface") or {}
    if not d:
        raise ValueError("축 지도 audience_vocabulary.lane_surface 미선언 — "
                         "갈래 표기를 코드가 짓지 않는다")
    return d


def release_attribution() -> dict:
    """release 귀속 규칙 — chunkId 접사와 기본/확장 서술 의무."""
    return _axis_map().get("release_attribution") or {}


def constraint_bounds() -> dict:
    """제약값 표의 열 구성과 닫힌 어휘. 빈 칸을 만들지 않기 위한 선언."""
    return _axis_map().get("constraint_bounds") or {}


def completion_criteria() -> dict:
    """완료 판정의 표 구성과 성공·실패 작성 조건을 선언에서 읽는다."""
    return _axis_map().get("completion_criteria") or {}


def procedure_lanes_doctrine() -> dict:
    """절차 갈래 선언 — 갈래 필드와 렌더 표기(절 제목 접두 · 개시 조건 머리말)."""
    d = _axis_map().get("procedure_lanes") or {}
    if not (d.get("render") or {}).get("trigger_label"):
        raise ValueError("축 지도 procedure_lanes.render 미선언 — 갈래 표기를 코드가 짓지 않는다")
    return d


# ---------------------------------------------------------------------------
# 입력 적재 · 완결성 확인
# ---------------------------------------------------------------------------

def load_steps(case_id: str, with_bodies: bool = True) -> dict:
    """Step 0~5b 로그를 읽고 파싱한 바이트의 길이와 SHA256을 기록한다. 필수 파일이 없으면 실행할 모듈을 포함한 FileNotFoundError를 발생시킨다."""
    d = log_dir(case_id)
    steps: dict = {"case_id": case_id, "log_dir": d, "sources": []}
    for key, (fname, module) in STEP_FILES.items():
        p = d / fname
        if not p.is_file():
            raise FileNotFoundError(
                f"{p} 부재 — 합성 전에 {module} 를 --case-id {case_id} 로 실행해야 한다")
        raw = p.read_bytes()
        steps[key] = json.loads(raw.decode("utf-8"))
        steps["sources"].append({
            "path": str(p.relative_to(PROJECT_ROOT)),
            "bytes": len(raw),
            "sha256": sha256_bytes(raw),
        })
    bp = d / BODIES_FILE
    if bp.is_file():
        steps["sources"].append({
            "path": str(bp.relative_to(PROJECT_ROOT)),
            "bytes": bp.stat().st_size,
            "sha256": sha256_file(bp),
        })
    return steps


class Bodies(dict):
    """chunkId별 컬렉션과 본문을 보관한다.

    span 추출은 at(cid, collection)으로 특정 컬렉션 본문을 사용한다. any_text(cid)는 해당 id로 회수한 모든 컬렉션 본문을 합쳐 이름 포함 여부를 확인할 때 사용한다."""

    def at(self, cid: str, collection: str) -> str:
        """그 컬렉션에서 회수한 본문. 없으면 빈 문자열 — 다른 컬렉션 본문으로 대신하지 않는다."""
        for e in self.get(cid) or []:
            if e.get("collection") == collection:
                return str(e.get("body") or "")
        return ""

    def any_text(self, cid: str) -> str:
        """해당 id로 회수한 모든 컬렉션 본문을 줄바꿈으로 연결한다."""
        return "\n".join(str(e.get("body") or "") for e in (self.get(cid) or []))

    def put(self, cid: str, collection: str, body: str) -> None:
        cur = self.setdefault(cid, [])
        if not any(e.get("collection") == collection for e in cur):
            cur.append({"collection": collection, "body": body})


def load_bodies(case_id: str) -> Bodies:
    """본문 캐시를 읽는다. 항목 하나인 이전 형식과 컬렉션별 항목 목록을 모두 지원한다."""
    out = Bodies()
    p = log_dir(case_id) / BODIES_FILE
    if not p.is_file():
        return out
    raw = json.loads(p.read_text(encoding="utf-8"))
    for cid, v in (raw.get("bodies") or raw).items():
        rows = [{"collection": str(e.get("collection") or ""), "body": planning_common.body_text(e)}
                for e in planning_common.body_entries(v)]
        rows = [r for r in rows if r["body"]]
        if rows:
            out[cid] = rows
    return out


def input_checks(steps: dict) -> list:
    """절차 1 — 입력 완결성. (check, status, detail) 목록. FAIL 이면 합성하지 않는다."""
    out: list = []
    sweep = steps["step1"]
    axes = sweep.get("axes") or []
    by_id = {a.get("axis_id"): a for a in axes}
    sot = planning_common.axis_ids()

    missing = [aid for aid in sot if aid not in by_id]
    out.append(("input.axis_universe", "FAIL" if missing else "PASS",
                f"축 지도 {len(sot)}축 중 미기재 {len(missing)}건: {', '.join(missing)}" if missing
                else f"축 지도 {len(sot)}축 전량이 Step 1 결과에 있음"))

    no_disp, no_reason, total = [], [], 0
    for aid, a in by_id.items():
        for p in a.get("probes") or []:
            for h in p.get("hits") or []:
                total += 1
                d = str(h.get("disposition") or "")
                if d not in ("used", "dropped"):
                    no_disp.append(f"{aid}/{h.get('chunkId')}")
                elif d == "dropped" and not str(h.get("reason") or "").strip():
                    no_reason.append(f"{aid}/{h.get('chunkId')}")
    bad = no_disp + no_reason
    out.append(("input.hit_disposition", "FAIL" if bad else "PASS",
                f"disposition 결손 {len(no_disp)}건 · dropped 사유 결손 {len(no_reason)}건 "
                f"(예: {', '.join(bad[:3])})" if bad
                else f"hit {total}건 전부 used/dropped + 드롭 사유 보유"))

    absent_bad = []
    for aid, a in by_id.items():
        if a.get("verdict") != planning_common.VERDICT_ABSENT:
            continue
        rows = [r for r in (a.get("census") or []) if isinstance(r, dict)]
        if not rows or all(int(r.get("total") or 0) <= 0 for r in rows):
            absent_bad.append(aid)
    n_absent = sum(1 for a in axes if a.get("verdict") == planning_common.VERDICT_ABSENT)
    out.append(("input.absent_census", "FAIL" if absent_bad else "PASS",
                f"census(total>0) 없는 absent 축: {', '.join(absent_bad)}" if absent_bad
                else f"absent 축 {n_absent}건 전부 전수 census 보유"))

    inconc = [a for a in axes if a.get("verdict") == "inconclusive"]
    unnamed = []
    for a in inconc:
        lanes = a.get("lanes_exhausted") or {}
        open_lanes = [k for k, v in lanes.items() if not v]
        if not open_lanes and not str(a.get("verdict_reason") or "").strip():
            unnamed.append(a.get("axis_id"))
    out.append(("input.inconclusive_named", "FAIL" if unnamed else "PASS",
                f"미소진 갈래도 사유도 없는 inconclusive 축: {', '.join(unnamed)}" if unnamed
                else (f"inconclusive 축 {len(inconc)}건 전부 미소진 갈래/사유 명시"
                      if inconc else "inconclusive 축 0건")))

    step3 = steps["step3"]
    bound = bool((steps["step0"].get("wi_binding") or {}).get("bound"))
    skipped = bool(step3.get("skipped"))
    problem = ""
    if bound and skipped:
        problem = "WorkItem 연결을 선언했지만 Step 3 활동량 집계가 생략됐다"
    elif step3.get("errors"):
        problem = f"Step 3 조회 실패 WG: {', '.join(sorted(step3['errors']))} — 활동량 미확정"
    elif not skipped:
        tdocs, crs = step3.get("tdocs") or {}, step3.get("crs") or {}
        unknown = [wg for wg in planning_common.wg_labels()
                   if type(tdocs.get(wg)) is not int or type(crs.get(wg)) is not int
                   or tdocs[wg] < 0 or crs[wg] < 0]
        if unknown:
            problem = f"Step 3 건수 미확정 WG: {', '.join(unknown)} — 누락값을 0으로 쓸 수 없음"
    out.append(("input.wi_activity", "FAIL" if problem else "PASS",
                problem or f"WI 연결 {bound} / Step 3 skipped={skipped}"))
    return out


# ---------------------------------------------------------------------------
# 직렬화 — 축
# ---------------------------------------------------------------------------

_HIT_KEYS = ("chunkId", "score", "spec", "sectionNumber", "destinationKind",
             "destination", "disposition", "reason")
_PROBE_KEYS = ("kind", "lexical_class", "query", "collection", "spec", "lane", "round",
               "method", "top")


def _project_hit(h: dict) -> dict:
    return {k: h.get(k) for k in _HIT_KEYS}


def _axis_entry(axis: dict, top: int,
                required_used_keys: frozenset = frozenset()) -> dict:
    """축 회수 결과를 로그 스키마로 변환한다.

    (kind, collection)별로 chunkId 중복을 제외하고, (spec, 절) 위치를 기준으로 유효 top을 적용한다. 이미 포함한 위치의 release 변종은 추가 위치로 세지 않는다. 청크별 항목 컬렉션은 선언에 따라 상한 적용에서 제외하며, 생략·드롭 건수를 기록한다."""
    verdict = axis.get("verdict")
    seen: dict = {}
    probes_out = []
    n_used = n_dup = n_cap = n_dropped = n_exempt = 0
    for p in axis.get("probes") or []:
        kind = str(p.get("kind") or "")
        bucket = seen.setdefault((kind, str(p.get("collection") or "")), set())
        # 절단 면제 — 청크 하나가 별도 항목인 컬렉션은 절 변종 중복으로 취급하지 않는다(축 지도 선언).
        exempt = planning_common.is_item_per_chunk(str(p.get("collection") or ""))
        kept, dup, cap, dropped = [], 0, 0, 0
        sites: set = set()
        def required(h: dict) -> bool:
            return (str(h.get("disposition") or "") == "used"
                    and (str(axis.get("axis_id") or ""),
                         str(p.get("collection") or ""), str(h.get("chunkId") or ""))
                    in required_used_keys)

        hits = list(p.get("hits") or [])
        needed_sites = {
            (h.get("spec"), h.get("sectionNumber")) if h.get("sectionNumber")
            else h.get("chunkId")
            for h in hits if required(h) and h.get("chunkId") not in bucket}
        if not exempt and len(needed_sites) > top:
            raise SystemExit(
                f"지속층 인용이 요구하는 서로 다른 자리 {len(needed_sites)}건이 "
                f"표시 상한 {top}건을 넘음 — {axis.get('axis_id')}/{p.get('collection')}/"
                f"{p.get('query')} — 상한이나 회수 처분을 바꾸지 않고는 발행할 수 없음")
        # 표시에 먼저 실을 뿐, used 처분·본문·점수·회수 순서는 원본에 그대로 둔다.
        # 같은 우선순위 안에서는 원래 순서를 유지하고 나머지는 원 dedup/top 규칙을 탄다.
        hits.sort(key=lambda h: not required(h))
        for h in hits:
            if str(h.get("disposition") or "") != "used":
                dropped += 1
                continue
            cid = h.get("chunkId")
            if cid in bucket:
                dup += 1
                continue
            # 상한은 서로 다른 회수 위치를 센다. 같은 위치의 release 변종은 추가로 세지 않는다
            # (축 지도 `fanout_rules.variant_ride_along`). 절 번호가 없는 hit 은 자기 자신이
            # 자리이므로 한 자리로 센다.
            site = (h.get("spec"), h.get("sectionNumber")) if h.get("sectionNumber") else cid
            if not exempt and len(sites) >= top and site not in sites:
                cap += 1
                continue
            bucket.add(cid)
            sites.add(site)
            kept.append(_project_hit(h))
        entry = {k: p.get(k) for k in _PROBE_KEYS}
        if p.get("structural_provenance") is not None:
            entry["structural_provenance"] = p["structural_provenance"]
        entry["hits"] = kept
        if exempt:
            entry["top_exempt"] = "collection_contracts.granularity=item_per_chunk"
        if dup or cap or dropped:
            entry["omitted"] = {"used_duplicate_chunkid": dup, "used_over_effective_top": cap,
                                "dropped": dropped, "rule": "truncation.hits"}
        probes_out.append(entry)
        n_used += len(kept)
        n_dup += dup
        n_cap += cap
        n_dropped += dropped
        if exempt:
            n_exempt += 1

    census_rows = [r for r in (axis.get("census") or []) if isinstance(r, dict)]
    if verdict == planning_common.VERDICT_ABSENT:
        census_out, census_omitted = census_rows, 0
    else:
        best: dict = {}
        for r in census_rows:
            k = (r.get("collection"), r.get("spec"))
            cur = best.get(k)
            if cur is None or int(r.get("matched") or 0) > int(cur.get("matched") or 0):
                best[k] = r
        census_out = list(best.values())
        census_omitted = len(census_rows) - len(census_out)

    return {
        "axis_id": axis.get("axis_id"),
        "specs": axis.get("specs") or [],
        "standard_concept": axis.get("standard_concept"),
        "verdict": verdict,
        "verdict_reason": axis.get("verdict_reason"),
        "lanes_exhausted": axis.get("lanes_exhausted") or {},
        "identity_term_count": len(axis.get("identity_terms") or []),
        "probes": probes_out,
        "census": census_out,
        "serialized": {"used_hits": n_used, "omitted_duplicate": n_dup,
                       "omitted_over_top": n_cap, "dropped_hits": n_dropped,
                       "top_exempt_probes": n_exempt,
                       "census_rows": len(census_out), "census_omitted": census_omitted},
    }


def _identity_terms(sweep: dict) -> list:
    """축별 식별 어휘의 합집합 — Step 1 이 회수에 실제로 쓴 어휘(harvest 증분 포함)."""
    terms = set()
    for a in sweep.get("axes") or []:
        terms.update(a.get("identity_terms") or [])
    return sorted(terms)


def _base_identity_terms(step0: dict) -> list:
    """조인 채택 대조에 사용할 Step 0 식별 어휘를 반환한다. Step 1 harvest 증분은 제외한다.

    LTM 케이스 실측에서는 등재 841건 중 179건이 feature 어휘 없이 harvest 어휘만으로 채택됐다(OCTET STRING (SIZE(1..8)), IAB-IP-AddressConfigurationList-r16 등). harvest 어휘의 같은 span 내 동시 출현은 _join_identity의 span 갈래에서 해당 조인별로 확인한다."""
    return layer_sweep.identity_terms(layer_sweep.vocabulary(step0))


# ---------------------------------------------------------------------------
# 직렬화 — 조인 · 활동량 · 스터디
# ---------------------------------------------------------------------------

def _join_identity(join: dict, base: list) -> dict | None:
    """앵커 자체 또는 조인의 verbatim span에 feature 식별 어휘가 있는지 확인한다. 일치 경로 anchor/span과 어휘를 반환하고, 일치하지 않으면 None을 반환한다."""
    anchor = str(join.get("anchor") or "")
    term = layer_sweep._identity_hit(anchor, base)
    if term:
        return {"tier": "anchor", "term": term}
    for p in join.get("pairs") or []:
        term = layer_sweep._identity_hit(str(p.get("verbatim") or ""), base)
        if term:
            return {"tier": "span", "term": term,
                    "axis": p.get("axis"), "chunkId": p.get("chunkId")}
    return None


def _split_joins(step2: dict, base: list) -> tuple:
    """조인을 feature 근거 / 일반 앵커로 가른다. 앞쪽은 (join, identity) 쌍으로 돌려준다."""
    feat, generic = [], []
    for j in step2.get("cross_layer_joins") or []:
        ident = _join_identity(j, base)
        if ident:
            feat.append((j, ident))
        else:
            generic.append(j)
    return feat, generic


def _join_entry(join: dict, ident: dict) -> dict:
    """조인의 대표 pair를 고른다. 식별 어휘가 포함된 span을 우선하고, 없으면 가장 짧은 span을 고른다. 전체 pair 수는 별도로 보존한다."""
    term = str((ident or {}).get("term") or "").lower()
    counts: dict = {}
    rep: dict = {}
    for p in join.get("pairs") or []:
        ax = p.get("axis")
        counts[ax] = counts.get(ax, 0) + 1
        v = str(p.get("verbatim") or "")
        key = (0 if term and term in v.lower() else 1, len(v))
        cur = rep.get(ax)
        if cur is None or key < cur[0]:
            rep[ax] = (key, p)
    pairs = []
    for ax, (_key, p) in rep.items():
        pairs.append({"axis": ax, "chunkId": p.get("chunkId"),
                      "collection": p.get("collection"),
                      "spec": p.get("spec"), "sectionNumber": p.get("sectionNumber"),
                      "destinationKind": p.get("destinationKind"),
                      "destination": p.get("destination"),
                      "verbatim": p.get("verbatim"), "pairs_in_axis": counts[ax]})
    pairs.sort(key=lambda r: r["axis"] or "")
    result = {"anchor": join.get("anchor"), "kind": join.get("kind"),
              "identity": ident, "pairs": pairs}
    if join.get("classification_evidence"):
        result["classification_evidence"] = join["classification_evidence"]
    return result


def _join_triage(generic: list, step2: dict, sample: int) -> dict:
    """일반 앵커 조인 · 기각 앵커는 본문 근거로 쓰지 않되 건수와 사유는 남긴다(무기록 드롭 금지)."""
    kinds: dict = {}
    for j in generic:
        k = str(j.get("kind") or "")
        kinds[k] = kinds.get(k, 0) + 1
    rej = step2.get("rejected_anchors") or []
    rej_reason: dict = {}
    for r in rej:
        k = str(r.get("reason") or "")
        rej_reason[k] = rej_reason.get(k, 0) + 1
    top_generic = sorted(generic, key=lambda j: -len(j.get("pairs") or []))[:sample]
    return {
        "generic_anchor_joins": {
            "count": len(generic),
            "by_kind": kinds,
            "reason": "연결 지점도 그 연결과 함께 뜬 인용 구간도 feature 검색어를 담지 않음 — "
                      "레이어 간 접점이지만 이 feature 고유 근거로 쓰지 않음",
            "sample": [{"anchor": j.get("anchor"), "kind": j.get("kind"),
                        "axes": sorted({p.get("axis") for p in (j.get("pairs") or [])}),
                        "pairs": len(j.get("pairs") or [])} for j in top_generic],
        },
        "rejected_anchors": {"count": len(rej), "by_reason": rej_reason},
    }


def _activity(step3: dict) -> dict:
    """Step 3 집계와 분모·분포 끝부분의 주의문을 합성 입력으로 전달한다."""
    keys = ("tdocs", "crs", "meetings", "companies", "cr_section_coverage", "cr_catalog",
            "per_code", "codes_observed", "base_code", "code_match", "entry_relation",
            "endpoints", "release", "count_semantics", "denominator_caveat",
            "tail_caveat", "crosscheck", "errors", "zero_wg_check",
            "skipped", "skip_reason", "binding_reason")
    return {k: step3.get(k) for k in keys if k in step3}


def _study(step4: dict) -> dict:
    """TR 은 used 원소만 본문 후보로 싣고, 전체 스캔 규모는 집계로 남긴다."""
    trs = step4.get("study", {}).get("trs") or []
    used = [t for t in trs if str(t.get("disposition") or "") == "used"]
    dropped = len(trs) - len(used)
    reasons: dict = {}
    for t in trs:
        if str(t.get("disposition") or "") != "used":
            k = str(t.get("reason") or "")
            reasons[k] = reasons.get(k, 0) + 1
    return {
        "trs": used,
        "scanned": {"elements": len(trs), "used": len(used), "dropped": dropped,
                    "drop_reasons": reasons, "rule": "truncation.study"},
        "selection": step4.get("selection"),
        "term_selection": step4.get("term_selection"),
        "summary": step4.get("summary"),
        "gaps": step4.get("gaps") or [],
        # Step 4 의 자가검사(필터키·0건 구분·verdict 불변·격리·합의 대조·웹 수납 기각)는
        # 최종 로그에 실어야 게이트가 본다. 중간 로그에만 두면 검사했다는 사실이 산출물에서
        # 사라진다.
        "checks": step4.get("checks"),
    }


def _wi_binding(step0: dict, step3: dict) -> dict:
    """WI 대응 evidence와 binding_rule을 구성한다.

    Step 0의 형식과 같은 evidence 배열에 Step 3 WG별 재집계 값을 넣는다.
    Step 0과 Step 3 값의 일치 여부는 wi_activity의 crosscheck에서 대조한다."""
    wb = dict(step0.get("wi_binding") or {})
    tdocs = step3.get("tdocs") or {}
    crs = step3.get("crs") or {}
    if step3.get("errors"):
        raise ValueError("Step 3 조회 실패 — 미확정 건수를 WI 실측 근거로 쓸 수 없음")
    evidence = []
    if not step3.get("skipped"):
        for wg in planning_common.wg_labels():
            t, c = tdocs.get(wg), crs.get(wg)
            if type(t) is not int or type(c) is not int or t < 0 or c < 0:
                raise ValueError(f"Step 3 {wg} 건수 미확정 — 누락값을 0으로 쓸 수 없음")
            evidence.append({"wg": wg, "tdoc_count": t, "cr_count": c})
    # 선택한 release 목록과 근거 어휘를 attestation에 함께 기록한다.
    # 게이트가 앵커 문자열에 같은 규칙을 적용해 release 선택을 대조할 수 있다.
    span = wb.get("release_span") if isinstance(wb.get("release_span"), dict) else {}
    return {
        "bound": bool(wb.get("bound")),
        "codes": wb.get("codes") or [],
        "release": wb.get("release") or "",
        "release_bindings": wb.get("release_bindings") or [],
        "release_attestation": span.get("attested") or {},
        "evidence": evidence,
        "catalog_seed": wb.get("catalog_seed") or {},
        "binding_rule": wb.get("binding_rule") or {},
    }


def _bounds_receipts(d: dict) -> list:
    """값 범위와 범위 끝에 사용된 상수 정의의 회수 출처를 모은다. 축 스윕 여부와 관계없이 실제 값을 확인한 chunk를 근거로 사용한다."""
    out, seen = [], set()
    for r in (d.get("range_receipts") or []):
        key = (r.get("collection"), r.get("chunkId"), r.get("raw"))
        if key in seen:
            continue
        seen.add(key)
        out.append(dict(r, of=d.get("identifier")))
    for s in (d.get("symbols") or []):
        for r in (s.get("receipts") or []):
            key = (r.get("collection"), r.get("chunkId"), r.get("raw"))
            if key in seen:
                continue
            seen.add(key)
            out.append(dict(r, of=s.get("symbol")))
    return out


def _bounds_probes(step5: dict) -> list:
    """Step 5의 파티션별 조회를 식별자별 검색어·대상·건수·판정으로 묶는다. 축 스윕과 별도 채널로 회수 기록에 저장한다."""
    out = []
    for d in step5.get("identifiers") or []:
        probes = d.get("probes") or []
        out.append({
            "kind": "bounds",
            "lexical_class": "anchor_identifier",
            "query": d.get("identifier"),
            "axis_ids": d.get("axis_ids") or [],
            "collections": sorted({p.get("collection") for p in probes
                                   if p.get("collection")}),
            "method": sorted({p.get("method") for p in probes if p.get("method")}),
            "hits": d.get("hits_total", 0),
            "range_count": d.get("range_count", 0),
            "verdict": d.get("verdict"),
            "errors": sum(1 for p in probes if p.get("error")),
            "receipts": _bounds_receipts(d),
        })
    out.sort(key=lambda d: str(d["query"]).lower())
    return out


@lru_cache(maxsize=None)
def _axis_by_spec() -> dict:
    """axes[].specs에서 규격을 참조하는 축이 하나뿐일 때 규격과 축을 대응시킨다. 축이 여럿인 규격은 임의 배정하지 않는다."""
    out: dict = {}
    for aid in planning_common.axis_ids():
        for sp in (planning_common.axis(aid) or {}).get("specs") or []:
            out.setdefault(str(sp), []).append(aid)
    return {sp: a[0] for sp, a in out.items() if len(a) == 1}


def _definition_sites(step5b: dict) -> list:
    """이름의 정의 절 회수 결과를 별도 채널로 기록한다. 규격에 대응하는 축이 유일한 경우 _axis_by_spec으로 회수 축을 지정한다."""
    kinds = {k["id"]: k for k in (control_map().get("artifact_kinds") or [])}
    by_spec = _axis_by_spec()
    out = []
    for r in (step5b.get("identifiers") or []):
        name = str(r.get("display") or r.get("name") or "").strip()
        if not name:
            continue
        for kind, hits in sorted((r.get("sites") or {}).items()):
            decl = kinds.get(kind) or {}
            via = str((r.get("via") or {}).get(kind) or "")
            res = (decl.get(via) if via in ("resolution", "resolution_fallback") else None) \
                or decl.get("resolution") or {}
            site = decl.get("definition_site") or {}
            receipts = []
            for h in hits or []:
                cid = str(h.get("chunkId") or "")
                if not cid:
                    continue
                rec = {"chunkId": cid,
                       "collection": h.get("collection") or site.get("collection"),
                       "spec": h.get("spec"),
                       "sectionNumber": h.get("sectionNumber"),
                       "sectionTitle": h.get("sectionTitle"),
                       "axis_id": by_spec.get(str(h.get("spec") or ""))}
                if h.get("definedName"):
                    rec["definedName"] = h["definedName"]
                receipts.append(rec)
            if not receipts:
                continue
            out.append({
                "kind": "definition_site",
                "lexical_class": "control_artifact_name",
                "query": name,
                "artifact_kind": kind,
                "from": r.get("from") or [],
                "via": via,
                "collection": site.get("collection"),
                "method": {"by": res.get("by"), "field": res.get("field"),
                           "match": "value" if res.get("by") == "exact_field" else "text",
                           "confirm": res.get("confirm") or res.get("title_form") or ""},
                "hits": len(receipts),
                "receipts": receipts,
            })
    out.sort(key=lambda d: (str(d["artifact_kind"]), str(d["query"]).lower()))
    return out


def assemble_log(steps: dict, case_id: str, feature: str, *,
                 synth: dict | None = None, bodies: Bodies | None = None) -> dict:
    """retrieval_log.json을 구성하고 생략 건수·규칙·원본 출처를 truncation에 기록한다."""
    top = effective_top()
    sweep, step2, step4 = steps["step1"], steps["step2"], steps["step4"]
    base = _base_identity_terms(steps["step0"])
    by_id = {a.get("axis_id"): a for a in sweep.get("axes") or []}
    axes_out = [_axis_entry(by_id[aid], top) for aid in planning_common.axis_ids() if aid in by_id]
    extra = [a for a in sweep.get("axes") or [] if a.get("axis_id") not in set(planning_common.axis_ids())]
    axes_out += [_axis_entry(a, top) for a in extra]

    feat, generic = _split_joins(step2, base)
    joins_out = [_join_entry(j, ident) for j, ident in feat]

    hit_totals = {"used_hits": sum(a["serialized"]["used_hits"] for a in axes_out),
                  "omitted_duplicate": sum(a["serialized"]["omitted_duplicate"] for a in axes_out),
                  "omitted_over_top": sum(a["serialized"]["omitted_over_top"] for a in axes_out),
                  "dropped_hits": sum(a["serialized"]["dropped_hits"] for a in axes_out),
                  "census_omitted": sum(a["serialized"]["census_omitted"] for a in axes_out)}

    log = {
        "schema_version": LOG_SCHEMA_VERSION,
        "case_id": case_id,
        "feature_keyword": feature,
        "wi_binding": _wi_binding(steps["step0"], steps["step3"]),
        "axes": axes_out,
        "bounds_probes": _bounds_probes(steps["step5"]),
        "definition_sites": _definition_sites(steps["step5b"]),
        "cross_layer_joins": joins_out,
        "activity": _activity(steps["step3"]),
        "study": _study(step4),
        "web_reinforcement": step4.get("web_reinforcement") or [],
        "truncation": {
            "effective_top": top,
            "effective_top_source": f"{planning_common.AXIS_MAP_REL} "
                                    "retrieval.fanout_rules.release_variants",
            "hits": "축·(probe kind, collection)별로 used hit을 chunkId dedup 후 유효 top 자리까지만 실었다. "
                    "상한은 회수한 자리(spec+절)를 세므로 이미 남긴 자리의 release 변종은 한도 "
                    "밖에서도 함께 실린다. 잘라낸 몫과 dropped hit 은 probes[].omitted 에 "
                    "건수로, 전체는 원본 로그에 있다. 지속층이 인용한 실제 used 근거는 "
                    "같은 컬렉션의 본문을 확인한 뒤 표시 순서에서 먼저 싣는다.",
            "hits_exempt": "청크 1개가 항목 1개인 컬렉션(축 지도 collection_contracts.*.granularity "
                           "== item_per_chunk)의 probe 는 top 절단에서 면제했다 — 그 컬렉션에는 "
                           "각 청크가 서로 다른 항목이므로 이 상한으로 절단하지 않는다. "
                           "면제된 probe 는 probes[].top_exempt 로 표시하고 축별 건수는 "
                           "axes[].serialized.top_exempt_probes 에 있다.",
            "census": "absent 축은 전수 census 를 싣고, 그 밖의 축은 (collection, spec) 별 "
                      "최대 matched 행만 남겼다.",
            "joins": "앵커 자체가 feature 검색어이거나(anchor) 그 조인의 verbatim span 이 "
                     "feature 검색어를 담은(span) 조인만 실었고 — 판정 어휘는 Step 0 어휘, "
                     "채택 갈래는 조인마다 identity 에 — 축마다 대표 pair 1건 + 축내 건수. "
                     "일반 앵커 조인과 기각 앵커는 join_triage 에 집계로 남겼다.",
            "study": "TR 원소는 used 만 실었고 전체 스캔 규모와 드롭 사유 분포는 study.scanned 에 있다.",
            "totals": hit_totals,
            "join_triage": _join_triage(generic, step2, top),
            "sources": steps["sources"],
        },
        "provenance": {
            "pipeline": "scripts/capability/feature-planning/run_case.py",
            "answer_sha256": None,
            "regenerated": False,
        },
    }
    if synth is not None:
        if bodies is None:
            raise ValueError("인용 우선 직렬화에는 같은 회수 기록의 본문 사전이 필요함")
        required = _required_used_keys(synth, log, sweep, bodies)
        log["evidence_bindings"] = dict(synth.get("evidence_bindings") or {})
        if required:
            ordered = [by_id[aid] for aid in planning_common.axis_ids() if aid in by_id] + extra
            log["axes"] = [_axis_entry(a, top, required) for a in ordered]
            log["truncation"]["totals"] = {
                k: sum(a["serialized"][k] for a in log["axes"])
                for k in hit_totals}
    return log


# ---------------------------------------------------------------------------
# 본문 렌더링 — 공통 조각
# ---------------------------------------------------------------------------

def _fmt_score(v) -> str:
    try:
        return f"{float(v):.4f}"
    except (TypeError, ValueError):
        return "-"


def _cell(s) -> str:
    """표 셀 인코딩 — 파이프만 이스케이프한다(원문 문자열은 그대로)."""
    return str(s).replace("|", "\\|")


def _merge_bounds_bodies(bodies: dict, log: dict) -> None:
    """규정 값 회수 본문 중 아직 없는 (컬렉션, chunkId) 항목을 본문 사전에 추가한다. 기존 본문은 유지한다."""
    for b in log.get("bounds_probes") or []:
        for r in b.get("receipts") or []:
            cid, span = r.get("chunkId"), str(r.get("span") or "")
            if cid and span and not bodies.at(cid, str(r.get("collection") or "")):
                bodies.put(cid, str(r.get("collection") or ""), span)


def _ident_anchor(body: str, idents: list) -> tuple:
    """본문에서 식별 어휘가 처음 나타나는 위치를 대소문자 구분 없이 찾는다. (offset, term)을 반환하며, 없으면 (-1, "")을 반환한다."""
    best = None
    for t in idents:
        if not t:
            continue
        i = body.lower().find(str(t).lower())
        if i >= 0 and (best is None or i < best[0]):
            best = (i, len(str(t)), str(t))
    return (best[0], best[2]) if best else (-1, "")


def _span(body: str, idents: list) -> tuple:
    """chunk 본문에서 식별 어휘를 포함하는 줄 안의 문장을 추출해 (span, term)으로 반환한다."""
    if not body:
        return "", ""
    i, term = _ident_anchor(body, idents)
    if i < 0:
        return "", ""
    ln = len(term)
    ls = body.rfind("\n", 0, i) + 1
    le = body.find("\n", i)
    le = len(body) if le < 0 else le
    line = body[ls:le]
    j = i - ls
    ss = line.rfind(". ", 0, j)
    ss = 0 if ss < 0 else ss + 2
    se = line.find(". ", j + ln)
    se = len(line) if se < 0 else se + 1
    return line[ss:se].strip(), term


def _condition(body: str, idents: list) -> str:
    """식별 어휘 위치와 가까운 규범 조건 트리 줄의 연속 조건을 추출한다.

    식별 어휘가 있는 줄이 트리 줄이면 해당 줄을, 아니면 가장 가까운 트리 줄을 선택한다. 더 얕은 앞선 줄을 조상 조건으로 포함한다. chunk 시작 이전의 조상 조건이 필요하면 cut_tree 자리표를 사용하고, 트리가 없으면 빈 문자열을 반환한다. anchor_projection과 cut_chain_rule 선언을 따른다."""
    if not body:
        return ""
    lines = body.split("\n")
    dep = plan_doc.tree_depths(body)
    tree = [k for k, d in enumerate(dep) if d is not None]
    if not tree:
        return ""
    i, _ = _ident_anchor(body, idents)
    k0 = body.count("\n", 0, i) if i >= 0 else tree[0]
    k = k0 if dep[k0] is not None else min(tree, key=lambda x: (abs(x - k0), x))
    start, root, s = k, dep[k], k
    while root > 1 and s > 0:
        s -= 1
        if dep[s] is not None and dep[s] < root:
            start, root = s, dep[s]
    if root != 1:
        return _ledger_placeholder("cut_tree")
    return "\n".join(lines[start:k + 1]).strip()


def _axis_specs(aid: str) -> list:
    ax = planning_common.axis(aid) or {}
    return list(ax.get("specs") or [])


def _axis_name(aid: str) -> str:
    ax = planning_common.axis(aid) or {}
    return str(ax.get("standard_concept") or aid)


_EVIDENCE: dict = {}  # spec → 그 spec 을 회수한 컬렉션 종류. 케이스 로그에서 채운다.


def _collection_kind(collection: str) -> str:
    """공통 규칙으로 컬렉션 이름을 근거 종류로 정규화한다."""
    return planning_common.collection_kind(collection)


def _kind_surface(kind: str) -> str:
    """컬렉션 종류의 독자 표기. 선언에 없으면 멈춘다 — 내부 컬렉션 이름을 본문에 찍지 않는다."""
    d = (planning_common.load_axis_map().get("collection_contracts") or {}).get(str(kind)) or {}
    s = str(d.get("reader_surface") or "").strip()
    if not s:
        raise KeyError(f"collection_contracts.{kind}.reader_surface 미선언 — 독자 표기를 코드가 짓지 않는다")
    return s


def _kind_surfaces(kinds) -> str:
    return ", ".join(sorted(_kind_surface(k) for k in kinds))


def _spec_evidence(log: dict) -> dict:
    """이 케이스가 어느 spec 을 어떤 컬렉션에서 실제로 회수했는지."""
    ev: dict = {}
    for a in log.get("axes") or []:
        for p in a.get("probes") or []:
            kind = _collection_kind(p.get("collection"))
            for h in p.get("hits") or []:
                s = str(h.get("spec") or "").strip()
                if s:
                    ev.setdefault(s, set()).add(kind)
    return ev


def _spec_qualifier(s) -> str:
    """spec의 적재 상태에 맞는 경계 수식어를 반환한다.

    등록부 등재, CR 회수, TS 절 본문 적재를 구분하며 대응 경계 마커를 포함한다."""
    if spec_registry.is_in_corpus(str(s)):
        return ""
    kinds = _EVIDENCE.get(str(s))
    if kinds:
        return f"TS 본문 없음 · {_kind_surfaces(kinds)} 에서만 확인"
    return plan_doc.verdict_text(planning_common.VERDICT_OUT_OF_CORPUS)


def _site(r: dict) -> str:
    """근거 행의 spec과 목적지 위치를 표시한다.

    문서 종류별 목적지 필드 선언을 사용한다. CR 본문에서 개정 범위가 없으면 해당 표기를 사용하고, 다른 chunk에서 필수 위치가 없으면 중단한다."""
    kind, val = str(r.get("dest_kind") or ""), str(r.get("dest") or "")
    if not val and r.get("section"):
        kind, val = "clause", str(r["section"])
    key = "absent"
    if not val and r.get("chunkId"):
        coll = str(r.get("collection") or "")
        if planning_common.contract_kind_for_collection(coll) != "cr_chunks":
            raise ValueError(f"근거 조각 `{r.get('chunkId')}` (컬렉션 `{coll or '미상'}`) 이 "
                             "선언된 목적지 필드에 값이 없다 — CR 본문이 아닌 chunk의 빈 위치는 "
                             "자리 없음이 아니라 회수가 자리를 싣지 않은 것이다. Step 1 을 "
                             "다시 돌려 목적지를 실은 로그로 렌더한다")
        key = "absent_cr"
    return f"{_spec_label(r['spec'])} {plan_doc.destination_surface(kind, val, key)}"


def _spec_label(s) -> str:
    """산문·표 셀 안의 spec 표기. 수식어는 괄호로 붙인다."""
    s = str(s)
    q = _spec_qualifier(s)
    return f"{s} ({q})" if q else s


def _spec_heading_specs(specs: list) -> str:
    """헤딩의 `(<대상 spec>)` 자리 — 괄호 안에 괄호를 넣지 않는다.

    수식어는 괄호 밖 대시 뒤로 뺀다. 헤딩 줄이 경계 마커를 그대로 실으므로 경계 게이트의
    근접 인정(`check_feature_corpus_boundary.PROXIMITY_LINES`)은 그대로 성립한다.
    """
    bare = ", ".join(str(s) for s in specs)
    marks = [(str(s), _spec_qualifier(s)) for s in specs]
    marks = [q if len(specs) == 1 else f"{s}: {q}" for s, q in marks if q]
    return f"({bare})" + (" — " + " · ".join(marks) if marks else "")


def _corpus_note(specs: list) -> str:
    """축 대상 spec 중 레지스트리 미등재분을 사실대로 표기한다(게이트 마커 어휘와 동일).

    한 spec 에 경계 마커를 두 번 달지 않는다 — 무리별로 한 번씩만 선언하고, 그 무리에
    속한 spec 번호에는 수식어를 반복하지 않는다.
    """
    out = [s for s in specs if not spec_registry.is_in_corpus(s)]
    if not out:
        return ""
    held = [s for s in out if _EVIDENCE.get(str(s))]
    bare = [s for s in out if not _EVIDENCE.get(str(s))]
    parts = []
    if bare:
        parts.append(plan_doc.verdict_text(planning_common.VERDICT_OUT_OF_CORPUS)
                     + ": " + ", ".join(str(s) for s in bare)
                     + " — SPECTRA 표준 문서 목록에 없어 TS 절 본문을 찾을 대상이 아니다."
                     " 이 레이어의 근거는 다른 표준 본문에서만 온다.")
    if held:
        parts.append("TS 본문 없음: "
                     + ", ".join(f"{s}({_kind_surfaces(_EVIDENCE[str(s)])} 에서만 확인)"
                                 for s in held)
                     + " — 확인된 범위까지만 근거가 있고, 그 범위를 넘는 규정은 이 레이어에서"
                     " 서술하지 않는다.")
    return " ".join(parts)


def _zero_recovery_note(a: dict) -> str:
    """zero_recovery_specs가 반환한 spec 목록을 정책 note의 {specs}에 대입한다.

    목록이 비면 빈 문자열을 반환한다. spec 선정 조건은 공용 helper를 따른다."""
    zs = planning_common.zero_recovery_specs(a)
    if not zs:
        return ""
    return str(planning_common.zero_recovery_policy()["note"]).replace("{specs}", ", ".join(zs))


def _cross_axis_only_note(a: dict) -> str:
    """cross_axis_only_specs가 반환한 spec 목록을 정책 note의 {specs}에 대입한다.

    목록이 비면 빈 문자열을 반환한다. 해당 helper의 hit 종류 조건을 사용하며,
    이 함수가 본문 내용의 규범성을 별도로 판정하지는 않는다."""
    cs = planning_common.cross_axis_only_specs(a)
    if not cs:
        return ""
    return str(planning_common.cross_axis_only_policy()["note"]).replace("{specs}", ", ".join(cs))


def citation_order() -> dict:
    """본문 인용 순서 선언. 코드가 순서를 갖지 않는다."""
    d = _axis_map().get("citation_order") or {}
    for key in ("keys", "surface", "rule"):
        if not d.get(key):
            raise ValueError(f"축 지도 citation_order.{key} 미선언 — 인용 순서를 코드가 짓지 않는다")
    return d


def _linked_chunks(log: dict, synth: dict) -> dict:
    """조인의 pair와 합성 actions·bounds·completion의 evidence에서 축별 chunkId 집합을 모은다. 인용 표시 순서의 우선순위로 사용한다."""
    out: dict = {}
    for j in (log.get("cross_layer_joins") or []):
        for pr in (j.get("pairs") or []):
            ax, cid = str(pr.get("axis") or ""), str(pr.get("chunkId") or "")
            if ax and cid:
                out.setdefault(ax, set()).add(cid)
    for aid, blk in ((synth or {}).get("axes") or {}).items():
        for key in ("actions", "bounds", "completion"):
            for row in (blk.get(key) or []):
                if isinstance(row, dict):
                    for cid in (row.get("evidence") or []):
                        out.setdefault(str(aid), set()).add(str(cid))
    return out


def _cited_hits(axis_log: dict, bodies: dict, idents: list, top: int,
                linked: set = frozenset(), bindings: dict | None = None) -> list:
    """본문에 인용할 근거. 순서는 축 지도 `citation_order` 가 정한다(상위 top 만 싣는다)."""
    specs = set(_axis_specs(axis_log.get("axis_id") or ""))
    rows, seen = [], set()
    for p in axis_log.get("probes") or []:
        for h in p.get("hits") or []:
            cid = h.get("chunkId")
            binding = (bindings or {}).get(cid) or {}
            if binding and p.get("collection") != binding["collection"]:
                continue
            if cid in seen:
                continue
            seen.add(cid)
            body = bodies.at(cid, p.get("collection"))
            span, term = _span(body, idents)
            cond = _condition(body, idents)
            try:
                sc = float(h.get("score"))
            except (TypeError, ValueError):
                sc = -1.0
            rows.append({
                "chunkId": cid, "spec": h.get("spec"), "section": h.get("sectionNumber"),
                "dest_kind": h.get("destinationKind"), "dest": h.get("destination"),
                "score": h.get("score"), "kind": p.get("kind"), "collection": p.get("collection"),
                "query": p.get("query"), "reason": h.get("reason"),
                "span": span, "term": term, "condition": cond,
                "_sort": (cid not in linked, h.get("spec") not in specs, not span, -sc),
                "linked": cid in linked,
            })
    rows.sort(key=lambda r: r["_sort"])
    return rows[:top]


def _cited_in(obj, known: set) -> set:
    """문자열의 백틱 토큰과 구분된 일반 토큰 중 실제 인용 식별자 집합에 속한 값을 찾는다."""
    blob = json.dumps(obj, ensure_ascii=False)
    got = {t for t in _TICK_RE.findall(blob) if t in known}
    # 백틱은 서술 안에서 인용할 때의 표기일 뿐이다. 구조화 블록의 `evidence` 칸은 chunkId 를
    # 값으로 그대로 담으므로, 백틱만 훑으면 그 근거가 원장에 한 줄도 남지 않는다.
    got |= {t for t in _BARE_RE.findall(blob) if t in known}
    return got


def _log_chunk_index(log: dict) -> dict:
    """로그의 chunkId를 (hit, probe, 회수 축)에 대응시킨다.

    축 스윕, 레이어 간 조인, 스터디, 제약값, 정의 절 순으로 회수 채널을 확인하며 처음 등록한 id를 유지한다. 원장에 배정할 축이 없는 근거는 색인에서 제외한다. 채널을 변경할 때 span provenance의 _receipts도 함께 확인해야 한다."""
    index = {}
    for a in log["axes"]:
        for p in a.get("probes") or []:
            for h in p.get("hits") or []:
                cid = h.get("chunkId")
                binding = (log.get("evidence_bindings") or {}).get(cid) or {}
                if binding and p.get("collection") != binding["collection"]:
                    continue
                if cid and cid not in index:
                    index[cid] = (h, p, a["axis_id"])
    for j in log.get("cross_layer_joins") or []:
        ident = j.get("identity") or {}
        for pr in j.get("pairs") or []:
            cid, aid = str(pr.get("chunkId") or ""), pr.get("axis")
            if not cid or cid in index or not aid:
                continue
            hit = {"chunkId": cid, "score": None, "spec": pr.get("spec"),
                   "sectionNumber": pr.get("sectionNumber"),
                   "destinationKind": pr.get("destinationKind"),
                   "destination": pr.get("destination"),
                   "reason": f"레이어 간 연결 — 연결 지점 `{j.get('anchor')}` "
                             f"({_machine_surface('anchor_kind_surface', j.get('kind'))}, "
                             f"동일성 근거 {_tier_cell(str(ident.get('tier') or ''), '')})"}
            probe = {"kind": "join", "collection": pr.get("collection"),
                     "query": j.get("anchor"), "method": j.get("kind")}
            index[cid] = (hit, probe, aid)
    for t in (log.get("study") or {}).get("trs") or []:
        axes = [a.get("axis_id") if isinstance(a, dict) else a
                for a in t.get("related_axes") or []]
        axes = [a for a in axes if isinstance(a, str) and a]
        cid = str(t.get("chunkId") or "")
        if not cid or cid in index or not axes:
            continue
        hit = {"chunkId": cid, "score": t.get("score"), "spec": t.get("tr"),
               "sectionNumber": t.get("section"),
               "destinationKind": t.get("destinationKind"),
               "destination": t.get("destination"),
               "reason": f"심의 문서 회수 — `{t.get('query')}` "
                         f"({_machine_surface('study_role_surface', t.get('role')) if t.get('role') else '성격 미상'}"
                         f", {t.get('meeting') or '회의 미상'})"}
        probe = {"kind": "study", "collection": t.get("collection"),
                 "query": t.get("query"), "method": "semantic"}
        index[cid] = (hit, probe, axes[0])
    for b in log.get("bounds_probes") or []:
        axes = b.get("axis_ids") or []
        for r in b.get("receipts") or []:
            cid = r.get("chunkId")
            if not cid or cid in index or not axes:
                continue
            hit = {"chunkId": cid, "score": None, "spec": r.get("spec"),
                   "sectionNumber": r.get("sectionNumber"),
                   "destinationKind": r.get("destinationKind"),
                   "destination": r.get("destination"),
                   "reason": f"규정 값 확인 — `{r.get('of')}` 값 범위 선언 `{r.get('raw')}`"}
            probe = {"kind": "bounds", "collection": r.get("collection"),
                     "query": r.get("of"), "method": "MatchText"}
            index[cid] = (hit, probe, axes[0])
    for d in log.get("definition_sites") or []:
        for r in d.get("receipts") or []:
            cid, aid = str(r.get("chunkId") or ""), r.get("axis_id")
            if not cid or cid in index or not aid:
                continue
            title = str(r.get("sectionTitle") or "").strip()
            hit = {"chunkId": cid, "score": None, "spec": r.get("spec"),
                   "sectionNumber": r.get("sectionNumber"),
                   "destinationKind": r.get("destinationKind"),
                   "destination": r.get("destination"),
                   "reason": f"정의 자리 확인 — `{d.get('query')}` 를 세운 절"
                             + (f" 「{title}」" if title else "")}
            probe = {"kind": "definition_site", "collection": r.get("collection"),
                     "query": d.get("query"),
                     "method": str((d.get("method") or {}).get("by") or "")}
            index[cid] = (hit, probe, aid)
    return index


# 지속층이 근거를 싣는 칸. 스키마의 필드 이름이며(표기가 아니라 구조), 서술 산문의 백틱과 달리
# 이 칸의 값은 예외 없이 chunkId 다 — 그래서 로그 대조를 느슨하게 할 이유가 없다.
SYNTHESIS_EVIDENCE_KEYS = ("evidence", "trigger_evidence")


def _declared_citations(obj, out: list, where: str = "") -> list:
    """지속층이 근거 칸에 선언한 chunkId 를 자리와 함께 모은다."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in SYNTHESIS_EVIDENCE_KEYS:
                src = v if isinstance(v, (list, tuple)) else [v]
                out += [(str(x).strip(), f"{where}.{k}") for x in src
                        if x is not None and str(x).strip()]
            else:
                _declared_citations(v, out, f"{where}.{k}" if where else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _declared_citations(v, out, f"{where}[{i}]")
    return out


def _required_used_keys(synth: dict, log: dict, sweep: dict,
                        bodies: Bodies) -> frozenset:
    """다른 정식 채널에 없는 인용의 원래 used 근거를 표시 우선순위에 포함한다.

    Step 1 used 처분과 (collection, chunkId) 본문이 모두 있어야 한다. 컬렉션이 모호하면 중단하며, dropped 처분이나 다른 컬렉션 본문으로 대체하지 않는다."""
    other = _log_chunk_index(dict(log, axes=[]))
    bindings = synth.get("evidence_bindings") or {}
    if not isinstance(bindings, dict):
        raise SystemExit("evidence_bindings 는 chunkId 별 컬렉션·본문 SHA256 사전이어야 함")
    cited = {cid for cid, _where in _declared_citations(synth, [])}
    if set(bindings) - cited:
        raise SystemExit("evidence_bindings 에 지속층이 인용하지 않은 chunkId 가 있음")
    used: dict = {}
    for axis in sweep.get("axes") or []:
        for probe in axis.get("probes") or []:
            for hit in probe.get("hits") or []:
                cid = str(hit.get("chunkId") or "")
                if cid and str(hit.get("disposition") or "") == "used":
                    used.setdefault(cid, set()).add(
                        (str(axis.get("axis_id") or ""),
                         str(probe.get("collection") or ""), cid))
    required = set()
    for cid in sorted(cited):
        if cid in other and cid not in bindings:
            continue
        matches = used.get(cid) or set()
        if cid in bindings:
            binding = bindings[cid]
            if (not isinstance(binding, dict)
                    or set(binding) != {"collection", "body_sha256"}
                    or not isinstance(binding["collection"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", str(binding["body_sha256"]))):
                raise SystemExit(f"지속층 인용 `{cid}` 의 collection·body_sha256 binding 형식 오류")
            coll = binding["collection"]
            body = bodies.at(cid, coll)
            if not body or sha256_bytes(body.encode("utf-8")) != binding["body_sha256"]:
                raise SystemExit(f"지속층 인용 `{cid}` 의 binding 과 회수 본문 SHA256 불일치")
            matches = {key for key in matches if key[1] == coll}
        collections = {coll for _aid, coll, _cid in matches}
        if (not matches or "" in collections or len(collections) != 1
                or any(not aid or not bodies.at(cid, coll).strip()
                       for aid, coll, _cid in matches)):
            raise SystemExit(
                f"지속층 인용 `{cid}` 의 실제 used 조회 기록을 해당 컬렉션의 본문과 "
                "일치시킬 수 없음 — 미회수·dropped·본문 부재·컬렉션 모호성은 "
                "표시 우선순위로 승격하지 않음")
        required.update(matches)
    return frozenset(required)


def assert_citations_recorded(synth: dict, index: dict) -> None:
    """합성의 chunkId 인용이 회수 기록에 있는지 확인한다. 미등록 인용이 있으면 위치 정보와 함께 합성을 중단한다."""
    bad = [(cid, where) for cid, where in _declared_citations(synth, [])
           if cid not in index]
    if not bad:
        return
    lines = [f"  {cid}  ← {where}" for cid, where in sorted(set(bad))]
    raise SystemExit(
        f"지속층 근거 {len(set(bad))}건이 회수 기록에 없다 — 발행 중단.\n"
        + "\n".join(lines)
        + "\n조치: 그 인용을 회수 기록 안의 chunkId 로 바꾸거나, 해당 서술을 근거 없이 세우지 않는다.")


def assert_bounds_recovered(synth: dict, step5: dict) -> None:
    """근거 못 찾음으로 표시한 규정 값 행을 실제 범위 조회 기록과 대조한다.

    대상 식별자·조회 기록이 없거나, 값 범위를 찾았거나, 범위 끝 상수가 corpus 밖이거나, 조회가 실패한 경우 합성을 중단한다. 값의 판정은 bounds_probe 결과를 사용한다."""
    dom = (plan_doc.constraint_bounds().get("table") or {}).get("cell_domain") or {}
    nr = str(dom.get("not_recovered") or "")
    sym_state = str(dom.get("symbolic") or "")
    if not nr:
        return
    by_id = {d.get("identifier"): d for d in step5.get("identifiers") or []}
    bad: list = []
    for aid, ax in sorted((synth.get("axes") or {}).items()):
        for b in ax.get("bounds") or []:
            item = str(b.get("item") or "")
            claims = [k for k in ("min", "max") if str(b.get(k) or "") == nr]
            if not claims:
                continue
            ids = plan_doc.bounds_identifiers(item)
            if not ids:
                bad.append((aid, item, "항목 칸에 되물을 표준 표기가 없다 — "
                                       "표준이 값을 두지 않은 것이면 '규정 없음' 이다"))
                continue
            for i in ids:
                rec = by_id.get(i)
                if rec is None:
                    bad.append((aid, item, f"`{i}` 되짚기 기록 없음 — 표가 되짚기보다 새롭다"))
                    continue
                v = rec.get("verdict")
                if rec.get("errors") or any(p.get("errors") for p in (rec.get("probes") or []) if isinstance(p, dict)):
                    bad.append((aid, item, f"`{i}` 되짚기 조회가 일부 실패했다 — 완결된 조회 후 미회수 상태를 판단한다"))
                    continue
                if v == "range_found":
                    seen = dict.fromkeys(
                        str(r.get("raw")) for r in sorted(rec.get("ranges") or [],
                                                          key=lambda r: r.get("distance", 0)))
                    raw = " · ".join(list(seen)[:3])[:120]
                    got = "".join(f" ({s['symbol']} = "
                                  f"{'·'.join(str(d.get('raw')) for d in s['definitions'])})"
                                  for s in (rec.get("symbols") or []) if s.get("resolved"))
                    bad.append((aid, item,
                                f"`{i}` 값 범위가 corpus 에 있다 — {raw}{got}"))
                elif v == "range_symbolic_out_of_corpus":
                    syms = "·".join(dict.fromkeys(
                        s for r in (rec.get("ranges") or []) for s in (r.get("symbolic") or [])))
                    bad.append((aid, item, f"`{i}` 범위의 끝이 코퍼스 밖 상수다({syms}) — "
                                           f"값 칸은 '{sym_state}'({syms}) 로 적고 "
                                           f"근거 칸에 그 상수가 정의된 자리를 적는다"))
                elif v == "probe_error":
                    bad.append((aid, item, f"`{i}` 되짚기 조회가 실패했다 — "
                                           "실패한 질의는 부재의 근거가 아니다"))
    if not bad:
        return
    lines = [f"  [{aid}] {item}\n      {why}" for aid, item, why in bad]
    raise SystemExit(
        f"'{nr}' 를 적은 제약 행 {len(bad)}건이 되짚기와 어긋난다 — 발행 중단.\n"
        + "\n".join(lines)
        + "\n조치: 되짚은 값을 표에 적거나, 되짚기를 다시 돌려 기록을 표에 맞춘다.")


def _ledger_hits(log: dict, cites: dict, synth: dict, bodies: dict, idents: list,
                 plan_text: str = "") -> dict:
    """표와 합성 서술, 렌더된 본문에서 인용한 chunkId의 합집합으로 원장 행을 만든다.

    표시 top 밖의 서술 인용도 포함한다. 다른 축에서 회수한 근거는 source_axis를 보존하고, 축에 속하지 않은 서술의 인용은 원래 회수 축에 배정한다."""
    index = _log_chunk_index(log)

    def _row(cid, src):
        h, p, _ = index[cid]
        body = bodies.at(cid, p.get("collection"))
        span, term = _span(body, idents)
        return {"chunkId": cid, "spec": h.get("spec"), "section": h.get("sectionNumber"),
                "dest_kind": h.get("destinationKind"), "dest": h.get("destination"),
                "score": h.get("score"), "kind": p.get("kind"), "collection": p.get("collection"),
                "query": p.get("query"), "reason": h.get("reason"),
                "span": span, "term": term, "condition": _condition(body, idents),
                "narrated": True, "source_axis": src}

    out, placed = {}, set()
    axis_blocks = synth.get("axes") or {}
    for a in log["axes"]:
        aid = a["axis_id"]
        rows = list(cites.get(aid) or [])
        have = {r["chunkId"] for r in rows}
        for cid in sorted(_cited_in(axis_blocks.get(aid) or {}, set(index)) - have):
            rows.append(_row(cid, index[cid][2]))
        out[aid] = rows
        placed |= {r["chunkId"] for r in rows}

    unbound = {k: v for k, v in synth.items() if k != "axes"}
    for cid in sorted(_cited_in(unbound, set(index)) - placed):
        out.setdefault(index[cid][2], []).append(_row(cid, index[cid][2]))
        placed.add(cid)

    if plan_text:
        named = {t for t in re.findall(r"`([^`]+)`", plan_text) if t in index}
        for cid in sorted(named - placed):
            out.setdefault(index[cid][2], []).append(_row(cid, index[cid][2]))
            placed.add(cid)
    return out


def _axis_joins(joins: list, aid: str, top: int | None) -> list:
    """해당 축의 조인을 anchor 갈래 우선, 상대 축 수 내림차순, 이름순으로 정렬한다. top=None이면 전체를 반환한다."""
    out = []
    for j in joins:
        mine = [p for p in j.get("pairs") or [] if p.get("axis") == aid]
        if not mine:
            continue
        ident = j.get("identity") or {}
        others = sorted({p.get("axis") for p in j.get("pairs") or []} - {aid})
        out.append({"anchor": j.get("anchor"), "kind": j.get("kind"),
                    "others": others, "chunkId": mine[0].get("chunkId"),
                    "collection": mine[0].get("collection"),
                    "verbatim": mine[0].get("verbatim"),
                    "tier": ident.get("tier") or "", "term": ident.get("term") or ""})
    out.sort(key=lambda r: (0 if r["tier"] == "anchor" else 1,
                            -len(r["others"]), str(r["anchor"])))
    return out if top is None else out[:top]


def _axis_contacts(step2: dict, aid: str, base: list, top: int) -> list:
    """조인에서 기각된 앵커 중 해당 축과 Step 0 식별 어휘가 일치하는 후보를 이름순으로 top개 반환한다. verbatim span은 대조하지 않는다."""
    out = []
    for r in step2.get("rejected_anchors") or []:
        if aid not in (r.get("axes") or []):
            continue
        if not layer_sweep._identity_hit(str(r.get("anchor") or ""), base):
            continue
        out.append(r)
    out.sort(key=lambda r: str(r.get("anchor") or ""))
    return out[:top]


def _axis_gaps(step4: dict, aid: str) -> list:
    return [g for g in (step4.get("gaps") or []) if g.get("axis_id") == aid]


# ---------------------------------------------------------------------------
# 서식 — 산출물 3종이 공유한다
#
# 나열을 두 칸 들여쓴 평문 줄로 내면 렌더된 마크다운에서 앞뒤 줄과 한 문단으로 병합돼
# 근거·데이터가 한 덩어리로 붙어 읽힌다. 나열은 표나 목록으로만 내고, 부연은 인용 블록으로
# 본문과 구분한다. 각 축의 항목은 별도 표·목록으로 표시한다.
# ---------------------------------------------------------------------------

def _para(s) -> str:
    """접힌 문단·다중 줄을 한 줄로. 표 셀과 선언문 인용에서 줄바꿈이 어긋나지 않게 한다.

    `0` 과 `False` 는 값이다 — 빈 값으로 접으면 '측정했더니 0' 이 '측정 안 함' 으로 읽힌다.
    """
    return " ".join(str("" if s is None else s).split())


def _tc(v) -> str:
    """표 셀 — 파이프 이스케이프 + 줄바꿈 접기. 값이 아예 없을 때만 `-` 로 채운다."""
    # 이름의 탭과 연속 공백은 회수한 표면형의 일부다. 문단 정리용 split()을
    # 쓰면 서로 다른 이름이 같은 셀로 바뀌므로 표의 행 경계만 한 줄로 접는다.
    s = re.sub(r"\r\n?|\n", " ", str("" if v is None else v)).strip()
    return _cell(s) if s else "-"


_MACHINE_FIELD = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")
_RAW_FLOAT = re.compile(r"\d+\.\d{5,}")


def _value_cell(text: str) -> str:
    """규정 값 칸을 표시한다. 기계 필드명과 정밀도가 높은 원시 소수는 ValueError로 보고하고, 나머지 값은 산문 셀로 변환한다."""
    s = _para(text)
    bad = _MACHINE_FIELD.search(s)
    if bad:
        raise ValueError(f"값 칸에 기계 기록의 필드 이름이 그대로 실렸다 — `{bad.group(0)}` "
                         "은 독자가 배운 적 없는 이름이다. 무엇을 잰 수인지 독자 어휘로 적는다")
    raw = _RAW_FLOAT.search(s)
    if raw:
        raise ValueError(f"값 칸에 부동소수 원값이 그대로 실렸다 — `{raw.group(0)}` 은 "
                         "원시 소수의 자릿수가 너무 많다. 비율은 _pct로 백분율로 적는다")
    return s


def _pct(v) -> str:
    """비율을 소수점 둘째 자리 백분율로 표시한다. None과 빈 문자열은 대시로, 수치 변환이 안 되는 값은 산문으로 표시한다."""
    if v is None or v == "":
        return "-"
    try:
        return f"{float(v) * 100:.2f}%"
    except (TypeError, ValueError):
        return _para(v)


def _num(v) -> str:
    """정수 변환이 되면 자릿수 구분자를 넣고, 변환이 안 되면 공백을 정리한 문자열을 반환한다."""
    try:
        return f"{int(v):,}"
    except (TypeError, ValueError):
        return _para(v)


def _pair_label(v) -> str:
    """이름·건수 쌍을 독자 표기로 변환한다. 예: ["NR_Mob_enh", 3481]은 이름과 3,481건으로 표시한다. 다른 목록은 쉼표로 연결한다."""
    if not v:
        return "없음"
    if isinstance(v, (list, tuple)) and len(v) == 2:
        return f"`{v[0]}` {_num(v[1])}건"
    if isinstance(v, (list, tuple)):
        return ", ".join(_para(x) for x in v)
    return _para(v)


def _fold_constant(cols: list, align: str, rows: list) -> tuple:
    """값이 모든 행에서 같은 열을 표 위 설명으로 옮긴다.

    최소 행 수·남길 열 수·열 복원 조건을 만족해야 한다. 판정 열에는 도출 규칙과 행 수를 함께 적으며, 규칙이 없으면 ValueError를 발생시킨다. 반환값은 (남은 열, 정렬, 행, 설명 목록)이다."""
    cc = plan_doc.constant_column()
    if len(rows) < int(cc.get("min_rows") or 2) or any(len(r) != len(cols) for r in rows):
        return cols, align, rows, []
    names = [str(c) for c in cols]
    const = [i for i, _c in enumerate(names) if len({_tc(r[i]) for r in rows}) == 1]
    keep = [i for i in range(len(names)) if i not in set(const)]
    if not const or len(keep) < int(cc.get("min_columns_left") or 1):
        return cols, align, rows, []
    if not plan_doc.fold_is_reversible(names, [names[i] for i in keep],
                                       [names[i] for i in const]):
        return cols, align, rows, []
    verdicts = plan_doc.verdict_column_names()
    kind = plan_doc.judgment_kind_by_columns(names) or {}
    notes = []
    for i in const:
        c, v = names[i], _tc(rows[0][i])
        if c in verdicts:
            rule = _para(kind.get("constant_rule"))
            if not rule:
                rule_column = (kind.get("evidence_roles") or {}).get("rule")
                if rule_column not in names:
                    raise ValueError(
                        f"판정 열 `{c}` 이 {len(rows)}행에서 모두 같은 값인데 "
                        "constant_rule 선언도 실제 도출 규칙 열도 없다")
                rules = [_para(r[names.index(rule_column)]) for r in rows]
                if not all(rules):
                    raise ValueError("공통 판정을 접을 행에 실제 도출 규칙이 비어 있다")
                rule = " · ".join(dict.fromkeys(rules))
            notes.append(str(cc["verdict_form"]).format(
                column=c, value=v, count=len(rows), rule=rule))
            continue
        empty = not any(_para(r[i]) for r in rows)
        form = cc["empty_form"] if empty else cc["note_form"]
        notes.append(str(form).format(column=c, value=v))
    return ([cols[i] for i in keep], "".join(align[i] for i in keep),
            [[r[i] for i in keep] for r in rows], notes)


def _fold_column_echo(cols: list, rows: list) -> list:
    """열 이름을 되풀이하는 부재 표기를 열 단위로 생략한다. 서로 다른 상태를 구분할 수 있는지는 공통 plan_doc.fold_absence_column으로 확인한다."""
    heads = [str(c).strip() for c in cols]
    out = [list(r) for r in rows]
    for ci, h in enumerate(heads):
        if not h:
            continue
        vals = [str(r[ci]).strip() if ci < len(r) else "" for r in out]
        fold = plan_doc.fold_absence_column(h, vals)
        if not fold:
            continue
        for r in out:
            if ci < len(r):
                v = str(r[ci]).strip()
                if v in fold:
                    r[ci] = fold[v]
    return out


def _table(cols: list, align: str, rows: list, fold: bool = True) -> list:
    """표 한 덩어리(뒤 빈 줄 포함). `align` 은 열마다 한 글자 — `r` 만 우측 정렬.

    `fold=False` 는 원래 열 구성을 그대로 확인하는 진단에 쓴다. 기본 경로는
    `_fold_constant` 가 `plan_doc.tables` 에서 원래 열 구성으로 되돌릴 수 있는 표만 접는다.
    """
    rows = _fold_column_echo(cols, rows)
    notes = []
    if fold:
        cols, align, rows, notes = _fold_constant(cols, align, rows)
    sep = ["---:" if a == "r" else "---" for a in align]
    out = ["| " + " | ".join(cols) + " |", "| " + " | ".join(sep) + " |"]
    out += ["| " + " | ".join(_tc(c) for c in r) + " |" for r in rows]
    out.append("")
    return _note(" ".join(notes)) + out


def _note(*parts) -> list:
    """비어 있지 않은 설명을 한 문장으로 연결해 Markdown 인용 블록으로 표시한다."""
    txt = " ".join(_para(p) for p in parts if _para(p))
    return [f"> {txt}", ""] if txt else []


def _head(label: str, depth: int = 4) -> list:
    """항목 라벨을 하위 헤딩으로 세운다 — 편집기 개요에서 축 안쪽까지 접히고 펼쳐진다."""
    return ["#" * depth + f" {label}", ""]


def _quote_lines(text: str) -> list:
    """여러 줄 인용을 줄 경계 그대로 인용 블록으로. 표 셀과 달리 접지 않는다.

    마크다운은 인용 블록 안에서도 연속한 줄을 한 문단으로 병합한다. 원문의 절 제목과 문단이
    한 덩어리로 붙으면 어디까지가 한 문단인지 읽는 쪽에서 복원할 수 없으므로, 줄 사이에 빈
    인용 줄(`>`)을 넣어 경계를 살린다.
    """
    out: list = []
    for ln in str(text or "").splitlines():
        ln = ln.rstrip()
        if not ln:
            continue
        if out:
            out.append(">")
        out.append(f"> {ln}")
    return out + [""] if out else []


# ---------------------------------------------------------------------------
# 본문 렌더링 — 00_feature_scope.md
# ---------------------------------------------------------------------------

def _unbound_marker() -> str:
    """WI 대응 확정 실패를 산출물에 적는 문구 — SoT `wi_matching.disclosure.unbound`."""
    m = str((planning_common.wi_matching().get("disclosure") or {}).get("unbound") or "").strip()
    if not m:
        raise ValueError("SoT wi_matching.disclosure.unbound 미선언 — 공시 문구를 "
                         "렌더러가 대신 짓지 않는다")
    return m


def render_scope(log: dict, steps: dict, synth: dict) -> str:
    wb = log["wi_binding"]
    te = wb.get("binding_rule") or {}
    seed = wb.get("catalog_seed") or {}
    L = [f"# {log['feature_keyword']} — 다루는 범위와 근거", ""]

    L += ["## feature 정의", "",
          f"- 질의 키워드: `{log['feature_keyword']}`",
          f"- 표준 WI 코드: {', '.join('`%s`' % c for c in wb['codes']) or '없음'}",
          f"- release: {wb['release'] or '미판정'}"]
    definition = [str(x) for x in (synth.get("definition") or [])]
    if definition:
        L += definition + [""]
    else:
        L += [f"- 정의 서술: {PENDING} — 아래 근거와 레이어별 근거를 읽고 이 feature 가 "
              "무엇인지 서술한다.", ""]

    L += ["## 이 feature 를 무엇으로 특정했는가", ""]
    if not wb["bound"]:
        # 공시 문구는 SoT 한 자리에서 온다. 렌더러가 문구를 따로 지으면 같은 문장을
        # 대조하는 게이트와 어긋난다 — 어긋나도 아무도 모르는 자리라 문구를 빌려 온다.
        L += [f"**{_unbound_marker()}** — 이 feature 를 표준 WorkItem 하나로 특정하지 못했다. "
              "WI 활동량·연구 동향은 특정을 전제로 하므로 이 산출물에서 비운다.", ""]
    else:
        L += [f"- 특정 근거: {te.get('reason') or 'Tdoc 제목 검색어 일치'}",
              f"- 일치 조건: `{te.get('rule') or '-'}`",
              f"- 제목 일치 규칙: {te.get('title_match_predicate') or '-'}",
              f"- 제목이 검색어와 맞은 Tdoc 총계: {_num(te.get('title_match_total'))}건 "
              f"(차순위 후보 {_pair_label(te.get('runner_up'))})",
              ""]
        rows = [[e["wg"], e["tdoc_count"], e["cr_count"]] for e in wb["evidence"]]
        rows.append(["**합계**", sum(e["tdoc_count"] for e in wb["evidence"]),
                     sum(e["cr_count"] for e in wb["evidence"])])
        L += _table(["WG", "Tdoc", "CR"], "lrr", rows)
        # 한 지면에 두 모집단이 서면 독자는 큰 수를 앞 문장의 수로 읽는다. 두 수를 세는
        # 술어가 다르다는 사실을 수 옆에 적지 않으면, 어느 쪽을 쓸지 고를 근거가 없다.
        L += _note("이 표의 합계는 WI 코드가 맞은 Tdoc 과 CR 이다. 위의 총계와 다른 수다 — "
                   "위는 제목이 맞은 Tdoc 을 세고, 이 표는 WI 코드가 맞은 Tdoc 을 센다. "
                   "세는 대상이 달라 두 수는 맞을 이유가 없다.")
        L += _table(["집계 항목", "내용"], "ll",
                    [["집계 의미",
                      "CR 은 Tdoc 의 한 갈래라 CR 건수는 Tdoc 건수 안에 든다 — 두 값을 더하지 "
                      "말 것. 코드별 건수는 코드마다 따로 센 것이라, 한 Tdoc 이 두 코드 변종에 "
                      "걸리면 코드별 합이 WG 총계를 넘을 수 있다."],
                     ["분모 주의",
                      "전체 Tdoc 대비 비율은 주장하지 않는다 — 모아 둔 총수가 수집 상한인지 "
                      "확인되지 않았다. 이 feature 안의 절대 건수와 WG 사이 비교만 쓴다."],
                     ["꼬리 주의",
                      "마지막 회의 구간의 낮은 값은 활동이 줄어든 것일 수도 수집 경계일 수도 "
                      "있다 — 둘을 가르지 않은 채 '종료' 로 읽지 않는다."]])

    dist = te.get("release_distribution") or []
    L += ["## release 범위", ""]
    if dist:
        pairs = [(d[0], d[1]) if isinstance(d, (list, tuple)) else (d, None) for d in dist]
        L += _table(["순위", "release", "건수"], "rlr",
                    [[i, f"**{r}**" if i == 1 else r, "-" if n is None else n]
                     for i, (r, n) in enumerate(pairs, 1)])
        L += _note("1위가 지배적 release 다. 소수 분포를 무시하지 않는다 — release 를 가로지르는 "
                   "주장은 그 release 의 근거로 따로 받쳐야 한다.")
    else:
        L += [plan_doc.absence_phrase("not_found", "release 분포"), ""]

    L += ["## SPECTRA 가 답할 수 있는 범위", ""]
    # 세는 기준은 회수 판정이 아니라 대상 표준의 규범 본문 근거 보유다 — 앞 문장이
    # "표준 근거를 찾은 레이어" 라고 부르는 수이므로, 그 말이 가리키는 것을 센다.
    ans = [a for a in log["axes"] if _has_own_body(a)]
    non = [a for a in log["axes"] if not _has_own_body(a)]
    L += [f"레이어 {len(log['axes'])}개 중 표준 근거를 찾은 레이어 {len(ans)}개 · "
          f"찾지 못한 레이어 {len(non)}개.", ""]
    # 근거 상태의 이유와 경계 비고는 서로 다른 진술이다. 한 셀에 구두점 없이 붙이면 한
    # 문장처럼 읽히고 같은 spec 을 두 번 말하는 것처럼 보인다 — 열을 나눠 역할을 분리한다.
    # 열 이름과 "상태가 이유를 부르는 조건" 은 축 지도가 정한다.
    sc = plan_doc.scope_table()
    scols = list(sc.get("columns") or [])
    blank = str(sc.get("blank_cell") or "")
    if not blank:
        raise SystemExit("축 지도 scope_table 에 빈 칸 표기 선언이 없다")
    rows = []
    for a in log["axes"]:
        cell = {"레이어": f"{_axis_name(a['axis_id'])} `{a['axis_id']}`",
                "근거 상태": _axis_state(a),
                "그렇게 본 이유": _reason_cell(a) or blank,
                "경계 비고": _corpus_note(a.get("specs") or []) or blank}
        unknown = [c for c in scols if c not in cell]
        if unknown:
            raise SystemExit(f"축 지도 scope_table 이 렌더러가 못 채우는 칸을 선언했다 — {unknown}")
        rows.append([cell[c] for c in scols])
    L += _table(scols, "l" * len(scols), rows)
    L += _absence_key_lines()
    L += _note("사내 구현 사정은 이 산출물 밖이다 — 사내 모듈 맵·담당자·공수는 SPECTRA 가 "
               "수집한 표준 문서에 없다. 표준 변경 영향은 spec·절 수준까지만 특정한다.")

    L += ["## 출발점 WID 확인 상태", ""]
    wids = seed.get("wids") or []
    L.append(f"- 카탈로그: `{seed.get('file') or '-'}` / 출발점 WID: "
             + (", ".join(f"`{w}`" for w in wids) or "없음"))
    L.append(f"- 확인: `validated={str(bool(seed.get('validated'))).lower()}`")
    if not seed.get("validated"):
        L.append(f"- {seed.get('note') or '출발점 WID 미확인 — 특정 근거에서 제외하고 후보로만 쓴다.'}")
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 본문 렌더링 — 01_feature_plan.md
# ---------------------------------------------------------------------------

def _axis_item_labels() -> tuple:
    """항목 헤딩 표기. 선언 블록이 지목한 항목은 선언에서 가져온다 — 헤딩과 선언이
    갈리면 그 블록을 찾아 읽는 검사 대상이 0건이 될 수 있다."""
    base = ["해야 하는 동작", "제약값", "완료 판정", "주고받는 데이터",
            "표준 근거", "구현 전제", "확인 필요"]
    for i, key in ((0, "normative_actor_rules"), (1, "constraint_bounds"),
                   (2, "completion_criteria")):
        lab = plan_doc.item_label(key)
        if not lab:
            raise SystemExit(f"[FAIL] {key}.item_label 선언 없음 — 항목 헤딩을 세울 수 없다")
        base[i] = lab
    return tuple(base)


_AXIS_ITEMS = _axis_item_labels()
_REL_NUM_RE = re.compile(r"(\d+)")


def _rel_num(rel) -> int:
    """release 정렬 키. 미귀속(None)은 맨 뒤로 보낸다."""
    m = _REL_NUM_RE.search(str(rel or ""))
    return int(m.group(1)) if m else 10 ** 6


def _absence_key_lines() -> list:
    """부재 상태의 표기·의미·다음 확인 사항을 선언된 제목과 열로 표시한다. 제목이나 상태 선언이 없으면 빈 목록을 반환한다."""
    kb = plan_doc.absence_key_block()
    axes = plan_doc.absence_vocabulary().get("axes") or []
    if not kb.get("heading") or not axes:
        return []
    L = [f"**{kb['heading']}** — {kb.get('intro', '')}".rstrip(" —"), ""]
    L += _table([str(c) for c in (kb.get("columns") or [])], "lll",
                [[a.get("surface", ""), a.get("gloss", ""), a.get("reader_next", "")]
                 for a in axes])
    return L


def _verdict_cell(v) -> str:
    """기계 토큰을 본문에 내지 않는다 — 표기는 축 지도가 선언한 값만 쓴다."""
    surf = verdict_surface()
    key = str(v)
    if key not in surf:
        raise ValueError(f"근거 상태 {key!r} 의 독자 표기 미선언 — "
                         "축 지도 audience_vocabulary.verdict_surface 를 먼저 채운다")
    return str(surf[key])


def _has_own_body(a: dict) -> bool:
    """이 레이어가 대상 표준의 규범 본문에서 근거를 세웠는가."""
    return (a.get("verdict") == planning_common.VERDICT_RECOVERED
            and bool(planning_common.own_body_specs(a)))


def _axis_state(a: dict) -> str:
    """대상 표준의 규범 본문 근거 보유 여부와 회수 판정을 함께 사용해 선언된 독자 표기를 고른다."""
    if a.get("verdict") == planning_common.VERDICT_RECOVERED and not _has_own_body(a):
        key = str((planning_common.axis_title_correspondence() or {}).get("no_own_body_state") or "").strip()
        if not key:
            raise ValueError("축 지도 axis_title_correspondence.no_own_body_state 미선언 — "
                             "규범 본문 근거가 없는 레이어의 표기를 코드가 짓지 않는다")
        return _verdict_cell(key)
    return _verdict_cell(a["verdict"])


def _reason_cell(a: dict) -> str:
    """근거 상태를 그렇게 본 이유를 독자 어휘로 짓는다.

    로그의 `verdict_reason` 은 Step 1 이 남긴 기계 기록이라 생산 장치의 말이 섞여 있다.
    본문에 그대로 옮기면 독자 어휘 계약이 데이터 경로로 우회되므로, 여기서 로그의 구조
    필드(대상 표준 · 어휘 갈래 소진 여부 · 전수 대조 행)로부터 문장을 다시 짓는다.
    """
    v = str(a.get("verdict") or "")
    if v == planning_common.VERDICT_RECOVERED:
        if _has_own_body(a):
            return ""
        # 상태 칸이 "규범 본문 근거 못 찾음" 으로 서는데 이유 칸이 비면, 상태를 그렇게 본
        # 까닭이 어느 자리에도 없다. 상태를 가른 양은 "대상 표준의 근거가 어느 종류의 문서에
        # 섰는가" 이므로 그 양을 여기서 이름한다.
        kinds, n = set(), 0
        tgt = {str(x) for x in (a.get("specs") or [])}
        for pr in a.get("probes") or []:
            k = _collection_kind(pr.get("collection"))
            for h in pr.get("hits") or []:
                if str(h.get("spec") or "").strip() in tgt:
                    kinds.add(k)
                    n += 1
        if not n:
            return ("찾은 근거가 이 레이어 대상 표준 밖에만 있다 — "
                    "대상 표준의 규범 본문에 선 근거는 없다.")
        return (f"이 레이어 대상 표준에서 찾은 근거 {n}건이 전부 {_kind_surfaces(kinds)} 에 "
                "있다 — 대상 표준의 규범 본문에 선 근거는 없다.")
    specs = [str(x) for x in (a.get("specs") or [])]
    rows = [r for r in (a.get("census") or []) if isinstance(r, dict)]
    idents = [r for r in rows if r.get("identity")]
    lanes = a.get("lanes_exhausted") or {}
    surf = lane_surface()

    if v == planning_common.VERDICT_OUT_OF_CORPUS:
        missing = [x for x in specs if not spec_registry.is_in_corpus(x)]
        if missing:
            return ("대상 표준 " + ", ".join(missing) + " 이 SPECTRA 수집 목록에 없다 — "
                    "수집 여부는 근거 목록의 수집 범위 근거에 적었다.")
        if rows and not any(int(r.get("total") or 0) > 0 for r in rows):
            return "이 레이어의 대상 표준으로 좁히면 찾을 본문이 한 건도 없다."
        return "대상 표준 본문이 SPECTRA 수집 범위 안에 없다."

    if v == planning_common.VERDICT_INCONCLUSIVE:
        open_lanes = [str(surf.get(ln, ln)) for ln, ok in lanes.items() if not ok]
        if open_lanes:
            return ("검색 어휘 Path " + ", ".join(open_lanes) + " 를 아직 다 쓰지 않았다 — "
                    "다 쓰기 전에는 규정이 없다고 적지 않는다.")
        hit = [r for r in idents if int(r.get("matched") or 0) > 0]
        if hit:
            ev = _census_claims(hit, partial=_census_partial(a))
            return ("검색어가 겹치는 본문은 있으나 뜻으로 확인된 본문이 없다 — 그것만으로 "
                    f"표준 근거가 있다고 적지 않는다: {ev}")
        if not idents:
            return "이 레이어를 가리키는 검색어로 표준 본문 전체를 검색한 기록이 없어 판정을 닫지 않았다."
        return "표준 근거를 찾지 못했고, 규정이 없다고 단정할 근거도 아직 없다."

    if v == planning_common.VERDICT_ABSENT:
        claims = _census_claims(idents, partial=_census_partial(a))
        tail = (" — " + claims) if claims else ""
        return ("검색어를 다 쓰고 대상 표준 본문 전체를 검색했는데 일치가 한 건도 "
                f"없다{tail}")
    return "판정 사유 미기재"


def _ev_cell(ev) -> str:
    """chunkId를 백틱으로 감싸 선언된 구분자로 연결한다. 유효한 id가 없으면 PENDING을 반환한다."""
    src = ev if isinstance(ev, (list, tuple)) else [ev]
    xs = [str(x).strip() for x in src if x is not None and str(x).strip()]
    return plan_doc.body_citation()["separator"].join(f"`{x}`" for x in xs) if xs else PENDING


def _bound_cell(v) -> str:
    """제약 값이 비어 있으면 PENDING으로 표시하고, 있으면 공백을 제거한 문자열을 반환한다."""
    s = "" if v is None else str(v).strip()
    return s or PENDING


def _actor_group(surface, groups: dict) -> str:
    """주체 표기를 actor_surfaces에 포함하는 첫 담당 그룹 id를 반환한다. 없으면 빈 문자열을 반환한다."""
    s = str(surface or "").strip()
    for gid, g in groups.items():
        if s in g["actor_surfaces"]:
            return gid
    return ""


def _is_generic_actor(surface, groups: dict) -> bool:
    """주체 표기가 어느 그룹의 generic_surfaces에 포함되는지 확인한다."""
    s = str(surface or "").strip()
    return any(s in g["generic_surfaces"] for g in groups.values())


def _axis_group(aid: str, groups: dict) -> str:
    """축 id를 owning_axes에 포함하는 첫 담당 그룹 id를 반환한다. 없으면 빈 문자열을 반환한다."""
    for gid, g in groups.items():
        if str(aid) in g["owning_axes"]:
            return gid
    return ""


def _route_owner(row, aid: str, groups: dict, actors: dict) -> tuple:
    """항목의 (담당 그룹, 배정 경로)를 반환한다.

    세분 주체의 그룹을 우선한다. 총칭 주체는 side가 일치하는 축 소유 그룹에 배정하고, 해당 그룹이 없으면 선언된 fallback을 사용한다."""
    surface = str((row or {}).get("actor") or "").strip() if isinstance(row, dict) else ""
    if surface:
        gid = _actor_group(surface, groups)
        if gid and not _is_generic_actor(surface, groups):
            return gid, "actor"
        ax = _axis_group(aid, groups)
        if ax and gid and groups[ax].get("side") == groups[gid].get("side"):
            return ax, "axis"
        if gid:
            return gid, "actor"
    ax = _axis_group(aid, groups)
    if ax:
        return ax, "axis"
    return owner_fallback(), "fallback"


def _axis_owners(a: dict, synth: dict, groups: dict, actors: dict, order: list) -> list:
    """레이어 항목에 배정된 담당을 문서 순서로 반환한다. 항목 배정이 없으면 owning_axes의 담당, 그마저 없으면 fallback 담당을 반환한다."""
    aid = a["axis_id"]
    got = []
    for key in ("actions", "bounds", "completion"):
        for row in _synth_rows(synth, aid, key):
            gid, _ = _route_owner(row, aid, groups, actors)
            if gid and gid not in got:
                got.append(gid)
    hit = [g for g in order if g in got]
    if hit:
        return hit
    ax = _axis_group(aid, groups)
    return [ax] if ax else [owner_fallback()]


def _tier_cell(tier: str, term: str) -> str:
    """채택 갈래 — 인용문 일치 갈래는 연결 지점만 봐서는 사유가 안 보이므로 어휘를 같은 칸에 밝힌다."""
    if not tier:
        return "미상"
    surface = _machine_surface("join_tier_surface", tier)
    return f"{surface} (`{term}`)" if term else surface


def control_map() -> dict:
    """제어 아티팩트 대응 선언. 열·표기·연결 규칙을 코드가 갖지 않는다."""
    d = _axis_map().get("control_artifact_map") or {}
    for key in ("side_columns", "table", "render", "linkage", "artifact_kinds"):
        if not d.get(key):
            raise ValueError(f"축 지도 control_artifact_map.{key} 미선언 — "
                             "제어 아티팩트 표를 코드가 짓지 않는다")
    return d


# 아티팩트 이름 대조는 렌더러와 게이트가 공통 plan_doc 함수를 사용한다.
_ctrl_suffix = plan_doc.artifact_suffix_re
_ctrl_registry = plan_doc.artifact_registry
_ctrl_name_re = plan_doc.artifact_name_re
_ctrl_spans = plan_doc.artifact_spans


def _ctrl_hits(step: dict, side_kinds: list, reg: dict, bodies: dict) -> tuple:
    """단계에 연결된 아티팩트 이름과 근거 id를 찾는다. 단계 서술에는 있지만 근거 본문에서 확인되지 않은 이름은 별도로 반환한다."""
    text = str(step.get("text") or "")
    nonuse = plan_doc.artifact_nonuse_spans(step)
    ev_body = "\n".join(str(bodies.get(c) or "") for c in (step.get("evidence") or []))
    per_kind, unresolved, sites = {}, {}, []
    for kind in side_kinds:
        keys = sorted((reg.get(kind) or {}).items())
        in_text = _ctrl_spans([k for k, _ in keys], kind, text)
        in_text = {key: kept for key, spans in in_text.items()
                   if (kept := [(a, b) for a, b in spans
                                if not any(x <= a and b <= y for x, y in nonuse.get(kind, []))])}
        in_body = _ctrl_spans(list(in_text), kind, ev_body)
        how = ((control_map()["linkage"].get("name_match") or {})
               .get("display_by_kind") or {}).get(kind)
        if how not in ("matched_surface", "definition_title"):
            raise ValueError(f"축 지도 name_match.display_by_kind 에 {kind} 미선언 — "
                             "행에 적을 이름을 코드가 고르지 않는다")
        names, missed = [], []
        for key, (disp, ids, _path) in keys:
            if key not in in_text:
                continue
            stated = {text[a:b] for a, b in in_text[key]}
            explicit = {s for s in stated if _ctrl_suffix().search(s)}
            if key not in in_body:
                missed.extend(sorted(explicit) or [disp])
                continue
            if how == "matched_surface":
                surfaces = {ev_body[a:b] for a, b in in_body[key]}
                if explicit:
                    # A shared parent ASN.1 body can contain r18 and v1900.
                    # A suffix explicitly named by this step is evidence to match,
                    # rather than a request to select the longest source spelling.
                    rx = _ctrl_name_re(key, kind)
                    fold = bool(rx and rx.flags & re.IGNORECASE)
                    identity = (lambda s: s.lower()) if fold else (lambda s: s)
                    matched = sorted(s for s in surfaces
                                     if any(identity(s) == identity(w) for w in explicit))
                    missed.extend(sorted(w for w in explicit
                                         if not any(identity(s) == identity(w) for s in surfaces)))
                    names.extend(matched)
                    if matched:
                        sites.extend(ids)
                    continue
                disp = max(sorted(surfaces), key=len)
            names.append(disp)
            sites.extend(ids)
        per_kind[kind], unresolved[kind] = names, missed
    return per_kind, unresolved, sites


def _ctrl_block(lane: dict, side: str, reg: dict, bodies: dict) -> list:
    """갈래 절 안에 서는 단계별 제어 아티팩트 표. 위 단계 표와 번호로 잇는다."""
    decl = control_map()
    kinds = {k["id"]: k for k in decl["artifact_kinds"]}
    side_kinds = [k for k in (decl["side_columns"].get(side) or []) if k in kinds]
    steps = [x for x in (lane.get("steps") or []) if isinstance(x, dict)]
    if not side_kinds or not steps:
        return []
    tb, rd = decl["table"], decl["render"]
    if not plan_doc.artifact_unmapped_states():
        raise ValueError("축 지도 control_artifact_map.unmapped_axes.states 미선언 — "
                         "빈 칸의 축을 코드가 고르지 않는다")
    ev_obj = plan_doc.artifact_unmapped_evidence_objects()
    if not ev_obj:
        raise ValueError("축 지도 unmapped_axes.evidence_column.objects 미선언")
    cols = [tb["number_column"], tb["step_column"]] + \
           [kinds[k]["column"] for k in side_kinds] + [tb["evidence_column"]]
    rows, covered = [], 0
    for i, st in enumerate(steps, 1):
        per_kind, unresolved, sites = _ctrl_hits(st, side_kinds, reg, bodies)
        got = any(per_kind[k] for k in side_kinds)
        covered += 1 if got else 0
        cells = []
        for k in side_kinds:
            parts = ([", ".join(f"`{n}`" for n in per_kind[k])] if per_kind[k] else [])
            miss = unresolved[k]
            if miss or not parts:
                if miss:
                    parts.append(plan_doc.artifact_unmapped_state(
                        "named_but_unresolved", column=kinds[k]["column"],
                        names=", ".join(f"`{n}`" for n in sorted(set(miss)))))
            for role in ("background", "not_used"):
                mentions = [m["name"] for m in st.get("artifact_mentions", [])
                            if m["kind"] == k and m["role"] == role]
                if mentions:
                    parts.append(plan_doc.artifact_unmapped_state(
                        role, column=kinds[k]["column"],
                        names=", ".join(f"`{n}`" for n in sorted(set(mentions)))))
            if not parts:
                parts.append(plan_doc.artifact_unmapped_state("not_named", column=kinds[k]["column"]))
            cells.append("<br>".join(parts))
        if sites:
            ev = _ev_cell(sorted(set(sites)))
        else:
            sid = ("named_but_unresolved" if any(unresolved[k] for k in side_kinds)
                   else "not_named")
            ev = plan_doc.absence_phrase(
                next(x["axis"] for x in plan_doc.artifact_unmapped_states()
                     if str(x.get("id")) == sid), ev_obj[sid])
        rows.append([i, _para(_first_sentence(st.get("text")))] + cells + [ev])
    L = [f"**{rd['heading']}**", ""]
    L += _table(cols, "r" + "l" * (len(cols) - 1), rows)
    L += _note(str(rd["coverage_form"]).format(
        label=rd["coverage_label"], steps=len(steps), covered=covered))
    return L


def _ctrl_bodies(synth: dict, bodies: dict) -> dict:
    """갈래 단계에서 인용한 청크의 본문만 반환한다. 이름 포함 여부를 대조하므로 같은 id의 컬렉션별 본문을 합친다."""
    want = {c for lane in (synth.get("procedure_lanes") or [])
            for st in (lane.get("steps") or []) if isinstance(st, dict)
            for c in (st.get("evidence") or [])}
    return {c: bodies.any_text(c) for c in want}


def _first_sentence(text) -> str:
    """단계 칸에 실을 첫 문장. 자르는 자리는 문장 경계이며 글자 수가 아니다."""
    s = str(text or "").strip()
    m = re.search(r"(?<=다\.)\s", s)
    return s[:m.start()] if m else s


def _lane_prefix() -> str:
    return str((procedure_lanes_doctrine().get("render") or {}).get("section_prefix") or "")


def _lane_trigger_label() -> str:
    return str((procedure_lanes_doctrine().get("render") or {}).get("trigger_label") or "")


def _assert_row_release(rows: list) -> None:
    """식별자 등록부의 최소 release보다 낮게 선언된 행을 확인하면 렌더를 중단한다. 행의 release 값은 자동 변경하지 않는다."""
    # 빈 등록부는 이 범위에서 아는 식별자가 없다는 뜻이다. min_release 의 None 계약을
    # 유지하여 미판정으로 남기며, 조회 오류는 그대로 전파한다.
    release_registry.index()
    bad = []
    for r in rows:
        want = plan_doc.release_sort_key(r.get("release"))
        for tok in plan_doc.INLINE_CODE_RE.findall(_action_bullet(r)):
            need = release_registry.min_release(str(tok).strip())
            if need is not None and need > want:
                bad.append(f"`{tok}` → Rel-{need} 인데 선언은 {r.get('release')}")
    if bad:
        raise ValueError(
            "행이 든 식별자가 요구하는 release 보다 낮게 선언된 행 "
            f"{len(bad)}건 — " + " · ".join(bad[:5])
            + " — synthesis.json 의 해당 행 release 를 corpus 이름에 맞춘 뒤 다시 낸다")


def _group_by_release(rows: list) -> list:
    """행위 항목을 release 로 가른다 — 낮은 release 가 기본, 그 위가 delta."""
    _assert_row_release(rows)
    buckets: dict = {}
    for r in rows:
        rel = r.get("release") or None
        buckets.setdefault(rel, []).append(r)
    keys = sorted([k for k in buckets if k], key=_rel_num)
    if None in buckets:
        keys.append(None)
    return [(k, buckets[k]) for k in keys]


def _rel_heading(rel, base) -> str:
    """release 묶음 제목. 표기는 축 지도 release_attribution.label_surface 정본을 따른다."""
    surf = (release_attribution().get("label_surface") or {})
    if not surf:
        raise ValueError("축 지도 release_attribution.label_surface 미선언 — "
                         "release 묶음 표기를 코드가 짓지 않는다")
    if rel is None:
        return str(surf["untagged"])
    if base is None or rel == base:
        return str(surf["base"]).format(release=rel, base=base)
    return str(surf["delta"]).format(release=rel, base=base)


def _action_bullet(row: dict) -> str:
    actor = str(row.get("actor") or "").strip()
    text = _para(row.get("text"))
    head = f"- **[{actor}]** " if actor else "- "
    return f"{head}{text}{plan_doc.body_citation()['tail']}{_ev_cell(row.get('evidence'))}"


def _owner_rows(rows: list, owner: str, aid: str, groups: dict, actors: dict) -> list:
    """담당 장으로 거르기. 배정은 owner_groups.route 하나가 정하고 여기서 다시 정하지 않는다."""
    return [r for r in rows if _route_owner(r, aid, groups, actors)[0] == owner]


def _route_counts(rows: list, aid: str, groups: dict, actors: dict) -> dict:
    """배정 경로별 건수 — 이 축의 항목이 어떤 근거로 어느 장에 갔는지 세어 둔다."""
    out = {}
    for r in rows:
        gid, path = _route_owner(r, aid, groups, actors)
        out.setdefault(gid, {"actor": 0, "axis": 0, "fallback": 0})
        out[gid][path] += 1
    return out


# 렌더 순서상 아직 번호가 없는 소절은 임시 표기로 참조한다.
# 문서 생성 후 실제 소절 번호로 치환하며, 대응 번호가 없으면 중단한다.
_SITE_MARK = "\x00site\x00{owner}\x00{axis}\x00"
_SITE_RE = re.compile("\x00site\x00([^\x00]*)\x00([^\x00]*)\x00")
_JSITE_MARK = "\x00jsite\x00{owner}\x00{kind}\x00"
_JSITE_RE = re.compile("\x00jsite\x00([^\x00]*)\x00([^\x00]*)\x00")


def _site_mark(gid: str, aid: str) -> str:
    return _SITE_MARK.format(owner=gid, axis=aid)


def _judgment_site_mark(gid: str, kid: str) -> str:
    """담당 장의 판정 소절을 참조하는 임시 표기를 반환한다. 실제 소절 번호는 렌더 완료 후 치환한다."""
    return _JSITE_MARK.format(owner=gid, kind=kid)


def _resolve_sites(ctx: dict, text: str) -> str:
    """렌더 중 남긴 자리표를 실제 소절 좌표로 바꾼다. 대응 좌표가 없으면 ValueError를 발생시킨다."""
    def sub(m):
        gid, aid = m.group(1), m.group(2)
        coord = ctx["axis_site"].get((gid, aid))
        if not coord:
            raise ValueError(f"레이어 `{aid}` 를 담당 `{gid}` 장에서 미뤘는데 그 장에 "
                             "소절 좌표가 없다 — 가리킬 자리 없이 미룬 것이다")
        return f"§{coord}"

    def jsub(m):
        gid, kid = m.group(1), m.group(2)
        coord = ctx["judgment_site"].get((gid, kid))
        if not coord:
            raise ValueError(f"판정 `{kid}` 를 담당 `{gid}` 장에서 가리켰는데 그 장에 "
                             "그 판정 소절이 없다 — 이름만 있고 갈 자리가 없는 참조다")
        return f"§{coord}"

    return _JSITE_RE.sub(jsub, _SITE_RE.sub(sub, text))


def _elsewhere(ctx: dict, aid: str, owner: str) -> str:
    """같은 레이어가 포함된 다른 담당 장의 소절 참조를 반환한다."""
    ref = [_site_mark(g, aid) for g in ctx["placement"][aid]
           if g != owner and g in ctx["owner_ref"]]
    return ", ".join(ref)


def _kind_elsewhere(ctx: dict, aid: str, owner: str, key: str) -> str:
    """같은 레이어의 지정한 항목 종류를 실제로 포함하는 다른 담당 장의 소절 참조를 반환한다. 없으면 빈 문자열을 반환한다."""
    rows = _synth_rows(ctx["synth"], aid, key)
    at = [_site_mark(g, aid) for g in ctx["placement"][aid]
          if g != owner and g in ctx["owner_ref"]
          and _owner_rows(rows, g, aid, ctx["groups"], ctx["actors"])]
    return ", ".join(at)


# --- 레이어 소절 -------------------------------------------------------------

def _gap_reader_labels(gap: dict) -> tuple:
    """공백의 종류와 상태를 선언된 독자 표기로 반환한다. 알 수 없는 토큰이면 ValueError를 발생시킨다."""
    kind = str(gap.get("gap_id") or "").rsplit(".", 1)[-1]
    label = _gap_surfaces().get(kind)
    if not label:
        raise ValueError(f"공백 종류 `{kind}` 의 독자 표기 미선언 — "
                         "audience_vocabulary.gap_surface 에 올린다")
    status = _gap_status_surfaces().get(str(gap.get("status") or ""))
    if not status:
        raise ValueError(f"공백 상태 `{gap.get('status')}` 의 독자 표기 미선언 — "
                         "audience_vocabulary.gap_status_surface 에 올린다")
    return label, status


def _lane_names(synth: dict) -> dict:
    return {str(l.get("id")): str(l.get("name") or "")
            for l in (synth.get("procedure_lanes") or []) if isinstance(l, dict)}


def _anchor_cell(synth: dict, c: dict) -> str:
    """완료 판정의 갈래·단계 연결을 표시한다. 연결이 없으면 선언된 표기를 사용하고, 존재하지 않는 갈래를 참조하면 중단한다."""
    tbl = (completion_criteria().get("table") or {})
    absent = str(tbl.get("anchor_absent_surface") or "")
    sep = str(tbl.get("anchor_separator") or "")
    if not absent or not sep:
        raise ValueError("완료 판정 표의 anchor_absent_surface · anchor_separator 미선언")
    a = c.get("anchor")
    if not isinstance(a, dict):
        return absent
    lid = str(a.get("lane") or "")
    name = _lane_names(synth).get(lid, "")
    nums = [str(n) for n in (a.get("steps") or [])]
    if not name or not nums:
        raise ValueError(f"완료 판정과 절차 단계의 연결을 확인할 수 없다 — 갈래 `{lid}` 단계 {nums}")
    return f"{name}{sep}{', '.join(nums)}"


def _render_axis(a: dict, ctx: dict, owner: str, chno: int, sub: int) -> list:
    """담당 장 안에 레이어 소절과 일곱 항목의 하위 헤딩을 생성한다.

    첫 비어 있지 않은 줄은 audit_feature_plan.verdict_re가 인식하는 근거 상태 표기다.
    주 장 외의 소절에서는 레이어 단위 근거 기록 대신 주 장 참조를 표시한다."""
    aid = a["axis_id"]
    log, synth, actors = ctx["log"], ctx["synth"], ctx["actors"]
    ogroups = ctx["groups"]
    rows = ctx["cites"].get(aid) or []
    primary = ctx["placement"][aid][0] == owner
    other = _elsewhere(ctx, aid, owner)
    recovered = a["verdict"] == planning_common.VERDICT_RECOVERED
    # 레이어 대상 표준의 규범 본문에서 근거를 회수한 spec 목록.
    own = planning_common.own_body_specs(a)
    reason = _reason_cell(a)
    if not reason and not own:
        reason = (str(planning_common.axis_title_correspondence()["absence_marker"])
                  + " — 이 절은 그 이름이 약속하는 규정을 대지 못한다.")
    empty = plan_doc.absence_phrase("not_applicable", reason or "표준 근거를 찾지 못했다")

    acts = _owner_rows(_synth_rows(synth, aid, "actions"), owner, aid, ogroups, actors)
    bounds = _owner_rows(_synth_rows(synth, aid, "bounds"), owner, aid, ogroups, actors)
    comp = _owner_rows(_synth_rows(synth, aid, "completion"), owner, aid, ogroups, actors)
    # 한 레이어가 여러 담당 장에 나뉘면 항목 종류마다 행선이 다르다. 종류별로 물어 두지 않으면
    # 값을 가진 장이 아니라 이 레이어가 선 장 전부를 가리키게 된다.
    bounds_at = _kind_elsewhere(ctx, aid, owner, "bounds")
    comp_at = _kind_elsewhere(ctx, aid, owner, "completion")
    tail = f" (다른 담당의 몫은 {other} 에 있다)" if other else ""

    # 이름 색인에서도 사용할 수 있도록 여기서 정한 소절 번호를 기록한다.
    ctx["axis_site"][(owner, aid)] = f"{chno}.{sub}"
    L = [f"### {chno}.{sub} {_axis_name(aid)} {_spec_heading_specs(a['specs'])}", "",
         f"근거 상태: {_axis_state(a)}", ""]
    if rows and not own:
        # 근거는 섰는데 그것이 전량 이 레이어 대상 spec 밖에서 왔다. 이때 소절을 비우는 것이
        # 판정이고, 다른 spec 근거로 칸을 채우면 그 spec 이 이 레이어를 규정한다고 읽힌다.
        # 소절이 비었다는 사실을 spec 별 고지보다 먼저 적는다 — 뒤의 고지가 "아래 서술" 을
        # 전제로 문장을 세우기 때문에, 순서가 뒤집히면 없는 서술을 있는 것으로 읽게 된다.
        L += _note(str(planning_common.axis_title_correspondence()["absence_note"]))
    L += _note(_corpus_note(a.get("specs") or []))
    L += _note(_zero_recovery_note(a))
    L += _note(_cross_axis_only_note(a))
    if primary and rows:
        # 전체 회수 건수와 표시 건수를 함께 기록해 표시 상한에 의한 생략을 알린다.
        L += _note(str(citation_order()["surface"]).format(
            found=a["serialized"]["used_hits"], cited=len(rows)))

    # ① 해야 하는 동작
    L += _head(_AXIS_ITEMS[0])
    if acts:
        groups = _group_by_release(acts)
        base = next((k for k, _ in groups if k), None)
        for rel, rs in groups:
            L += [f"##### {_rel_heading(rel, base)}", ""]
            L += [_action_bullet(r) for r in rs] + [""]
    elif own and rows and primary:
        L += [f"{PENDING} — 아래 표준 근거를 읽고 이 레이어에서 "
              f"{ctx['owner_name'][owner]} 담당이 수행해야 하는 동작을 주체·release 와 함께 적는다.", ""]
    elif own and rows:
        L += [plan_doc.absence_phrase(
                  "not_found",
                  f"이 레이어에서 {ctx['owner_name'][owner]} 몫으로 규정된 동작{tail}"), ""]
    else:
        L += [empty, ""]

    # ② 제약값
    L += _head(_AXIS_ITEMS[1])
    bcols = list((constraint_bounds().get("table") or {}).get("columns") or [])
    if bounds:
        L += _table(bcols, "l" * len(bcols),
                    [[_para(b.get("item")), _bound_cell(b.get("min")), _bound_cell(b.get("max")),
                      _para(b.get("unit")) or "-", _ev_cell(b.get("evidence"))] for b in bounds])
    elif bounds_at:
        L += [f"이 레이어의 {_AXIS_ITEMS[1]}{plan_doc.josa(_AXIS_ITEMS[1], '은/는')} "
              f"{bounds_at} 에 있다.", ""]
    elif own and rows and primary:
        L += [f"{PENDING} — 구현자가 크기를 결정해야 하는 값(capability 상한 · 타이머 · 카운터 · "
              "개수 제약)을 찾아 양끝을 적는다. 표준이 끝을 정하지 않으면 `규정 없음`, "
              "찾아봤는데 못 찾았으면 `근거 못 찾음`.", ""]
    elif own and rows:
        L += [plan_doc.absence_phrase(
                  "not_found",
                  f"이 레이어에서 {ctx['owner_name'][owner]} 몫으로 규정된 {_AXIS_ITEMS[1]}"
                  + tail), ""]
    else:
        L += [empty, ""]

    # ③ 완료 판정
    L += _head(_AXIS_ITEMS[2])
    if comp:
        ccols = list((completion_criteria().get("table") or {}).get("columns") or [])
        L += _table(ccols, "l" * len(ccols),
                    [[_para(c.get("reading")), _anchor_cell(synth, c), _para(c.get("outcome")),
                      _para(c.get("observation")), _ev_cell(c.get("evidence"))] for c in comp])
    elif comp_at:
        L += [f"이 레이어의 {_AXIS_ITEMS[2]}{plan_doc.josa(_AXIS_ITEMS[2], '은/는')} "
              f"{comp_at} 에 있다.", ""]
    elif own and rows and primary:
        L += [f"{PENDING} — 절차 성공 시점과 구현 완료 기준 두 독해를 모두 적고, "
              "성공을 적었으면 그 짝인 실패(타이머 만료 · 재시도 소진 · 복구 진입)를 같은 자리에 적는다.", ""]
    elif own and rows:
        L += [plan_doc.absence_phrase(
                  "not_found",
                  f"이 레이어에서 {ctx['owner_name'][owner]} 몫으로 규정된 {_AXIS_ITEMS[2]}"
                  + tail), ""]
    else:
        L += [empty, ""]

    # ④ 주고받는 데이터
    L += _head(_AXIS_ITEMS[3])
    if not primary:
        L += [f"{other} 의 같은 레이어 절에 있다.", ""] if other else [empty, ""]
    else:
        ms = ctx["means"].get(aid) or []
        full_jn = _axis_joins(log["cross_layer_joins"], aid, None)
        jn = full_jn[:ctx["top"]]
        if jn:
            if ms:
                L += _note("교환 수단 " + ", ".join(
                    f"{_machine_surface('exchange_means_surface', m['id'])} · 방향 {m['direction']}"
                    for m in ms))
            L += _table(["#", "연결 지점", "종류",
                         plan_doc.audience_column("join_tier_column"),
                         "잇는 레이어", "근거 ID"], "rlllll",
                        [[i, j["anchor"], _machine_surface("anchor_kind_surface", j["kind"]),
                          _tier_cell(j.get("tier") or "", j.get("term") or ""),
                          ", ".join(f"`{x}`" for x in j["others"]), f"`{j['chunkId']}`"]
                         for i, j in enumerate(jn, 1)])
            L += _note(f"상위 {len(jn)}건 / 연결 {len(full_jn)}건 — 전체는 "
                       "`retrieval_log.json` 의 `cross_layer_joins`.")
        else:
            L += [plan_doc.absence_phrase("not_applicable", "이 레이어에서 성립한 레이어 간 연결이 없다"), ""]
        contacts = _axis_contacts(ctx["step2"], aid, ctx["base"], ctx["top"])
        if contacts:
            for reason in dict.fromkeys(c.get("reason") for c in contacts):
                L += _note("연결 미확정 후보(근거로 쓰지 않음) — " + str(reason) + ": "
                           + ", ".join(f"`{c.get('anchor')}`" for c in contacts
                                       if c.get("reason") == reason))

    # ⑤ 표준 근거
    L += _head(_AXIS_ITEMS[4])
    if not primary:
        L += [f"{other} 의 같은 레이어 절에 있다 — 같은 검색 결과이므로 되풀이하지 않는다.", ""] \
            if other else [empty, ""]
    elif rows:
        L += _table(["#", "spec · 절", "근거 ID",
                     plan_doc.audience_column("probe_method_column"),
                     "유사도", "검색 질의"], "rlllrl",
                    [[i, _site(r), f"`{r['chunkId']}`",
                      _machine_surface("probe_method_surface", r["kind"]),
                      _fmt_score(r["score"]), f"`{r['query']}`"]
                     for i, r in enumerate(rows, 1)])
        L += _note(f"상위 {len(rows)}건 / 채택 {a['serialized']['used_hits']}건 "
                   "— 전체는 검색 기록(`retrieval_log.json`)에 있다.")
        off = [_spec_label(s) for s in sorted({str(r["spec"]) for r in rows})
               if s not in set(a["specs"])]
        if off:
            L += _note(f"근거의 spec 분포에 이 레이어 대상 밖 spec 포함: {', '.join(off)} "
                       "— CR 청크는 여러 spec 을 함께 담는다. 이 레이어 spec 의 규정으로 읽지 말 것.")
    else:
        L += [empty, ""]
        groups = _census_groups(a.get("census"))
        if groups:
            disp = _census_display()
            L += _table([str(c) for c in disp["columns"]], "ll" + "r" * (len(disp["columns"]) - 2),
                        [[f"`{g['collection']}`", _spec_label(g["spec"]), g["identity_terms"],
                          g["matched"], g["other_matched"], g["total"]] for g in groups])
            L += _note(str(disp["note"]))

    # ⑥ 구현 전제
    L += _head(_AXIS_ITEMS[5])
    written = _synth_block(synth, aid, "premise")
    if not primary:
        L += [f"{other} 의 같은 레이어 절에 있다.", ""] if other else [empty, ""]
    elif written:
        L += written + [""]
    elif recovered and rows:
        L += [f"{PENDING} — 구현 전제 세 Path(WI 계보 · 규범 인용 · capability 전제)를 "
              "모두 훑어 서술하고 각 항목에 근거를 붙인다.", ""]
    else:
        L += [empty, ""]

    # ⑦ 확인 필요
    L += _head(_AXIS_ITEMS[6])
    if not primary:
        L += [f"{other} 의 같은 레이어 절에 있다.", ""] if other else [empty, ""]
        return L
    gaps = _axis_gaps(ctx["step4"], aid)
    written = _synth_block(synth, aid, "open_items")
    if gaps:
        # Step 4 가 남긴 공백은 코드가 낸다 — 합성 서술이 gap 을 지우지 못하게 먼저 싣는다.
        # 공백 식별자·상태는 기계 어휘다. 본문에는 선언된 표기로만 싣고, 선언에 없는
        # 토큰을 만나면 임의 표기를 만들지 않고 중단한다.
        for g in gaps:
            label, status = _gap_reader_labels(g)
            L.append(f"- **{label}** — {_para(g.get('gap'))}")
            L.append(f"  - 확인할 것: {_para(g.get('what_to_confirm'))}")
            L.append(f"  - 상태: {status}")
        L.append("")
        if written:
            L += written + [""]
    elif written:
        L += written + [""]
    else:
        L += [plan_doc.absence_phrase("not_applicable", "Step 4가 이 레이어에 남긴 확인 항목이 없다"), ""]
    return L


# --- 판정 --------------------------------------------------------------------
#
# 판정 행은 두 비교 근거와 도출 규칙을 사용한다(judgments.evidence_form).
# 근거가 부족한 항목은 삭제하지 않고 미판정 상태와 건수를 기록한다.

def _feature_release_span(synth: dict) -> tuple:
    """행의 release 선언에서 최소·최대 release를 구한다. 산문 release_scope는 파싱하지 않는다."""
    nums = set()
    for blk in (synth.get("axes") or {}).values():
        for key in ("actions", "bounds", "completion"):
            for r in (blk.get(key) or []):
                if isinstance(r, dict):
                    n = _rel_num(r.get("release"))
                    if n < 10 ** 6:
                        nums.add(n)
    return (min(nums), max(nums)) if nums else (None, None)


def _span_surface(lo, hi) -> str:
    surf = judgment_kind("novelty").get("span_surface") or {}
    if not surf:
        raise ValueError("축 지도 judgments.kinds[novelty].span_surface 미선언")
    if lo is None:
        return str(surf["unknown"])
    return str(surf["single"]).format(low=lo) if lo == hi else \
        str(surf["range"]).format(low=lo, high=hi)


def _owner_sort(ctx: dict, gids) -> list:
    order = ctx["owner_order"]
    return sorted({g for g in gids if g},
                  key=lambda g: order.index(g) if g in order else len(order))


def _site_sort(ctx: dict, pairs) -> list:
    """중복을 제외한 (담당, 레이어) 쌍을 담당 장 순서, 레이어 순서로 정렬한다."""
    order, axes = ctx["owner_order"], ctx["axis_order"]
    seen = {(g, a) for g, a in pairs if g}
    return sorted(seen, key=lambda p: (order.index(p[0]) if p[0] in order else len(order),
                                       axes.get(p[1], len(axes))))


def _site_label(ctx: dict, pair: tuple) -> str:
    """ctx의 axis_site 좌표에서 담당 이름과 레이어 소절 번호를 표시한다. 좌표가 없으면 중단한다."""
    gid, aid = pair
    coord = ctx["axis_site"].get(pair)
    if not coord:
        raise ValueError(f"레이어 `{aid}` 가 담당 `{gid}` 장에서 소절 좌표를 얻지 못했다 — "
                         "이름 색인이 자리를 적을 수 없다")
    form = str(judgments()["anchor_index"]["site_form"])
    return form.replace("{owner}", ctx["owner_name"].get(gid, gid)).replace("{coord}", coord)


def _owner_label(ctx: dict, gid: str) -> str:
    """담당 이름과 해당 장 번호를 연결한다. 이름이 없으면 그룹 id를 사용한다."""
    return f"{ctx['owner_name'].get(gid, gid)} {ctx['owner_ref'].get(gid, '')}".strip()


def _anchor_rows(ctx: dict) -> list:
    """회수한 조인을 앵커 이름별로 합쳐 담당·축·근거 id와 본문 수록 위치를 기록한다. 본문 표시 상한 밖의 이름도 포함한다."""
    log, top = ctx["log"], ctx["top"]
    joins = log["cross_layer_joins"]
    shown: dict = {}
    for a in log["axes"]:
        aid = a["axis_id"]
        prim = (ctx["placement"].get(aid) or [None])[0]
        for j in _axis_joins(joins, aid, None)[:top]:
            shown.setdefault(str(j["anchor"]), set()).add((prim, aid))
    rows: dict = {}
    for j in joins:
        name = str(j.get("anchor") or "")
        if not name:
            continue
        axes = [str(p.get("axis")) for p in (j.get("pairs") or []) if p.get("axis")]
        owners = [g for ax in axes for g in (ctx["placement"].get(ax) or [])]
        ev = next((str(p.get("chunkId")) for p in (j.get("pairs") or []) if p.get("chunkId")), "")
        cur = rows.get(name)
        if cur is None:
            rows[name] = {"anchor": name, "kind": str(j.get("kind") or ""),
                          "owners": list(owners), "axes": list(axes), "chunkId": ev,
                          "tier": str((j.get("identity") or {}).get("tier") or "")}
        else:
            cur["owners"] += owners
            cur["axes"] += axes
    out = []
    for r in rows.values():
        r["owners"] = _owner_sort(ctx, r["owners"])
        r["axes"] = sorted(set(r["axes"]))
        r["sites"] = _site_sort(ctx, shown.get(r["anchor"]) or [])
        out.append(r)
    out.sort(key=lambda r: r["anchor"])
    return out


def _novelty_rows(ctx: dict, anchors: list) -> dict:
    """이름에서 관측한 release 표기를 feature 범위와 대조한다.

    접미사는 이름의 release 표기다. 무접미 이름만으로 도입 시점을 정하지 않으며,
    접미사 범위가 같다는 사실도 해당 feature가 이름을 만들었다는 인과 근거가 아니다.
    """
    kind = judgment_kind("novelty")
    vs, surf = kind["verdicts"], kind["registry_surface"]
    cells = kind["rule_cell"]
    judged = set(kind["judged_kinds"])
    lo, hi = _feature_release_span(ctx["synth"])
    span = _span_surface(lo, hi)
    per: dict = {}
    stats = {"undecided": 0, "total": 0, "out_of_scope": 0, "out_kinds": {}}
    out_per: dict = {}
    for a in anchors:
        # 등록부가 관할하지 않는 종류를 "판정 못 함" 으로 적으면 관할 밖인 것과 관할
        # 안인데 확인이 안 된 것이 한 모양이 된다(judgments.kinds[novelty].scope_rule).
        if a["kind"] not in judged:
            stats["out_of_scope"] += 1
            stats["out_kinds"][a["kind"]] = stats["out_kinds"].get(a["kind"], 0) + 1
            for g in (a["owners"] or [ctx["fallback"]]):
                slot = out_per.setdefault(g, {})
                slot[a["kind"]] = slot.get(a["kind"], 0) + 1
            continue
        res = release_registry.verdict(a["anchor"])
        rid = res["verdict"]
        if rid == "not_in_registry":
            verdict, cell_a = "undecided", str(surf["not_in_registry"])
        elif rid == "bare_seen":
            verdict, cell_a = "undecided", str(surf["bare_seen"])
        else:
            n = res["min_release"]
            cell_a = str(surf["suffix_min_release"]).format(release=n)
            if lo is None:
                verdict = "undecided"
            elif n < lo:
                verdict = "pre_existing"
            elif n > hi:
                verdict = "later_release"
            else:
                verdict = "feature_new"
        stats["total"] += 1
        stats["undecided"] += 1 if verdict == "undecided" else 0
        row = [f"`{a['anchor']}`", str(vs[verdict]), cell_a, str(cells[rid]),
               " · ".join(_owner_label(ctx, g) for g in a["owners"]) or "-"]
        for g in (a["owners"] or [ctx["fallback"]]):
            per.setdefault(g, []).append((verdict, row))
    return {"per_owner": per, "stats": stats, "span": span, "out_per_owner": out_per}


def _bound_site(r: dict) -> str:
    """제약 행의 최소·최대 값과 단위를 한 칸의 문자열로 표시한다. 값과 단위가 없으면 대시를 반환한다."""
    lo, hi = _para(r.get("min")), _para(r.get("max"))
    unit = _para(r.get("unit"))
    val = lo if lo == hi else f"{lo} ~ {hi}" if (lo and hi) else (lo or hi)
    return " ".join(x for x in (val, unit) if x) or "-"


def _value_novelty_rows(ctx: dict) -> dict:
    """값의 도입 비교와 관련 이름의 release 관측을 구분한다.

    authored 판정은 값 행에 기록한 두 비교 근거와 규칙을 사용한다. 이름 등록부만
    대조한 행은 이름의 관측값을 보존하고 값의 도입 시점은 미판정으로 남긴다.
    """
    kind = judgment_kind("value_novelty")
    vs = plan_doc.judgment_verdicts("value_novelty")
    nov_kind = judgment_kind("novelty")
    surf = nov_kind["registry_surface"]
    rule_c = nov_kind["rule_cell"]
    cells = kind["route_cell"]
    rx = re.compile(str(kind["name_form"]))
    per: dict = {}
    stats = {"total": 0, "undecided": 0, "authored": 0, "registry": 0,
             "out_of_scope": 0}
    out_per: dict = {}
    for a in ctx["log"]["axes"]:
        aid = a["axis_id"]
        for r in _synth_rows(ctx["synth"], aid, "bounds"):
            item = _para(r.get("item"))
            if not item:
                continue
            gid, _path = _route_owner(r, aid, ctx["groups"], ctx["actors"])
            site = _bound_site(r)
            nov = r.get("novelty")
            if isinstance(nov, dict) and str(nov.get("verdict") or "") not in vs:
                raise ValueError("값의 도입 판정어가 정본 선언에 없다")
            if isinstance(nov, dict) and str(nov.get("verdict") or "") in vs:
                route, verdict = "authored", str(nov["verdict"])
                cell_a = _para(nov.get("a")) or site
                cell_b = _para(nov.get("b"))
                cell_r = _para(nov.get("rule")) or str(cells[route])
                if verdict != "undecided" and not all(
                        _para(nov.get(key)) for key in ("a", "b", "rule")):
                    raise ValueError("값의 도입 판정에는 비교 근거 a·b와 실제 도출 규칙이 필요하다")
                if verdict != "undecided":
                    comparison = nov.get("comparison")
                    if not isinstance(comparison, dict) or set(comparison) != {"before", "after"}:
                        raise ValueError("값의 도입 판정에는 이전·이후 판본과 원문 비교 근거가 필요하다")
                    versions = []
                    for side in ("before", "after"):
                        source = comparison[side]
                        if (not isinstance(source, dict) or set(source) != {"version", "evidence"}
                                or not isinstance(source["version"], str) or not source["version"].strip()
                                or not isinstance(source["evidence"], list) or not source["evidence"]
                                or any(not isinstance(cid, str) or not cid.strip()
                                       or cid not in (r.get("evidence") or []) for cid in source["evidence"])):
                            raise ValueError("값의 도입 판정의 판본·원문 비교 근거는 값 행의 근거에 연결되어야 한다")
                        versions.append(source["version"].strip())
                    if versions[0] == versions[1]:
                        raise ValueError("값의 도입 판정의 이전·이후 비교 근거는 서로 다른 판본이어야 한다")
            else:
                names = rx.findall(item + " " + _para(r.get("unit")))
                seen = [(t, release_registry.verdict(t)) for t in names]
                hits = sorted((res["min_release"], t) for t, res in seen
                              if res["verdict"] == "suffix_min_release")
                bare = [t for t, res in seen if res["verdict"] == "bare_seen"]
                route, cell_a = "registry", site
                if hits:
                    n, t = hits[-1]
                    verdict, cell_r = "undecided", str(cells[route])
                    cell_b = f"`{t}` {str(surf['suffix_min_release']).format(release=n)}"
                elif bare:
                    verdict, cell_r = "undecided", str(cells[route])
                    cell_b = f"`{bare[0]}` {str(surf['bare_seen'])}"
                elif seen:
                    verdict, cell_r = "undecided", str(rule_c["not_in_registry"])
                    cell_b = f"`{seen[0][0]}` {str(surf['not_in_registry'])}"
                else:
                    # 이름을 하나도 걸지 않은 행은 등록부의 관할 밖이다. 표에 "판정 못 함"
                    # 으로 세우면 관할 밖인 것과 관할 안인데 확인이 안 된 것이 한 모양이
                    # 된다(judgments.kinds[value_novelty].scope_rule). 값은 이 장의 제약
                    # 표에 그대로 있으므로 여기서 빼도 사라지지 않는다.
                    stats["out_of_scope"] += 1
                    out_per[gid] = out_per.get(gid, 0) + 1
                    continue
            stats["total"] += 1
            stats[route] += 1
            stats["undecided"] += int(verdict == "undecided")
            per.setdefault(gid, []).append(
                (verdict, [item, str(vs[verdict]), cell_a, cell_b, cell_r,
                           _ev_cell(r.get("evidence"))]))
    return {"per_owner": per, "stats": stats, "out_per_owner": out_per}


def _impact_rows(ctx: dict, anchors: list) -> dict:
    """같은 앵커를 참조하는 담당 쌍을 집계한다. 표시한 각 앵커의 chunkId를 같은 행의 근거 칸에 모두 기록한다."""
    top = ctx["top"]
    pair: dict = {}
    for a in anchors:
        for g in a["owners"]:
            for h in a["owners"]:
                if g == h:
                    continue
                pair.setdefault(g, {}).setdefault(h, []).append(a)
    per: dict = {}
    for g, peers in pair.items():
        rows = []
        for h in _owner_sort(ctx, peers):
            items = sorted(peers[h], key=lambda r: (len(r["owners"]), r["anchor"]))
            names = " · ".join(f"`{r['anchor']}`" for r in items[:top])
            if len(items) > top:
                names += f" 외 {len(items) - top}건"
            ev = _ev_cell([r["chunkId"] for r in items[:top] if r["chunkId"]])
            rows.append([_owner_label(ctx, h), len(items), names, ev])
        per[g] = rows
    return per


def _open_rows(ctx: dict, novelty: dict, value_novelty: dict) -> dict:
    """추가 확인할 항목을 세 경로에서 모은다: 합성 open_decisions, Step 4 회수 공백, 신규성 미판정 이름."""
    kind = judgment_kind("open")
    why = kind["why_kinds"]
    gmap = kind["gap_kind_to_why"]
    per: dict = {}

    def put(gid, row):
        per.setdefault(gid, []).append(row)

    for d in (ctx["synth"].get("open_decisions") or []):
        if not isinstance(d, dict):
            continue
        wk = str(d.get("why_kind") or "")
        if wk not in why:
            raise ValueError(f"미결 사유 `{wk}` 가 judgments.kinds[open].why_kinds 밖이다")
        gid = str(d.get("owner") or "")
        if gid and gid not in ctx["owner_name"]:
            raise ValueError(f"미결이 가리키는 담당 `{gid}` 이 담당 그룹 밖이다")
        if not gid:
            aid = str(d.get("axis") or "")
            gid = (ctx["placement"].get(aid) or [ctx["fallback"]])[0]
        put(gid, [_para(d.get("question")), str(why[wk]),
                  _para(d.get("decider")) or _owner_label(ctx, gid),
                  _ev_cell(d.get("evidence"))])

    for g in (ctx["step4"].get("gaps") or []):
        aid = str(g.get("axis_id") or "")
        gk = str(g.get("gap_id") or "").rsplit(".", 1)[-1]
        wk = gmap.get(gk)
        if not wk:
            raise ValueError(f"공백 종류 `{gk}` 의 미결 사유 매핑 미선언 — "
                             "judgments.kinds[open].gap_kind_to_why 에 올린다")
        gid = (ctx["placement"].get(aid) or [ctx["fallback"]])[0]
        # 확인 행위만 옮기면 무엇이 열려 있는지가 사라진다 — 공백이 세운 주장을 함께 옮긴다.
        claim, action = _para(g.get("gap")), _para(g.get("what_to_confirm"))
        if not claim or not action:
            raise ValueError(f"공백 `{gk}` 에 주장 문장 또는 확인 행위가 없다 — "
                             "행위만 있는 행은 무엇이 열려 있는지를 적지 못한다")
        q = str(kind["gap_question_form"]).format(claim=claim, action=action)
        if claim not in q:
            raise ValueError(f"공백 `{gk}` 의 미결 칸이 주장 문장을 담지 않는다 — "
                             "judgments.kinds[open].gap_question_form 이 주장을 떨어뜨린다")
        put(gid, [q, str(why[wk]),
                  _owner_label(ctx, gid),
                  str(kind["gap_backref"]).format(
                      site=_site_mark(gid, aid), layer=_axis_name(aid))])

    for gid, rows in (novelty["per_owner"] or {}).items():
        n = sum(1 for v, _r in rows if v == "undecided")
        if n:
            put(gid, [f"release 대조를 확정하지 못한 이름 {n}건이 이 담당에 있다 — "
                      "해당 이름의 release 표기와 도입 이력을 확인해야 한다",
                      str(why["corpus_absent"]), _owner_label(ctx, gid),
                      str(kind["novelty_backref"]).format(
                          site=_judgment_site_mark(gid, "novelty"),
                          title=judgment_kind("novelty")["title"])])

    vkind = judgment_kind("value_novelty")
    for gid, rows in (value_novelty["per_owner"] or {}).items():
        n = sum(1 for v, _r in rows if v == "undecided")
        if n:
            put(gid, [f"신규성을 판정하지 못한 값 {n}건이 이 담당에 있다 — "
                      "해당 값의 이전·이후 규정과 도입 이력을 확인해야 한다",
                      str(why["corpus_absent"]), _owner_label(ctx, gid),
                      str(vkind["undecided_backref"]).format(
                          site=_judgment_site_mark(gid, "value_novelty"),
                          title=str(vkind["title"]))])
    return per


def _order_rows(ctx: dict) -> list:
    """절차 단계의 선행 관계를 비교한다. satisfied_by가 없으면 미판정, 모두 현재 단계보다 앞서면 일치로 기록하며 같거나 뒤인 단계가 있으면 ValueError를 발생시킨다."""
    kind = judgment_kind("order")
    vs = kind["verdicts"]
    rows, bad = [], []
    for lane in (ctx["synth"].get("procedure_lanes") or []):
        name = _para(lane.get("name"))
        steps = [s for s in (lane.get("steps") or []) if isinstance(s, dict)]
        for i, s in enumerate(steps, 1):
            pre = s.get("precondition")
            if not isinstance(pre, dict) or not str(pre.get("text") or "").strip():
                continue
            sat = [int(x) for x in (pre.get("satisfied_by") or [])]
            if not sat:
                verdict = "undecided"
            elif max(sat) < i:
                verdict = "consistent"
            else:
                verdict = "inverted"
                bad.append(f"`{name}` {i}번 단계 ← {sat}")
            rows.append([name, i, _para(pre.get("text")),
                         ", ".join(str(x) for x in sat) or "-", str(vs[verdict])])
    if bad:
        raise ValueError(
            "선행 조건을 만족시키는 단계가 그 조건 아래 달린 단계보다 뒤에 있다 "
            f"{len(bad)}건 — " + " · ".join(bad[:5])
            + " — synthesis.json 의 단계 순서를 고치고 완료 판정 연결의 단계 번호를 함께 옮긴다")
    return rows


def _routing_rows(ctx: dict) -> tuple:
    """담당 그룹별 항목 총수와 actor·axis·fallback 배정 건수를 계산한다."""
    tot: dict = {}
    for a in ctx["log"]["axes"]:
        aid = a["axis_id"]
        rows = []
        for key in ("actions", "bounds", "completion"):
            rows += _synth_rows(ctx["synth"], aid, key)
        for gid, c in _route_counts(rows, aid, ctx["groups"], ctx["actors"]).items():
            slot = tot.setdefault(gid, {"actor": 0, "axis": 0, "fallback": 0})
            for k in slot:
                slot[k] += c[k]
    rows = []
    for gid in ctx["owner_order"]:
        c = tot.get(gid) or {"actor": 0, "axis": 0, "fallback": 0}
        rows.append([_owner_label(ctx, gid), c["actor"] + c["axis"] + c["fallback"],
                     c["actor"], c["axis"], c["fallback"]])
    return rows, tot


def _judgment_rows(ctx: dict) -> dict:
    """이름 색인과 각 판정 종류를 한 번 계산해 담당 장별 표에서 재사용한다."""
    anchors = _anchor_rows(ctx)
    novelty = _novelty_rows(ctx, anchors)
    value_novelty = _value_novelty_rows(ctx)
    routing, route_tot = _routing_rows(ctx)
    return {"anchors": anchors, "novelty": novelty,
            "value_novelty": value_novelty,
            "impact": _impact_rows(ctx, anchors),
            "open": _open_rows(ctx, novelty, value_novelty),
            "order": _order_rows(ctx),
            "routing": routing, "route_totals": route_tot}


# --- 챕터 블록 등록부 --------------------------------------------------------

def _blk_overview(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    sub += 1
    L = [f"### {chno}.{sub} 한눈에 보기", ""]
    # 전체 회수 건수와 본문 표시 건수를 별도 열에 기록한다.
    # 이전에는 표시 건수만 사용해 표시 상한에 도달한 레이어의 회수량 차이를 구분하지 못했다.
    cols = list(plan_doc.overview_table().get("columns") or [])
    paths = plan_doc.overview_count_paths()
    found_col, cited_col = "근거 건수", "근거 표에 실은 건수"
    missing = [c for c in (found_col, cited_col) if c not in cols]
    if missing or not paths.get(found_col):
        raise SystemExit(f"축 지도 overview_table 선언이 이 표를 못 낸다 — "
                         f"빠진 칸 {missing or '없음'} · `{found_col}` 출처 {paths.get(found_col)!r}")
    rows = []
    for a in ctx["log"]["axes"]:
        aid = a["axis_id"]
        where = " · ".join(ctx["owner_ref"][s] for s in ctx["placement"][aid]
                           if s in ctx["owner_ref"])
        cell = {"레이어": f"{_axis_name(aid)} `{aid}`",
                "대상 spec": ", ".join(_spec_label(s) for s in a["specs"]),
                "근거 상태": _axis_state(a),
                "읽는 곳": where or "-",
                found_col: int(plan_doc.log_path_value(a, paths[found_col]) or 0),
                cited_col: len(ctx["cites"].get(aid) or [])}
        unknown = [c for c in cols if c not in cell]
        if unknown:
            raise SystemExit(f"축 지도 overview_table 이 렌더러가 못 채우는 칸을 선언했다 — {unknown}")
        rows.append([cell[c] for c in cols])
    L += _table(cols, "".join("r" if c in paths else "l" for c in cols), rows)
    L += _note(f"`{found_col}` 는 그 레이어에서 찾은 근거 전부이고, `{cited_col}` 는 그 가운데 "
               f"각 레이어 절의 표준 근거 표에 실은 몫이다. 그 표는 레이어마다 {ctx['top']}건에서 "
               f"끊으므로 근거가 그보다 많은 레이어는 이 칸이 모두 {ctx['top']}건으로 보인다 — "
               "표시 건수가 같아도 찾은 근거의 전체 건수는 다를 수 있다. 표시 상한 밖의 근거도 근거 목록에 남는다.")
    L += _note("`읽는 곳` 은 그 레이어의 의무가 어느 담당 장에 실렸는지다. 한 레이어가 두 "
               "담당 장에 나뉘어 나타나는 것은 정상이다 — 같은 spec 이 단말 의무와 망 의무를 "
               "함께 규정하기 때문이며, 각 담당 장에는 그 담당의 몫만 실린다.")
    L += _absence_key_lines()
    return L, sub


def _blk_release_scope(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    sub += 1
    L = [f"### {chno}.{sub} release 범위", ""]
    written = [str(x) for x in (ctx["synth"].get("release_scope") or [])]
    if written:
        L += written + [""]
    else:
        L += [f"{PENDING} — 이 문서가 담는 release 와 각 release 가 무엇을 더하는지 적는다.", ""]
    dist = ((ctx["log"]["wi_binding"].get("binding_rule") or {}).get("release_distribution") or [])
    if dist:
        pairs = [(d[0], d[1]) if isinstance(d, (list, tuple)) else (d, None) for d in dist]
        L += _table(["순위", "release", "WI 활동 건수"], "rlr",
                    [[i, f"**{r}**" if i == 1 else r, "-" if n is None else n]
                     for i, (r, n) in enumerate(pairs, 1)])
        L += _note("이 분포는 WI 활동량이지 기능 범위가 아니다 — 분포가 적은 release 라도 "
                   "그 release 의 규정은 그 release 근거로 따로 받친다.")
    return L, sub


def _blk_out_of_scope(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    sub += 1
    L = [f"### {chno}.{sub} 이 문서가 답하지 않는 것", ""]
    rows = []
    for a in ctx["log"]["axes"]:
        if a["verdict"] == planning_common.VERDICT_RECOVERED:
            continue
        aid = a["axis_id"]
        rows.append([f"{_axis_name(aid)} `{aid}`", _axis_state(a),
                     _para(_reason_cell(a)) or "-"])
    rows.append(["사내 모듈 · 담당자 · 공수",
                 plan_doc.absence_phrase("not_applicable",
                                         "SPECTRA 가 모은 표준 문서가 정하는 자리"),
                 "사내 모듈 맵은 SPECTRA 가 모은 표준 문서에 없다. 영향 범위는 spec · 절 "
                 "수준까지만 특정한다."])
    L += _table(["항목", "근거 상태", "왜 답하지 않는가"], "lll", rows)
    written = [str(x) for x in (ctx["synth"].get("out_of_scope") or [])]
    if written:
        L += written + [""]
    return L, sub


def _lane_owners(lane: dict, ctx: dict) -> list:
    """이 갈래에 등장하는 담당. 단계 주체 태그에서 읽고, 태그가 없으면 갈래의 side 로 받는다."""
    groups = ctx["groups"]
    out = []
    for s in (lane.get("steps") or []):
        if not isinstance(s, dict):
            continue
        for who in (s.get("actor"), s.get("peer")):
            gid = _actor_group(who, groups)
            if gid and not _is_generic_actor(who, groups) and gid not in out:
                out.append(gid)
    if not out:
        side = str(lane.get("side") or "")
        out = [g for g, d in groups.items() if str(d.get("side") or "") == side]
    return _owner_sort(ctx, out)


@lru_cache(maxsize=1)
def _actor_side() -> dict:
    """주체 표기를 선언된 side에 대응시킨다."""
    return {k: str(a.get("side") or "") for k, a in normative_actors().items()}


def _subject_sides(text: str) -> set:
    """선언된 주어 정규식과 일치하는 side 집합을 반환한다. 주체 이름 뒤에 주어 표지가 있어야 일치한다."""
    return {side for side, rx in _subject_res().items() if rx.search(text)}


@lru_cache(maxsize=1)
def _subject_res() -> dict:
    """party_word에 선언된 통칭과 등록부의 주체 표기를 side별로 모아 주어 정규식을 만든다. subject_markers도 선언에서 읽는다."""
    stbl = procedure_order()["step_table"]
    words = stbl.get("party_word") or {}
    marks = [str(m) for m in (stbl.get("subject_markers") or [])]
    if not words or not marks:
        raise ValueError("축 지도 procedure_order.step_table.party_word/subject_markers 미선언")
    per: dict = {side: [str(w)] for side, w in words.items()}
    for surf, side in _actor_side().items():
        if side in per:
            per[side].append(str(surf))
    mk = "|".join(re.escape(m) for m in marks)
    return {side: re.compile(f"(?:{'|'.join(re.escape(w) for w in sorted(ws, key=len, reverse=True))})"
                             rf"\s?(?:{mk})(?=\s|,|$)")
            for side, ws in per.items()}


def _step_cell(text, notes: list, actor: str = "") -> str:
    """단계 서술을 문장 경계에서 나눠 첫 부분은 표 셀에, 나머지는 주석에 표시한다. 단계 주체와 문장의 주어가 일치할 때까지 셀에 포함할 문장을 추가한다."""
    stbl = procedure_order()["step_table"]
    mark = str(stbl.get("footnote_marker") or "")
    if not mark:
        raise ValueError("축 지도 procedure_order.step_table.footnote_marker 미선언")
    s = _para(text)
    head = _first_sentence(s)
    side = _actor_side().get(str(actor or ""), "")
    if side:
        # 다른 쪽이 주어로 서 있고 주체 쪽은 아직 안 섰으면 주체가 설 때까지 이어 붙인다.
        while (_subject_sides(head) - {side}) and side not in _subject_sides(head):
            nxt = _first_sentence(s[len(head):].strip())
            if not nxt:
                raise ValueError(
                    f"단계 서술이 주체 `{actor}` 를 주어로 세우지 않는데 다른 쪽이 주어로 "
                    f"서 있다 — 서술과 «주체 → 상대» 선언이 어긋난다: {head[:60]}")
            head = f"{head} {nxt}"
    rest = s[len(head):].strip()
    if not rest:
        return head
    notes.append(rest)
    return f"{head} {mark}{len(notes)}"


def _blk_lanes(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    owner = str(ch.get("owner") or "")
    all_lanes = [l for l in (ctx["synth"].get("procedure_lanes") or []) if isinstance(l, dict)]
    lanes = [l for l in all_lanes if not owner or owner in _lane_owners(l, ctx)]
    decl = procedure_order()
    stbl = decl["step_table"]
    cols = list(stbl.get("columns") or [])
    # 열 역할에 선언된 이름으로 값을 배정한다(step_table.column_roles_rule).
    # 열을 추가해도 기존 열의 위치에 의존하지 않는다.
    roles = {k: str(stbl[k]) for k in ("number_column", "step_column", "precondition_column",
                                       "actors_column", "means_column", "evidence_column")}
    unknown = [c for c in roles.values() if c not in cols]
    if unknown:
        raise ValueError(f"단계 표가 columns 에 없는 열을 역할로 선언했다 — {unknown}")
    align = "".join("r" if c == roles["number_column"] else "l" for c in cols)
    L = []
    if not lanes:
        sub += 1
        L += [f"### {chno}.{sub} {_lane_prefix().rstrip(' — ')}", "",
              f"{PENDING} — 개시 조건이 다른 절차는 Path 를 나눠 세운다. Path 마다 개시 조건과 "
              "그 근거 chunkId 를 달고, 단계는 근거가 나오는 만큼만 적는다. 두 Path 가 공유하는 "
              "단계는 양쪽에 각각 적는다 — 공통 절로 빼면 담당자가 자기 Path 만 떼어 읽지 못한다.", ""]
        return L, sub
    for lane in lanes:
        sub += 1
        who = " · ".join(_owner_label(ctx, g) for g in _lane_owners(lane, ctx))
        L += [f"### {chno}.{sub} {_lane_prefix()}{_para(lane.get('name'))}", "",
              f"{_lane_trigger_label()}: {_para(lane.get('trigger'))} — "
              f"{_ev_cell(lane.get('trigger_evidence'))}", ""]
        if who:
            L += _note(f"이 시나리오에 등장하는 담당 — {who}")
        steps = [s for s in (lane.get("steps") or []) if isinstance(s, dict)]
        if steps:
            rows, notes = [], []
            absent = str(stbl.get("means_absent_surface") or "").strip()
            pre_absent = str(stbl.get("precondition_absent_surface") or "").strip()
            sep = str(stbl.get("actors_peer_separator") or "")
            alt = str(stbl.get("means_alternation_separator") or "")
            if not absent or not sep or not alt or not pre_absent:
                raise ValueError("축 지도 procedure_order.step_table 의 means_absent_surface · "
                                 "precondition_absent_surface · actors_peer_separator · "
                                 "means_alternation_separator 미선언 — 표기를 코드가 짓지 않는다")
            for i, s in enumerate(steps, 1):
                actor = _para(s.get("actor"))
                peer = _para(s.get("peer"))
                who_cell = f"{actor}{sep}{peer}" if peer else actor
                raw = s.get("means")
                # 규격이 대안으로 적은 단계는 수단이 여럿이다. 하나로 접으면 다른 갈래가 사라진다.
                ms = [str(m).strip() for m in (raw if isinstance(raw, list) else [raw])
                      if str(m or "").strip()]
                # 상대가 적힌 단계는 무엇이 오갔는지가 반드시 있다. 빈 값을 표기로 덮으면
                # '오간 것이 없다' 와 '분류를 빠뜨렸다' 가 한 모양이 되어 빠뜨린 쪽이 숨는다.
                if peer and not ms:
                    raise ValueError(f"`{_para(lane.get('name'))}` {i}번 단계: 상대가 있는데 "
                                     "교환 수단이 없다 — synthesis.json 의 means 를 채운다")
                pre = s.get("precondition")
                if isinstance(pre, dict) and str(pre.get("text") or "").strip():
                    sat = ", ".join(str(x) for x in (pre.get("satisfied_by") or []))
                    pre_cell = _para(pre.get("text")) + (f" (→ {sat}번 단계)" if sat else "")
                else:
                    pre_cell = pre_absent
                cell = {
                    roles["number_column"]: i,
                    roles["step_column"]: _step_cell(s.get("text"), notes,
                                                     str(s.get("actor") or "")),
                    roles["precondition_column"]: pre_cell,
                    roles["actors_column"]: who_cell,
                    roles["means_column"]: alt.join(
                        _machine_surface("exchange_means_surface", m) for m in ms) if ms else absent,
                    roles["evidence_column"]: _ev_cell(s.get("evidence")),
                }
                rows.append([cell[c] for c in cols])
            L += _table(cols, align, rows)
            if notes:
                mark = str(stbl["footnote_marker"])
                L += [f"**{stbl['footnote_label']}**", ""]
                L += [f"- {mark}{i} {n}" for i, n in enumerate(notes, 1)] + [""]
            L += _ctrl_block(lane, str(lane.get("side") or ""), ctx["ctrl_reg"], ctx["ctrl_bodies"])
        else:
            L += [f"{PENDING} — 이 Path 의 단계를 근거가 나오는 만큼 적는다.", ""]
    src = ", ".join(f"`{s.get('axis')}`" for s in (decl.get("sources") or []))
    # 축 지도의 caveat·step_table.contract 는 합성자에게 주는 작성 지시문이다. 독자가 읽을
    # 문장이 아니므로 본문에 싣지 않는다 — 여기 남기는 것은 순서의 출처뿐이다.
    L += _note("각 단계의 근거와 선행 조건은 해당 행에 표시한다.")
    if len(lanes) < len(all_lanes):
        L += _note(f"이 장에는 {len(lanes)}개 갈래만 실었다 / 전체 {len(all_lanes)}개 — "
                   "나머지는 이 담당이 등장하지 않는 갈래다.")
    return L, sub


def _blk_layers(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    owner = str(ch.get("owner") or "")
    L = []
    seen = 0
    for a in ctx["log"]["axes"]:
        if owner not in ctx["placement"][a["axis_id"]]:
            continue
        sub += 1
        seen += 1
        L += _render_axis(a, ctx, owner, chno, sub)
    if not seen:
        # 담당은 섰는데 귀속된 레이어가 없다. 장을 지우지 않는 이유는 owner_groups
        # .empty_group_rule 이 적어 둔 그대로다 — "할 일이 없다" 와 "회수가 놓쳤다" 가
        # 같은 모양이 되면 안 된다. 소유 축의 근거 상태를 함께 적어 둘을 가른다.
        sub += 1
        own_axes = ctx["groups"][owner]["owning_axes"] if owner in ctx["groups"] else []
        L += [f"### {chno}.{sub} 레이어", "",
              plan_doc.absence_phrase(
                  "not_applicable",
                  f"{ctx['owner_name'].get(owner, owner)} 몫으로 귀속된 레이어"), ""]
        if own_axes:
            st = {a["axis_id"]: _axis_state(a) for a in ctx["log"]["axes"]}
            L += _note("이 담당이 소유한 레이어의 근거 상태 — "
                       + " · ".join(f"`{x}` {st.get(x, '회수 대상 밖')}" for x in own_axes))
    return L, sub


def _blk_completion_rollup(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    sub += 1
    L = [f"### {chno}.{sub} 완료 판정 모음", ""]
    L += [_para("이 절의 행은 여기서 새로 판정한 것이 아니라 각 레이어 절이 이미 세운 완료 "
               "판정을 레이어 열을 붙여 한자리에 모은 것이다. 구현 담당은 자기 레이어 절만 "
               "보면 되지만 테스트 담당은 레이어를 가로질러 테스트 목록을 만들어야 하므로, 장마다 "
               "찾아 걷지 않도록 이 자리에 모은다. 정본은 레이어 절이고 이 표는 그 사본이다 — "
               "두 곳의 내용이 다르면 레이어 절을 기준으로 확인한다."), ""]
    rows, missing = [], []
    for a in ctx["log"]["axes"]:
        aid = a["axis_id"]
        comp = _synth_rows(ctx["synth"], aid, "completion")
        if not comp:
            if a["verdict"] == planning_common.VERDICT_RECOVERED and (ctx["cites"].get(aid) or []):
                missing.append(f"`{aid}`")
            continue
        for c in comp:
            rows.append([f"{_axis_name(aid)} `{aid}`", _para(c.get("reading")),
                         _anchor_cell(ctx["synth"], c), _para(c.get("outcome")),
                         _para(c.get("observation")), _ev_cell(c.get("evidence"))])
    if rows:
        ccols = ["레이어"] + list((completion_criteria().get("table") or {}).get("columns") or [])
        L += _table(ccols, "l" * len(ccols), rows)
        L += _note("성공과 실패는 짝이다. 성공만 적힌 완료 조건으로는 구현자가 예외 경로를 "
                   "설계할 수 없고 테스트도 설계되지 않는다.")
    else:
        L += [f"{PENDING} — 레이어별 완료 판정을 적으면 이 표가 그것을 모은다.", ""]
    if missing:
        L += _note("완료 판정이 아직 없는 레이어: " + ", ".join(missing)
                   + " — 표준 근거가 있는 레이어는 완료 판정을 갖는다(조건부 의무).")
    return L, sub


def _blk_impact(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    log, top = ctx["log"], ctx["top"]
    cov = (log["activity"].get("cr_section_coverage") or {})
    sub += 1
    L = [f"### {chno}.{sub} 어디까지 특정되는가", ""]
    L += _table(["특정 수준", "CR", "비율", "이 수준에서 말할 수 있는 것"], "lrll",
                [["CR 총계", cov.get("crs_total"), "-", "이 WI 로 제출된 CR 전체"],
                 ["spec 연결 보유", cov.get("crs_with_spec_edge"), _pct(cov.get("ratio_spec")),
                  "어느 spec 이 바뀌는지까지"],
                 ["절 연결 보유", cov.get("crs_with_section_edge"),
                  _pct(cov.get("ratio_section")), "어느 절이 바뀌는지까지"]])
    # 이 자리의 문장은 Step 3 기록의 산문을 옮기지 않고 렌더러가 짓는다 — 기계 기록의 말이
    # 본문 어휘 계약을 데이터 경로로 우회하기 때문이다(축 지도 machine_prose_not_in_body).
    L += _note("절 연결이 없는 CR 은 어느 절이 바뀌는지 특정할 수 없다. 그런 CR 이 남아 "
               "있으면 아래 절 목록에 빠진 절은 '고치지 않은 절' 이 아니라 '연결이 없어 "
               "모르는 절' 일 수 있다 — 절 단위 주장은 위 비율을 함께 적어야 한다.")
    per_spec = cov.get("per_spec") or {}
    rows = list(per_spec.values()) if isinstance(per_spec, dict) else list(per_spec)
    if rows:
        rows.sort(key=lambda r: -int(r.get("crs") or 0))
        sub += 1
        L += [f"### {chno}.{sub} 수정된 spec", ""]
        L += _table(["#", "spec", "CR", "WG"], "rlrl",
                    [[i, _spec_label(r.get("spec")), r.get("crs"), ", ".join(r.get("wgs") or [])]
                     for i, r in enumerate(rows, 1)])
    secs = list(cov.get("sections") or [])
    if secs:
        secs.sort(key=lambda r: -int(r.get("crs") or 0))
        shown = secs[:top]
        sub += 1
        L += [f"### {chno}.{sub} 수정된 절 (CR 건수 상위)", ""]
        L += _table(["#", "spec", "절", "제목", "CR", "WG"], "rlllrl",
                    [[i, _spec_label(r.get("spec")), r.get("section"), r.get("title"),
                      r.get("crs"), r.get("wg")] for i, r in enumerate(shown, 1)])
        L += _note(f"상위 {len(shown)}행 / 전체 {len(secs)}행 — 전체 목록은 "
                   "`logs/capability/feature-planning/<case>/step3_wi_activity.json` 의 "
                   "`cr_section_coverage.sections`.")
    L += _note("여기부터는 사내 모듈 맵이 필요하다 — 어느 사내 모듈이 이 절을 구현하는지, "
               "누가 담당자인지, 공수가 얼마인지는 표준 문서 밖 정보다. 이 산출물은 spec · 절 "
               "까지만 특정한다.")
    return L, sub


def _blk_glossary(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    terms = [t for t in (ctx["synth"].get("appendix_terms") or []) if isinstance(t, dict)]
    if terms:
        L = _table(["문서에 쓴 말", "뜻"], "ll",
                   [[_para(t.get("term")), _para(t.get("meaning"))] for t in terms])
        L += _note("본문에 남은 표준 약어를 여기서 한 번에 편다. 여기 없는 약어가 본문에 "
                   "있으면 그 약어는 읽는 사람이 이미 아는 것으로 가정한 것이다.")
        return L, sub
    return [f"{PENDING} — 본문에 남은 표준 약어를 모아 뜻을 단다.", ""], sub


def _blk_cr_list(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    """관련 CR 목록을 표시한다. 선별 조건과 전체 집계를 먼저 제시한 뒤 선택한 행을 출력한다."""
    cat = (ctx["log"]["activity"].get("cr_catalog") or {})
    rows = list(cat.get("rows") or [])
    if not rows:
        return [], sub
    decl = (planning_common.wi_matching().get("cr_catalog") or {})
    filt = (decl.get("row_filter") or {})
    want_status = str(filt.get("status") or "").lower()

    # spec 범위는 이 문서가 실제로 연 축에서 파생시킨다 — 코드가 spec 번호를 들고 있지 않다.
    scope = {sp for a in ctx["log"]["axes"]
             if a.get("verdict") == planning_common.VERDICT_RECOVERED for sp in (a.get("specs") or [])}

    def _specs(r) -> list:
        return [x for x in [r.get("spec")] + list(r.get("spec_extra") or []) if x]

    def _section_cell(r) -> str:
        by_spec = r.get("sections_by_spec")
        if isinstance(by_spec, dict):
            return "; ".join(f"{_spec_label(sp)}: {', '.join(map(str, by_spec.get(sp) or [])) or '-'}"
                             for sp in _specs(r)) or "-"
        # 이전 로그의 절 합집합은 여러 규격 중 어디에 속하는지 복원할 수 없다.
        sections = ", ".join(map(str, r.get("sections") or [])) or "-"
        return sections + (" (규격별 소속 미기록)" if r.get("spec_extra") else "")

    sel = (cat.get("selection") or {})
    by_status = [r for r in rows if str(r.get("status") or "").lower() == want_status]
    shown = [r for r in by_status if scope & set(_specs(r))]

    sub += 1
    L = [f"### {chno}.{sub} 관련 CR 목록", ""]
    L += _table(["추린 단계", "CR", "무엇을 뺐는가"], "lrl",
                [["WI 소속 CR 전체", sel.get("population_wi_bound_crs"),
                  "이 feature 의 WI 계열로 제출된 CR 전체 — 위 영향 집계의 분모"],
                 ["제목에 기능 이름", sel.get("identifier_matched_crs"),
                  _para(f"제목에 {' 또는 '.join('`%s`' % t for t in (sel.get('terms') or []))} 표기가 "
                        "단어 경계로 있는 CR 만. 같은 WI 의 다른 주제 CR 이 빠진다")],
                 [f"상태 `{want_status}`", len(by_status),
                  _para(filt.get("status_rationale"))],
                 ["이 문서가 다루는 spec", len(shown),
                  _para(filt.get("spec_scope_rationale"))]])
    L += _note("아래 목록은 마지막 줄의", len(shown), "행이다. 그 위 단계에서 빠진 CR 은 "
               "없어진 것이 아니라 이 문서의 답 범위 밖으로 나간 것이며, 전체는 "
               "`logs/capability/feature-planning/<case>/step3_wi_activity.json` 의 `cr_catalog.rows` 에 있다.")

    dist = cat.get("status_distribution") or {}
    if dist:
        sub += 1
        L += [f"### {chno}.{sub} 상태 분포 — 무엇을 뺐는가", ""]
        L += _table(["상태", "CR", f"목록에 싣는가"], "lrl",
                    [[k, v, "예" if k == want_status else "아니오"]
                     for k, v in dist.items()])
        sup = cat.get("supersession_check") or {}
        if sup.get("revised_keys"):
            resid = int(sup["revised_keys"]) - int(sup.get("with_agreed_sibling") or 0)
            L += _note(f"동일 키의 상태 공존을 집계했다 — "
                       f"{sup.get('key')} 키 {sup['revised_keys']} 건 중 "
                       f"{sup.get('with_agreed_sibling')} 건({_pct(sup.get('ratio'))})에 "
                       f"`agreed` 상태 행이 같이 있다. 개정 순서와 승계는 별도 확인한다. 나머지 {resid} 건은 agreed 공존이 확인되지 "
                       "않았고, 그만큼 아래 목록은 하한이다.")

    agg = cat.get("by_release_spec") or {}
    if agg:
        sub += 1
        L += [f"### {chno}.{sub} release × spec 집계 (제목 매칭 전체)", ""]
        arows = []
        for rel in sorted(agg):
            for sp, n in agg[rel].items():
                arows.append([rel, _spec_label(sp), n, "예" if sp in scope else "아니오"])
        L += _table(["release", "spec", "CR", "이 문서가 다루는 spec"], "llrl", arows)
        L += _note("이 표는 목록보다 넓다 — 행 목록에서 뺀 상태·spec 까지 포함한 전체다. "
                   "release 는 CR 노드가 들고 있는 대상 release 이며, 이 값이 없는 CR 은 "
                   "인접 CR 의 release 로 메우지 않는다.")

    if shown:
        sub += 1
        L += [f"### {chno}.{sub} CR 행 목록 ({len(shown)}행)", ""]
        shown.sort(key=lambda r: (str(r.get("release")), str(r.get("spec")),
                                  -(r.get("meeting_int") or 0), str(r.get("tdoc"))))
        L += _table(["#", "release", "spec", "절", "CR", "cat", "Tdoc", "회의", "제목"],
                    "rlllllll" + "l",
                    [[i, r.get("release"), ", ".join(_spec_label(sp) for sp in _specs(r)),
                      _section_cell(r),
                      r.get("cr_number"), r.get("category"), r.get("tdoc"),
                      r.get("meeting"), r.get("title")]
                     for i, r in enumerate(shown, 1)])
        se = cat.get("section_edge") or {}
        L += _note(f"`절` 칸이 빈 행은 그 CR 이 절을 안 고쳤다는 뜻이 아니라 그래프에 절 "
                   f"연결이 없다는 뜻이다 — 제목 매칭 {se.get('of')} 건 중 "
                   f"{se.get('with_section')} 건({_pct(se.get('ratio'))})만 절 연결을 갖는다.")
        L += _note(_para(sel.get("recall_caveat")),
                   "CR 번호가 빈 행은 CR 번호를 갖지 않는 변경 문서(TP 류)다.")
    return L, sub


# --- 판정 블록 ---------------------------------------------------------------

def _anchor_appendix_title(ctx: dict) -> str:
    """anchor_index.title_key와 id가 일치하는 부록 제목을 반환한다. 해당 부록이 없으면 ValueError를 발생시킨다."""
    key = str(judgments()["anchor_index"]["title_key"])
    for ap in (ctx["skeleton"].get("appendices") or []):
        if str(ap.get("id")) == key:
            return str(ap["title"])
    raise ValueError(f"judgments.anchor_index.title_key `{key}` 가 부록 선언에 없다")


def _role_note(ctx: dict, kid: str, kind: dict, role: str) -> list:
    """표 열에서 생략한 근거 역할의 값을 인용 블록으로 표시한다. 필수 문구나 치환 값이 없으면 ValueError를 발생시킨다."""
    if role == "rule":
        return _note(f"도출 규칙 — {kind['constant_rule']}")
    form = str((kind.get("constant_roles") or {}).get(role) or "").strip()
    if not form:
        raise ValueError(f"판정 `{kid}` 의 `{role}` 칸이 열에서 빠졌는데 constant_roles.{role} "
                         "문장이 없다 — 값을 표 밖에 적지 않으면 접기가 아니라 정보 삭제다")
    data = ctx["judgment_rows"].get(kid) or {}
    try:
        return _note(form.format(**{k: v for k, v in data.items()
                                    if isinstance(v, (str, int)) and not isinstance(v, bool)}))
    except KeyError as e:
        raise ValueError(f"판정 `{kid}` 의 constant_roles.{role} 이 {e} 를 쓰는데 "
                         "판정 자료에 그 값이 없다")


def _judgment_table(ctx: dict, kid: str, rows: list) -> list:
    """판정 표를 생성하며 선언된 근거 역할에 해당하는 열과 값을 검사한다. 필수 근거가 없으면 ValueError를 발생시킨다."""
    kind = judgment_kind(kid)
    cols = list(kind["columns"])
    roles = kind.get("evidence_roles") or {}
    want = list(judgments()["evidence_form"]["roles"])
    missing = [r for r in want if r not in roles]
    if missing:
        raise ValueError(f"판정 `{kid}` 의 evidence_roles 에 {missing} 미선언 — "
                         "근거 형태를 코드가 대신 정하지 않는다")
    for role, col in roles.items():
        if col is None:
            continue
        if col not in cols:
            raise ValueError(f"판정 `{kid}` 의 `{role}` 칸이 가리키는 열 `{col}` 이 columns 밖이다")
    idx = [cols.index(roles[r]) for r in want if roles.get(r) is not None]
    blank = [i for i, row in enumerate(rows, 1)
             if any(not str(row[j]).strip() for j in idx)]
    if blank:
        raise ValueError(f"판정 `{kid}` 에 근거 칸이 빈 행 {len(blank)}건 (행 {blank[:5]}) — "
                         "빈 칸을 둔 행은 판정이 아니라 전사다")
    L = _table(cols, "l" * len(cols), rows)
    for role in want:
        if roles.get(role) is None:
            L += _role_note(ctx, kid, kind, role)
    return L


def _judgment_head(ctx: dict, ch: dict, kid: str, chno: int, sub: int) -> tuple:
    """판정 소절 제목을 만들고 담당·종류별 소절 번호를 ctx의 judgment_site에 기록한다."""
    kind = judgment_kind(kid)
    sub += 1
    ctx["judgment_site"][(str(ch.get("owner") or ""), kid)] = f"{chno}.{sub}"
    return [f"### {chno}.{sub} {kind['title']}", "", _para(kind["question"]), ""], sub


def _blk_navigation(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    """장·담당·레이어별 위치와 건수를 목차로 표시한다."""
    sub += 1
    nav = ctx["skeleton"].get("navigation") or {}
    if not nav.get("columns"):
        raise ValueError("축 지도 document_skeleton.navigation 미선언 — 목차 열을 코드가 짓지 않는다")
    L = [f"### {chno}.{sub} 목차", ""]
    cnt, unk = ctx["chapter_items"], str(nav["unknown_count"])
    rows = []
    for i, c in enumerate(ctx["chapters"], 1):
        gid = str(c.get("owner") or "")
        who = " · ".join((ctx["groups"].get(gid) or {}).get("actor_surfaces") or []) if gid else ""
        rows.append([f"§{i}", c["title"], who or "-",
                     ", ".join(f"`{x}`" for x in ctx["chapter_axes"].get(str(c["id"]), [])) or "-",
                     cnt.get(str(c["id"]), unk)])
    for ap in (ctx["skeleton"].get("appendices") or []):
        rows.append([str(nav["appendix_place"]), ap["title"], "-", "-",
                     cnt.get(str(ap["id"]), unk)])
    cols = list(nav["columns"])
    L += _table(cols, "l" * (len(cols) - 1) + "r", rows)
    L += _note(_para(ctx["skeleton"].get("navigation_rule")))
    L += _note("자기 담당 장 하나만 읽어도 그 담당이 해야 하는 일은 다 들어 있다. "
               "다른 담당과 맞물린 자리는 각 장의 판정 표가 가리킨다.")

    kind = judgment_kind("routing")
    sub += 1
    L += [f"### {chno}.{sub} {kind['title']}", "", _para(kind["question"]), ""]
    L += _judgment_table(ctx, "routing", ctx["judgment_rows"]["routing"])
    L += _note(_para((ctx["skeleton"].get("rule"))))
    return L, sub


def _blk_owner_brief(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    """담당 장 첫머리에 소유 레이어와 배정된 항목의 집계를 표시한다."""
    owner = str(ch.get("owner") or "")
    g = ctx["groups"].get(owner) or {}
    tot = (ctx["judgment_rows"]["route_totals"].get(owner)
           or {"actor": 0, "axis": 0, "fallback": 0})
    axes = ctx["chapter_axes"].get(str(ch["id"])) or []
    L = _table(["소속 주체", "소유 레이어", "이 장의 레이어 절", "항목 수", "배정 경로"],
               "lllrl",
               [[" · ".join(g.get("actor_surfaces") or []) or "-",
                 ", ".join(f"`{x}`" for x in (g.get("owning_axes") or [])) or "-",
                 ", ".join(f"`{x}`" for x in axes) or "-",
                 tot["actor"] + tot["axis"] + tot["fallback"],
                 f"주체 태그 {tot['actor']} · 레이어 소유 {tot['axis']} · "
                 f"기본 담당 {tot['fallback']}"]])
    L += _note(_para((ctx["skeleton"].get("primary_axis_rule"))))
    # 수만 적으면 독자가 그 수를 읽지 못한다 — 주체 태그 없이 들어온 몫이 있으면 그 뜻을 적는다.
    n_all = tot["actor"] + tot["axis"] + tot["fallback"]
    untagged = tot["axis"] + tot["fallback"]
    if untagged:
        L += _note(f"이 장의 {n_all}건 가운데 {untagged}건은 근거 본문이 행위 주체를 적지 "
                   f"않아 레이어 소유({tot['axis']}건) · 기본 담당({tot['fallback']}건) 으로 "
                   "들어왔다. 이 몫은 «누가 하는가» 가 표준 본문에서 온 것이 아니라 그 "
                   "레이어를 이 장이 갖고 있다는 데서 온 것이므로, 주체를 다시 확인할 자리다.")
    return L, sub


def _blk_judgment_novelty(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    owner = str(ch.get("owner") or "")
    data = ctx["judgment_rows"]["novelty"]
    pairs = data["per_owner"].get(owner) or []
    L, sub = _judgment_head(ctx, ch, "novelty", chno, sub)
    if not pairs:
        L += [plan_doc.absence_phrase("not_applicable",
                                      "이 담당에서 신규성을 판정할 이름이 없다"), ""]
        return L, sub
    L += _judgment_table(ctx, "novelty", [r for _v, r in pairs])
    und = sum(1 for v, _r in pairs if v == "undecided")
    L += _note(f"{len(pairs)}건 중 판정 못 함 {und}건 — 판정 못 한 것은 표에서 빼지 않고 "
               "세어 둔다. 이 담당의 미결 표에 같은 건수가 다시 선다.")
    out = data["out_per_owner"].get(owner) or {}
    if out:
        kinds = " · ".join(f"{_machine_surface('anchor_kind_surface', k)} {n}건"
                           for k, n in sorted(out.items()))
        L += _note(str(judgment_kind("novelty")["out_of_scope_surface"])
                   .format(n=sum(out.values()), kinds=kinds))
    return L, sub


def _blk_judgment_value_novelty(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    owner = str(ch.get("owner") or "")
    data = ctx["judgment_rows"]["value_novelty"]
    pairs = data["per_owner"].get(owner) or []
    out_n = int((data.get("out_per_owner") or {}).get(owner) or 0)
    out_note = (f"{out_n}건은 규정값과 대조할 표준 파라미터 이름을 적지 않아 "
                "이 신규성 판정의 적용 대상에서 제외했다. 값 자체는 이 장의 제약 표에 그대로 있다.")
    L, sub = _judgment_head(ctx, ch, "value_novelty", chno, sub)
    if not pairs:
        L += [plan_doc.absence_phrase("not_applicable",
                                      "이 담당에서 신규성을 판정할 값이 없다"), ""]
        if out_n:
            L += _note(out_note)
        return L, sub
    L += _judgment_table(ctx, "value_novelty", [r for _v, r in pairs])
    und = sum(1 for v, _r in pairs if v == "undecided")
    L += _note(f"{len(pairs)}건 중 판정 못 함 {und}건. 이름의 release 표기는 관련 이름의 "
               "관측 근거다. 값의 도입 시점을 판정하려면 해당 값의 이전·이후 규정과 "
               "비교 규칙을 값 행에 기록한다.")
    if out_n:
        L += _note(out_note)
    return L, sub


def _blk_judgment_impact(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    owner = str(ch.get("owner") or "")
    rows = ctx["judgment_rows"]["impact"].get(owner) or []
    L, sub = _judgment_head(ctx, ch, "impact", chno, sub)
    if not rows:
        L += [plan_doc.absence_phrase("not_applicable",
                                      "이 담당과 같은 연결 지점을 함께 든 다른 담당이 없다"), ""]
        return L, sub
    L += _judgment_table(ctx, "impact", rows)
    L += _note(f"이름과 그 자리는 모두 「{_anchor_appendix_title(ctx)}」 에 있다 — "
               "여기 실린 것은 담당 쌍 단위 요약이다.")
    return L, sub


def _blk_judgment_open(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    owner = str(ch.get("owner") or "")
    rows = ctx["judgment_rows"]["open"].get(owner) or []
    L, sub = _judgment_head(ctx, ch, "open", chno, sub)
    if not rows:
        L += [plan_doc.absence_phrase("not_found",
                                      "이 담당이 스스로 정해야 하는 것"), ""]
        return L, sub
    L += _judgment_table(ctx, "open", rows)
    return L, sub


def _blk_judgment_order(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    rows = ctx["judgment_rows"]["order"]
    L, sub = _judgment_head(ctx, ch, "order", chno, sub)
    if not rows:
        L += [plan_doc.absence_phrase(
            "not_found", "규격이 다른 단계 아래에 걸어 둔 단계"), ""]
        return L, sub
    L += _judgment_table(ctx, "order", rows)
    kind = judgment_kind("order")
    verdict_index = list(kind["columns"]).index(kind["evidence_roles"]["verdict"])
    undecided = str(kind["verdicts"]["undecided"])
    n_und = sum(1 for row in rows if str(row[verdict_index]) == undecided)
    L += _note(f"{len(rows)}건 중 {undecided} {n_und}건.")
    L += _note("선행 조건이 적힌 단계는 그 조건을 만족시키는 단계 뒤에 온다. 어긋난 행이 "
               "있으면 이 문서는 만들어지지 않는다 — 표에 적고 넘어가는 자리가 아니다.")
    return L, sub


def _blk_anchor_index(ctx: dict, ch: dict, chno: int, sub: int) -> tuple:
    """회수한 서로 다른 앵커 전체를 이름 색인으로 표시한다. 본문 미수록 항목은 해당 상태를 함께 적는다."""
    ai = judgments()["anchor_index"]
    cols = list(ai["columns"])
    anchors = ctx["judgment_rows"]["anchors"]
    absent = str(ai["absent_site"])
    rows = []
    for a in anchors:
        sites = " · ".join(_site_label(ctx, s) for s in a["sites"])
        rows.append([f"`{a['anchor']}`",
                     _machine_surface("anchor_kind_surface", a["kind"]),
                     " · ".join(_owner_label(ctx, g) for g in a["owners"]) or "-",
                     sites or absent,
                     f"`{a['chunkId']}`" if a["chunkId"] else "-"])
    # 회수 결과와 이 표를 여기서 맞대 본다. 게이트도 같은 것을 보지만, 어긋남을 산출물이
    # 나온 뒤에 알면 남는 수정 경로가 본문 손보수뿐이다.
    seen = {str(j.get("anchor") or "") for j in ctx["log"]["cross_layer_joins"]}
    got = {a["anchor"] for a in anchors}
    lost = sorted(x for x in seen if x and x not in got)
    if lost:
        raise ValueError(f"회수한 앵커 {len(lost)}건이 이름 색인에 없다 — {lost[:5]}")
    L = _table(cols, "l" * len(cols), rows)
    body = sum(1 for a in anchors if a["sites"])
    L += _note(f"표준 근거에서 찾은 서로 다른 이름 {len(anchors)}건 모두 — 그 가운데 "
               f"{body}건은 본문 레이어 절에도 실렸고 나머지 {len(anchors) - body}건은 이 표가 "
               "유일한 자리다. 본문 절은 레이어마다 상위 몇 건만 싣기 때문이며, 실리지 않은 "
               "것을 이 표에서 빼면 찾고도 안 실은 것과 아예 못 찾은 것이 한 모양이 된다.")
    L += _note(_para(ai.get("rule")))
    return L, sub


_PLAN_BLOCKS = {
    "overview_table": _blk_overview,
    "release_scope": _blk_release_scope,
    "out_of_scope": _blk_out_of_scope,
    "lanes": _blk_lanes,
    "layers": _blk_layers,
    "completion_rollup": _blk_completion_rollup,
    "impact": _blk_impact,
    "cr_list": _blk_cr_list,
    "glossary": _blk_glossary,
    "navigation": _blk_navigation,
    "owner_brief": _blk_owner_brief,
    "judgment_novelty": _blk_judgment_novelty,
    "judgment_value_novelty": _blk_judgment_value_novelty,
    "judgment_impact": _blk_judgment_impact,
    "judgment_open": _blk_judgment_open,
    "judgment_order": _blk_judgment_order,
    "anchor_index": _blk_anchor_index,
}


def _axis_term_lines(skel: dict, chapters: list, owner_name: dict, owner_ref: dict,
                    n_axes: int) -> list:
    """담당과 레이어의 의미를 각 선언에서 읽어 본문 사용 전에 설명한다.

    이전 문서에는 두 용어가 각각 100줄 넘게 등장했지만 의미 설명이 없었다. 목록과 건수는 현재 선언에서 계산한다."""
    term = _para(skel.get("primary_axis_term"))
    form = _para(skel.get("primary_axis_term_form"))
    sec = _para(skel.get("secondary_axis_term"))
    if not term or not form or not sec:
        raise ValueError(
            "축 지도 document_skeleton 에 primary_axis_term · primary_axis_term_form · "
            "secondary_axis_term 이 다 있지는 않다 — 문서를 가르는 낱말의 뜻을 렌더러가 "
            "지어내지는 않는다. 뜻 없이 내면 본문이 그 말을 정의 없이 쓴다")
    if not owner_name:
        raise ValueError("담당 장이 하나도 없다 — 1차 기준의 목록을 낼 자리가 비었다")
    ref = [i for i, c in enumerate(chapters, 1)
           if "overview_table" in [str(k) for k in (c.get("content") or [])]]
    if not ref:
        raise ValueError("레이어 표를 든 장이 선언에 없다 — 칸 목록이 어디 있는지 가리킬 수 없다")
    lst = " · ".join(f"{owner_name[o]}({owner_ref[o]})" for o in owner_name)
    return [term, "", form.format(count=len(owner_name), list=lst), "",
            sec.format(count=n_axes, ref=ref[0]), ""]


def render_plan(log: dict, steps: dict, cites: dict, idents: list, synth: dict,
                ctrl_reg: dict, ctrl_bodies: dict) -> str:
    """챕터 구성은 축 지도 `document_skeleton` 이 정하고 코드는 그 선언을 집행만 한다.

    선언된 블록 키가 등록부에 없으면 중단한다 — 선언과
    구현이 갈리는 것을 산출물이 아니라 실행 시점에 드러낸다(`document_skeleton.content_rule`).
    """
    skel = document_skeleton()
    actors = normative_actors()
    groups = owner_groups()
    chapters = sorted(skel["chapters"], key=lambda c: c.get("order") or 0)
    order = [str(c["owner"]) for c in chapters if c.get("owner")]
    owner_name = {str(c["owner"]): str(groups[str(c["owner"])].get("surface") or c["title"])
                  for c in chapters if c.get("owner")}
    owner_ref = {str(c["owner"]): f"§{i}" for i, c in enumerate(chapters, 1) if c.get("owner")}
    ctx = {
        "log": log, "steps": steps, "cites": cites, "synth": synth, "actors": actors,
        "means": exchange_means(), "top": log["truncation"]["effective_top"],
        "step2": steps.get("step2") or {}, "step4": steps["step4"],
        "base": _base_identity_terms(steps["step0"]),
        "groups": groups, "owner_name": owner_name, "owner_ref": owner_ref,
        "chapters": chapters, "skeleton": skel, "idents": idents,
        "placement": {a["axis_id"]: _axis_owners(a, synth, groups, actors, order)
                      for a in log["axes"]},
        "owner_order": order, "fallback": owner_fallback(),
        # 레이어가 본문에 서는 차례. 이름 색인의 자리 정렬이 본문 차례를 따르게 한다.
        "axis_order": {a["axis_id"]: i for i, a in enumerate(log["axes"])},
        # 소절 좌표는 본문을 렌더하면서 채워진다. 부록은 장 뒤에 서므로 부록이 읽을 때는
        # 이 표가 이미 완성되어 있다.
        "axis_site": {},
        "judgment_site": {},
        "ctrl_reg": ctrl_reg, "ctrl_bodies": ctrl_bodies,
    }
    # 어느 레이어 소절이 어느 장에 서는가 — `placement` 를 장 쪽에서 되뒤집어 둔다.
    # 목차가 이 값을 쓰고 담당 머리말도 같은 값을 쓴다. 두 자리에서 따로 세면 갈린다.
    ctx["chapter_axes"] = {
        str(c["id"]): [a["axis_id"] for a in log["axes"]
                       if str(c.get("owner") or "") in (ctx["placement"][a["axis_id"]] or [])]
        for c in chapters if c.get("owner")}
    ctx["judgment_rows"] = _judgment_rows(ctx)
    tot = ctx["judgment_rows"]["route_totals"]
    ctx["chapter_items"] = {str(c["id"]): sum((tot.get(str(c["owner"])) or {}).values())
                            for c in chapters if c.get("owner")}
    ctx["chapter_items"].update({
        "flow": len(synth.get("procedure_lanes") or []),
        "scope": len(log["axes"]),
        "anchors": len(ctx["judgment_rows"]["anchors"]),
        "terms": len(synth.get("appendix_terms") or []),
    })
    L = [f"# {log['feature_keyword']} — 구현 기획", ""]
    L += _axis_term_lines(skel, chapters, owner_name, owner_ref, len(log["axes"]))
    L += [_para(skel.get("primary_axis_rule")), ""]
    for i, ch in enumerate(chapters, 1):
        L += [f"## {i}. {ch['title']}", ""]
        sub = 0
        for key in (ch.get("content") or []):
            fn = _PLAN_BLOCKS.get(str(key))
            if fn is None:
                raise ValueError(
                    f"document_skeleton 챕터 `{ch.get('id')}` 가 선언한 블록 `{key}` 가 "
                    "렌더러 등록부에 없다 — 선언과 구현이 갈렸다")
            out, sub = fn(ctx, ch, i, sub)
            L += out
    for ap in (skel.get("appendices") or []):
        L += [f"## {ap['title']}", ""]
        sub = 0
        for key in (ap.get("content") or []):
            fn = _PLAN_BLOCKS.get(str(key))
            if fn is None:
                raise ValueError(
                    f"document_skeleton 부록 `{ap.get('id')}` 가 선언한 블록 `{key}` 가 "
                    "렌더러 등록부에 없다 — 선언과 구현이 갈렸다")
            out, sub = fn(ctx, ap, 0, sub)
            L += out
    return _resolve_sites(ctx, "\n".join(L))


# ---------------------------------------------------------------------------
# 본문 렌더링 — 02_evidence_ledger.md
# ---------------------------------------------------------------------------

def _ledger_axis_head(a: dict, kind: str, n: int, tail: str = "") -> list:
    """절 안에서 같은 축과 근거 종류를 절 머리에 한 번 적는다. 표에는 행마다 달라지는 값을 남긴다."""
    return [f"### {_axis_name(a['axis_id'])}", ""] + _note(
        f"{n}행 — 이 절의 모든 행이 이 레이어를 근거로 공유한다. {tail}")


def render_ledger(log: dict, steps: dict, cites: dict, ledger_cites: dict, idents: list) -> str:
    """원장. 행 집합은 `ledger_cites`(표 인용 ∪ 서술 인용)를 쓴다 — `cites`(표 상위 top)만
    쓰면 서술이 든 근거가 원장에서 되짚어지지 않는다. 드롭 회계는 두 수를 나란히 낸다.
    """
    index = _log_chunk_index(log)

    def reader_reason(row):
        hit, probe, _ = index.get(row.get("chunkId"), ({}, {}, None))
        if (probe.get("method") == "section_ancestry_enum"
                and probe.get("kind") == row.get("kind") == "lexical"
                and probe.get("collection") == row.get("collection")
                and hit.get("reason") == row.get("reason")
                and hit.get("spec") == row.get("spec")
                and hit.get("sectionNumber") == row.get("section")
                and row.get("spec") and row.get("section")):
            source = probe.get("structural_provenance") or {}
            children = [c for c in source.get("children", [])
                        if c.get("sectionNumber") == row["section"]]
            parents = [p for p in source.get("parents", [])
                       if len(children) == 1
                       and p.get("sectionId") == children[0].get("parentSectionId")]
            title = (parents[0].get("sectionTitle")
                     if len(parents) == 1 else probe["query"])
            return (f"TS {row['spec']} §{row['section']} 원문 확인 — "
                    f"{title}의 동일 버전 하위 조항")
        return row["reason"] or "표준 근거"

    top = log["truncation"]["effective_top"]
    wb, st = log["wi_binding"], log["study"]
    cov = log["activity"].get("cr_section_coverage") or {}
    code = wb.get("codes")[0] if wb.get("codes") else "-"

    graph = ["## 관계 그래프 — WI 대응과 활동량", ""]
    graph += _note(f"근거 종류 관계 그래프 · 식별자 `{code}` — 이 절의 모든 행이 공유한다. "
                   "집계는 WI 단위라 레이어 귀속이 없다.")
    g_rows = [[f"{e['wg']} — 이 WI 로 Tdoc {e['tdoc_count']}건 · CR {e['cr_count']}건을 냈다",
               _value_cell(f"Tdoc {e['tdoc_count']} · CR {e['cr_count']}"),
               f"Neo4j {e['wg']} · (:Tdoc)-[:RELATED_TO]->(:WorkItem)"]
              for e in wb["evidence"]]
    g_rows.append([f"CR {cov.get('crs_total')}건 중 절 연결 보유 "
                   f"{cov.get('crs_with_section_edge')}건",
                   _value_cell(f"절 연결 비율 {_pct(cov.get('ratio_section'))}"),
                   "Neo4j RAN1~5 · (:CR)-[:MODIFIES_SECTION]->(:Section)"])
    graph += _table(["#", "주장", "값", "위치"], "rlll",
                    [[i] + r for i, r in enumerate(g_rows, 1)])

    chunks, n_chunk = ["## 표준 본문 — 레이어별 근거", ""], 0
    for a in log["axes"]:
        rows = ledger_cites.get(a["axis_id"]) or []
        n_chunk += len(rows)
        if not rows:
            chunks += _ledger_axis_head(a, "chunk", 0,
                                        f"판정 {_axis_state(a)}: "
                                        f"{_reason_cell(a) or '판정 사유 미기재'} "
                                        "— 확인한 범위와 대조 기록은 `retrieval_log.json` 의 `axes[].census`.")
            continue
        n_nar = sum(1 for r in rows if r.get("narrated"))
        tail = (f"본문 근거 표 {len(rows) - n_nar}행 + 레이어 서술이 표 밖에서 인용한 {n_nar}행 "
                "— 뒤쪽은 상위 표시 건수 밖이라 표에는 넣지 않았고, 레이어 서술이 인용했으므로 "
                "이 목록에는 넣는다."
                ) if n_nar else ""
        chunks += _ledger_axis_head(a, "chunk", len(rows), tail)
        _ct = _ledger_table("chunk")
        chunks += _table(_ct["columns"], _ct["align"], rows=
                         [[i, reader_reason(r), f"`{r['chunkId']}`",
                           r["span"] or _ledger_placeholder("no_body"),
                           r.get("condition") or _ledger_placeholder("no_tree"),
                           f"{_site(r)} / {r['collection']}"
                           + (f" · 찾은 레이어 `{r['source_axis']}`"
                              if r.get("source_axis") and r["source_axis"] != a["axis_id"] else "")]
                          for i, r in enumerate(rows, 1)])

    joins, n_join = ["## 표준 본문 — 레이어 간 연결", ""], 0
    for a in log["axes"]:
        aid = a["axis_id"]
        jn = _axis_joins(log["cross_layer_joins"], aid, top)
        if not jn:
            continue
        n_join += len(jn)
        joins += _ledger_axis_head(a, "chunk", len(jn),
                                   "주장은 모두 '연결 지점이 이 레이어와 상대 레이어 양쪽 본문에 "
                                   "있다' 이며, 원문은 이 레이어의 원문 구간에서 그대로 옮겼다.")
        _jt = _ledger_table("join")
        joins += _table(_jt["columns"], _jt["align"], rows=
                        [[i, f"`{j['anchor']}`", ", ".join(f"`{x}`" for x in j["others"]),
                          j["verbatim"] or _ledger_placeholder("none"),
                          f"{_machine_surface('anchor_kind_surface', j['kind'])} · "
                          f"{_tier_cell(j['tier'], j['term'])}",
                          f"`{j['chunkId']}`",
                          j.get("collection") or _ledger_placeholder("none")]
                         for i, j in enumerate(jn, 1)])
    if not n_join:
        joins += [plan_doc.absence_phrase("not_found", "성립한 레이어 간 연결"), ""]

    trs = st.get("trs") or []
    study = ["## 표준 본문 — 심의 문서(제안·평가·합의·미결)", ""]
    study += _note("근거 종류 표준 본문 — 성격은 본문에 나온 표현을 **대소문자 무시**로 "
                   "매치해 붙였다. 그래서 그 표현은 본문 표기와 형태가 다를 수 있어 원문 열을 "
                   "두지 않는다. 본문 인용이 필요하면 원문 구간 ID로 다시 찾으면 된다.")
    if trs:
        _st = _ledger_table("study")
        study += _table(_st["columns"], _st["align"], rows=
                        [[i, _machine_surface("study_role_surface", t.get("role")),
                          f"`{t.get('role_cue') or '-'}`",
                          ", ".join(f"`{d['axis_id']}`" for d in t.get("related_axes") or []) or "-",
                          f"`{t.get('chunkId')}`",
                          f"{t.get('collection')} / {t.get('tr')} "
                          f"({t.get('meeting') or '-'}, {t.get('agenda_item') or '-'})"]
                         for i, t in enumerate(trs, 1)])
    else:
        study += ["심의 문서 원소 0건.", ""]

    web = log.get("web_reinforcement") or []
    ext = ["## 외부 출처 — 웹 보강", ""]
    if web:
        ext += _note("근거 종류 외부 출처 — 직접 찾은 웹 문서다. 수집 범위 안 근거와 같은 "
                     "무게로 섞지 않는다. 외부 원문은 표 셀에 접으면 절 제목과 "
                     "문단의 줄 구분을 유지하도록 레코드마다 블록으로 표시한다.")
        for i, w in enumerate(web, 1):
            cond = w.get("condition") or "-"
            gid = w.get("gap_id") or "-"
            aid = w.get("axis_id")
            ext += _head(f"{i}. 공백 `{gid}` — 조건 {cond}"
                         + (f" · 레이어 `{aid}`" if aid else ""), 3)
            ext += [f"- 나간 사유: {_para(w.get('gap'))}",
                    f"- 출처: {_para(w.get('url'))}",
                    f"- 찾은 주체: `{_para(w.get('retrieved_by'))}`", ""]
            ext += _quote_lines(w.get("verbatim"))
    else:
        ext += ["웹 보강 0건 — 이 문서는 수집 범위 안 근거로 작성됐다. 남은 공백은 "
                "`01_feature_plan.md` 의 미결 항목으로 열어 둔다.", ""]

    drop = ["## 쓰지 않은 근거 집계", ""]
    drop += _note("찾았지만 본문 근거로 쓰지 않은 몫은 사유와 함께 여기 남는다"
                  "(뺀 근거도 사유 없이 지우지 않는다). `표 인용`은 레이어 절의 근거 표에 실린 "
                  f"상위 {top}건이고, `서술 인용`은 그 표 밖에서 레이어 서술이 직접 든 근거다 — 둘의 "
                  "합이 이 레이어의 근거 목록 행 수이며, `상위 밖 생략`은 둘 어디에도 안 쓰인 나머지다.")
    drop += _table(["레이어", "본문에 쓴 근거", "표 인용", "서술 인용", "중복 생략", "상위 밖 생략", "근거로 쓰지 않음"],
                   "lrrrrrr",
                   [[f"`{a['axis_id']}`", a["serialized"]["used_hits"],
                     len(cites.get(a["axis_id"]) or []),
                     sum(1 for r in (ledger_cites.get(a["axis_id"]) or []) if r.get("narrated")),
                     a["serialized"]["omitted_duplicate"],
                     a["serialized"]["omitted_over_top"], a["serialized"]["dropped_hits"]]
                    for a in log["axes"]])
    tri = log["truncation"]["join_triage"]
    tiers: dict = {}
    for j in log["cross_layer_joins"]:
        _t = str((j.get("identity") or {}).get("tier") or "")
        k = _machine_surface("join_tier_surface", _t) if _t else "미상"
        tiers[k] = tiers.get(k, 0) + 1
    drop += _table(["구분", "건수", "내역"], "lrl",
                   [["등재된 연결", len(log["cross_layer_joins"]),
                     ("; ".join(f"{k}: {v}" for k, v in sorted(tiers.items())) or "없음")
                     + " (이름 일치 = 연결 지점 표기가 곧 feature 검색어 · "
                       "인용문 일치 = 함께 뜬 인용 구간이 그 검색어를 담음)"],
                    ["일반 연결 지점", tri["generic_anchor_joins"]["count"],
                     tri["generic_anchor_joins"]["reason"]],
                    ["기각된 연결 지점", tri["rejected_anchors"]["count"],
                     "; ".join(f"{k}: {v}" for k, v in tri["rejected_anchors"]["by_reason"].items())],
                    ["심의 문서 제외", st["scanned"]["dropped"],
                     f"스캔 {st['scanned']['elements']}건 중 — 사유별 내역은 아래 표"]])
    reasons = sorted((st["scanned"]["drop_reasons"] or {}).items(), key=lambda kv: -kv[1])
    drop += _head("심의 문서 제외 사유", 3)
    if reasons:
        drop += _table(["사유", "건수"], "lr", [[k, v] for k, v in reasons])
    else:
        drop += ["사유 기록 없음 — 제외 0건.", ""]

    blocks = [("관계 그래프 — WI 대응과 활동량", len(g_rows), graph),
              ("표준 본문 — 레이어별 근거", n_chunk, chunks),
              ("표준 본문 — 레이어 간 연결", n_join, joins),
              ("표준 본문 — 심의 문서(제안·평가·합의·미결)", len(trs), study),
              ("외부 출처 — 웹 보강", len(web), ext),
              # 축별 집계 + 구분 4행 + 심의 문서 제외 사유
              ("쓰지 않은 근거 집계", len(log["axes"]) + 4 + len(reasons), drop)]
    L = [f"# {log['feature_keyword']} — 근거 목록", ""]
    L += _note("인코딩 규칙: 표 셀 안의 `|` 는 `\\|` 로 이스케이프하고 줄바꿈은 한 줄로 접었다"
               "(표 밖 인용 블록은 줄 경계를 그대로 둔다). "
               "`원문 그대로`는 원문 구간의 본문에서 그대로 옮긴 문자열이며, 해당 구간의 "
               "메타데이터(절 제목 등)가 아니다. 근거 종류는 표준 본문(찾은 본문) · "
               "관계 그래프(Neo4j 집계) · 외부 출처(직접 찾은 웹 문서) 로만 적는다.")
    L += ["## 목차", ""]
    L += _table(["절", "행"], "lr", [[t, n] for t, n, _ in blocks])
    for _, _, b in blocks:
        L += b
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 자가점검 · 기록
# ---------------------------------------------------------------------------

def preflight_foreign_specs(case_dir: Path, log: dict) -> list:
    """본문에 적힌 미적재 spec 이 근거 출처 없이 남았는지 — 게이트의 판정 함수를 그대로 쓴다."""
    rows = boundary_gate._body_lines(case_dir)
    offend = boundary_gate.foreign_spec_offenders(log, rows)
    return [{"spec": s, "where": v} for s, v in sorted(offend.items())]


def pending_markers(case_dir: Path) -> list:
    out = []
    for name in (SCOPE_NAME, PLAN_NAME, LEDGER_NAME):
        p = case_dir / name
        if not p.is_file():
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines()):
            if PENDING in line:
                out.append({"file": name, "line": i + 1, "text": line.strip()[:120]})
    return out


def render_binding(case_dir: Path, log: dict) -> dict:
    """Snapshot the inputs and outputs used for this structured rendering."""
    source_rows = (log.get("truncation") or {}).get("sources", [])
    paths = [PROJECT_ROOT / row["path"] for row in source_rows]
    for row, path in zip(source_rows, paths):
        if not path.is_file() or sha256_file(path) != row.get("sha256"):
            raise ValueError("Step source changed after retrieval serialization: " + row["path"])
    paths.extend([case_dir / SYNTHESIS_NAME, Path(__file__),
                  planning_common.AXIS_MAP_PATH, Path(planning_common.__file__)])
    # These local helpers directly select or render the recorded content and its
    # reading views. Gate implementations are checked separately by the audit.
    paths.extend(Path(module.__file__) for module in (
        plan_doc, layer_sweep, release_registry, spec_registry, plan_split))
    rows = []
    for path in dict.fromkeys(p.resolve() for p in paths):
        if not path.is_relative_to(PROJECT_ROOT.resolve()):
            raise ValueError("render input must be inside the project")
        if path.is_file():
            rows.append({"path": path.relative_to(PROJECT_ROOT.resolve()).as_posix(),
                         "sha256": sha256_file(path)})
    return {"schema": 1, "inputs": rows,
            "outputs": {name: sha256_file(case_dir / name)
                        for name in (SCOPE_NAME, PLAN_NAME, LEDGER_NAME)}}


def verify_render_binding(case_dir: Path, log: dict) -> None:
    """Reject source, synthesis or output changes made after rendering."""
    binding = log.get("render_binding")
    if not isinstance(binding, dict) or binding.get("schema") != 1:
        raise ValueError("workflow close requires a current Step 6 render binding")
    expected_synthesis = (case_dir / SYNTHESIS_NAME).resolve()
    inputs = binding.get("inputs")
    if not isinstance(inputs, list) or not any(
            isinstance(row, dict) and
            (PROJECT_ROOT / str(row.get("path", ""))).resolve() == expected_synthesis
            for row in inputs):
        raise ValueError("workflow close requires rendered synthesis.json")
    if binding != render_binding(case_dir, log):
        raise ValueError("render inputs or outputs changed; rerun Step 6 and review the rendered plan")


def write_case(case_dir: Path, log: dict, scope: str, plan: str, ledger: str) -> dict:
    case_dir.mkdir(parents=True, exist_ok=True)
    for name, text in ((SCOPE_NAME, scope), (PLAN_NAME, plan), (LEDGER_NAME, ledger)):
        planning_common.write_text_atomic(case_dir / name, text)
    log["render_binding"] = render_binding(case_dir, log)
    write_json(case_dir / LOG_NAME, log)
    # 본체를 낸 자리에서 섹션 분할 읽기 뷰도 같이 낸다. 분리해 두면 본체만 새로 나가고 뷰가
    # 옛 본체로 남는 상태가 생기고, 그 상태는 손으로 고친 뷰와 구별되지 않는다.
    plan_split.write_split(case_dir)
    return {name: (case_dir / name).stat().st_size
            for name in (SCOPE_NAME, PLAN_NAME, LEDGER_NAME, LOG_NAME)}


def close_case(case_dir: Path, workflow_dirs=()) -> dict:
    """본문 SHA256을 로그에 기록한다. 필수 파일이 없거나 비었으면 예외를 발생시키고, PENDING이 남아 있으면 closed=False를 반환한다."""
    plan_p, log_p = case_dir / PLAN_NAME, case_dir / LOG_NAME
    missing = [name for name in (SCOPE_NAME, PLAN_NAME, LEDGER_NAME, LOG_NAME)
               if not (case_dir / name).is_file() or not (case_dir / name).stat().st_size]
    if missing:
        raise FileNotFoundError(f"{case_dir} 에 필수 산출물이 없거나 비었다: {missing}")
    pend = pending_markers(case_dir)
    if pend:
        return {"closed": False, "pending": pend}
    log = json.loads(log_p.read_text(encoding="utf-8"))
    if workflow_dirs or "evidence_workflows" in log:
        verify_render_binding(case_dir, log)
        sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
        from common.evidence_workflow import verified_binding, verify_registered
        registered = list(log.get("evidence_workflows", []))
        verify_registered(registered, plan_p, root=PROJECT_ROOT)
        for directory in workflow_dirs:
            binding = verified_binding(Path(directory), plan_p, root=PROJECT_ROOT)
            if binding not in registered:
                registered.append(binding)
        log["evidence_workflows"] = registered
    digest = sha256_bytes(plan_p.read_bytes())
    prev = (log.get("provenance") or {}).get("answer_sha256")
    log.setdefault("provenance", {})["answer_sha256"] = digest
    if prev and prev != digest:
        log["provenance"]["regenerated"] = True
    write_json(log_p, log)
    return {"closed": True, "answer_sha256": digest, "previous": prev,
            "regenerated": bool(log["provenance"].get("regenerated"))}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def synthesize(case_id: str, feature: str, case_dir: Path) -> dict:
    steps = load_steps(case_id)
    checks = input_checks(steps)
    for name, status, detail in checks:
        print(f"[{status}] {name} — {detail}")
    if any(s == "FAIL" for _, s, _ in checks):
        raise SystemExit(1)

    synth = load_synthesis(case_dir, case_id)
    bodies = load_bodies(case_id)
    log = assemble_log(steps, case_id, feature, synth=synth, bodies=bodies)
    _EVIDENCE.clear()
    _EVIDENCE.update(_spec_evidence(log))  # 표기가 회수 실적을 따라가게 — 렌더 전에 채운다
    idents = _identity_terms(steps["step1"])
    steps["step2"]["cross_layer_joins"] = []  # 조인 원본은 로그로 옮겼다 — 메모리에서 놓는다
    _merge_bounds_bodies(bodies, log)
    top = log["truncation"]["effective_top"]
    linked = _linked_chunks(log, synth)
    cites = {a["axis_id"]: _cited_hits(a, bodies, idents, top,
                                       linked.get(a["axis_id"], frozenset()),
                                       log.get("evidence_bindings"))
             for a in log["axes"]}
    assert_citations_recorded(synth, _log_chunk_index(log))
    assert_bounds_recovered(synth, steps["step5"])
    # 제어 아티팩트 대조는 corpus 본문에서 일어난다. 본문 사전을 놓기 전에 필요한 부분집합만
    # 복사한다. 이름의 근거는 합성 서술 대신 회수한 corpus 본문에서 확인한다.
    ctrl_reg = _ctrl_registry(steps["step5b"])
    ctrl_bodies = _ctrl_bodies(synth, bodies)

    regenerated = (case_dir / LOG_NAME).is_file()
    log["provenance"]["regenerated"] = regenerated
    scope = render_scope(log, steps, synth)
    # 본문의 인용 id를 원장에 포함하므로 본문을 먼저 렌더한다.
    plan = render_plan(log, steps, cites, idents, synth, ctrl_reg, ctrl_bodies)
    ledger_cites = _ledger_hits(log, cites, synth, bodies, idents, plan)
    del bodies
    ledger = render_ledger(log, steps, cites, ledger_cites, idents)
    sizes = write_case(case_dir, log, scope, plan, ledger)

    foreign = preflight_foreign_specs(case_dir, log)
    pend = pending_markers(case_dir)
    return {"case_dir": case_dir, "sizes": sizes, "foreign": foreign, "pending": pend,
            "axes": len(log["axes"]), "joins": len(log["cross_layer_joins"]),
            "cited": sum(len(v) for v in cites.values()),
            "ledger_rows": sum(len(v) for v in ledger_cites.values()),
            "regenerated": regenerated}


def main() -> int:
    ap = argparse.ArgumentParser(description="Step 6 — 케이스 산출물 합성")
    ap.add_argument("--case-id", required=True, help="로그 디렉토리 이름 (logs/capability/feature-planning/<case-id>)")
    ap.add_argument("--feature", default="", help="feature 키워드 (기본: Step 0 기록값)")
    ap.add_argument("--case-dir", default="", help="산출물 디렉토리 (기본: 회수 기록이 그 case-id 를 선언한 케이스 디렉토리)")
    ap.add_argument("--close", action="store_true", help="본문 해시를 로그에 스탬프하고 닫는다")
    ap.add_argument("--evidence-workflow", type=Path, action="append", default=[], help="해시를 기록할 기획과 일치하는 운영 검토 실행")
    args = ap.parse_args()

    case_dir = Path(args.case_dir) if args.case_dir else planning_common.case_dir_for(args.case_id)
    if not case_dir.is_absolute():
        case_dir = (PROJECT_ROOT / case_dir).resolve()

    if args.evidence_workflow and not args.close:
        ap.error("--evidence-workflow requires --close")
    if args.close:
        res = close_case(case_dir, args.evidence_workflow)
        if not res["closed"]:
            print(f"[FAIL] close — 미완 자리 {len(res['pending'])}건 남음")
            for p in res["pending"][:10]:
                print(f"  {p['file']}:{p['line']} {p['text']}")
            return 1
        print(f"[OK] close — answer_sha256={res['answer_sha256']} "
              f"regenerated={res['regenerated']}")
        return 0

    feature = args.feature
    if not feature:
        p = log_dir(args.case_id) / STEP_FILES["step0"][0]
        feature = json.loads(p.read_text(encoding="utf-8")).get("feature_keyword", "")
    res = synthesize(args.case_id, feature, case_dir)
    print(f"-> {res['case_dir']}")
    for k, v in res["sizes"].items():
        print(f"   {k}: {v} B")
    print(f"axes={res['axes']} joins={res['joins']} cited={res['cited']} "
          f"ledger_rows={res['ledger_rows']} regenerated={res['regenerated']}")
    print(f"pending={len(res['pending'])} (합성 주체가 채울 자리)")
    if res["foreign"]:
        print(f"[FAIL] preflight.foreign_spec — 표기 없는 미적재 spec {len(res['foreign'])}건")
        for f in res["foreign"][:10]:
            where = f["where"]
            shown = ", ".join(where[:3]) + (f" 외 {len(where) - 3}곳" if len(where) > 3 else "")
            print(f"  {f['spec']} — {shown}")
        return 1
    print("[OK] preflight.foreign_spec — 표기 없는 미적재 spec 0건")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
