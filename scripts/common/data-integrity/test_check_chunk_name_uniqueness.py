#!/usr/bin/env python3
"""청크 이름 생성과 같은 이름의 서로 다른 본문 충돌을 검사한다.

실제 함수 AST를 추출해 합성 입력에 적용한다. text/content 필드 형식과
동일·상이 본문을 대조하며, 임시 자료만 사용하고 VDB에 접속하지 않는다."""
from __future__ import annotations

import ast
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from unittest.mock import patch
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = next(p for p in HERE.parents if (p / ".git").exists())


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GATE = _load(HERE / "check_chunk_name_uniqueness.py", "chunk_name_uniqueness")

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'✅' if ok else '🔴'} {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)


def _fn(loader: Path):
    """로더 모듈을 실행하지 않고 id 유도 함수만 떼어 낸다(실행하면 Qdrant 에 붙는다)."""
    src = loader.read_text(encoding="utf-8")
    functions = [node for node in ast.parse(src, filename=str(loader)).body
                 if isinstance(node, ast.FunctionDef) and node.name == "generate_point_id"]
    if len(functions) != 1 or functions[0].decorator_list:
        raise ValueError("데코레이터 없는 generate_point_id 함수가 정확히 하나여야 합니다")
    module = ast.Module(body=[ast.Import(names=[ast.alias(name="hashlib")]), functions[0]],
                        type_ignores=[])
    ns: dict = {}
    exec(compile(ast.fix_missing_locations(module), str(loader), "exec"), ns)
    return ns["generate_point_id"]


def _spec_tree(base: Path, spec: str, chunks: list[dict]) -> None:
    d = base / spec
    d.mkdir(parents=True, exist_ok=True)
    (d / "chunks.json").write_text(json.dumps({"chunks": chunks}, ensure_ascii=False),
                                   encoding="utf-8")


def _tdoc_tree(base: Path, tdoc: str, chunks: list[dict], meeting: str = "MEET_1") -> None:
    d = base / meeting / tdoc
    d.mkdir(parents=True, exist_ok=True)
    (d / "chunks.json").write_text(
        json.dumps({"tdocNumber": tdoc, "meetingId": meeting, "chunks": chunks}, ensure_ascii=False),
        encoding="utf-8")


def _check_unnamed_count() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        GATE.PARSED = Path(tmp)
        _spec_tree(Path(tmp) / "ts" / "RAN1", "38.211",
                   [{"text": "이름 없음"} for _ in range(21)])
        r = GATE.scan("ts", "RAN1")
        check("이름 없는 청크 — 표본 한도 밖도 계수",
              r["unnamed"] == 21 and len(r["unnamed_files"]) == 20, str(r))
        argv = sys.argv[:]
        try:
            sys.argv = ["x", "--kind", "ts", "--wg", "RAN1"]
            with contextlib.redirect_stdout(io.StringIO()):
                got = GATE.main()
            check("이름 없는 청크 — 표본 한도 밖도 실패", got == 1)
        finally:
            sys.argv = argv


def _check_unobserved() -> None:
    for title, variant in (
        ("빈 파싱 트리", "empty"),
        ("청크 배열이 빈 파일", "empty_chunks"),
        ("요청하지 않은 WG의 청크만 존재", "other_wg"),
        ("요청하지 않은 종류의 청크만 존재", "other_kind"),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            GATE.PARSED = Path(tmp)
            if variant == "empty_chunks":
                _spec_tree(Path(tmp) / "ts" / "RAN1", "38.211", [])
            elif variant == "other_wg":
                _spec_tree(Path(tmp) / "ts" / "RAN2", "38.211",
                           [{"chunkId": "38.211-1-001", "text": "가"}])
            elif variant == "other_kind":
                _tdoc_tree(Path(tmp) / "tdocs" / "RAN1", "R1-2400001",
                           [{"chunkIndex": 1, "content": "가"}])
            report = Path(tmp) / "diagnostic.json"
            argv = sys.argv[:]
            out = io.StringIO()
            try:
                sys.argv = ["x", "--kind", "ts", "--wg", "RAN1", "--json", str(report)]
                with contextlib.redirect_stdout(out):
                    got = GATE.main()
            finally:
                sys.argv = argv
            payload = json.loads(report.read_text(encoding="utf-8"))
            check(title + " — 무관측 실패", got == 1)
            check(title + " — 성공 표시 없이 무판정 기록",
                  "적재 대상 청크가 0개" in out.getvalue() and "✅" not in out.getvalue()
                  and payload["scope"]["trees_scanned"] == (1 if variant == "empty_chunks" else 0)
                  and all(r["chunks"] == 0 for r in payload["trees"]))


def _check_declared_owners() -> None:
    for doc, (owner, _reason) in GATE.DECLARED_OWNER.items():
        wg = owner.split("#", 1)[0]
        other = owner + "-other"
        with tempfile.TemporaryDirectory() as tmp:
            GATE.PARSED = Path(tmp)
            base = Path(tmp) / "tdocs" / wg
            other_owners = [(number, meeting) for number, (meeting, _) in GATE.DECLARED_OWNER.items()
                            if number != doc and meeting.split("#", 1)[0] == wg]
            def write_other_owners():
                for number, meeting in other_owners:
                    _tdoc_tree(base, number, [{"chunkIndex": 1, "content": "other declared owner"}], meeting)
            write_other_owners()
            _tdoc_tree(base, doc, [{"chunkIndex": 1, "content": "owner"}], owner)
            _tdoc_tree(base, doc, [{"chunkIndex": 1, "content": "other"},
                                  {"chunkIndex": 2, "content": "other-only"}], other)
            r = GATE.scan("tdoc", wg)
            check(doc + " — 공유 선언으로 문서 전체 제외",
                  r["chunks"] == 3 + len(other_owners) and r["eligible_chunks"] == 1 + len(other_owners)
                  and r["declared_excluded_chunks"] == 2
                  and r["declared_excluded_documents"] == 1
                  and r["masked_other_body"] == 0 and not r["canonical_owner_missing"]
                  and not r["invalid_files"], str(r))
            _tdoc_tree(base, doc, [{"chunkIndex": 1, "content": "owner"},
                                  {"chunkIndex": 1, "content": "owner"}], owner)
            r = GATE.scan("tdoc", wg)
            check(doc + " — 두 번째 통과에도 같은 소유 규칙",
                  r["dup_same_body"] == 1 and r["masked_same_body"] == 1
                  and r["masked_other_body"] == 0, str(r))
            _tdoc_tree(base, doc, [{"chunkIndex": 1, "content": "owner"},
                                  {"chunkIndex": 1, "content": "other owner body"}], owner)
            check(doc + " — 소유본 내부 본문 충돌은 실패",
                  GATE.scan("tdoc", wg)["masked_other_body"] == 1)
            _tdoc_tree(base, doc, [{"content": "unnamed owner"}], owner)
            check(doc + " — 소유본 이름 없음은 실패", GATE.scan("tdoc", wg)["unnamed"] == 1)
            owner_file = base / owner / doc / "chunks.json"
            owner_file.unlink()
            for number, meeting in other_owners:
                (base / meeting / number / "chunks.json").unlink()
            argv = sys.argv[:]
            out = io.StringIO()
            try:
                sys.argv = ["x", "--kind", "tdoc", "--wg", wg]
                with contextlib.redirect_stdout(out):
                    code = GATE.main()
                check(doc + " — 전부 제외된 입력은 빈 원본과 구별",
                      code == 1 and "대상 0" in out.getvalue()
                      and "선언 제외 2청크/1문서" in out.getvalue()
                      and "적재 대상 청크가 0개" in out.getvalue() and "✅" not in out.getvalue())
            finally:
                sys.argv = argv
            write_other_owners()
            _tdoc_tree(base, "new-undesignated-doc", [{"chunkIndex": 1, "content": "unrelated"}])
            r = GATE.scan("tdoc", wg)
            check(doc + " — 다른 문서가 있어도 소유본 부재 실패",
                  len(r["canonical_owner_missing"]) == 1 and r["eligible_chunks"] == 1 + len(other_owners))
            other_file = base / other / doc / "chunks.json"
            other_file.unlink()
            check(doc + " — 양쪽 사본이 모두 없어도 소유본 부재 실패",
                  len(GATE.scan("tdoc", wg)["canonical_owner_missing"]) == 1)
            _tdoc_tree(base, doc, [{"chunkIndex": 1, "content": "other"},
                                  {"chunkIndex": 2, "content": "other-only"}], other)
            argv = sys.argv[:]
            try:
                sys.argv = ["x", "--kind", "tdoc", "--wg", wg]
                with contextlib.redirect_stdout(io.StringIO()):
                    code = GATE.main()
                check(doc + " — 소유본 부재 CLI 실패", code == 1)
            finally:
                sys.argv = argv
            _tdoc_tree(base, doc, [], owner)
            check(doc + " — 빈 소유본으로 부재를 감추지 않음",
                  len(GATE.scan("tdoc", wg)["canonical_owner_missing"]) == 1)
            _tdoc_tree(base, doc, [{"chunkIndex": 1, "content": "owner"}], owner)
            payload = json.loads(owner_file.read_text())
            for field, value in (("meetingId", None), ("meetingId", other), ("tdocNumber", "wrong-doc")):
                owner_file.write_text(json.dumps(dict(payload, **{field: value})))
                r = GATE.scan("tdoc", wg)
                check(doc + " — header/folder 불일치 " + field + repr(value),
                      len(r["invalid_files"]) == 1 and len(r["canonical_owner_missing"]) == 1)
            owner_file.write_text(json.dumps(dict(payload, chunks=[{"chunkIndex": 1, "content": "owner",
                                                                  "meetingId": other}])))
            check(doc + " — 청크 회의 불일치 실패", len(GATE.scan("tdoc", wg)["invalid_files"]) == 1)
            payload.pop("meetingId")
            owner_file.write_text(json.dumps(payload))
            check(doc + " — loader와 같은 폴더 기반 회의 projection",
                  not GATE.scan("tdoc", wg)["invalid_files"])

    with tempfile.TemporaryDirectory() as tmp:
        GATE.PARSED = Path(tmp)
        base = Path(tmp) / "tdocs" / "RAN1"
        for meeting, text in (("MEET_1", "first"), ("MEET_2", "second")):
            _tdoc_tree(base, "undeclared-doc", [{"chunkIndex": 1, "content": text}], meeting)
        r = GATE.scan("tdoc", "RAN1")
        check("미선언 회의 간 다른 본문 재사용은 계속 실패",
              r["masked_other_body"] == 1 and r["declared_excluded_chunks"] == 0)
        path = base / "MEET_1" / "undeclared-doc" / "chunks.json"
        for malformed in ([], {}, {"chunks": None}, {"chunks": [None]}):
            path.write_text(json.dumps(malformed))
            check("오류 입력은 읽기 오류로 남음 " + repr(malformed),
                  len(GATE.scan("tdoc", "RAN1")["invalid_files"]) == 1)


def _check_absent_declared_tree() -> None:
    for wg in sorted({meeting.split("#", 1)[0] for meeting, _ in GATE.DECLARED_OWNER.values()}):
        with tempfile.TemporaryDirectory() as tmp:
            GATE.PARSED = Path(tmp)
            _spec_tree(Path(tmp) / "ts" / wg, "valid-spec", [{"chunkId": "valid-001", "text": "present"}])
            report = Path(tmp) / "diagnostic.json"
            argv = sys.argv[:]
            try:
                sys.argv = ["x", "--wg", wg, "--json", str(report)]
                with contextlib.redirect_stdout(io.StringIO()):
                    code = GATE.main()
            finally:
                sys.argv = argv
            result = json.loads(report.read_text())
            tdocs = [row for row in result["trees"] if row["kind"] == "tdoc"]
            check(wg + " — TDOC 트리 전체 부재도 다른 종류에 가려지지 않음",
                  code == 1 and len(tdocs) == 1 and tdocs[0]["files"] == 0
                  and tdocs[0]["chunks"] == 0 and tdocs[0]["canonical_owner_missing"]
                  and any(row["kind"] == "ts" and row["eligible_chunks"] == 1 for row in result["trees"]))


def _check_input_publication() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        report = root / "diagnostic.json"
        previous = b'{"previous":"retained"}\n'
        ts = root / "ts/RAN1"
        _spec_tree(ts, "valid", [{"chunkId": "unique", "text": "body"}])
        source = ts / "valid/chunks.json"

        def run(*extra):
            with patch.object(GATE, "PARSED", root), \
                    patch.object(sys, "argv", ["gate", "--kind", "ts", "--wg", "RAN1",
                                               "--json", str(report), *extra]), \
                    contextlib.redirect_stdout(io.StringIO()):
                return GATE.main()

        check("정상 입력과 원자 보고서", run() == 0)
        check("명시 혼합 범위의 누락은 다른 트리에 가려지지 않음",
              run("--kind", "tr") == 1
              and json.loads(report.read_text())["scope"]["missing_requested_trees"] == ["tr/RAN1"])
        _spec_tree(root / "tr/RAN1", "empty", [])
        check("명시 혼합 범위의 빈 청크도 무판정 실패", run("--kind", "tr") == 1)
        (root / "tr/RAN1/empty/chunks.json").unlink()
        (root / "tr/RAN1/empty").rmdir()
        (root / "tr/RAN1").rmdir()
        (root / "tr").rmdir()
        valid = source.read_bytes()
        for malformed in (b'{}', b'{"chunks":null}', b'\xff', b'{'):
            source.write_bytes(malformed)
            check("잘못된 청크 입력 거절 " + repr(malformed), run() == 1)
        source.write_bytes(valid)
        check("입력 복구 재실행", run() == 0)
        for repeated in (("--kind", "ts"), ("--wg", "RAN1")):
            previous_report = report.read_bytes()
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    run(*repeated)
            except SystemExit as error:
                rejected = error.code == 2
            else:
                rejected = False
            check("중복 선택은 집계/기록 전에 거절 " + repr(repeated),
                  rejected and report.read_bytes() == previous_report)
        for operation in ("fsync", "replace"):
            for failure in (OSError, KeyboardInterrupt):
                report.write_bytes(previous)
                stopped = False
                with patch("atomic_io.os." + operation, side_effect=failure("synthetic publish failure")):
                    try:
                        code = run()
                    except KeyboardInterrupt:
                        stopped = True
                check("보고서 " + operation + failure.__name__ + " — 실패/중단",
                      stopped if failure is KeyboardInterrupt else code == 1)
                check("보고서 이전 바이트/임시 정리",
                      report.read_bytes() == previous
                      and set(root.iterdir()) == {root / "ts", report})
                check("보고서 복구 재실행", run() == 0)
        original_read = Path.read_text
        for failure in (OSError, KeyboardInterrupt):
            def unreadable(path, *args, **kwargs):
                if path == source:
                    raise failure("synthetic source read failure")
                return original_read(path, *args, **kwargs)
            with patch.object(Path, "read_text", unreadable):
                try:
                    code = run()
                except KeyboardInterrupt:
                    code = "interrupted"
            check("청크 읽기 오류/중단 " + failure.__name__,
                  code == ("interrupted" if failure is KeyboardInterrupt else 1)
                  and source.read_bytes() == valid)
            check("청크 읽기 복구 재실행", run() == 0)


def main() -> int:
    # ── 전제: 적재 자리가 이 이름에서만 나온다 ──────────────────────────────
    sec = _fn(PROJECT_ROOT / "scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py")
    check("section 로더 — 같은 chunkId 는 같은 자리",
          sec("38.211-6.3.3.1-001") == sec("38.211-6.3.3.1-001"))
    check("section 로더 — 다른 chunkId 는 다른 자리",
          sec("38.211-6.3.3.1-001") != sec("38.211-6.3.3.1-002"))

    td = _fn(PROJECT_ROOT / "scripts/tsg/RAN/formal/RAN1/phase-6/qdrant/02_load_qdrant.py")
    check("tdoc 로더 — 같은 (tdocNumber, chunkIndex) 는 같은 자리",
          td("R1-2400001", 3) == td("R1-2400001", 3))
    check("tdoc 로더 — 다른 chunkIndex 는 다른 자리",
          td("R1-2400001", 3) != td("R1-2400001", 4))

    with tempfile.TemporaryDirectory() as tmp:
        GATE.PARSED = Path(tmp)
        ts = Path(tmp) / "ts" / "RAN1"

        # ── 맞는 트리를 붉게 칠하지 않는가 ──────────────────────────────────
        _spec_tree(ts, "38.211", [
            {"chunkId": "38.211-1-001", "text": "가"},
            {"chunkId": "38.211-1-002", "text": "나"},
        ])
        r = GATE.scan("ts", "RAN1")
        check("맞는 트리 — 겹침 없음",
              r["chunks"] == 2 and r["masked_other_body"] == 0
              and r["masked_same_body"] == 0 and r["unnamed"] == 0, str(r))

        # ── 같은 본문 겹침: 잃는 것이 없으므로 손실로 세지 않는다 ────────────
        _spec_tree(ts, "38.212", [
            {"chunkId": "38.212-1-001", "text": "같다"},
            {"chunkId": "38.212-1-001", "text": "같다"},
        ])
        r = GATE.scan("ts", "RAN1")
        check("같은 본문 겹침 — 군더더기로만 셈",
              r["dup_same_body"] == 1 and r["masked_same_body"] == 1
              and r["masked_other_body"] == 0, str(r))

        # ── 방언: 같은 본문이 `text` 와 `content` 로 갈려 있어도 같은 본문 ───
        _spec_tree(ts, "38.212", [
            {"chunkId": "38.212-1-001", "text": "같다"},
            {"chunkId": "38.212-1-001", "content": "같다"},
        ])
        r = GATE.scan("ts", "RAN1")
        check("방언 함정 — text/content 는 같은 본문",
              r["dup_other_body"] == 0 and r["masked_same_body"] == 1, str(r))

        # ── 다른 본문 겹침: 이것이 진짜 손실이다 ────────────────────────────
        _spec_tree(ts, "38.212", [
            {"chunkId": "38.212-1-001", "text": "앞"},
            {"chunkId": "38.212-1-001", "text": "뒤"},
        ])
        r = GATE.scan("ts", "RAN1")
        check("다른 본문 겹침 검출",
              r["dup_other_body"] == 1 and r["masked_other_body"] == 1
              and r["masked_same_body"] == 0 and r["examples"] == ["38.212-1-001"], str(r))

        # ── 세 번 겹치면 가려지는 본문은 둘 ─────────────────────────────────
        _spec_tree(ts, "38.212", [
            {"chunkId": "38.212-1-001", "text": "하나"},
            {"chunkId": "38.212-1-001", "text": "둘"},
            {"chunkId": "38.212-1-001", "text": "셋"},
        ])
        r = GATE.scan("ts", "RAN1")
        check("겹침 수 − 1 만큼 가려짐", r["masked_other_body"] == 2, str(r))

        # ── 이름이 아예 없으면 유도할 자리가 없다 ───────────────────────────
        _spec_tree(ts, "38.212", [{"text": "이름 없음"}])
        r = GATE.scan("ts", "RAN1")
        check("이름 없는 청크 검출", r["unnamed"] == 1, str(r))

        # ── 겹침은 파일 하나 안이 아니라 **트리 전체**에서 본다 ─────────────
        # ts/tr 는 spec 마다 파일이 갈리지만 컬렉션은 하나다. 파일별로만 보면
        # 두 spec 파일에 같은 이름이 있어도 통과해 버린다.
        _spec_tree(ts, "38.212", [{"chunkId": "공용-001", "text": "앞"}])
        _spec_tree(ts, "38.213", [{"chunkId": "공용-001", "text": "뒤"}])
        r = GATE.scan("ts", "RAN1")
        check("파일을 건너뛴 겹침도 검출",
              r["dup_other_body"] == 1 and r["masked_other_body"] == 1, str(r))
        for spec in ("38.212", "38.213"):
            (ts / spec / "chunks.json").unlink()

        # ── tdoc 은 (tdocNumber, chunkIndex) 가 이름이다 ────────────────────
        tdocs = Path(tmp) / "tdocs" / "RAN1"
        _tdoc_tree(tdocs, "R1-2400001", [
            {"chunkIndex": 1, "content": "가"}, {"chunkIndex": 2, "content": "나"}])
        _tdoc_tree(tdocs, "R1-2400002", [
            {"chunkIndex": 1, "content": "다"}])
        r = GATE.scan("tdoc", "RAN1")
        check("tdoc — 문서가 다르면 같은 chunkIndex 도 겹침 아님",
              r["chunks"] == 3 and r["masked_other_body"] == 0, str(r))

        _tdoc_tree(tdocs, "R1-2400002", [
            {"chunkIndex": 1, "content": "다"}, {"chunkIndex": 1, "content": "라"}])
        r = GATE.scan("tdoc", "RAN1")
        check("tdoc — 한 문서 안 chunkIndex 겹침 검출",
              r["masked_other_body"] == 1 and r["examples"] == ["R1-2400002_1"], str(r))

        # ── 종료 코드 ───────────────────────────────────────────────────────
        argv = sys.argv[:]
        sys.argv = ["x", "--kind", "tdoc", "--wg", "RAN1"]
        try:
            check("손실이 있으면 exit 1", GATE.main() == 1)
            _tdoc_tree(tdocs, "R1-2400002", [{"chunkIndex": 1, "content": "다"}])
            check("손실이 없으면 exit 0", GATE.main() == 0)
        finally:
            sys.argv = argv

    _check_unnamed_count()
    _check_unobserved()
    _check_declared_owners()
    _check_absent_declared_tree()
    _check_input_publication()

    print(f"\n{'🔴 실패 ' + str(len(FAILS)) if FAILS else '✅ 전부 통과'}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
