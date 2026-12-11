#!/usr/bin/env python3
"""WG 단위로 P1.2 (chunker hard_max) + P1.1 (ASN.1 IE 추출) 본격 적용.

P1.2: chunks.json 후처리로 거대 chunk 분할 (재파싱 없음, 빠름)
P1.1: docx에서 ASN.1 IE 추출 후 별도 컬렉션 적재 (RAN2/3/4/5만)

사용법:
    python3 apply_p1_to_wg.py --wg RAN2  # 실제 적용 (옵션 없이 실행하면 적용한다)
    python3 apply_p1_to_wg.py --wg RAN2 --dry-run  # 검토만
"""

import argparse
import bisect
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams, PointStruct, PointIdsList

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "scripts" / "common" / "common"))
import axis  # noqa: E402
from lxml import etree  # noqa: E402

sys.path.insert(0, str(axis.PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402

_W_P = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"

PROJECT_ROOT = axis.PROJECT_ROOT

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.chunker import (
    HARD_MAX_DEFAULT,
    split_existing_chunk,
    validate_chunk_size,
    count_tokens,
    renumber_chunk_indices,
)
from common.embedding_registry import (  # noqa: E402
    Encoder,
    embed_local,
    local_encoder_for,
    require_local,
)
from common.gpu_duty import rested  # noqa: E402
import time
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse


# Qdrant 호출 제한 시간은 120초다. 기존 httpx 기본값 5초를 넘긴 업서트로
# 5시간 적재가 중단된 기록을 반영한다. phase-7 적재기와 같은 값을 사용한다.
QDRANT_TIMEOUT = 120


def _with_retry(fn, *a, **kw):
    """이 적재기의 대기 한도와 시간 함수를 공통 재시도에 전달한다."""
    from common.qdrant_retry import call_with_retry
    return call_with_retry(fn, a, kw, max_wait=QDRANT_TIMEOUT, sleep=time.sleep)


# 아래 로컬 임베딩 배치 크기는 기존 측정값을 기준으로 설정했다.
# 실측(표본 512청크): 호출당 128 · GPU 미세배치 4 에서 21.3 chunks/s(peak 2.88 GiB).
# 같은 측정에서 인코더 배치 8/16/32는 메모리 사용량이 늘고 처리 속도가 낮았다.
CALL_BATCH = 128
ENCODE_BATCH = 4



def embed_all(enc: Encoder, texts: list[str]) -> list[list[float]]:
    """주어진 로컬 인코더로 텍스트 전체를 배치별 임베딩한다.

    인코더 입력 한도에 따른 절단은 embed_local이 해당 토크나이저로 처리한다.
    각 CALL_BATCH를 rested로 호출하며, 호출 시간에 비례한 대기도 rested에 위임한다.
    반환한 벡터 수가 입력 텍스트 수와 다르면 RuntimeError로 적재를 중단한다.
    """
    vectors: list[list[float]] = []
    for i in range(0, len(texts), CALL_BATCH):
        batch = texts[i:i + CALL_BATCH]
        batch_vectors = rested(embed_local, enc, batch, batch_size=ENCODE_BATCH)
        if len(batch_vectors) != len(batch):
            raise RuntimeError(
                f"임베딩 입력 {len(batch)}개에 벡터 {len(batch_vectors)}개 반환 — 적재 중단"
            )
        vectors.extend(batch_vectors)
        print(f"    {min(i + CALL_BATCH, len(texts))}/{len(texts)}")
    return vectors


# =============================================================================
# P1.2: chunks.json 후처리 (in-place split)
# =============================================================================

def generate_point_id(chunk_id: str) -> int:
    """chunkId → Qdrant 포인트 ID. 본 컬렉션 적재기(`01_load_qdrant.py`)와 같은 식이다.

    같은 chunkId는 기본 적재기와 같은 포인트 ID를 사용한다.
    순번 정수를 ID로 사용하면 chunkId 기반 적재기가 같은 포인트를 식별하지 못한다.
    """
    return int(hashlib.md5(chunk_id.encode()).hexdigest()[:16], 16)


def _duplicate_chunk_ids(chunks: list[dict]) -> list[str]:
    """목록 안에서 두 번 이상 나타나는 chunkId를 반환한다."""
    seen = Counter(c.get("chunkId") for c in chunks)
    return [k for k, v in seen.items() if v > 1]


def sync_collection(qdrant: QdrantClient, coll_name: str, enc: Encoder, chunks: list[dict], *, prune: bool = False, replace_specs: list[str] | None = None) -> dict:
    """컬렉션을 청크 목록에 맞춘다. 보조 컬렉션 적재기들이 모두 이 함수로 쓴다.

    기존 컬렉션을 유지하며 입력과 다른 본문 또는 새 ID만 임베딩한다.
    컬렉션을 먼저 삭제하면 임베딩 실패 시 기존 포인트도 사용할 수 없으므로 삭제하지 않는다.
    기본은 바뀐·새 청크 업서트 → 글이 같은 청크 payload 갱신이다. 목록 밖 점은 보존한다.
    prune=True는 전체 입력과 복구 사본을 확인한 별도 호출에만 사용한다.
    실패 전에 완료한 upsert와 payload 갱신은 남는다. 재실행 시 기존 본문과 다시 비교한다.

    주의: point id 는 chunkId 에서 유도한다(`generate_point_id`, 본 컬렉션 적재기와 같은 식).
    순번 정수를 ID로 사용하면 chunkId 기반 적재기가 기존 포인트를 식별하지 못한다.
    순번 ID로 적재한 기존 포인트는 chunkId로 계산한 ID와 일치하지 않아 새 입력 외의 ID로 분류될 수 있다.
    중복 chunkId는 같은 포인트를 덮어쓰므로 저장 전에 거부한다.
    """
    # Validate the complete input before reading or creating any collection.
    # Legacy content-only chunks use the same body for tokenization and embedding.
    normalized = []
    for chunk in chunks:
        if not isinstance(chunk, dict) or not isinstance(chunk.get("chunkId"), str) or not chunk["chunkId"].strip():
            raise ValueError(f"{coll_name}: each chunkId must be a nonempty string")
        text = chunk.get("text") or chunk.get("content") or ""
        if not isinstance(text, str):
            raise ValueError(f"{coll_name}: chunk text must be a string")
        normalized.append(dict(chunk, text=text))
    chunks = normalized
    # Input discovery can omit an entire spec. Pruning requires an explicit caller choice;
    # ordinary auxiliary loaders preserve points outside their observed input.
    dup = _duplicate_chunk_ids(chunks)
    if dup:
        raise RuntimeError(f"{coll_name}: chunkId 가 겹친다 {len(dup)}개 — 적재 중단. 예 {dup[:3]}")
    by_id = {generate_point_id(c["chunkId"]): c for c in chunks}
    if len(by_id) != len(chunks):
        raise ValueError(f"{coll_name}: derived point identity collision")

    # Equal dimensions do not establish the same vector space. Registry profiles
    # add a new collection for a new model; this incremental path uses its declaration.
    if enc != require_local(coll_name):
        raise ValueError(f"{coll_name}: encoder differs from the collection declaration")

    selected = set(replace_specs) if replace_specs is not None else None
    if selected is not None and (not selected or not chunks
            or any(c.get("specNumber") not in selected for c in chunks)
            or {c["specNumber"] for c in chunks} != selected):
        raise ValueError(f"{coll_name}: 선택한 모든 규격의 완전한 청크 목록이 필요합니다")
    existing_specs = {}
    existing: dict[int, str | None] = {}
    if qdrant.collection_exists(coll_name):
        dim = qdrant.get_collection(coll_name).config.params.vectors.size
        if dim != enc.dim:
            raise RuntimeError(f"{coll_name}: 컬렉션 차원 {dim} ≠ 인코더 차원 {enc.dim}")
        offset = None
        while True:
            pts, offset = _with_retry(qdrant.scroll, coll_name, limit=2000, offset=offset,
                                      with_payload=["text", "specNumber"], with_vectors=False)
            existing.update({p.id: (p.payload or {}).get("text") for p in pts})
            existing_specs.update({p.id: (p.payload or {}).get("specNumber") for p in pts})
            if offset is None:
                break
    else:
        qdrant.create_collection(coll_name, vectors_config=VectorParams(size=enc.dim, distance=Distance.COSINE))

    if selected is not None:
        if any(not isinstance(owner, str) or not owner.strip() for owner in existing_specs.values()):
            raise ValueError(f"{coll_name}: 기존 포인트의 specNumber가 없어 안전한 선택 교체가 어렵습니다")
        # 입력 ID가 기존 다른 규격의 ID와 겹치면 upsert와 payload 갱신 모두
        # 선택 범위 밖 자료를 덮어쓴다. 본문이 같은 경우도 소유자는 같아야 한다.
        conflicts = [pid for pid, chunk in by_id.items()
                     if pid in existing_specs and existing_specs[pid] != chunk["specNumber"]]
        if conflicts:
            raise ValueError(f"{coll_name}: 입력과 기존 포인트의 specNumber가 다른 ID {len(conflicts)}개 — 선택 교체 중단")

    chunks = [dict(c, tokenCount=count_tokens(c.get("text") or c.get("content", ""))) for c in chunks]
    by_id = {generate_point_id(c["chunkId"]): c for c in chunks}
    unchanged = [pid for pid, c in by_id.items() if pid in existing and existing[pid] == c.get("text")]
    kept = set(unchanged)
    to_embed = [pid for pid in by_id if pid not in kept]
    stale = [pid for pid in existing if pid not in by_id
             and (prune or (selected is not None and existing_specs[pid] in selected))]
    print(f"  {coll_name}: 기존 {len(existing)} · 임베딩 {len(to_embed)} · 글 같음(payload 만) {len(unchanged)} · 삭제 {len(stale)}")

    # 비어 있거나 공백뿐인 본문은 임베딩 입력 문자열 '(empty)'로 대체한다.
    texts = [(by_id[pid].get("text") or "(empty)").strip() or "(empty)" for pid in to_embed]
    vectors = embed_all(enc, texts) if texts else []

    # 배치 upsert (payload 크기 한계 33MB 회피)
    BATCH_UPSERT = 256
    for i in range(0, len(to_embed), BATCH_UPSERT):
        points = [PointStruct(id=pid, vector=v, payload=by_id[pid])
                  for pid, v in zip(to_embed[i:i + BATCH_UPSERT], vectors[i:i + BATCH_UPSERT])]
        _with_retry(qdrant.upsert, coll_name, points=points)
    for pid in unchanged:
        _with_retry(qdrant.overwrite_payload, coll_name, payload=by_id[pid], points=[pid])
    for i in range(0, len(stale), BATCH_UPSERT):
        _with_retry(qdrant.delete, coll_name, points_selector=PointIdsList(points=stale[i:i + BATCH_UPSERT]))

    final = qdrant.count(coll_name, exact=True).count
    expected = len((set(existing) | set(by_id)) - set(stale))
    if final != expected:
        raise RuntimeError(f"{coll_name}: 적재 후 점 {final} ≠ 예상 점 {expected}")
    return {"collection": coll_name, "points": final, "embedded": len(to_embed),
            "payloadOnly": len(unchanged), "deleted": len(stale)}


def apply_p12_to_spec(wg: str, spec: str, dry_run: bool, *, preserve_base: bool = False) -> dict:
    """단일 spec의 chunks.json에서 거대 chunk를 split.

    Returns: {"originalChunks", "newChunks", "splitCount", "modifiedChunkIds"}
    """
    src = axis.tree_path("vectordb_parsed", doc_type="ts", wg=wg) / spec / "chunks.json"
    if not src.exists():
        return {"error": f"파일 없음: {src}"}

    source_bytes = src.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    d = json.loads(source_bytes)
    # chunks.json 형태가 list 또는 {chunks: [...]} 둘 다 가능
    if isinstance(d, list):
        chunks = d
        is_list_form = True
    else:
        chunks = d.get("chunks", [])
        is_list_form = False

    new_chunks = []
    split_ids = []
    for c in chunks:
        result = split_existing_chunk(c, hard_max=HARD_MAX_DEFAULT)
        if len(result) > 1:
            split_ids.append(c["chunkId"])
        new_chunks.extend(result)

    # 분할 조각의 chunkIndex가 같은 절의 다른 청크와 중복될 수 있어 절별로 다시 매긴다.
    # chunkIndex는 절 안의 순번이며, 포인트 ID는 이 순번과 별도로 chunkId에서 계산한다.
    # (규격, 절, chunkIndex)를 사용하는 사용 코드를 위해 절별 순번을 유지한다.
    if split_ids:
        by_section: dict = {}
        for c in new_chunks:
            by_section.setdefault(c.get("sectionId"), []).append(c)
        for group in by_section.values():
            renumber_chunk_indices(group)

    # 저장 전에 chunkId 중복을 검사한다. 중복 ID는 같은 Qdrant 포인트를 덮어쓴다.
    # preserve_base가 False이면 원본 경로에 저장하므로 중복 입력은 쓰기 전에 거부한다.
    dup = _duplicate_chunk_ids(new_chunks)
    if dup:
        raise RuntimeError(
            f"{wg}/{spec}: chunkId 가 겹친다 {len(dup)}개 — 제자리 덮어쓰기 중단. 예 {dup[:3]}"
        )

    val = validate_chunk_size(new_chunks, hard_max=HARD_MAX_DEFAULT)

    info = {
        "spec": spec,
        "originalChunks": len(chunks),
        "newChunks": len(new_chunks),
        "splitCount": len(split_ids),
        "afterValidation": val["pass"],
        "afterMaxToken": val["maxToken"],
    }

    if not dry_run and (preserve_base or len(split_ids) > 0):
        if not val["pass"]:
            raise RuntimeError(
                f"{wg}/{spec}: 청크 크기 검증 실패 — 제자리 덮어쓰기 중단 "
                f"(maxToken={val['maxToken']}, hard_max={HARD_MAX_DEFAULT})"
            )
        target = src.with_name("chunks_p12.json") if preserve_base else src
        if not preserve_base:
            backup = src.with_suffix(".json.bak")
            if not backup.exists():
                backup.write_bytes(source_bytes)
        # 적용 (원래 형태 유지)
        if is_list_form:
            output = new_chunks
        else:
            d["chunks"] = new_chunks
            d.setdefault("stats", {})
            d["stats"]["p12_originalChunks"] = len(chunks)
            d["stats"]["p12_resultChunks"] = len(new_chunks)
            d["stats"]["p12_splitCount"] = len(split_ids)
            output = d
        if hashlib.sha256(src.read_bytes()).hexdigest() != source_hash:
            raise RuntimeError(f"{wg}/{spec}: P1.2 생성 중 원본 청크가 변경됨")
        _write_json_atomic(target, output)
        if preserve_base:
            _write_json_atomic(src.with_name("chunks_p12.provenance.json"), {
                "source": src.name, "source_sha256": source_hash,
                "output": target.name, "output_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
                "hard_max": HARD_MAX_DEFAULT, **info,
            })
        info["wrote"] = str(target)

    return info


def _write_json_atomic(path: Path, value) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def apply_p12_to_wg(wg: str, dry_run: bool, *, preserve_base: bool = False, targets: list[str] | None = None) -> dict:
    """WG 내 모든 spec에 P1.2 적용."""
    base = axis.tree_path("vectordb_parsed", doc_type="ts", wg=wg)
    if not base.exists():
        return {"error": f"디렉토리 없음: {base}"}

    specs = (sorted(d.name for d in base.iterdir() if d.is_dir())
             if targets is None else list(dict.fromkeys(targets)))
    print(f"  WG {wg}: {len(specs)} specs")

    total_split = 0
    info_list = []
    for spec in specs:
        info = apply_p12_to_spec(wg, spec, dry_run, preserve_base=preserve_base)
        if "error" in info:
            raise RuntimeError(info["error"])
        info_list.append(info)
        if info["splitCount"] > 0:
            print(f"    {spec}: {info['originalChunks']} → {info['newChunks']} (+{info['newChunks']-info['originalChunks']}), splits={info['splitCount']}, maxTok after={info['afterMaxToken']}")
            total_split += info["splitCount"]

    print(f"  총 split: {total_split} chunks")
    return {"wg": wg, "totalSplit": total_split, "specs": info_list}


# =============================================================================
# P1.1: ASN.1 IE 추출 (RAN2/3/4/5)
# =============================================================================

def extract_docx_text(docx_path: Path) -> str:
    """docx 의 문단 글을 문서 순서대로 한 줄씩(표 칸 · 글상자 문단 포함).

    문단 글은 공용 `docx_text.final_text` 로 읽는다. 태그를 공백으로 바꾸는 방식은 run 이
    갈라진 식별자(`TimeSinceCHO-` + `Reconfig-r17`)를 둘로 끊어 이름 앞부분을 잃고, 지운 글
    (`w:delText`)을 본문에 넣고, `&lt;` 같은 개체를 풀지 않았다.
    """
    return extract_docx_text_with_headings(docx_path)[0]


_W_PSTYLE = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pStyle"
_W_VAL = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val"
# 머리말 글의 절 번호. 본문 절은 `6.3.2` · `6.3.1a`, 부록 절은 `A.3.3`, 부록 머리는 `Annex A`.
_HEADING_NUMBER_RE = re.compile(r"^(?:Annex\s+([A-Z])\b|((?:\d+|[A-Z])(?:\.\d+[a-z]?)*[a-z]?)(?:\s|$))")


def extract_docx_text_with_headings(docx_path: Path, *, source_bytes: bytes | None = None) -> tuple[str, list[tuple[int, str]]]:
    """`extract_docx_text` 의 글과, 그 글 안에서 번호 붙은 머리말이 시작하는 자리 (offset, 절 번호).

    ASN.1 정의는 TS 절 컬렉션에서 빠지고 이 추출기로만 나가므로, 정의가 어느 절에 놓였는지는
    여기서 적지 않으면 어디에도 남지 않는다. 38.331 은 IE 마다 번호 없는 머리말(`– IE이름`)을 두고
    그 위 번호 붙은 머리말(§6.3.2 등)이 절이다. 그래서 번호가 없는 머리말은 건너뛰고, 정의 앞의
    마지막 번호 붙은 머리말을 그 정의의 절로 본다.
    """
    with zipfile.ZipFile(docx_path if source_bytes is None else io.BytesIO(source_bytes)) as z:
        root = etree.fromstring(z.read("word/document.xml"), etree.XMLParser(huge_tree=True))
    lines: list[str] = []
    headings: list[tuple[int, str]] = []
    pos = 0
    for p in root.iter(_W_P):
        raw = docx_text.final_text(p)
        style = p.find(f"./{{*}}pPr/{_W_PSTYLE}")
        if style is not None and style.get(_W_VAL, "").lower().startswith("heading"):
            m = _HEADING_NUMBER_RE.match(raw.strip())
            if m:
                headings.append((pos, m.group(1) or m.group(2)))
        # 각 문단의 연속된 공백·탭만 한 공백으로 바꾸며 줄바꿈은 유지한다.
        line = re.sub(r"[ \t]+", " ", raw)
        lines.append(line)
        pos += len(line) + 1
    return "\n".join(lines), headings


def extract_asn1_from_docx(docx_paths: list[Path], spec: str, *, source_snapshots: dict[Path, bytes] | None = None,
                           collection_name: str = 'ran2_ts_asn1_chunks') -> list[dict]:
    """docx 본문 파트들에서 ASN.1 IE SEQUENCE/CHOICE/ENUMERATED 정의 추출.

    분할된 spec 은 파트를 파일명 순으로 이어 한 문서로 읽는다. 같은 IE 이름은 처음 것만 쓴다.
    청크마다 정의가 놓인 TS 절 번호를 `tsSectionNumber` 로 적는다(번호 붙은 머리말 앞이면 None).
    """
    from common.embedding_registry import load_local_tokenizer, require_local
    encoder = require_local(collection_name)
    direct_limit = encoder.max_tokens
    tokenizer = load_local_tokenizer(encoder)
    actual_count = lambda text: len(tokenizer(text, add_special_tokens=True, truncation=False)['input_ids'])
    texts: list[str] = []
    heading_at: list[int] = []
    heading_num: list[str] = []
    source_parts = []
    snapshots = ({p: p.read_bytes() for p in docx_paths}
                 if source_snapshots is None else source_snapshots)
    base = 0
    for p in docx_paths:
        part_text, part_heads = extract_docx_text_with_headings(p, source_bytes=snapshots[p])
        for off, num in part_heads:
            heading_at.append(base + off)
            heading_num.append(num)
        texts.append(part_text)
        source_parts.append((p, base, part_text))
        base += len(part_text) + 1
    text = "\n".join(texts)

    def section_of(offset: int) -> str | None:
        i = bisect.bisect_right(heading_at, offset) - 1
        return heading_num[i] if i >= 0 else None

    # SIZE 제약은 `(SIZE (1..maxN))` 처럼 괄호가 한 겹 더 들어가므로 안쪽 괄호 한 겹을 허용한다.
    pattern = re.compile(
        r"([A-Z][A-Za-z0-9\-]*(?:-r\d+)?)\s*::=\s*"
        r"(SEQUENCE\s*(?:\(SIZE(?:[^()]|\([^()]*\))*\))?\s*(OF[^{}\n]*|\{)|CHOICE\s*\{|ENUMERATED\s*\{|INTEGER\s*[\(\{]|BIT STRING\s*[\(\{]?|OCTET STRING\s*[\(\{]?|BOOLEAN|NULL)"
    )

    # 다음 정의의 머리(줄 첫머리의 `Name ::=`)는 앞 정의의 구조적 끝이다. 괄호가 닫히지 않은 채
    # 여기에 닿으면 경계를 찾지 못한 것이므로 해당 오프셋에서 중단하고 그렇다고 적는다. 기본 메시지 내용을
    # 표로 적는 spec(38.508-1)은 표 칸 사이로 중괄호가 빠져 짝이 맞지 않는 정의가 있다.
    # 같은 spec 의 표는 목록 원소의 정의를 부모 중괄호 안에 `X ::= SEQUENCE {` 로 적기도 한다. 머리가
    # 스스로 연 중괄호를 닫고, 그 뒤 부모도 다음 머리 전에 닫히면 안긴 정의로 보고 건너뛴다. 부모가
    # 닫히지 않으면 처음 닿은 머리에서 멈춘다. 안긴 정의를 거듭 건너뛰게 두면 닫히지 않은 부모가 뒤따르는
    # 정상인 후속 정의까지 현재 정의에 포함한다.
    head = re.compile(r"\n[ \t]*[A-Z][A-Za-z0-9\-]*(?:-r\d+)?\s*::=")
    inner_open = re.compile(r"\s*(?:SEQUENCE|CHOICE|ENUMERATED)[^{}\n]*\{")
    unresolved_mark = "\n-- [boundary unresolved: braces not closed before next definition]"

    def count_braces(pos: int, depth: int) -> tuple[int, int, int]:
        """pos 부터 다음 머리 전까지 중괄호를 센다. (멈춘 자리, 남은 depth, 다음 머리 자리)."""
        nxt = head.search(text, pos)
        limit = nxt.start() if nxt else len(text)
        while pos < limit and depth > 0:
            if text[pos] == "{":
                depth += 1
            elif text[pos] == "}":
                depth -= 1
            pos += 1
        return pos, depth, limit

    def close_braces(pos: int) -> tuple[int, int]:
        """여는 중괄호 바로 뒤 pos 부터 정의의 끝과 남은 depth 를 돌려준다."""
        pos, depth, limit = count_braces(pos, 1)
        if depth == 0 or limit == len(text):
            return pos, depth
        inner = inner_open.match(text, head.match(text, limit).end())
        if inner is None:
            return pos, depth
        inner_end, inner_depth, _ = count_braces(inner.end(), 1)
        if inner_depth:
            return pos, depth
        after, after_depth, _ = count_braces(inner_end, depth)
        if after_depth:
            return pos, depth
        return after, 0

    seen = set()
    chunks = []
    actual_sizes = []
    for m in pattern.finditer(text):
        ie_name = m.group(1)
        ie_kind = m.group(2).split()[0]
        if ie_name in seen:
            continue
        seen.add(ie_name)

        start = m.start()
        if "{" in m.group(2):
            pos, depth = close_braces(m.end())
            body = text[start:pos].strip()
        else:
            nxt = head.search(text, m.end())
            limit = nxt.start() if nxt else len(text)
            # 괄호 없는 정의(INTEGER (..) · BOOLEAN · SEQUENCE (SIZE ..) OF X …)는 괄호가 모두 닫힌 뒤
            # 첫 줄바꿈에서 끝난다. 키워드 뒤 공백은 줄바꿈을 넘어 다음 정의까지 잡혀 있을 수 있어
            # 키워드 끝에서부터 센다. `OF SEQUENCE {` 처럼 뒤에 이어지는 중괄호도 닫힐 때까지 본문이다.
            kind_text = m.group(2).rstrip()
            pos = m.start(2) + len(kind_text)
            depth = sum(kind_text.count(c) for c in "({") - sum(kind_text.count(c) for c in ")}")
            while pos < limit:
                ch = text[pos]
                if ch in "({":
                    depth += 1
                elif ch in ")}":
                    depth -= 1
                elif ch == "\n" and depth <= 0:
                    break
                pos += 1
            body = text[start:pos].strip()
        if depth > 0:
            body += unresolved_mark

        chunks.append({
            "chunkId": f"{spec}-asn1-{ie_name}-001",
            "sectionId": f"{spec}-asn1-{ie_name}",
            "specNumber": spec,
            "sectionNumber": "asn1",
            "sectionTitle": f"{ie_name} IE",
            "level": 0,
            "parentSectionId": f"{spec}-asn1",
            "tsSectionNumber": section_of(start),
            "chunkIndex": 1,
            "totalChunks": 1,
            "text": body,
            "tokenCount": count_tokens(body),
            "asn1": {"ieName": ie_name, "ieKind": ie_kind},
        })
        actual_sizes.append(actual_count(body))
        if chunks[-1]['tokenCount'] > direct_limit - 2 or actual_sizes[-1] > direct_limit:
            for path, source_base, part_text in source_parts:
                local = start - source_base
                if 0 <= local < len(part_text) and part_text[local:local + len(body)] == body:
                    chunks[-1]['sourceDefinition'] = {
                        'path': str(path.relative_to(PROJECT_ROOT)) if path.is_relative_to(PROJECT_ROOT) else str(path),
                        'sha256': hashlib.sha256(snapshots[path]).hexdigest(),
                        'projection': 'word/document.xml final_text paragraphs joined by newline; horizontal whitespace collapsed',
                        'sourceStart': local, 'sourceEnd': local + len(body),
                        'paragraphStart': part_text[:local].count('\n'),
                        'paragraphEnd': part_text[:local + len(body)].count('\n') + 1,
                    }
                    break
            if 'sourceDefinition' not in chunks[-1]:
                raise ValueError('oversized ASN.1 definition is not exact within one primary source part')
    if any(size > direct_limit for size in actual_sizes):
        from common.asn1_fragments import fragment_definition
        fragments = []
        for chunk, size in zip(chunks, actual_sizes):
            parts = (fragment_definition(chunk, actual_count, min(HARD_MAX_DEFAULT, direct_limit))
                     if size > direct_limit else [chunk])
            for row in parts:
                if row is not chunk:
                    row['tokenCount'] = count_tokens(row['text'])
                fragments.append(row)
        if _duplicate_chunk_ids(fragments):
            raise ValueError('ASN.1 fragment identities collide with source definitions')
        return fragments
    return chunks


def apply_p11_to_wg(wg: str, dry_run: bool) -> dict:
    """WG 내 ASN.1 spec(38.331 등)에서 IE 추출 + 별도 컬렉션 적재.

    매핑에는 **그 WG 가 소유한 spec 만** 적는다. 남의 WG spec 을 적으면 추출기는
    그 WG의 derived 디렉토리에 원문이 없어 0건을 반환할 수 있으며, 이 결과는
    ASN.1 정의가 없는 경우의 0건과 구분하기 어렵다.

    기존 조사에서는 RAN4의 파싱된 27 spec·16,248 청크에 ASN.1 대입 기호가 없어
    RAN4 대상 목록을 비워 두었다.
    """
    asn1_specs = {
        "RAN2": ["38.331", "38.355"],
        # 38.463 은 지금 코퍼스에서 0 을 낸다. Rel-17 이후 판은 E1AP 본문을 TS 37.483 으로 옮기고
        # 「See TS 37.483」 한 줄만 남겼고, 37.48x 는 코퍼스에 없다.
        "RAN3": ["38.413", "38.423", "38.473", "38.463"],
        # RAN4: 기존 조사에서 ASN.1 대입 기호가 없었음. 위 docstring 참조.
        "RAN5": ["38.508-1"],
    }.get(wg, [])

    if not asn1_specs:
        print(f"  WG {wg}: ASN.1 spec 대상 없음 (skip)")
        return {"wg": wg, "asn1Chunks": 0}

    all_chunks = []
    for spec in asn1_specs:
        spec_dir = axis.tree_path("corpus", wg=wg, doc_type="TS", slot="derived") / spec
        if not spec_dir.exists():
            raise RuntimeError(f"{wg}/{spec}: expected ASN.1 input directory missing")
        # 추출 슬롯의 spec 디렉토리에는 한 버전만 있다. 공식 ZIP 이 여러 파트로 나뉜 spec
        # (38.508-1 등)은 ASN.1 이 특정 파트에만 있으므로 cover 를 뺀 파트 전부를 읽는다.
        docx_parts = sorted(f for f in spec_dir.glob("*.docx")
                            if not f.name.startswith("~") and "cover" not in f.name.lower())
        if not docx_parts:
            raise RuntimeError(f"{wg}/{spec}: expected ASN.1 docx input missing")

        ies = extract_asn1_from_docx(docx_parts, spec,
                                   collection_name=axis.qdrant_collection(wg, "ts_asn1_chunks"))
        print(f"    {spec}: {len(ies)} IEs 추출 (docx={', '.join(d.name for d in docx_parts)})")
        all_chunks.extend(ies)

    if not all_chunks:
        return {"wg": wg, "asn1Chunks": 0}

    if dry_run:
        return {"wg": wg, "asn1Chunks": len(all_chunks), "dryRun": True}

    # 별도 컬렉션 적재
    coll_name = axis.qdrant_collection(wg, "ts_asn1_chunks")
    import os
    qdrant = QdrantClient(url=os.environ.get("QDRANT_URL", "http://localhost:6333"), timeout=QDRANT_TIMEOUT)
    try:
        info = sync_collection(qdrant, coll_name, local_encoder_for(coll_name), all_chunks)
    finally:
        qdrant.close()
    print(f"  ✅ 컬렉션 {coll_name}: {info['points']} IE chunks")

    return {"wg": wg, "asn1Chunks": len(all_chunks), **info}


# =============================================================================
# Main 컬렉션 재인덱싱 (P1.2 적용 후)
# =============================================================================

def reindex_main_collection(wg: str, dry_run: bool, *, preserve_base: bool = False, targets: list[str] | None = None) -> dict:
    """WG 내 모든 spec의 chunks.json (P1.2 적용본)을 P1.2 별도 컬렉션에 적재.

    🔴 재발 방지 (RAN5 회귀 사례):
    - 이전 버그: `{wg}_ts_sections` main 컬렉션을 직접 delete + create로 덮어씀.
      RAN5에서 9,921 baseline → 26,814 P1.2 결과로 main 컬렉션이 망가짐.
      chunkId 중복 17,162건, payload schema 혼재 (OLD content vs NEW text).
    - 수정: P1.2 결과는 항상 `{wg}_ts_sections_p12` 별도 컬렉션에 적재.
      main 컬렉션은 절대 건들지 않음. P1.2 효과 검증은 별도 컬렉션 검색으로.
    """
    coll_name = axis.qdrant_collection(wg, "ts_sections_p12")
    base = axis.tree_path("vectordb_parsed", doc_type="ts", wg=wg)

    all_chunks = []
    selected = None if targets is None else set(targets)
    observed = set()
    for spec_dir in sorted(base.iterdir()):
        if not spec_dir.is_dir() or (selected is not None and spec_dir.name not in selected):
            continue
        original = spec_dir / "chunks.json"
        if not original.exists():
            continue
        chunks_json = spec_dir / ("chunks_p12.json" if preserve_base else "chunks.json")
        if preserve_base:
            provenance = spec_dir / "chunks_p12.provenance.json"
            if not chunks_json.is_file() or not provenance.is_file():
                raise RuntimeError(f"{wg}/{spec_dir.name}: P1.2 파생 청크 또는 원본·출력 SHA·규칙 검증 기록 누락")
            identity = json.loads(provenance.read_text())
            if (identity.get("source_sha256") != hashlib.sha256(original.read_bytes()).hexdigest()
                    or identity.get("output_sha256") != hashlib.sha256(chunks_json.read_bytes()).hexdigest()
                    or identity.get("hard_max") != HARD_MAX_DEFAULT):
                raise RuntimeError(f"{wg}/{spec_dir.name}: P1.2 원본·파생 청크 SHA 또는 hard_max가 검증 기록과 다름")
        with open(chunks_json) as f:
            d = json.load(f)
        # list 또는 {chunks: [...]}
        spec_chunks = d if isinstance(d, list) else d.get("chunks", [])
        if preserve_base:
            from common.chunk_projection import require_chunk_projection
            spec_chunks = require_chunk_projection(spec_chunks, owner_key="specNumber", owner=spec_dir.name,
                                                   point_id=generate_point_id, text_keys=("text", "content"))
            release = d.get("release") if isinstance(d, dict) else None
            if not isinstance(release, str) or not re.fullmatch(r"Rel-\d+", release):
                raise ValueError(f"{wg}/{spec_dir.name}: P1.2 입력의 release가 없습니다")
            spec_chunks = [dict(c, isLatest=True, specReleases=[release]) for c in spec_chunks]
        all_chunks.extend(spec_chunks)
        observed.add(spec_dir.name)

    if selected is not None and observed != selected:
        raise ValueError(f"{wg}: 선택한 P1.2 입력 누락: {sorted(selected - observed)}")
    print(f"  WG {wg}: 총 {len(all_chunks)} chunks (전체 spec 합)")

    # dry-run 에서도 겹침을 드러낸다(적재는 sync_collection 이 다시 막는다).
    dup = _duplicate_chunk_ids(all_chunks)
    if dup:
        raise RuntimeError(
            f"{wg}: 트리의 chunkId 가 겹친다 {len(dup)}개 — chunkId에서 계산한 포인트 ID가 중복되어 기존 본문을 덮어쓸 수 있다. 예 {dup[:3]}"
        )

    if dry_run:
        return {"wg": wg, "totalChunks": len(all_chunks), "dryRun": True}

    # 기존 컬렉션을 유지하며 변경·신규 본문을 임베딩하고 같은 본문은 payload만 갱신한다.
    import os
    qdrant = QdrantClient(url=os.environ.get("QDRANT_URL", "http://localhost:6333"), timeout=QDRANT_TIMEOUT)
    try:
        info = sync_collection(qdrant, coll_name, local_encoder_for(coll_name), all_chunks,
                               replace_specs=sorted(observed) if preserve_base else None)
    finally:
        qdrant.close()
    print(f"  ✅ 컬렉션 {coll_name}: {info['points']} chunks")

    return {"wg": wg, "totalChunks": len(all_chunks), **info}


# =============================================================================
# Main
# =============================================================================

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wg", required=True, choices=["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-p12", action="store_true", help="P1.2 (chunks split) 건너뛰기")
    parser.add_argument("--skip-p11", action="store_true", help="P1.1 (ASN.1 추출) 건너뛰기")
    parser.add_argument("--skip-reindex", action="store_true", help="P1.2 별도 컬렉션 재인덱싱 건너뛰기")
    parser.add_argument("--preserve-base", action="store_true",
                        help="chunks.json을 보존하고 chunks_p12.json 파생본만 생성·적재(신규 설치)")
    parser.add_argument("--spec", action="append", help="선택한 TS만 P1.2 파생본을 갱신합니다(반복 가능)")
    args = parser.parse_args()
    if args.spec and (not args.skip_p11 or args.skip_p12 or not args.preserve_base):
        parser.error("--spec은 --preserve-base --skip-p11과 함께 P1.2 갱신에 사용합니다")
    if args.spec and any(not re.fullmatch(r"\d{2}\.\d+(?:-\d+)?", spec) for spec in args.spec):
        parser.error("--spec에는 TS 규격 번호를 입력합니다")

    print(f"\n{'='*70}")
    print(f"  WG: {args.wg} {'(DRY-RUN)' if args.dry_run else '(APPLY)'}")
    print(f"{'='*70}")

    if not args.skip_p12:
        print("\n[1/3] P1.2: chunks.json split (hard_max 적용)")
        apply_p12_to_wg(args.wg, args.dry_run, preserve_base=args.preserve_base, targets=args.spec)

    if not args.skip_reindex and not args.dry_run:
        print("\n[2/3] P1.2 별도 컬렉션 재인덱싱")
        reindex_main_collection(args.wg, args.dry_run, preserve_base=args.preserve_base, targets=args.spec)
    elif args.dry_run:
        print("\n[2/3] (DRY-RUN: 재인덱싱 skip)")

    if not args.skip_p11:
        print("\n[3/3] P1.1: ASN.1 IE 추출 + 별도 컬렉션")
        apply_p11_to_wg(args.wg, args.dry_run)

    print(f"\n  ✅ {args.wg} 완료")


if __name__ == "__main__":
    main()
