#!/usr/bin/env python3
"""08_build_threads.py — 정제 메시지의 제목·시간순 스레드 재구성.

배경: 입력 관측 실패 시 기존 스레드와 통계를 보존한다.
Spec: scripts/common/corpus-collection/docs/emails.md (스레드 재구성).
Ontology: 없음. Cycle: 없음. LLM 호출: 없음.

인용문 제거된 정제 메시지(data_processed)를 읽어 Subject 기반으로 스레드를 그룹핑하고,
시간순 정렬하여 대화 흐름을 재구성한다.

Usage:
    python3 src/scripts/emails/08_build_threads.py --wg RAN1
    python3 src/scripts/emails/08_build_threads.py --wg ALL
    python3 src/scripts/emails/08_build_threads.py --wg RAN1 --verify
"""

import json
import re
import argparse
import fcntl
import os
import shutil
import tempfile
from datetime import datetime
from email.utils import parsedate_to_datetime
from collections import defaultdict
from pathlib import Path
from common import WG_LIST_NAMES, data_raw_path, data_processed_path, log_path, write_atomic

# Subject 정규화: prefix 제거 패턴
PREFIX_PATTERN = re.compile(
    r'^(?:Re:|RE:|Fwd:|FW:|答复:|回复:|'
    r'\[EXT(?:ERNAL)?\]\s*'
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
# CT6: C6-xxxxxx, TSG_CT: CP-xxxxxx, TSG_SA: SP-xxxxxx, TSG_RAN: RP-xxxxxx, RAN3: CB:#NN
INLINE_TDOC_PATTERNS = [
    re.compile(r'\b([RCS][1-9]?[1-6]?-\d{4,7}[a-z]*)\b'),     # R1-XXXXXX, S2-XXXXXXX, C1-XXXXXX, C6-XXXXXX
    re.compile(r'\b((?:SP|CP|RP)-\d{6,7})\b'),                 # plenary tdocs
    re.compile(r'\bCB:?\s*#\s*(\d+(?:[_-][A-Za-z0-9]+)?)'),    # RAN3 CB:#NN
    re.compile(r'\b(R5[A-Z]?-\d{4,7}[a-z]*)\b'),               # RAN5 R5S- 변종 (메모리 패턴 6)
]
SPEC_RE = re.compile(
    r'(?:TS\s*|TR\s*|3GPP\s+(?:TS|TR)\s*)?'
    r'((?:21|22|23|24|25|26|28|29|31|32|33|35|36|37|38|41|42|43|45|46|47|48|49|50|51|52)'
    r'\.\d{3}(?:-\d+)?)',
    re.IGNORECASE,
)


def normalize_subject(subject: str) -> dict:
    """Subject를 정규화하여 스레드 그룹핑 키와 메타데이터를 반환."""
    subject = subject or ""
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


def _message_identity(message):
    """아카이브 내 ID를 비교하며, 예전 무아카이브 레코드는 빈 이름공간으로 둔다."""
    if not isinstance(message, dict):
        raise ValueError('메시지 JSON은 객체여야 합니다')
    archive, msg_id = message.get('archive_code', ''), message.get('msg_id')
    if not isinstance(archive, str) or not isinstance(msg_id, str) or not msg_id.strip():
        raise ValueError('메시지의 archive_code와 msg_id를 확인하세요')
    return archive, msg_id


def _publish_threads(wg_key, messages, out_dir, log_dir):
    """새 JSON 묶음과 통계를 준비하고, 게시 오류 시 이전 파일을 복원한다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    lock_fd = os.open(out_dir, os.O_RDONLY | os.O_DIRECTORY)
    stage = log_stage = None
    keep_recovery = False
    log_file = log_dir / '08_build_threads.json'
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        for path in [*out_dir.glob('*.json'), log_file]:
            if (path.exists() or path.is_symlink()) and (not path.is_file() or path.is_symlink()):
                raise ValueError(f'기존 생성 파일이 일반 파일이 아닙니다: {path}')
        stage = Path(tempfile.mkdtemp(prefix='.threads-build-', dir=out_dir.parent))
        log_stage = Path(tempfile.mkdtemp(prefix='.threads-log-', dir=log_dir))
        generated, backup = stage / 'generated', stage / 'previous'
        backup.mkdir()
        _write_threads(wg_key, messages, generated, log_stage)
        generated_files = sorted(generated.glob('*.json'))
        had_log = log_file.exists()
        try:
            if had_log:
                os.replace(log_file, log_stage / 'previous.json')
            for path in sorted(out_dir.glob('*.json')):
                os.replace(path, backup / path.name)
            for path in generated_files:
                os.replace(path, out_dir / path.name)
            os.replace(log_stage / log_file.name, log_file)
        except BaseException as original:
            restore_errors = []
            # rename가 실제 끝난 직후 중단될 수 있으므로 Python 장부 대신 경로를 본다.
            for path in reversed(generated_files):
                try:
                    if not path.exists():
                        (out_dir / path.name).unlink(missing_ok=True)
                except BaseException as exc:
                    restore_errors.append(exc)
            for path in sorted(backup.glob('*.json')):
                try:
                    os.replace(path, out_dir / path.name)
                except BaseException as exc:
                    restore_errors.append(exc)
            try:
                if (log_stage / 'previous.json').exists():
                    os.replace(log_stage / 'previous.json', log_file)
                elif not had_log and not (log_stage / log_file.name).exists():
                    log_file.unlink(missing_ok=True)
            except BaseException as exc:
                restore_errors.append(exc)
            if restore_errors:
                keep_recovery = True
                raise RuntimeError(f'스레드 복원 실패; 복구 파일 보존: {stage}, {log_stage}') from original
            raise
        print(f'  ✓ [{wg_key}] 스레드와 통계 게시 완료')
        return 0
    finally:
        try:
            if not keep_recovery:
                if stage is not None:
                    shutil.rmtree(stage)
                if log_stage is not None:
                    shutil.rmtree(log_stage)
        finally:
            os.close(lock_fd)


def build_threads_for_wg(wg_key, verify=False):
    """특정 WG의 스레드 재구성."""
    proc_dir = data_processed_path("emails", wg_key) / "messages"
    out_dir = data_processed_path("emails", wg_key) / "threads"
    log_dir = log_path("emails", wg_key)

    if not proc_dir.exists():
        print(f"  ✗ [{wg_key}] 정제 데이터 없음: {proc_dir}")
        return 1

    if verify:
        return _verify_threads(wg_key, proc_dir, out_dir)

    # NR 이후 메시지만 대상: raw의 (archive_code, msg_id)로 필터링
    raw_dir = data_raw_path("emails", wg_key) / "messages"
    raw_msg_ids = None
    input_errors = []
    proc_files = list(proc_dir.rglob("*.json"))
    if not proc_files:
        print(f"  ✗ [{wg_key}] 정제 메시지 JSON 없음: {proc_dir}")
        return 1
    if raw_dir.exists():
        raw_msg_ids = set()
        for f in raw_dir.rglob("*.json"):
            try:
                d = json.loads(f.read_text(encoding='utf-8'))
                raw_msg_ids.add(_message_identity(d))
            except (OSError, UnicodeError, ValueError, TypeError) as exc:
                input_errors.append((f, exc))

    # 1. 모든 메시지 로드
    print(f"\n{'='*60}")
    print(f"[{wg_key}] 스레드 재구성")
    print(f"  입력: {proc_dir}")
    print(f"  출력: {out_dir}")
    if raw_msg_ids is not None:
        print(f"  NR 필터: {len(raw_msg_ids)}개 (raw 기준)")
    print(f"{'='*60}")

    print("  메시지 로딩 중...")
    messages = []
    identities = set()
    for f in proc_files:
        try:
            d = json.loads(f.read_text(encoding='utf-8'))
            identity = _message_identity(d)
            if identity in identities:
                raise ValueError('중복 메시지 신원입니다')
            identities.add(identity)
            for field in ('subject', 'date_str', 'sender_raw', 'body_original'):
                if d.get(field) is not None and not isinstance(d[field], str):
                    raise ValueError(f'{field}는 문자열이어야 합니다')
            # NR 필터링: 같은 아카이브에 있는 메시지만 포함
            if raw_msg_ids is not None and identity not in raw_msg_ids:
                continue
            messages.append(d)
        except (OSError, UnicodeError, ValueError, TypeError) as exc:
            input_errors.append((f, exc))

    if input_errors:
        for path, exc in input_errors:
            print(f"  ✗ [{wg_key}] 입력 읽기 실패: {path}: {exc}")
        return 1
    if not messages:
        print(f"  ✗ [{wg_key}] 선택된 메시지가 없어 기존 스레드를 보존합니다")
        return 1

    print(f"  로드: {len(messages)}개")

    return _publish_threads(wg_key, messages, out_dir, log_dir)


def _write_threads(wg_key, messages, out_dir, log_dir):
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
    out_dir.mkdir(parents=True, exist_ok=True)

    stats = {
        "total_threads": 0,
        "total_messages": 0,
        "single_msg_threads": 0,
        "max_thread_size": 0,
        "parse_date_failed": 0,
    }

    from datetime import timezone as _tz
    _FAR_FUTURE = datetime(9999, 1, 1, tzinfo=_tz.utc)

    for thread_key, msgs in thread_map.items():
        # 시간대가 다른 메시지도 실제 시각 순서로 정렬하도록 UTC로 변환한다.
        # 시간대 없는 날짜는 UTC로 해석하고, 파싱하지 못한 날짜는 뒤에 둔다.
        def sort_key(m):
            dt = m.get("_date_parsed")
            if dt is None:
                stats["parse_date_failed"] += 1
                return _FAR_FUTURE
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=_tz.utc)
            return dt.astimezone(_tz.utc)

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

        # SPEC_RE에 등록된 시리즈와 다중 부분 규격 번호를 추출한다.
        # TS/TR/3GPP 접두사는 제외해 같은 규격 번호의 중복을 제거한다.
        spec_refs = set()
        for m in msgs:
            text = (m.get("subject", "") or "") + "\n" + (m.get("body_original", "") or "")
            for match in SPEC_RE.finditer(text):
                # group(1) = '23.501' (정규화, prefix 제거)
                spec_refs.add(match.group(1).strip())

        # 아카이브 코드 수집
        archive_codes = sorted(set(m.get("archive_code", "") for m in msgs))

        # 날짜 범위
        dated = [m for m in msgs if m.get("_date_parsed")]
        earliest = dated[0]["_date_parsed"].isoformat() if dated else None
        latest = dated[-1]["_date_parsed"].isoformat() if dated else None

        # 모든 메시지에서 대괄호 식별자와 괄호 밖의 기고문 번호를 모은다.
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
                "archive_code": m.get("archive_code", ""),
                "date_str": m.get("date_str"),
                "date_parsed": m["_date_parsed"].isoformat() if m.get("_date_parsed") else None,
                "sender_raw": m.get("sender_raw"),
                "subject": m.get("subject"),
                "round_num": m.get("_norm", {}).get("round_num"),
                "body_original": m.get("body_original", ""),
                "body_original_len": len(m.get("body_original") or ""),
            })

        # 파일명: thread_key의 안전한 해시
        import hashlib
        thread_hash = hashlib.md5(thread_key.encode()).hexdigest()[:12]
        safe_key = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', thread_key)[:80]
        out_path = out_dir / f"{safe_key}_{thread_hash}.json"
        write_atomic(out_path, json.dumps(thread, ensure_ascii=False, indent=2))

    print(f"\n  [{wg_key}] 스레드 준비:")
    print(f"    스레드: {stats['total_threads']}")
    print(f"    메시지: {stats['total_messages']}")
    print(f"    단독 스레드: {stats['single_msg_threads']} ({stats['single_msg_threads']*100/max(stats['total_threads'],1):.0f}%)")
    print(f"    최대 스레드: {stats['max_thread_size']}개")
    print(f"    날짜 파싱 실패: {stats['parse_date_failed']}")

    # 로그 저장
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "08_build_threads.json"
    write_atomic(log_file, json.dumps(stats, indent=2))
    return 0


def _verify_threads(wg_key, proc_dir, out_dir):
    """스레드 재구성 검증."""
    if not out_dir.exists():
        print(f"  ✗ [{wg_key}] 스레드 파일 없음")
        return 1

    # 원본 메시지 수
    proc_files = list(proc_dir.rglob("*.json"))
    orig_count = len(proc_files)

    # 스레드 파일에서 메시지 수 합산
    thread_files = list(out_dir.glob("*.json"))
    thread_msg_count = 0
    thread_msg_ids = set()
    max_thread = 0

    try:
        for f in thread_files:
            d = json.loads(f.read_text(encoding="utf-8"))
            msgs = d["messages"]
            if not isinstance(msgs, list):
                raise ValueError(f"messages는 배열이어야 합니다: {f}")
            thread_msg_count += len(msgs)
            max_thread = max(max_thread, len(msgs))
            thread_msg_ids.update(_message_identity(m) for m in msgs)

        # 생성 경로와 같은 NR 필터를 적용해 선택된 입력끼리 대조합니다.
        raw_dir = data_raw_path("emails", wg_key) / "messages"
        raw_files = list(raw_dir.rglob("*.json")) if raw_dir.exists() else []
        raw_ids = None
        if raw_dir.exists():
            raw_ids = {_message_identity(json.loads(f.read_text(encoding="utf-8"))) for f in raw_files}
        original = [_message_identity(json.loads(f.read_text(encoding="utf-8"))) for f in proc_files]
        selected = [key for key in original if raw_ids is None or key in raw_ids]
        orig_ids = set(selected)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"  ✗ [{wg_key}] 검증 입력 오류: {exc}")
        return 1

    missing = orig_ids - thread_msg_ids
    extra = thread_msg_ids - orig_ids

    print(f"\n  [{wg_key}] 검증:")
    print(f"    원본 메시지: {orig_count}")
    print(f"    스레드 수: {len(thread_files)}")
    print(f"    스레드 내 메시지 합: {thread_msg_count}")
    print(f"    고유 msg_id: {len(thread_msg_ids)}")
    print(f"    누락: {len(missing)}")
    print(f"    초과: {len(extra)}")
    if missing:
        print(f"    누락 예시: {list(missing)[:5]}")
    duplicate_count = thread_msg_count - len(thread_msg_ids)
    print(f"    중복 메시지: {duplicate_count}")
    return int(not proc_files or not selected or bool(missing or extra)
               or duplicate_count > 0 or len(selected) != len(orig_ids))


def main():
    parser = argparse.ArgumentParser(description='이메일 스레드 재구성')
    parser.add_argument('--wg', default='RAN1')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()

    if args.wg.upper() == 'ALL':
        targets = list(WG_LIST_NAMES.keys())
    else:
        targets = [w.strip().upper() for w in args.wg.split(',')]

    failed = False
    for wg in targets:
        if wg not in WG_LIST_NAMES:
            print(f"✗ 잘못된 WG: {wg}")
            failed = True
            continue
        try:
            result = build_threads_for_wg(wg, verify=args.verify)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f'[{wg}] 실패: {exc}')
            result = 1
        if result:
            failed = True
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
