#!/usr/bin/env python3
"""feature-planning 케이스의 corpus 적재 범위와 출처 표기를 검사한다.

Spec: docs/tsg/build/standards/spec_chapter_map.yaml (spec 적재 범위)
      docs/capability/feature-planning/steps/layer_axis_map.yaml (축 목록)
Ontology: n/a (산출물 검증 도구)

absent 판정의 적재·census 근거, out_of_corpus 판정과 chunkId의 일관성,
외부 보강 항목의 출처·인용문 및 본문 표기를 검사한다. 적재 범위는 spec_registry,
축 목록은 layer_axis_map.yaml에서 읽는다.

미적재 spec 번호라도 회수 기록에 해당 번호가 있거나, 회수한 chunkId를 인용한
줄에 포함되거나, 웹 보강 기록 또는 근접한 corpus 외부 표기로 설명되면
foreign_spec_offenders의 위반 목록에서 제외한다.

대상 케이스가 0건이면 케이스 검사는 SKIP이며, 공통 선언 표기 검사는 계속 적용한다.
케이스가 있지만 실제 판정이 0건이면 FAIL이며, blocking FAIL이 하나라도 있으면
exit 1이다. LLM 호출은 없다.

사용:
    python3 check_feature_corpus_boundary.py
    python3 check_feature_corpus_boundary.py --case-dir "path/to/case"

## Changelog
- 초판: absent/out_of_corpus 혼용, out_of_corpus 축의 corpus 회수 기록, SoT 밖 축(사내 모듈)
  취급, 웹 보강 항목 형식, 본문 corpus-밖 표기, 미적재 spec 참조의 근접 표기.
- 1.1.0: foreign_spec 오탐 수정 — chunkId 앞머리(`38.213-7-001` → `38.213-7`)와 회수한
  chunk 를 인용한 줄의 상호참조를 미표기 외부 참조로 세던 결함. 판정을 회수 기록 기준으로
  옮기고(`_log_receipts`/`_line_receipted`) 판정부를 `foreign_spec_offenders` 로 분리해
  산출 도구가 같은 함수를 쓰게 했다(표기 어휘·판정이 두 벌로 갈리지 않게).
- 1.2.0: 판정 0건 케이스를 통과로 세지 않게 `case.nothing_adjudicated` 신설 — 로그 내용이 없어 blocking 검사가 전부 SKIP 이고 산출물 존재 확인만 PASS 로 남던 상태가 exit 0
  이었다. 대상 부재(케이스 0건)는 SKIP 으로 명시해 무검증과 통과를 갈랐다.
- 1.3.0: 회수 기록 스키마 3 수용 — 기록에 제약값 되짚기(`bounds_probes`)가 들어왔다.
  수용 판본을 올리지 않으면 게이트가 최신 기록을 스키마 불일치로 거부해, 실제 결함이
  아닌 자리에서 케이스 전체가 FAIL로 판정된다.
- 1.4.0: `census.partitions_exhausted` 신설(1행) — census 분모가 그 spec 이 적재된 전
  컬렉션을 덮는지 corpus를 직접 조회해 판정한다. 기존 `boundary.absent_requires_in_corpus`
  는 "total>0 행이 하나라도 있는가" 만 보므로 TS 파티션만 세고 CR 파티션을 빠뜨린 결손
  주장이 통과했다. 축 지도 선언을 읽지 않는 것이 이 행의 요점이다 — 선언을 읽으면 선언이
  빠뜨린 파티션을 검사도 함께 빠뜨린다. 축 spec 해석 중복(`_axis_specs`)도 함께 제거했다.
- 1.5.0: `boundary.declared_marker_recognized` 신설(케이스 무관 1행) + 인식 어휘에 "수집
  목록에 없음 / 수집 범위 안에서 확인할 수 없음" 계열 추가. corpus-밖 표기가 선언과 게이트
  두 자리에 따로 적히는데 대조하는 자리가 없어, 선언 표기를 변경한 뒤 표기가 멀쩡히
  달린 줄 5건이 미표기로 잡혔다. 인식 어휘를 선언에서 읽어 오지 않고(읽어 오면 무엇을 적어도
  통과한다) 덮이는지만 대조한다.
"""
from __future__ import annotations

__version__ = "1.5.0"

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

import planning_common  # noqa: E402  (sys.path 에 answer_pipeline 을 얹는 부수효과 포함)
import spec_registry  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
LOG_NAME = "retrieval_log.json"
BODY_NAMES = ("01_feature_plan.md", "02_evidence_ledger.md", "00_feature_scope.md")
SUPPORTED_LOG_SCHEMAS = (3, 4)  # 이 게이트가 실제로 돌려 본 회수 로그 스키마
# 지원 스키마 목록은 생성기의 `synthesize.LOG_SCHEMA_VERSION`과 독립적으로 유지한다.
# 새 스키마의 필드와 검사 조건을 대조한 뒤 지원 목록에 추가한다.
# 스키마 4는 3에 회수 채널(`definition_sites`)을 추가하며, 이 게이트가 읽는 필드는 같다.

# blocking FAIL 시 요약 줄에 찍는 토큰. rule_registry.yaml 항목의 `blocking_token` 이
# 가리키는 실제 문자열이며, 강제 수단은 audit_answer.py 토큰 표가 아니라 exit code 다.
BLOCKING_TOKEN = "FEATURE-CORPUS-BOUNDARY"
PROXIMITY_LINES = 2  # 마커 인정 범위 (해당 줄 ± N줄)

# corpus 밖임을 본문에 표기하는 도식적 어휘. audit_answer.py `_OUT_OF_CORPUS_RE` 선례와
# 같은 계열이며 도메인(기능/spec) 어휘는 포함하지 않는다.
NON_CORPUS_RE = re.compile(
    r"보유\s*범위\s*밖|적재\s*(?:범위)?\s*밖|corpus\s*(?:외|밖)"
    r"|수집\s*(?:범위|체계|목록)?\s*(?:밖|에\s*없|안에서\s*확인할\s*수\s*없)"
    r"|out[\s-]*of[\s-]*corpus|미적재|비수집|외부\s*참조|외부\s*출처|웹\s*(?:보강|검색|출처)"
    r"|공개\s*공간본|사내\s*(?:자산|모듈|구현)|non-?collected|not\s+loaded",
    re.IGNORECASE,
)

OUT_OF_CORPUS_KEY = planning_common.VERDICT_OUT_OF_CORPUS

DISPOSITION_USED = "used"
VERDICT_INCONCLUSIVE = planning_common.VERDICT_INCONCLUSIVE

# 산출물이 열린다는 사실만 말하는 전제 확인 검사의 이름 접두(`artifact.*`). 케이스 내용에
# 대한 판정이 아니므로 "이 케이스를 검증했다" 의 근거로 세지 않는다.
PRECONDITION_FAMILY = "artifact"


# ---------------------------------------------------------------------------
# 로딩 유틸
# ---------------------------------------------------------------------------

def declared_marker_row() -> tuple:
    """축 지도에 선언된 corpus 외부 표기를 NON_CORPUS_RE가 인식하는지 검사한다.

    audience_vocabulary에서 out_of_corpus 표기를 수집해 독립된 정규식과 대조한다.
    설정을 읽지 못하거나 대상 표기가 없거나 인식되지 않는 표기가 있으면 blocking FAIL을 반환한다.
    """
    try:
        decl = yaml.safe_load(planning_common.AXIS_MAP_PATH.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        return ("boundary.declared_marker_recognized", "blocking", "FAIL",
                f"축 지도를 읽지 못함: {e}")
    vocab = decl.get("audience_vocabulary") or {}
    found, unseen = [], []

    def walk(node, path):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == OUT_OF_CORPUS_KEY and isinstance(v, str) and v.strip():
                    found.append((f"{path}.{k}".lstrip("."), v.strip()))
                else:
                    walk(v, f"{path}.{k}".lstrip("."))
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")

    walk(vocab, "audience_vocabulary")
    if not found:
        return ("boundary.declared_marker_recognized", "blocking", "FAIL",
                f"선언에 corpus-밖 표기(`{OUT_OF_CORPUS_KEY}`)가 한 건도 없다 — "
                f"대조할 대상이 없는 것이지 통과가 아니다.")
    for where, surface in found:
        if not NON_CORPUS_RE.search(surface):
            unseen.append(f"{where}: {surface!r}")
    return ("boundary.declared_marker_recognized", "blocking",
            "FAIL" if unseen else "PASS",
            ("게이트 인식 어휘가 못 알아보는 선언 표기 " f"{len(unseen)}건 — " + " | ".join(unseen))
            if unseen else f"선언 corpus-밖 표기 {len(found)}건 전량을 인식 어휘가 덮음")


def _load_log(case_dir: Path):
    log_path = case_dir / LOG_NAME
    if not log_path.is_file():
        return None, f"{LOG_NAME} 부재 — corpus 경계를 판정할 증거가 없다."
    try:
        log = json.loads(log_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        return None, f"{LOG_NAME} 파싱 실패: {e}"
    if not isinstance(log, dict):
        return None, f"{LOG_NAME} 최상위 값은 JSON 객체여야 함"
    if log.get("schema_version") not in SUPPORTED_LOG_SCHEMAS:
        return None, f"schema_version={log.get('schema_version')!r} (지원 = {SUPPORTED_LOG_SCHEMAS})"
    return log, ""


def _body_lines(case_dir: Path) -> list:
    """(파일명, 줄번호, 줄) 목록 — 본문 전체를 한 줄 단위로 편다."""
    rows = []
    for name in BODY_NAMES:
        p = case_dir / name
        if not p.is_file():
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines()):
            rows.append((name, i, line))
    return rows


def _marked_near(rows: list, idx: int) -> bool:
    """rows[idx] 기준 ±PROXIMITY_LINES 줄 안에 corpus-밖 마커가 있는지 (같은 파일 안에서만)."""
    fname = rows[idx][0]
    lo, hi = max(0, idx - PROXIMITY_LINES), min(len(rows), idx + PROXIMITY_LINES + 1)
    for j in range(lo, hi):
        if rows[j][0] != fname:
            continue
        if NON_CORPUS_RE.search(rows[j][2]):
            return True
    return False


_GENERIC_SPEC_RE = re.compile(r"(?<![\w.])(\d{2}\.\d{3}(?:-\d+)?)(?![\w.])")
_CHUNKID_ROOT_RE = re.compile(r"^(\d{2}\.\d{3})(?:-(\d+))?(?=-|$)")
_TOKEN_SPLIT_RE = re.compile(r"[\s|`,;()\[\]]+")


def _log_receipts(log: dict) -> tuple:
    """회수 기록에서 chunkId 집합과 spec 토큰 집합을 모아 반환한다.

    axes의 probe·census, cross_layer_joins의 pair, study의 TR 기록을 읽는다.
    chunkId 접두에서 추출한 spec 번호도 포함한다."""
    ids, specs = set(), set()

    def _take_chunk(cid):
        cid = str(cid or "").strip()
        if not cid:
            return
        ids.add(cid)
        m = _CHUNKID_ROOT_RE.match(cid)
        if m:
            specs.add(m.group(1))
            if m.group(2):
                specs.add(f"{m.group(1)}-{m.group(2)}")

    def _take_spec(s):
        s = str(s or "").strip()
        if s:
            specs.add(s)

    for a in log.get("axes") or []:
        for p in a.get("probes") or []:
            for h in p.get("hits") or []:
                _take_chunk(h.get("chunkId"))
                _take_spec(h.get("spec"))
        for c in a.get("census") or []:
            if isinstance(c, dict):
                _take_spec(c.get("spec"))
    for j in log.get("cross_layer_joins") or []:
        for p in j.get("pairs") or []:
            _take_chunk(p.get("chunkId"))
    for t in (log.get("study") or {}).get("trs") or []:
        _take_chunk(t.get("chunkId"))
        _take_spec(t.get("tr"))
    return ids, specs


def _line_receipted(line: str, chunk_ids: set) -> bool:
    """줄을 구분자로 나눈 토큰 중 회수 기록의 chunkId와 정확히 일치하는 값이 있는지 반환한다."""
    return any(tok in chunk_ids for tok in _TOKEN_SPLIT_RE.split(line) if tok)


def foreign_spec_offenders(log: dict, rows: list) -> dict:
    """적재·회수·웹 기록과 근접 외부 표기로 설명되지 않은 spec 번호별 본문 위치를 반환한다."""
    spec_re = spec_registry.spec_reference_regex()
    chunk_ids, receipt_specs = _log_receipts(log or {})
    web_blob = json.dumps((log or {}).get("web_reinforcement") or [], ensure_ascii=False)
    web_specs = {match.group(1) for match in _GENERIC_SPEC_RE.finditer(web_blob)}
    offend = {}
    for j, (fname, lineno, line) in enumerate(rows):
        for m in _GENERIC_SPEC_RE.finditer(line):
            spec = m.group(1)
            if spec_re.fullmatch(spec) and spec_registry.is_in_corpus(spec):
                continue
            if spec in receipt_specs:
                continue
            if spec in web_specs:
                continue
            if _line_receipted(line, chunk_ids):
                continue
            if _marked_near(rows, j):
                continue
            offend.setdefault(spec, []).append(f"{fname}:{lineno + 1}")
    return offend


def _used_chunk_ids(axis_entry: dict) -> list:
    out = []
    for p in axis_entry.get("probes") or []:
        for h in p.get("hits") or []:
            if str(h.get("disposition", "")).lower() == DISPOSITION_USED:
                cid = str(h.get("chunkId") or "").strip()
                if cid:
                    out.append(cid)
    return out


def _int(value, default: int = -1) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# 검사
# ---------------------------------------------------------------------------

def _axis_specs(axis_entry: dict, sot_ids: set) -> list:
    """축 레코드 → 대상 spec 목록. SoT(축 지도)가 먼저고, SoT 밖 축이면 기록의 선언을 쓴다."""
    aid = axis_entry.get("axis_id")
    specs = [str(s) for s in (planning_common.axis(aid) or {}).get("specs", [])] if aid in sot_ids else []
    return specs or [str(s) for s in (axis_entry.get("specs") or [])]


def _census_partition_row(axes: list, sot_ids: set) -> tuple:
    """대상 spec이 실제 적재된 모든 컬렉션을 census 기록이 포함하는지 검사한다.

    대상 spec은 _axis_specs에서 선택한다. 실제 적재 컬렉션은 spec_partitions로 직접
    조회하며 축 지도의 collection_kinds 선언에 의존하지 않는다. 적재된 (collection, spec)
    쌍이 census에 없거나 직접 조회가 실패하면 blocking FAIL을 반환한다.
    """
    name = "census.partitions_exhausted"
    if not axes:
        return (name, "blocking", "SKIP", "기록에 축 0건")
    missing, checked = [], 0
    for a in axes:
        aid = a.get("axis_id")
        census = [r for r in (a.get("census") or []) if isinstance(r, dict)]
        counted = {(str(r.get("collection")), str(r.get("spec"))) for r in census}
        for spec in _axis_specs(a, sot_ids):
            try:
                parts = planning_common.spec_partitions(spec)
            except Exception as e:  # noqa: BLE001 — corpus 를 못 물으면 판정 불가다
                return (name, "blocking", "FAIL",
                        f"corpus 조회 실패({type(e).__name__}) — 분모 판정 불가(무검증, 통과 아님)")
            checked += 1
            gap = [f"{col}({total}건)" for col, _kind, total in parts
                   if (col, spec) not in counted]
            if gap:
                missing.append(f"{aid}/{spec}: 분모에 없는 적재 파티션 {', '.join(gap)}")
    if not checked:
        return (name, "blocking", "SKIP", "대상 spec 0건")
    if missing:
        return (name, "blocking", "FAIL",
                " | ".join(missing) + " — 세지 않은 파티션 위에 선 모집단·결손 주장")
    return (name, "blocking", "PASS",
            f"축×spec {checked}건 전부 corpus 적재 파티션 전량을 census 분모에 보유")


def check_case(case_dir: Path) -> list:
    out: list = []
    log, err = _load_log(case_dir)
    if log is None:
        return [("artifact.retrieval_log", "blocking", "FAIL", err)]
    out.append(("artifact.retrieval_log", "blocking", "PASS",
                f"{LOG_NAME} schema_version={log.get('schema_version')}"))

    sot_ids = set(planning_common.axis_ids())
    axes = [a for a in (log.get("axes") or []) if isinstance(a, dict)]
    try:
        rows = _body_lines(case_dir)
    except (OSError, UnicodeDecodeError) as exc:
        return out + [("artifact.body_readable", "blocking", "FAIL",
                       f"본문을 읽지 못함: {exc}")]

    # (a) absent 는 corpus 안 + 전수 완주에서만 — 미적재를 부재로 위조하는 혼용 차단
    absent = [a for a in axes if a.get("verdict") == planning_common.VERDICT_ABSENT]
    if not absent:
        out.append(("boundary.absent_requires_in_corpus", "blocking", "SKIP", "absent 축 0건"))
    else:
        bad = []
        for a in absent:
            aid = a.get("axis_id")
            specs = _axis_specs(a, sot_ids)
            in_corpus = [s for s in specs if spec_registry.is_in_corpus(s)]
            census = [r for r in (a.get("census") or []) if isinstance(r, dict)]
            if specs and not in_corpus:
                bad.append(f"{aid}: 대상 spec {planning_common.names(specs)} 이 전부 corpus 밖인데 absent — "
                           "out_of_corpus 여야 함")
            elif not census or all(_int(r.get("total")) <= 0 for r in census):
                bad.append(f"{aid}: absent 인데 전수 census total>0 행이 없음 — 미적재와 부재를 혼용")
        out.append(("boundary.absent_requires_in_corpus", "blocking", "FAIL" if bad else "PASS",
                    " | ".join(bad) if bad
                    else f"absent {len(absent)}축 전부 corpus 안 spec + 전수 census 보유"))

    # (a') 결손·모집단 주장의 분모 — census 가 그 spec 이 적재된 전 파티션을 덮는가
    #      판정 수량은 산출물이 아니라 corpus 다. 축 지도의 `collection_kinds` 선언을 읽어
    #      대조하면 "생성기가 자기 선언을 옮겼는가" 만 묻게 되고(자기참조), 선언이 빠뜨린
    #      파티션은 검사도 함께 빠뜨린다. 그래서 라이브 컬렉션에 그 spec 을 직접 걸어 센다.
    out.append(_census_partition_row(axes, sot_ids))

    # (b) out_of_corpus 선언의 근거와 corpus chunkId 부재
    ooc = [a for a in axes if a.get("verdict") == planning_common.VERDICT_OUT_OF_CORPUS]
    if not ooc:
        out.append(("boundary.out_of_corpus_justified", "blocking", "SKIP", "out_of_corpus 축 0건"))
        out.append(("boundary.out_of_corpus_no_receipt", "blocking", "SKIP", "out_of_corpus 축 0건"))
    else:
        unjust, receipted = [], []
        for a in ooc:
            aid = a.get("axis_id")
            specs = _axis_specs(a, sot_ids)
            loaded = [s for s in specs if spec_registry.is_in_corpus(s)]
            census = [r for r in (a.get("census") or []) if isinstance(r, dict)]
            census_zero = bool(census) and all(_int(r.get("total")) <= 0 for r in census)
            if loaded and not census_zero:
                unjust.append(f"{aid}: corpus 적재 spec {loaded} 을 out_of_corpus 로 표기"
                              f" (전수 total=0 조회 기록도 없음)")
            cids = _used_chunk_ids(a)
            if cids:
                receipted.append(f"{aid}: out_of_corpus 인데 used chunkId {len(cids)}건 "
                                 f"({', '.join(cids[:3])}{'…' if len(cids) > 3 else ''})")
        out.append(("boundary.out_of_corpus_justified", "blocking", "FAIL" if unjust else "PASS",
                    " | ".join(unjust) if unjust
                    else f"out_of_corpus {len(ooc)}축 전부 미적재 spec 또는 전수 total=0 근거"))
        out.append(("boundary.out_of_corpus_no_receipt", "blocking", "FAIL" if receipted else "PASS",
                    " | ".join(receipted) if receipted
                    else f"out_of_corpus {len(ooc)}축에 corpus 조회 기록 0건 (라벨-근거 일치)"))

    # (c) SoT 밖 축의 판정, chunkId 부재 및 본문 표기를 검사한다.
    extra = [a for a in axes if a.get("axis_id") not in sot_ids]
    if not extra:
        out.append(("boundary.foreign_axis_declared", "blocking", "SKIP", "SoT 밖 축 0건"))
    else:
        bad = []
        for a in extra:
            aid = a.get("axis_id")
            if a.get("verdict") not in (planning_common.VERDICT_OUT_OF_CORPUS, VERDICT_INCONCLUSIVE):
                bad.append(f"{aid}: 축 지도에 없는 축인데 verdict={a.get('verdict')!r} "
                           f"— corpus 축처럼 판정됨")
            if _used_chunk_ids(a):
                bad.append(f"{aid}: 축 지도 밖 축에 corpus used chunkId 부착")
            hit_rows = [i for i, (_, _, line) in enumerate(rows) if aid and str(aid) in line]
            if hit_rows and not any(_marked_near(rows, i) for i in hit_rows):
                bad.append(f"{aid}: 본문 언급에 corpus 근거 아님 표기 없음")
        out.append(("boundary.foreign_axis_declared", "blocking", "FAIL" if bad else "PASS",
                    " | ".join(bad) if bad
                    else f"SoT 밖 축 {len(extra)}건 전부 out_of_corpus/inconclusive + 조회 기록 0 + 본문 표기"))

    # (d) 웹 보강 항목 형식
    web = [w for w in (log.get("web_reinforcement") or []) if isinstance(w, dict)]
    if not web:
        out.append(("boundary.web_reinforcement_form", "blocking", "SKIP",
                    "web_reinforcement 0건 — 외부 보강 주장 없음"))
        out.append(("boundary.web_marked_in_body", "blocking", "SKIP", "web_reinforcement 0건"))
    else:
        bad = []
        for i, w in enumerate(web):
            miss = [k for k in ("gap", "url", "verbatim", "retrieved_by") if not str(w.get(k) or "").strip()]
            if miss:
                bad.append(f"web[{i}]: 필드 공란 {'/'.join(miss)}")
            url = str(w.get("url") or "")
            if url and not url.lower().startswith(("http://", "https://")):
                bad.append(f"web[{i}]: url 형식 아님 ({url[:40]})")
        out.append(("boundary.web_reinforcement_form", "blocking", "FAIL" if bad else "PASS",
                    " | ".join(bad) if bad
                    else f"web_reinforcement {len(web)}건 전부 gap+url+verbatim+retrieved_by 보유"))

        unmarked = []
        for i, w in enumerate(web):
            needles = [str(w.get("url") or ""), str(w.get("gap") or "")]
            idxs = [j for j, (_, _, line) in enumerate(rows)
                    for n in needles if n and n in line]
            if not idxs:
                unmarked.append(f"web[{i}]: 본문에서 해당 보강(url/gap)을 찾지 못함 — 어디에 쓰였는지 불명")
            elif not any(_marked_near(rows, j) for j in idxs):
                unmarked.append(f"web[{i}]: 본문 인용 자리에 corpus 근거 아님 표기 없음")
        out.append(("boundary.web_marked_in_body", "blocking", "FAIL" if unmarked else "PASS",
                    " | ".join(unmarked) if unmarked
                    else f"web_reinforcement {len(web)}건 전부 본문에 외부 출처로 표기됨"))

    # (e) 본문의 미적재 spec 참조는 근접 표기 또는 웹 보강으로 덮여야 한다
    if not rows:
        out.append(("boundary.foreign_spec_marked", "blocking", "SKIP", "본문 파일 0건"))
    else:
        offend = foreign_spec_offenders(log, rows)
        if offend:
            detail = " | ".join(f"{s} @ {', '.join(v[:3])}{'…' if len(v) > 3 else ''}"
                                for s, v in sorted(offend.items()))
            out.append(("boundary.foreign_spec_marked", "blocking", "FAIL",
                        f"corpus 미적재 spec 참조에 근거 출처 표기 없음: {detail}"))
        else:
            out.append(("boundary.foreign_spec_marked", "blocking", "PASS",
                        f"본문 {len(rows)}줄의 spec 참조 전부 corpus 적재분·조회 기록에 포함된 자료 "
                        f"또는 외부 출처 표기 보유"))

    return out


# ---------------------------------------------------------------------------
# 러너
# ---------------------------------------------------------------------------

# 공통 순회 함수는 계약 파일이 있는 디렉터리를 케이스로 반환한다.
# 버전 묶음 디렉터리는 하위로 순회하고, 케이스가 없는 말단 디렉터리도 검사 대상으로 반환해
# 손상되었거나 비어 있는 케이스가 검사에서 누락되지 않게 한다.
_walk_cases = planning_common.walk_case_dirs

def iter_cases(case_dir):
    if case_dir:
        p = Path(case_dir)
        if not p.is_absolute():
            p = (CASES_ROOT / case_dir) if not p.exists() else p.resolve()
        return [p]
    if not CASES_ROOT.is_dir():
        return []
    return _walk_cases(CASES_ROOT)


def _rel(p: Path) -> str:
    """저장소 내부 경로는 상대 경로로, 외부 경로는 전달받은 표기로 반환한다."""
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def adjudicated(case_rows: list) -> int:
    """artifact.*를 제외하고 PASS 또는 FAIL이 나온 blocking 검사 수를 반환한다.

    SKIP과 산출물 존재·읽기 가능 여부는 내용 판정 수에 포함하지 않는다.
    호출자는 이 수가 0이고 다른 blocking FAIL도 없으면 case.nothing_adjudicated로 거절한다.
    """
    return sum(1 for check, tier, status, _ in case_rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning corpus 안/밖 경계 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_corpus_boundary v{__version__} ===")
    print(f"corpus SoT : {_rel(spec_registry.SPEC_CHAPTER_MAP_PATH)} "
          f"(적재 spec {sum(1 for e in spec_registry.specs().values() if e.get('in_corpus'))}건)")
    print(f"축 SoT     : {_rel(planning_common.AXIS_MAP_PATH)} (축 {len(planning_common.axis_ids())}건)")
    print(f"케이스     : {_rel(CASES_ROOT)}")

    # 케이스와 무관한 대조 1행 — 선언 표기를 게이트 인식 어휘가 덮는가.
    tally_pre = []
    dm = declared_marker_row()
    print(f"[{dm[2]}] {dm[1]:<8s} (선언)/{dm[0]} — {dm[3]}")
    tally_pre.append((dm[1], dm[2]))

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking  (전체) — 검사 대상 없음(SKIP): "
              f"{_rel(CASES_ROOT)} 가 없거나 케이스 디렉토리 0건. "
              f"케이스 내용은 검증하지 않았다(케이스 무결성 근거 아님).")
        print(f"\n[요약] 케이스 0건 / 케이스 검사 0건 — 검사 대상 없음(SKIP), "
              f"선언 표기 검사 {dm[2]}, exit {1 if dm[2] == 'FAIL' else 0}")
        return 1 if dm[2] == "FAIL" else 0

    tally: list = list(tally_pre)
    for cd in cases:
        if not cd.is_dir():
            print(f"[FAIL] blocking  {cd.name}/artifact.case_dir — 디렉토리 부재: {cd}")
            tally.append(("blocking", "FAIL"))
            continue
        label = planning_common.case_label(cd)
        print(f"\n--- case: {label} ---")
        case_rows = check_case(cd)
        case_rows.insert(0, planning_common.name_resolution_row(cd))
        for check, tier, status, detail in case_rows:
            print(f"[{status}] {tier:<8s} {label}/{check} — {detail}")
            tally.append((tier, status))
        # 케이스는 있는데 판정이 하나도 나지 않은 상태 — 대상 부재 SKIP 과 구분한다.
        # 이미 blocking FAIL 이 난 케이스는 exit 1 이라 무검증이 통과로 보일 여지가 없다.
        has_fail = any(t == "blocking" and s == "FAIL" for _, t, s, _ in case_rows)
        if not has_fail and not adjudicated(case_rows):
            n_blocking = sum(1 for _, t, _, _ in case_rows if t == "blocking")
            print(f"[FAIL] blocking  {label}/case.nothing_adjudicated — "
                  f"blocking 검사 {n_blocking}건이 전부 SKIP 이거나 산출물 존재 확인뿐 — "
                  f"이 케이스는 아무것도 검증되지 않았다. 무검증은 통과가 아니다.")
            tally.append(("blocking", "FAIL"))

    blocking_fail = sum(1 for t, s in tally if t == "blocking" and s == "FAIL")
    adv_fail = sum(1 for t, s in tally if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 케이스 {len(cases)}건 / 검사 {len(tally)}건 — "
          f"PASS {sum(1 for _, s in tally if s == 'PASS')}, "
          f"FAIL {blocking_fail + adv_fail} (blocking {blocking_fail} / advisory {adv_fail}), "
          f"SKIP {sum(1 for _, s in tally if s == 'SKIP')}")
    if blocking_fail:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {blocking_fail}건, exit 1")
    return 1 if blocking_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
