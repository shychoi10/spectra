#!/usr/bin/env python3
"""p1_1c_extract_capability_rows.py — source-bound capability row production.

Spec: Phase-7 physical row / source edition / local encoder contract.
Ontology: literal joint members retain the complete shared definition.
Cycle: native source ledger → full rows → canonical artifact → guarded readback.
배경: prose-start patterns miss valid physical rows and accept overlap tails.
사용: --wg RAN2 --spec 38.306 [--apply --output NEW_DIRECTORY].
LLM 호출: 없음. Embedding uses the registry-pinned local encoder only.

Production uses the physical source row ledger and scoped updater.
Dry-run validates fresh rows through an ephemeral manifest; --apply publishes
the source ledger before the guarded collection update.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from qdrant_client import QdrantClient

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.chunker import count_tokens
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_p1_to_wg import QDRANT_TIMEOUT, local_encoder_for, sync_collection
from capability_source_rows import native_chunks

def make_chunks(rows: list[dict], src_chunk: dict, spec: str) -> list[dict]:
    """행 → chunk 형식 변환."""
    chunks = []
    for i, row in enumerate(rows, 1):
        feature = row["feature"]
        body = row["body"]
        # 너무 짧은 행 (50자 미만) skip
        if len(body) < 50:
            continue
        chunks.append({
            "chunkId": f"{spec}-cap-{src_chunk['sectionNumber']}-{feature}-001",
            "sectionId": f"{spec}-cap-{src_chunk['sectionNumber']}-{feature}",
            "specNumber": spec,
            "sectionNumber": src_chunk['sectionNumber'],
            "sectionTitle": src_chunk['sectionTitle'],
            "level": src_chunk.get('level', 0),
            "parentSectionId": src_chunk['sectionId'],
            "chunkIndex": 1,
            "totalChunks": 1,
            "text": body,
            "tokenCount": count_tokens(body),
            "capability": {
                "feature": feature,
                "spec": spec,
            },
        })
    return chunks


def merge_overlap_rows(chunks: list[dict]) -> list[dict]:
    """입력 청크의 겹침 구간 때문에 두 번 뽑힌 행을 하나로 합친다.

    주의: 본 TS 청커는 이웃 청크 사이에 겹침 구간을 둔다. 그래서 청크 끝의 행이 다음 청크
    머리에 다시 나오고, 같은 (절, feature) 행이 두 번 뽑혀 chunkId 가 겹친다(38.306 실측 52건,
    전부 서로 다른 입력 청크). 같은 chunkId 의 본문이 같거나 한쪽이 다른 쪽의 앞부분이면
    (겹침 경계에서 잘린 행) 긴 쪽 하나만 남긴다. 본문이 서로 다른 행은 합치지 않고
    순번 접미사(-002 …)를 붙여 둘 다 남긴다 — 하나를 버리면 그 행의 근거가 사라진다.
    """
    out: list[dict] = []
    by_id: dict[str, list[int]] = {}
    for c in chunks:
        slots = by_id.setdefault(c["chunkId"], [])
        for k in slots:
            a, b = out[k]["text"], c["text"]
            if a.startswith(b) or b.startswith(a):
                if len(b) > len(a):
                    out[k] = c
                break
        else:
            slots.append(len(out))
            out.append(c)
    for cid, slots in by_id.items():
        for n, k in enumerate(slots[1:], 2):
            c = dict(out[k])
            c["chunkId"] = f"{cid[:-len('-001')]}-{n:03d}"
            c["chunkIndex"] = n
            out[k] = c
        for k in slots:
            out[k]["totalChunks"] = len(slots)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", default="38.306")
    parser.add_argument("--wg", default="RAN2")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()

    from capability_source_bootstrap import prepare
    manifest = (prepare(PROJECT_ROOT, args.wg, args.spec) if args.apply else
                prepare(PROJECT_ROOT, args.wg, args.spec, publish=False))
    if isinstance(manifest, dict):
        import tempfile
        with tempfile.TemporaryDirectory(prefix='capability-source-preview-') as directory:
            preview = Path(directory) / 'source-rows.json'
            preview.write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
            all_rows = native_chunks(PROJECT_ROOT, args.wg, args.spec, manifest=preview)
    else:
        all_rows = native_chunks(PROJECT_ROOT, args.wg, args.spec)

    print(f"  추출된 capability 행: {len(all_rows)}")

    if all_rows:
        tokens = [c["tokenCount"] for c in all_rows]
        print(f"  token 분포: min={min(tokens)}, max={max(tokens)}, median={sorted(tokens)[len(tokens)//2]}")
        # 샘플
        for c in all_rows[:5]:
            print(f"    {c['chunkId']:50s} tok={c['tokenCount']:>4}, body[:120]={c['text'][:120]}")

    if not args.apply:
        print("  (dry-run, --apply 추가 필요)")
        return

    if not all_rows:
        return

    if not args.output:
        args.output = (axis.tree_path('logs_common', wg=args.wg, root=PROJECT_ROOT) /
            'verification/capability-source-rows' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ'))
    from reconcile_capability_source_rows import reconcile
    info = reconcile(args.output, apply=True)
    print(json.dumps({'status': info['status'], 'points': info['pointsAfter']}))


if __name__ == "__main__":
    main()
