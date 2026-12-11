#!/usr/bin/env python3
"""중복 제거의 신원 수집과 링크 교체를 합성 입력으로 확인한다.

전체 코퍼스·실제 ledger는 사용하지 않는다. main은 임시 코퍼스에서만 실행한다. --source로 보존한 이전
구현을 같은 시험에 대조할 수 있다. 기존 임시 이름은 조사나 삭제의 대상이 아니다.
"""
import argparse
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
from pathlib import Path
from unittest import mock
from contextlib import redirect_stdout

SOURCE = Path(__file__).with_name("dedupe_source_slot.py")
SAME = b"synthetic authoritative bytes\n" * 3
LEGACY = b"unrelated temporary bytes"


def load(source):
    spec = importlib.util.spec_from_file_location("_dedupe_fixture_provider", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pair(work, victim_name="victim"):
    work.mkdir()
    keeper, victim = work / "keeper", work / victim_name
    keeper.write_bytes(SAME)
    victim.write_bytes(SAME)
    assert keeper.stat().st_ino != victim.stat().st_ino
    return keeper, victim


def attempt(module, keeper, victim):
    try:
        module.link_over(str(keeper), str(victim))
    except Exception as error:
        print(f"  실제 예외: {type(error).__name__}: {error}")
        return False, error
    return True, None


def check(condition, label, failed):
    print(f"  {'✓' if condition else '✗'} {label}")
    if not condition:
        failed.append(label)


def collect_identity_cases(module, root, failed):
    paths = [root / name / "source" / "same.docx" for name in ("a", "b", "c")]

    def collect(identities):
        records = {
            str(path): os.stat_result((stat.S_IFREG | 0o644, inode, device,
                                      1, 0, 0, len(SAME), 0, 0, 0))
            for path, (device, inode) in zip(paths, identities)
        }
        walked = [(str(path.parent), [], [path.name]) for path in paths[:len(identities)]]
        with mock.patch.object(module.os, "walk", return_value=walked), \
                mock.patch.object(module.os, "lstat", side_effect=records.__getitem__):
            return module.collect()

    def path_groups(groups):
        return sorted(sorted(names) for identities in groups.values()
                      for names in identities.values())

    groups = collect([(1, 123), (2, 123)])
    check(path_groups(groups) == [[str(paths[0])], [str(paths[1])]],
          "수집 — 다른 장치의 같은 inode 번호를 별도 신원으로 보존", failed)

    groups = collect([(1, 123), (1, 123), (1, 124)])
    check(path_groups(groups) == [[str(paths[0]), str(paths[1])], [str(paths[2])]],
          "수집 — 같은 장치·inode의 모든 하드링크 이름을 함께 보존", failed)

    groups = collect([(1, 123), (1, 123)])
    check(groups == {}, "수집 — 이미 같은 신원뿐인 무리는 중복 후보에서 제외", failed)


def run(module, root, failed):
    collect_identity_cases(module, root, failed)
    for changed in ("keeper", "victim"):
        work = root / (changed + "-changed-after-survey")
        keeper, victim = pair(work)
        # 수집 시에는 같은 해시였지만 실제 교체 전 한쪽이 같은 크기로 바뀐다.
        check(module.digest(str(keeper)) == module.digest(str(victim)),
              changed + " 변경 — 실제 후보 해시 일치", failed)
        (keeper if changed == "keeper" else victim).write_bytes(b"X" * len(SAME))
        original = victim.read_bytes()
        inode = victim.stat().st_ino
        completed, error = attempt(module, keeper, victim)
        check(not completed and isinstance(error, OSError),
              changed + " 변경 — 다른 바이트 교체 거부", failed)
        check(victim.read_bytes() == original and victim.stat().st_ino == inode,
              changed + " 변경 — 기존 대상 바이트와 inode 보존", failed)
        check(keeper.stat().st_nlink == 1 and not list(work.glob("*.dedupe-tmp")),
              changed + " 변경 — 임시 링크·폴더 정리", failed)
    for shape in ("normal", "legacy-file", "legacy-directory"):
        work = root / shape
        keeper, victim = pair(work)
        legacy = victim.with_name(victim.name + ".dedupe-tmp")
        if shape == "legacy-file":
            legacy.write_bytes(LEGACY)
            legacy_inode = legacy.stat().st_ino
        elif shape == "legacy-directory":
            legacy.mkdir()
            (legacy / "payload").write_bytes(LEGACY)
        completed, error = attempt(module, keeper, victim)
        check(completed, shape + " — 교체 완료", failed)
        check(victim.read_bytes() == SAME, shape + " — 목표 내용 보존", failed)
        check(victim.stat().st_ino == keeper.stat().st_ino,
              shape + " — keeper inode로 연결", failed)
        expected = set() if shape == "normal" else {legacy}
        check(set(work.rglob("*.dedupe-tmp")) == expected,
              shape + " — 새 임시 이름 잔존 없음", failed)
        if shape == "legacy-file":
            check(legacy.exists() and legacy.read_bytes() == LEGACY,
                  shape + " — 기존 임시 내용 보존", failed)
            check(legacy.exists() and legacy.stat().st_ino == legacy_inode,
                  shape + " — 기존 임시 inode 보존", failed)
        elif shape == "legacy-directory":
            check((legacy / "payload").read_bytes() == LEGACY,
                  shape + " — 기존 임시 폴더 내용 보존", failed)

    for operation in ("link", "replace"):
        work = root / (operation + "-failure")
        keeper, victim = pair(work)
        before = victim.stat().st_ino
        with mock.patch.object(module.os, operation,
                               side_effect=OSError("synthetic " + operation + " failure")):
            completed, error = attempt(module, keeper, victim)
        check(not completed and isinstance(error, OSError),
              operation + " 실패 — 예외 전파", failed)
        check(victim.read_bytes() == SAME, operation + " 실패 — 목표 내용 보존", failed)
        check(victim.stat().st_ino == before, operation + " 실패 — 목표 inode 보존", failed)
        check(keeper.stat().st_nlink == 1, operation + " 실패 — 임시 하드링크 없음", failed)
        check(not list(work.rglob("*.dedupe-tmp")),
              operation + " 실패 — 임시 이름 잔존 없음", failed)

    work = root / "nested"
    keeper, victim = pair(work)
    inner_keeper = work / "inner-keeper"
    inner_keeper.write_bytes(SAME)
    original_replace = module.os.replace
    inner_completed = []
    entered = False

    def replace_with_nested_link(source, destination):
        nonlocal entered
        if Path(destination) == victim and not entered:
            entered = True
            module.link_over(str(inner_keeper), str(victim))
            inner_completed.append(victim.stat().st_ino == inner_keeper.stat().st_ino)
        return original_replace(source, destination)

    with mock.patch.object(module.os, "replace", replace_with_nested_link):
        completed, error = attempt(module, keeper, victim)
    check(inner_completed == [True], "겹친 교체 — 내부 교체 완료", failed)
    check(completed, "겹친 교체 — 외부 교체 완료", failed)
    check(victim.stat().st_ino == keeper.stat().st_ino,
          "겹친 교체 — 마지막 교체 inode", failed)
    check(victim.read_bytes() == SAME, "겹친 교체 — 목표 내용 보존", failed)
    check(not list(work.rglob("*.dedupe-tmp")), "겹친 교체 — 임시 이름 잔존 없음", failed)

    work = root / "long-name"
    work.mkdir()
    limit = os.pathconf(work, "PC_NAME_MAX")
    assert limit > 0, "파일시스템 이름 한도를 확인할 수 없다"
    keeper, victim = work / "keeper", work / ("x" * limit)
    keeper.write_bytes(SAME)
    victim.write_bytes(SAME)
    completed, error = attempt(module, keeper, victim)
    check(completed, "최대 길이 이름 — 교체 완료", failed)
    check(victim.read_bytes() == SAME, "최대 길이 이름 — 목표 내용 보존", failed)
    check(victim.stat().st_ino == keeper.stat().st_ino,
          "최대 길이 이름 — keeper inode로 연결", failed)
    check(not list(work.rglob("*.dedupe-tmp")), "최대 길이 이름 — 임시 이름 잔존 없음", failed)


def main_cases(module, root, failed):
    corpus = root / "corpus"
    corpus.mkdir()
    source = corpus / "one" / "source"
    source.mkdir(parents=True)
    (source / "one.docx").write_bytes(SAME)
    ledger = root / "logs" / "dedupe.json"
    ledger.parent.mkdir()
    ledger.write_bytes(LEGACY)
    with mock.patch.object(module, "CORPUS", corpus), \
            mock.patch.object(module, "PROJECT_ROOT", root), \
            mock.patch.object(module, "LEDGER", ledger), \
            mock.patch.object(sys, "argv", [str(SOURCE)]), redirect_stdout(io.StringIO()):
        with mock.patch.object(module.os, "lstat", side_effect=OSError("fixture stat")):
            status = module.main()
        check(status == 1 and ledger.read_bytes() == LEGACY,
              "수집 실패 — 성공으로 보고하지 않고 기존 기록 보존", failed)

        def failed_walk(*args, onerror, **kwargs):
            onerror(PermissionError("fixture walk"))
            return iter(())

        with mock.patch.object(module.os, "walk", side_effect=failed_walk):
            status = module.main()
        check(status == 1 and ledger.read_bytes() == LEGACY,
              "탐색 실패 — 빈 후보 성공으로 보고하지 않음", failed)
        for operation in ("fsync", "replace"):
            for error_type in (OSError, KeyboardInterrupt):
                with mock.patch.object(module.os, operation,
                                       side_effect=error_type("fixture publish")):
                    try:
                        module.main()
                    except error_type:
                        pass
                    else:
                        failed.append(operation + " 기록 오류 누락")
                check(ledger.read_bytes() == LEGACY and set(ledger.parent.iterdir()) == {ledger},
                      f"기록 {operation}/{error_type.__name__} — 이전 바이트·임시파일 정리", failed)
        check(module.main() == 0 and json.loads(ledger.read_text())["candidate_groups"] == 0,
              "기록 재시도 — 정상 빈 후보를 JSON으로 저장", failed)
        other = corpus / "two" / "source"
        other.mkdir(parents=True)
        (other / "one.docx").write_bytes(SAME)
        original_inode = (other / "one.docx").stat().st_ino
        check(module.main() == 0 and (other / "one.docx").stat().st_ino == original_inode,
              "기본 실행 — 후보 기록만 하고 실제 원문 inode 유지", failed)
        with mock.patch.object(sys, "argv", [str(SOURCE), "--apply"]):
            check(module.main() == 0 and (other / "one.docx").samefile(source / "one.docx"),
                  "적용 실행 — 소량 같은 바이트를 실제 하드링크", failed)
            check(module.main() == 0 and json.loads(ledger.read_text())["candidate_groups"] == 0,
                  "적용 재실행 — 이미 같은 inode는 후보에서 제외", failed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    module = load(args.source)
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        run(module, Path(tmp), failed)
        main_cases(module, Path(tmp), failed)
    if failed:
        print(f"\n[FAIL] {len(failed)}건")
        for label in failed:
            print(f"  ✗ {label}")
        return 1
    print("\n[PASS] 합성 신원 수집·링크 교체와 실패·충돌 경계 확인")
    return 0


if __name__ == "__main__":
    sys.exit(main())
