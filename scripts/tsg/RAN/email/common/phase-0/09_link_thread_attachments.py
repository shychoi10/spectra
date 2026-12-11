#!/usr/bin/env python3
"""
스레드별 유의미 첨부 파일 심볼릭링크 생성

스레드 JSON을 읽어 각 메시지의 첨부 중 유의미한 파일만
스레드 디렉토리에 심볼릭링크로 연결한다.

판정 순서(위에서부터 처음 일치하는 규칙을 적용한다):
  1. 제외: smime .p7s, multipart*, ATT 숫자 이름
  2. 포함: 문서 파일 (.zip, .doc, .docx, .pdf, .xlsx, .ppt 등), Tdoc/RP 이름 (R1-~R5-, RP-)
  3. 제외: 1KB 미만 이미지, 서명 해시 목록(derived 의 sig_hashes.json)에 든 50KB 미만 이미지
  4. 포함: 원문에서 [cid:파일명] 으로 참조된 파일
  5. 제외: imageNNN 이름(CID 미참조), 32자 해시 이름 이미지
  6. 이미지는 5KB 이상만 포함, 그 밖의 파일은 포함

현재 입력과 목적지를 먼저 검증한 뒤 링크와 입력·출력 경로 검증 기록을 저장한다. 이전 생성 링크는 원본 첨부
위치와 생성 이름으로 식별해 정리한다. 사용자 파일·링크는 보존하고 비어 있는 생성 폴더를 정리한다.

Usage:
    python3 scripts/tsg/RAN/email/common/phase-0/09_link_thread_attachments.py --wg RAN1
    python3 scripts/tsg/RAN/email/common/phase-0/09_link_thread_attachments.py --wg ALL

## Changelog
- idempotent 재생성: 기존 심링크가 stale 타깃을 인코딩(예: raw 디렉토리 재편으로
  attachments 경로 이동)해 dangling 이 되어도, 현재 source_path 기준 타깃과 비교해
  다르거나 깨졌으면 재생성한다. 이전에는 `if not link_path.exists()` 가드가 dangling
  심링크를 "부재"로 오판 → symlink_to 가 FileExistsError. 정규화 무결성 게이트 C5
  (broken_symlinks=0, verify_normalization.py)의 링크 복구 경로.
"""

import json
import re
import os
import sys
import hashlib
import argparse
import fcntl
import shutil
import tempfile
from pathlib import Path
from common import WG_LIST_NAMES, ARCHIVE_CODE_RE, source_path, derived_path, log_path, WORKSPACE_ROOT, load_draft_thread

sys.path.insert(0, str(WORKSPACE_ROOT / 'scripts' / 'common' / 'common'))
from atomic_io import write_json_atomic

THREAD_NAME = re.compile(r'.+_[0-9a-f]{12}')

# imageNNN 이름 (인라인 이미지의 메일 클라이언트 기본 이름, 자릿수 변종 포함)
IMAGE_NNN_PATTERN = re.compile(r'^image\d{1,4}\.(png|jpg|jpeg|gif)$', re.IGNORECASE)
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
    path = derived_path(wg_key) / "sig_hashes.json"
    if path.is_symlink():
        raise ValueError('서명 해시 목록은 일반 파일이어야 합니다')
    if path.exists():
        values = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(values, list) or any(not isinstance(v, str) or not re.fullmatch(r'[0-9a-f]{32}', v) for v in values):
            raise ValueError('서명 해시 목록 형식이 다릅니다')
        return set(values)
    return set()


def get_cid_refs(body_original):
    """원문에서 CID 참조 파일명 추출."""
    refs = set()
    for m in CID_PATTERN.finditer(body_original or ""):
        fname = m.group(1).split('@')[0].lower()
        refs.add(fname)
    return refs


def is_meaningful(filepath, cid_refs, sig_hashes):
    """파일이 유의미한지 판별한다(순서는 모듈 docstring).

    서명 해시 검사를 CID 참조보다 먼저 한다. 서명의 로고·배경 이미지도 본문에서 CID 로
    참조되기 때문이다.
    """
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
    if IMAGE_NNN_PATTERN.match(name):
        return False

    # 해시이름 이미지 → 제외
    if HASH_NAME_PATTERN.match(name):
        return False

    # 이미지: 5KB 이상 고유 이미지 → 포함 (도표·스크린샷)
    if ext in ('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.wmz'):
        if size >= 5120:
            return True
        return False

    # 기타 → 포함 (보수적)
    return True


def _component(value):
    return (isinstance(value, str) and bool(value) and value not in ('.', '..')
            and not any(c in '/\\' or ord(c) < 32 for c in value))


def _owned_link(path, attach_base):
    """현재 원본 첨부 위치와 생성 이름이 함께 일치하는 링크만 정리한다."""
    if not path.is_symlink():
        return False
    try:
        parts = path.resolve(strict=False).relative_to(attach_base).parts
    except (OSError, RuntimeError, ValueError):
        return False
    return len(parts) == 3 and path.name == f'{parts[1]}__{parts[2]}'


def _publish_links(thread_dir, operations, receipt, stats):
    """준비한 링크와 처리 기록을 저장한다. 저장 중 예외가 발생하면 이전 상태로 복원을 시도한다.

    복원에도 실패하면 백업 디렉토리를 보존하고 RuntimeError를 발생시킨다.
    """
    work = Path(tempfile.mkdtemp(prefix='.links-', dir=thread_dir.parent))
    installed, created_dirs, staged = [], [], []
    preserve = False
    try:
        for index, (target, value) in enumerate(operations.items()):
            if target.parent.is_symlink() or (target.exists() and not target.is_symlink()):
                raise ValueError(f'링크 목적지가 사용자 파일/폴더와 충돌합니다: {target}')
            candidate = work / f'next-{index}'
            if value is not None:
                candidate.symlink_to(value)
            backup = work / f'previous-{index}'
            if target.is_symlink():
                backup.symlink_to(os.readlink(target))
            staged.append((target, candidate if value is not None else None,
                           backup if backup.is_symlink() else None))
        candidate = work / 'receipt.json'
        write_json_atomic(candidate, stats)
        if receipt.parent.is_symlink() or receipt.is_symlink() or (receipt.exists() and not receipt.is_file()):
            raise ValueError(f'입력·출력 경로 검증 기록의 목적지가 일반 파일이 아닙니다: {receipt}')
        backup = work / 'previous-receipt'
        if receipt.exists():
            os.link(receipt, backup)
            candidate.chmod(receipt.stat().st_mode & 0o777)
        staged.append((receipt, candidate, backup if backup.exists() else None))
        try:
            for target, candidate, backup in staged:
                if not target.parent.exists():
                    target.parent.mkdir(parents=True)
                    created_dirs.append(target.parent)
                installed.append((target, backup))
                if candidate is None:
                    target.unlink()
                else:
                    os.replace(candidate, target)
        except BaseException as original:
            errors = []
            for target, backup in reversed(installed):
                try:
                    if backup is not None:
                        os.replace(backup, target)
                    elif target.is_symlink() or target.exists():
                        target.unlink()
                except BaseException as exc:
                    errors.append(str(exc))
            for directory in reversed(created_dirs):
                try:
                    directory.rmdir()
                except OSError:
                    pass
            if errors:
                preserve = True
                raise RuntimeError(f'링크 복구 실패; 백업 보존: {work}; {errors}') from original
            raise
    finally:
        if not preserve:
            shutil.rmtree(work)


def process_wg(wg_key):
    """특정 WG의 스레드별 첨부 심볼릭링크 생성.

    반환값: 정상이면 True. 호출부가 종료 코드로 옮긴다.
    """
    thread_dir = derived_path(wg_key) / 'threads'
    if thread_dir.is_symlink() or not thread_dir.is_dir():
        print(f'  ✗ [{wg_key}] 일반 스레드 디렉토리가 필요합니다')
        return False
    descriptor = os.open(thread_dir.parent, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        try:
            return _process_wg(wg_key, thread_dir)
        except (OSError, ValueError) as exc:
            print(f'  ✗ [{wg_key}] 첨부 링크 입력/목적지 오류: {exc}')
            return False
    finally:
        os.close(descriptor)


def _threads(wg_key, thread_dir):
    """사용자 JSON을 보존하며 생성 스레드를 한 개씩 검사한다."""
    seen_ids = set()
    for tf in sorted(thread_dir.glob('*.json')):
        thread = load_draft_thread(tf, wg_key)
        if thread is None:
            continue
        for msg in thread['messages']:
            msg_id, arc = msg.get('msg_id'), msg.get('archive_code')
            match = ARCHIVE_CODE_RE.fullmatch(arc) if isinstance(arc, str) else None
            if (not _component(msg_id) or not match or not 1 <= int(match.group(2)) <= 12
                    or msg_id in seen_ids or not isinstance(msg.get('body_original', ''), str)):
                raise ValueError(f'메시지 신원·본문이 다릅니다: {tf}')
            seen_ids.add(msg_id)
        yield tf, thread


def _process_wg(wg_key, thread_dir):
    attach_base = source_path(wg_key) / 'attachments'
    attach_root = attach_base.resolve()
    log_dir = log_path(wg_key)
    sig_hashes = load_sig_hashes(wg_key)
    print(f"\n{'='*60}")
    print(f"[{wg_key}] 스레드별 첨부 심볼릭링크")
    print(f"  스레드: {thread_dir}")
    print(f"  첨부 원본: {attach_base}")
    print(f"  서명 해시: {len(sig_hashes)}개")
    print(f"{'='*60}")
    stats = {
        'threads_processed': 0, 'threads_with_attachments': 0, 'total_links': 0,
        'links_created': 0, 'links_removed': 0, 'real_files_left': 0, 'total_excluded': 0,
    }
    thread_stems = set()
    operations = {}
    for tf, thread in _threads(wg_key, thread_dir):
        thread_stems.add(tf.stem)
        thread_attach_dir = thread_dir / tf.stem
        if thread_attach_dir.is_symlink() or (thread_attach_dir.exists() and not thread_attach_dir.is_dir()):
            raise ValueError(f'첨부 폴더가 사용자 파일/링크입니다: {thread_attach_dir}')
        wanted = set()

        # 전체 메시지의 CID 참조 수집
        all_cid_refs = set()
        for msg in thread.get("messages", []):
            all_cid_refs.update(get_cid_refs(msg.get("body_original", "")))

        for msg in thread.get("messages", []):
            msg_id = msg['msg_id']
            arc = msg.get("archive_code", "")
            msg_attach_dir = attach_base / arc / msg_id
            if any(p.is_symlink() for p in (attach_base, attach_base / arc, msg_attach_dir)):
                raise ValueError(f'원본 첨부 폴더가 심볼릭 링크입니다: {msg_attach_dir}')
            if not msg_attach_dir.exists():
                continue

            for attach_file in msg_attach_dir.iterdir():
                if attach_file.is_symlink():
                    raise ValueError(f'원본 첨부가 심볼릭 링크입니다: {attach_file}')
                if not attach_file.is_file():
                    continue
                if not is_meaningful(attach_file, all_cid_refs, sig_hashes):
                    stats["total_excluded"] += 1
                    continue

                # 링크 이름: msg_id + 원본 파일명 (충돌 방지)
                link_name = f"{msg_id}__{attach_file.name}"
                link_path = thread_attach_dir / link_name
                if link_name in wanted:
                    raise ValueError(f'서로 다른 첨부의 링크 이름이 충돌합니다: {link_path}')
                wanted.add(link_name)

                # 현재 source 레이아웃 기준 상대 타깃. 기존 링크가 다른 타깃을 가리키거나
                # 깨졌으면(원본 디렉토리 재편 등) 다시 만든다. 실제 파일과 충돌하면 입력을 보존하고 실패한다.
                rel_path = os.path.relpath(attach_file, thread_attach_dir)
                if os.path.islink(link_path):
                    if os.readlink(link_path) == rel_path and link_path.exists():
                        continue
                elif link_path.exists():
                    raise ValueError(f'첨부 링크 목적지가 사용자 파일입니다: {link_path}')
                operations[link_path] = rel_path
                stats["links_created"] += 1

        if thread_attach_dir.is_dir():
            for path in thread_attach_dir.iterdir():
                if path.name not in wanted and _owned_link(path, attach_root):
                    operations[path] = None
                    stats['links_removed'] += 1
                elif not path.is_symlink():
                    stats['real_files_left'] += 1
        if wanted:
            stats["threads_with_attachments"] += 1
        stats["total_links"] += len(wanted)
        stats["threads_processed"] += 1

        if stats["threads_processed"] % 2000 == 0:
            print(f"  진행: {stats['threads_processed']} | 링크: {stats['total_links']}")

    if not thread_stems:
        raise ValueError('처리할 유효 스레드가 없습니다')

    # json 이 없어진 스레드의 폴더 (08 이 옛 스레드 파일을 지운 뒤 남는 것)
    orphan_dirs = 0
    for d in thread_dir.iterdir():
        if d.is_dir() and not d.is_symlink() and THREAD_NAME.fullmatch(d.name) and d.name not in thread_stems:
            for path in d.iterdir():
                if _owned_link(path, attach_root):
                    operations[path] = None
                    stats['links_removed'] += 1
                elif not path.is_symlink():
                    stats['real_files_left'] += 1
            orphan_dirs += 1
    stats["orphan_dirs"] = orphan_dirs
    _publish_links(thread_dir, operations, log_dir / '09_link_attachments.json', stats)
    # 파일/사용자 링크가 남은 폴더는 보존한다. 빈 생성 폴더 정리는 게시 성공 뒤에만 한다.
    for directory in thread_dir.iterdir():
        if directory.is_dir() and not directory.is_symlink() and THREAD_NAME.fullmatch(directory.name):
            try:
                directory.rmdir()
            except OSError:
                pass

    print(f"\n  ✓ [{wg_key}] 완료:")
    print(f"    스레드: {stats['threads_processed']}")
    print(f"    첨부 있는 스레드: {stats['threads_with_attachments']}")
    print(f"    심볼릭링크: {stats['total_links']} (새로 만듦 {stats['links_created']} · 지움 {stats['links_removed']})")
    print(f"    제외: {stats['total_excluded']}")
    print(f"    json 없는 스레드 폴더: {orphan_dirs}")
    if stats["real_files_left"]:
        print(f"    ⚠ 스레드 폴더에 링크가 아닌 파일 {stats['real_files_left']}개 — 지우지 않았다")

    return True


def main():
    parser = argparse.ArgumentParser(description='스레드별 첨부 심볼릭링크')
    parser.add_argument('--wg', default='RAN1')
    args = parser.parse_args()

    if args.wg.upper() == 'ALL':
        targets = list(WG_LIST_NAMES.keys())
    else:
        targets = [w.strip().upper() for w in args.wg.split(',')]
    invalid = [w for w in targets if w not in WG_LIST_NAMES]
    if invalid:
        print(f"✗ 잘못된 WG 이름: {invalid}")
        return 2

    failed_wgs = [wg for wg in targets if not process_wg(wg)]
    if failed_wgs:
        print(f"✗ 실패가 있는 WG: {failed_wgs}")
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
