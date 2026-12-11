#!/usr/bin/env python3
"""check_feature_wi_binding.py — WI 코드와 release 범위의 기록을 검사한다.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml (`wi_matching`)
Ontology: (:Tdoc)-[:RELATED_TO]->(:WorkItem)

회수 기록에 선언된 WI 코드, WG별 Tdoc·CR 건수, 범위 문서의 코드·release 표기를
대조한다. WI 대응을 확정하지 못한 경우에는 선언된 미확정 문구와 빈 코드 목록을
확인한다. 미검증 시드를 사용한 경우 선언에 따라 독립 실측과 범위 문서의 인용 자격 표기를 검사한다.
WI 코드·접미사·WG·공시 문구는 `wi_matching`과 `collection_contracts`에서 읽는다.

사용:
    python3 check_feature_wi_binding.py                 # cases/ 전체 순회
    python3 check_feature_wi_binding.py --case-dir "path/to/case"

blocking FAIL이 있으면 exit 1, 나머지는 exit 0이다. 케이스 0건은 SKIP으로 보고하고,
케이스의 내용 판정이 모두 생략되면 `case.nothing_adjudicated`로 FAIL을 보고한다.
LLM·Neo4j 호출: 0건. `retrieval_log.json`에 기록된 실측치를 검사한다.

## Changelog
- 초판: WI 대응 선언 형식, 코드-실측 건수 대응, WI 대응 미확정 고지, release scope 일치,
  카탈로그 시드 validated, 접미사 축 커버리지(advisory).
- `wi.catalog_seed_validated` 를 '미검증 시드 보유' 가 아니라 '미검증 시드의 근거 승격'
  검사로 교정. 이전 규칙은 `validated=false` 기록을 FAIL 로 두면서 시드 블록을
  통째로 지우면 SKIP으로 보고했다. 시드 삭제·WID 누락은
  SoT 카탈로그와 대조해 별도로 잡는다.
- `wi.release_consistency` 를 산문에서만 세도록 교정. chunkId 는 `38.300-Rel-19-...` 처럼
  판본 태그를 이름에 달고 있어서, 근거를 인용할수록 FAIL 이 커지는 역인센티브가
  있었다. 식별자 자리를 지운 뒤 남은 산문의 release 토큰만 검사한다 — 근거 없는
  release scope 확장이라는 원래 표적은 그대로다.
- 1.3.0: 판정 0건 케이스를 통과로 세지 않게 `case.nothing_adjudicated` 신설, 대상 부재
  (케이스 0건)는 SKIP 으로 명시 — 무검증과 통과가 같은 exit 0 을 쓰던 결함.
- 1.4.0: release 선언을 단일 문자열이 아니라 집합으로 읽는다. release 를 걸쳐 이어지는
  feature 는 확장 release 가 `wi.release_scope`/`wi.release_consistency` 검사 밖에 남아
  있었다. release별 대응 근거를 게이트가 인용 문자열에서 다시 세는 blocking
  `wi.release_bindings_grounded` 를 짝으로 신설.
- 1.5.0: 공시 문구를 `wi_matching.disclosure.unbound` 와 절차 서술의 따옴표 토큰
  합집합으로 읽는다. 산출물이 싣는 문장과 게이트가 대조하는 문구가 각자 리터럴이면 한쪽만
  다듬는 순간 조용히 어긋나므로, 렌더러가 읽는 자리를 검사도 함께 읽는다.
- 1.5.0: `wi.release_consistency` 를 토큰 존재 세기에서 줄 단위 근거 대조로 교정. 실측
  분포표에 소수 release 가 잡혔다는 사실을 적을수록, 근거를 단 과거 release 전제를
  적을수록 FAIL 이 커지는 역인센티브가 남아 있었다. 표적은 존재가 아니라 근거 없는
  확장이므로, 같은 줄에 근거 인용이 붙었거나 숫자 칸을 가진 표 행이면 통과시킨다.
- 1.6.0: 회수 기록 스키마 3 수용 — 기록에 제약값 되짚기(`bounds_probes`)가 들어왔다.
  수용 판본을 올리지 않으면 게이트가 최신 기록을 스키마 불일치로 되밀어, 실제 결함이
  아닌 자리에서 케이스 전체가 FAIL로 보고된다.
- 1.7.0: 뽑아 온 식별자 되돌리기 대조 신설(`cr.harvested_value_repaired`) — 실수 꼴로
  적재된 CR 번호가 그대로 본문 문서에 실려 조회 불가가 되는 자리를 단계 기록에서 본다.
"""
from __future__ import annotations

__version__ = "1.7.0"

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
import plan_doc  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
LOG_NAME = "retrieval_log.json"
SCOPE_NAME = "00_feature_scope.md"
PLAN_NAME = "01_feature_plan.md"
SUPPORTED_LOG_SCHEMAS = (3, 4)  # 이 게이트가 실제로 돌려 본 회수 로그 스키마
# 생성기 상수(`synthesize.LOG_SCHEMA_VERSION`)를 읽어 오지 않는다 — 읽어 오면 스키마가 오를
# 때마다 검사가 저절로 통과해서 지원 스키마를 별도로 확인할 수 없다. 새 스키마는 해당 스키마로
# 이 게이트로 검증한 뒤에 손으로 더한다. 4 는 3 에 회수 채널(`definition_sites`)이 더해진 것이라
# 이 게이트가 읽는 필드는 그대로다.

# blocking FAIL 시 요약 줄에 찍는 토큰. rule_registry.yaml 항목의 `blocking_token` 이
# 가리키는 실제 문자열이며, 강제 수단은 audit_answer.py 토큰 표가 아니라 exit code 다.
BLOCKING_TOKEN = "FEATURE-WI-BINDING"

# 산출물이 열린다는 사실만 말하는 전제 확인 검사의 이름 접두(`artifact.*`). 케이스 내용에
# 대한 판정이 아니므로 "이 케이스를 검증했다" 의 근거로 세지 않는다.
PRECONDITION_FAMILY = "artifact"

# WI 미확정 공시 마커의 최종 fallback — SoT `discovery_procedure` 가 따옴표로 지목한 문구를
# 쓰지 못할 때만 사용한다(도식적 표현, 도메인 어휘 아님).
FALLBACK_UNBOUND_RE = re.compile(r"미\s*결박|결박\s*(?:실패|불가)|unbound|not\s+bound", re.IGNORECASE)
RELEASE_TOKEN_RE = re.compile(r"Rel-\s*\d+", re.IGNORECASE)
# chunkId 는 `38.300-Rel-19-9.2.3.5.1-001` 처럼 release 태그를 식별자 안에 포함한다. 그 태그는
# 우리가 회수한 chunk 가 어느 판본에서 왔는지를 적은 **식별자의 일부**지 본문의 release 주장이
# 아니다. 식별자 자리를 먼저 지운 뒤 남은 산문에서만 release 토큰을 센다.
CHUNKID_RELEASE_RE = re.compile(r"\d{2}\.\d{3}-Rel-\s*\d+-[^\s|`,;()\[\]]+", re.IGNORECASE)


# ---------------------------------------------------------------------------
# SoT 파생값
# ---------------------------------------------------------------------------

def unbound_markers() -> list:
    """WI 연결 미확정 안내 문구를 설정에서 읽는다.

    discovery_procedure의 따옴표 안 문구와 렌더러가 사용하는 disclosure.unbound를
    중복 없이 합친다. 두 설정 중 하나를 수정해도 해당 문구를 대조할 수 있다.
    """
    out = []
    for step in (planning_common.wi_matching().get("discovery_procedure") or []):
        out += [q.strip() for q in re.findall(r"'([^']{2,40})'", str(step))]
    declared = str((planning_common.wi_matching().get("disclosure") or {}).get("unbound") or "").strip()
    if declared:
        out.append(declared)
    return list(dict.fromkeys(q for q in out if q))


def seed_policy() -> dict:
    """wi_matching.catalog_seed의 검증 상태·안내 문구·위반 조건을 반환한다."""
    p = planning_common.wi_matching().get("catalog_seed")
    return p if isinstance(p, dict) else {}


def seed_disclosure_markers() -> list:
    """검증 전 시드를 후보로 표시할 때 사용할 안내 문구를 설정에서 읽는다."""
    return [str(m).strip() for m in (seed_policy().get("unvalidated_disclosure_markers") or [])
            if str(m).strip()]


def catalog_seed_wids(feature_keyword: str) -> list:
    """SoT 카탈로그가 이 feature 에 달아 둔 시드 WID.

    게이트는 생성 코드 모듈(feature_resolve)을 import 하지 않는다 — 생성 코드의 결함을 잡는 것이
    목적이므로 생성 코드의 매칭 코드를 빌려 오면 검사도 생성 코드와 같은 매칭 오류를 낼 수 있다. 매칭 규칙은
    카탈로그 스키마(`spec_body_terms` / `name`)에서 다시 읽는다.
    """
    kw = (feature_keyword or "").strip().lower()
    rel = str(seed_policy().get("file") or "").strip()
    if not kw or not rel:
        return []
    p = PROJECT_ROOT / rel
    if not p.is_file():
        return []
    try:
        catalog = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        return []
    out: list = []
    for feat in (catalog.get("features") or []):
        if not isinstance(feat, dict):
            continue
        terms = [str(t) for t in (feat.get("spec_body_terms") or [])] + [str(feat.get("name") or "")]
        if any(t and (kw in t.lower() or t.lower() in kw) for t in terms):
            out += [str(w).strip() for w in (feat.get("related_wids") or []) if str(w).strip()]
    return list(dict.fromkeys(out))


def suffix_wgs() -> dict:
    """SoT `wi_matching.suffix_axes` 설명에서 접미사 → WG 라벨 집합을 추출한다."""
    out = {}
    for suffix, desc in (planning_common.wi_matching().get("suffix_axes") or {}).items():
        wgs = set()
        for m in re.finditer(r"RAN\s*(\d(?:\s*/\s*\d)*)", str(desc)):
            for n in re.split(r"\s*/\s*", m.group(1)):
                wgs.add(f"RAN{n.strip()}")
        out[str(suffix)] = wgs
    return out


# 근거 인용의 표면형 — 3GPP 문서 번호로 시작하는 백틱 식별자(`38.306-Rel-18-4.2.7.2-018`).
# 특정 spec 번호가 아니라 번호의 **형태**만 안다(teaching-to-the-test 회피).
CITATION_RE = re.compile(r"`\s*\d{2}\.\d{3}[-.][^`]*`")
# 실측 건수 표의 행 — `| 3 | Rel-17 | 13 |` 처럼 숫자 칸을 가진 표 행. 집계를 있는 그대로
# 적은 자리이므로 근거 인용이 따로 붙지 않는다(표 자체가 근거다).
COUNT_ROW_RE = re.compile(r"^\s*\|.*\|\s*[\d,]+\s*\|")


def _ungrounded_release_lines(text: str, declared_norm: set) -> tuple:
    """선언 밖 release 토큰이 있는 줄과 그중 근거 표기가 없는 줄을 반환한다.

    chunkId의 release 태그는 토큰 집계에서 제외한다. 같은 줄에 CITATION_RE 인용이나
    COUNT_ROW_RE 숫자 표 행이 있으면 근거가 있는 형식으로 처리한다."""
    loose, seen = [], set()
    for lineno, line in enumerate(text.splitlines(), 1):
        prose = CHUNKID_RELEASE_RE.sub(" ", line)
        toks = {m.replace(" ", "").lower() for m in RELEASE_TOKEN_RE.findall(prose)} - declared_norm
        if not toks:
            continue
        seen |= toks
        if CITATION_RE.search(line) or COUNT_ROW_RE.match(line):
            continue
        for tok in sorted(toks):
            loose.append((lineno, tok, line.strip()[:60]))
    return loose, sorted(seen)


def _int(value, default: int = -1) -> int:
    """계수는 정수와 정수 문자열만 받는다. bool·소수의 강제 변환은 막는다."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and re.fullmatch(r"[+-]?[0-9]+", value.strip()):
        return int(value)
    return default


def _read(case_dir: Path, name: str) -> str:
    p = case_dir / name
    return p.read_text(encoding="utf-8", errors="replace") if p.is_file() else ""


ANCHOR_RELEASE_RE = re.compile(r"-r(\d{2})(?![0-9])", re.IGNORECASE)


def declared_releases(wi: dict) -> list:
    """1차 WI 대응과 release_bindings에 선언된 release를 중복 없는 목록으로 반환한다."""
    out = []
    primary = str(wi.get("release") or "").strip()
    if primary:
        out.append(primary)
    for rb in (wi.get("release_bindings") or []):
        if isinstance(rb, dict):
            r = str(rb.get("release") or "").strip()
            if r and r not in out:
                out.append(r)
    return out


def _release_number(token: str) -> str:
    """release 문자열의 첫 숫자를 추출해 앵커의 release 접미사와 비교한다."""
    m = re.search(r"(\d+)", str(token))
    return m.group(1) if m else ""


def _check_release_bindings(wi: dict, codes: list) -> tuple:
    """release별 앵커의 -rNN 접미사, wi.codes 포함 여부, 양의 tdocs 건수를 확인한다."""
    name = "wi.release_bindings_grounded"
    bindings = wi.get("release_bindings")
    if not isinstance(bindings, list) or not bindings:
        return (name, "blocking", "SKIP",
                "release_bindings 없음 — 단일 release 연결(층 대조 대상 부재)")
    att = wi.get("release_attestation") if isinstance(wi.get("release_attestation"), dict) else {}
    ev = att.get("evidence") if isinstance(att.get("evidence"), dict) else {}
    code_set = set(codes)
    bad = []
    for i, rb in enumerate(bindings):
        if not isinstance(rb, dict):
            bad.append(f"release_bindings[{i}] 가 dict 아님")
            continue
        rel = str(rb.get("release") or "").strip()
        num = _release_number(rel)
        if not num:
            bad.append(f"release_bindings[{i}]: release={rel!r} 에서 판본 번호를 읽을 수 없음")
            continue
        anchors = [str(a) for a in (ev.get(rel) or [])]
        attested = [a for a in anchors
                    if num in {m.group(1) for m in ANCHOR_RELEASE_RE.finditer(a)}]
        if not attested:
            bad.append(f"{rel}: 층을 연 근거 어휘 없음 — attestation 앵커 {len(anchors)}건 중 "
                       f"`-r{num}` 접미사를 가진 것 0건")
        rb_codes = [str(c).strip() for c in (rb.get("codes") or []) if str(c).strip()]
        if not rb_codes:
            bad.append(f"{rel}: 회수 코드 0건 — 층만 선언되고 연결 결과가 없음")
        else:
            orphan = [c for c in rb_codes if c not in code_set]
            if orphan:
                bad.append(f"{rel}: 층이 회수한 코드가 wi.codes 에 합류하지 않음 "
                           f"({', '.join(orphan)}) — 선언만 되고 산출물에는 보이지 않는다")
        if _int(rb.get("tdocs"), -1) <= 0:
            bad.append(f"{rel}: tdocs={rb.get('tdocs')!r} — 실측 0건은 층 연결 근거가 아니다")
    if bad:
        return (name, "blocking", "FAIL", " | ".join(bad))
    pairs = ", ".join(f"{rb.get('release')}\u2192{rb.get('base_code')}" for rb in bindings)
    return (name, "blocking", "PASS",
            f"release 층 {len(bindings)}건 전부 앵커 `-rNN` 근거 + 코드 합류 확인 ({pairs})")


# ---------------------------------------------------------------------------
# 검사
# ---------------------------------------------------------------------------

def _seat_values(node, seats: set):
    """중첩 dict·list에서 선언된 필드명과 일치하는 키의 문자열·정수·실수 값을 순회한다."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in seats and isinstance(v, (str, int, float)):
                yield k, v
            else:
                yield from _seat_values(v, seats)
    elif isinstance(node, list):
        for v in node:
            yield from _seat_values(v, seats)


def harvested_repair_row(case_dir: Path) -> tuple:
    """단계 기록의 식별자가 선언된 표시 정규화 결과와 일치하는지 검사한다.

    CR 번호처럼 숫자 형식으로 저장된 식별자도 표시 규칙을 적용한 문자열이어야 한다.
    repair_seats에 선언된 필드를 단계 JSON에서 찾고 repair_value 결과와 비교한다.
    실제 구축 파이프라인은 실행하지 않는다.
    """
    check = "cr.harvested_value_repaired"
    try:
        seats = plan_doc.repair_seats()
    except KeyError as e:
        return (check, "blocking", "FAIL", f"되돌리기 선언 부재 — {e}")
    if not seats:
        return (check, "blocking", "SKIP", "되돌릴 자리가 선언되지 않았다 — 대조 불가(SKIP)")
    logs = sorted(planning_common.log_dir_ro(planning_common.case_label(case_dir)).glob("step*.json"))
    if not logs:
        return (check, "blocking", "SKIP",
                f"단계 기록이 없다: {_rel(planning_common.log_dir_ro(planning_common.case_label(case_dir)))}"
                " — 대조 불가(SKIP)")
    seen, bad = 0, []
    for f in logs:
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        for seat, val in _seat_values(doc, set(seats)):
            seen += 1
            if str(val) != str(plan_doc.repair_value(seat, val)):
                bad.append(f"{f.name}:{seat}=`{val}`")
    if not seen:
        return (check, "blocking", "SKIP",
                f"선언된 자리 {sorted(seats)} 가 단계 기록 {len(logs)}종에 한 건도 없다"
                " — 대조 대상 0건(SKIP). 0건은 통과가 아니다")
    if bad:
        return (check, "blocking", "FAIL",
                f"되돌리기를 통과하지 못한 값 {len(bad)}건 / {seen}건 — "
                + "; ".join(bad[:5]) + (f" 외 {len(bad) - 5}건" if len(bad) > 5 else "")
                + " — 실수 꼴로 실린 식별자는 조회되지 않는다")
    return (check, "blocking", "PASS",
            f"자리 {sorted(seats)} 값 {seen}건 전부 되돌리기를 통과한 꼴 "
            f"(단계 기록 {len(logs)}종)")


def check_case(case_dir: Path) -> list:
    out: list = []
    log_path = case_dir / LOG_NAME
    if not log_path.is_file():
        return [("artifact.retrieval_log", "blocking", "FAIL",
                 f"{LOG_NAME} 부재 — WI 연결 실측치를 확인할 수 없다.")]
    try:
        log = json.loads(log_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return [("artifact.retrieval_log", "blocking", "FAIL", f"{LOG_NAME} 파싱 실패: {e}")]
    if not isinstance(log, dict):
        return [("artifact.retrieval_log", "blocking", "FAIL",
                 f"{LOG_NAME} 최상위 값은 JSON 객체여야 함")]
    if log.get("schema_version") not in SUPPORTED_LOG_SCHEMAS:
        return [("artifact.retrieval_log", "blocking", "FAIL",
                 f"schema_version={log.get('schema_version')!r} (지원 = {SUPPORTED_LOG_SCHEMAS})")]
    out.append(("artifact.retrieval_log", "blocking", "PASS",
                f"{LOG_NAME} schema_version={log.get('schema_version')}"))

    scope_text = _read(case_dir, SCOPE_NAME)
    if not scope_text.strip():
        out.append(("artifact.scope_doc", "blocking", "FAIL",
                    f"{SCOPE_NAME} 부재 또는 공란 — WorkItem 연결 여부를 설명할 문서가 없다."))
    else:
        out.append(("artifact.scope_doc", "blocking", "PASS",
                    f"{SCOPE_NAME} {len(scope_text.splitlines())}줄"))

    wi = log.get("wi_binding")
    if not isinstance(wi, dict):
        out.append(("wi.binding_declared", "blocking", "FAIL",
                    "wi_binding 블록 부재 — 연결 여부 자체가 선언되지 않음"))
        return out
    bound = wi.get("bound")
    if not isinstance(bound, bool):
        out.append(("wi.binding_declared", "blocking", "FAIL",
                    f"wi_binding.bound 이 bool 이 아님 ({bound!r})"))
        return out
    out.append(("wi.binding_declared", "blocking", "PASS", f"wi_binding.bound={bound}"))

    codes = [str(c).strip() for c in (wi.get("codes") or []) if str(c).strip()]
    evidence = [e for e in (wi.get("evidence") or []) if isinstance(e, dict)]
    allowed_wgs = set(planning_common.wg_labels())

    if bound:
        # WI 대응 확정 — 코드 + WG 파티션별 실측 건수 + scope 문서 일치
        if not codes:
            out.append(("wi.codes_present", "blocking", "FAIL", "bound=true 인데 codes 공란"))
        else:
            out.append(("wi.codes_present", "blocking", "PASS",
                        f"WI 코드 {len(codes)}건: {', '.join(codes)}"))

        if not evidence:
            out.append(("wi.evidence_counts", "blocking", "FAIL",
                        "bound=true 인데 evidence(WG별 tdoc_count/cr_count) 0건 — 실측 없는 연결"))
        else:
            bad, total = [], 0
            seen_wgs = set()
            for i, e in enumerate(evidence):
                wg = str(e.get("wg") or "").strip()
                t, c = _int(e.get("tdoc_count")), _int(e.get("cr_count"))
                if wg in seen_wgs:
                    bad.append(f"evidence[{i}]: WG {wg!r} 중복 — WG별 계수는 한 행이어야 함")
                seen_wgs.add(wg)
                if wg not in allowed_wgs:
                    bad.append(f"evidence[{i}]: wg={wg!r} 가 파티션 목록 밖 "
                               f"{planning_common.names(sorted(allowed_wgs))}")
                if t < 0 or c < 0:
                    bad.append(f"evidence[{i}]({wg}): tdoc_count/cr_count 가 정수 아님 "
                               f"({e.get('tdoc_count')!r}/{e.get('cr_count')!r})")
                else:
                    if c > t:
                        bad.append(f"evidence[{i}]({wg}): cr_count={c} 가 tdoc_count={t} 보다 큼")
                    total += t
            if total <= 0 and not bad:
                bad.append(f"evidence {len(evidence)}건의 tdoc_count 합계가 0 "
                           f"— 실측 0건은 연결 근거가 아니다")
            out.append(("wi.evidence_counts", "blocking", "FAIL" if bad else "PASS",
                        " | ".join(bad) if bad
                        else f"WG {len(evidence)}파티션 Tdoc 실측 합계 {total}건(CR 포함) "
                             f"({', '.join(str(e.get('wg')) for e in evidence)})"))

        missing = [c for c in codes if c and c not in scope_text]
        out.append(("wi.codes_in_scope_doc", "blocking", "FAIL" if missing else
                    ("SKIP" if not codes else "PASS"),
                    f"{SCOPE_NAME} 에 없는 WI 코드: {', '.join(missing)}" if missing
                    else ("codes 공란 — 대조 대상 없음" if not codes
                          else f"WI 코드 {len(codes)}건 전부 {SCOPE_NAME} 에 명시")))
        out.append(("wi.unbound_disclosure", "blocking", "SKIP", "bound=true — 연결되지 않은 상태에 대한 별도 설명 불필요"))
    else:
        # WI 미확정 — 공시 의무 + 유사 WI 부착 금지
        markers = unbound_markers()
        hit = [m for m in markers if m in scope_text]
        fallback_hit = bool(FALLBACK_UNBOUND_RE.search(scope_text))
        if hit or (not markers and fallback_hit):
            src = f"SoT 마커 {hit}" if hit else "fallback 정규식"
            out.append(("wi.unbound_disclosure", "blocking", "PASS",
                        f"{SCOPE_NAME} 에 미연결 공시 확인 ({src})"))
        else:
            out.append(("wi.unbound_disclosure", "blocking", "FAIL",
                        f"bound=false 인데 {SCOPE_NAME} 에 미연결 공시 없음 "
                        f"(SoT 마커 {markers or '없음'})"))
        if codes:
            out.append(("wi.codes_present", "blocking", "FAIL",
                        f"bound=false 인데 codes 에 {len(codes)}건 부착 "
                        f"({', '.join(codes)}) — 임의 유사 WI 부착 금지"))
        else:
            out.append(("wi.codes_present", "blocking", "PASS", "bound=false + codes 공란"))
        out.append(("wi.evidence_counts", "blocking", "SKIP", "bound=false — 실측 대조 대상 없음"))
        out.append(("wi.codes_in_scope_doc", "blocking", "SKIP", "bound=false — 대조 코드 없음"))

    # release scope — 선언은 단일 문자열이 아니라 집합이다(1차 WI 대응 + release별 WI 대응).
    releases = declared_releases(wi)
    if not releases:
        out.append(("wi.release_scope", "blocking", "FAIL",
                    "wi_binding.release 공란 — 기획의 적용 release 범위가 선언되지 않음"))
    else:
        missing_rel = [r for r in releases if r not in scope_text]
        out.append(("wi.release_scope", "blocking", "FAIL" if missing_rel else "PASS",
                    f"{SCOPE_NAME} 에 없는 선언 release: {', '.join(missing_rel)} "
                    f"— 선언과 주장 불일치" if missing_rel
                    else f"선언 release {len(releases)}건({', '.join(releases)}) 전부 "
                         f"{SCOPE_NAME} 에 명시"))

    out.append(_check_release_bindings(wi, codes))

    plan_text = _read(case_dir, PLAN_NAME)
    if not plan_text.strip() or not releases:
        out.append(("wi.release_consistency", "advisory", "SKIP",
                    f"{PLAN_NAME} 부재 또는 release 미선언"))
    else:
        norm = {r.replace(" ", "").lower() for r in releases}
        shown = ", ".join(releases)
        ids = len(CHUNKID_RELEASE_RE.findall(plan_text))
        loose, others = _ungrounded_release_lines(plan_text, norm)
        out.append(("wi.release_consistency", "advisory", "FAIL" if loose else "PASS",
                    f"선언 release({shown}) 밖 토큰이 근거 없이 등장: "
                    + " | ".join(f"{ln}행 {tok}" for ln, tok, _ in loose[:6])
                    + (f" 외 {len(loose) - 6}건" if len(loose) > 6 else "")
                    + " — 과거 release 참조면 그 자리에 근거가 붙어야 한다" if loose
                    else (f"선언 밖 토큰 {', '.join(others)} 전부 근거를 달고 등장 "
                          f"(chunkId 식별자 {ids}건은 판본 표기라 제외)" if others
                          else f"산문 release 토큰이 선언 {shown} 과 일치 "
                               f"(chunkId 식별자 {ids}건은 판본 표기라 제외)")))

    # 카탈로그 시드 — 미검증 시드를 '가진' 것은 위반이 아니다(SoT `catalog_seed.status`).
    # 위반은 그 후보가 WI 대응의 확정 근거로 사용되는 경로와, 블록을 지워 검사를 비껴가는 경로다.
    seed = wi.get("catalog_seed") if isinstance(wi.get("catalog_seed"), dict) else None
    sot_wids = catalog_seed_wids(str(log.get("feature_keyword") or ""))
    if not seed or not str(seed.get("file") or "").strip():
        if sot_wids:
            out.append(("wi.catalog_seed_validated", "blocking", "FAIL",
                        f"SoT 카탈로그가 이 feature 에 시드 WID {len(sot_wids)}건"
                        f"({', '.join(sot_wids[:4])})을 달아 두었는데 catalog_seed 블록 부재 "
                        f"— 시드 삭제로 검사를 비껴갈 수 없다"))
        else:
            out.append(("wi.catalog_seed_validated", "blocking", "SKIP",
                        "SoT 카탈로그에 이 feature 시드 없음 — 대조 대상 부재"))
    else:
        bad = []
        seed_file = str(seed.get("file")).strip()
        p = Path(seed_file)
        if not p.is_absolute():
            p = PROJECT_ROOT / seed_file
        if not p.exists():
            bad.append(f"시드 파일 부재: {seed_file}")
        declared_wids = seed.get("wids")
        if not isinstance(declared_wids, list) or any(
                not isinstance(w, str) or not w.strip() for w in declared_wids):
            bad.append("catalog_seed.wids 는 공란 없는 문자열 목록이어야 함")
            wids = []
        else:
            wids = [w.strip() for w in declared_wids]
        dropped = [w for w in sot_wids if w not in wids]
        if dropped:
            bad.append(f"SoT 카탈로그 시드 {', '.join(dropped)} 가 catalog_seed.wids 에서 빠짐")
        validated = seed.get("validated") is True
        if validated:
            resolved = seed.get("resolved")
            unresolved = [w for w in wids if not isinstance(resolved, dict)
                          or not isinstance(resolved.get(w), list)
                          or not resolved[w]
                          or any(not isinstance(code, str) or not code.strip()
                                 for code in resolved[w])]
            if not wids:
                bad.append("validated=true 인데 검증 대상 WID 0건")
            if unresolved:
                bad.append("validated=true 인데 실측 코드가 없는 WID: "
                           + ", ".join(unresolved))
            if seed.get("unresolved_wids"):
                bad.append("validated=true 인데 unresolved_wids 가 남아 있음")
        markers = seed_disclosure_markers()
        disclosed = any(m in scope_text for m in markers) if markers else False
        cited = [w for w in wids if w and w in scope_text]
        if not validated:
            if bound and not evidence:
                bad.append(f"validated={seed.get('validated')!r} 인데 독립 실측 evidence 0건 "
                           f"— WorkItem 연결이 검증하지 않은 후보 목록에만 근거한다")
            if cited and not disclosed:
                bad.append(f"미검증 시드 WID {', '.join(cited)} 가 {SCOPE_NAME} 에 자격 표기 없이 인용됨 "
                           f"(SoT 마커 {markers or '없음'})")
        if bad:
            detail = " | ".join(bad)
        elif validated:
            detail = f"시드 {seed_file} · wids {len(wids)}건 · validated=true"
        else:
            detail = (f"시드 {seed_file} · wids {len(wids)}건 · validated=false(후보 유지) "
                      f"— 연결 근거는 실측 evidence {len(evidence)}건"
                      + (f", {SCOPE_NAME} 자격 표기 확인" if disclosed else ", scope 문서 인용 없음"))
        out.append(("wi.catalog_seed_validated", "blocking", "FAIL" if bad else "PASS", detail))

    # 접미사 축 커버리지 (advisory) — 실측이 잡힌 WG 인데 대응 접미사 코드가 없는 경우
    smap = suffix_wgs()
    if not bound or not smap or not evidence:
        out.append(("wi.suffix_axis_coverage", "advisory", "SKIP",
                    "bound=false 이거나 SoT suffix_axes/evidence 부재"))
    else:
        seen_wgs = {str(e.get("wg") or "").strip() for e in evidence
                    if _int(e.get("tdoc_count"), 0) + _int(e.get("cr_count"), 0) > 0}
        gaps = []
        for suffix, wgs in smap.items():
            if not (wgs & seen_wgs):
                continue
            if not any(c.lower().endswith(suffix.lower()) for c in codes):
                gaps.append(f"{suffix} (실측 WG {planning_common.names(sorted(wgs & seen_wgs))})")
        out.append(("wi.suffix_axis_coverage", "advisory", "FAIL" if gaps else "PASS",
                    f"실측이 잡힌 WG 인데 대응 접미사 코드 없음: {', '.join(gaps)}" if gaps
                    else f"접미사 축 {len(smap)}종 대비 코드 누락 없음"))

    return out


# ---------------------------------------------------------------------------
# 러너
# ---------------------------------------------------------------------------

# 계약 파일이 있는 디렉토리를 케이스로 판단하고, 버전별 상위 디렉토리는 재귀 탐색한다.
# 손상된 계약 파일이 있거나 하위 케이스가 없는 디렉토리도 검사 대상으로 반환하여
# 입력 누락이 탐색 단계에서 제외되지 않도록 한다.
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
    """프로젝트 내부 경로는 상대경로로 표시하고 외부 경로는 입력 표기를 유지한다."""
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def adjudicated(case_rows: list) -> int:
    """artifact.*를 제외하고 PASS 또는 FAIL인 blocking 판정의 수를 반환한다."""
    return sum(1 for check, tier, status, _ in case_rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning WI 연결 · release scope 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_wi_binding v{__version__} ===")
    print(f"WI SoT : {_rel(planning_common.AXIS_MAP_PATH)} "
          f"(대상 WG {planning_common.names(planning_common.wg_labels())} · "
          f"접미사 {planning_common.names(sorted(suffix_wgs()))})")
    print(f"케이스 : {_rel(CASES_ROOT)}")

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking  (전체) — 검사 대상 없음(SKIP): "
              f"{_rel(CASES_ROOT)} 가 없거나 케이스 디렉토리 0건. "
              f"이 실행은 아무것도 검증하지 않았다(무결성 근거 아님).")
        print("\n[요약] 케이스 0건 / 검사 0건 — 검사 대상 없음(SKIP), exit 0")
        return 0

    tally: list = []
    for cd in cases:
        if not cd.is_dir():
            print(f"[FAIL] blocking  {cd.name}/artifact.case_dir — 디렉토리 부재: {cd}")
            tally.append(("blocking", "FAIL"))
            continue
        label = planning_common.case_label(cd)
        print(f"\n--- case: {label} ---")
        case_rows = check_case(cd)
        case_rows.insert(0, planning_common.name_resolution_row(cd))
        case_rows.append(harvested_repair_row(cd))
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
