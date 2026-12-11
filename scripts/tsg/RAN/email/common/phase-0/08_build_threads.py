#!/usr/bin/env python3
"""
08_build_threads.py — 정제 메시지를 제목 기반 초안 스레드로 구성

인용문 제거된 정제 메시지(`derived` 슬롯)를 읽어 Subject 기반으로 스레드를 그룹핑하고,
시간순 정렬하여 대화 흐름을 재구성한다.

Spec: docs/tsg/RAN/email/RAN1/phase-0/README.md (데이터 구조 · 첨부 링크 복구와 정규화)
Ontology: 직접 적재 없음; 초안 스레드는 10_normalize_threads.py를 거쳐 E-1 · E-2 입력이 된다.
Cycle: 해당 없음 (메일 E-0 공통 전처리)
배경: 정제 메시지를 모아 후속 첨부 연결과 정규화에 사용할 스레드 정보를 만든다.
사용: 아래 명령 참조.
LLM 호출: 없음 (결정적 제목 정규화와 시간순 정렬)

Usage:
    python3 scripts/tsg/RAN/email/common/phase-0/08_build_threads.py --wg RAN1
    python3 scripts/tsg/RAN/email/common/phase-0/08_build_threads.py --wg ALL
    python3 scripts/tsg/RAN/email/common/phase-0/08_build_threads.py --wg RAN1 --verify
"""

import json
import re
import sys
import hashlib
import argparse
import fcntl
import os
import shutil
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from collections import defaultdict
from common import WG_LIST_NAMES, source_path, derived_path, log_path

_PROJECT = next(p for p in Path(__file__).resolve().parents
                if (p / "scripts/common/common/atomic_io.py").is_file())
sys.path.insert(0, str(_PROJECT / "scripts/common/common"))
from atomic_io import write_json_atomic  # noqa: E402

# Subject 정규화: prefix 제거 패턴
PREFIX_PATTERN = re.compile(
    r'^(?:Re:|RE:|Fwd:|FW:|答复:|回复:|'
    r'\[EXT(?:ERNAL)?\]\s*|'
    r'Re:\s*Re:\s*|'  # 이중 Re:
    r')\s*',
    re.IGNORECASE
)

# ROUND 번호 추출
ROUND_PATTERN = re.compile(
    r'[\s\-]*ROUND[\s\-]*(\d+)',
    re.IGNORECASE
)

# EMAIL ENDORSEMENT/APPROVAL 번호 추출
ENDORSE_PATTERN = re.compile(
    r'[\s\-]*EMAIL\s+(ENDORSEMENT|APPROVAL)[\s\-]*(\d+)?',
    re.IGNORECASE
)

# 대괄호 ID 추출: [109-e-R18-MIMO-02], [Post-121-...], [RAN1#124b] 등
BRACKET_ID_PATTERN = re.compile(r'\[([^\]]+)\]')

# inline doc-ID 추출 (괄호 밖)
# RAN 메일이 본문에 적는 id 꼴 — WG TDoc(R1-·S2-·C1- 등), 총회 TDoc(RP-·SP-·CP-), RAN3 CB:#NN
INLINE_TDOC_PATTERNS = [
    re.compile(r'\b([RCS][1-9]?[1-6]?-\d{4,7}[a-z]*)\b'),     # R1-XXXXXX, S2-XXXXXXX, C1-XXXXXX, C6-XXXXXX
    re.compile(r'\b((?:SP|CP|RP)-\d{6,7})\b'),                 # plenary tdocs
    re.compile(r'\bCB:?\s*#\s*(\d+(?:[_-][A-Za-z0-9]+)?)'),    # RAN3 CB:#NN
    re.compile(r'\b(R5[A-Z]?-\d{4,7}[a-z]*)\b'),               # RAN5 R5S- 변종
]


def normalize_subject(subject: str) -> dict:
    """Subject를 정규화하여 스레드 그룹핑 키와 메타데이터를 반환."""
    original = subject

    # 1. Prefix 반복 제거
    cleaned = subject
    prev = None
    while cleaned != prev:
        prev = cleaned
        cleaned = PREFIX_PATTERN.sub('', cleaned).strip()

    # 2. ROUND 번호 추출 후 제거
    round_match = ROUND_PATTERN.search(cleaned)
    round_num = int(round_match.group(1)) if round_match else None
    thread_key = ROUND_PATTERN.sub('', cleaned).strip() if round_match else cleaned

    # 3. EMAIL ENDORSEMENT/APPROVAL 번호 추출 후 제거
    endorse_match = ENDORSE_PATTERN.search(thread_key)
    endorse_type = None
    endorse_num = None
    if endorse_match:
        endorse_type = endorse_match.group(1).upper()
        endorse_num = int(endorse_match.group(2)) if endorse_match.group(2) else None
        thread_key = ENDORSE_PATTERN.sub('', thread_key).strip()

    # 4. 대괄호 ID 추출
    bracket_ids = BRACKET_ID_PATTERN.findall(cleaned)

    # 5. 후행 공백/구두점 정리
    thread_key = thread_key.strip(' \t\n-:,')

    return {
        "thread_key": thread_key,
        "round_num": round_num,
        "endorse_type": endorse_type,
        "endorse_num": endorse_num,
        "bracket_ids": bracket_ids,
        "original": original,
    }


def parse_date(date_str: str):
    """RFC2822 날짜 문자열을 datetime으로 파싱. 실패 시 None."""
    if not date_str:
        return None
    try:
        return parsedate_to_datetime(date_str)
    except Exception:
        # 수동 파싱 시도
        for fmt in ['%Y-%m-%d %H:%M:%S', '%d %b %Y %H:%M:%S']:
            try:
                return datetime.strptime(date_str[:24], fmt)
            except Exception:
                continue
        return None


def load_messages(wg_key):
    """스레드 입력이 되는 정제 메시지를 읽는다.

    06 은 정제 메시지를 수집 원본과 같은 상대경로에 쓴다. 원본이 없어진 정제 파일은 다시
    만들 수 없으므로 지우지 않고, 스레드에서만 뺀다. 반환값: (메시지 목록, 뺀 파일 수, 읽지 못한 파일 수).

    각 메시지에 정제 파일의 상대경로(`_src_rel`)를 붙인다. 같은 순간에 보낸 메시지의 순서를
    정하는 마지막 키다(build_threads_for_wg 의 sort_key). 파일 하나에 메시지 하나가 들어 있다.
    """
    proc_dir = derived_path(wg_key) / "messages"
    raw_dir = source_path(wg_key) / "messages"
    messages, orphans, unreadable = [], 0, 0
    identities = set()
    for f in sorted(proc_dir.rglob("*.json")):
        rel = f.relative_to(proc_dir)
        if not (raw_dir / rel).is_file():
            orphans += 1
            continue
        try:
            msg = json.loads(f.read_text(encoding='utf-8'))
            if not isinstance(msg, dict):
                raise ValueError("정제 메시지는 객체여야 합니다")
            if msg.get('wg', wg_key) != wg_key:
                raise ValueError("정제 메시지 WG가 요청 범위와 다릅니다")
            msg_id = msg.get('msg_id')
            if not isinstance(msg_id, str) or not msg_id.strip() or msg_id in identities:
                raise ValueError("메시지 신원이 없거나 중복됩니다")
            for key in ('subject', 'body_original', 'sender_raw', 'date_str', 'archive_code'):
                if msg.get(key) is None:
                    msg[key] = ''
                if not isinstance(msg[key], str):
                    raise ValueError(f"{key}는 문자열이어야 합니다")
            identities.add(msg_id)
        except (OSError, ValueError):
            unreadable += 1
            continue
        msg["_src_rel"] = rel.as_posix()
        messages.append(msg)
    return messages, orphans, unreadable


def thread_filename(thread_key):
    """thread_key 로 정해지는 스레드 파일 이름. 이름 앞부분은 읽기용이고, 구분은 해시가 한다."""
    thread_hash = hashlib.md5(thread_key.encode()).hexdigest()[:12]
    safe_key = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', thread_key)[:80]
    return f"{safe_key}_{thread_hash}.json"


def _owned_thread_files(out_dir):
    """생성 이름 또는 스레드 스키마로 식별되는 JSON만 반환합니다."""
    owned = {}
    for path in sorted(out_dir.glob('*.json')):
        if re.search(r'_[0-9a-f]{12}\.json$', path.name):
            owned[path.name] = path
            continue
        try:
            value = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(value, dict) and isinstance(value.get('thread_key'), str) and isinstance(value.get('messages'), list):
            owned[path.name] = path
    return owned


def _publish_thread_generation(out_dir, prepared, log_file, stats):
    """새 JSON을 모두 준비한 뒤 게시하고, 잡힌 실패는 기존 세대로 복구합니다."""
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    if out_dir.is_symlink():
        raise ValueError(f"스레드 출력 디렉토리는 심볼릭 링크를 사용할 수 없습니다: {out_dir}")
    lock_fd = os.open(out_dir.parent, os.O_RDONLY | os.O_DIRECTORY)
    work = None
    keep_work = False
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        work = Path(tempfile.mkdtemp(prefix='.threads-', dir=out_dir.parent))
        staged = {}
        for name, thread in prepared:
            if name in staged:
                raise ValueError(f"서로 다른 스레드의 파일명이 겹칩니다: {name}")
            staged[name] = work / name
            write_json_atomic(staged[name], thread)
        old = _owned_thread_files(out_dir)
        stale = set(old) - set(staged)
        stats['stale_removed'] = len(stale)
        receipt = work / 'receipt.json'
        write_json_atomic(receipt, stats)
        out_dir.mkdir(parents=True, exist_ok=True)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        operations = [(out_dir / name, staged[name]) for name in sorted(staged)]
        operations.extend((old[name], None) for name in sorted(stale))
        operations.append((log_file, receipt))
        backups = {}
        for index, (target, _) in enumerate(operations):
            if target.is_symlink() or target.exists() and not target.is_file():
                raise ValueError(f"스레드 출력은 일반 파일이어야 합니다: {target}")
            backup = work / f'previous-{index}' if target.exists() else None
            if backup is not None:
                os.link(target, backup)
            backups[target] = backup
        installed = []
        try:
            for target, stage in operations:
                installed.append(target)
                if stage is None:
                    target.unlink()
                else:
                    if backups[target] is not None:
                        stage.chmod(backups[target].stat().st_mode & 0o777)
                    os.replace(stage, target)
        except BaseException:
            recovery_errors = []
            for target in reversed(installed):
                try:
                    backup = backups[target]
                    if backup is None:
                        target.unlink(missing_ok=True)
                    else:
                        os.replace(backup, target)
                except BaseException as exc:
                    recovery_errors.append(f'{target}: {exc}')
            if recovery_errors:
                keep_work = True
                raise RuntimeError(f"스레드 세대 복구 실패; 기존 파일 보존 위치 {work}: {recovery_errors}")
            raise
    finally:
        try:
            if work is not None and not keep_work:
                shutil.rmtree(work)
        finally:
            os.close(lock_fd)


def build_threads_for_wg(wg_key, verify=False):
    """특정 WG의 스레드 재구성.

    반환값: 정상이면 True. 호출부가 종료 코드로 옮긴다.
    """
    proc_dir = derived_path(wg_key) / "messages"
    out_dir = derived_path(wg_key) / "threads"
    log_dir = log_path(wg_key)

    if not proc_dir.exists():
        print(f"  ✗ [{wg_key}] 정제 데이터 없음: {proc_dir}")
        return False

    if verify:
        return _verify_threads(wg_key, out_dir)

    # 1. 모든 메시지 로드
    print(f"\n{'='*60}")
    print(f"[{wg_key}] 스레드 재구성")
    print(f"  입력: {proc_dir}")
    print(f"  출력: {out_dir}")
    print(f"{'='*60}")

    print("  메시지 로딩 중...")
    messages, orphans, unreadable = load_messages(wg_key)
    print(f"  로드: {len(messages)}개 (원본 없는 정제 파일 제외 {orphans} · 읽기 실패 {unreadable})")
    if unreadable or not messages:
        print(f"  ✗ [{wg_key}] 유효 입력 {len(messages)}개 · 읽기 실패 {unreadable}개 — 기존 스레드와 기록을 그대로 둔다.")
        return False

    # 2. Subject 정규화 + 스레드 그룹핑
    print("  스레드 그룹핑 중...")
    thread_map = defaultdict(list)  # thread_key → [messages]

    for msg in messages:
        norm = normalize_subject(msg.get("subject", ""))
        thread_key = norm["thread_key"]
        msg["_norm"] = norm
        msg["_date_parsed"] = parse_date(msg.get("date_str", ""))
        thread_map[thread_key].append(msg)

    print(f"  스레드: {len(thread_map)}개")

    # 3. 시간순 정렬 + 출력
    print("  스레드 파일 생성 중...")
    stats = {
        "total_threads": 0,
        "total_messages": 0,
        "single_msg_threads": 0,
        "max_thread_size": 0,
        "parse_date_failed": 0,
    }

    _FAR_FUTURE = datetime(9999, 1, 1, tzinfo=timezone.utc)
    def prepared_threads():
        for thread_key, msgs in thread_map.items():
            # 시간순 정렬. offset 이 다른 메시지(+08:00 등)를 wall-clock 으로 비교하지 않도록
            # UTC 순간으로 바꿔 비교한다. 같은 순간의 메시지는 msg_id 원문, 정제 파일 상대경로
            # 순으로 정한다. 파일 열거 순서에 맡기면 실행마다 순서가 바뀌고, 메시지 자리 번호
            # (index)에 기대는 하류 키가 다른 메시지를 가리키게 된다.
            def sort_key(m):
                tie = (m.get("msg_id") or "", m.get("_src_rel") or "")
                dt = m.get("_date_parsed")
                if dt is None:
                    stats["parse_date_failed"] += 1
                    return (_FAR_FUTURE,) + tie
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return (dt.astimezone(timezone.utc),) + tie

            msgs.sort(key=sort_key)

            stats["total_threads"] += 1
            stats["total_messages"] += len(msgs)
            if len(msgs) == 1:
                stats["single_msg_threads"] += 1
            if len(msgs) > stats["max_thread_size"]:
                stats["max_thread_size"] = len(msgs)

            # 참여자 수집
            senders = []
            seen_senders = set()
            for m in msgs:
                s = m.get("sender_raw", "")
                if s and s not in seen_senders:
                    senders.append(s)
                    seen_senders.add(s)

            # 관련 스펙 번호 추출. "23.501" 과 "TS 23.501" 이 한 번만 남도록 TS/TR/3GPP 접두를
            # 버리고 번호만 저장한다.
            spec_refs = set()
            SPEC_RE = re.compile(
                r'(?:TS\s*|TR\s*|3GPP\s+(?:TS|TR)\s*)?'
                r'((?:21|22|23|24|25|26|28|29|31|32|33|35|36|37|38|41|42|43|45|46|47|48|49|50|51|52)'
                r'\.\d{3}(?:-\d+)?)',
                re.IGNORECASE
            )
            for m in msgs:
                text = (m.get("subject", "") or "") + "\n" + (m.get("body_original", "") or "")
                for match in SPEC_RE.finditer(text):
                    # group(1) = '23.501' (정규화, prefix 제거)
                    spec_refs.add(match.group(1).strip())

            # 아카이브 코드 수집
            archive_codes = sorted(set(m.get("archive_code", "") for m in msgs))

            # 날짜 범위 — 위 정렬과 같은 UTC 순간으로 비교한다. isoformat 문자열의 min/max 는
            # offset 이 다른 메시지를 wall-clock 으로 비교해 범위가 뒤집힌다. 값은 그 메시지의 원래 표기.
            def utc_instant(dt):
                return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)

            dated = [m["_date_parsed"] for m in msgs if m.get("_date_parsed")]
            earliest = min(dated, key=utc_instant).isoformat() if dated else None
            latest = max(dated, key=utc_instant).isoformat() if dated else None

            # 모든 메시지의 bracket_ids 합집합
            # 대괄호 밖에 적힌 inline doc-ID 도 추출한다(꼴 = INLINE_TDOC_PATTERNS)
            all_brackets = set()
            for m in msgs:
                for b in m.get("_norm", {}).get("bracket_ids", []):
                    all_brackets.add(b)
                # subject + body에서 inline tdoc 추출
                text = (m.get("subject", "") or "") + "\n" + (m.get("body_original", "") or "")[:2000]
                for pat in INLINE_TDOC_PATTERNS:
                    for match in pat.finditer(text):
                        all_brackets.add(match.group(1))

            # subject: 첫 메시지의 cleaned subject (thread schema 일관성)
            first_msg = msgs[0]

            # 스레드 JSON 구성
            thread = {
                "thread_key": thread_key,
                "wg": wg_key,
                "subject": first_msg.get("subject", "") or "",
                "total_messages": len(msgs),
                "earliest_date": earliest,
                "latest_date": latest,
                "participants": senders,
                "participant_count": len(senders),
                "archive_codes": archive_codes,
                "bracket_ids": sorted(all_brackets),
                "spec_refs": sorted(spec_refs),
                "messages": [],
            }

            for i, m in enumerate(msgs):
                thread["messages"].append({
                    "index": i,
                    "msg_id": m.get("msg_id"),
                    "archive_code": m.get("archive_code"),
                    "date_str": m.get("date_str"),
                    "date_parsed": m["_date_parsed"].isoformat() if m.get("_date_parsed") else None,
                    "sender_raw": m.get("sender_raw"),
                    "subject": m.get("subject"),
                    "round_num": m.get("_norm", {}).get("round_num"),
                    "body_original": m.get("body_original", ""),
                    "body_original_len": len(m.get("body_original", "")),
                })

            yield thread_filename(thread_key), thread

    stats["orphan_messages_skipped"] = orphans
    stats["unreadable_messages"] = unreadable
    log_file = log_dir / "08_build_threads.json"
    _publish_thread_generation(out_dir, prepared_threads(), log_file, stats)

    print(f"\n  ✓ [{wg_key}] 완료:")
    print(f"    스레드: {stats['total_threads']}")
    print(f"    메시지: {stats['total_messages']}")
    print(f"    단독 스레드: {stats['single_msg_threads']} ({stats['single_msg_threads']*100/max(stats['total_threads'],1):.0f}%)")
    print(f"    최대 스레드: {stats['max_thread_size']}개")
    print(f"    날짜 파싱 실패: {stats['parse_date_failed']}")
    print(f"    지운 옛 스레드 파일: {stats['stale_removed']}")

    return unreadable == 0


def _verify_threads(wg_key, out_dir):
    """스레드 파일이 지금의 정제 메시지와 맞는지 검사한다.

    누락(스레드에 없는 메시지) · 초과(정제 메시지에 없는 msg_id) · 중복(두 스레드 파일에 든 메시지)
    가 하나라도 있으면 False. 08 을 다시 돌리면 셋 다 0 이 된다.
    """
    if not out_dir.exists():
        print(f"  ✗ [{wg_key}] 스레드 파일 없음")
        return False

    messages, orphans, unreadable = load_messages(wg_key)
    if unreadable or not messages:
        print(f"  ✗ [{wg_key}] 검증할 유효 입력이 없거나 읽기 실패가 있습니다")
        return False
    orig_ids = {m.get("msg_id") for m in messages}
    by_id = {m['msg_id']: m for m in messages}

    thread_files = list(_owned_thread_files(out_dir).values())
    thread_msg_count = 0
    thread_msg_ids = set()
    issues = []
    for f in thread_files:
        try:
            if f.is_symlink():
                raise ValueError("스레드 파일은 심볼릭 링크를 사용할 수 없습니다")
            thread = json.loads(f.read_text(encoding='utf-8'))
            if (not isinstance(thread, dict) or thread.get('wg') != wg_key
                    or not isinstance(thread.get('thread_key'), str)
                    or not isinstance(thread.get('messages'), list)):
                raise ValueError("스레드 객체·WG·메시지 목록이 다릅니다")
            if (f.name != thread_filename(thread['thread_key'])
                    or type(thread.get('total_messages')) is not int
                    or thread['total_messages'] != len(thread['messages']) or not thread['messages']):
                raise ValueError("스레드 파일명 또는 메시지 수가 다릅니다")
            for index, m in enumerate(thread['messages']):
                if not isinstance(m, dict) or not isinstance(m.get('msg_id'), str):
                    raise ValueError("스레드 메시지 신원이 다릅니다")
                thread_msg_count += 1
                thread_msg_ids.add(m['msg_id'])
                source = by_id.get(m['msg_id'])
                if source is None:
                    continue
                fields = ('msg_id', 'archive_code', 'date_str', 'sender_raw', 'subject', 'body_original')
                if any(type(m.get(key)) is not type(source.get(key))
                       or m.get(key) != source.get(key) for key in fields):
                    raise ValueError("현재 정제 메시지와 스레드 본문·신원이 다릅니다")
                if (type(m.get('index')) is not int or m['index'] != index
                        or type(m.get('body_original_len')) is not int
                        or m['body_original_len'] != len(source['body_original'])
                        or normalize_subject(source['subject'])['thread_key'] != thread['thread_key']):
                    raise ValueError("스레드 위치·본문 길이·그룹이 다릅니다")
        except (OSError, ValueError) as exc:
            issues.append(f'{f.name}: {exc}')

    missing = orig_ids - thread_msg_ids
    extra = thread_msg_ids - orig_ids
    duplicated = thread_msg_count - len(thread_msg_ids)

    print(f"\n  [{wg_key}] 검증:")
    print(f"    정제 메시지: {len(messages)} (원본 없는 정제 파일 제외 {orphans} · 읽기 실패 {unreadable})")
    print(f"    스레드 수: {len(thread_files)}")
    print(f"    스레드 내 메시지 합: {thread_msg_count}")
    print(f"    고유 msg_id: {len(thread_msg_ids)}")
    print(f"    누락: {len(missing)}")
    print(f"    초과: {len(extra)}")
    print(f"    중복: {duplicated}")
    if missing:
        print(f"    누락 예시: {sorted(missing)[:5]}")
    if extra:
        print(f"    초과 예시: {sorted(extra)[:5]}")
    for issue in issues:
        print(f"    ✗ {issue}")
    ok = not missing and not extra and duplicated == 0 and unreadable == 0 and not issues
    if not ok:
        print(f"    ✗ 08 을 다시 돌리면 맞춰진다: --wg {wg_key}")
    return ok


def main():
    parser = argparse.ArgumentParser(description='이메일 스레드 재구성')
    parser.add_argument('--wg', default='RAN1')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()

    if args.wg.upper() == 'ALL':
        targets = list(WG_LIST_NAMES.keys())
    else:
        targets = [w.strip().upper() for w in args.wg.split(',')]
    invalid = [w for w in targets if w not in WG_LIST_NAMES]
    if invalid:
        print(f"✗ 잘못된 WG 이름: {invalid}")
        return 2

    failed_wgs = [wg for wg in targets if not build_threads_for_wg(wg, verify=args.verify)]
    if failed_wgs:
        print(f"✗ 실패가 있는 WG: {failed_wgs}")
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
