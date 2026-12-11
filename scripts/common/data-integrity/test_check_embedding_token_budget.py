#!/usr/bin/env python3
"""임베딩 토큰 예산 AST 검사의 합성 회귀 사례.

문자 수 절단, 토큰 처리 누락, 허용 wrapper 경로를 구성해 예상 진단을 대조한다.
검사기 자신의 설명·표현식은 입력 위반으로 집계되지 않는지도 확인한다."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
GATE = HERE / "check_embedding_token_budget.py"

CASES = [
    (
        "글자 슬라이스",
        "a.py",
        'client.embeddings.create(model="m", input=[t[:16000] for t in texts])\n',
        1,
    ),
    (
        "적재하면서 가드 없음",
        "b.py",
        'r = client.embeddings.create(model="m", input=[c["content"] for c in chunks])\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        1,
    ),
    (
        "폐기된 문자 수 절단 옵션 참조",
        "c.py",
        'config.embedding_truncation_chars = emb.get("truncation_chars", 16000)\n',
        1,
    ),
    (
        "토큰 가드를 가져와서 거친 적재",
        "d.py",
        'from common.chunker import truncate_to_token_budget\n'
        'r = client.embeddings.create(\n'
        '    model="m", input=[truncate_to_token_budget(c) for c in chunks]\n'
        ')\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        0,
    ),
    (
        # 호출 이름만 있고 정의·import가 없는 경우를 별도로 검사한다.
        "가드를 부르지만 정의도 import 도 없다",
        "f.py",
        'r = client.embeddings.create(\n'
        '    model="m", input=[truncate_to_token_budget(c) for c in chunks]\n'
        ')\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        1,
    ),
    (
        "가드를 이 파일 안에서 정의해서 거친 적재",
        "g.py",
        'def truncate_to_token_budget(t):\n'
        '    return t\n'
        'r = client.embeddings.create(\n'
        '    model="m", input=[truncate_to_token_budget(c) for c in chunks]\n'
        ')\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        0,
    ),
    (
        # 별도 대입식에서 문자 수로 자른 뒤 helper에 전달하는 경우도 검사한다.
        "도우미를 거쳐 부르기 전에 글자로 자른다",
        "h.py",
        'texts = [t[:30000] for t in chunks]\n'
        'vectors = embed_batch_safe(client, texts)\n',
        1,
    ),
    (
        "도우미를 거치되 토큰으로 자른다",
        "i.py",
        'from common.chunker import truncate_to_token_budget\n'
        'texts = [truncate_to_token_budget(t) for t in chunks]\n'
        'vectors = embed_batch_safe(client, texts)\n',
        0,
    ),
    (
        # 다른 함수에서 같은 변수 이름을 쓴 경우 대입식을 서로 연결하지 않는다.
        "서로 다른 함수의 같은 이름을 구분한다",
        "j.py",
        'def preview(rows):\n'
        '    texts = [t[:2000] for t in rows]\n'
        '    return texts\n'
        'def go(chunks):\n'
        '    texts = [truncate_to_token_budget(t) for t in chunks]\n'
        '    return embed_batch_safe(client, texts)\n',
        0,
    ),
    (
        "upsert 없는 질의 임베딩은 적재기 가드 검사 대상이 아니다",
        "e.py",
        'v = client.embeddings.create(model="m", input=[query]).data[0].embedding\n',
        0,
    ),
    (
        # 토크나이저가 다르면 같은 한도를 적용해도 인코더의 토큰 수와 달라진다.
        # tiktoken 기준 토큰 수를 로컬 인코더의 토큰 수로 대체하지 않는지 검사한다.
        "로컬 적재기가 다른 토크나이저 기준으로 먼저 자른다",
        "k.py",
        'from common.chunker import truncate_to_token_budget\n'
        'from common.embedding_registry import embed_local\n'
        'vecs = embed_local(enc, [truncate_to_token_budget(c) for c in chunks])\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        1,
    ),
    (
        "로컬 적재기가 embed_local로 토큰 예산 처리를 위임한다",
        "l.py",
        'from common.embedding_registry import embed_local\n'
        'vecs = embed_local(enc, [c["content"] for c in chunks])\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        0,
    ),
    (
        # model.encode 직접 호출로 embed_local의 예산 처리를 생략하는 경우를 검사한다.
        "모델을 직접 로드해 embed_local 경로 없이 적재한다",
        "m.py",
        'from common.embedding_registry import load_local_encoder\n'
        'model = load_local_encoder(enc)\n'
        'vecs = model.encode([c["content"] for c in chunks])\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        1,
    ),
    (
        "같은 모듈의 wrapper를 거쳐 embed_local을 호출한다",
        "n.py",
        'from common.embedding_registry import embed_local, local_encoder_for\n'
        'def embed_all(enc, texts):\n'
        '    return embed_local(enc, texts)\n'
        'enc = local_encoder_for("x")\n'
        'vecs = embed_all(enc, [c["content"] for c in chunks])\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        0,
    ),
    (
        # embed라는 이름만으로 embed_local 호출 경로로 판정하지 않는다.
        "embed로 시작해도 embed_local을 호출하지 않는 wrapper",
        "o.py",
        'from common.embedding_registry import load_local_encoder\n'
        'def embed_everything(model, texts):\n'
        '    return model.encode(texts)\n'
        'model = load_local_encoder(enc)\n'
        'vecs = embed_everything(model, [c["content"] for c in chunks])\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        1,
    ),
    (
        # 함수 인자로 받은 embed_local을 실제 호출하는 wrapper도 허용한다.
        "함수 인자로 받은 embed_local을 호출하는 wrapper",
        "s.py",
        'from common.embedding_registry import embed_local, local_encoder_for\n'
        'def rested(fn, *args, **kwargs):\n'
        '    return fn(*args, **kwargs)\n'
        'enc = local_encoder_for("x")\n'
        'vecs = rested(embed_local, enc, [c["content"] for c in chunks])\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        0,
    ),
    (
        # embed_local을 인자로 받아도 호출하지 않으면 정상 경로로 판정하지 않는다.
        "embed_local을 인자로 받지만 호출하지 않는 wrapper",
        "t.py",
        'from common.embedding_registry import embed_local, load_local_encoder\n'
        'def rested(fn, model, texts):\n'
        '    return model.encode(texts)\n'
        'model = load_local_encoder(enc)\n'
        'vecs = rested(embed_local, model, [c["content"] for c in chunks])\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        1,
    ),
    (
        # wrapper를 거치는 로컬 적재기도 사전 토큰 절단 여부를 검사한다.
        "wrapper 호출 전에 다른 토큰 절단 함수를 호출한다",
        "u.py",
        'from common.embedding_registry import embed_local, local_encoder_for\n'
        'def rested(fn, *args, **kwargs):\n'
        '    return fn(*args, **kwargs)\n'
        'enc = local_encoder_for("x")\n'
        'texts = truncate_to_token_budget([c["content"] for c in chunks])\n'
        'vecs = rested(embed_local, enc, texts)\n'
        'qdrant.upsert(collection_name="x", points=pts)\n',
        1,
    ),
    (
        # embed_local 정의 자체에서 인코더 토큰 예산 처리를 생략한 경우다.
        "embed_local이 인코더 토큰 예산 함수를 호출하지 않는다",
        "q.py",
        'def embed_local(enc, texts, batch_size=4):\n'
        '    model = load_local_encoder(enc)\n'
        '    return model.encode(texts)\n',
        1,
    ),
    (
        "embed_local이 인코더 토큰 예산 함수를 호출한다",
        "r.py",
        'def embed_local(enc, texts, batch_size=4):\n'
        '    texts, n_cut = truncate_to_encoder_budget(enc, texts)\n'
        '    model = load_local_encoder(enc)\n'
        '    return model.encode(texts)\n',
        0,
    ),
    (
        "미호출 중첩 함수의 예산 처리를 embed_local의 처리로 인정하지 않는다",
        "nested_guard.py",
        'def embed_local(enc, texts):\n'
        '    def unused():\n'
        '        return truncate_to_encoder_budget(enc, texts)\n'
        '    return model.encode(texts)\n',
        1,
    ),
]

CONFIG_BAD = '{"embedding": {"model": "m", "truncation_chars": 16000}}\n'
CONFIG_OK = '{"embedding": {"model": "m", "batch_size": 30}}\n'


def run(tree: Path) -> int:
    r = subprocess.run(
        [sys.executable, str(GATE), "--scripts", str(tree)],
        capture_output=True, text=True,
    )
    return r.returncode


def input_contract() -> int:
    """현재 main/탐색/파서의 실패 관측과 복구를 작은 트리에서 검증한다."""
    spec = importlib.util.spec_from_file_location("token_budget_gate", GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    failed = 0
    checked = 0

    def check(ok: bool, label: str) -> None:
        nonlocal failed, checked
        checked += 1
        if not ok:
            failed += 1
            print(f"  ❌ 입력 계약: {label}")

    def actual(root: Path) -> tuple[int, str]:
        output = io.StringIO()
        # 저장소의 설정/소스를 읽지 않는 합성 project root다.
        with mock.patch.object(gate, "PROJECT_ROOT", root), \
                mock.patch.object(sys, "argv", [str(GATE), "--scripts", str(root)]), \
                contextlib.redirect_stdout(output):
            return gate.main(), output.getvalue()

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        source = root / "loader.py"
        config = root / "pipeline_config.json"
        source.write_text("value = 1\n", encoding="utf-8")
        code, output = actual(root)
        check(code == 0 and "SKIP" in output and "✅" not in output, "대상 없는 정상 코드")
        check(actual(root / "missing")[0] == 1, "존재하지 않는 root")
        for body in (b"def embed_local(:\n", b"value = '\xff'\n", b"value = 1\x00\n"):
            source.write_bytes(body)
            code, output = actual(root)
            check(code == 1 and "🔴" in output, f"손상 source {body!r}")
            source.write_text("value = 1\n", encoding="utf-8")
            check(actual(root)[0] == 0, "source 수정 후 재실행")
        for body in (b"{", b"\xff"):
            config.write_bytes(body)
            check(actual(root)[0] == 1, f"손상 JSON {body!r}")
            config.write_text(CONFIG_OK, encoding="utf-8")
            check(actual(root)[0] == 0, "JSON 수정 후 재실행")
        config.unlink()

        real_read = Path.read_text
        def denied(path, *args, **kwargs):
            if path == source:
                raise PermissionError("synthetic unreadable source")
            return real_read(path, *args, **kwargs)
        with mock.patch.object(Path, "read_text", denied):
            check(actual(root)[0] == 1, "파일 읽기 거절")
        for error in (PermissionError("synthetic subtree"), KeyboardInterrupt()):
            def broken_walk(*args, **kwargs):
                if isinstance(error, KeyboardInterrupt):
                    raise error
                kwargs["onerror"](error)
                return iter(())
            with mock.patch.object(gate.os, "walk", broken_walk):
                if isinstance(error, KeyboardInterrupt):
                    try:
                        actual(root)
                    except KeyboardInterrupt:
                        check(True, "탐색 중단 전파")
                    else:
                        check(False, "탐색 중단 전파")
                else:
                    check(actual(root)[0] == 1, "하위 디렉터리 읽기 거절")
            check(actual(root)[0] == 0, "탐색 실패/중단 후 재실행")

        source.write_text(
            'def truncate_to_token_budget(text):\n    return text\n'
            'client.embeddings.create(input=[truncate_to_token_budget(text)])\n'
            'qdrant.upsert(points=points)\n', encoding="utf-8")
        with mock.patch.object(gate.ast, "parse", wraps=gate.ast.parse) as parse:
            check(actual(root)[0] == 0, "정상 remote guard")
            check(parse.call_count == 1, "한 파일의 AST는 한 번 파싱")
        # 중첩 함수의 호출을 바깥 wrapper의 호출로 집계하지 않는다.
        check(gate._relay_slots('def relay(fn):\n    def unused():\n        return fn()\n') == {},
              "중첩 함수의 relay 호출 비누수")
        check("wrapper" not in gate._names_reaching_door(
            'def wrapper():\n    def unused():\n        return embed_local()\n'),
              "중첩 함수의 door 호출 비누수")
        source.write_text("value = 1\n", encoding="utf-8")
        check(actual(root)[0] == 0, "정상 입력으로 최종 복구")
    print(f"  입력/복구 계약 {checked - failed}/{checked} 통과")
    return failed


def main() -> int:
    failed = input_contract()
    with tempfile.TemporaryDirectory() as td:
        for name, fname, body, expect in CASES:
            tree = Path(td) / fname.replace(".py", "")
            tree.mkdir()
            (tree / fname).write_text(body, encoding="utf-8")
            got = run(tree)
            ok = got == expect
            failed += not ok
            print(f"  {'✅' if ok else '❌'} {name}: 기대 {expect} / 실제 {got}")

        for label, body, expect in (("설정에 죽은 키", CONFIG_BAD, 1),
                                    ("설정 정상", CONFIG_OK, 0)):
            tree = Path(td) / f"cfg_{expect}"
            tree.mkdir()
            (tree / "pipeline_config.json").write_text(body, encoding="utf-8")
            got = run(tree)
            ok = got == expect
            failed += not ok
            print(f"  {'✅' if ok else '❌'} {label}: 기대 {expect} / 실제 {got}")

        # 이웃 모듈 wrapper를 호출하는 두 파일 구성도 별도로 검사한다.
        tree = Path(td) / "neighbour"
        tree.mkdir()
        (tree / "helper.py").write_text(
            'from common.embedding_registry import embed_local\n'
            'def embed_all(enc, texts):\n'
            '    return embed_local(enc, texts)\n', encoding="utf-8")
        (tree / "loader.py").write_text(
            'from common.embedding_registry import local_encoder_for\n'
            'from helper import embed_all\n'
            'enc = local_encoder_for("x")\n'
            'vecs = embed_all(enc, [c["content"] for c in chunks])\n'
            'qdrant.upsert(collection_name="x", points=pts)\n', encoding="utf-8")
        got = run(tree)
        ok = got == 0
        failed += not ok
        print(f"  {'✅' if ok else '❌'} 이웃 모듈 wrapper를 거쳐 embed_local 호출: 기대 0 / 실제 {got}")

        # 이웃 모듈에서도 embed_local 호출 경로가 없으면 위반이다.
        tree = Path(td) / "neighbour_bad"
        tree.mkdir()
        (tree / "helper.py").write_text(
            'def embed_all(model, texts):\n'
            '    return model.encode(texts)\n', encoding="utf-8")
        (tree / "loader.py").write_text(
            'from common.embedding_registry import load_local_encoder\n'
            'from helper import embed_all\n'
            'model = load_local_encoder(enc)\n'
            'vecs = embed_all(model, [c["content"] for c in chunks])\n'
            'qdrant.upsert(collection_name="x", points=pts)\n', encoding="utf-8")
        got = run(tree)
        ok = got == 1
        failed += not ok
        print(f"  {'✅' if ok else '❌'} 이웃 모듈에도 embed_local 호출이 없으면 위반: 기대 1 / 실제 {got}")

        # 면제는 문구가 아니라 파일 동일성으로 준다. 검사기를 그대로 베껴 놓은
        # 파일은 같은 문구를 갖고 있어도 면제되지 않아야 한다 — 그렇지 않으면
        # 누구든 주석에 그 문구를 적어 넣는 것으로 검사를 빠져나간다.
        tree = Path(td) / "copycat"
        tree.mkdir()
        (tree / "looks_like_the_gate.py").write_text(
            GATE.read_text(encoding="utf-8"), encoding="utf-8")
        got = run(tree)
        ok = got == 1
        failed += not ok
        print(f"  {'✅' if ok else '❌'} 검사기 사본은 면제되지 않음: 기대 1 / 실제 {got}")

    # 제자리의 검사기는 자기 자신을 위반으로 세지 않는다.
    got = run(GATE.parent)
    ok = got == 0
    failed += not ok
    print(f"  {'✅' if ok else '❌'} 제자리 검사기는 자기 위반 아님: 기대 0 / 실제 {got}")

    print("전부 통과" if not failed else f"실패 {failed}건")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
