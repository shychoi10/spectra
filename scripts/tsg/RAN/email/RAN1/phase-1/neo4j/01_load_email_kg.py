#!/usr/bin/env python3
"""01_load_email_kg.py — E층(이메일 심의) RAN1 ABox Neo4j 적재 (S3)

Spec: docs/tsg/RAN/email/email_layer_plan.md §4 · docs/tsg/RAN/email/RAN1/phase-1/step1_spec_verification.md
Ontology: ontology/schema/email-ontology.ttl (NS email:; EmailThread/EmailMessage/Delegate)
Cycle: email-layer E-1 / S3
배경: E-0 정규 레코드(data/corpus/tsg/RAN/email/RAN1/threads.jsonl)를 스트리밍하여
      EmailThread/EmailMessage/Delegate 노드 + IN_THREAD/SENT_BY/ANCHORS
      엣지를 idempotent 하게 적재한다(MERGE add-only + easy 앵커 prune 으로 완전 멱등:
      입력/D 허브 변경 시 더 이상 생성되지 않는 잔여 앵커를 제거). D 온톨로지(tdoc-ontology.ttl)는 불변 —
      앵커 타깃(Spec 허브)·Contact는 기존 D 노드를 MATCH만(생성 없음). ANCHORS 6-필드/
      enum 제약(앵커 관리 객체 계약, design-spec §5)은 SHACL 아닌 이 로더의 빌드타임 검사로 강제.
      E→D 경계를 건너는 관계 타입은 ANCHORS 단일이며(단일 브리지 불변식 · enforcement 짝 E-CQ2-5),
      Delegate→Contact 정합도 channel='contact' 앵커로 관리한다(맨 엣지 금지 — 적재
      직후 crossing-type 검사로 강제).
      앵커 state 는 생성 시에만 seed 하고 이후 적재에서 건드리지 않는다 — 상태 전이의
      소유권은 E-4 상태머신이지 로더가 아니다(재실행이 stale 을 되돌리면 안 됨).
      데이터 필드=snake_case ↔ 온톨로지 property=camelCase 매핑. 파일은 통째로 읽지 않고
      라인 스트리밍한다. 노드 쓰기는 한 배치씩 하지만, 민팅 id · delegate · anchor 행
      (`minted` · `deleg` · `deleg_last` · `anchor_rows`)은 입력 전체에 걸쳐 메모리에 모은다.
      입력에서 사라진 스레드·메시지, 현재 발신자와 다른 SENT_BY, 현재 정합 규칙 밖의 contact
      앵커는 MERGE 가 지우지 못한다. `--prune-absent` 를 줄 때만 지운다(기본 꺼짐).
      `--dry-run` 은 READ 세션만 열어 지울 개수와 그 노드에 붙은 다른 관계 수를 출력하고 쓰지 않는다.
      EmailMessage.id 는 (threadKey, msg_id) 에서 만든다(정본 = scripts/tsg/RAN/email/common/phase-0/
      message_identity.py). 스레드 안 위치 index 는 신원에 넣지 않고 messageIndex 속성으로만 둔다.
사용: python3 scripts/tsg/RAN/email/RAN1/phase-1/neo4j/01_load_email_kg.py
          [--jsonl PATH] [--prune-absent] [--dry-run]
LLM 호출: 없음
"""
from __future__ import annotations

# easy 앵커 완전 idempotency: MERGE(add-only) 후 현재 생성집합에 없는 잔여 Thread→Spec
# 앵커 prune. state 는 ON CREATE 한정 — 재실행이 E-4 파생 상태를 덮지 않는다.
# D-hub 중복 방어: 동일 specNumber 다중 허브(D-layer 머지키 결함) 시 canonical(id 보유)
# 로의 앵커만 남기고 비-canonical 스텁 앵커 제거(E⊥D, loud WARN).
__version__ = "1.3.0"

import argparse
import io
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from neo4j import READ_ACCESS, GraphDatabase

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

import sys
# 자격증명은 공통 credentials 모듈을 통해 환경변수를 우선 사용한다.
# 환경변수 값이 없으면 루트 `.env`를 확인하며, 적재기별 비밀번호 기본값은 두지 않는다.
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402

# 메시지 신원 키의 정본. phase-0 디렉토리는 하이픈 때문에 패키지가 아니고, sys.path 에 넣으면
# 그 옆 common.py 가 위의 `common` 패키지를 가린다. 그래서 파일 경로로 불러온다.
import importlib.util  # noqa: E402
_MI_SPEC = importlib.util.spec_from_file_location(
    "email_message_identity",
    _ROOT / "scripts" / "tsg" / "RAN" / "email" / "common" / "phase-0" / "message_identity.py")
message_identity = importlib.util.module_from_spec(_MI_SPEC)
_MI_SPEC.loader.exec_module(message_identity)

sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-1"))
from email_kg_input import validate_input, validate_references  # noqa: E402
from email_kg_rows import display_name, participant_key, to_message, to_thread  # noqa: E402

URI = axis.bolt_uri("RAN1")                         # Neo4j RAN1 (D+E 공유 인스턴스)
JSONL = _ROOT / "data/corpus/tsg/RAN/email/RAN1/threads.jsonl"
BATCH = 500                                           # threads/tx (~8k msg/tx)

# 앵커 관리 객체 상수 (easy anchor = explicit citation → active/1.0).
# source_tier=mail 은 절대 'official' 아님(CQ-5.3); state=active ⇒ relevance=1.0.
ANCHOR_SCORE = 1.0
ANCHOR_TIER = "semi-official"
ANCHOR_STATE = "active"
STATE_ENUM = {"candidate", "provisional", "active", "stale", "retired"}
TIER_ENUM = {"semi-official", "informal"}            # mail 은 official 불가

# contact 앵커(Delegate→Contact) 상수. score 는 리터럴 없이 적재 시 실측 도출한다.
CONTACT_TIER = "semi-official"
CONTACT_STATE = "provisional"                        # 확률적 정합 → active 승격 금지

# minted 메시지 노드 수(중복 없는 id 집합) == E-0 스트림의 원본 메시지 총량 이어야 함.
# 기대치는 로드 시점에 threads.jsonl 스트림에서 직접 도출(WG-불변, 하드코딩 금지) —
# id 충돌/누락(집합 dedup)만이 불일치를 만든다.
E_LABELS = ["EmailThread", "EmailMessage", "Delegate"]   # E 계층 전 라벨(경계 판정용)

from email_kg_loader import (  # noqa: E402
    KGSettings, KGServices, load_email_kg, attached_relations, plan_absent,
    _utc_instant, norm_name, stream_threads,
    NODE_BATCH_CY, ANCHOR_BATCH_CY, CONTACT_ANCHOR_CY, LEGACY_SAME_AS_MATCH,
    DROP_LEGACY_SAME_AS_CY, PRUNE_STALE_EASY_CY, DUP_HUB_CY,
    PRUNE_NONCANON_ANCHOR_CY, GRAPH_THREADS_CY, GRAPH_MESSAGES_CY,
    GRAPH_DELEGATES_CY, ATTACHED_MSG_CY, ATTACHED_THREAD_CY,
    DELETE_REL_BY_EID_CY, DETACH_MESSAGES_CY, DETACH_THREADS_CY,
)

# --dry-run 이면 모든 세션을 READ 로 연다. 쓰기 함수는 그 상태에서 부르면 멈춘다.
_READ_ONLY = False


def _session(driver):
    return driver.session(default_access_mode=READ_ACCESS) if _READ_ONLY else driver.session()


def run_write(driver, cypher, **params):
    if _READ_ONLY:
        raise RuntimeError("dry-run 중 쓰기 호출")
    with driver.session() as s:
        return s.run(cypher, **params).consume()


def scalar(driver, cypher, **params):
    with _session(driver) as s:
        return s.run(cypher, **params).single()[0]


def _rows(driver, cypher, **params):
    with _session(driver) as s:
        return [dict(x) for x in s.run(cypher, **params)]


def _attached(driver, cypher, ids):
    return attached_relations(driver, cypher, ids, rows=_rows, batch=BATCH)


def absent_plan(driver, thread_keys, cur_mid, cur_sender, valid_contact):
    return plan_absent(driver, thread_keys, cur_mid, cur_sender, valid_contact, rows=_rows)


def main(argv=None):
    global _READ_ONLY
    ap = argparse.ArgumentParser()
    ap.add_argument("--jsonl", type=Path, default=JSONL, help="입력 threads.jsonl (기본 = 정식 경로)")
    ap.add_argument("--prune-absent", action="store_true",
                    help="입력에 없는 스레드·메시지와 그 관계, 낡은 SENT_BY, 규칙 밖 contact 앵커를 지운다")
    ap.add_argument("--dry-run", action="store_true",
                    help="READ 세션만 연다. 쓰지 않고 지울 개수와 붙은 관계 수만 출력한다")
    args = ap.parse_args(argv)
    input_summary = validate_input(args.jsonl, message_identity.message_key, participant_key,
                                   expected_wg="RAN1")
    previous_read_only = _READ_ONLY
    try:
        _READ_ONLY = args.dry_run
        return _load(args, input_summary)
    finally:
        _READ_ONLY = previous_read_only


def _load(args, input_summary):
    settings = KGSettings(
        root=_ROOT, wg="RAN1", uri=URI, batch=BATCH,
        anchor_score=ANCHOR_SCORE, anchor_tier=ANCHOR_TIER, anchor_state=ANCHOR_STATE,
        contact_tier=CONTACT_TIER, contact_state=CONTACT_STATE,
        state_enum=frozenset(STATE_ENUM), tier_enum=frozenset(TIER_ENUM),
        e_labels=tuple(E_LABELS),
    )
    services = KGServices(
        load_environment=load_dotenv, open_driver=GraphDatabase.driver,
        auth=credentials.neo4j_auth, session=_session, write=run_write, scalar=scalar,
        rows=_rows, attached=_attached, absent=absent_plan, stream=stream_threads,
        to_message=to_message, to_thread=to_thread,
        validate_references=validate_references, identity=message_identity,
    )
    return load_email_kg(args, input_summary, settings, services)


if __name__ == "__main__":
    main()
