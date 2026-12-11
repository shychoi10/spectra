#!/usr/bin/env python3
"""파싱 트리와 TDoc 벡터 컬렉션의 ID 집합 대조를 합성 입력으로 확인한다.

고아 포인트, 누락 포인트, 빈 청크 적재와 잘못된 회의 사본의 적재를 각각
검사하고 정상 집합은 허용한다. RAN1~5 실제 로더에서 ID 생성 함수를 추출해
검사기의 ID 식과 직접 대조한다. 디스크 입력과 클라이언트 응답은 합성 자료이며
실제 Qdrant에는 접속하지 않는다. CLI의 연결 종료와 보고서 게시 실패도 확인한다.

사용:
    python3 scripts/common/data-integrity/test_check_vdb_tree_parity.py

종료 코드: 0은 모두 통과, 1은 실패 사례 있음. LLM 호출은 없다."""
from __future__ import annotations

import ast
from contextlib import redirect_stdout
import io
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = next(p for p in HERE.parents if (p / ".git").exists())
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

#: 이 픽스처가 대조하는 TSG. **사유**: phase-6 로더가 RAN 에만 있다.
COVERED_TSGS = ("RAN",)


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GATE = _load(HERE / "check_vdb_tree_parity.py", "vdb_tree_parity")

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'✅' if ok else '🔴'} {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)


def _tree(root: Path, docs: dict[str, list[str | None]]) -> None:
    """{문서: [청크 본문…]} 을 파싱 트리 모양으로 적는다. None = 본문 없음."""
    for tdoc, bodies in docs.items():
        d = root / "MEET_1" / tdoc
        d.mkdir(parents=True, exist_ok=True)
        (d / "chunks.json").write_text(json.dumps({
            "tdocNumber": tdoc,
            "chunks": [{"chunkIndex": i, "content": b or ""}
                       for i, b in enumerate(bodies, 1)],
        }, ensure_ascii=False), encoding="utf-8")


def _fn(loader: Path):
    """적재 모듈의 최상위 코드를 실행하지 않고 정확한 id 함수만 컴파일한다."""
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


def cli_boundaries() -> None:
    """실제 main의 연결 해제와 보고서 게시 실패를 작은 fake client로 확인한다."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        wg = GATE.WGS[0]
        _tree(root / wg, {"D-CLI": ["synthetic body"]})
        pid = GATE.point_id("D-CLI", 1)
        report = root / "report.json"
        client = SimpleNamespace(
            get_collections=lambda: SimpleNamespace(collections=[
                SimpleNamespace(name=axis.qdrant_collection(wg, "tdoc_chunks"))]),
            count=lambda **kw: SimpleNamespace(count=1),
            scroll=lambda *a, **k: ([SimpleNamespace(id=pid)], None),
            close=lambda: None,
        )
        for error in (None, OSError("synthetic replace failure"), KeyboardInterrupt()):
            report.write_bytes(b"previous report")
            interrupted = False
            with patch.dict(sys.modules, {"qdrant_client": SimpleNamespace(
                    QdrantClient=lambda **kw: client)}), \
                 patch.object(GATE, "PARSED_BASE", root), \
                 patch.object(client, "close") as close, \
                 patch.object(sys, "argv", ["gate", "--wg", wg, "--json", str(report)]), \
                 redirect_stdout(io.StringIO()):
                if error is None:
                    rc = GATE.main()
                else:
                    with patch("common.atomic_io.os.replace", side_effect=error):
                        try:
                            rc = GATE.main()
                        except KeyboardInterrupt:
                            interrupted = True
                            rc = None
            if error is None:
                ok = rc == 0 and json.loads(report.read_text())[wg]["missing"] == 0
            else:
                ok = (interrupted if isinstance(error, KeyboardInterrupt) else rc == 1)
                ok = ok and report.read_bytes() == b"previous report"
            check("main 보고서/연결 경계: " + (type(error).__name__ if error else "정상"),
                  ok and close.call_count == 1 and not list(root.glob(".*.tmp")))


def collection_observation_boundaries() -> None:
    """실제 전체 조회의 건수·신원·페이지 진행 검사를 합성 응답으로 확인한다."""
    def make_client(counts, pages):
        count_responses = iter(counts)
        page_responses = iter(pages)
        calls = {"count": [], "scroll": []}

        def count(**kwargs):
            calls["count"].append(kwargs)
            value = next(count_responses)
            if isinstance(value, Exception):
                raise value
            return SimpleNamespace(count=value)

        def scroll(name, **kwargs):
            calls["scroll"].append((name, kwargs))
            value = next(page_responses)
            if isinstance(value, Exception):
                raise value
            ids, offset = value
            return [SimpleNamespace(id=pid) for pid in ids], offset

        return SimpleNamespace(count=count, scroll=scroll), calls

    for label, counts, pages, expected, error in (
        ("정상 전체 조회", [2, 2], [([1], 7), ([2], None)], {1, 2}, None),
        ("빈 컬렉션", [0, 0], [([], None)], set(), None),
        ("빈 중간 페이지", [2, 2], [([1], 7), ([], 8), ([2], None)], {1, 2}, None),
        ("조기 종료", [3, 3], [([1, 2], None)], None, "전체 조회 불완전"),
        ("페이지 내 중복", [2], [([1, 1], None)], None, "point id 중복"),
        ("페이지 간 중복", [2], [([1], 7), ([1], None)], None, "point id 중복"),
        ("조회 중 건수 증가", [2, 3], [([1, 2], None)], None, "건수 변경"),
        ("조회 중 건수 감소", [2, 1], [([1, 2], None)], None, "건수 변경"),
        ("사전 건수 초과", [1], [([1, 2], None)], None, "exact count를 초과"),
        ("offset 반복", [2], [([1], 7), ([], 7)], None, "offset 반복"),
        ("같은 offset 재시도", [2, 2],
         [OSError("synthetic transport"), ([1], 7), OSError("synthetic transport"),
          ([], 8), ([2], None)], {1, 2}, None),
        ("건수 조회 재시도", [OSError("synthetic count transport"), 1, 1],
         [([1], None)], {1}, None),
        ("스크롤 재시도 소진", [1], [OSError("synthetic transport")] * 3,
         None, "스크롤 실패"),
    ):
        client, calls = make_client(counts, pages)
        try:
            actual = GATE.collection_ids(client, "synthetic")
        except RuntimeError as exc:
            check("전체 조회: " + label, error is not None and error in str(exc))
        else:
            check("전체 조회: " + label, error is None and actual == expected)
        check("동일 컬렉션 exact count: " + label,
              bool(calls["count"]) and all(
                  kwargs == {"collection_name": "synthetic", "exact": True}
                  for kwargs in calls["count"]))
        check("조회 payload/vector 생략: " + label,
              all(name == "synthetic" and kwargs["with_payload"] is False
                  and kwargs["with_vectors"] is False for name, kwargs in calls["scroll"]))
        if label == "같은 offset 재시도":
            check("재시도 시 offset 유지", [kwargs["offset"] for _, kwargs
                  in calls["scroll"]] == [None, None, 7, 7, 8])

    for value in (True, "1", -1, None, 1.0):
        for phase in ("사전", "사후"):
            counts = [value] if phase == "사전" else [1, value]
            client, calls = make_client(counts, [([1], None)])
            try:
                GATE.collection_ids(client, "synthetic")
            except RuntimeError as exc:
                check(f"{phase} count 형식 검사", "exact count" in str(exc), repr(value))
            else:
                check(f"{phase} count 형식 검사", False, repr(value))
            if phase == "사전":
                check("사전 count 오류 시 스크롤 없음", not calls["scroll"])
    for bad_id in (True, "1", -1, None, 1.0):
        client, _ = make_client([1], [([bad_id], None)])
        try:
            GATE.collection_ids(client, "synthetic")
        except RuntimeError as exc:
            check("point id 형식 검사", "point id는" in str(exc), repr(bad_id))
        else:
            check("point id 형식 검사", False, repr(bad_id))
    for offset in (True, -1, "", " ", 1.0, []):
        client, _ = make_client([1], [([1], offset)])
        try:
            GATE.collection_ids(client, "synthetic")
        except RuntimeError as exc:
            check("offset 형식 검사", "offset 형식" in str(exc), repr(offset))
        else:
            check("offset 형식 검사", False, repr(offset))


def incomplete_collection_cli_boundaries() -> None:
    """디스크와 같은 일부 ID만 받은 경우 실제 5WG main이 성공을 거절한다."""
    for wg in GATE.WGS:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _tree(root / wg, {"D-PARTIAL": ["synthetic body"]})
            pid = GATE.point_id("D-PARTIAL", 1)
            client = SimpleNamespace(
                get_collections=lambda: SimpleNamespace(collections=[SimpleNamespace(
                    name=axis.qdrant_collection(wg, "tdoc_chunks"))]),
                count=lambda **kw: SimpleNamespace(count=2),
                scroll=lambda *a, **kw: ([SimpleNamespace(id=pid)], None),
                close=lambda: None,
            )
            with patch.dict(sys.modules, {"qdrant_client": SimpleNamespace(
                    QdrantClient=lambda **kw: client)}), \
                 patch.object(GATE, "PARSED_BASE", root), \
                 patch.object(client, "close") as close, \
                 patch.object(GATE, "compare") as compare, \
                 patch.object(sys, "argv", ["gate", "--wg", wg]), \
                 redirect_stdout(io.StringIO()):
                rc = GATE.main()
            check(f"{wg} 불완전 컬렉션은 집합 대조 전 거절",
                  rc == 1 and compare.call_count == 0 and close.call_count == 1)


def ownership_boundaries() -> None:
    number = "SYNTHETIC-OWNER"
    cases = (
        ("겹침 없는 사본", {"A": [(1, "owner")], "Z": [(2, "copy")]}, {1: "owner"}),
        ("같은 본문의 추가 청크", {"A": [(1, "same")],
                                    "Z": [(1, "same"), (2, "copy")]}, {1: "same"}),
        ("사본의 빈 본문", {"A": [(1, "owner")], "Z": [(1, "")]}, {1: "owner"}),
        ("소유 회의의 빈 본문", {"A": [(1, "")], "Z": [(1, "copy")]}, {}),
        ("소유 회의가 선택 범위 밖", {"Z": [(1, "copy")]}, {}),
        ("소유 청크와 겹치지 않는 여러 사본",
         {"A": [(1, "owner")], "Y": [(2, "other")], "Z": [(2, "copy")]}, {1: "owner"}),
        ("세 회의에서 선언 소유 회의 우선",
         {"A": [(1, "owner")], "Y": [(1, "other")], "Z": [(1, "copy")]}, {1: "owner"}),
        ("세 회의 중 소유 회의와 같은 본문의 사본",
         {"A": [(1, "owner")], "Y": [(1, "other")], "Z": [(1, "owner")]}, {1: "owner"}),
    )
    for label, meetings, loaded in cases:
        with tempfile.TemporaryDirectory() as tmp, \
             patch.object(GATE, "DECLARED_OWNER", {number: ("A", "synthetic declaration")}):
            root = Path(tmp)
            for meeting, chunks in meetings.items():
                # 파싱 문서의 디렉토리 별칭과 tdocNumber가 달라도 같은 신원이다.
                document = root / meeting / "directory-alias" / "chunks.json"
                document.parent.mkdir(parents=True)
                document.write_text(json.dumps({"tdocNumber": number, "chunks": [
                    {"chunkIndex": index, "content": body} for index, body in chunks]}))
            decoy = root / "A" / number / "chunks.json"
            decoy.parent.mkdir(parents=True, exist_ok=True)
            decoy.write_text(json.dumps({"tdocNumber": "DECOY", "chunks": []}))
            bodies = {GATE.point_id(number, index): body for index, body in loaded.items()}
            def retrieve(_coll, *, ids, **kw):
                return [SimpleNamespace(payload={"content": bodies[pid]})
                        for pid in ids if pid in bodies]
            client = SimpleNamespace(retrieve=retrieve)
            ownership = {}
            where, empty, unread, collisions = GATE.scan_tree(root, ownership=ownership)
            result = GATE.classify_collisions(root, collisions, client, "synthetic",
                                             ownership=ownership)
            report = GATE.compare(where, empty, set(bodies), result["excluded"])
            check("회의 선택 규칙: " + label,
                  not unread and not result["intra"]
                  and not any(c.get("verdict") for c in result["divergent"])
                  and not any(report[key] for key in ("missing", "orphan", "loaded_empty", "chimera")))
            if result["excluded"]:
                bad = GATE.compare(where, empty, set(bodies) | result["excluded"], result["excluded"])
                check("사본만의 청크 적재는 키메라: " + label, bad["chimera"] > 0)


def main() -> int:
    # ① id 유도식이 5 WG 로더와 같은가 — 이 게이트의 전제
    for wg in axis.wgs_in(COVERED_TSGS):
        loader = (axis.tree_path("scripts", wg=wg) /
                  "phase-6" / "qdrant" / "02_load_qdrant.py")
        if not loader.is_file():
            check(f"{wg} 로더 존재", False, str(loader))
            continue
        # 적재기의 초기화 동작과 분리해 실제 ID 생성 함수만 실행한다.
        point_id = _fn(loader)
        same = all(point_id(t, i) == GATE.point_id(t, i)
                   for t, i in [("R1-2400001", 1), ("R4-1807099", 12), ("R5-236442", 0)])
        check(f"{wg} 로더와 id 유도식 동일", same)

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _tree(root, {"D-1": ["a", "b", "c"], "D-2": ["x", None]})
        where, empty, unread, collide = GATE.scan_tree(root)
        check("트리 읽기", len(where) == 5 and len(empty) == 1 and not unread and not collide,
              f"청크 {len(where)} · 빈 {len(empty)}")

        good = set(where) - empty
        r = GATE.compare(where, empty, good)
        check("맞는 상태를 잡지 않음",
              not (r["orphan"] or r["missing"] or r["loaded_empty"]), str(r))

        # ② 고아 — 트리에 없는 id 가 컬렉션에 있다
        r = GATE.compare(where, empty, good | {999999})
        check("고아 검출", r["orphan"] == 1 and r["orphan_ids"] == ["999999"], str(r["orphan_ids"]))

        # ③ 결손 — 본문 있는 청크의 id 가 컬렉션에 없다
        drop = sorted(good)[0]
        r = GATE.compare(where, empty, good - {drop})
        check("결손 검출", r["missing"] == 1 and r["missing_where"] == [where[drop]],
              str(r["missing_where"]))

        # ④ 빈 청크 적재 — 본문 없는 청크의 id 가 컬렉션에 있다
        r = GATE.compare(where, empty, good | empty)
        check("빈 청크 적재 검출", r["loaded_empty"] == 1, str(r["loaded_empty_where"]))

        # ⑤ 자리표 겹침 — 한 문서의 두 청크가 같은 chunkIndex 를 주장한다
        col = root / "MEET_1" / "D-3"
        col.mkdir(parents=True)
        (col / "chunks.json").write_text(json.dumps({
            "tdocNumber": "D-3",
            "chunks": [{"chunkIndex": 1, "content": "p"}, {"chunkIndex": 1, "content": "q"}],
        }), encoding="utf-8")
        _, _, _, collide = GATE.scan_tree(root)
        # prev/cur와 각 회의 ID를 보존해야 문서 내부의 중복과 회의 간 사본을 구분할 수 있다.
        check("자리표 겹침 검출",
              len(collide) == 1
              and collide[0]["tdoc"] == "D-3" and collide[0]["index"] == 1
              and collide[0]["prev"] == "MEET_1/D-3#1"
              and collide[0]["cur"] == "MEET_1/D-3#1"
              and collide[0]["prev_meeting"] == collide[0]["cur_meeting"] == "MEET_1",
              str(collide))

        # ⑥ 읽지 못한 파일을 "없는 것"으로 삼키지 않는다
        (col / "chunks.json").write_text("{ 깨진", encoding="utf-8")
        where2, _, unread, _ = GATE.scan_tree(root)
        check("못 읽은 파일은 이름으로 남는다",
              len(unread) == 1 and len(where2) == 5, f"unread={len(unread)}")

        for raw in (b"\xff", b"{}", b"[]", b'{"chunks":null}',
                    b'{"chunks":[false]}', b'{"chunks":[{"chunkIndex":true}]}',
                    b'{"chunks":[{"chunkIndex":-1}]}',
                    b'{"chunks":[{"content":42}]}'):
            (col / "chunks.json").write_bytes(raw)
            _, _, unread, _ = GATE.scan_tree(root)
            check("정상 문서와 섞인 입력 형식 오류 보고", len(unread) == 1, repr(raw))

    collection_observation_boundaries()
    incomplete_collection_cli_boundaries()
    cli_boundaries()
    ownership_boundaries()

    if FAILS:
        print(f"\n🔴 실패 {len(FAILS)}: {', '.join(FAILS)}")
        return 1
    print("\n✅ 합성 입력의 신원 불일치·불완전 조회 거절과 정상 집합 허용을 확인했습니다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
