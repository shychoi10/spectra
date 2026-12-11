#!/usr/bin/env python3
"""verify_normalization.py — Phase-0 Transformation 정규화 무결성 게이트 (read-only)

10_normalize_threads.py 산출(data/corpus/tsg/RAN/email/{wg}/)을 Phase-1(KG) 착수 전 게이트로 검증한다.
5개 불변식을 PASS/FAIL 로 판정 — 하나라도 FAIL 이면 다음 Phase 금지(§3.5).

  C1 메시지 보존: sum(total_messages)=messages_out ∧ messages_out=messages_in−dedup_removed.
  C2 스레드 경계 무변: 출력 스레드 수 = 입력 extracted 스레드 수(플래그-only=경계 0변경).
  C3 스키마 계약: 모든 레코드가 동결 12키 + 가산 7키 보유, 타입 정합, per-record dedup 회계 일치.
  C4 masking 리포트 정합: email_plaintext_leaks=0 ∧ 리포트 수치=재측정치.
  C5 첨부 broken symlink=0 (N4 relink 결과; threads/ 트리 재스캔).

Spec: docs/tsg/RAN/email/RAN1/phase-0/README.md (정규화 무결성 게이트)
Ontology: 해당 없음
Cycle: 해당 없음
배경: 정규화는 결정적이나 Phase-1 이 소비하기 전 SSoT 계약 준수를 기계검증해야 KG 에 오류가 굳지 않음.
사용: python3 scripts/tsg/RAN/email/common/phase-0/verify_normalization.py --wg RAN1
LLM 호출: 없음 (순수 검증, read-only)
"""
from __future__ import annotations

from collections import Counter
import argparse
import hashlib
import json

from common import (WG_LIST_NAMES, WORKSPACE_ROOT, audit_log_path, derived_path,
                    load_draft_thread, unit_path)
from atomic_io import write_json_atomic

FROZEN_KEYS = [
    "thread_key", "wg", "subject", "total_messages", "earliest_date",
    "latest_date", "participants", "participant_count", "archive_codes",
    "bracket_ids", "spec_refs", "messages",
]
ADDED_KEYS = [
    "meeting_anchors", "spec_anchors", "participant_keys",
    "overmerge_suspect", "overmerge_signals", "messages_in", "dedup_removed",
]
MSG_BASE_KEYS = [
    "index", "msg_id", "archive_code", "date_str", "date_parsed",
    "sender_raw", "subject", "round_num", "body_original", "body_original_len",
]


def _record_errors(record, wg):
    """집계 전에 동결 필드와 가산 회계의 네이티브 JSON 타입을 확인한다."""
    if not isinstance(record, dict):
        return ['record not object']
    errors = [f'missing {key}' for key in FROZEN_KEYS + ADDED_KEYS if key not in record]
    if record.get('wg') != wg:
        errors.append('WG mismatch')
    for key in ('thread_key', 'subject'):
        if not isinstance(record.get(key), str):
            errors.append(f'{key} not string')
    for key in ('earliest_date', 'latest_date'):
        if record.get(key) is not None and not isinstance(record[key], str):
            errors.append(f'{key} not string/null')
    for key in ('total_messages', 'messages_in', 'dedup_removed', 'participant_count'):
        if type(record.get(key)) is not int or record[key] < 0:
            errors.append(f'{key} not nonnegative int')
    for key in ('participants', 'archive_codes', 'bracket_ids', 'spec_refs',
                'meeting_anchors', 'spec_anchors', 'participant_keys'):
        if not isinstance(record.get(key), list) or any(not isinstance(x, str) for x in record[key]):
            errors.append(f'{key} not string list')
    if type(record.get('overmerge_suspect')) is not bool:
        errors.append('overmerge_suspect not bool')
    if not isinstance(record.get('overmerge_signals'), dict):
        errors.append('overmerge_signals not object')
    messages = record.get('messages')
    if not isinstance(messages, list) or not messages:
        errors.append('messages not nonempty list')
    else:
        for message in messages:
            if not isinstance(message, dict) or any(key not in message for key in MSG_BASE_KEYS):
                errors.append('message missing base fields')
                continue
            for key in ('msg_id', 'archive_code', 'date_str', 'sender_raw', 'subject', 'body_original'):
                if not isinstance(message[key], str):
                    errors.append(f'message {key} not string')
            for key in ('index', 'body_original_len'):
                if type(message[key]) is not int or message[key] < 0:
                    errors.append(f'message {key} not nonnegative int')
            for key in ('date_parsed', 'round_num'):
                value = message[key]
                kind = str if key == 'date_parsed' else int
                if value is not None and type(value) is not kind:
                    errors.append(f'message {key} type mismatch')
            if 'duplicate_archive_codes' in message and (
                    not isinstance(message['duplicate_archive_codes'], list)
                    or any(not isinstance(code, str) for code in message['duplicate_archive_codes'])):
                errors.append('duplicate_archive_codes not string list')
    if not errors:
        if record['total_messages'] != len(messages):
            errors.append('total_messages != len(messages)')
        if record['messages_in'] - record['dedup_removed'] != record['total_messages']:
            errors.append('in-removed != total')
        if record['participant_count'] != len(record['participants']):
            errors.append('participant_count mismatch')
    return errors


def _frozen_signature(record):
    # 본문 전체를 Counter에 유지하지 않고 직렬화 조각을 순서대로 비교 지문에 넣는다.
    digest = hashlib.sha256()
    encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=False, allow_nan=False)
    for piece in encoder.iterencode({key: record[key] for key in FROZEN_KEYS}):
        digest.update(piece.encode('utf-8'))
    return digest.digest()


def _expected_frozen(record):
    """정규화의 keep-first 네 필드 계약과 제거본 archive 출처를 독립 재측정한다."""
    if any(key not in record for key in FROZEN_KEYS):
        raise ValueError('원본 스레드의 동결 필드가 없습니다')
    if type(record['total_messages']) is not int or record['total_messages'] != len(record['messages']):
        raise ValueError('원본 스레드의 메시지 수가 다릅니다')
    kept, identities = [], {}
    for message in record['messages']:
        key = tuple(message.get(name, '') for name in ('sender_raw', 'subject', 'date_parsed', 'body_original'))
        if any(value is not None and not isinstance(value, str) for value in key):
            raise ValueError('원본 메시지의 dedup 필드 타입이 다릅니다')
        if key in identities:
            identities[key].setdefault('duplicate_archive_codes', []).append(message['archive_code'])
        else:
            # 새 dict/list를 사용하여 원본 레코드의 provenance를 바꾸지 않는다.
            copy = dict(message)
            if 'duplicate_archive_codes' in copy:
                copy['duplicate_archive_codes'] = list(copy['duplicate_archive_codes'])
            identities[key] = copy
            kept.append(copy)
    expected = {**record, 'total_messages': len(kept), 'messages': kept,
                'messages_in': len(record['messages']), 'dedup_removed': len(record['messages']) - len(kept),
                'meeting_anchors': [], 'spec_anchors': [], 'participant_keys': [],
                'overmerge_suspect': False, 'overmerge_signals': {}}
    if _record_errors(expected, record['wg']):
        raise ValueError('원본 스레드 스키마가 다릅니다')
    return _frozen_signature(expected)


def _verify(wg):
    tdir = unit_path(wg)
    jsonl = tdir / 'threads.jsonl'
    inputs = [jsonl, tdir / 'manifest.json', tdir / 'masking_missing_report.json']
    if any(path.is_symlink() or not path.is_file() for path in inputs):
        raise ValueError('정규화 산출물은 세 일반 파일이 필요합니다')
    manifest = json.loads(inputs[1].read_text(encoding='utf-8'))
    masking = json.loads(inputs[2].read_text(encoding='utf-8'))
    if not isinstance(manifest, dict) or not isinstance(masking, dict):
        raise ValueError('정규화 리포트는 객체여야 합니다')
    if manifest.get('wg') != wg or masking.get('wg') != wg:
        raise ValueError('정규화 리포트 WG가 다릅니다')
    mc = manifest.get('counts')
    if not isinstance(mc, dict) or any(type(mc.get(key)) is not int or mc[key] < 0 for key in (
            'messages_out', 'messages_in', 'dedup_removed', 'threads', 'overmerge_suspect_threads', 'parse_failures')):
        raise ValueError('manifest 수량은 음수가 아닌 정수여야 합니다')
    if mc['parse_failures']:
        raise ValueError('manifest에 입력 파싱 실패가 있습니다')
    if any(type(masking.get(key)) is not int or masking[key] < 0 for key in (
            'email_plaintext_leaks', 'messages_out', 'messages_in', 'dedup_removed',
            'participant_instances', 'empty_body_messages')):
        raise ValueError('masking 수량은 음수가 아닌 정수여야 합니다')
    for key in ('empty_body_pct', 'email_masked_pct'):
        value = masking.get(key)
        if value is not None and type(value) not in (int, float):
            raise ValueError('masking 비율은 수 또는 null이어야 합니다')

    threads_root = derived_path(wg) / 'threads'
    if not threads_root.is_dir():
        raise ValueError('원본 스레드 디렉터리가 없습니다')
    expected_threads, expected_content = Counter(), Counter()
    for path in sorted(threads_root.glob('*.json')):
        record = load_draft_thread(path, wg)
        if record is None:
            continue
        expected_threads[(record['thread_key'], len(record['messages']))] += 1
        expected_content[_expected_frozen(record)] += 1
    n_extracted_threads = sum(expected_threads.values())
    if not n_extracted_threads:
        raise ValueError('검증할 원본 스레드가 없습니다')
    output_threads, output_content = Counter(), Counter()
    participant_instances = empty_body = overmerge = 0
    results, schema_errors = [], []
    n_threads = sum_total = sum_in = sum_removed = leaks = 0
    with jsonl.open(encoding='utf-8') as source:
        for line in source:
            record = json.loads(line)
            if not isinstance(record, dict):
                raise ValueError('정규 스레드는 객체여야 합니다')
            n_threads += 1
            errors = _record_errors(record, wg)
            if errors:
                schema_errors.extend(errors)
                continue
            output_threads[(record['thread_key'], record['messages_in'])] += 1
            output_content[_frozen_signature(record)] += 1
            participant_instances += len(record['participants'])
            empty_body += sum(not message['body_original'].strip() for message in record['messages'])
            overmerge += record['overmerge_suspect']
            leaks += sum('[log in to unmask]' not in participant and '@' in participant
                         for participant in record['participants'])
            sum_total += record['total_messages']
            sum_in += record['messages_in']
            sum_removed += record['dedup_removed']

    # C1 메시지 보존
    c1 = (sum_total == mc["messages_out"]
          and mc["messages_out"] == mc["messages_in"] - mc["dedup_removed"]
          and sum_in == mc["messages_in"]
          and sum_removed == mc["dedup_removed"]
          and output_content == expected_content)
    results.append(("C1 message-preservation",
                    c1,
                    f"sum_total={sum_total} out={mc['messages_out']} in={mc['messages_in']} removed={mc['dedup_removed']} frozen_content_match={output_content == expected_content}"))

    # C2 스레드 경계 무변
    c2 = (n_threads == n_extracted_threads == mc["threads"] and output_threads == expected_threads)
    results.append(("C2 thread-boundary-unchanged",
                    c2,
                    f"out_threads={n_threads} extracted_threads={n_extracted_threads} manifest={mc['threads']}"))

    # C3 스키마 계약
    c3 = (len(schema_errors) == 0)
    results.append(("C3 schema-contract",
                    c3,
                    f"errors={len(schema_errors)}" + ("" if c3 else f" e.g. {schema_errors[:3]}")))

    # C4 masking 리포트 정합
    c4 = (masking["email_plaintext_leaks"] == 0 and leaks == 0
          and masking["messages_out"] == mc["messages_out"]
          and masking["messages_in"] == sum_in
          and masking["dedup_removed"] == sum_removed
          and masking["participant_instances"] == participant_instances
          and masking["empty_body_messages"] == empty_body
          and masking["empty_body_pct"] == (round(100.0 * empty_body / sum_total, 4) if sum_total else None)
          and masking["email_masked_pct"] == (round(100.0 * (participant_instances - leaks) / participant_instances, 4) if participant_instances else None)
          and mc["overmerge_suspect_threads"] == overmerge)
    results.append(("C4 masking-report-consistency",
                    c4,
                    f"report_leaks={masking['email_plaintext_leaks']} rescan_leaks={leaks} empty_body={masking['empty_body_messages']}"))

    # C5 broken symlink (N4)
    broken = 0
    for p in threads_root.rglob("*"):
        if p.is_symlink() and not p.exists():
            broken += 1
    c5 = (broken == 0)
    results.append(("C5 attachment-symlinks-intact", c5, f"broken_symlinks={broken}"))

    all_pass = all(ok for _, ok, _ in results)
    print(f"=== Transformation 정규화 무결성 게이트 — {wg} ===")
    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:34} {detail}")
    print(f"\n  RESULT: {'ALL PASS' if all_pass else 'FAIL — Phase-1 금지'}")

    out = {"wg": wg, "all_pass": all_pass,
           "checks": [{"name": n, "pass": ok, "detail": d} for n, ok, d in results]}
    logdir = audit_log_path()
    logdir.mkdir(parents=True, exist_ok=True)
    out_path = logdir / f"normalization_integrity_{wg}.json"
    write_json_atomic(out_path, out)
    print(f"\n[written] {out_path.relative_to(WORKSPACE_ROOT)}")
    return 0 if all_pass else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--wg', required=True, type=str.upper, choices=list(WG_LIST_NAMES))
    args = ap.parse_args()
    try:
        return _verify(args.wg)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'✗ [{args.wg}] 정규화 검증 오류: {exc}')
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
