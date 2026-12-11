#!/usr/bin/env python3
"""09_link_thread_attachments.py — 스레드별 유의미 첨부 파일 심볼릭링크 생성.

배경: 입력 스레드 부재를 정상적인 무첨부 결과와 구별한다.
Spec: scripts/common/corpus-collection/docs/emails.md (첨부 파일).
Ontology: 없음. Cycle: 없음. LLM 호출: 없음.

스레드 JSON을 읽어 각 메시지의 첨부 중 유의미한 파일만
스레드 디렉토리에 심볼릭링크로 연결한다.

포함 기준:
  - 문서 파일 (.zip, .doc, .docx, .pdf, .xlsx, .ppt 등)
  - Tdoc/RP 첨부 (R1-, R2-, RP- 패턴)
  - CID 참조 이미지 (원문에서 [cid:파일명] 참조된 것)
  - 크기 5KB 이상이며 서명·파일명 필터를 통과한 이미지

제외 기준:
  - imageXXX.png/jpg/gif (CID 미참조)
  - 해시 32자 이미지 (서명)
  - smime.p7s, multipart_*, ATTxxxxx
  - 서명 해시 목록에 등록된 50KB 미만 이미지
  - 크기 1KB 미만 이미지

Usage:
    python3 src/scripts/emails/09_link_thread_attachments.py --wg RAN1
    python3 src/scripts/emails/09_link_thread_attachments.py --wg ALL
"""

import json
import re
import os
import hashlib
import argparse
import fcntl
import sys
from pathlib import Path
from common import WG_LIST_NAMES, data_raw_path, data_processed_path, log_path, safe_child_path

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / 'scripts/common/common'))
from atomic_io import write_text_atomic

# imageXXX 패턴
IMAGE_XXX_PATTERN = re.compile(r'^image\d{1,4}\.(png|jpg|gif|jpeg)$', re.IGNORECASE)
# 해시이름 이미지
HASH_NAME_PATTERN = re.compile(r'^[a-f0-9]{32}\.(jpg|png|gif|jpeg)$', re.IGNORECASE)
# 문서 확장자
DOC_EXTENSIONS = {'.zip', '.doc', '.docx', '.pdf', '.xlsx', '.xlsm', '.xls',
                  '.ppt', '.pptx', '.csv', '.txt', '.rtf', '.rar'}
# Tdoc/RP 패턴
TDOC_PATTERN = re.compile(r'^r[1-5]-\d+', re.IGNORECASE)
RP_PATTERN = re.compile(r'^rp-\d+', re.IGNORECASE)
# CID 참조 추출
CID_PATTERN = re.compile(r'\[?cid:([^\]@\s]+)')


def load_sig_hashes(wg_key):
    """서명 해시 목록 로드."""
    path = data_processed_path("emails", wg_key) / "sig_hashes.json"
    if path.exists():
        hashes = json.loads(path.read_text(encoding='utf-8'))
        if (not isinstance(hashes, list) or any(not isinstance(value, str)
                or re.fullmatch(r'[a-fA-F0-9]{32}', value) is None for value in hashes)):
            raise ValueError('서명 해시는 MD5 문자열 목록이어야 합니다')
        return {value.lower() for value in hashes}
    return set()


def get_cid_refs(body_original):
    """원문에서 CID 참조 파일명 추출."""
    refs = set()
    for m in CID_PATTERN.finditer(body_original or ""):
        fname = m.group(1).split('@')[0].lower()
        refs.add(fname)
    return refs


def is_meaningful(filepath, cid_refs, sig_hashes):
    """문서·본문 참조 이미지를 보존하고 알려진 서명 이미지를 거릅니다."""
    name = filepath.name.lower()
    size = filepath.stat().st_size

    # 무조건 제외
    if name.endswith('.p7s'):
        return False
    if name.startswith('multipart'):
        return False
    if name.startswith('att') and re.match(r'^att\d+', name):
        return False

    # 문서 파일 → 무조건 포함
    ext = filepath.suffix.lower()
    if ext in DOC_EXTENSIONS:
        return True

    # Tdoc/RP 패턴 → 무조건 포함
    if TDOC_PATTERN.match(name) or RP_PATTERN.match(name):
        return True

    # 이미지 파일: sig_hashes 매칭 우선 검사 (cid 참조보다 우선)
    if ext in ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.wmz'):
        # 1KB 미만 → 제외 (tracking pixel, spacer)
        if size < 1024:
            return False
        # sig_hashes 매칭 (50KB 미만 이미지만 hash 검사) → 제외 (회사 로고/배경)
        if sig_hashes and size < 51200:
            h = hashlib.md5(filepath.read_bytes()).hexdigest()
            if h in sig_hashes:
                return False

    # CID 참조된 파일 → 포함 (sig 매칭 후 통과한 것만)
    if name in cid_refs:
        return True

    # imageXXX 패턴 (CID 미참조) → 제외 (3자리 외 변종도 포함: image01/image0001)
    if IMAGE_XXX_PATTERN.match(name):
        return False

    # 해시이름 이미지 → 제외
    if HASH_NAME_PATTERN.match(name):
        return False

    # 이미지: 앞선 필터를 통과한 5KB 이상 파일 포함 (도표·스크린샷)
    if ext in ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.wmz'):
        if size >= 5120:
            return True
        return False

    # 기타 → 포함 (보수적)
    return True


def process_wg(wg_key):
    """특정 WG의 스레드별 첨부 심볼릭링크 생성."""
    # 단일 트리 구조 헬퍼 (CLAUDE.md 권장): {tsg_group}/{wg} 자동 계산
    thread_dir = data_processed_path("emails", wg_key) / "threads"
    attach_base = data_raw_path("emails", wg_key) / "attachments"
    log_dir = log_path("emails", wg_key)

    if not thread_dir.exists():
        print(f"  ✗ [{wg_key}] 스레드 디렉토리 없음")
        return 1

    lock_fd = os.open(thread_dir, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        return _link_threads(wg_key, thread_dir, attach_base, log_dir)
    finally:
        os.close(lock_fd)


def _link_threads(wg_key, thread_dir, attach_base, log_dir):
    sig_hashes = load_sig_hashes(wg_key)
    print(f"\n{'='*60}")
    print(f"[{wg_key}] 스레드별 첨부 심볼릭링크")
    print(f"  스레드: {thread_dir}")
    print(f"  첨부 원본: {attach_base}")
    print(f"  서명 해시: {len(sig_hashes)}개")
    print(f"{'='*60}")

    stats = {
        "threads_processed": 0,
        "threads_with_attachments": 0,
        "total_links": 0,
        "links_created": 0,
        "total_excluded": 0,
        "by_reason": {},
    }

    thread_files = sorted(thread_dir.glob("*.json"))
    if not thread_files:
        print(f"  ✗ [{wg_key}] 스레드 JSON이 없어 첨부 연결을 판정할 수 없음")
        return 1

    # 입력 전체를 먼저 확인하여 뒤쪽 손상 JSON 때문에 앞쪽 링크만 바뀌지 않도록 한다.
    for tf in thread_files:
        thread = json.loads(tf.read_text(encoding='utf-8'))
        if not isinstance(thread, dict) or not isinstance(thread.get('messages'), list):
            raise ValueError(f'스레드 messages 목록을 확인하세요: {tf}')
        identities = set()
        for msg in thread['messages']:
            if (not isinstance(msg, dict) or not all(isinstance(msg.get(key), str)
                    and msg[key].strip() for key in ('msg_id', 'archive_code'))
                    or msg.get('body_original') is not None and not isinstance(msg['body_original'], str)):
                raise ValueError(f'스레드 메시지 신원과 본문을 확인하세요: {tf}')
            identity = msg['archive_code'], msg['msg_id']
            if identity in identities:
                raise ValueError(f'스레드 메시지 신원이 중복됩니다: {tf}')
            identities.add(identity)
            safe_child_path(attach_base, identity[0], identity[1].replace('/', '_').replace('\\', '_'))

    for tf in thread_files:
        thread = json.loads(tf.read_text(encoding='utf-8'))
        thread_key = tf.stem  # 파일명 (확장자 제외)

        # 스레드별 첨부 디렉토리
        thread_attach_dir = safe_child_path(thread_dir, thread_key)
        links_created = 0
        links_present = 0

        # 전체 메시지의 CID 참조 수집
        all_cid_refs = set()
        attachments = []
        legacy_targets = {}
        for msg in thread['messages']:
            all_cid_refs.update(get_cid_refs(msg.get("body_original", "")))

        for msg in thread['messages']:
            msg_id = msg['msg_id'].replace('/', '_').replace('\\', '_')
            arc = msg['archive_code']
            msg_attach_dir = safe_child_path(attach_base, arc, msg_id)

            if not msg_attach_dir.exists():
                continue

            for attach_file in sorted(msg_attach_dir.iterdir()):
                if not attach_file.is_file():
                    continue

                if is_meaningful(attach_file, all_cid_refs, sig_hashes):
                    link_name = f"{msg_id}__{attach_file.name}"
                    legacy_targets.setdefault(link_name, set()).add(attach_file.resolve())
                    attachments.append((link_name, arc, attach_file))
                else:
                    stats["total_excluded"] += 1

        named = {}
        for legacy, arc, attach_file in attachments:
            # 같은 ID가 여러 아카이브에 있으면 아카이브 이름공간도 보존한다.
            name = f'{arc}__{legacy}' if len(legacy_targets[legacy]) > 1 else legacy
            if name in named:
                raise ValueError(f'첨부 링크 이름이 중복됩니다: {name}')
            named[name] = attach_file
        for name, attach_file in named.items():
            # 이름은 검증한 archive/msg ID와 실제 파일의 basename으로만 구성한다.
            # 기존 정상 링크는 원본 첨부 디렉터리로 향하므로 목적지 resolve 검사를 재사용하지 않는다.
            link_path = thread_attach_dir / name
            if link_path.exists() or link_path.is_symlink():
                if not link_path.is_symlink() or link_path.resolve() != attach_file.resolve():
                    raise ValueError(f'첨부 링크가 예상 원본과 다릅니다: {link_path}')
        for name, attach_file in named.items():
            thread_attach_dir.mkdir(parents=True, exist_ok=True)
            link_path = thread_attach_dir / name
            if not link_path.is_symlink():
                link_path.symlink_to(os.path.relpath(attach_file, thread_attach_dir))
                links_created += 1
            links_present += 1
        # 이전 버전이 충돌 전에 만든 단일 링크는 새 이름 둘을 게시한 뒤 정리한다.
        for legacy, sources in legacy_targets.items():
            if len(sources) > 1:
                old = thread_attach_dir / legacy
                if old.is_symlink() and old.resolve() in sources:
                    old.unlink()

        if links_present > 0:
            stats["threads_with_attachments"] += 1
        stats["total_links"] += links_present
        stats["links_created"] += links_created
        stats["threads_processed"] += 1

        if stats["threads_processed"] % 2000 == 0:
            print(f"  진행: {stats['threads_processed']}/{len(thread_files)} | 링크: {stats['total_links']}")

    print(f"\n  [{wg_key}] 링크 구성:")
    print(f"    스레드: {stats['threads_processed']}")
    print(f"    첨부 있는 스레드: {stats['threads_with_attachments']}")
    print(f"    심볼릭링크: {stats['total_links']}")
    print(f"    제외: {stats['total_excluded']}")

    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "09_link_attachments.json"
    write_text_atomic(log_file, json.dumps(stats, indent=2))
    print(f'  ✓ [{wg_key}] 링크 통계 게시 완료')
    return 0


def main():
    parser = argparse.ArgumentParser(description='스레드별 첨부 심볼릭링크')
    parser.add_argument('--wg', default='RAN1')
    args = parser.parse_args()

    if args.wg.upper() == 'ALL':
        # ALL은 공통 목록에 등록된 WG와 전체회의 메일링 리스트를 포함한다.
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
            result = process_wg(wg)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f'[{wg}] 실패: {exc}')
            result = 1
        failed = bool(result) or failed
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
