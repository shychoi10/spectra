"""WG 공통 이메일 KG 적재 엔진.

Spec: docs/tsg/RAN/email/email_layer_plan.md E-1 및 각 WG phase-1 설계.
Ontology: EmailThread·EmailMessage·Delegate, ANCHORS 경계와 상태 속성.
Cycle: 입력·참조 검사 후 배치 적재, 선택한 범위 정리, 결과 검사.
배경: WG마다 같은 적재 알고리즘을 유지하면서 경로·연결·쓰기 정책을 명시적으로 받는다.
사용: 각 WG의 phase-1/neo4j/01_load_email_kg.py에서 호출한다.
LLM 호출: 없음.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from email_kg_rows import stream_threads


@dataclass(frozen=True)
class KGSettings:
    """WG별 경로와 앵커 정책. 실행마다 독립된 값으로 생성한다."""

    root: Path
    wg: str
    uri: str
    batch: int
    anchor_score: float
    anchor_tier: str
    anchor_state: str
    contact_tier: str
    contact_state: str
    state_enum: frozenset[str]
    tier_enum: frozenset[str]
    e_labels: tuple[str, ...]


@dataclass(frozen=True)
class KGServices:
    """DB 연결과 입출력 함수. WG 진입점의 공개 검사·대체 경로를 보존한다."""

    load_environment: Callable
    open_driver: Callable
    auth: Callable
    session: Callable
    write: Callable
    scalar: Callable
    rows: Callable
    attached: Callable
    absent: Callable
    stream: Callable
    to_message: Callable
    to_thread: Callable
    validate_references: Callable
    identity: Any


def _utc_instant(s: str) -> datetime:
    """ISO 표기는 offset 이 섞여 사전순이 시간순이 아니다. naive 는 UTC 로 본다(08_build_threads 와 같은 기준)."""
    dt = datetime.fromisoformat(s)
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)

def norm_name(s: str) -> str:
    """Contact.contactName 정규화 — participant_key 와 동일 규약(소문자·공백정규)."""
    return re.sub(r"\s+", " ", (s or "").strip().lower()).strip()


NODE_BATCH_CY = """
UNWIND $threads AS t
MERGE (th:EmailThread {threadKey: t.threadKey})
SET th.subject = t.subject,
    th.totalMessages = t.totalMessages,
    th.earliestDate = t.earliestDate,
    th.latestDate = t.latestDate,
    th.participantCount = t.participantCount,
    th.overmergeSuspect = t.overmergeSuspect
WITH th, t
UNWIND t.messages AS m
MERGE (msg:EmailMessage {id: m.id})
SET msg.messageId = m.messageId,
    msg.archiveCode = m.archiveCode,
    msg.sentDate = m.sentDate,
    msg.roundNum = m.roundNum,
    msg.subject = m.subject,
    msg.messageIndex = m.messageIndex
MERGE (msg)-[:IN_THREAD]->(th)
MERGE (d:Delegate {delegateId: m.delegateId})
ON CREATE SET d.nameSurface = m.nameSurface
MERGE (msg)-[:SENT_BY]->(d)
"""

# 앵커 타깃 = Spec 허브. 허브 유일·non-null 키 = specNumber (id 가 NULL 인 허브가 있고 이메일이
# 그 허브를 인용하기도 하므로 id 로 매칭하면 그 앵커가 빠진다). specRelease
# IS NULL 로 허브에 한정(specNumber 는 release-keyed 변형과 공유되므로 필수).
#
# state 만 ON CREATE — 앵커 상태의 소유권은 E-4 상태머신에 있고 로더에 없다. 무조건 SET
# 하면 재실행이 E-4 가 도출한 stale/retired 를 seed 값으로 되돌린다(supersession 으로
# stale 이 된 앵커가 active 로 복귀하면서 stale_basis 를 그대로 단 자기모순 엣지가 된다).
# 나머지 5필드는 입력 계약에서 재도출되는 값이므로 매 적재 갱신이 옳다.
ANCHOR_BATCH_CY = """
UNWIND $rows AS r
MATCH (th:EmailThread {threadKey: r.threadKey})
UNWIND r.targets AS specNum
MATCH (s:Spec {specNumber: specNum}) WHERE s.specRelease IS NULL
MERGE (th)-[a:ANCHORS]->(s)
ON CREATE SET a.state = $state
SET a.entity_URI = specNum,
    a.context_chunk_id = r.threadKey,
    a.relevance_score = $score,
    a.temporal_validity = r.temporal_validity,
    a.source_tier = $tier
"""

# Delegate → Contact 정합도 앵커 링크로 관리한다(단일 브리지 불변식 — 연결은 앵커 링크
# 하나뿐 · enforcement 짝 E-CQ2-5). 맨 엣지(속성 0개)는 design-spec §5 가 "단순 FK 가
# 아니라 6필드를 가진 1급 대상"으로 규정한 형태 밖이므로 ANCHORS 6-필드를 부여한다.
# state=provisional — exactly-1 이름 매칭은
# 명시 인용(active/1.0)이 아닌 확률적 정합이며, 사람 확인 전까지 승격하지 않는다.
# temporal_validity = 해당 delegate 의 최종 관측 시각(= 마지막 메시지 sentDate).
# state 는 ANCHOR_BATCH_CY 와 같은 이유로 ON CREATE 한정 — provisional 은 seed 일 뿐
# 종착이 아니며, 승격/폐기 권한은 상태머신에 있다.
CONTACT_ANCHOR_CY = """
UNWIND $rows AS r
MATCH (d:Delegate {delegateId: r.key})
MATCH (c:Contact {id: r.contactId})
MERGE (d)-[a:ANCHORS {channel: 'contact'}]->(c)
ON CREATE SET a.state = $state
SET a.entity_URI = r.contactId,
    a.context_chunk_id = r.key,
    a.relevance_score = $score,
    a.temporal_validity = r.temporal_validity,
    a.source_tier = $tier
"""

# 레거시 맨 엣지 제거(멱등: 재실행 시 잔존 0). E 소유 엣지이므로 D 노드 불변.
LEGACY_SAME_AS_MATCH = "MATCH (d:Delegate)-[r:SAME_AS_CONTACT]->(c:Contact) "
DROP_LEGACY_SAME_AS_CY = LEGACY_SAME_AS_MATCH + "DELETE r"

# easy 앵커 완전 idempotency: 입력/D 허브 변경으로 더 이상 생성되지 않는 Thread→Spec
# ANCHORS 제거(MERGE 는 add-only 라 과거 실행 잔여를 남긴다). 현재 유효 (threadKey,
# specNumber) 집합에 없는 easy 앵커만 삭제 — E 소유 엣지이므로 D 노드 불변, contact 앵커 무영향.
PRUNE_STALE_EASY_CY = """
UNWIND $stale AS pair
MATCH (th:EmailThread {threadKey: pair.tk})-[a:ANCHORS]->(s:Spec {specNumber: pair.sn})
WHERE s.specRelease IS NULL
DELETE a
"""

# D-hub 무결성 방어(E⊥D): 동일 specNumber 에 specRelease-NULL Spec 노드가 2개 이상이면
# D-layer 머지키 불일치(phase-1 = MERGE{id} ↔ phase-4 CR = MERGE{specNumber})로 생긴
# 중복 허브다. 그 경우 easy 앵커 MATCH{specNumber} 가 두 노드 모두 매칭 → 이중 앵커.
# 정책: canonical(id 보유) 노드로의 앵커만 남기고 비-canonical(id NULL) 스텁으로의
# E-소유 ANCHORS 만 제거. D 노드 자체는 불변(D-트랙 소관) — loud WARN 으로 명시(silent
# mask 금지). 단일 id-NULL 허브(정당한 유일 노드, 예 38.101)는 중복이 아니므로 불개입.
DUP_HUB_CY = """
MATCH (sp:Spec) WHERE sp.specRelease IS NULL
WITH sp.specNumber AS num, collect(sp) AS nodes
WHERE size(nodes) > 1
RETURN num,
       [n IN nodes WHERE n.id IS NOT NULL | elementId(n)] AS canon,
       [n IN nodes WHERE n.id IS NULL     | elementId(n)] AS noncanon,
       size(nodes) AS total
ORDER BY num
"""
PRUNE_NONCANON_ANCHOR_CY = """
UNWIND $eids AS eid
MATCH (th:EmailThread)-[a:ANCHORS]->(s:Spec) WHERE elementId(s) = eid AND ($all_threads OR th.threadKey IN $thread_keys)
DELETE a
"""


# 입력에서 사라진 것 정리(--prune-absent). 읽기 3개로 그래프 쪽 집합을 얻고, 지울 대상은
# 관계 elementId · 노드 키로 고정한 뒤 지운다. 정리 대상의 근거는 이번 입력 하나뿐이다.
GRAPH_THREADS_CY = "MATCH (t:EmailThread) RETURN t.threadKey AS k"
GRAPH_MESSAGES_CY = """
MATCH (m:EmailMessage)
OPTIONAL MATCH (m)-[s:SENT_BY]->(d:Delegate)
RETURN m.id AS id, m.messageId AS mid,
       collect([elementId(s), d.delegateId]) AS sent
"""
GRAPH_DELEGATES_CY = """
MATCH (d:Delegate)
OPTIONAL MATCH (d)-[a:ANCHORS]->(c:Contact)
RETURN d.delegateId AS k, collect([elementId(a), c.id, a.channel]) AS anchors
"""
# 지울 노드·재배치 메시지에 붙은 관계를 종류별로 센다(dry-run 보고용, 읽기만).
ATTACHED_MSG_CY = """
UNWIND $ids AS id
MATCH (m:EmailMessage {id: id})-[r]-(x)
RETURN type(r) AS type, startNode(r) = m AS outgoing, head(labels(x)) AS other,
       r.channel AS channel, count(*) AS n
"""
ATTACHED_THREAD_CY = """
UNWIND $ids AS id
MATCH (t:EmailThread {threadKey: id})-[r]-(x)
RETURN type(r) AS type, startNode(r) = t AS outgoing, head(labels(x)) AS other,
       r.channel AS channel, count(*) AS n
"""
DELETE_REL_BY_EID_CY = """
UNWIND $eids AS eid
MATCH ()-[r]->() WHERE elementId(r) = eid
DELETE r
"""
DETACH_MESSAGES_CY = "UNWIND $ids AS id MATCH (m:EmailMessage {id: id}) DETACH DELETE m"
DETACH_THREADS_CY = "UNWIND $ids AS id MATCH (t:EmailThread {threadKey: id}) DETACH DELETE t"

def attached_relations(driver, cypher, ids, *, rows, batch):
    """노드 묶음에 붙은 관계를 (종류, 방향, 상대 라벨, channel) 별로 센다."""
    agg = {}
    for i in range(0, len(ids), batch):
        for r in rows(driver, cypher, ids=ids[i:i + batch]):
            k = f"{r['type']}|{'out' if r['outgoing'] else 'in'}|{r['other']}|{r['channel']}"
            agg[k] = agg.get(k, 0) + r["n"]
    return dict(sorted(agg.items()))

def plan_absent(driver, thread_keys, cur_mid, cur_sender, valid_contact, *, rows):
    """이번 입력에 없는 그래프 쪽 E 대상을 찾는다(읽기만).

    cur_mid · cur_sender = 이번 입력의 민팅 id → msg_id · delegateId.
    valid_contact = 이번 입력·Contact 로 만든 (delegateId, contactId) 쌍.
    """
    g_threads = {r["k"] for r in rows(driver, GRAPH_THREADS_CY)}
    threads_absent = sorted(g_threads - thread_keys)
    msgs_absent, remapped, sent_stale = [], [], []
    for r in rows(driver, GRAPH_MESSAGES_CY):
        if r["id"] not in cur_mid:
            msgs_absent.append(r["id"])
            continue
        if r["mid"] != cur_mid[r["id"]]:
            remapped.append(r["id"])
        for eid, dk in r["sent"]:
            if eid is not None and dk != cur_sender[r["id"]]:
                sent_stale.append(eid)
    msgs_absent.sort()
    remapped.sort()
    contact_stale, delegates_absent = [], 0
    cur_delegates = set(cur_sender.values())
    for r in rows(driver, GRAPH_DELEGATES_CY):
        if r["k"] not in cur_delegates:
            delegates_absent += 1
        for eid, cid, ch in r["anchors"]:
            if eid is not None and (ch != "contact" or (r["k"], cid) not in valid_contact):
                contact_stale.append(eid)
    return {
        "threads_absent": threads_absent, "messages_absent": msgs_absent,
        "messages_remapped": remapped, "sent_by_stale": sorted(sent_stale),
        "contact_anchor_stale": sorted(contact_stale),
        "delegates_absent_kept": delegates_absent,
    }

def load_email_kg(args, input_summary, settings: KGSettings, services: KGServices):
    """검사한 입력을 적재한다. 설정과 연결·쓰기 함수는 실행 WG에서 전달한다."""
    _ROOT, URI, BATCH = settings.root, settings.uri, settings.batch
    ANCHOR_SCORE, ANCHOR_TIER, ANCHOR_STATE = settings.anchor_score, settings.anchor_tier, settings.anchor_state
    CONTACT_TIER, CONTACT_STATE = settings.contact_tier, settings.contact_state
    STATE_ENUM, TIER_ENUM, E_LABELS = settings.state_enum, settings.tier_enum, list(settings.e_labels)
    scalar, run_write = services.scalar, services.write
    _session, _rows = services.session, services.rows
    _attached, absent_plan = services.attached, services.absent
    message_identity, stream_threads = services.identity, services.stream
    to_message, to_thread = services.to_message, services.to_thread
    validate_references = services.validate_references
    standalone = getattr(args, 'standalone', False)
    if type(standalone) is not bool:
        raise ValueError('standalone은 명시적 bool이어야 한다')
    # 단독 적재는 E 노드만 있는 독립 환경에서 선택한다. 기존 전체 적재의
    # D 참조·앵커 조건은 아래 기본 분기에서 그대로 검사한다.
    def require_empty_d():
        outside = scalar(driver, 'MATCH (n) WHERE size(labels(n)) = 0 '
                         'OR any(l IN labels(n) WHERE NOT l IN $E) RETURN count(n)', E=E_LABELS)
        if outside:
            raise ValueError('메일 단독 구축에는 D 또는 다른 계층 노드가 없어야 한다')
        cross = scalar(driver, 'MATCH ()-[r]->() WHERE NOT type(r) IN '
                       "['IN_THREAD', 'SENT_BY'] RETURN count(r)")
        if cross:
            raise ValueError('메일 단독 구축에는 IN_THREAD·SENT_BY 외 관계가 없어야 한다')
    plan_needed = args.prune_absent or args.dry_run
    print("=" * 60)
    print(f"E-1 / S3: Email Layer {settings.wg} ABox → Neo4j")
    print("=" * 60)

    services.load_environment(_ROOT / ".env")
    driver = services.open_driver(URI, auth=services.auth())
    t0 = time.time()
    try:
        # 적재 전 스냅샷
        before_nodes = scalar(driver, "MATCH (n) RETURN count(n)")
        print(f"[snapshot] 적재 전 총 노드 = {before_nodes}")
        if standalone:
            require_empty_d()

        # D 참조 맵 로드 (MATCH-only 대상): Spec 허브 + Contact 정규명
        print("\n[1] D 참조 맵 로드")
        with _session(driver) as s:
            # specNumber = 허브 유일·non-null 키 (id 는 NULL 일 수 있다). 앵커는 specNumber 로 매칭.
            hub = {r["num"] for r in s.run(
                "MATCH (sp:Spec) WHERE sp.specRelease IS NULL "
                "RETURN sp.specNumber AS num")}
            cname = {}
            for r in s.run("MATCH (c:Contact) RETURN c.id AS id, c.contactName AS name"):
                cname.setdefault(norm_name(r["name"]), []).append(r["id"])
        print(f"    Spec 허브(specRelease NULL) = {len(hub)}")
        print(f"    Contact 정규명 버킷        = {len(cname)}")

        if standalone:
            validate_references(input_summary, hub, cname, standalone=True)
        else:
            validate_references(input_summary, hub, cname)

        # E 라벨 uniqueness 제약(=idempotency + 인덱스). D 라벨 불변.
        print("\n[2] E 제약/인덱스" + (" — dry-run 생략" if args.dry_run else ""))
        for cy, desc in [] if args.dry_run else [
            ("CREATE CONSTRAINT c_email_thread_key IF NOT EXISTS "
             "FOR (t:EmailThread) REQUIRE t.threadKey IS UNIQUE", "EmailThread.threadKey UNIQUE"),
            ("CREATE CONSTRAINT c_email_msg_id IF NOT EXISTS "
             "FOR (m:EmailMessage) REQUIRE m.id IS UNIQUE", "EmailMessage.id UNIQUE"),
            ("CREATE CONSTRAINT c_delegate_id IF NOT EXISTS "
             "FOR (d:Delegate) REQUIRE d.delegateId IS UNIQUE", "Delegate.delegateId UNIQUE"),
        ]:
            run_write(driver, cy)
            print(f"    {desc}")

        # 스트리밍 적재 + 수집(민팅 id / delegate / anchor rows)
        print("\n[3] 노드+IN_THREAD+SENT_BY 스트리밍 적재")
        minted = set()
        deleg = {}
        deleg_last = {}          # delegateId → 최종 관측 sentDate (contact 앵커 temporal_validity)
        anchor_rows = []
        batch = []
        n_threads = 0
        n_messages_raw = 0        # E-0 스트림 원본 메시지 수(기대치, WG-불변 도출)
        thread_keys = set()
        cur_mid, cur_sender = {}, {}   # 정리 계획용: 민팅 id → msg_id · delegateId
        seen_keys = {}                 # 신원 키 → 처음 본 자리(중복이면 MERGE 가 두 메시지를 합치므로 멈춘다)

        def flush():
            if batch:
                if not args.dry_run:
                    run_write(driver, NODE_BATCH_CY, threads=batch)
                batch.clear()

        for d in stream_threads(args.jsonl):
            n_threads += 1
            tk = d["thread_key"]
            thread_keys.add(tk)
            msgs = []
            for m in d.get("messages", []) or []:
                n_messages_raw += 1
                mr = to_message(m, tk)
                message_identity.assert_unique(
                    seen_keys, mr["id"], f"thread={message_identity.thread_hash(tk)} index={m.get('index')}")
                minted.add(mr["id"])
                if plan_needed:
                    cur_mid[mr["id"]] = mr["messageId"]
                    cur_sender[mr["id"]] = mr["delegateId"]
                deleg[mr["delegateId"]] = mr["nameSurface"]
                prev = deleg_last.get(mr["delegateId"])
                if mr["sentDate"] and (prev is None or _utc_instant(mr["sentDate"]) > _utc_instant(prev)):
                    deleg_last[mr["delegateId"]] = mr["sentDate"]
                msgs.append(mr)
            batch.append(to_thread(d, messages=msgs))
            # easy anchor: 명시 인용 spec_anchors 중 D 허브 매칭 specNumber (release-less → 허브)
            targets = sorted({tok for tok in (d.get("spec_anchors") or []) if tok in hub})
            if targets:
                anchor_rows.append({
                    "threadKey": tk,
                    "temporal_validity": d.get("latest_date"),
                    "targets": targets,
                })
            if len(batch) >= BATCH:
                flush()
        flush()
        print(f"    threads={n_threads}  messages(minted)={len(minted)}  delegates={len(deleg)}")

        # 빌드타임 검사 (노드): 중복 없는 minted id 수 == 원본 메시지 수 → id 충돌/누락 0
        if len(minted) != n_messages_raw:
            raise ValueError(f"minted id count {len(minted)} != raw messages {n_messages_raw} (id 충돌/누락)")
        if not all(k for k in deleg):
            raise ValueError("empty delegateId 존재")
        if not all(v for v in deleg.values()):
            raise ValueError("empty nameSurface 존재")
        print(f"    [check] minted=={n_messages_raw} · delegateId/nameSurface non-empty ✅")

        # 빌드타임 검사 (앵커 관리 객체 6-필드/enum — design-spec §5)
        if ANCHOR_TIER not in TIER_ENUM or ANCHOR_TIER == "official":
            raise ValueError('Spec 앵커 source_tier가 허용된 메일 등급이 아니다')
        if ANCHOR_STATE not in STATE_ENUM:
            raise ValueError('Spec 앵커 state가 허용된 상태가 아니다')
        if ANCHOR_STATE == "active" and ANCHOR_SCORE != 1.0:
            raise ValueError('active Spec 앵커의 relevance_score는 1.0이어야 한다')
        for r in anchor_rows:
            if not (r["threadKey"] and r["temporal_validity"] and r["targets"]):
                raise ValueError("anchor 필드 null")
            if not all(t for t in r["targets"]):
                raise ValueError("anchor target null")
        anchor_edges = sum(len(r["targets"]) for r in anchor_rows)
        print(f"    [check] anchor 6-필드/enum/non-null ✅ "
              f"(threads_with_anchor={len(anchor_rows)}, edges={anchor_edges})")

        # ANCHORS 적재 (EmailThread → Spec 허브)
        print("\n[4] ANCHORS 적재 (easy: state=active, score=1.0, tier=semi-official)")
        for i in range(0, 0 if args.dry_run else len(anchor_rows), BATCH):
            run_write(driver, ANCHOR_BATCH_CY, rows=anchor_rows[i:i + BATCH],
                      score=ANCHOR_SCORE, tier=ANCHOR_TIER, state=ANCHOR_STATE)

        # 이번 입력 스레드의 잔여 easy 앵커를 제거한다. 전체 범위 정리는 --prune-absent일 때만 한다. MERGE 는
        # add-only 라, 과거 실행이 만든(입력/D 허브가 이후 바뀌어 지금은 생성 안 되는) 앵커가
        # 남는다. 유효집합 = 이번 anchor_rows 의 (threadKey, target) 쌍(targets 는 이미 hub 필터됨).
        valid_easy = {(r["threadKey"], sn) for r in anchor_rows for sn in r["targets"]}
        with _session(driver) as s:
            graph_easy = [(g["tk"], g["sn"]) for g in s.run(
                "MATCH (th:EmailThread)-[a:ANCHORS]->(sp:Spec) WHERE sp.specRelease IS NULL "
                "AND ($all_threads OR th.threadKey IN $thread_keys) "
                "RETURN th.threadKey AS tk, sp.specNumber AS sn",
                all_threads=args.prune_absent, thread_keys=sorted(thread_keys))]
        stale = [{"tk": tk, "sn": sn} for (tk, sn) in graph_easy
                 if (args.prune_absent or tk in thread_keys) and (tk, sn) not in valid_easy]
        for i in range(0, 0 if args.dry_run else len(stale), BATCH):
            run_write(driver, PRUNE_STALE_EASY_CY, stale=stale[i:i + BATCH])
        print(f"    [prune] 잔여 easy ANCHORS 제거 = {len(stale)} "
              f"(현재 유효 {len(valid_easy)} / 적재전 그래프 {len(graph_easy)})")

        # D-hub 중복 방어: 동일 specNumber 다중 Spec 노드(D-layer 머지키 결함)면
        # canonical(id 보유)로의 앵커만 남기고 비-canonical 스텁으로의 E-소유 앵커 제거.
        with _session(driver) as s:
            dups = list(s.run(DUP_HUB_CY))
        removed_nc = 0
        for row in dups:
            canon, noncanon, total, num = row["canon"], row["noncanon"], row["total"], row["num"]
            print(f"    [WARN] D-hub 중복 specNumber={num}: {total}노드 "
                  f"(canonical id보유 {len(canon)}, 비-canonical id없음 {len(noncanon)}) "
                  f"— D-layer 머지키 결함(phase-1 id ↔ phase-4 specNumber), D-트랙 소관")
            if len(canon) == 1 and noncanon and args.dry_run:
                removed_nc += scalar(driver, "UNWIND $eids AS eid MATCH (th:EmailThread)-[a:ANCHORS]->(s:Spec) "
                                     "WHERE elementId(s) = eid AND ($all_threads OR th.threadKey IN $thread_keys) "
                                     "RETURN count(a)", eids=noncanon,
                                     all_threads=args.prune_absent, thread_keys=sorted(thread_keys))
            elif len(canon) == 1 and noncanon:
                with driver.session() as s:
                    removed_nc += (s.run(PRUNE_NONCANON_ANCHOR_CY, eids=noncanon,
                                       all_threads=args.prune_absent, thread_keys=sorted(thread_keys))
                                   .consume().counters.relationships_deleted)
            elif len(canon) != 1:
                print(f"    [WARN]   canonical 모호(id보유 {len(canon)}개) → 자동 정리 보류, 수동 D-검토 필요")
        if dups:
            print(f"    [prune-noncanon] 비-canonical hub easy ANCHORS 제거 = {removed_nc}")

        # contact 앵커 (Delegate → Contact, 보수적 exactly-1 정규명 매칭)
        print("\n[5] contact 앵커 적재 (exactly-1 Contact 매칭만)")
        if args.dry_run:
            legacy = scalar(driver, LEGACY_SAME_AS_MATCH + "RETURN count(r)")
            print(f"    [dry-run] 레거시 SAME_AS_CONTACT 제거 예정 = {legacy}")
        else:
            run_write(driver, DROP_LEGACY_SAME_AS_CY)
        same_as = [{"key": k,
                    "contactId": cname[k][0],
                    "temporal_validity": deleg_last.get(k)}
                   for k in deleg if len(cname.get(k, [])) == 1]
        ambiguous = sum(1 for k in deleg if len(cname.get(k, [])) > 1)
        nomatch = sum(1 for k in deleg if k not in cname)

        # relevance_score = 이름 키의 실측 판별력 = P(고유 매칭 | Contact 이름 매칭됨).
        # 리터럴 금지 — 매 적재마다 자기 데이터에서 도출한다. 한계: 레지스트리 내부
        # 동명이인만 포착하며, 진짜 인물이 레지스트리에 부재해 동명의 타인과 매칭될
        # 위험은 반영하지 못한다(상한 성격 추정치 — spec §E.2 에 명시).
        matched = len(same_as) + ambiguous
        if matched <= 0 and not standalone:
            raise ValueError("Contact 이름 매칭 0건 — 정규화 규약 붕괴 의심")
        contact_score = round(len(same_as) / matched, 6) if matched else None

        if CONTACT_TIER not in TIER_ENUM or CONTACT_TIER == "official":
            raise ValueError('contact 앵커 source_tier가 허용된 메일 등급이 아니다')
        if CONTACT_STATE not in STATE_ENUM:
            raise ValueError('contact 앵커 state가 허용된 상태가 아니다')
        if CONTACT_STATE == "active" and contact_score != 1.0:
            raise ValueError('active contact 앵커의 relevance_score는 1.0이어야 한다')
        if not all(r["key"] and r["contactId"] and r["temporal_validity"]
                   for r in same_as):
            raise ValueError("contact 앵커 6-필드 null")

        for i in range(0, 0 if args.dry_run else len(same_as), BATCH):
            run_write(driver, CONTACT_ANCHOR_CY, rows=same_as[i:i + BATCH],
                      score=contact_score, tier=CONTACT_TIER, state=CONTACT_STATE)
        print(f"    exactly-1={len(same_as)}  ambiguous(미연결)={ambiguous}  no-match={nomatch}")
        print(f"    relevance_score = {len(same_as)}/{matched} = {contact_score} "
              f"(state={CONTACT_STATE}, tier={CONTACT_TIER})")

        # 입력에서 사라진 것 정리 (--prune-absent) / 정리 계획 출력 (--dry-run)
        prune_done = {}
        if plan_needed:
            print("\n[5b] 입력 대비 잔여 E 대상" + (" — dry-run(읽기만)" if args.dry_run else ""))
            valid_contact = {(r["key"], r["contactId"]) for r in same_as}
            plan = absent_plan(driver, thread_keys, cur_mid, cur_sender, valid_contact)
            summary = {k: (len(v) if isinstance(v, list) else v) for k, v in plan.items()}
            print("    " + json.dumps(summary, ensure_ascii=False))
            if args.dry_run:
                attached = {
                    "messages_absent": _attached(driver, ATTACHED_MSG_CY, plan["messages_absent"]),
                    "threads_absent": _attached(driver, ATTACHED_THREAD_CY, plan["threads_absent"]),
                    "messages_remapped": _attached(driver, ATTACHED_MSG_CY, plan["messages_remapped"]),
                }
                print("##DRYRUN##" + json.dumps({
                    "jsonl": str(args.jsonl), "threads_in": n_threads, "messages_in": n_messages_raw,
                    "plan": summary, "attached": attached,
                    "easy_anchor_stale": len(stale), "noncanon_hub_anchor": removed_nc,
                    "contact_anchor_valid": len(same_as),
                }, ensure_ascii=False))
                return {"dry_run": summary}
            if args.prune_absent:
                for key, cy, arg in (("sent_by_stale", DELETE_REL_BY_EID_CY, "eids"),
                                     ("contact_anchor_stale", DELETE_REL_BY_EID_CY, "eids"),
                                     ("messages_absent", DETACH_MESSAGES_CY, "ids"),
                                     ("threads_absent", DETACH_THREADS_CY, "ids")):
                    rows, n_nodes, n_rels = plan[key], 0, 0
                    for i in range(0, len(rows), BATCH):
                        c = run_write(driver, cy, **{arg: rows[i:i + BATCH]}).counters
                        n_nodes += c.nodes_deleted
                        n_rels += c.relationships_deleted
                    prune_done[key] = {"planned": len(rows), "nodes_deleted": n_nodes,
                                       "relationships_deleted": n_rels}
                    print(f"    [prune] {key}: 계획 {len(rows)} · 노드 삭제 {n_nodes} · 관계 삭제 {n_rels}")

        # 검증 카운트
        print("\n[6] 검증")
        counts = {}
        for lbl in ("EmailThread", "EmailMessage", "Delegate"):
            counts[lbl] = scalar(driver, f"MATCH (n:{lbl}) RETURN count(n)")
        rels = {}
        for rt in ("IN_THREAD", "SENT_BY", "SAME_AS_CONTACT", "ANCHORS"):
            rels[rt] = scalar(driver, f"MATCH ()-[r:{rt}]->() RETURN count(r)")

        # E⊥D 불변식(E-CQ2-5): E→D 경계를 건너는 관계 타입은 ANCHORS 뿐이어야 한다.
        # 적재 직후 E→D 관계 타입이 정확히 ANCHORS 하나인지 확인한다.
        crossing = [r["t"] for r in _rows(
            driver,
            "MATCH (a)-[r]->(b) WHERE any(l IN labels(a) WHERE l IN $E) "
            "AND NOT any(l IN labels(b) WHERE l IN $E) "
            "RETURN DISTINCT type(r) AS t", E=E_LABELS)]
        if crossing != ([] if standalone else ["ANCHORS"]):
            raise ValueError(f"E→D 다리가 ANCHORS 뿐이 아님: {crossing}")
        if standalone:
            require_empty_d()
            if rels['ANCHORS'] or rels['SAME_AS_CONTACT'] or same_as or anchor_rows:
                raise ValueError('메일 단독 구축의 앵커·교차 관계는 0건이어야 한다')
        print(f"    [check] E→D crossing types = {crossing} (앵커 링크 단일) ✅")
        for k, v in counts.items():
            print(f"    node {k:14s}= {v}")
        for k, v in rels.items():
            print(f"    rel  {k:14s}= {v}")

        after_nodes = scalar(driver, "MATCH (n) RETURN count(n)")
        elapsed = time.time() - t0
        print(f"\n    총 노드 {before_nodes} → {after_nodes} (+{after_nodes - before_nodes})")
        print(f"    소요 {elapsed:.1f}s ({elapsed / 60:.1f}m)")

        stats = {
            "threads": counts["EmailThread"],
            "messages": counts["EmailMessage"],
            "delegates": counts["Delegate"],
            "in_thread": rels["IN_THREAD"],
            "sent_by": rels["SENT_BY"],
            "same_as_contact_legacy": rels["SAME_AS_CONTACT"],
            "contact_anchors": len(same_as),
            "contact_relevance_score": contact_score,
            "contact_ambiguous": ambiguous,
            "contact_nomatch": nomatch,
            "anchors": rels["ANCHORS"],
            "threads_with_anchor": len(anchor_rows),
            "prune_absent": prune_done,
            "time_seconds": round(elapsed, 1),
        }
        if standalone:
            stats['profile'] = 'standalone_email'
        print("##METRICS##" + json.dumps(stats))
        return stats
    finally:
        driver.close()
