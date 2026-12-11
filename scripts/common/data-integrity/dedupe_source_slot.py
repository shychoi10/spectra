#!/usr/bin/env python3
"""source 폴더의 동일 내용 파일을 하드링크로 연결한다.

`data/corpus`의 `source` 경로에서 파일명과 크기가 같은 정규 파일을 후보로 모은다.
현재 실행에서 전체 SHA-256을 직접 비교하고, 내용이 같은 후보의 경로와 바이트는
유지하면서 inode를 공유하도록 연결한다. 기존 집계표를 근거로 연결하지 않는다.

하드링크는 한 경로를 수정하면 다른 경로의 내용도 바뀐다. 따라서 재생성 과정에서
파일을 덮어쓰는 `derived`는 대상에서 제외한다. 연결된 source 파일을 다시 쓸 때는
`source_slot.py`로 공유를 해제하거나 새 inode에 써야 한다. 원본 형식의 적합성은
별도 `check_source_slot_purity.py`의 제한된 검사 범위에서 확인한다.

변경 경로 수, 동일 내용의 대상 inode 수와 바이트 수, 실제 해제한 inode와 할당량을
각각 기록한다. 동일 inode의 이름을 함께 처리하고, 그룹 밖에도 하드링크가 있는
경우는 실제 해제량과 구분한다. 교체 전 파일 신원·수정 시각·내용을 재확인하며,
임시 하드링크를 만든 뒤 `os.replace`로 경로를 원자적으로 교체한다.

사용:
    python3 scripts/common/data-integrity/dedupe_source_slot.py          # 조사
    python3 scripts/common/data-integrity/dedupe_source_slot.py --apply  # 연결
"""
from __future__ import annotations

import argparse
import hashlib
import os
import stat as _stat
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic

CORPUS = PROJECT_ROOT / "data" / "corpus"
LEDGER = PROJECT_ROOT / "logs" / "common" / "data-axis-restructure" / "source_dedupe.json"

SLOT = "source"
READ_BLOCK = 1 << 20


def in_source_slot(path: str) -> bool:
    """경로 어딘가에 `source` 슬롯 세그먼트가 있는가."""
    return f"{os.sep}{SLOT}{os.sep}" in path


def digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(READ_BLOCK), b""):
            h.update(block)
    return h.hexdigest()


def collect() -> dict[tuple[int, str], dict[tuple[int, int], list[str]]]:
    """(크기, 파일명) → {(장치, inode): 같은 파일 신원의 경로 전부}.

    `source` 슬롯의 빈 파일 아닌 정규 파일만. inode 번호는 장치 안에서 식별하고,
    같은 신원의 모든 이름을 모아 하드링크 형제가 함께 교체되도록 한다.
    """
    groups: dict[tuple[int, str], dict[tuple[int, int], list[str]]] = defaultdict(lambda: defaultdict(list))
    def fail_walk(error: OSError) -> None:
        raise error

    for dirpath, _dirnames, filenames in os.walk(CORPUS, followlinks=False,
                                               onerror=fail_walk):
        if not in_source_slot(dirpath + os.sep):
            continue
        for name in filenames:
            fp = os.path.join(dirpath, name)
            st = os.lstat(fp)
            if not _stat.S_ISREG(st.st_mode) or st.st_size == 0:
                continue
            groups[(st.st_size, name)][(st.st_dev, st.st_ino)].append(fp)
    return {k: {identity: sorted(ps) for identity, ps in v.items()}
            for k, v in groups.items() if len(v) >= 2}


def link_over(keeper: str, victim: str) -> None:
    """victim 경로를 keeper와 같은 inode의 하드링크로 원자적으로 교체한다.

    임시 하드링크를 만든 뒤 `os.replace`로 교체하므로, 도중에
    죽어도 victim 경로는 옛 파일이거나 새 링크이지 부재가 아니다.
    호출마다 고유한 형제 폴더를 써서 기존 임시 이름을 삭제하지 않는다.
    """
    with tempfile.TemporaryDirectory(prefix=".source-dedupe-", suffix=".dedupe-tmp",
                                     dir=Path(victim).parent) as work:
        tmp = Path(work) / "link"
        before = os.lstat(victim)
        if not _stat.S_ISREG(before.st_mode) or not _stat.S_ISREG(os.lstat(keeper).st_mode):
            raise OSError("중복 교체 대상은 정규 파일이어야 한다")
        os.link(keeper, tmp)
        # 후보 수집 후 원문이 바뀌었을 수 있으므로 실제로 연결할 inode와 지금
        # 교체할 파일의 전체 바이트를 다시 대조한다. 전역 동시 쓰기 잠금은 아니다.
        linked = os.lstat(tmp)
        if not _stat.S_ISREG(linked.st_mode) or digest(str(tmp)) != digest(victim):
            raise OSError("중복 후보의 바이트가 달라져 교체를 중단한다")
        current = os.lstat(victim)
        if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns) != (
                before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns):
            raise OSError("중복 대조 중 대상 파일이 바뀌어 교체를 중단한다")
        os.replace(tmp, victim)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="실제로 하드링크로 잇는다")
    args = ap.parse_args()

    if not CORPUS.is_dir():
        print(f"[정지] 코퍼스 트리 없음: {CORPUS}")
        return 1

    t0 = time.time()
    try:
        cand = collect()
    except OSError as exc:
        print(f"[정지] 후보 수집 실패: {exc}")
        return 1
    n_ino = sum(len(v) for v in cand.values())
    to_read = sum(k[0] * len(v) for k, v in cand.items())
    print(f"[후보] `{SLOT}` 슬롯 무리 {len(cand):,} · inode {n_ino:,} · 읽을 바이트 "
          f"{to_read / 2**30:.1f} GB (훑기 {time.time() - t0:.0f}s)", flush=True)

    relinked_paths = 0
    victim_inodes = 0
    same_bytes = 0
    freed_inodes = 0
    freed_alloc = 0
    held_outside = 0
    skipped_dev = 0
    differing = 0
    errors: list[str] = []
    done = 0
    t1 = time.time()

    for (size, _name), inos in cand.items():
        by_dig: dict[str, list[list[str]]] = defaultdict(list)
        for _ino, paths in inos.items():
            try:
                by_dig[digest(paths[0])].append(paths)
            except OSError as exc:
                errors.append(f"{paths[0]}: {exc}")
        for _dig, members in by_dig.items():
            if len(members) < 2:
                continue
            members.sort()
            keeper, victims = members[0][0], members[1:]
            try:
                kdev = os.lstat(keeper).st_dev
            except OSError as exc:
                errors.append(f"{keeper}: {exc}")
                continue
            for names in victims:
                try:
                    vst = os.lstat(names[0])
                except OSError as exc:
                    errors.append(f"{names[0]}: {exc}")
                    continue
                if vst.st_dev != kdev:
                    skipped_dev += 1
                    continue
                done_names = 0
                for victim in names:
                    try:
                        if args.apply:
                            link_over(keeper, victim)
                        done_names += 1
                    except OSError as exc:
                        errors.append(f"{victim}: {exc}")
                relinked_paths += done_names
                if done_names == 0:
                    continue
                victim_inodes += 1
                same_bytes += size
                if done_names == len(names) == vst.st_nlink:
                    freed_inodes += 1
                    freed_alloc += vst.st_blocks * 512
                else:
                    held_outside += 1
        if len(by_dig) > 1:
            differing += 1
        done += 1
        if done % 50000 == 0:
            el = time.time() - t1
            print(f"  … 무리 {done:,}/{len(cand):,} · 바꿀 경로 {relinked_paths:,} · "
                  f"풀릴 할당 {freed_alloc / 2**30:.1f} GB · {el / 60:.1f}분", flush=True)

    verb = "바꿨다" if args.apply else "바꿀 수 있다"
    print(f"\n[결과] 경로 {relinked_paths:,}곳을 {verb} · 같은 내용 inode {victim_inodes:,} "
          f"({same_bytes / 2**30:.2f} GB)")
    print(f"[풀리는 것] inode {freed_inodes:,} · 할당 {freed_alloc / 2**30:.2f} GB")
    if held_outside:
        print(f"[남는 것] 무리 밖 이름이 잡고 있어 풀리지 않는 inode {held_outside:,}")
    print(f"[내용 상이] 이름·크기만 같고 바이트가 다른 무리 {differing:,}")
    if skipped_dev:
        print(f"[건너뜀] 파일시스템이 달라 잇지 못함 {skipped_dev:,}")
    if errors:
        print(f"[오류] {len(errors)}건 — 앞 5건:")
        for e in errors[:5]:
            print(f"    {e}")

    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(LEDGER, {
        "applied": args.apply,
        "slot": SLOT,
        "candidate_groups": len(cand),
        "relinked_paths": relinked_paths,
        "victim_inodes": victim_inodes,
        "duplicate_logical_bytes": same_bytes,
        "freed_inodes": freed_inodes,
        "freed_allocated_bytes": freed_alloc,
        "victim_inodes_held_outside_group": held_outside,
        "differing_groups": differing,
        "skipped_cross_device": skipped_dev,
        "errors": errors,  # 실패자 목록은 자르지 않는다. 수만 남고 이름이 사라지면 어느 문서가 빠졌는지 되짚을 길이 없다.
        "error_count": len(errors),
    })
    print(f"기록: {LEDGER.relative_to(PROJECT_ROOT)}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
