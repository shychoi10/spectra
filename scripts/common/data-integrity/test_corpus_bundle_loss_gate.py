#!/usr/bin/env python3
"""코퍼스 번들의 손실 목록과 기준 지문 대조를 검사한다.

손실 건수가 같아도 대상 경로가 바뀌면 지문이 달라지는 사례를 포함한다.
각 사례는 임시 합성 파일로 구성하며 실제 코퍼스를 변경하지 않는다."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
GATE = (PROJECT_ROOT / "scripts" / "common" / "data-integrity"
        / "check_corpus_bundle_loss.py")

gate = None


def _load_gate():
    spec = importlib.util.spec_from_file_location("_loss_gate", GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BRANCH = "RAN/meetings/RAN1"


def build(root: Path, tdocs: dict[str, int], broken=(), bare_broken=(), nested_only=()):
    """tdocs = {자리 이름: 하위폴더에 숨은 문서 수}. 직속 문서는 항상 1건.

    nested_only  = 직속 문서 없이 하위 폴더에만 문서 하나를 둘 자리 이름

    broken       = 그 자리에 끊긴 문서 링크를 하나 더 놓을 자리 이름
    bare_broken  = 끊긴 링크 **말고는 아무것도 없는** 자리 이름
    """
    base = gate.axis.tree_path("corpus", wg="RAN1", doc_type="meetings",
                               slot="derived", root=root) / "M1" / "Docs"
    for name, nested in tdocs.items():
        d = base / name
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.docx").write_bytes(b"x")
        for i in range(nested):
            sub = d / "attach"
            sub.mkdir(exist_ok=True)
            (sub / f"{name}-{i}.docx").write_bytes(b"y")
    for name in nested_only:
        sub = base / name / name
        sub.mkdir(parents=True, exist_ok=True)
        (sub / f"{name}.docx").write_bytes(b"z")
    for name in list(broken) + list(bare_broken):
        d = base / name
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}-gone.docx").symlink_to(d / "없는파일.docx")
    gate.PROJECT_ROOT = root
    #: 걷기 시작하는 자리는 저장된 자리보다 한 칸 아래다(`tree_root` 의 docstring).
    #: 손으로 적으면 층이 하나 늘 때 조용히 **빈 결과**가 되고, 이 표의 모든 사례가
    #: 「잴 트리를 찾지 못함」으로 실패해 아무것도 반증하지 못한다.
    gate.CORPUS = gate.axis.tree_root("corpus", root=root)
    gate.BASELINE = root / "base.json"


def run(argv=()):
    sys.argv = ["check_corpus_bundle_loss"] + list(argv)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = gate.main()
    return rc, buf.getvalue()


def case(label, before, after, want_rc, needle, old_format=False):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        if before is not None:
            build(root, before)
            run(["--freeze"])
            if old_format:            # 계수만 얼린 낡은 baseline 을 흉내낸다
                d = json.loads(gate.BASELINE.read_text(encoding="utf-8"))
                for v in d["branches"].values():
                    v.pop("loss_digest", None)
                gate.BASELINE.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            import shutil
            shutil.rmtree(root / "data")
        build(root, after)
        rc, out = run()
    ok = rc == want_rc and needle in out
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, want_rc, needle in out


def broken_case(label, tdocs, broken=(), bare_broken=()):
    """끊긴 문서 링크는 baseline 대조 이전에 그 자리에서 막힌다."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, tdocs)
        run(["--freeze"])                 # 깨끗한 상태를 얼려 둔다
        build(root, tdocs, broken, bare_broken)
        rc, out = run()
    needle = "열리지 않는 링크"
    ok = rc == 1 and needle in out
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, 1, needle in out


def list_case(label):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, {"A": 1, "B": 0})
        rc, out = run(["--list", BRANCH])
    needle = "derived/M1/Docs/A"
    ok = rc == 0 and needle in out and "Docs/B" not in out
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, 0, needle in out


def nested_only_case(label):
    """도달 여부는 배포된 파서의 `find_docx_file` 이 정한다 — 직속 문서가 없으면 파서가 내려가 읽는다."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, {"A": 1}, nested_only=("C",))
        rc, out = run(["--list", BRANCH])
        _, summary = run(["--freeze"])
    needle = "완전 불가시 0"
    ok = rc == 0 and "Docs/A" in out and "Docs/C" not in out and needle in summary
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}{summary}")
    return ok, label, rc, 0, needle in summary


def cover_case(label):
    """표지는 파서가 바탕 문서 뒤에 붙여 읽으므로(`tdoc_documents`) 손실이 아니다. 부속서는 손실이다."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, {})
        base = gate.axis.tree_path("corpus", wg="RAN1", doc_type="meetings",
                                   slot="derived", root=root) / "M1" / "Docs"
        for name, sibling in (("A", "A_Cover.docx"), ("B", "annex.docx")):
            (base / name).mkdir(parents=True)
            (base / name / f"{name}.docx").write_bytes(b"PK body")
            (base / name / sibling).write_bytes(b"PK " + sibling.encode())
        rc, out = run(["--list", BRANCH])
    ok = rc == 0 and "Docs/B" in out and "Docs/A" not in out
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, 0, "Docs/B" in out


def cr_case(label):
    """CR 팩의 도달 여부는 CR 파서의 `cr_inputs.collect` 가 정한다. 하위 폴더 문서는 읽히고,
    ZIP 이 아닌 `.docx` 는 직속이어도 읽히지 않는다."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, {})
        base = gate.axis.tree_path("corpus", wg="RAN2", doc_type="change-requests",
                                   slot="derived", root=root) / "Rel-19" / "TSG"
        (base / "RP-1" / "R2-1").mkdir(parents=True)
        (base / "RP-1" / "A.docx").write_bytes(b"PK a")
        (base / "RP-1" / "R2-1" / "R2-1.docx").write_bytes(b"PK b")
        (base / "RP-2").mkdir()
        (base / "RP-2" / "C.docx").write_bytes(b"PK c")
        (base / "RP-2" / "D.docx").write_bytes(b"old word")
        rc, out = run(["--list", "RAN/change-requests/RAN2"])
    ok = rc == 0 and "TSG/RP-2" in out and "TSG/RP-1" not in out
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, 0, "TSG/RP-2" in out


def empty_case(label):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "data" / "corpus").mkdir(parents=True)
        gate.PROJECT_ROOT, gate.CORPUS = root, root / "data" / "corpus"
        gate.BASELINE = root / "base.json"
        rc, out = run()
    needle = "잴 트리를 찾지 못함"
    ok = rc == 1 and needle in out
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, 1, needle in out


def isolated_branch_folder(root, doctype):
    base = gate.axis.tree_path("corpus", wg="RAN2", doc_type=doctype,
                               slot="derived", root=root)
    if doctype == "meetings":
        return base / "M2" / "Docs" / "Z"
    return base / "Rel-19" / "RAN" / "pack"


def isolated_broken_branch_case(label, doctype, *, live, baseline_present,
                                freeze, nested):
    """문서가 0건인 별도 분기도 깨진 링크를 보존하고 baseline 쓰기를 막는다."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, {"A": 0} if live else {})
        if baseline_present:
            if live:
                seed_rc, _ = run(["--freeze"])
                assert seed_rc == 0
            else:
                gate.BASELINE.write_bytes(b'{"branches": {}}\n')
        previous = gate.BASELINE.read_bytes() if gate.BASELINE.exists() else None
        folder = isolated_branch_folder(root, doctype)
        target = folder / "attach" if nested else folder
        target.mkdir(parents=True)
        (target / ("gone.docm" if nested else "gone.docx")).symlink_to(
            target / "없는파일.docx")
        branch = f"RAN/{doctype}/RAN2"
        relative = str(folder.relative_to(root))
        expected = {"folders": 0, "documents": 0, "unreachable": 0,
                    "folders_with_loss": 0, "folders_fully_invisible": 0,
                    "broken_links": 1, "_loss": [], "_broken": [relative]}
        observed = gate.measure().get(branch)
        rc, out = run(["--freeze"] if freeze else [])
        current = gate.BASELINE.read_bytes() if gate.BASELINE.exists() else None
    hit = "열리지 않는 링크" in out and branch in out and relative in out
    ok = rc == 1 and hit and "동결 →" not in out and previous == current and observed == expected
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}\n측정={observed!r} baseline 보존={previous == current}")
    return ok, label, rc, 1, hit


def empty_branch_case(label, doctype):
    """문서도 깨진 링크도 없는 분기는 정상 분기의 대조에 끼워 넣지 않는다."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, {"A": 0})
        seed_rc, _ = run(["--freeze"])
        assert seed_rc == 0
        previous = gate.BASELINE.read_bytes()
        isolated_branch_folder(root, doctype).mkdir(parents=True)
        rc, out = run()
        current = gate.BASELINE.read_bytes()
    hit = "[대조] baseline 분기 1 · 어긋남 0건" in out
    ok = rc == 0 and hit and previous == current
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, 0, hit


def input_contract_case(label):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, {"A": 1})
        assert run(["--freeze"])[0] == 0
        previous = gate.BASELINE.read_bytes()
        assert run(["--list", "RAN/meetings/UNKNOWN"])[0] == 1
        for malformed in (b"[]", b'{"branches": []}', b"{", b"\xff"):
            gate.BASELINE.write_bytes(malformed)
            assert run()[0] == 1
            assert gate.BASELINE.read_bytes() == malformed
        gate.BASELINE.write_bytes(previous)
        for count in (True, 1.5, -1, 3):
            with patch.object(gate, "_picker", return_value=lambda folder: count):
                assert run(["--freeze"])[0] == 1
            assert gate.BASELINE.read_bytes() == previous
        folder = gate.axis.tree_path("corpus", wg="RAN1", doc_type="meetings",
                                     slot="derived", root=root) / "M1/Docs/A/attach"
        original_scandir = gate.os.scandir
        denied = []
        def deny(path):
            if Path(path) == folder:
                denied.append(path)
                raise PermissionError("synthetic nested denial")
            return original_scandir(path)
        with patch.object(gate.os, "scandir", side_effect=deny):
            assert run(["--freeze"])[0] == 1
        assert denied and gate.BASELINE.read_bytes() == previous
        assert run()[0] == 0
        gate.BASELINE = root / "new-baseline-dir" / "base.json"
        assert run(["--freeze"])[0] == 0
        assert run()[0] == 0
    return True, label, 0, 0, True


def publication_case(label, operation, exception, existing):
    import atomic_io
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root, {"A": 1})
        assert run(["--freeze"])[0] == 0
        previous = gate.BASELINE.read_bytes() if existing else None
        if not existing:
            gate.BASELINE.unlink()
        if operation == "partial_write":
            original_temp = atomic_io.tempfile.NamedTemporaryFile
            @contextlib.contextmanager
            def partial_temp(*args, **kwargs):
                with original_temp(*args, **kwargs) as stream:
                    original_write = stream.write
                    def partial(text):
                        original_write(text[:3])
                        stream.flush()
                        raise exception("synthetic partial write")
                    with patch.object(stream, "write", side_effect=partial):
                        yield stream
            fault = patch.object(atomic_io.tempfile, "NamedTemporaryFile", side_effect=partial_temp)
        else:
            fault = patch.object(atomic_io.os, operation, side_effect=exception("synthetic publish fault"))
        with fault:
            try:
                rc, _ = run(["--freeze"])
                assert exception is OSError and rc == 1
            except KeyboardInterrupt:
                assert exception is KeyboardInterrupt
        current = gate.BASELINE.read_bytes() if gate.BASELINE.exists() else None
        assert current == previous
        assert not list(gate.BASELINE.parent.glob(".base.json.*.tmp"))
        assert run(["--freeze"])[0] == 0
        assert run()[0] == 0
    return True, label, 0, 0, True


def _cases():
    return [
        case("같은 트리면 통과한다", {"A": 1, "B": 0}, {"A": 1, "B": 0}, 0, "[대조]"),
        case("계수가 전부 같아도 치환은 걸린다",
             {"A": 1, "B": 0}, {"A": 0, "B": 1}, 1, "손실 자리의 구성이 달라졌다"),
        case("손실이 늘면 걸린다", {"A": 1, "B": 0}, {"A": 1, "B": 1}, 1, "어긋남 1건"),
        case("손실이 줄어도 걸린다", {"A": 1, "B": 1}, {"A": 1, "B": 0}, 1, "어긋남 1건"),
        case("지문 없는 낡은 baseline 은 그 사실을 말한다",
             {"A": 1, "B": 0}, {"A": 1, "B": 0}, 1, "baseline 에 지문이 없다", old_format=True),
        broken_case("끊긴 문서 링크는 부재로 흡수되지 않는다", {"A": 1}, broken=("A",)),
        broken_case("끊긴 링크뿐인 자리도 이름이 불린다", {"A": 1}, bare_broken=("Z",)),
        case("멀쩡한 트리는 깨진 링크를 만들지 않는다", {"A": 1}, {"A": 1}, 0, "[대조]"),
        list_case("--list 는 손실 자리만 뽑는다"),
        nested_only_case("하위 폴더에만 든 문서는 파서가 읽으므로 손실이 아니다"),
        cover_case("표지는 파서가 함께 읽으므로 손실이 아니다"),
        cr_case("CR 팩은 CR 파서가 모으는 문서만 도달 가능하다"),
        empty_case("잴 트리가 없으면 실패한다"),
        *[
            isolated_broken_branch_case(
                f"{doctype}: {description}", doctype, live=live,
                baseline_present=present, freeze=freeze, nested=nested)
            for doctype in ("meetings", "change-requests")
            for description, live, present, freeze, nested in (
                ("정상 분기 곁 깨진 분기를 대조 전에 막는다", True, True, False, False),
                ("정상 분기 곁 하위 깨진 링크의 재동결을 막는다", True, True, True, True),
                ("깨진 분기가 있으면 새 baseline을 만들지 않는다", True, False, True, False),
                ("baseline 부재보다 깨진 하위 링크를 먼저 말한다", True, False, False, True),
                ("깨진 분기만 있어도 이름과 기존 baseline을 보존한다", False, True, False, False),
                ("깨진 하위 링크만 있으면 동결을 거부한다", False, False, True, True),
            )
        ],
        *[empty_branch_case(f"{doctype}: 빈 분기는 문서 분기가 아니다", doctype)
          for doctype in ("meetings", "change-requests")],
        input_contract_case("요청 분기·baseline·파서 계수·중첩 순회 오류 거절 후 재실행"),
        *[publication_case(f"{operation}/{exception.__name__}/existing={existing}: baseline·tmp·재실행",
                           operation, exception, existing)
          for operation in ("partial_write", "fsync", "replace")
          for exception in (OSError, KeyboardInterrupt)
          for existing in (False, True)],
    ]


def main() -> int:
    global gate
    gate = _load_gate()
    results = _cases()
    for ok, label, rc, want, hit in results:
        print(f"  {'✅' if ok else '❌'} {label}  (exit={rc} 기대={want} 문구={hit})")
    passed = sum(1 for r in results if r[0])
    print(f"\n{passed}/{len(results)} 통과")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
