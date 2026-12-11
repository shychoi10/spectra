#!/usr/bin/env python3
"""청크 트리를 **인코더 자체 토크나이저**로 전수 계측한다.

같은 디렉터리의 `check_embedding_token_budget.py` 는 코드의 측정 단위와 한도가
일치하는지 검사한다. 이 스크립트는 코퍼스가 실제로 그 한도에 드는지 측정한다.
같은 주제를 다루는 검사와 측정 도구이므로 함께 관리한다.

계측 코드도 결과와 함께 보존해 이후 같은 조건으로 다시 측정할 수 있게 한다.

토큰 수는 벡터 생성에 사용할 인코더의 토크나이저로 측정해야 한다. tiktoken 등 다른
토크나이저로 구한 값은 해당 인코더의 한도와 직접 비교할 수 없다.

사용:
    python3 measure_encoder_token_budget.py --chunks vectordb/parsed/tdocs/RAN5
    python3 measure_encoder_token_budget.py --chunks <트리> --encoder bge-m3 --out m.json
"""
from __future__ import annotations

import argparse
import statistics
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common.chunker import (  # noqa: E402
    ChunkShapeError,
    chunk_body,
    read_chunk_file,
)
from common.embedding_registry import ENCODERS, load_local_tokenizer  # noqa: E402
from common.atomic_io import write_json_atomic

CAPS = (512, 1024, 2048, 4096, 8192)
READ_BATCH = 256


def iter_chunks(root: Path):
    """(식별자, 본문) 을 순서대로 반환한다. 본문이 빈 청크는 벡터화하지 않으므로 제외한다.

    파일 구조와 본문 필드 규칙은 청크 라이브러리의 공통 선언을 따른다.
    지원하지 않는 구조는 해당 라이브러리에서 거부한다.
    """
    for f in sorted(root.rglob("chunks.json")):
        _, chunks = read_chunk_file(f)
        for c in chunks:
            body = chunk_body(c, str(f))
            if body:
                cid = c.get("chunkId") or f"{f.parent.name}#{c.get('chunkIndex')}"
                yield cid, body


def measure(root: Path, tok, limit: int) -> tuple[list[int], list[tuple[str, int]]]:
    lens: list[int] = []
    over: list[tuple[str, int]] = []
    ids: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if not buf:
            return
        encoded = tok(buf, add_special_tokens=True)["input_ids"]
        if len(encoded) != len(buf):
            raise ValueError(f"토크나이저 응답 개수 불일치: {len(buf)}개 입력, {len(encoded)}개 응답")
        for i, enc in enumerate(encoded):
            n = len(enc)
            lens.append(n)
            if n > limit:
                over.append((ids[i], n))
        ids.clear()
        buf.clear()

    for cid, body in iter_chunks(root):
        ids.append(cid)
        buf.append(body)
        if len(buf) >= READ_BATCH:
            flush()
    flush()
    return lens, over


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True, help="chunks.json 파일을 탐색할 루트 디렉터리")
    ap.add_argument("--encoder", default="bge-m3", help=f"선언 키 (택 1: {', '.join(ENCODERS)})")
    ap.add_argument("--out", help="계측 결과 JSON 출력 경로")
    args = ap.parse_args()

    if args.encoder not in ENCODERS:
        print(f"ERROR: 모르는 인코더 {args.encoder!r}", file=sys.stderr)
        return 2
    enc = ENCODERS[args.encoder]
    root = Path(args.chunks)
    if not root.is_dir():
        print(f"ERROR: 트리가 없다 {root}", file=sys.stderr)
        return 2

    tok = load_local_tokenizer(enc)
    try:
        lens, over = measure(root, tok, enc.max_tokens)
    except ChunkShapeError as e:
        sys.exit(f"ERROR: {e}")
    if not lens:
        print(f"ERROR: {root} 아래에 본문 있는 청크가 없다", file=sys.stderr)
        return 2

    lens.sort()
    total = sum(lens)
    print(f"트리 {root} · 인코더 {enc.key}({enc.model}) · 한도 {enc.max_tokens:,}")
    print(f"본문 있는 청크 {len(lens):,}")
    print(f"  평균 {total / len(lens):,.0f} · 중앙값 {statistics.median(lens):,.0f} "
          f"· p95 {lens[int(len(lens) * 0.95)]:,} · 최대 {max(lens):,}")
    # 비율만 찍으면 반올림이 건수를 가린다 — 129,394 중 2건은 0.00% 로 보인다.
    print("cap 별 절단(초과 청크 수 · 청크 비율 · 손실 토큰 비율):")
    caps = {}
    for cap in CAPS:
        cut = [n for n in lens if n > cap]
        lost = sum(n - cap for n in cut)
        caps[cap] = {"chunks": len(cut), "chunks_pct": 100 * len(cut) / len(lens),
                     "lost_tokens": lost, "tokens_pct": 100 * lost / total}
        print(f"  {cap:>5} | {len(cut):>7,}건 | {caps[cap]['chunks_pct']:6.2f}% | {caps[cap]['tokens_pct']:6.2f}%")
    print(f"한도 {enc.max_tokens:,} 초과 {len(over)}건")
    for cid, n in sorted(over, key=lambda x: -x[1]):
        print(f"  {n:>7,} 토큰  {cid}")

    if args.out:
        output = Path(args.out)
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(output, {
            "tree": str(root), "encoder": enc.key, "model": enc.model, "revision": enc.revision,
            "max_tokens": enc.max_tokens, "chunks": len(lens), "total_tokens": total,
            "mean": total / len(lens), "median": statistics.median(lens),
            "p95": lens[int(len(lens) * 0.95)], "max": max(lens),
            "caps": {str(k): v for k, v in caps.items()},
            "over_limit": [{"chunk": c, "tokens": n} for c, n in sorted(over, key=lambda x: -x[1])],
        })
        print(f"→ {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
