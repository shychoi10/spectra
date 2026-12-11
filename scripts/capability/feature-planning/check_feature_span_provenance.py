#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_feature_span_provenance.py — 기획 문서의 인용·값·조건을 corpus와 대조한다.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml (`evidence_ledger` · `collection_contracts`)
Ontology: n/a (산출물 검증 도구)

원장의 chunkId와 컬렉션, 인용문, 규범 조건, 제어 아티팩트의 정의 위치,
제약값을 corpus에서 다시 확인한다. 본문의 근거 인용은 원장과 회수 기록에,
정의 위치를 가리키는 인용은 회수 기록에 포함되어야 한다.
회수 판정은 Step 0에서 정한 식별 어휘로 확인한다.

자리표와 verbatim 열이 없는 표는 해당 선언에 따라 검사한다. 같은 컬렉션에
chunkId가 여러 점을 가리키면 advisory로 보고하며, 인용 대조는 그중 하나에서
일치하면 인정한다. 인용 대조는 파서의 이스케이프 복원과 공백 정규화 후
정확한 부분문자열 일치로 판정한다.

표 열·자리표·본문 필드·인용 위치는 선언에서, 현재 컬렉션 목록은 Qdrant에서 읽는다.
조회 실패는 `corpus.retrieval_complete`의 blocking FAIL로 보고하며,
해당 실행의 나머지 판정은 SKIP으로 보류한다.

사용:
    python3 check_feature_span_provenance.py                 # cases/ 전체 순회
    CASE_DIR='/absolute/path/to/your/case'  # 실제 케이스 경로로 바꾼다
    python3 check_feature_span_provenance.py --case-dir "$CASE_DIR"

blocking FAIL이 있으면 exit 1, 나머지는 exit 0이다. 케이스 0건은 SKIP으로 보고하고,
케이스가 있어도 내용 판정이 없으면 FAIL로 보고한다. LLM 호출: 0건.

## Changelog
- 1.15.0: 실패한 조회 캐시를 사용하는 케이스마다 실패 사용을 기록한다. 한 Corpus 를
  공유하는 실행에서 같은 실패 자리를 다시 참조해도 `corpus.retrieval_complete` 는 FAIL 이다.
  같은 케이스의 중복 참조는 한 자리로 집계하고, 참조하지 않은 이전 실패는 전파하지 않는다.
- 1.14.0: 칸이 현행 자리표가 아닌 **부재 표기**를 실었을 때의 사유를 따로 가른다. 자리표 문면은
  선언이 축 어휘에서 조립하므로 선언을 고치면 이미 렌더된 판본의 칸이 어느 자리표와도 일치하지
  않게 되는데, 종전 사유는 그 칸을 사람이 써 넣은 값으로 읽어 "조건이 실렸다" · "지어낸 인용이다"
  라고 말했다 — 원인은 산출물이 아니라 선언과 렌더 시점의 어긋남이라 읽는 쪽이 산출물·corpus·
  게이트를 차례로 뒤지게 된다. 판정(blocking FAIL)은 그대로다: 동결본이 현행 선언과 어긋나는
  것은 사실이고, 현행 선언에 맞춰 산출물을 재생성하도록 안내한다. 축 표기는 선언에서 읽는다.
- 1.13.0: 조상 사슬을 **더 얕은 줄**로 훑고, 사슬이 최상위 조건에 닿지 못하는 chunk(트리 중간에서
  시작해 최상위 조건이 앞 chunk 에 남은 경우)의 `cut_tree` 자리표를 정당한 자리표로 받는다.
  종전에는 자리표를 모두 결함으로 판정해, 최상위 조건이 앞 chunk에 있는 경우도 FAIL이었다.
  자리표는 같은 투영으로 조상 조건을 다시 조회해 확인한다 — 사슬이 최상위 조건까지
  닿는데 잘림 자리표가 실리면 FAIL로 보고한다.
- 1.12.0: 회수 기록이 이름한 컬렉션을 인용 여부와 무관하게 전부 한 번 조회한다. 1.11.0 은
  실패를 보고했지만 조회 대상은 본문 인용으로 정했다 — 되짚을 인용이 가리키지 않은
  기록 항목은 조회하지 않으므로 실재하지 않는 자리를 이름한 기록이 그대로 통과했다.
  반증 하네스가 이 자리를 잡았다(회수 기록에 실재하지 않는 컬렉션을 하나 더 달았는데 아무 행도
  뒤집히지 않음 — 그 chunk 를 본문이 인용하지 않았기 때문). "회수 실패" 앞에 "회수하지 않음"
  이라는 미조회 상태를 추가로 확인한 것이다.
- 1.11.0: 회수 실패를 부재로 읽지 않는다(`corpus.retrieval_complete`). 종전에는 (컬렉션,
  chunkId) 왕복이 실패하면 빈 목록을 캐시에 넣고 넘어갔는데, 이 게이트의 판정 다수가 빈 결과를
  부재로 읽으므로 실패한 인용은 판정에서 조용히 빠지고 남은 것만으로 "전부 통과" 가 섰다 —
  합성 입력으로 재현했다(인용 2건 중 1건 회수 실패, 행은 `PASS "인용 1건 전부 …"`). 두 컬렉션
  중 하나만 실패한 자리에서는 반대로 일치하는 산출물이 어긋난 것으로 FAIL로 보고한다. 이제 실패를 조회 기록에
  남기고, 실패가 낀 실행은 다른 행의 PASS·FAIL 을 세우지 않은 채 이 실행이 판정이 아니라고
  적는다. 형제 게이트는 이미 같은 규약이다(`check_feature_corpus_boundary` 는 corpus 조회
  실패에 SKIP 을 돌려준다) — 이 파일은 조회 예외를 빈 결과로 처리하고 있었다.
- 1.10.0: 본문 어긋남의 사유를 두 모양으로 가른다. 종전 사유는 든 글이 회수 기록 자리 본문의
  앞부분이면 무조건 "앞부분만 실렸다" 였는데, 같은 메시지가 다음 두 원인을 구분하지 못했다 — (a) 기록이
  스스로 적어 둔 자리의 본문 **전량**을 완전하게 인용한 경우(그 자리가 파티션이라 짧을 뿐이고, 어긋난
  것은 그 자리를 이름하지 않은 회수 기록이다)와 (b) 회수 도중 목록 화면용으로 잘린 글을 본문 자리에
  담은 경우다. 앞은 회수 기록·키를, 뒤는 본문 회수 처리를 수정해야 하므로, 한 문장으로
  뭉뚱그리면 FAIL 메시지가 수정할 대상을 지목하지 못한다. 판정(blocking FAIL)은 그대로고 사유만 갈린다.
- 1.9.0: 본문 출처 왕복(`span.body_cache_receipted`) 추가. 회수 기록은 (컬렉션, chunkId) 두
  짝인데 회수 기록의 본문 사전이 chunkId 한 짝으로 키를 잡던 탓에, 같은 id 가 두 컬렉션에
  실린 자리에서 나중 본문이 앞선 본문을 덮고 산문·원장이 회수 기록이 가리키지 않는 본문에서 떴다.
  한쪽이 잘린 적재본이면 실제로 있는 규범 조건 트리를 못 본 채 자리표가 실린다. 두 본문이
  우연히 같으면 되짚기 검사는 통과하므로 — 통과의 이유가 출처가 맞아서가 아니라 본문이 같아서다
  — 되짚기 결과가 아니라 출처 기록 자체를 본다. corpus 에 닿지 않아도 판정된다.
- 1.8.0: 제어 아티팩트 표의 정의 주장을 corpus 로 되짚는다(`artifact.name_at_definition_site` ·
  `artifact.kind_from_definition_site`). 표는 절차마다 어떤 RRC IE · MAC CE · UE capability ·
  노드 간 메시지가 걸리는지를 계층으로 세우는데, 종전에는 표를 세우는 코드만 있고 표가
  주장하는 것을 되짚는 검사가 없었다 — 선언(`control_artifact_map`)에는 "검사가 셀을 원문에
  대조한다" 고 적혀 있었으나 그 문장을 집행하는 행이 어디에도 없었다. 확인하는 자리는 종류마다
  선언된 `resolution` 이 정한다: 노드 간 메시지 절은 본문이 제 이름을 담지 않고 이름이 절 제목에
  서므로, 자리를 본문 하나로 뭉뚱그리면 그 종류가 구조적으로 통과하지 못한다. 되짚는 자리를
  corpus 로 두는 것은 FP-R25 다 — 정의 자리를 푼 것도 우리 코드라 그 기록을 다시 읽으면 판정이
  "해소기가 자기 결과를 옮겼는가" 만 묻는다. 종류는 이름 생김새가 아니라 정의된 자리(spec ·
  절 번호 묶음)가 정한다.
- 1.7.0: `span.body_citations_recorded` 를 이력에 올린다 — 본문이 든 chunkId 는 근거 자리든
  가리키는 자리든 전부 회수 기록 안에 있어야 한다. `span.body_citations_in_ledger` 는 원장에
  실린 자리만 보므로, 원장이 회수 기록 밖 chunkId 를 애초에 싣지 않는 이상 그 자리는 위반이
  통과로 보이는 것이 아니라 아예 존재하지 않는 것처럼 보인다. 이 행도 코드보다 먼저 서
  있었고 이 changelog 에만 없었다.
- 1.6.2: 값 되짚기 계수를 세 묶음 전량으로 공시한다. 종전 메시지는 되짚은 행과 미대조 행만
  적어, 값 칸이 전부 서술인 행(양끝 '규정 없음')이 어느 묶음에도 안 잡힌 채 사라졌다 —
  두 수의 합이 표 행수와 달라도 읽는 쪽에서 알 길이 없었다. 판정은 그대로고 공시만 는다.
- 1.6.1: 인용한 자리의 값 범위 도출을 `_cited_pool()` 로 떼어 냈다 — 반증 픽스처가 같은
  도출을 불러 판정 대상 행을 고르게 하기 위해서다. 픽스처가 제 잣대로 행을 고르면 이
  검사가 판정하지 않는 행을 깨뜨리고도 '안 잡혔다' 로 읽힌다.
- 1.6.0: 제약값 되짚기가 남긴 자리(`bounds_probes[].receipts`)도 회수 기록으로 센다. 값을 회수한
  채널을 회수 기록에서 빼면, 그 값을 실제로 떠 온 chunk 를 인용한 행이 "되짚을 수 없는 인용" 으로
  판정된다 — 결함은 산출물이 아니라 채널을 하나만 아는 이 검사 쪽에 있었다.
- 1.5.0: 적어 둔 수 자체를 되짚는다(`bounds.numeric_in_cited_evidence`). 종전 두 검사는
  '못 찾음' 과 '상수 이름' 을 적은 칸만 봤으므로, 수를 적어 둔 칸은 그 수가 어디서 왔는지
  아무도 묻지 않는 자리였다 — 이웃 선언의 범위나 지어낸 수라도 형태가 수이면 통과했다.
  ASN.1 필드 이름은 유일한 키가 아니어서(같은 이름이 다른 부모 IE 아래에서 다른 범위를
  갖는다) '그 이름의 범위' 가 아니라 '그 행이 인용한 자리가 그 이름에 내놓는 범위' 로만
  판정한다. 붙은 선언이 있으면 그것만 보고, 없을 때만 산문 범위로 내려간다 — 둘을 같이
  보면 바로 뒤 필드의 범위가 이 항목의 범위로 통과한다.
- 1.4.0: 제약 표의 값 칸 주장을 현재 corpus 로 왕복한다(`bounds.not_recovered_absent` ·
  `bounds.symbolic_out_of_corpus`). 발행 전 대조는 되짚기 산출 파일을 읽으므로 그 파일이
  낡거나 손질되면 같이 낡는다 — 산출물만 두고 판정하려면 그 자리에서 다시 조회한다.
- 1.3.0: 무검증 가드의 판정 규칙을 `vacuous()` 로 분리 — 산출물 변이로는 닿지 않는 자리라
  규칙 자체를 반증 대상으로 세운다.
- 1.2.0: 본문→원장 왕복(`span.body_citations_in_ledger`) 추가. 종전 검사는 원장에 실린
  인용만 되짚었으므로, 회수 기록에 없는 chunkId 를 본문이 들면 원장에서는 그 행이 조용히
  빠지고 본문에만 남았다 — 독자가 되짚을 곳이 없는 근거다. 인용을 추출하는 위치는
  `evidence_ledger.body_citation` 선언이 정하고, 한 건도 추출하지 못한 상태 자체를 위반으로 센다.
- 1.1.0: 축 판정 근거 왕복(`axis.verdict_grounded`) 추가. 회수 주장을 Step 0 어휘로만
  되짚는다 — 수확 어휘가 식별 어휘로 사용되어 결손 축을 회수 축으로 뒤집는 것을 막는다.
- 1.0.0: 신설. 원장 span 의 본문 왕복 · chunk 실재 · 회수 기록 해소 · chunkId 유일성(advisory).
  종전에는 이 왕복이 `steps/step_5_synthesis.md` §검증 의 손 검사로만 있었고, 손 검사는
  케이스마다 다시 돌린다는 보장이 없어 회귀를 막지 못했다.
"""
from __future__ import annotations

__version__ = "1.15.0"

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
import bounds_probe  # noqa: E402  (제약값 되짚기의 단일 출처 — 게이트가 재구현하지 않는다)
import layer_sweep  # noqa: E402  (식별 어휘 판정의 단일 출처 — 게이트가 재구현하지 않는다)
import plan_doc  # noqa: E402
import release_registry  # noqa: E402

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402
from capability_members import defines_member  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
LEDGER_NAME = plan_doc.LEDGER_NAME
LOG_NAME = plan_doc.LOG_NAME

BLOCKING_TOKEN = "FEATURE-SPAN-PROVENANCE"
PRECONDITION_FAMILY = "artifact"

# 조회할 청크 식별자의 payload 필드 이름. 컬렉션 계약에 공통으로 선언되어 있다.
ID_FIELD = "chunkId"
# 회수 주장에 붙는 verdict 라벨과 Step 0 산물 파일 이름 — 파이프라인 계약에서 가져온다.
VERDICT_CLAIM = layer_sweep.VERDICT_RECOVERED
STEP0_NAME = "step0_feature_resolve.json"

_rel = lambda p: str(Path(p)).replace(str(PROJECT_ROOT) + "/", "")


def _norm(s: str) -> str:
    """공백 문자를 한 칸으로 정규화하고 앞뒤 공백을 제거한다."""
    return re.sub(r"\s+", " ", str(s or "")).strip()


# ---------------------------------------------------------------------------
# 회수
# ---------------------------------------------------------------------------

class Corpus:
    """(컬렉션, chunkId)별 조회 결과를 공유 캐시에 저장하고 실패 결과의 사용을 케이스별로 기록한다."""

    def __init__(self) -> None:
        self.live: tuple = ()
        self.reachable = False
        self.reason = ""
        self._cache: dict = {}
        self._failed: dict = {}
        self._failure_uses: list = []
        self._reached: dict = {}
        try:
            self.live = tuple(planning_common.live_collections())
            self.reachable = bool(self.live)
            if not self.live:
                self.reason = "Qdrant 가 응답했으나 컬렉션 0건"
        except Exception as exc:                    # noqa: BLE001 (원인 문자열을 그대로 싣는다)
            self.reason = f"Qdrant 조회 실패: {type(exc).__name__}: {exc}"

    def by_length(self) -> list:
        return sorted(self.live, key=len, reverse=True)

    def points(self, collection: str, chunk_id: str) -> list:
        """(컬렉션, chunkId)의 점 목록을 캐시한다. 조회 예외는 빈 목록과 함께 기록하고,
        실패한 캐시를 참조할 때마다 사용 기록을 추가한다. 호출자가 실패 기록으로 판정을 보류한다."""
        key = (collection, chunk_id)
        if key not in self._cache:
            try:
                hits = planning_common.qscroll_all(
                    collection, [{"key": ID_FIELD, "match": {"value": chunk_id}}])
            except Exception as exc:                 # noqa: BLE001 (원인 문자열을 그대로 싣는다)
                self._failed[key] = f"{type(exc).__name__}: {exc}"
                hits = []
            self._cache[key] = hits
        if key in self._failed:
            self._failure_uses.append(key)
        return self._cache[key]

    def reach(self, collection: str) -> bool:
        """컬렉션마다 limit=1 조회로 응답 여부를 확인하고 결과를 캐시한다.
        실패한 결과의 재사용도 기록해, 인용 여부와 관계없이 로그의 컬렉션을 확인한다."""
        key = (collection, "")
        if key in self._reached:
            if key in self._failed:
                self._failure_uses.append(key)
            return self._reached[key]
        try:
            planning_common.qscroll(collection, [], limit=1)
            ok = True
        except Exception as exc:                     # noqa: BLE001 (원인 문자열을 그대로 싣는다)
            self._failed[key] = f"{type(exc).__name__}: {exc}"
            ok = False
        self._reached[key] = ok
        if not ok:
            self._failure_uses.append(key)
        return ok

    def fail_mark(self) -> int:
        """케이스별 조회 실패 사용을 구분할 현재 기록 위치를 반환한다."""
        return len(self._failure_uses)

    def failures_since(self, mark: int) -> list:
        """mark 이후에 사용한 실패 조회 키와 사유를 중복 없이 반환한다."""
        keys = dict.fromkeys(self._failure_uses[mark:])
        return [(key, self._failed[key]) for key in keys]

    def round_trips(self) -> int:
        """공유 캐시에 저장된 (컬렉션, chunkId) 조회 키 수를 반환한다."""
        return len(self._cache)

    def bodies(self, collection: str, chunk_id: str) -> list:
        kind = planning_common.contract_kind_for_collection(collection)
        return [planning_common.body_of(p, collection, kind) or "" for p in self.points(collection, chunk_id)]


def _receipts(log):
    """기존 호출부를 위한 공통 계약 파서의 호환 입구."""
    return planning_common.receipt_collections(log)


def _read_case_log(case_dir: Path) -> dict:
    """공용 기본 검사와 함께 여기서 읽는 모든 회수 채널의 형식을 검사한다."""
    log = release_registry.read_case_log(case_dir)

    def objects(node, key):
        value = node.get(key, [])
        if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
            raise ValueError(f"{LOG_NAME}의 {key}는 객체 배열이어야 함")
        return value

    def point(item):
        for key in (ID_FIELD, "collection"):
            if key in item and not isinstance(item[key], str):
                raise ValueError(f"{LOG_NAME}의 {key}는 문자열이어야 함")

    for ax in objects(log, "axes"):
        for probe in objects(ax, "probes"):
            point(probe)
            for hit in objects(probe, "hits"):
                point(hit)
    for join in objects(log, "cross_layer_joins"):
        for pair in objects(join, "pairs"):
            point(pair)
    study = log.get("study", {})
    if not isinstance(study, dict):
        raise ValueError(f"{LOG_NAME}의 study는 객체여야 함")
    for tr in objects(study, "trs"):
        point(tr)
    for channel in ("bounds_probes", "definition_sites"):
        for probe in objects(log, channel):
            for receipt in objects(probe, "receipts"):
                point(receipt)
    return log


def _receipt_collections(case_dir: Path, *, log=None) -> list:
    """인용 여부와 관계없이 조회 기록의 모든 채널에 등록된 컬렉션을 반환한다."""
    log = _read_case_log(case_dir) if log is None else log
    seen: set = set()
    for colls in _receipts(log).values():
        seen |= set(colls)
    return sorted(seen)


# ---------------------------------------------------------------------------
# 원장 파싱 — 표 계약은 선언에서 읽는다
# ---------------------------------------------------------------------------

def _ledger_rows(ledger_text):
    """기존 호출부를 위한 공통 계약 파서의 호환 입구."""
    return plan_doc.ledger_rows(ledger_text)


def condition_contract_declared(contracts: dict) -> bool:
    """원장 표 계약 중 condition_column을 선언한 표가 하나라도 있는지 반환한다."""
    return any((c or {}).get("condition_column") for c in (contracts or {}).values())


def _line_slice(cond: str, body: str) -> tuple:
    """정규화한 조건 문자열과 일치하는 연속 본문 줄 구간을 반환한다.

    앞뒤 줄 경계를 포함해 비교하며 일치하는 구간이 없으면 (-1, -1)을 반환한다.
    조건 검사는 이 줄 구간의 트리 깊이를 사용한다.
    """
    want = _norm(cond)
    if not want:
        return -1, -1
    lines = body.split("\n")
    for i in range(len(lines)):
        for j in range(i + 1, len(lines) + 1):
            cur = _norm("\n".join(lines[i:j]))
            if cur == want:
                return i, j
            if len(cur) > len(want):
                break
    return -1, -1


def _condition_flaw(cond: str, bodies: list) -> str:
    """조건 문자열과 일치한 본문 줄 구간의 트리 조건을 검사한다.

    연속한 줄 구간이 일치하고 트리 줄이 하나 이상 있으며 최소 깊이가 1이면
    빈 문자열을 반환한다. 일치한 구간이 조건을 충족하지 않거나 일치하는 구간을
    찾지 못하면 사유를 반환한다.
    """
    for b in bodies:
        i, j = _line_slice(cond, b)
        if i < 0:
            continue
        deep = [d for d in plan_doc.tree_depths(b)[i:j] if d is not None]
        if not deep:
            return "트리 밖 줄만 실렸다 — 주제만 겹치고 조건부 동작은 보이지 않는다"
        if min(deep) != 1:
            return (f"조상 사슬이 깊이 {min(deep)} 에서 시작한다 — 그 줄을 지배하는 "
                    "최상위 조건이 빠졌다")
        return ""
    return "본문의 연속한 줄 구간과 일치하지 않는다 — 줄 경계 밖에서 떴거나 지어낸 인용이다"


def _chain_root(body: str, span: str) -> int:
    """인용문에 대응하는 본문 줄에서 더 얕은 조상 줄을 역순으로 탐색해 최소 깊이를 반환한다.

    트리 깊이는 evidence_ledger.normative_tree 선언으로 계산한다. 인용문을 찾은
    줄이 트리 밖이면 가장 가까운 트리 줄에서 시작한다. 트리나 인용문이 없거나
    일치하는 줄을 찾지 못하면 -1을 반환한다.
    """
    dep = plan_doc.tree_depths(body)
    tree = [i for i, d in enumerate(dep) if d is not None]
    want = _norm(span)
    if not tree or not want:
        return -1
    lines = body.split("\n")
    k0 = next((i for i, ln in enumerate(lines) if want in _norm(ln)), -1)
    if k0 < 0:
        return -1
    k = k0 if dep[k0] is not None else min(tree, key=lambda x: (abs(x - k0), x))
    root, s = dep[k], k
    while root > 1 and s > 0:
        s -= 1
        if dep[s] is not None and dep[s] < root:
            root = dep[s]
    return root


def _placeholder_flaw(cond: str, span: str, bodies: list) -> str:
    """트리가 있는 본문에 사용한 조건 자리표를 검사해 결함 사유를 반환한다.

    cut_tree 자리표만 허용하며 인용문 위치와 조상 깊이를 다시 계산한다.
    인용문을 찾지 못하거나 어느 본문에서든 최상위 조건까지 확인되면 결함이다.
    """
    cut = str(plan_doc.ledger_placeholder().get("cut_tree") or "")
    if not cut or _norm(cond) != _norm(cut):
        return "규범 조건 트리가 있는데 자리표가 실렸다"
    roots = [_chain_root(b, span) for b in bodies]
    if all(r < 0 for r in roots):
        return "잘림 자리표가 실렸는데 회수 기록 자리를 본문에서 찾지 못해 사슬을 되훑을 수 없다"
    if any(r == 1 for r in roots):
        return "조상 사슬이 최상위 조건까지 닿는데 잘림 자리표가 실렸다"
    return ""


def _retired_placeholder(cell: str) -> str:
    """현행 자리표와 다른 부재 표기이면 사유를 반환한다.

    현행 자리표와 빈 칸은 빈 문자열을 반환한다. 그 밖의 칸이 선언된 부재 축 표기로
    시작하면 선언과 렌더 시점의 불일치를 보고한다. 축 표기는 선언에서 읽는다."""
    n = _norm(cell)
    if not n or n in {_norm(v) for v in plan_doc.ledger_placeholder().values()}:
        return ""
    for aid, surf in (plan_doc.absence_axes() or {}).items():
        s = _norm(surf)
        if s and n.startswith(s):
            return (f"현행 자리표와 일치하지 않는 부재 표기(축 `{aid}`) — 선언된 부재 축 표기로 "
                    "시작하지만 현재 자리표에는 없다. 산출물 표기와 현행 선언을 대조하고 "
                    "필요하면 산출물을 재생성한다")
    return ""


def _cell(row: dict, column) -> str:
    return str(row.get(str(column)) or "").strip() if column else ""


def _cell_ids(cell: str) -> list:
    """인라인 코드로 작성한 chunkId를 공백 정리 후 반환한다.

    부재 표기를 인용으로 해석하지 않도록 일반 본문 문자열은 수집하지 않는다.
    """
    return [t.strip() for t in plan_doc.INLINE_CODE_RE.findall(str(cell or "")) if t.strip()]


def _ledger_ids(rows):
    """기존 호출부를 위한 공통 계약 파서의 호환 입구."""
    return plan_doc.ledger_ids(rows)


def _declared_surface(dotted: str) -> str:
    """축 지도에서 점으로 구분한 경로의 표기를 읽는다. 빈 값이나 해석되지 않은 경로는 ValueError다."""
    node = planning_common.load_axis_map()
    for part in dotted.split("."):
        node = (node or {}).get(part) if isinstance(node, dict) else None
    surface = str(node or "").strip()
    if not surface:
        raise ValueError(f"축 지도 {dotted} 미선언 — 인용 자리 표기를 게이트가 짓지 않는다")
    return surface


def _seat_surfaces(key: str) -> list:
    """body_citation에 선언된 표기 경로를 읽어 반환한다. 경로 목록이 없으면 빈 목록이다."""
    d = plan_doc.body_citation()
    return [_declared_surface(str(x)) for x in (d.get(key) or [])]


def _pointer_citations(plan_text: str) -> list:
    """정의 위치를 가리키는 표 열에서 (chunkId, 줄번호, 열 설명)을 추출한다.

    이 참조에는 원장 행을 요구하지 않지만 조회 기록에 포함됐는지는 별도로 검사한다.
    """
    cols = set(_seat_surfaces("pointer_column_sources"))
    if not cols:
        return []
    out: list = []
    for t in plan_doc.tables(plan_text.splitlines()):
        hit = [c for c in (str(x) for x in (t.get("columns") or [])) if c in cols]
        for r in (t.get("rows") or []) if hit else []:
            rm = plan_doc.row_map(t, r)
            for c in hit:
                for cid in _cell_ids(rm.get(c)):
                    out.append((cid, (t.get("line") or 0) + 1, f"표 열 {c}"))
    return out


def _body_citations(plan_text: str) -> list:
    """body_citation 선언에 따라 (chunkId, 줄번호, 위치 설명)을 추출한다.

    선언된 표 열, 주체 태그가 있는 행위 항목의 인용 접미부, 선언된 접두사로
    시작하는 줄의 인용 접미부를 읽는다. 인라인 코드 내용을 chunkId로 사용한다.
    """
    d = plan_doc.body_citation()
    cols = {str(c) for c in d["columns"]}
    tail = str(d["tail"])
    lines = plan_text.splitlines()
    out: list = []
    for t in plan_doc.tables(lines):
        hit = [c for c in (str(x) for x in (t.get("columns") or [])) if c in cols]
        if not hit:
            continue
        for r in t.get("rows") or []:
            rm = plan_doc.row_map(t, r)
            for c in hit:
                for cid in _cell_ids(rm.get(c)):
                    out.append((cid, (t.get("line") or 0) + 1, f"표 열 {c}"))
    mask = plan_doc.fence_mask(lines)
    rx = plan_doc.actor_tag_re()
    for i, ln in enumerate(lines):
        if mask[i] or not ln.startswith("- ") or rx is None or not rx.match(ln) or tail not in ln:
            continue
        for cid in _cell_ids(ln.rsplit(tail, 1)[1]):
            out.append((cid, i + 1, "행위 항목"))
    for pref in _seat_surfaces("line_prefix_sources"):
        head = f"{pref}:"
        for i, ln in enumerate(lines):
            if mask[i] or not ln.startswith(head) or tail not in ln:
                continue
            for cid in _cell_ids(ln.rsplit(tail, 1)[1]):
                out.append((cid, i + 1, f"{pref} 줄"))
    return out


# ---------------------------------------------------------------------------
# 판정
# ---------------------------------------------------------------------------

def _verdict_grounding(log: dict, corpus: Corpus) -> tuple:
    """회수 판정 축마다 Step 0 식별 어휘를 포함한 hit 본문이 있는지 확인한다.

    수확 어휘는 판정 어휘에서 제외한다. 각 축에서 일치하는 본문 하나를 찾으면
    그 축의 조회를 종료한다. Step 0 산물이나 식별 어휘가 없으면 SKIP을 반환한다."""
    axes = log.get("axes") or []
    claimed = [a for a in axes if a.get("verdict") == VERDICT_CLAIM]
    if not claimed:
        return "SKIP", f"{VERDICT_CLAIM!r} 판정 축 0건 — 되짚을 회수 주장 없음", 0
    case_id = log.get("case_id") or ""
    step0_path = planning_common.log_dir(case_id) / STEP0_NAME if case_id else None
    if not step0_path or not step0_path.is_file():
        return "SKIP", (f"Step 0 산물을 찾지 못해 판정 어휘를 세우지 못했다 ({step0_path}) "
                        "— 무검증이지 통과가 아니다"), 0
    step0 = json.loads(step0_path.read_text(encoding="utf-8"))
    if not isinstance(step0, dict):
        raise ValueError("Step 0 산물의 최상위 값은 객체여야 함")
    base = layer_sweep.identity_terms(layer_sweep.vocabulary(step0))
    if not base:
        return "SKIP", "Step 0 어휘에서 식별 어휘가 서지 않았다 — 무검증이지 통과가 아니다", 0

    ungrounded, grounded, looked = [], 0, 0
    for a in claimed:
        hit_terms = None
        seen = set()
        for pr in a.get("probes") or []:
            coll = pr.get("collection")
            for h in pr.get("hits") or []:
                cid = h.get(ID_FIELD)
                if not coll or not cid or (coll, cid) in seen:
                    continue
                seen.add((coll, cid))
                looked += 1
                for body in corpus.bodies(coll, cid):
                    t = layer_sweep._identity_hit(body, base)
                    if t:
                        hit_terms = (cid, t)
                        break
                if hit_terms:
                    break
            if hit_terms:
                break
        if hit_terms:
            grounded += 1
        else:
            ungrounded.append((a.get("axis_id"), len(seen)))
    if ungrounded:
        detail = "; ".join(f"{ax} (hit {n}건 전부 미보유)" for ax, n in ungrounded[:4])
        return "FAIL", (f"회수 판정이 Step 0 식별 어휘로 지지되지 않는 축 {len(ungrounded)}건: "
                        f"{detail} — 어느 hit 본문에도 feature 어휘가 없으면 그 축은 회수가 "
                        f"아니라 결손이고, 원장에 실린 근거는 다른 주제의 chunk 다"), len(claimed)
    return "PASS", (f"회수 판정 {grounded}축 전부 본문 식별 어휘로 지지(Step 0 어휘 {len(base)}종 "
                    f"기준, 본문 조회 {looked}건)"), len(claimed)


# ---------------------------------------------------------------------------
# 제어 아티팩트 표 — 정의 주장을 corpus 로 되짚는다
# ---------------------------------------------------------------------------

def _field(payload: dict, dotted: str):
    node = payload
    for part in str(dotted or "").split("."):
        if not isinstance(node, dict):
            return None
        node = node.get(part)
    return node


def _site_confirms(corpus: Corpus, cid: str, name: str, kind_id: str, kd: dict) -> list:
    """chunkId의 payload에서 이름 정의를 확인한 (컬렉션, payload) 목록을 반환한다.

    종류별 resolution 선언에 따라 지정 필드의 정확 일치 또는 이름 패턴을 대조한다.
    필요하면 capability 멤버 정의와 resolution_fallback 필드도 확인한다.
    """
    out = []
    res = kd.get("resolution") or {}
    fb = kd.get("resolution_fallback") or {}
    rx = plan_doc.artifact_name_re(name, kind_id)
    for coll in corpus.by_length():
        for pl in corpus.points(coll, cid):
            ok = False
            val = _field(pl, str(res.get("field") or ""))
            if str(res.get("by")) == "exact_field":
                ok = isinstance(val, str) and val.strip() == name
                if res.get('member_field') and (pl.get('capability') or {}).get('source'):
                    ok = defines_member(pl, name)
            elif isinstance(val, str) and rx is not None and rx.search(val):
                ok = True
            if not ok and fb.get("field") and rx is not None:
                fv = _field(pl, str(fb.get("field")))
                ok = isinstance(fv, str) and bool(rx.search(fv))
            if ok:
                out.append((coll, pl))
    return out


def _site_is_declared_kind(coll: str, pl: dict, kd: dict) -> bool:
    """정의 위치가 해당 종류에 선언된 규격과 절 번호 접두사를 충족하는지 검사한다.

    규격 목록이 있으면 규격을 대조하고 해당 규격의 절 번호 접두사가 있으면
    그 접두사도 대조한다. 이름 형태만으로 아티팩트 종류를 추정하지 않는다.
    """
    site = kd.get("definition_site") or {}
    want = site.get("spec")
    specs = {str(x) for x in (want if isinstance(want, list) else [want]) if x}
    ck = planning_common.contract_kind_for_collection(coll)
    contract = (planning_common.load_axis_map().get("collection_contracts") or {}).get(ck) or {}
    sf = str(contract.get("spec_field") or "")
    spec = str(_field(pl, sf) or "") if sf else ""
    if specs and spec not in specs:
        return False
    prefixes = (kd.get("resolution") or {}).get("section_number_prefix") or {}
    pref = str(prefixes.get(spec) or "")
    if not pref:
        return True
    nf = str(contract.get("section_field") or "")
    return str(_field(pl, nf) or "").startswith(pref) if nf else False


def check_artifact_definitions(case_dir: Path, corpus: Corpus, *, doc=None) -> list:
    """아티팩트 표에 적힌 이름과 종류를 현재 corpus의 정의 위치와 대조한다.

    이름은 종류별로 선언된 payload 필드에서 확인하고 종류는 규격·절 번호 선언으로
    확인한다. 표의 단계와 아티팩트가 연결되는지는 별도의 판정 가능성 게이트가 검사한다.
    """
    n_body = "artifact.name_at_definition_site"
    n_kind = "artifact.kind_from_definition_site"
    kinds = plan_doc.artifact_kinds()
    plan = case_dir / plan_doc.PLAN_NAME
    if not kinds or not plan.is_file():
        return [(n_body, "blocking", "SKIP", "control_artifact_map 선언 또는 산출물 부재(SKIP)"),
                (n_kind, "blocking", "SKIP", "control_artifact_map 선언 또는 산출물 부재(SKIP)")]
    try:
        doc = plan_doc.Doc.load(plan) if doc is None else doc
    except (OSError, ValueError) as e:
        return [(n_body, "blocking", "FAIL", f"산출물을 열지 못함: {e}"),
                (n_kind, "blocking", "FAIL", f"산출물을 열지 못함: {e}")]
    cells = [c for e in plan_doc.artifact_tables(doc) for c in plan_doc.artifact_cells(e)]
    if not cells:
        return [(n_body, "blocking", "SKIP", "제어 아티팩트 표가 싣는 이름 0건(SKIP)"),
                (n_kind, "blocking", "SKIP", "제어 아티팩트 표가 싣는 이름 0건(SKIP)")]
    if not corpus.reachable:
        msg = f"corpus 에 닿지 못함({corpus.reason}) — 되짚지 못한 것은 통과가 아니다(SKIP)"
        return [(n_body, "blocking", "SKIP", msg), (n_kind, "blocking", "SKIP", msg)]

    unconfirmed, miskind, ok = [], [], 0
    for c in cells:
        kd = kinds[c["kind"]]
        hits = [h for cid in c["sites"]
                for h in _site_confirms(corpus, cid, c["name"], c["kind"], kd)]
        if not hits:
            unconfirmed.append((c["number"], c["kind"], c["name"], c["sites"][:2]))
            continue
        ok += 1
        if not any(_site_is_declared_kind(coll, pl, kd) for coll, pl in hits):
            miskind.append((c["number"], c["kind"], c["name"],
                            sorted({coll for coll, _pl in hits})[:2]))
    out = []
    out.append((n_body, "blocking", "FAIL" if unconfirmed else "PASS",
                f"정의 자리에서 확인되지 않는 이름 {len(unconfirmed)}건 / 칸 {len(cells)}건 — "
                + " · ".join(f"#{n} [{k}] `{nm}` ← {s}" for n, k, nm, s in unconfirmed[:5])
                + " — 원문에 없는 이름은 독자가 건너갈 다리를 끊는다" if unconfirmed
                else f"칸 {len(cells)}건 전부 선언된 정의 자리(제목 · 이름 자리 · 부모 IE 본문)"
                     f"에서 corpus 로 재확인"))
    out.append((n_kind, "blocking", "FAIL" if miskind else ("PASS" if ok else "SKIP"),
                f"종류가 선언된 정의 자리와 어긋난 이름 {len(miskind)}건 / 확인 {ok}건 — "
                + " · ".join(f"#{n} [{k}] `{nm}` → {s}" for n, k, nm, s in miskind[:5])
                + " — 종류는 생김새가 아니라 정의된 자리(spec · 절 번호 묶음)가 정한다" if miskind
                else (f"정의 자리가 확인된 {ok}건 전부 그 종류의 선언된 spec · 절 번호 묶음에 실림"
                      if ok else "정의 자리가 확인된 칸 0건 — 대조 대상 0건은 통과가 아니다(SKIP)")))
    return out


def _body_cache(log: dict) -> tuple:
    """(본문 사전, 부재 사유)를 돌려준다. 읽기·형식 오류는 호출자에게 전달한다."""
    case_id = str(log.get("case_id") or "")
    if not case_id:
        return {}, "로그에 케이스 id 가 없어 본문 사전을 찾지 못했다"
    path = planning_common.log_dir_ro(case_id) / planning_common.BODIES_NAME
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if path.is_symlink():
            raise
        return {}, f"본문 사전이 케이스 로그에 없다 ({path})"
    if not isinstance(raw, dict):
        raise ValueError("본문 사전의 최상위 값은 객체여야 함")
    src = raw.get("bodies") if isinstance(raw, dict) and "bodies" in raw else raw
    if not isinstance(src, dict):
        raise ValueError("본문 사전의 bodies는 객체여야 함")
    for value in src.values():
        if not isinstance(value, (str, dict, list)) or (
                isinstance(value, list) and any(not isinstance(item, dict) for item in value)):
            raise ValueError("본문 사전 항목은 문자열·객체·객체 배열이어야 함")
        entries = planning_common.body_entries(value)
        for entry in entries:
            for key in ("collection", "body", "text", "content"):
                if key in entry and not isinstance(entry[key], str):
                    raise ValueError(f"본문 사전 항목의 {key}는 문자열이어야 함")
    if not src:
        return {}, "본문 사전이 비었다"
    return src, ""


def _mismatch_shape(entry, held: str, live: list, corpus: "Corpus", cid: str) -> str:
    """보관한 본문과 회수 기록 컬렉션 본문의 불일치 유형을 반환한다.

    보관한 본문이 별도 명시 컬렉션의 전체 본문과 일치하면 출처 불일치로 설명한다.
    나머지는 회수 기록 본문의 접두사인지에 따라 부분 본문과 다른 본문으로 구분한다."""
    lens = "·".join(str(len(b)) for b in live)
    coll = planning_common.body_collection(entry)
    if coll:
        try:
            at = {_norm(b) for b in corpus.bodies(coll, cid) if b}
        except Exception:                            # noqa: BLE001
            at = set()
        if _norm(held) in at:
            return (f"회수 기록이 이름하지 않는 자리 {coll} 의 본문 전량 · "
                    f"기록 {len(held)}자 / 회수 기록 자리 {lens}자")
    cut = any(_norm(b).startswith(_norm(held)) for b in live)
    return (f"{'앞부분만 실렸다' if cut else '다른 글이다'} · "
            f"기록 {len(held)}자 / 회수 기록 자리 {lens}자")


def _receipted_cache_bytes(log: dict, cid: str, colls: list, entries: list,
                          live_by_collection: dict) -> bytes | None:
    """조회 기록과 현재 corpus에 일치하는 유일한 보관 본문의 바이트를 반환한다.

    조회 기록 컬렉션이 하나이고 해당 컬렉션의 보관 본문도 하나여야 한다.
    현재 corpus의 본문과 UTF-8 바이트가 같아야 하며 evidence_bindings에 해당
    chunkId가 있으면 컬렉션과 SHA도 대조한다. 조건을 충족하지 않으면 None이다.
    """
    if len(colls) != 1:
        return None
    selected = [entry for entry in entries
                if planning_common.body_collection(entry) == colls[0]]
    if len(selected) != 1:
        return None
    held = planning_common.body_text(selected[0])
    if not held:
        return None
    try:
        raw = held.encode("utf-8")
        if not any(raw == body.encode("utf-8")
                   for body in live_by_collection.get(colls[0], [])):
            return None
    except UnicodeError:
        return None
    bindings = log.get("evidence_bindings", {})
    if not isinstance(bindings, dict):
        return None
    if cid in bindings:
        binding = bindings[cid]
        if (not isinstance(binding, dict)
                or set(binding) != {"collection", "body_sha256"}
                or binding["collection"] != colls[0]
                or not isinstance(binding["body_sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", binding["body_sha256"])
                or hashlib.sha256(raw).hexdigest() != binding["body_sha256"]):
            return None
    return raw


def check_body_cache_receipted(log: dict, cited: list, corpus: Corpus) -> tuple:
    """인용별 보관 본문과 (컬렉션, chunkId) 회수 기록의 본문을 대조한다.

    명시 컬렉션과 본문을 함께 대조해 같은 chunkId를 가진 컬렉션 사이의 혼동을 검사한다.
    본문 사전이 없으면 SKIP, 읽기·형식 오류이면 FAIL을 반환한다."""
    name = "span.body_cache_receipted"
    try:
        src, why = _body_cache(log)
    except (OSError, ValueError) as exc:
        return (name, "blocking", "FAIL", f"본문 사전을 읽거나 해석하지 못함: {exc}")
    if why:
        return (name, "blocking", "SKIP", f"{why} — 무검증이지 통과가 아니다")
    receipts = _receipts(log)
    mismatched: list = []
    stray: list = []
    checked = 0
    for cid in sorted({str(c) for c in cited}):
        colls = sorted(receipts.get(cid) or [])
        entries = planning_common.body_entries(src.get(cid))
        if not colls:
            continue
        live_by_collection = {coll: [b for b in corpus.bodies(coll, cid) if b] for coll in colls}
        live = [b for values in live_by_collection.values() for b in values]
        if not live:
            continue
        checked += 1
        if not entries:
            mismatched.append(f"{cid}(인용한 본문이 사전에 없음)")
            continue
        duplicate_source = _receipted_cache_bytes(log, cid, colls, entries,
                                                 live_by_collection)
        for e in entries:
            named = planning_common.body_collection(e)
            if named and named not in colls:
                if duplicate_source is not None and named in corpus.live:
                    try:
                        if planning_common.body_text(e).encode("utf-8") == duplicate_source:
                            continue
                    except UnicodeError:
                        pass
                stray.append(f"{cid}(기록 {named} / 회수 기록 {', '.join(colls)})")
                continue
            # A named cache entry is compared to its own collection, never the union.
            if not named and len(colls) > 1:
                mismatched.append(f"{cid}(multiple collections require an explicit source)")
                continue
            candidates = live_by_collection.get(named or colls[0], [])
            held = planning_common.body_text(e)
            if not held:
                mismatched.append(f"{cid}(보관한 본문이 비어 있음)")
                continue
            if _norm(held) in {_norm(b) for b in candidates}:
                continue
            mismatched.append(f"{cid}({_mismatch_shape(e, held, candidates, corpus, cid)})")

    if not checked:
        return (name, "blocking", "SKIP", "회수 기록과 본문이 함께 서는 인용 0건 — 판정 대상이 "
                                          "없다(무검증이지 통과가 아니다)")
    if mismatched or stray:
        bits = []
        if mismatched:
            bits.append(f"회수 기록 자리의 본문과 다른 본문을 들고 있는 인용 {len(mismatched)}건: "
                        + "; ".join(mismatched[:3]) + (" …" if len(mismatched) > 3 else ""))
        if stray:
            bits.append(f"회수 기록이 이름하지 않는 컬렉션에서 떴다고 적힌 본문 {len(stray)}건: "
                        + "; ".join(stray[:3]) + (" …" if len(stray) > 3 else ""))
        return (name, "blocking", "FAIL", " · ".join(bits) + " — 산문과 원장은 이 본문에서 뜨므로, "
                "회수 기록이 가리키는 글과 다르면 되짚는 사람이 보는 것과 생성기가 본 것이 갈린다")
    return (name, "blocking", "PASS", f"인용 {checked}건 전부 케이스가 들고 있는 본문이 회수 기록 "
                                      f"자리의 본문 그대로다")


def _case_rows(case_dir: Path, corpus: Corpus, *, log=None) -> list:
    out: list = []
    ledger = case_dir / LEDGER_NAME
    if not ledger.is_file():
        return [("artifact.ledger", "blocking", "FAIL", f"원장 부재: {_rel(ledger)}")]
    log = _read_case_log(case_dir) if log is None else log
    try:
        ledger_text = ledger.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return [("artifact.ledger", "blocking", "FAIL", f"원장을 읽지 못함: {exc}")]
    rows, found, contracts = _ledger_rows(ledger_text)
    empty = [n for n, c in found.items() if not c]
    out.append(("artifact.ledger_tables", "advisory", "FAIL" if empty else "PASS",
                f"선언된 표 {len(contracts)}종 중 원장에서 못 찾은 표: {', '.join(empty)} "
                f"— 열 이름이 어긋나면 그 표는 검사되지 않는다" if empty
                else f"선언된 표 {len(contracts)}종 전부 원장에서 실재 "
                     f"({', '.join(f'{n} {c}개' for n, c in found.items())}) · 인용 행 {len(rows)}건"))

    plan = case_dir / plan_doc.PLAN_NAME
    if not plan.is_file():
        out.append(("artifact.plan_doc", "blocking", "FAIL", f"본문 부재: {_rel(plan)}"))
        return out
    else:
        try:
            doc = plan_doc.Doc.load(plan)
        except (OSError, ValueError) as exc:
            return out + [("artifact.plan_doc", "blocking", "FAIL", f"본문을 읽지 못함: {exc}")]
        led_ids = _ledger_ids(rows)
        plan_text = doc.text
        cites = _body_citations(plan_text)
        pointers = _pointer_citations(plan_text)
        seats = ", ".join(str(c) for c in plan_doc.body_citation()["columns"])
        orphan = sorted({(c, w) for c, _l, w in cites if c not in led_ids})
        if not cites:
            out.append(("span.body_citations_in_ledger", "blocking", "FAIL",
                        f"본문에서 추출한 인용 0건 — 선언된 자리(표 열 {seats} · 행위 항목 꼬리)에서 "
                        f"한 건도 뜨지 못했다. 렌더러와 선언이 어긋났다는 뜻이고, 0건은 위반 "
                        f"없음과 구분되지 않는다"))
        elif orphan:
            out.append(("span.body_citations_in_ledger", "blocking", "FAIL",
                        f"원장에 행이 없는 본문 인용 {len(orphan)}건: "
                        f"{'; '.join(f'{c} ({w})' for c, w in orphan[:3])}"
                        f"{' …' if len(orphan) > 3 else ''} — 본문은 근거를 들었는데 독자가 "
                        f"되짚을 원장 행이 없다. 원장은 회수 기록에 있는 인용만 싣기 때문에, "
                        f"이 상태는 회수하지 않은 근거를 본문이 든 것이다"))
        else:
            out.append(("span.body_citations_in_ledger", "blocking", "PASS",
                        f"본문 인용 {len(cites)}자리 / chunkId {len({c for c, _l, _w in cites})}종 "
                        f"전부 원장에 행이 있다(원장 id {len(led_ids)}종 기준)"))

        # 근거 인용과 원장 행을 요구하지 않는 정의 위치 참조를 모두 수집한다.
        # 각 chunkId가 회수 기록에도 있는지 별도로 대조한다.
        rec = _receipts(log)
        allc = [(c, w) for c, _l, w in cites] + [(c, w) for c, _l, w in pointers]
        unrec = sorted({(c, w) for c, w in allc if c not in rec})
        chans = [k for k in ("axes", "bounds_probes", "definition_sites", "cross_layer_joins")
                 if log.get(k)]
        if not allc:
            out.append(("span.body_citations_recorded", "blocking", "FAIL",
                        "본문에서 추출한 인용 0건 — 근거 자리도 가리키는 자리도 한 건이 없다. "
                        "선언과 렌더러가 어긋났다는 뜻이고, 0건은 위반 없음과 구분되지 않는다"))
        elif unrec:
            out.append(("span.body_citations_recorded", "blocking", "FAIL",
                        f"회수 기록에 없는 본문 인용 {len(unrec)}건: "
                        f"{'; '.join(f'{c} ({w})' for c, w in unrec[:3])}"
                        f"{' …' if len(unrec) > 3 else ''} — 독자가 따라갈 수 있는 인용인데 "
                        f"우리가 그 자리를 물어 왔다는 기록이 없다. 회수 채널이 기록에서 빠졌거나"
                        f"(현재 실린 채널: {', '.join(chans) or '없음'}) 본문이 회수 밖 chunk 를 "
                        f"든 것이다"))
        else:
            out.append(("span.body_citations_recorded", "blocking", "PASS",
                        f"본문 인용 {len(allc)}자리(근거 {len(cites)} · 가리키는 자리 "
                        f"{len(pointers)}) 전부 회수 기록 안 — 기록 chunkId {len(rec)}종 기준"))

    # 원장 행이 없어도 제약 표 검사를 실행하도록 아래의 조기 반환 전에 호출한다.
    # 식별자 되짚기와 상수 정의 되짚기는 기록 모양이 달라 같은 이름을 같은 칸에 담을 수 없다.
    bcache: dict = {}
    scache: dict = {}
    out.append(check_bounds_not_recovered(case_dir, log, corpus, bcache, doc=doc))
    out.append(check_bounds_symbolic(case_dir, log, corpus, bcache, doc=doc))
    out.append(check_bounds_numeric_grounded(case_dir, log, corpus, scache, doc=doc))

    if not condition_contract_declared(contracts):
        out.append(("ledger.condition_in_tree", "blocking", "FAIL",
                    f"원장 표 계약 {len(contracts)}종 어디에도 조건 열이 선언되지 않았다 — 선언이 "
                    "없으면 검사 대상이 0건이 되고, 0건은 위반 없음과 구분되지 않는다"))
    elif not rows or not corpus.reachable:
        out.append(("ledger.condition_in_tree", "blocking", "SKIP",
                    "인용 행 0건 — 되짚을 대상 없음" if not rows else
                    f"corpus 에 닿지 못해 되짚지 못했다 ({corpus.reason}) — 무검증이지 통과가 아니다"))
    if not rows or not corpus.reachable:
        out.append(("span.body_cache_receipted", "blocking", "SKIP",
                    "인용 행 0건 — 되짚을 대상 없음" if not rows else
                    f"corpus 에 닿지 못해 되짚지 못했다 ({corpus.reason}) — 무검증이지 통과가 아니다"))
    if not rows:
        out.append(("ledger.span_in_body", "blocking", "SKIP", "인용 행 0건 — 되짚을 대상 없음"))
        return out
    if not corpus.reachable:
        out.append(("ledger.span_in_body", "blocking", "SKIP",
                    f"corpus 에 닿지 못해 되짚지 못했다 ({corpus.reason}) — 무검증이지 통과가 아니다"))
        return out

    receipts = _receipts(log)
    live_long = corpus.by_length()
    placeholders = {_norm(v) for v in plan_doc.ledger_placeholder().values()}

    unresolved: list = []
    missing: list = []
    not_in_body: list = []
    ambiguous: list = []
    cond_bad: list = []
    cited: list = []
    dest_dropped: list = []
    n_dest_absent = 0
    checked = present = n_tree = 0
    try:
        dest_absent = str(plan_doc.ledger_destination().get("absent") or "")
    except KeyError:
        dest_absent = ""

    for name, spec, row, line in rows:
        cid = _cell(row, spec.get("id_column")).strip("`").strip()
        if not cid:
            continue
        span = _cell(row, spec.get("span_column"))
        loc = _cell(row, spec.get("location_column"))
        colls = sorted(receipts.get(cid) or [])
        if not colls:
            hit = next((c for c in live_long if c in loc), "")
            colls = [hit] if hit else []
        if not colls:
            unresolved.append((name, cid, loc[:50] or "-"))
            continue
        bodies: list = []
        for coll in colls:
            pts = corpus.points(coll, cid)
            if len(pts) > 1:
                ambiguous.append((coll, cid, len(pts)))
            bodies += corpus.bodies(coll, cid)
        if not bodies:
            missing.append((name, cid, ", ".join(colls)))
            continue
        present += 1
        cited.append(cid)
        cond_col = spec.get("condition_column")
        if cond_col:
            cond = _cell(row, cond_col)
            is_ph = (not cond) or _norm(cond) in placeholders
            stale = "" if is_ph else _retired_placeholder(cond)
            treed = [b for b in bodies if any(d is not None for d in plan_doc.tree_depths(b))]
            if treed:
                n_tree += 1
                why = (_placeholder_flaw(cond, span, treed) if is_ph
                       else stale or _condition_flaw(cond, treed))
                if why:
                    cond_bad.append((name, cid, why))
            elif not is_ph:
                cond_bad.append((name, cid, stale or
                                 "본문에 규범 조건 트리가 없는데 조건이 실렸다"))
        # 위치 칸이 부재 표기이면 선언된 목적지 후보 필드도 비어 있어야 한다.
        # payload에 위치 값이 있으면 렌더링에서 누락된 것으로 보고한다.
        if dest_absent and dest_absent in loc.replace("/", " ").split():
            n_dest_absent += 1
            for coll in colls:
                found = ""
                for pt in corpus.points(coll, cid):
                    kind, val = plan_doc.destination_of(pt.get("payload") or {})
                    if val:
                        found = f"{kind}={val}"
                        break
                if found:
                    dest_dropped.append((name, cid, found[:60]))
                    break
        if not span or _norm(span) in placeholders:
            continue
        checked += 1
        if not any(_norm(span) in _norm(b) for b in bodies):
            not_in_body.append((name, cid, span[:60]))

    def _some(items, n=3):
        return "; ".join(str(x) for x in items[:n]) + (" …" if len(items) > n else "")

    out.append(("ledger.receipt_resolvable", "blocking", "FAIL" if unresolved else "PASS",
                f"컬렉션을 짚지 못한 인용 {len(unresolved)}건: {_some(unresolved)} — 로그 회수 기록에도"
                f" 없고 위치 칸으로도 풀리지 않으면 독자가 되짚을 길이 없다" if unresolved
                else f"인용 {len(rows)}행 전부 컬렉션 해소(로그 회수 기록 {len(receipts)}건 기준)"))
    out.append(("ledger.chunk_present", "blocking", "FAIL" if missing else "PASS",
                f"corpus 에서 못 찾은 chunkId {len(missing)}건: {_some(missing)}" if missing
                else f"인용된 chunk {present}건 전부 corpus 에 실재"))
    out.append(("ledger.span_in_body", "blocking", "FAIL" if not_in_body else "PASS",
                f"본문에서 못 찾은 인용 {len(not_in_body)}건: {_some(not_in_body)} — 메타데이터를"
                f" span 으로 올렸거나 지어낸 인용이다" if not_in_body
                else f"인용 {checked}건 전부 해당 chunk 본문에서 그대로 재확인"
                     f"(인용 없는 행 {len(rows) - checked}건은 대상 밖)"))
    if not dest_absent:
        out.append(("ledger.destination_earned", "blocking", "SKIP",
                    "evidence_ledger.destination.absent 미선언 — 대조 불가(SKIP)"))
    elif not n_dest_absent:
        out.append(("ledger.destination_earned", "blocking", "PASS",
                    f"인용 {present}행 중 위치를 `{dest_absent}` 로 적은 행 0건 — "
                    f"되짚을 자리를 비운 칸이 없다"))
    else:
        out.append(("ledger.destination_earned", "blocking",
                    "FAIL" if dest_dropped else "PASS",
                    (f"자리가 있는데 비운 칸 {len(dest_dropped)}/{n_dest_absent}행: "
                     f"{_some(dest_dropped)} — payload 가 자리를 들고 있는데 위치 칸이 "
                     f"`{dest_absent}` 다. 독자는 회수 결함을 문서의 성질로 읽고, 원문을 "
                     f"열라는 지시만 받은 채 어디를 열지 모른다")
                    if dest_dropped else
                    f"위치를 `{dest_absent}` 로 적은 {n_dest_absent}행 전부 payload 의 "
                    f"목적지 후보 키가 실제로 비어 있다(선택 순서 "
                    f"{[str(x.get('key')) for x in plan_doc.ledger_destination().get('ladder') or []]} "
                    f"전수 대조)"))
    if condition_contract_declared(contracts):
        if cond_bad:
            cond_row = ("FAIL", f"조건 회수 기록이 성립하지 않는 행 {len(cond_bad)}건: "
                                f"{_some(cond_bad)} — 규범 절은 조건 트리 앞에 소개 서술문을 두므로, "
                                "그 서술문만 추출한 회수 기록은 주제가 겹친다는 것만 보이고 행이 주장하는 "
                                "조건부 동작은 보이지 않는다")
        elif n_tree:
            cond_row = ("PASS", f"조건 트리를 가진 인용 {n_tree}행 전부 조건 원문·조상 깊이 검사 또는 "
                                f"허용된 cut_tree 자리표 검사를 통과했다(트리 없는 행은 자리표로 구분)")
        else:
            cond_row = ("SKIP", f"인용 {present}행 중 규범 조건 트리를 가진 본문 0건 — 판정 대상이 "
                                "없다(무검증이지 통과가 아니다)")
        out.append(("ledger.condition_in_tree", "blocking") + cond_row)
    out.append(check_body_cache_receipted(log, cited, corpus))
    out.extend(check_artifact_definitions(case_dir, corpus, doc=doc))
    try:
        v_status, v_msg, _ = _verdict_grounding(log, corpus)
    except (OSError, ValueError, TypeError) as exc:
        v_status, v_msg = "FAIL", f"Step 0 판정 근거를 읽거나 해석하지 못함: {exc}"
    out.append(("axis.verdict_grounded", "blocking", v_status, v_msg))
    uniq = sorted(set(ambiguous))
    out.append(("corpus.chunk_id_unique", "advisory", "FAIL" if uniq else "PASS",
                f"한 컬렉션 안에서 chunkId 가 유일하지 않은 인용 {len(uniq)}건: {_some(uniq)} "
                f"— 되짚기가 여러 점으로 갈린다(적재 쪽 성질이라 케이스 결함으로 세지 않는다)"
                if uniq else f"인용된 chunkId {present}건 전부 컬렉션 안에서 유일"))
    return out


class BoundsProbeError(RuntimeError):
    """제약값 조회 일부가 실패해 전체 조회 결과를 기준으로 판정할 수 없는 경우."""


def _complete_bounds_probe(rec: dict) -> dict:
    errors = rec.get("errors") or []
    if errors:
        sample = "; ".join(f"{e.get('collection')}/{e.get('query')}({e.get('error')})"
                           for e in errors[:3])
        raise BoundsProbeError(f"제약 되짚기 조회 실패 {len(errors)}건: {sample}")
    return rec


def check_case(case_dir: Path, corpus: Corpus) -> list:
    """한 케이스의 판정 행을 반환한다.

    로그의 모든 컬렉션에 응답을 확인하고 인용·값을 검사한다. 해당 케이스가 사용한
    조회에서 실패가 있으면 다른 판정을 SKIP으로 보류하고
    corpus.retrieval_complete를 blocking FAIL로 보고한다."""
    mark = corpus.fail_mark()
    try:
        log = _read_case_log(case_dir)
        collections = _receipt_collections(case_dir, log=log)
    except (OSError, ValueError) as exc:
        return [("artifact.ledger", "blocking", "FAIL", f"회수 기록을 읽거나 해석하지 못함: {exc}")]
    if not corpus.reachable:
        return [("corpus.retrieval_complete", "blocking", "FAIL",
                 f"corpus 에 닿지 못해 되짚지 못함: {corpus.reason} — 회수 응답을 확인해야 판정할 수 있다")]
    for coll in collections:
        corpus.reach(coll)
    try:
        rows = _case_rows(case_dir, corpus, log=log)
    except BoundsProbeError as exc:
        return [("corpus.retrieval_complete", "blocking", "FAIL",
                 f"{exc} — 일부 응답은 전체 파티션의 부재를 증명하지 않는다. "
                 "회수가 불완전한 실행은 산출물을 판정하지 않는다")]
    bad = corpus.failures_since(mark)
    if not bad:
        rows.append(("corpus.retrieval_complete", "blocking", "PASS",
                     f"corpus 회수 왕복 {corpus.round_trips()}자리 + 기록이 이름한 컬렉션 "
                     f"{len(collections)}종 전부 응답 — 판정이 선 근거가 "
                     f"온전하다"))
        return rows
    held = [(n, t, s, d) if s == "SKIP" else
            (n, t, "SKIP", f"회수 실패가 낀 실행이라 판정하지 않는다(원래 판정 {s}) "
                           f"— 무검증이지 통과가 아니다")
            for n, t, s, d in rows]
    sample = "; ".join(f"{c}/{i}({why})" for (c, i), why in bad[:3])
    held.append(("corpus.retrieval_complete", "blocking", "FAIL",
                 f"corpus 회수 실패 {len(bad)}건: {sample}{' …' if len(bad) > 3 else ''} — 실패를 "
                 f"'그 자리에 없다' 로 읽으면 판정 대상이 조용히 줄어 남은 것만으로 통과가 선다. "
                 f"이 실행은 판정이 아니다"))
    return held

# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

# 각 하위 디렉토리에서 계약 파일이 발견되면 해당 디렉토리를 케이스로 반환한다.
# 계약 파일이 없으면 더 하위의 케이스를 찾고, 그곳에도 없으면 해당 하위 디렉토리를 반환한다.
# 필수 파일이 누락된 디렉토리도 게이트가 검사하도록 유지한다.
_walk_cases = planning_common.walk_case_dirs

def iter_cases(case_dir: str | None) -> list:
    if case_dir:
        return [Path(case_dir).resolve()]
    if not CASES_ROOT.is_dir():
        return []
    return _walk_cases(CASES_ROOT)


def adjudicated(case_rows: list) -> int:
    return sum(1 for check, tier, status, _ in case_rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


# ---------------------------------------------------------------------------
# 검사 — 제약 표 수치를 현재 corpus의 인용 범위와 대조
# ---------------------------------------------------------------------------

def _sweep_collections(log: dict) -> list:
    """해당 케이스의 axes.probes에 조회 대상으로 기록된 컬렉션을 반환한다."""
    out = {str(pr.get("collection")) for ax in (log.get("axes") or [])
           for pr in (ax.get("probes") or []) if pr.get("collection")}
    return sorted(out)


def _bounds_doc(case_dir: Path, *, doc=None) -> tuple:
    if doc is not None:
        return doc, plan_doc.axis_heads(doc)
    plan = case_dir / plan_doc.PLAN_NAME
    if not plan.is_file():
        return None, []
    doc = plan_doc.Doc.load(plan)
    return doc, plan_doc.axis_heads(doc)


def _probe_ranges(ident: str, colls: list, cache: dict) -> dict:
    if ident not in cache:
        cache[ident] = bounds_probe.probe_identifier(ident, colls)
    return _complete_bounds_probe(cache[ident])


def check_bounds_not_recovered(case_dir: Path, log: dict, corpus: Corpus, cache: dict, *, doc=None) -> tuple:
    """근거 미회수로 표시한 제약값을 현재 corpus에서 다시 조회해 대조한다.

    발행 전 대조가 사용한 파일 대신 실제 조회 결과를 사용한다.
    표준의 규정 부재와 corpus에서 회수하지 못한 상태는 구분한다."""
    name = "bounds.not_recovered_absent"
    _, _, dom = plan_doc.bounds_table_cfg()
    nr = dom.get("not_recovered", "")
    if not nr:
        return (name, "blocking", "SKIP", "cell_domain.not_recovered 선언 없음 — 대조 불가(SKIP)")
    doc, heads = _bounds_doc(case_dir, doc=doc)
    if doc is None:
        return (name, "blocking", "SKIP", f"{plan_doc.PLAN_NAME} 부재 — 대조 불가(SKIP)")
    claims = plan_doc.bounds_claims(doc, heads, [nr])
    if not claims:
        return (name, "blocking", "SKIP", f"'{nr}' 를 주장한 행 0건 — 대조 대상 없음(SKIP)")
    if not corpus.reachable:
        return (name, "blocking", "SKIP",
                f"corpus 에 닿지 못해 되짚지 못했다 ({corpus.reason}) — 무검증이지 통과가 아니다")
    colls = _sweep_collections(log)
    if not colls:
        return (name, "blocking", "SKIP",
                f"{LOG_NAME} 에 뒤진 파티션 기록 없음 — 어디를 다시 물어야 하는지 모른다(SKIP)")
    bad, checked = [], 0
    for c in claims:
        ids = plan_doc.bounds_identifiers(c["item"])
        for i in ids:
            checked += 1
            rec = _probe_ranges(i, colls, cache)
            if rec["ranges"]:
                near = min(rec["ranges"], key=lambda r: r["distance"])
                bad.append((c, i, f"corpus 에 값 범위가 있다 — {near['raw'][:60]} "
                                  f"({near['chunk_id']})"))
    if bad:
        return (name, "blocking", "FAIL",
                f"'{nr}' 를 적었으나 지금 물으면 나오는 칸 {len(bad)}건 / 되짚은 표기 {checked}건 — "
                + " · ".join(f"{c['line']}행 `{c['axis_id']}` `{i}` ({w})"
                             for c, i, w in bad[:4])
                + (" …" if len(bad) > 4 else ""))
    return (name, "blocking", "PASS",
            f"'{nr}' 주장 {len(claims)}행의 표기 {checked}건을 파티션 {len(colls)}곳에 "
            f"다시 물어 전부 값 범위 없음")


def check_bounds_symbolic(case_dir: Path, log: dict, corpus: Corpus, cache: dict, *, doc=None) -> tuple:
    """상수 이름으로 남긴 제약값의 정의가 현재 corpus에 있는지 조회한다.

    정의 형식은 `constant_definition_forms`에서 읽는다.
    범위의 끝으로 사용된 상수 참조와 상수 정의를 구분한다."""
    name = "bounds.symbolic_out_of_corpus"
    _, bcols, dom = plan_doc.bounds_table_cfg()
    forms = set(plan_doc.constant_definition_forms())
    lits = {v for k, v in dom.items() if k not in plan_doc.cell_domain_form_res() and v}
    if not forms or not bcols:
        return (name, "blocking", "SKIP",
                "constant_definition_forms / bound_columns 선언 없음 — 대조 불가(SKIP)")
    doc, heads = _bounds_doc(case_dir, doc=doc)
    if doc is None:
        return (name, "blocking", "SKIP", f"{plan_doc.PLAN_NAME} 부재 — 대조 불가(SKIP)")
    syms = []
    for c in _all_bounds_rows(doc, heads):
        for col, v in c["cells"].items():
            if v and v not in lits and plan_doc.is_symbolic_bound(v):
                syms.append((c, col, v))
    if not syms:
        return (name, "blocking", "SKIP", "상수 이름을 적은 칸 0건 — 대조 대상 없음(SKIP)")
    if not corpus.reachable:
        return (name, "blocking", "SKIP",
                f"corpus 에 닿지 못해 되짚지 못했다 ({corpus.reason}) — 무검증이지 통과가 아니다")
    colls = _sweep_collections(log)
    if not colls:
        return (name, "blocking", "SKIP",
                f"{LOG_NAME} 에 뒤진 파티션 기록 없음 — 어디를 다시 물어야 하는지 모른다(SKIP)")
    bad = []
    for c, col, v in syms:
        rec = _probe_ranges(v, colls, cache)
        defs = [r for r in rec["ranges"] if r["form"] in forms]
        if defs:
            bad.append((c, col, v, f"정의가 corpus 에 있다 — {defs[0]['raw'][:40]} "
                                   f"({defs[0]['chunk_id']})"))
    if bad:
        return (name, "blocking", "FAIL",
                f"코퍼스 밖이라 적었으나 정의가 있는 상수 {len(bad)}건 / {len(syms)}건 — "
                + " · ".join(f"{c['line']}행 `{c['axis_id']}` {col}=`{v}` ({w})"
                             for c, col, v, w in bad[:4]))
    return (name, "blocking", "PASS",
            f"상수 이름 {len({v for _c, _col, v in syms})}종을 파티션 {len(colls)}곳에 "
            f"다시 물어 전부 정의 부재 (값 칸 {len(syms)}건)")


def _pool_numbers(raw: str, colls: list, cache: dict, form: str | None = None) -> set:
    """값 범위에서 수치를 추출하고 허용된 상수 참조를 정의값으로 해석한다.

    먼저 범위·열거 구분자로 나눠 식별자 이름의 release 번호가 수치로 추출되는
    것을 방지한다. symbol_reference_forms가 비어 있거나 형식이 없으면 상수
    조회를 허용하고, 그 외에는 선언된 형식에서만 조회한다. 참조 형식 목록이
    있는 경우 그 밖의 열거값 이름은 상수로 조회하지 않는다.
    """
    refs = plan_doc.symbol_reference_forms()
    resolvable = (form is None) or (not refs) or (str(form) in refs)
    out: set = set()
    for tok in re.split(r"\.\.|,", str(raw or "")):
        tok = tok.strip()
        if not tok:
            continue
        if resolvable and plan_doc.is_symbolic_bound(tok):
            rec = _complete_bounds_probe(bounds_probe.resolve_symbol(tok, colls, cache))
            for d in rec.get("definitions") or []:
                out |= {float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", str(d.get("raw") or ""))}
            continue
        out |= {float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", tok)}
    return out


def _cited_pool(row: dict, ids: list, colls: list, receipts: dict, corpus: Corpus,
                cache: dict) -> set:
    """제약 행의 근거에서 추출한 수치 집합을 반환한다.

    필드에 연결된 선언이 있으면 그 선언을 사용하고 산문 범위는 함께 넣지 않는다.
    같은 추출 함수를 반증 픽스처에서도 사용해 대조 대상을 일치시킨다."""
    pool: set = set()
    for cid in _cell_ids(row["evidence"]):
        for coll in sorted(receipts.get(cid) or []):
            for body in corpus.bodies(coll, cid):
                for i in ids:
                    g = plan_doc.grounding_ranges(i, body)
                    if g["attached"]:
                        for d in g["attached"]:
                            pool |= _pool_numbers(d["raw"], colls, cache, d.get("form"))
                    else:
                        for raw in g["prose"]:
                            pool |= _pool_numbers(raw, colls, cache)
    return pool


def check_bounds_numeric_grounded(case_dir: Path, log: dict, corpus: Corpus, cache: dict, *, doc=None) -> tuple:
    """상한·하한 칸의 수치가 해당 행의 인용 근거에서 추출한 값에 포함되는지 검사한다.

    같은 필드 이름이 다른 부모 IE에서 서로 다른 범위를 가질 수 있으므로
    corpus 전체의 숫자 존재 여부 대신 해당 행이 인용한 위치와 대조한다.
    표준 표기가 없거나 인용 근거에서 범위를 추출하지 못한 행은 미대조로 집계한다.
    """
    name = "bounds.numeric_in_cited_evidence"
    cols, bcols, dom = plan_doc.bounds_table_cfg()
    vform = plan_doc.grounding_value_form_re()
    ev_col = plan_doc.bounds_evidence_column()
    if not cols or not bcols:
        return (name, "blocking", "SKIP", "constraint_bounds.table 열 선언 없음 — 대조 불가(SKIP)")
    if vform is None or not ev_col:
        return (name, "blocking", "SKIP",
                "table.grounding_value_form / evidence_column 선언 없음 — "
                "무엇을 어느 칸에 대고 되짚을지 모른다(SKIP)")
    doc, heads = _bounds_doc(case_dir, doc=doc)
    if doc is None:
        return (name, "blocking", "SKIP", f"{plan_doc.PLAN_NAME} 부재 — 대조 불가(SKIP)")
    rows = _all_bounds_rows(doc, heads)
    if not rows:
        return (name, "blocking", "SKIP", "제약 행 0건 — 대조 대상 없음(SKIP)")
    if not corpus.reachable:
        return (name, "blocking", "SKIP",
                f"corpus 에 닿지 못해 되짚지 못했다 ({corpus.reason}) — 무검증이지 통과가 아니다")
    colls = _sweep_collections(log)
    receipts = _receipts(log)
    checked, unadj, bad = 0, [], []
    for r in rows:
        vals = {c: v for c, v in r["cells"].items() if vform.fullmatch(v)}
        if not vals:
            continue
        ids = plan_doc.bounds_identifiers(r["item"])
        if not ids:
            unadj.append((r, "항목이 표준 표기를 달지 않았다"))
            continue
        pool = _cited_pool(r, ids, colls, receipts, corpus, cache)
        if not pool:
            unadj.append((r, f"인용한 자리가 `{ids[0]}` 에 값 범위를 달지 않았다"))
            continue
        checked += 1
        miss = [f"{c}=\"{v}\"" for c, v in vals.items() if float(v) not in pool]
        if miss:
            bad.append((r, miss, sorted(pool)))
    if bad:
        return (name, "blocking", "FAIL",
                f"인용한 자리의 값 범위에 없는 수 {len(bad)}행 / 되짚은 {checked}행 — "
                + " · ".join(
                    f"{r['line']}행 `{r['axis_id']}` {' '.join(m)} (그 자리의 범위: "
                    + ",".join(f"{x:g}" for x in pl[:6]) + ")"
                    for r, m, pl in bad[:3])
                + (" …" if len(bad) > 3 else ""))
    # 수치 칸이 없는 행은 대조 완료·미대조 행과 구분해 개수를 보고한다.
    noval = len(rows) - checked - len(unadj)
    if not checked:
        return (name, "blocking", "SKIP",
                f"되짚을 수 있는 행 0건 (미대조 {len(unadj)}행 · 수치 칸 없는 행 {noval}행) "
                f"— 대조 대상 없음(SKIP)")
    detail = f"수치를 적은 {checked}행의 양끝을 그 행이 인용한 자리에 대고 되짚어 전부 일치"
    if unadj:
        detail += (f" — 되짚지 못한 {len(unadj)}행은 판정 밖이다 "
                   f"(예: {unadj[0][0]['line']}행 {unadj[0][1]})")
    if noval:
        detail += f" · 값 칸에 수치가 없는 {noval}행은 되짚을 대상이 아니다"
    detail += f" (제약 표 {len(rows)}행 기준)"
    return (name, "blocking", "PASS", detail)


def _all_bounds_rows(doc, heads: list) -> list:
    """제약 표의 행 전량 — 값 칸 상태를 가리지 않는다."""
    cols, bcols, _ = plan_doc.bounds_table_cfg()
    if not cols or not bcols:
        return []
    item_col, ev_col = plan_doc.bounds_item_column(), plan_doc.bounds_evidence_column()
    out = []
    for s, blk in plan_doc.item_blocks(doc, heads, "constraint_bounds"):
        for t in plan_doc.block_tables(doc, blk, cols):
            for r in t["rows"]:
                out.append({"line": t["line"] + 1,
                            "axis_id": s.get("axis_id") or s["title"],
                            "item": plan_doc.cell(t, r, item_col),
                            "evidence": plan_doc.cell(t, r, ev_col) if ev_col else "",
                            "cells": {c: plan_doc.cell(t, r, c) for c in bcols}})
    return out


def vacuous(case_rows: list) -> bool:
    """기존 blocking FAIL이 없고 내용 판정 수가 0인지 반환한다.

    artifact.*를 제외한 판정 수를 사용한다. 회귀 검사는 합성 판정 행을 직접 전달한다."""
    if any(t == "blocking" and s == "FAIL" for _, t, s, _ in case_rows):
        return False
    return not adjudicated(case_rows)


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning 원장 인용 출처 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    corpus = Corpus()
    print(f"=== check_feature_span_provenance v{__version__} ===")
    print(f"원장 SoT : {_rel(planning_common.AXIS_MAP_PATH)} "
          f"(표 계약 {len(plan_doc.evidence_ledger().get('tables') or {})}종)")
    print(f"corpus   : {'컬렉션 ' + str(len(corpus.live)) + '건' if corpus.reachable else corpus.reason}")

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking  (전체) — 검사 대상 없음(SKIP): {_rel(CASES_ROOT)} 케이스 0건. "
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
        case_rows = check_case(cd, corpus)
        case_rows.insert(0, planning_common.name_resolution_row(cd))
        for check, tier, status, detail in case_rows:
            print(f"[{status}] {tier:<8s} {label}/{check} — {detail}")
            tally.append((tier, status))
        if vacuous(case_rows):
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
