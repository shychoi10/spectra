#!/usr/bin/env python3
"""check_feature_layer_coverage.py — feature-planning 케이스의 레이어 커버리지 완결성 게이트.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml (축 universe · verdict 규약 SoT)
      docs/capability/feature-planning/README.md (케이스 산출물 계약)
Ontology: n/a (산출물 검증 도구)

무엇을 막는가
  선언된 축 목록의 누락, verdict 및 근거 형식을 검사한다. feature의 적용 범위는
  축을 삭제하는 대신 verdict로 기록한다. absent 판정에는 약어·풀네임/서술형·
  앵커 식별자 세 어휘 갈래의 조회 기록이 필요하며, 조회가 충분하지 않은 상태는
  inconclusive로 구분한다.

teaching-to-the-test 금지
  축 id · spec 번호 · feature 고유 문자열을 코드에 두지 않는다. 축 universe 와 verdict
  어휘는 layer_axis_map.yaml(common 로더)에서만 읽고, 어휘 갈래 판정은 도메인 어휘가 아니라
  토큰 모양(대문자 약어 / 다단어 산문 / 식별자 shape)으로만 한다.

사용:
    python3 check_feature_layer_coverage.py                 # cases/ 전체 순회
    CASE_DIR='/absolute/path/to/your/case'  # 실제 검사할 케이스 디렉터리로 바꾼다.
    python3 check_feature_layer_coverage.py --case-dir "$CASE_DIR"

exit 0 = PASS(blocking 위반 0건), exit 1 = blocking FAIL.
케이스 디렉토리가 없으면 SKIP(exit 0)이다. 케이스가 있지만 실제 판정이 0건이면
case.nothing_adjudicated로 FAIL(exit 1)을 보고한다.
LLM 호출: 0건.

## Changelog
- 초판: 축 universe 완결성, verdict 어휘, 근거 형식(회수 · census · out_of_corpus),
  recovered 의 의미검색 증거, absent 의 어휘 3갈래 소진, hit disposition 사유.
- 1.1.0: 어휘 갈래 판정의 shape 역추론 폴백을 드러내는 검사(`axis.lexical_class_source`)
  신설 — 폴백은 유지하되 발동 사실이 출력에 남는다(생성기가 `probes[].lexical_class` 를
  아예 싣지 않아도 조용히 통과하던 결함). 그리고 판정 0건 케이스를 통과로 세지 않게
  `case.nothing_adjudicated` 로 분리(대상 부재 SKIP 과 구분).
- 1.2.0: 결손 근거 형식을 식별 어휘 census 로 한정(이웃 어휘 census 로 부재를 뒤집던 오판)
  · spec 조건이 실제로 모집단을 좁혔는지 되짚는 검사 3종 신설
  (`contract.spec_field_declared` · `probe.spec_discrimination` · `census.spec_discrimination`).
- 1.3.0: 회수 기록 스키마 3 수용 — 기록에 제약값 되짚기(`bounds_probes`)가 들어왔다.
  수용 판본을 올리지 않으면 게이트가 최신 기록을 스키마 불일치로 되밀어, 실제 결함이
  아닌 자리에서 케이스 전체가 FAIL로 판정된다.
- 1.4.0: 판정 단위가 덮은 선언 단위와 지면 표기를 보는 검사 3종을 이력에 올린다. 세 행은
  코드보다 먼저 서 있었는데 이 changelog 에만 없었다 — 게이트가 자기가 자란 자리를 기록하지
  않으면 blocking 행 계수가 어디서 늘었는지 되짚을 수 없다.
  `axis.zero_recovery_disclosed`(근거 0건인 선언 spec 을 소절 본문이 이름으로 밝혔는가) ·
  `census.body_claim_form`(결손 주장의 (spec, collection) 전수 계수가 선언된 표기로 전량
  실렸는가) · `axis.reason_machine_echo`(기계 판정 사유가 독자 지면에 그대로 실렸는가).
  세 행 모두 문구·형식을 축 지도 선언에서만 읽는다(어휘를 코드에 두지 않는다).
- 1.5.0: `axis.cross_axis_only_disclosed` 신설 — 적재된 대상 spec 인데 근거가 전량
  cross_cutting 컬렉션(기고·CR·TR)에서만 온 자리를 소절이 밝혔는가. `zero_recovery`
  검사는 적재 spec 이 hit 을 하나라도 가지면 통과시키므로 CR 청크 한 건이 TS 본문 결손을
  덮고 있었다(실측: `l2_rlc_pdcp`/38.322 · `conformance`/38.508-1). 두 검사가 같은 확인
  방식을 쓰므로 `_disclosure_check` 로 술어를 하나로 합치고 밝힐 대상과 문구만 갈랐다 —
  사본을 두 벌 두면 한쪽만 고쳐지는 순간 다른 쪽이 제 산출물을 통과시킨다. 범-축으로 치는
  kind 목록도 코드가 아니라 축 지도 `cross_cutting[].collection_kind` 에서 읽는다.
- 1.6.0: 절 제목이 내건 spec 을 그 절이 실제로 댔는지 보는 2행 신설 —
  `axis.declared_spec_cited`(서술이 선 소절은 대상 spec 을 최소 1회 인용했는가) ·
  `axis.absence_stated`(서술이 한 줄도 서지 않은 소절은 그 결손을 판정으로 적었는가).
  판정을 축 verdict 가 아니라 산출물의 근거 칸에 실린 chunkId 에서 재는 것이 요점이다 —
  verdict 로 재면 '산출물이 계약을 지켰는가' 가 아니라 '생성기가 제 입력을 옮겼는가' 가 되고,
  실제 결함이 그 모양으로 나갔다. 두 행으로 가르는 이유는 '서술이 선 소절' 만 보면 빈 소절이
  판정 대상 0건으로 조용히 통과하기 때문이다. 귀속은 chunkId 생김새가 아니라 회수 기록이
  hit 마다 적어 둔 spec 에서만 읽는다.
- 1.7.0: 한눈에 보기 표의 숫자 칸을 회수 기록과 맞대는 1행 신설
  (`overview.count_column_matches_log`). 종전에는 열 이름이 "회수한 근거 전부" 를 말하는데
  칸에는 본문 표시 상한이 실려, 상한에 걸린 레이어 열한 개가 전부 같은 수로 서 있었다
  (실제 회수량 2~756건). 이름이 명명한 양과 칸에 담긴 양이 두 자리에 갈려 있었고 그 둘을
  맞대는 자리가 없었다. 어느 칸을 어느 자리와 맞댈지는 축 지도 `overview_table` 선언에서
  읽는다 — 칸 이름을 검사가 리터럴로 들면 열을 늘린 회전에서 검사가 조용히 0건이 된다.
- 1.8.0: 근거 상태 표기를 그 레이어가 실제로 댄 것과 맞대는 1행
  (`axis.state_matches_evidence`)과, 기본값이 아닌 상태로 선 행이 이유 칸을 함께 채웠는지
  보는 1행(`scope.state_reason_paired`)을 신설했다. 앞의 것은 절 머리가 "표준 근거 있음"
  이라 적고 바로 다음 줄이 "대상 spec 을 인용한 항목이 한 건도 없다" 고 적는 자리를 막는다
  — 회수 판정("찾았는가")과 이 표기가 말하는 것("그 근거가 이 레이어 이름이 약속하는 규정을
  대는가")이 다른 양인데 한 표기를 같이 쓰고 있었다. 뒤의 것은 그 수리가 만든 형제 자리를
  막는다 — 상태만 갈아 끼우고 이유 칸을 비워 두면 판정만 서고 까닭이 문서 어디에도 없다.
"""
from __future__ import annotations

__version__ = "1.8.0"

import argparse
import json
import math
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
import plan_doc  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
LOG_NAME = "retrieval_log.json"
PLAN_NAME = "01_feature_plan.md"
LEDGER_NAME = "02_evidence_ledger.md"
SUPPORTED_LOG_SCHEMAS = (3, 4)  # 게이트에서 지원하는 검색 기록 스키마 버전
# 지원 버전은 생성기의 LOG_SCHEMA_VERSION과 별도로 관리한다. 새 스키마의 필드와 검사를
# 확인한 뒤 이 목록에 추가하여 생성기 변경이 검사기의 자동 승인으로 이어지지 않게 한다.
# 버전 4는 버전 3에 definition_sites를 추가했으며, 이 게이트가 읽는 필드는 동일하다.

# blocking FAIL 시 요약 줄에 찍는 토큰. rule_registry.yaml 항목의 `blocking_token` 이
# 가리키는 실제 문자열이며, 이 게이트는 audit_answer.py 의 토큰 표가 아니라 exit code 로
# 강제된다(run_all_integrity_checks.py 경유).
BLOCKING_TOKEN = "FEATURE-LAYER-COVERAGE"

# 한눈에 보기 표의 축 칸은 "이름 `축id`" 꼴로 렌더된다. 여기서 읽는 것은 축 이름이 아니라
# backtick 안의 식별자다 — 이름은 산문이라 바뀌지만 식별자는 회수 기록의 키다.
AXIS_CELL_RE = re.compile(r"`([^`]+)`")

# verdict 어휘 정본은 common — 네 값을 그대로 받는다.
VERDICT_INCONCLUSIVE = planning_common.VERDICT_INCONCLUSIVE
VERDICTS = planning_common.VERDICTS

DISPOSITION_USED = "used"
DISPOSITION_DROPPED = "dropped"

# 어휘 갈래 3종 — 도메인 어휘가 아니라 토큰 모양으로만 판정한다.
CLASS_ABBREV = "abbreviation"          # 약어: 대문자(+숫자) 단일 토큰
CLASS_DESCRIPTIVE = "descriptive"      # 풀네임/서술형: 소문자 다단어 산문
CLASS_ANCHOR = "anchor_identifier"     # 앵커 식별자: camelCase · 연결자+숫자 · dotted 번호
LEXICAL_CLASSES = (CLASS_ABBREV, CLASS_DESCRIPTIVE, CLASS_ANCHOR)

# 갈래 판정의 출처. 생성기가 실은 선언인지, 질의 shape 로 역추론한 폴백인지.
SOURCE_DECLARED = "declared"
SOURCE_INFERRED = "inferred"

# 산출물이 열린다는 사실만 말하는 전제 확인 검사의 이름 접두(`artifact.*`). 케이스 내용에
# 대한 판정이 아니므로 "이 케이스를 검증했다" 의 근거로 세지 않는다.
PRECONDITION_FAMILY = "artifact"

_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*")
_ABBREV_RE = re.compile(r"^[A-Z][A-Z0-9]{1,7}$")
_CAMEL_RE = re.compile(r"[a-z0-9][A-Z]")
_JOINED_RE = re.compile(r"^(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)+$")
_DOTTED_RE = re.compile(r"\d+\.\d+")
_TOKEN_STRIP = " \t\"'`()[]{}<>,;:!?…"


# ---------------------------------------------------------------------------
# 어휘 갈래 판정
# ---------------------------------------------------------------------------

def _is_anchor(token: str) -> bool:
    """식별자 shape — camelCase, 문자+숫자 연결자 결합, dotted 번호 중 하나."""
    return bool(_CAMEL_RE.search(token) or _JOINED_RE.match(token) or _DOTTED_RE.search(token))


def _is_abbrev(token: str) -> bool:
    return bool(_ABBREV_RE.match(token))


def _is_descriptive(query: str) -> bool:
    """소문자를 포함한 4자 이상 단어가 2개 이상이면 서술형 프레이즈로 본다."""
    words = [w for w in _WORD_RE.findall(query) if len(w) >= 4 and any(c.islower() for c in w)]
    return len(words) >= 2


def lexical_classes(query: str) -> set:
    out: set = set()
    for raw in str(query or "").split():
        tok = raw.strip(_TOKEN_STRIP)
        if not tok:
            continue
        if _is_anchor(tok):
            out.add(CLASS_ANCHOR)
        elif _is_abbrev(tok):
            out.add(CLASS_ABBREV)
    if _is_descriptive(str(query or "")):
        out.add(CLASS_DESCRIPTIVE)
    return out


def probe_classes(probe: dict) -> tuple:
    """프로브의 어휘 갈래와 그 출처 — `(갈래 집합, SOURCE_DECLARED|SOURCE_INFERRED)`.

    생성기가 `lexical_class` 를 실으면 그 선언을 쓰고, 없으면 질의 shape 로 역추론한다.
    폴백을 남겨 두는 이유는 이 스키마 이전에 생성된 로그도 읽혀야 하기 때문이다. 다만
    발동 사실은 반드시 출력에 드러난다 — 조용한 폴백은 "필드가 아예 산출되지 않음" 이라는
    생성기 결함을 게이트 녹색으로 덮는다.
    """
    declared = probe.get("lexical_class")
    if isinstance(declared, str):
        declared = [declared]
    if isinstance(declared, list):
        picked = {c for c in declared if c in LEXICAL_CLASSES}
        if picked:
            return picked, SOURCE_DECLARED
    return lexical_classes(probe.get("query", "")), SOURCE_INFERRED


# ---------------------------------------------------------------------------
# 판정 유닛
# ---------------------------------------------------------------------------

def _hits(axis_entry: dict) -> list:
    out = []
    for p in axis_entry.get("probes") or []:
        out += list(p.get("hits") or [])
    return out


def _used_hits(axis_entry: dict) -> list:
    return [h for h in _hits(axis_entry)
            if str(h.get("disposition", "")).lower() == DISPOSITION_USED
            and str(h.get("chunkId") or "").strip()]


def _semantic_scored(axis_entry: dict) -> list:
    """kind=semantic 프로브의 score-bearing hit — §0.6 의미검색 게이트 충족의 유일 근거."""
    out = []
    for p in axis_entry.get("probes") or []:
        if str(p.get("kind", "")).lower() != "semantic":
            continue
        for h in p.get("hits") or []:
            score = _float_or_none(h.get("score"))
            if score is not None and score > 0:
                out.append(h)
    return out


def _census_rows(axis_entry: dict) -> list:
    return [r for r in (axis_entry.get("census") or []) if isinstance(r, dict)]


def _int(value, default: int = -1) -> int:
    parsed = _count(value)
    return default if parsed is None else parsed


def _count(value) -> int | None:
    """계수는 0 이상의 정수 또는 그 숫자 문자열로 받는다. bool·실수는 계수가 아니다."""
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _validate_log_shape(log) -> None:
    """판정에 쓰는 컨테이너와 계수의 형식을 먼저 확인한다. 판정 의미는 각 검사에서 다룬다."""
    if not isinstance(log, dict):
        raise ValueError("최상위 값은 JSON 객체여야 함")
    if type(log.get("schema_version")) is not int:
        raise ValueError("schema_version은 정수여야 함")
    axes = log.get("axes")
    if not isinstance(axes, list):
        raise ValueError("axes는 객체 항목의 목록이어야 함")
    for index, entry in enumerate(axes):
        if (not isinstance(entry, dict) or not isinstance(entry.get("axis_id"), str)
                or not entry["axis_id"].strip()):
            raise ValueError(f"axes[{index}]에는 비어 있지 않은 문자열 axis_id가 필요함")
        for field in ("specs", "probes", "census"):
            if field not in entry:
                continue
            rows = entry[field]
            expected = str if field == "specs" else dict
            if not isinstance(rows, list) or any(not isinstance(row, expected) for row in rows):
                raise ValueError(f"axes[{index}].{field}의 목록·항목 형식 오류")
        for probe in entry.get("probes", []):
            hits = probe.get("hits", [])
            if not isinstance(hits, list) or any(not isinstance(hit, dict) for hit in hits):
                raise ValueError(f"axes[{index}].probes[].hits는 객체 항목의 목록이어야 함")
            for field in ("kind", "collection", "spec", "query"):
                if probe.get(field) is not None and not isinstance(probe[field], str):
                    raise ValueError(f"axes[{index}].probes[].{field}는 문자열이어야 함")
            for hit in hits:
                if hit.get("spec") is not None and not isinstance(hit["spec"], str):
                    raise ValueError(f"axes[{index}].probes[].hits[].spec은 문자열이어야 함")
        for row in entry.get("census", []):
            total, matched = _count(row.get("total")), _count(row.get("matched"))
            if total is None or matched is None or matched > total:
                raise ValueError(f"axes[{index}].census[]는 0 ≤ matched ≤ total인 정수 계수가 필요함")
            if "identity" in row and type(row["identity"]) is not bool:
                raise ValueError(f"axes[{index}].census[].identity는 불리언이어야 함")
            for field in ("collection", "spec", "term"):
                if row.get(field) is not None and not isinstance(row[field], str):
                    raise ValueError(f"axes[{index}].census[].{field}는 문자열이어야 함")


def _spec_discrimination(present: list) -> list:
    """spec 필드 선언, 프로브 hit의 spec, spec별 census 계수를 검사 행으로 반환한다.

    contract.spec_field_declared는 모든 collection kind의 spec_field 키 존재를 검사한다
    (null 허용). probe.spec_discrimination은 spec 조건을 쓴 프로브의 hit.spec을
    요청 spec과 비교하고 spec 미기재 hit를 별도로 센다. census.spec_discrimination은
    total이 양수인 행에서 컬렉션·토큰·matched·total이 같고 spec만 다른 쌍을 찾는다.
    계수 충돌은 advisory SKIP로 보고하며 필터 실패로 확정하지 않는다.
    """
    rows: list = []
    contracts = planning_common.load_axis_map().get("collection_contracts") or {}
    undeclared = [k for k, v in contracts.items() if "spec_field" not in (v or {})]
    if not contracts:
        rows.append(("contract.spec_field_declared", "blocking", "SKIP",
                     "collection_contracts 선언 0건 — 판정 대상 없음"))
    else:
        rows.append(("contract.spec_field_declared", "blocking",
                     "FAIL" if undeclared else "PASS",
                     (f"`spec_field` 키를 적지 않은 kind {len(undeclared)}건: "
                      f"{', '.join(undeclared)} — 키 부재와 null 이 코드에서 같은 값으로 읽혀 "
                      f"필터가 조용히 사라진다") if undeclared else
                     f"kind {len(contracts)}종 전부 `spec_field` 명시(null 포함)"))

    def _spec_field(collection: str):
        k = planning_common.contract_kind_for_collection(collection or "")
        if k is None:
            return None
        return (contracts.get(k) or {}).get("spec_field")

    off, judged, unjudgeable = [], 0, 0
    for aid, a in present:
        for pr in a.get("probes") or []:
            coll, want = pr.get("collection"), pr.get("spec")
            if not coll or not want or not _spec_field(coll):
                continue
            for h in pr.get("hits") or []:
                got = h.get("spec")
                if got is None:
                    unjudgeable += 1
                    continue
                judged += 1
                if str(got) != str(want):
                    off.append(f"{aid}/{coll}: spec={want} 로 조회했는데 hit {h.get('chunkId')} 는 {got}")
    if not judged and not unjudgeable:
        rows.append(("probe.spec_discrimination", "blocking", "SKIP",
                     "spec 조건이 걸린 프로브의 hit 0건 — 되짚을 대상 없음"))
    elif not judged:
        rows.append(("probe.spec_discrimination", "blocking", "SKIP",
                     f"hit {unjudgeable}건 전부 spec 미기재 — 무검증이지 통과가 아니다"))
    else:
        tail = f" · spec 미기재로 판정 못한 hit {unjudgeable}건" if unjudgeable else ""
        rows.append(("probe.spec_discrimination", "blocking", "FAIL" if off else "PASS",
                     (f"조회한 spec 과 다른 spec 의 hit {len(off)}건: " + " | ".join(off[:4])
                      + (f" (외 {len(off)-4}건)" if len(off) > 4 else "")
                      + " — spec 조건이 모집단을 좁히지 못했다" + tail) if off else
                     f"spec 조건이 걸린 hit {judged}건 전부 조회한 spec 과 일치{tail}"))

    seen: dict = {}
    collide: list = []
    for aid, a in present:
        for c in _census_rows(a):
            coll, spec = c.get("collection"), c.get("spec")
            if not coll or not spec or not _spec_field(coll):
                continue
            # total이 양수인 census 행만 서로 비교한다. 0건끼리의 계수 일치는 제외한다.
            if _int(c.get("total"), 0) <= 0:
                continue
            key = (coll, str(c.get("term")), _int(c.get("matched")), _int(c.get("total")))
            prev = seen.get(key)
            if prev is None:
                seen[key] = (aid, spec)
            elif str(prev[1]) != str(spec):
                collide.append(f"{coll}/{c.get('term')!r}: spec {prev[1]}({prev[0]}) 와 "
                               f"{spec}({aid}) 가 matched={key[2]} total={key[3]} 로 동일")
    if not seen:
        rows.append(("census.spec_discrimination", "advisory", "SKIP",
                     "spec 조건이 걸린 census 행 0건 — 되짚을 대상 없음"))
    else:
        rows.append(("census.spec_discrimination", "advisory", "SKIP" if collide else "PASS",
                     (f"spec 만 다른데 계수가 동일한 census 쌍 {len(collide)}건: "
                      + " | ".join(collide[:4])
                      + (f" (외 {len(collide)-4}건)" if len(collide) > 4 else "")
                      + " — 같은 계수는 정상 필터에서도 가능하다. 실제 hit/spec 또는 필터 조회 기록으로 판정한다") if collide else
                     f"spec 조건이 걸린 서로 다른 계수 묶음 {len(seen)}개에서 spec 간 계수 충돌 0건"))
    return rows


def check_case(case_dir: Path) -> list:
    """단일 케이스 검사. (check, tier, status, detail) 튜플 목록."""
    out: list = []
    log_path = case_dir / LOG_NAME

    if not log_path.is_file():
        out.append(("artifact.retrieval_log", "blocking", "FAIL",
                    f"{LOG_NAME} 부재 — 케이스 디렉토리가 있는데 파이프라인 경유 증거가 없다."))
        return out
    try:
        log = json.loads(log_path.read_text(encoding="utf-8"))
        _validate_log_shape(log)
    except (OSError, ValueError) as e:
        out.append(("artifact.retrieval_log", "blocking", "FAIL", f"{LOG_NAME} 파싱 실패: {e}"))
        return out
    sv = log.get("schema_version")
    if sv not in SUPPORTED_LOG_SCHEMAS:
        out.append(("artifact.retrieval_log", "blocking", "FAIL",
                    f"schema_version={sv!r} (이 게이트 지원 = {SUPPORTED_LOG_SCHEMAS})"))
        return out
    out.append(("artifact.retrieval_log", "blocking", "PASS", f"{LOG_NAME} schema_version={sv}"))

    sot_ids = planning_common.axis_ids()
    sot_id_set = set(sot_ids)
    by_id: dict = {}
    dup: list = []
    for a in log.get("axes") or []:
        aid = a.get("axis_id")
        if aid in by_id:
            dup.append(aid)
        else:
            by_id[aid] = a
    missing = [aid for aid in sot_ids if aid not in by_id]
    extra = [aid for aid in by_id if aid not in sot_id_set]

    if missing or dup:
        detail = []
        if missing:
            detail.append(f"SoT 축 미기재 {len(missing)}/{len(sot_ids)}: {', '.join(missing)}")
        if dup:
            detail.append(f"중복 axis_id: {', '.join(str(d) for d in dup)}")
        out.append(("axis.universe", "blocking", "FAIL", " | ".join(detail)))
    else:
        note = f" (SoT 밖 축 {len(extra)}건은 corpus_boundary 게이트 소관: {', '.join(extra)})" if extra else ""
        out.append(("axis.universe", "blocking", "PASS",
                    f"SoT 축 {len(sot_ids)}건 전부 기재{note}"))

    present = [(aid, by_id[aid]) for aid in sot_ids if aid in by_id]
    if not present:
        for name in ("axis.verdict_vocabulary", "axis.evidence_form", "axis.semantic_evidence",
                     "axis.vocabulary_exhaustion", "axis.hit_disposition"):
            out.append((name, "blocking", "SKIP", "기재된 SoT 축 0건 — 판정 대상 없음"))
        out.append(("axis.lexical_class_source", "advisory", "SKIP",
                    "기재된 SoT 축 0건 — 판정 대상 없음"))
        out.extend(_spec_discrimination(present))
        out.extend(_zero_recovery_disclosed(case_dir, present))
        out.extend(_cross_axis_only_disclosed(case_dir, present))
        out.extend(_declared_spec_cited(case_dir, present))
        out.extend(_census_body_claim(case_dir, present))
        out.extend(_reason_machine_echo(case_dir, present))
        return out + _plan_axis_chapters(case_dir, sot_ids)

    # verdict 어휘
    bad_verdict = [f"{aid}={a.get('verdict')!r}" for aid, a in present
                   if a.get("verdict") not in VERDICTS]
    out.append(("axis.verdict_vocabulary", "blocking",
                "FAIL" if bad_verdict else "PASS",
                f"허용 밖 verdict: {', '.join(bad_verdict)}" if bad_verdict
                else f"{len(present)}축 verdict 전부 {'|'.join(VERDICTS)}"))

    # 근거 형식 — ① 회수 근거 ② census 근거 ③ out_of_corpus 선언 ④ inconclusive(프로브 필요)
    form_bad: list = []
    for aid, a in present:
        verdict = a.get("verdict")
        rows = _census_rows(a)
        if verdict == planning_common.VERDICT_RECOVERED:
            good = [h for h in _used_hits(a) if _float_or_none(h.get("score")) is not None]
            if not good:
                form_bad.append(f"{aid}: recovered 인데 chunkId+score 를 갖춘 used hit 0건")
        elif verdict == planning_common.VERDICT_ABSENT:
            # 결손 주장의 근거 형식은 **식별 어휘** census 다. 이웃 어휘(`handover`·`mobility`)가
            # 세어졌다는 사실은 그 절이 이 feature 를 다룬다는 뜻이 아니다 — 그것으로 부재를
            # 뒤집으면 이웃 어휘 공기만으로 축을 귀속시키는 false-join 을 게이트가 되레 강제한다.
            # 그래서 여기서는 identity 행만 본다. 단, identity 행이 하나도 없으면 그것은
            # "깨끗함"이 아니라 근거 형식 미충족이므로 FAIL 이다(검사 대상 0건 ≠ 통과).
            unmarked = [r for r in rows if "identity" not in r]
            irows = [r for r in rows if r.get("identity")]
            if not rows:
                form_bad.append(f"{aid}: absent 인데 census(matched/total) 행 0건 — 부재 근거 없음")
            elif unmarked:
                form_bad.append(f"{aid}: census {len(unmarked)}행이 identity 표시를 싣지 않음 — "
                                "식별/이웃 어휘를 가를 수 없어 부재 판정을 되짚지 못함")
            elif not irows:
                form_bad.append(f"{aid}: absent 인데 식별 어휘 census 행 0건 — "
                                "이웃 어휘 census 만으로는 부재 근거 형식 미충족")
            elif all(_int(r.get("total")) <= 0 for r in irows):
                form_bad.append(f"{aid}: absent 인데 census total 이 전부 0 — 미적재(out_of_corpus)이지 부재 아님")
            elif any(_int(r.get("matched"), 0) > 0 for r in irows):
                bad = next(r for r in irows if _int(r.get("matched"), 0) > 0)
                form_bad.append(f"{aid}: absent 인데 식별 어휘 census matched>0 — "
                                f"{bad.get('term')!r} {bad.get('matched')}/{bad.get('total')} "
                                f"({bad.get('collection')}) — 전수에 있는 것을 부재라 함")
        elif verdict == planning_common.VERDICT_OUT_OF_CORPUS:
            pass  # 선언 자체가 형식 충족. 선언의 정당성은 corpus_boundary 게이트가 본다.
        elif verdict == VERDICT_INCONCLUSIVE:
            if not (a.get("probes") or []):
                form_bad.append(f"{aid}: inconclusive 인데 probe 0건 — 축을 아예 건드리지 않은 것을 미결로 표기")
    out.append(("axis.evidence_form", "blocking", "FAIL" if form_bad else "PASS",
                " | ".join(form_bad) if form_bad
                else f"{len(present)}축 전부 회수/census/out_of_corpus/probe-보유 inconclusive 중 하나 충족"))

    # recovered 의 의미검색 증거 (lexical-only 회수 주장 차단)
    rec = [(aid, a) for aid, a in present if a.get("verdict") == planning_common.VERDICT_RECOVERED]
    if not rec:
        out.append(("axis.semantic_evidence", "blocking", "SKIP", "recovered 축 0건"))
    else:
        lex_only = [aid for aid, a in rec if not _semantic_scored(a)]
        out.append(("axis.semantic_evidence", "blocking", "FAIL" if lex_only else "PASS",
                    f"의미검색 score-bearing hit 없이 회수 주장: {', '.join(lex_only)}" if lex_only
                    else f"recovered {len(rec)}축 전부 semantic probe score-bearing hit 보유"))

    # 어휘 갈래 출처 — shape 역추론 폴백이 발동했는지 드러낸다(조용한 은폐 차단)
    n_declared = n_inferred = 0
    inferred_axes: list = []
    for aid, a in present:
        probes = a.get("probes") or []
        miss_here = 0
        for p in probes:
            if probe_classes(p)[1] == SOURCE_DECLARED:
                n_declared += 1
            else:
                n_inferred += 1
                miss_here += 1
        if miss_here:
            inferred_axes.append(f"{aid}({miss_here}/{len(probes)})")
    n_probes = n_declared + n_inferred
    if not n_probes:
        out.append(("axis.lexical_class_source", "advisory", "SKIP", "probe 0건 — 갈래 출처 판정 대상 없음"))
    else:
        head = ", ".join(inferred_axes[:8])
        tail = f" 외 {len(inferred_axes) - 8}축" if len(inferred_axes) > 8 else ""
        out.append(("axis.lexical_class_source", "advisory", "FAIL" if n_inferred else "PASS",
                    (f"probes[].lexical_class 미기재 {n_inferred}/{n_probes} — 갈래를 질의 shape 로 "
                     f"역추론해 판정했다(폴백 발동, 생성기가 갈래를 싣지 않음): {head}{tail}")
                    if n_inferred
                    else f"probe {n_probes}건 전부 lexical_class 선언 보유 — shape 역추론 폴백 미발동"))

    # absent 의 어휘 3갈래 소진
    absent = [(aid, a) for aid, a in present if a.get("verdict") == planning_common.VERDICT_ABSENT]
    if not absent:
        out.append(("axis.vocabulary_exhaustion", "blocking", "SKIP", "absent 축 0건"))
    else:
        unexhausted: list = []
        fallback_probes = 0
        for aid, a in absent:
            covered: set = set()
            for p in a.get("probes") or []:
                cls, source = probe_classes(p)
                covered |= cls
                if source == SOURCE_INFERRED:
                    fallback_probes += 1
            miss = [c for c in LEXICAL_CLASSES if c not in covered]
            if miss:
                unexhausted.append(f"{aid}: 미소진 {'/'.join(miss)} (보유 {'/'.join(sorted(covered)) or '없음'})")
        # 소진 판정의 근거가 선언인지 역추론인지는 판정과 함께 읽혀야 한다.
        note = (f" [갈래 출처: shape 역추론 폴백 {fallback_probes}프로브 — lexical_class 미기재]"
                if fallback_probes else "")
        out.append(("axis.vocabulary_exhaustion", "blocking", "FAIL" if unexhausted else "PASS",
                    ((" | ".join(unexhausted) + " → absent 대신 inconclusive 여야 함") if unexhausted
                     else f"absent {len(absent)}축 전부 약어/서술형/앵커 3갈래 소진") + note))

    # hit disposition — 무기록 드롭 차단
    disp_bad: list = []
    for aid, a in present:
        for h in _hits(a):
            d = str(h.get("disposition", "")).lower()
            cid = h.get("chunkId") or "?"
            if d not in (DISPOSITION_USED, DISPOSITION_DROPPED):
                disp_bad.append(f"{aid}/{cid}: disposition={h.get('disposition')!r}")
            elif d == DISPOSITION_DROPPED and not str(h.get("reason") or "").strip():
                disp_bad.append(f"{aid}/{cid}: dropped 인데 reason 공란")
    total_hits = sum(len(_hits(a)) for _, a in present)
    if total_hits == 0:
        out.append(("axis.hit_disposition", "blocking", "SKIP", "hit 0건"))
    else:
        out.append(("axis.hit_disposition", "blocking", "FAIL" if disp_bad else "PASS",
                    " | ".join(disp_bad[:12]) + (f" (외 {len(disp_bad)-12}건)" if len(disp_bad) > 12 else "")
                    if disp_bad else f"hit {total_hits}건 전부 used/dropped + 드롭 사유 보유"))

    out.extend(_spec_discrimination(present))
    out.extend(_zero_recovery_disclosed(case_dir, present))
    out.extend(_cross_axis_only_disclosed(case_dir, present))
    out.extend(_declared_spec_cited(case_dir, present))
    out.extend(_census_body_claim(case_dir, present))
    out.extend(_reason_machine_echo(case_dir, present))
    out.extend(_overview_counts(case_dir, present))
    out.extend(_state_matches_evidence(case_dir, present))
    out.extend(_state_reason_paired(case_dir, present))

    return out + _plan_axis_chapters(case_dir, sot_ids)


def _audience_bodies(case_dir: Path) -> list:
    """선언된 독자용 산출물 중 존재하는 파일의 이름과 본문을 반환한다.

    대상 파일 목록은 audience_body_files 선언에서 읽는다. 같은 상태 표기를 사용하는
    여러 산출물을 함께 대조하며, 파일별 검사 범위를 코드에 따로 고정하지 않는다.
    """
    out = []
    for n in plan_doc.audience_body_files():
        f = case_dir / n
        if f.is_file():
            out.append((n, f.read_text(encoding="utf-8", errors="replace")))
    return out


def _overview_counts(case_dir: Path, present: list) -> list:
    """한눈에 보기 표의 숫자 셀을 검색 기록의 지정 필드와 대조한다.

    열 구성과 각 숫자의 출처는 overview_table 선언에서 읽는다. 선언과 다른 열 구성,
    알 수 없는 축, 잘못된 계수 또는 검색 기록과 다른 값은 FAIL이다. 대조한 셀이 0건인
    경우도 FAIL이다.

    이전 검토 기록에서는 본문 표시 상한을 전체 조회 건수로 표시하여 열한 레이어의
    숫자가 같았고, 실제 조회 건수는 2건에서 756건까지 달랐다. 이 검사는 표시 상한과
    조회 건수를 구분하도록 각 열의 log 경로를 기준으로 비교한다.
    """
    name = "overview.count_column_matches_log"
    plan = case_dir / PLAN_NAME
    decl = plan_doc.overview_table()
    cols = [str(c) for c in (decl.get("columns") or [])]
    axis_col = str(decl.get("axis_column") or "")
    paths = {k: v for k, v in plan_doc.overview_count_paths().items() if v}
    if not cols or not axis_col or not paths:
        return [(name, "blocking", "FAIL",
                 f"축 지도 overview_table 선언이 대조를 세우지 못한다 — "
                 f"열 {len(cols)}건 · 축 칸 {axis_col!r} · 출처 있는 숫자 칸 {len(paths)}건. "
                 f"맞댈 것이 없는 상태는 통과가 아니다")]
    if not plan.is_file():
        return [(name, "blocking", "FAIL", f"{PLAN_NAME} 부재 — 표를 읽을 자리가 없다")]
    body = plan.read_text(encoding="utf-8", errors="replace").splitlines()
    found = [tb for tb in plan_doc.tables(body)
             if axis_col in (tb.get("columns") or []) and
             any(c in (tb.get("columns") or []) for c in paths)]
    if not found:
        return [(name, "blocking", "FAIL",
                 f"본문에서 한눈에 보기 표를 찾지 못했다 — 축 칸 {axis_col!r} 과 "
                 f"숫자 칸 {'·'.join(sorted(paths))} 를 함께 가진 표가 없다")]
    by_axis = {aid: a for aid, a in present}
    bad, checked = [], 0
    for tb in found:
        if [str(c) for c in tb["columns"]] != cols:
            bad.append(f"본문 {tb['line']}행: 열 구성이 선언과 다르다 — "
                       f"본문 {tb['columns']} / 선언 {cols}")
            continue
        for row in tb["rows"]:
            rm = plan_doc.row_map(tb, row)
            ids = AXIS_CELL_RE.findall(rm.get(axis_col, ""))
            aid = ids[0] if ids else ""
            entry = by_axis.get(aid)
            if entry is None:
                bad.append(f"본문 {tb['line']}행: 축 칸 {rm.get(axis_col, '')!r} 에서 "
                           f"회수 기록의 축을 찾지 못함")
                continue
            for col, path in sorted(paths.items()):
                shown = rm.get(col, "").strip()
                want = plan_doc.log_path_value(entry, path)
                checked += 1
                count = _count(want)
                if count is None:
                    bad.append(f"{aid}/{col}: 회수 기록 `{path}`의 0 이상 정수 계수가 없거나 형식이 잘못됨")
                elif shown != str(count):
                    bad.append(f"{aid}/{col}: 본문 {shown!r} ≠ 회수 기록 `{path}` {count}")
    if not checked:
        bad.append("회수 기록과 대조한 숫자 칸이 0건이다")
    return [(name, "blocking", "FAIL" if bad else "PASS",
             " | ".join(bad[:10]) + (f" (외 {len(bad)-10}건)" if len(bad) > 10 else "")
             if bad else f"한눈에 보기 표 {len(found)}개 · 숫자 칸 대조 {checked}건 전부 "
                         f"회수 기록과 일치 ({', '.join(f'{c}←{p}' for c, p in sorted(paths.items()))})")]


def _expected_state(a: dict) -> tuple:
    """축의 검색 기록에 대응하는 표시 문구·상태 키·선택 사유를 반환한다.

    표시 문구는 verdict_surfaces에서 읽는다. recovered 축에 대상 규격의 규범 본문
    근거가 없으면 no_own_body_state를 사용하며, 나머지는 기록의 verdict를 유지한다.
    """
    surf = plan_doc.verdict_surfaces()          # 표기 → 상태 키
    fwd = {v: k for k, v in surf.items()}       # 상태 키 → 표기
    key = str(a.get("verdict"))
    why = "회수 판정 그대로"
    if key == planning_common.VERDICT_RECOVERED and not planning_common.own_body_specs(a):
        key = str((planning_common.axis_title_correspondence() or {}).get("no_own_body_state") or "").strip()
        why = "회수는 됐으나 대상 표준의 규범 본문 근거 0건"
    return fwd.get(key), key, why


def _state_matches_evidence(case_dir: Path, present: list) -> list:
    """소절 머리글과 한눈에 보기 표의 상태를 _expected_state 결과와 대조한다.

    이전 검토 기록에는 대상 spec의 본문을 인용한 항목이 없는데도 두 레이어를
    "표준 근거 있음"으로 표시한 사례가 있었다. 이를 구분하기 위해 recovered 여부와
    대상 규격의 규범 본문 근거 보유 여부를 함께 확인한다.

    소절의 상태 줄과 audience_body_files에 속한 표의 상태 셀을 모두 비교한다.
    필요한 선언·표가 없거나 실제 대조한 상태가 0건이면 FAIL이다.
    """
    name = "axis.state_matches_evidence"
    plan = case_dir / PLAN_NAME
    if not plan.is_file():
        return [(name, "blocking", "FAIL", f"{PLAN_NAME} 부재 — 표기를 읽을 자리가 없다")]
    want = {}
    for aid, a in present:
        surface, key, why = _expected_state(a)
        if surface is None:
            return [(name, "blocking", "FAIL",
                     f"{aid}: 상태 `{key}` 의 독자 표기가 선언에 없다 — 대조 기준이 서지 않는다")]
        want[aid] = (surface, why)
    if not want:
        return [(name, "blocking", "FAIL", "회수 기록의 축 0건 — 대조 대상이 없는 것은 통과가 아니다")]

    body = plan.read_text(encoding="utf-8", errors="replace")
    seats, bad = 0, []
    for sec in plan_doc.axis_sections(body):
        aid = sec.get("axis_id")
        if aid not in want:
            continue
        seats += 1
        exp, why = want[aid]
        if _fold(sec["surface"]) != _fold(exp):
            bad.append(f"{aid}(절 머리 {sec['line']}행): {sec['surface']!r} — {why} 이므로 "
                       f"{exp!r} 이어야 한다")

    decl = plan_doc.overview_table()
    axis_col, state_col = str(decl.get("axis_column") or ""), str(decl.get("state_column") or "")
    if not axis_col or not state_col:
        return [(name, "blocking", "FAIL",
                 f"축 지도 overview_table 에 축 칸/상태 칸 선언이 없다 — "
                 f"{axis_col!r}/{state_col!r}")]
    tbls = [(n, tb) for n, txt in _audience_bodies(case_dir)
            for tb in plan_doc.tables(txt.splitlines())
            if axis_col in (tb.get("columns") or []) and state_col in (tb.get("columns") or [])]
    if not tbls:
        bad.append(f"상태 칸이 선 표를 찾지 못했다 — 축 칸 {axis_col!r} 과 상태 칸 "
                   f"{state_col!r} 을 함께 가진 표가 어느 산출물에도 없다")
    for docname, tb in tbls:
        for row in tb["rows"]:
            rm = plan_doc.row_map(tb, row)
            ids = AXIS_CELL_RE.findall(rm.get(axis_col, ""))
            aid = ids[0] if ids else ""
            if aid not in want:
                continue
            seats += 1
            exp, why = want[aid]
            if _fold(rm.get(state_col, "")) != _fold(exp):
                bad.append(f"{aid}({docname} {tb['line']}행 {state_col}): "
                           f"{rm.get(state_col, '')!r} — {why} 이므로 {exp!r} 이어야 한다")
    if seats == 0:
        return [(name, "blocking", "FAIL",
                 "근거 상태 표기가 선 자리를 한 곳도 찾지 못했다 — 무검증은 통과가 아니다")]
    return [(name, "blocking", "FAIL" if bad else "PASS",
             " | ".join(bad[:8]) + (f" (외 {len(bad)-8}건)" if len(bad) > 8 else "")
             if bad else f"근거 상태 표기 {seats}자리 전부 그 레이어가 실제로 댄 것과 일치 "
                         f"(규범 본문 근거 없는 레이어 "
                         f"{sum(1 for _, (_, w) in want.items() if '0건' in w)}건 포함)")]


def _state_reason_paired(case_dir: Path, present: list) -> list:
    """범위 표에서 기본 상태가 아닌 행에 사유가 있는지 검사한다.

    기본 상태와 빈 셀 표기는 scope_table 선언에서 읽는다. 기본 상태가 아닌 행의
    reason_column 값이 없거나 빈 셀 표기와 같으면 FAIL이다. 이전 검토 기록에서는
    두 레이어의 상태를 변경한 뒤 사유 셀이 빈 채로 남아 이 검사가 추가되었다.
    """
    name = "scope.state_reason_paired"
    decl = plan_doc.scope_table()
    cols = [str(c) for c in (decl.get("columns") or [])]
    axis_col = str(decl.get("axis_column") or "")
    state_col = str(decl.get("state_column") or "")
    reason_col = str(decl.get("reason_column") or "")
    free = str(decl.get("reason_optional_state") or "")
    if not (cols and axis_col and state_col and reason_col and free):
        return [(name, "blocking", "FAIL",
                 f"축 지도 scope_table 선언이 대조를 세우지 못한다 — 열 {len(cols)}건 · "
                 f"축 {axis_col!r} · 상태 {state_col!r} · 이유 {reason_col!r} · "
                 f"기본 상태 {free!r}. 맞댈 것이 없는 상태는 통과가 아니다")]
    surf = plan_doc.verdict_surfaces()
    free_surface = {k for k, v in surf.items() if v == free}
    if not free_surface:
        return [(name, "blocking", "FAIL",
                 f"기본 상태 {free!r} 의 독자 표기가 선언에 없다 — 가를 기준이 서지 않는다")]
    blank = str(decl.get("blank_cell") or "")
    if not blank:
        return [(name, "blocking", "FAIL",
                 "축 지도 scope_table 에 빈 칸 표기 선언이 없다 — 빈 칸을 알아볼 기준이 없다")]
    found = [(n, tb) for n, txt in _audience_bodies(case_dir)
             for tb in plan_doc.tables(txt.splitlines())
             if [str(c) for c in (tb.get("columns") or [])] == cols]
    if not found:
        return [(name, "blocking", "FAIL",
                 f"답할 수 있는 범위 표를 찾지 못했다 — 선언한 열 구성 {cols} 을 "
                 f"가진 표가 어느 산출물에도 없다")]
    seats, bad = 0, []
    for docname, tb in found:
        for row in tb["rows"]:
            rm = plan_doc.row_map(tb, row)
            ids = AXIS_CELL_RE.findall(rm.get(axis_col, ""))
            aid = ids[0] if ids else rm.get(axis_col, "")
            state = rm.get(state_col, "").strip()
            if any(_fold(state) == _fold(f) for f in free_surface):
                continue
            seats += 1
            if rm.get(reason_col, "").strip() in ("", blank):
                bad.append(f"{aid}({docname} {tb['line']}행): 상태 {state!r} 인데 "
                           f"{reason_col} 칸이 비어 있다")
    if seats == 0:
        return [(name, "blocking", "SKIP",
                 f"기본 상태만 있어 예외 사유 의무 대상 0건 (표 {len(found)}개)")]
    return [(name, "blocking", "FAIL" if bad else "PASS",
             " | ".join(bad[:8]) + (f" (외 {len(bad)-8}건)" if len(bad) > 8 else "")
             if bad else f"기본값이 아닌 상태 {seats}행 전부 {reason_col} 칸이 차 있다")]


def _float_or_none(v):
    if isinstance(v, bool):
        return None
    try:
        value = float(v)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _noncode_lines(lines: list[str]) -> list[str]:
    """코드 블록의 예제는 실제 설명·결손 표기로 세지 않는다."""
    return [line for line, fenced in zip(lines, plan_doc.fence_mask(lines)) if not fenced]


def _disclosure_check(name: str, case_dir: Path, present: list,
                      owed_fn, policy_fn, none_owed_msg: str, owed_label: str) -> list:
    """해당 spec의 근거 상태가 같은 축의 소절 본문에 명시되었는지 검사한다.

    owed_fn은 고지할 spec 목록을, policy_fn은 고지 문구의 marker를 제공한다.
    각 소절의 코드 블록 밖 동일한 줄에 marker와 spec 번호가 함께 있어야 한다.
    한 축이 여러 소절에 나타나면 모든 소절을 검사한다. 문서의 다른 위치에 있는
    번호나 부록의 번호는 해당 소절의 고지로 인정하지 않는다.
    """
    plan = case_dir / PLAN_NAME
    owed = {aid: owed_fn(a) for aid, a in present}
    owed = {aid: v for aid, v in owed.items() if v}
    if not plan.is_file():
        return [(name, "blocking", "SKIP" if not owed else "FAIL",
                 f"{PLAN_NAME} 부재" if not owed
                 else f"{PLAN_NAME} 부재 — 밝힐 spec {sum(len(v) for v in owed.values())}건이 있는데 본문이 없다")]
    if not owed:
        return [(name, "blocking", "PASS", none_owed_msg.format(
            n=len([1 for _, a in present if a.get("verdict") == planning_common.VERDICT_RECOVERED])))]
    marker = str(policy_fn().get("marker") or "").strip()
    if not marker:
        return [(name, "blocking", "FAIL",
                 f"축 지도에 {name} 이 읽는 marker 선언이 없다 — 대조 어휘가 없어 판정이 서지 않는다")]
    body = plan.read_text(encoding="utf-8", errors="replace")
    secs: dict = {}
    for sec in plan_doc.axis_sections(body):
        if sec.get("axis_id"):
            secs.setdefault(sec["axis_id"], []).append(sec)
    bad = []
    for aid, specs in sorted(owed.items()):
        found = secs.get(aid) or []
        if not found:
            bad.append(f"{aid}: 소절을 본문에서 찾지 못함 (밝힐 spec {', '.join(specs)})")
            continue
        # 한 축이 여러 역할 챕터에 실릴 수 있고, 실린 자리마다 헤딩과 근거 상태 줄이 같이
        # 선다. 오독은 그 자리마다 따로 생기므로 자리마다 밝혀야 한다.
        for sec in found:
            prose = _noncode_lines(sec["body"])
            miss = [sp for sp in specs
                    if not any(marker in ln and sp in ln for ln in prose)]
            if miss:
                bad.append(f"{aid}(본문 {sec['line']}행): {', '.join(miss)} — "
                           f"{owed_label}인데 소절이 {marker!r} 로 밝히지 않음")
    total = sum(len(v) for v in owed.values())
    return [(name, "blocking", "FAIL" if bad else "PASS",
             " | ".join(bad) if bad
             else f"{owed_label} 대상 spec {total}건 전부 해당 소절에서 {marker!r} 로 밝힘 "
                  f"({', '.join(f'{k}:{len(v)}' for k, v in sorted(owed.items()))})")]


def _zero_recovery_disclosed(case_dir: Path, present: list) -> list:
    """검색 근거가 0건인 대상 spec을 해당 소절에서 명시했는지 검사한다.

    recovered 축에도 여러 대상 spec이 포함될 수 있으므로, 축 전체의 회수 여부와
    각 spec의 근거 보유 여부를 구분한다. 고지 형식은 zero_recovery_policy에서 읽는다.
    """
    return _disclosure_check(
        "axis.zero_recovery_disclosed", case_dir, present,
        planning_common.zero_recovery_specs, planning_common.zero_recovery_policy,
        "recovered 축 대상 spec 전부 근거 1건 이상 ({n}축)", "근거 0건")


def _cross_axis_only_disclosed(case_dir: Path, present: list) -> list:
    """범-축 종류에서만 hit이 기록된 대상 spec의 고지 여부를 검사한다.

    planning_common.cross_axis_only_specs가 고른 spec마다 해당 소절에 정책의 고지 문구가
    있는지 대조한다. 대상 선정은 모든 hit의 collection 종류를 사용하며 disposition은
    구분하지 않는다. 이 검사는 고지의 존재를 판정하고 CR·TR 등의 원문 의미는 판정하지 않는다."""
    return _disclosure_check(
        "axis.cross_axis_only_disclosed", case_dir, present,
        planning_common.cross_axis_only_specs, planning_common.cross_axis_only_policy,
        "recovered 축 대상 적재 spec 전부 축 컬렉션 근거 보유 ({n}축)", "범-축에서만 근거")

def _fold(text: str) -> str:
    """줄바꿈·연속 공백을 한 칸으로. 같은 문장이 표 셀과 산문에서 다르게 접혀도 대조된다."""
    return " ".join(str(text).split())


def _claim_seat_columns() -> set:
    """서술 표에서 본문 인용을 대조할 열 이름의 집합을 반환한다.

    constraint_bounds와 completion_criteria의 열 중 body_citation.columns에도
    선언된 열만 선택한다. 검사 대상은 두 선언의 교집합으로 정하며,
    그 교집합에 속하지 않는 열은 포함하지 않는다.
    """
    m = planning_common.load_axis_map()
    decl = set()
    for k in ("constraint_bounds", "completion_criteria"):
        decl |= {str(c) for c in ((m.get(k) or {}).get("table") or {}).get("columns") or []}
    return decl & {str(c) for c in plan_doc.body_citation()["columns"]}


def _section_claim_ids(sec_body: list) -> list:
    """소절의 행위 항목과 서술 표의 근거 셀에서 chunkId를 수집한다."""
    cols = _claim_seat_columns()
    tail = str(plan_doc.body_citation()["tail"])
    sep = str(plan_doc.body_citation()["separator"])
    out: list = []
    for tb in plan_doc.tables(sec_body):
        hit = [c for c in (str(x) for x in (tb.get("columns") or [])) if c in cols]
        for r in (tb.get("rows") or []) if hit else []:
            rm = plan_doc.row_map(tb, r)
            for c in hit:
                out += [(x, f"표 열 {c}") for x in _cell_chunk_ids(rm.get(c), sep)]
    mask = plan_doc.fence_mask(sec_body)
    rx = plan_doc.actor_tag_re()
    for i, ln in enumerate(sec_body):
        if mask[i] or not ln.startswith("- ") or rx is None or not rx.match(ln) or tail not in ln:
            continue
        out += [(x, "행위 항목") for x in _cell_chunk_ids(ln.rsplit(tail, 1)[1], sep)]
    return out


def _cell_chunk_ids(cell, sep: str) -> list:
    """근거 셀의 인라인 코드에서 비어 있지 않은 표기를 수집하고 구분자를 제외한다."""
    s = "" if cell is None else str(cell)
    return [m.strip() for m in plan_doc.INLINE_CODE_RE.findall(s) if m.strip() and m.strip() != sep.strip()]


def _axis_chunk_specs(a: dict) -> dict:
    """축의 검색 기록에서 chunkId별 spec 집합을 반환한다.

    각 hit에 기록된 spec 값을 사용한다. chunkId의 문자열 형식으로 spec 번호를
    추정하지 않으며, 같은 chunkId에 여러 spec이 기록되면 모두 보존한다.
    """
    out: dict = {}
    for p in a.get("probes") or []:
        for h in p.get("hits") or []:
            cid, sp = str(h.get("chunkId") or "").strip(), str(h.get("spec") or "").strip()
            if cid and sp:
                out.setdefault(cid, set()).add(sp)
    return out


def _declared_spec_cited(case_dir: Path, present: list) -> list:
    """소절의 서술 인용이 대상 spec을 하나 이상 포함하는지 검사한다.

    행위 항목과 서술 표의 chunkId를 해당 축의 검색 기록에 있는 spec과 대조한다.
    서술 인용이 있는 각 소절은 대상 spec을 하나 이상 인용해야 한다.
    축에 서술 인용이 전혀 없고 verdict가 recovered이면, 해당 소절에 absence_marker가
    기록되어야 한다. 이때 소절별 인용 검사와 축별 부재 고지를 별도 판정 행으로 반환한다.
    """
    def blocked(why: str) -> list:
        # 두 행 이름을 리터럴로 적는다 — 이름을 변수로 돌리면 판정 행을 세는 도구가
        # 이 자리를 해소하지 못해, 게이트가 실제로 몇 종을 판정하는지 세는 근거가 흐려진다.
        return [("axis.declared_spec_cited", "blocking", "FAIL", why),
                ("axis.absence_stated", "blocking", "FAIL", why)]

    plan = case_dir / PLAN_NAME
    if not plan.is_file():
        return blocked(f"{PLAN_NAME} 부재 — 산출물이 없어 인용을 뜨지 못한다")
    cols = _claim_seat_columns()
    if not cols:
        return blocked("서술 표 근거 칸 선언 교집합이 0건 — 대조 자리가 없어 판정이 서지 않는다")
    marker = str((planning_common.axis_title_correspondence() or {}).get("absence_marker") or "").strip()
    if not marker:
        return blocked("축 지도에 axis_title_correspondence.absence_marker 선언이 없다")
    body = plan.read_text(encoding="utf-8", errors="replace")
    secs: dict = {}
    for sec in plan_doc.axis_sections(body):
        if sec.get("axis_id"):
            secs.setdefault(sec["axis_id"], []).append(sec)

    bad_cited, bad_absent, cited_n, empty_n, checked_n = [], [], 0, 0, 0
    for aid, a in present:
        specs = {str(x) for x in (a.get("specs") or [])}
        cmap = _axis_chunk_specs(a)
        found = secs.get(aid) or []
        seen_any = False
        for sec in found:
            ids = _section_claim_ids(sec["body"])
            if not ids:
                continue
            seen_any = True
            cited_n += 1
            own = [cid for cid, _ in ids if (cmap.get(cid) or set()) & specs]
            if not own:
                offend = sorted({cid for cid, _ in ids})[:4]
                bad_cited.append(
                    f"{aid}(본문 {sec['line']}행): 서술 인용 {len(ids)}건 전부 대상 spec "
                    f"{', '.join(sorted(specs))} 밖 — {', '.join(offend)}"
                    f"{' 외' if len(set(i for i, _ in ids)) > len(offend) else ''}")
        if seen_any:
            continue
        empty_n += 1
        if a.get("verdict") != planning_common.VERDICT_RECOVERED:
            continue
        checked_n += 1
        if not any(any(marker in ln for ln in _noncode_lines(sec["body"])) for sec in found):
            bad_absent.append(
                f"{aid}: 서술이 한 줄도 서지 않았는데 소절이 {marker!r} 로 그 사실을 적지 않음 "
                f"(verdict=recovered — 근거는 섰으나 대상 spec 밖에서 온 자리다)")
    return [
        ("axis.declared_spec_cited", "blocking", "FAIL" if bad_cited else "PASS",
         " | ".join(bad_cited) if bad_cited
         else f"서술이 선 소절 {cited_n}건 전부 대상 spec 을 1회 이상 인용"),
        ("axis.absence_stated", "blocking",
         "FAIL" if bad_absent else ("PASS" if checked_n else "SKIP"),
         " | ".join(bad_absent) if bad_absent
         else (f"서술이 서지 않은 축 {empty_n}건 중 회수 판정이 선 {checked_n}건 전부 결손을 "
               f"판정으로 적음(회수되지 않은 {empty_n - checked_n}건은 근거 부재 자체가 판정이라 "
               f"대상 밖)" if checked_n
               else f"서술이 서지 않은 축 {empty_n}건 중 회수 판정이 선 축 0건 — "
                    f"대조 대상 0건은 통과가 아니다(SKIP)")),
    ]


def _census_body_claim(case_dir: Path, present: list) -> list:
    """absent 판정의 식별 어휘 census 요약이 모두 본문에 있는지 검사한다.

    census_groups로 묶은 spec·collection별 계수와 census.claim_format 선언으로
    기대 문장을 만든다. 코드 블록 밖 본문에서 모든 기대 문장을 대조하며, 번호·컬렉션
    이름·표시 문구를 코드에 개별적으로 고정하지 않는다.
    """
    name = "census.body_claim_form"
    targets = [(aid, a) for aid, a in present
               if a.get("verdict") == planning_common.VERDICT_ABSENT and (a.get("census") or [])]
    if not targets:
        return [(name, "blocking", "SKIP",
                 f"census 를 근거로 세운 결손 판정 0건 — 대조 대상 없음 (기재 축 {len(present)}건)")]
    plan = case_dir / PLAN_NAME
    if not plan.is_file():
        return [(name, "blocking", "FAIL",
                 f"{PLAN_NAME} 부재 — 결손 판정 {len(targets)}축의 근거가 실릴 지면이 없다")]
    body = _fold("\n".join(_noncode_lines(
        plan.read_text(encoding="utf-8", errors="replace").splitlines())))
    bad, n_claim = [], 0
    for aid, a in targets:
        idents = [r for r in (a.get("census") or []) if isinstance(r, dict) and r.get("identity")]
        groups = planning_common.census_groups(idents)
        if not groups:
            bad.append(f"{aid}: 식별 어휘 census 행 없음 — 결손 주장의 근거 형식 미충족")
            continue
        fmt = planning_common.census_claim_format()
        miss = [fmt.format(**g) for g in groups if _fold(fmt.format(**g)) not in body]
        n_claim += len(groups)
        if miss:
            bad.append(f"{aid}: 본문에 없는 결손 근거 {len(miss)}/{len(groups)}건 — "
                       + " / ".join(miss[:3]) + (f" (외 {len(miss)-3}건)" if len(miss) > 3 else ""))
    return [(name, "blocking", "FAIL" if bad else "PASS",
             " | ".join(bad) if bad
             else f"결손 판정 {len(targets)}축의 (spec, 컬렉션) 근거 {n_claim}건 전부 "
                  "본문에 선언된 표기로 실림")]


def _reason_machine_echo(case_dir: Path, present: list) -> list:
    """verdict_reason의 내부 기록 문자열이 독자용 문서에 그대로 복사되었는지 검사한다.

    비어 있지 않은 사유를 01_feature_plan.md와 02_evidence_ledger.md의 본문에서
    공백을 정규화해 비교한다. 표시 문장은 구조 필드를 바탕으로 작성하도록 하고,
    내부 기록 문자열이 그대로 포함된 경우 FAIL을 반환한다.
    """
    name = "axis.reason_machine_echo"
    reasons = [(aid, str(a.get("verdict_reason") or "").strip()) for aid, a in present]
    reasons = [(aid, r) for aid, r in reasons if r]
    if not reasons:
        return [(name, "blocking", "SKIP",
                 f"기록에 판정 사유가 실린 축 0건 — 대조 대상 없음 (기재 축 {len(present)}건)")]
    docs = {n: (case_dir / n) for n in (PLAN_NAME, LEDGER_NAME)}
    live = {n: _fold(p.read_text(encoding="utf-8", errors="replace"))
            for n, p in docs.items() if p.is_file()}
    if not live:
        return [(name, "blocking", "FAIL",
                 f"{PLAN_NAME} · {LEDGER_NAME} 둘 다 부재 — 대조할 지면이 없다")]
    bad = [f"{aid}: {n} 에 기계 판정 사유가 그대로 실림" for aid, r in reasons
           for n, text in sorted(live.items()) if _fold(r) in text]
    return [(name, "blocking", "FAIL" if bad else "PASS",
             " | ".join(bad[:8]) + (f" (외 {len(bad)-8}건)" if len(bad) > 8 else "") if bad
             else f"판정 사유 {len(reasons)}건 전부 지면({', '.join(sorted(live))})에 "
                  "기계 문자열로 실리지 않음")]


def _plan_axis_chapters(case_dir: Path, sot_ids: list) -> list:
    """본문이 축별로 독립 열람 가능한지 — 축 지도의 id/표준개념/spec 중 하나로 지목되는지 (advisory)."""
    plan = case_dir / PLAN_NAME
    if not plan.is_file():
        return [("plan.axis_chapters", "advisory", "SKIP", f"{PLAN_NAME} 부재")]
    body = plan.read_text(encoding="utf-8", errors="replace").lower()
    unmentioned = []
    for ax in planning_common.axes():
        tokens = [ax["id"], str(ax.get("standard_concept") or "")] + [str(s) for s in ax.get("specs") or []]
        if not any(t and t.lower() in body for t in tokens):
            unmentioned.append(ax["id"])
    return [("plan.axis_chapters", "advisory", "FAIL" if unmentioned else "PASS",
             f"본문에서 지목되지 않은 축: {', '.join(unmentioned)}" if unmentioned
             else f"SoT 축 {len(sot_ids)}건 전부 본문에서 지목됨")]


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
    """저장소 안의 경로는 상대 경로로, 저장소 밖의 경로는 전달받은 형식으로 반환한다."""
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def adjudicated(case_rows: list) -> int:
    """이 케이스에서 실제로 판정이 난 blocking 검사 수.

    SKIP 은 판정이 아니고, 전제 확인(`artifact.*` — 산출물이 열린다는 사실)도 케이스
    내용에 대한 판정이 아니다. 이 수가 0 이면 결과는 "통과" 가 아니라 "검증하지 못함"
    이다. 임의 임계값이 아니라 개념의 경계(0)를 그대로 쓴다.
    """
    return sum(1 for check, tier, status, _ in case_rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning 레이어 커버리지 완결성 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_layer_coverage v{__version__} ===")
    print(f"축 SoT : {_rel(planning_common.AXIS_MAP_PATH)} (축 {len(planning_common.axis_ids())}건)")
    print(f"케이스 : {_rel(CASES_ROOT)}")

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
        # 케이스는 있는데 판정이 하나도 나지 않은 상태 — 대상 부재 SKIP 과 구분한다.
        # 이미 blocking FAIL 이 난 케이스는 exit 1 이라 무검증이 통과로 보일 여지가 없다.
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
