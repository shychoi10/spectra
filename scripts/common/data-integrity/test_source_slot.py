#!/usr/bin/env python3
"""공유 inode를 쓰는 원본의 내용이 쓰기·추출 과정에서 보존되는지 확인한다.

임시 하드링크를 만든 뒤, 대상 경로에 새 내용을 쓰더라도 다른 경로의 기존
내용은 유지되는지 검사한다. 가드를 사용하지 않은 대조군에서는 두 경로의
내용이 함께 바뀌는지도 확인해 실제 하드링크를 검사하고 있음을 확인한다.
ZIP 추출과 Release 다운로드도 합성 바이트로 실행해 실패·충돌 시 기존 파일의
내용과 파일 목록을 보존하는지 대조한다."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import source_slot as ss  # noqa: E402

OLD = b"OLD" + b"O" * 100
NEW = b"NEW" + b"N" * 300


def pair(tmp: Path, name: str = "a.bin") -> tuple[Path, Path]:
    """같은 inode를 공유하는 두 임시 파일 경로를 만든다."""
    a, b = tmp / name, tmp / (name + ".sibling")
    a.write_bytes(OLD)
    os.link(a, b)
    assert os.lstat(a).st_nlink == 2, "하드링크가 만들어지지 않았다 — 시험 전제 붕괴"
    return a, b


def check(cond: bool, label: str, fails: list[str]) -> None:
    print(f"  {'✓' if cond else '✗'} {label}")
    if not cond:
        fails.append(label)


def temporary_cases(tmp: Path, fails: list[str]) -> None:
    """기존 임시 경로 보존과 중첩 쓰기를 별도 디렉터리에서 확인한다."""
    for operation in ("write_bytes_atomic", "open_atomic", "unshare"):
        work = tmp / operation
        work.mkdir()
        a, b = pair(work)
        legacy = a.with_name(a.name + ".unshare-tmp")
        os.link(b, legacy)
        completed = True
        try:
            if operation == "write_bytes_atomic":
                ss.write_bytes_atomic(a, NEW)
            elif operation == "open_atomic":
                with ss.open_atomic(a, "wb") as fh:
                    fh.write(NEW)
            else:
                ss.unshare(a)
                a.write_bytes(NEW)
        except Exception as error:
            completed = False
            print(f"  {operation} 실제 예외: {type(error).__name__}: {error}")
        check(completed, operation + " — 기존 임시 하드링크와 충돌하지 않음", fails)
        check(b.read_bytes() == OLD, operation + " — 임시 이름의 형제 보존", fails)
        check(a.read_bytes() == NEW, operation + " — 목표 새 내용", fails)
        check(legacy.exists() and legacy.read_bytes() == OLD,
              operation + " — 기존 임시 이름과 내용 보존", fails)
        check(set(work.rglob("*.unshare-tmp")) == {legacy},
              operation + " — 새 임시 자리 잔존 없음", fails)

    work = tmp / "nested"
    work.mkdir()
    a, b = pair(work)
    completed = True
    try:
        with ss.open_atomic(a, "wb") as outer:
            outer.write(b"outer-")
            outer.flush()
            ss.write_bytes_atomic(a, NEW)
            check(a.read_bytes() == NEW, "겹친 쓰기 — 내부 완료 내용", fails)
            outer.write(b"complete")
    except Exception as error:
        completed = False
        print(f"  겹친 쓰기 실제 예외: {type(error).__name__}: {error}")
    check(completed, "겹친 쓰기 — 외부 쓰기까지 완료", fails)
    check(a.read_bytes() == b"outer-complete", "겹친 쓰기 — 마지막 완료 내용", fails)
    check(b.read_bytes() == OLD, "겹친 쓰기 — 형제 보존", fails)
    check(not list(work.rglob("*.unshare-tmp")), "겹친 쓰기 — 임시 자리 잔존 없음", fails)

def release_download_cases(tmp: Path, fails: list[str]) -> None:
    """Release ZIP extraction publishes only verified new files; failures preserve sources."""
    import importlib.util
    import io
    from unittest.mock import patch

    root = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
    source = root / "scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py"
    spec = importlib.util.spec_from_file_location("release_download_fixture", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    filename = "38999-j00.zip"

    def archive_of(entries):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_STORED) as archive:
            for name, value in entries.items():
                archive.writestr(name, value)
        return stream.getvalue()

    valid = archive_of({"existing.docx": NEW, "nested/new.doc": b"native member"})
    broken = archive_of({"existing.docx": NEW, "broken.docx": b"second archive payload"})
    broken = broken.replace(b"second archive payload", b"Second archive payload", 1)

    def invoke(dest, blob, link_hook=None):
        class Response:
            status_code = 200
            content = blob
        with patch.object(module.SESSION, "get", return_value=Response()):
            if link_hook is None:
                return module.download_release("38.999", filename, dest)
            with patch.object(os, "link", side_effect=link_hook):
                return module.download_release("38.999", filename, dest)

    def snapshot(dest):
        return {p.relative_to(dest).as_posix(): p.read_bytes()
                for p in dest.rglob("*") if p.is_file()}

    for label, blob in (("CRC", broken), ("notzip", b"not a zip"),
                        ("nobody", archive_of({"readme.txt": b"no body"}))):
        dest = tmp / ("release-" + label)
        dest.mkdir()
        (dest / "existing.docx").write_bytes(OLD)
        (dest / "unrelated.bin").write_bytes(OLD)
        before = snapshot(dest)
        outcome = invoke(dest, blob)
        check(not outcome[0], label + " release — failed download/extraction", fails)
        check(snapshot(dest) == before, label + " release — all existing bytes and file set preserved", fails)
        check(not any(p.name.startswith(".release-download-") for p in dest.iterdir()),
              label + " release — temporary extraction removed", fails)

    dest = tmp / "release-conflict"
    dest.mkdir()
    (dest / "existing.docx").write_bytes(OLD)
    before = snapshot(dest)
    outcome = invoke(dest, valid)
    check(not outcome[0] and snapshot(dest) == before,
          "release — conflicting existing body is preserved without partial publication", fails)

    dest = tmp / "release-normal"
    dest.mkdir()
    (dest / "existing.docx").write_bytes(NEW)
    sibling = tmp / "release-sibling"
    os.link(dest / "existing.docx", sibling)
    before_inode = (dest / "existing.docx").stat().st_ino
    outcome = invoke(dest, valid)
    check(outcome == (True, len(valid)) and (dest / filename).read_bytes() == valid
          and (dest / "nested/new.doc").read_bytes() == b"native member",
          "release — valid ZIP and complete members published", fails)
    check((dest / "existing.docx").stat().st_ino == before_inode and sibling.read_bytes() == NEW,
          "release — identical existing body and hardlink sibling unchanged", fails)
    check(invoke(dest, valid) == (True, len(valid)),
          "release — retry with identical ZIP and members succeeds without rewriting", fails)

    bad_zip = tmp / "crc-existing.zip"
    bad_zip.write_bytes(broken)
    check(module.unusable_reason(bad_zip) is not None and bad_zip.read_bytes() == broken,
          "release — existing CRC-corrupt ZIP is reported and preserved", fails)

    real_link = os.link
    for mode in ("rollback", "foreign", "race", "swapped", "deleted", "late_failure"):
        dest = tmp / ("release-" + mode)
        dest.mkdir()
        (dest / "unrelated.bin").write_bytes(OLD)
        published = []
        def publish(source_path, target_path):
            target_path = Path(target_path)
            if mode == "race" and target_path.name == filename:
                target_path.write_bytes(b"foreign concurrent ZIP")
            if len(published) == (2 if mode == "late_failure" else 1) and mode != "race":
                if mode == "foreign":
                    published[0].write_bytes(b"foreign changed afterimage")
                elif mode == "deleted":
                    published[0].unlink()
                raise OSError("fake publication failure")
            result = real_link(source_path, target_path)
            if mode == "swapped" and not published:
                target_path.unlink()
                target_path.write_bytes(Path(source_path).read_bytes())
            published.append(target_path)
            return result
        outcome = invoke(dest, valid, publish)
        expected = {"unrelated.bin": OLD}
        if mode == "race":
            expected[filename] = b"foreign concurrent ZIP"
        elif mode == "foreign":
            expected[filename] = b"foreign changed afterimage"
        elif mode == "swapped":
            expected[filename] = valid
        check(not outcome[0] and snapshot(dest) == expected,
              mode + " release — failure removes only unchanged files published by this call", fails)
        check(not any(p.name.startswith(".release-download-") for p in dest.iterdir()),
              mode + " release — no temporary extraction remains", fails)
        check(not any(p.is_dir() for p in dest.iterdir()),
              mode + " release — own empty publication directories removed", fails)

    dest = tmp / "release-symlink"
    dest.mkdir()
    outside = tmp / "outside-body"
    outside.write_bytes(OLD)
    (dest / "existing.docx").symlink_to(outside)
    outcome = invoke(dest, valid)
    check(not outcome[0] and (dest / "existing.docx").is_symlink() and outside.read_bytes() == OLD
          and not (dest / filename).exists(),
          "release — existing symlink and outside body preserved", fails)


def main() -> int:
    fails: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)

        # --- 대조군: 가드 없이 쓰면 형제가 바뀐다 -------------------------------
        a, b = pair(tmp, "ctrl.bin")
        a.write_bytes(NEW)
        check(b.read_bytes() == NEW, "[대조군] 가드 없는 write_bytes 는 형제를 오염시킨다", fails)

        # --- write_bytes_atomic ------------------------------------------------
        a, b = pair(tmp, "w.bin")
        ino_before = os.lstat(a).st_ino
        ss.write_bytes_atomic(a, NEW)
        check(b.read_bytes() == OLD, "write_bytes_atomic — 형제 그대로", fails)
        check(a.read_bytes() == NEW, "write_bytes_atomic — 목표는 새 내용", fails)
        check(os.lstat(a).st_ino != ino_before, "write_bytes_atomic — 새 inode", fails)

        # --- open_atomic (스트리밍) --------------------------------------------
        a, b = pair(tmp, "s.bin")
        with ss.open_atomic(a, "wb") as fh:
            for i in range(0, len(NEW), 64):
                fh.write(NEW[i:i + 64])
        check(b.read_bytes() == OLD, "open_atomic — 형제 그대로", fails)
        check(a.read_bytes() == NEW, "open_atomic — 목표는 새 내용", fails)

        # --- open_atomic 이 도중에 죽으면 옛 내용이 남는다 ----------------------
        a, b = pair(tmp, "e.bin")
        try:
            with ss.open_atomic(a, "wb") as fh:
                fh.write(b"half")
                raise RuntimeError("일부러 끊음")
        except RuntimeError:
            pass
        check(a.read_bytes() == OLD, "open_atomic — 중단 시 목표는 옛 내용 유지", fails)
        check(not list(tmp.rglob("*.unshare-tmp")), "open_atomic — 중단 시 임시 이름 잔존 0", fails)

        # --- unshare -----------------------------------------------------------
        a, b = pair(tmp, "u.bin")
        broke = ss.unshare(a)
        check(broke and os.lstat(a).st_nlink == 1, "unshare — 공유를 끊는다", fails)
        check(a.read_bytes() == OLD and b.read_bytes() == OLD, "unshare — 양쪽 내용 보존", fails)
        check(ss.unshare(a) is False, "unshare — 공유가 없으면 아무것도 하지 않는다", fails)

        # --- extractall_unshared ------------------------------------------------
        zpath = tmp / "z.zip"
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("x.bin", NEW.decode("latin-1"))
        dest = tmp / "dest"
        dest.mkdir()
        a, b = pair(dest, "x.bin")
        with zipfile.ZipFile(zpath) as zf:
            ss.extractall_unshared(zf, dest)
        check(b.read_bytes() == OLD, "extractall_unshared — 형제 그대로", fails)
        check(a.read_bytes() == NEW, "extractall_unshared — 목표는 해제 내용", fails)

        # zipfile 은 멤버 이름의 앞 '/' 와 '..' 를 버리고 dest 안에 푼다.
        # 가드가 끊는 자리도 그 실제 자리여야 형제가 남는다.
        for odd in ("../x.bin", "/x.bin"):
            zodd = tmp / "z_odd.zip"
            with zipfile.ZipFile(zodd, "w") as zf:
                zf.writestr(zipfile.ZipInfo(odd), NEW)
            dodd = tmp / "dest_odd"
            shutil.rmtree(dodd, ignore_errors=True)
            dodd.mkdir()
            ao, bo = pair(dodd, "x.bin")
            with zipfile.ZipFile(zodd) as zf:
                ss.extractall_unshared(zf, dodd)
            check(bo.read_bytes() == OLD, f"extractall_unshared — 멤버 {odd!r}: 형제 그대로", fails)
            check(ao.read_bytes() == NEW, f"extractall_unshared — 멤버 {odd!r}: 목표는 해제 내용", fails)

        # --- 대조군: 가드 없는 extractall 은 형제를 오염시킨다 -------------------
        dest2 = tmp / "dest2"
        dest2.mkdir()
        a2, b2 = pair(dest2, "x.bin")
        with zipfile.ZipFile(zpath) as zf:
            zf.extractall(dest2)
        check(b2.read_bytes() == NEW, "[대조군] 가드 없는 extractall 은 형제를 오염시킨다", fails)

        # --- unshare_aria2c_targets ----------------------------------------------
        dl = tmp / "dl"
        dl.mkdir()
        shared_a, shared_b = pair(dl, "shared.bin")
        lone = dl / "lone.bin"
        lone.write_bytes(OLD)
        inp = tmp / "input.txt"
        inp.write_text(
            f"http://example/1\n  dir={dl}\n  out=shared.bin\n"
            f"http://example/2\n  dir={dl}\n  out=lone.bin\n"
            f"http://example/3\n  dir={dl}\n  out=missing.bin\n",
            encoding="utf-8")
        n = ss.unshare_aria2c_targets(inp)
        check(n == 1, f"unshare_aria2c_targets — 공유된 자리만 끊는다 (끊음 {n}, 기대 1)", fails)
        check(os.lstat(shared_a).st_nlink == 1, "unshare_aria2c_targets — 목적지가 제 inode 를 갖는다", fails)
        check(shared_b.read_bytes() == OLD, "unshare_aria2c_targets — 형제 그대로", fails)

        temporary_cases(tmp, fails)
        release_download_cases(tmp, fails)

    if fails:
        print(f"\n[FAIL] {len(fails)}건")
        for f in fails:
            print(f"  ✗ {f}")
        return 1
    print("\n[PASS] 가드는 막고, 가드를 빼면 실제로 오염된다(대조군 2축 확인)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
