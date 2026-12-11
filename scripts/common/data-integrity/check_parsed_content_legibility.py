#!/usr/bin/env python3
"""기고문 파싱 산출물의 변환 실패 기록과 본문 문자 비율을 검사한다.

unconvertible_doc.tsv의 문서 중 파서가 읽는 .docx/.docm 형제 파일이 없는 항목을
파싱 산출물과 대조한다. 별도로 vectordb/parsed/tdocs의 청크별 문자 비율을 검사한다.
기준 문자군은 ASCII, Latin 확장, 일반 구두점, 그리스 문자, 수학 기호와 지정된
심볼 폰트 영역이다. 이 비율은 문장 의미나 모든 언어의 가독성을 판정하는 값이 아니다.

당시 측정에서 2,909,075청크의 비율 0.19~0.72 구간이 비어 있어 임계값을 0.20으로
설정했다. 변환 실패와 연결된 문서 12건·청크 94건·VDB 포인트 1건을 확인했다.
원장 20건 중 3건은 변환된 형제 파일이 있었고 해당 청크 비율은 1.000이었다.
이 수치는 당시 측정 기록이며 현재 실행의 집계가 아니다.

한글·한자 중심 본문은 기준 문자군 비율이 낮을 수 있다. 당시 41개 VDB 컬렉션
4,284,333청크 대조에서 정상 이메일 4건의 비율은 0.163~0.166이었고,
oran 수학 알파벳 청크에는 0.744 사례가 있었다. 따라서 이 임계값을 기고문 파싱
디렉터리에 적용하며 이메일·oran 전체로 확대하지 않는다.

CR 파싱 JSON 전체(당시 합계 2.3GB)는 기본 실행에서 읽지 않는다. 당시 원장 CR 14건의
파싱 본문 대조 결과는 0건이었다. --with-vdb를 지정하면 VDB 포인트도 조회한다.

사용:
    python3 check_parsed_content_legibility.py               # 파일시스템 검사
    python3 check_parsed_content_legibility.py --with-vdb    # VDB 조회 포함
    python3 check_parsed_content_legibility.py --root DIR    # 지정한 트리 검사

회귀: test_check_parsed_content_legibility.py
Spec: docs/common/standards/ 데이터 무결성 정책."""
from __future__ import annotations

import argparse
from contextlib import closing
import csv
import json
import stat
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

LEDGER_REL = "logs/common/data-axis-restructure/unconvertible_doc.tsv"
PARSED_REL = "vectordb/parsed/tdocs"

# 파서가 여는 확장자. 이 중 하나가 같은 자리에 있으면 본문은 그쪽에서 나온다.
READABLE_SUFFIXES = {".docx", ".docm"}

# 빈 띠(0.19~0.72) 안에서 고른 컷. 위 docstring 의 분포 근거 참조.
R_FLOOR = 0.20

# 짧은 본문은 비율이 요동치므로 재지 않는다. 분포를 읽을 때 쓴 문턱과 같다.
MIN_CHARS = 200


def readable_fraction(s: str) -> float:
    """본문 문자군에 드는 글자의 비율. 빈 문자열은 판정 대상이 아니므로 1.0."""
    if not s:
        return 1.0
    ok = 0
    for ch in s:
        o = ord(ch)
        if (o < 0x80 or 0xA0 <= o <= 0x24F or 0x2000 <= o <= 0x206F
                or 0x370 <= o <= 0x3FF or 0x2190 <= o <= 0x22FF):
            ok += 1
        elif 0xF000 <= o <= 0xF0FF and 0x20 <= (o - 0xF000) < 0x7F:
            # 심볼 폰트가 인쇄 가능 ASCII 를 F0xx 로 밀어 둔 자리.
            ok += 1
    return ok / len(s)


def _chunk_bodies(raw) -> list[str]:
    chunks = raw.get("chunks") if isinstance(raw, dict) else raw
    if not isinstance(chunks, list):
        raise ValueError("chunks 가 목록이 아님")
    bodies = []
    for chunk in chunks:
        if not isinstance(chunk, dict):
            raise ValueError("청크가 객체가 아님")
        body = chunk.get("content")
        if body is None or body == "":
            body = chunk.get("text")
        if body is None:
            body = ""
        if not isinstance(body, str):
            raise ValueError("청크 본문이 문자열이 아님")
        bodies.append(body)
    return bodies


def parsed_chunk_files(parsed: Path) -> list[Path]:
    """WG/회의/문서 세 단계의 입력을 읽기 오류를 숨기지 않고 수집한다."""
    def descend(directory, depth):
        if depth == 3:
            path = directory / "chunks.json"
            try:
                mode = path.stat().st_mode
            except FileNotFoundError:
                return
            if not stat.S_ISREG(mode):
                raise ValueError(f"파싱 산출이 일반 파일이 아님: {path}")
            yield path
            return
        for path in sorted(directory.iterdir()):
            if stat.S_ISDIR(path.stat().st_mode):
                yield from descend(path, depth + 1)

    return list(descend(parsed, 0))


def ledger_rows(root: Path) -> list[dict]:
    led = root / LEDGER_REL
    try:
        mode = led.stat().st_mode
    except FileNotFoundError:
        return []
    if not stat.S_ISREG(mode):
        raise ValueError("미변환 원장이 일반 파일이 아님")
    with led.open(encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if not reader.fieldnames or "경로" not in reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("미변환 원장에 고유한 경로 헤더가 필요함")
        rows = list(reader)
    if any(None in row or not (row.get("경로") or "").strip() for row in rows):
        raise ValueError("미변환 원장 행의 경로가 비었거나 열 수가 맞지 않음")
    return rows


def check_ledger_binding(root: Path, chunk_files: list[Path] | None = None) -> tuple[list[str], int, int, list[str]]:
    """원장에 적힌 문서가 파싱 산출을 갖고 있지 않은지.

    (위반, 원장 행, 대조 대상, 대조 대상의 문서 번호) 를 돌려준다.
    """
    bad: list[str] = []
    rows = ledger_rows(root)
    if chunk_files is None:
        chunk_files = parsed_chunk_files(root / PARSED_REL)
    by_tdoc: dict[str, list[Path]] = {}
    for path in chunk_files:
        by_tdoc.setdefault(path.parent.name, []).append(path)
    bound: set[str] = set()
    for r in rows:
        rel = (r.get("경로") or "").strip()
        doc = root / rel
        holder = doc.parent
        if not holder.is_dir():
            bad.append(f"원장 입력 폴더 부재: {rel}")
            continue
        if any(f.is_file() and f.suffix.lower() in READABLE_SUFFIXES for f in holder.iterdir()):
            continue                      # 읽히는 형제가 있다 — 본문은 그쪽 것이다
        tdoc = holder.name
        bound.add(tdoc)
        for hit in by_tdoc.get(tdoc, []):
            bad.append(
                f"{tdoc}: 원장에 미변환으로 적혀 있는데 파싱 산출이 있다 — "
                f"{hit.parent.relative_to(root).as_posix()}")
    return bad, len(rows), len(bound), sorted(bound)


def check_legibility(root: Path, chunk_files: list[Path] | None = None) -> tuple[list[str], int, float]:
    """파싱 산출 본문이 코퍼스 문자군으로 되어 있는지. (위반, 잰 문서 수, 최저 청크 r)."""
    bad: list[str] = []
    parsed = root / PARSED_REL
    n = 0
    worst = 1.0
    if not parsed.is_dir():
        return [f"파싱 산출 트리 부재: {parsed}"], 0, worst
    if chunk_files is None:
        chunk_files = parsed_chunk_files(parsed)
    for chunks_file in chunk_files:
        where = chunks_file.parent.relative_to(parsed).as_posix()
        try:
            raw = json.loads(chunks_file.read_text(encoding="utf-8"))
            bodies = _chunk_bodies(raw)
        except (OSError, ValueError) as e:
            bad.append(f"{where}: chunks.json 을 읽지 못함 — {e}")
            continue
        # 문서 단위로 이어 붙여 재면 섞여 든 깨진 구간이 멀쩡한 나머지에 희석된다.
        # 분포를 읽은 자리도 청크였다 — 재는 단위를 그 자리와 같게 둔다.
        measured = False
        for i, body in enumerate(bodies):
            if len(body) < MIN_CHARS:
                continue
            measured = True
            r = readable_fraction(body)
            worst = min(worst, r)
            if r < R_FLOOR:
                bad.append(f"{where}: 청크 {i} 의 본문이 코퍼스 문자군 밖이다 — 적합도 {r:.3f}")
                break        # 한 문서에서 같은 사유를 반복해 세지 않는다
        if measured:
            n += 1
    return bad, n, worst


def check_vdb(bound: list[str]) -> tuple[list[str], str]:
    """대조 대상 문서가 VDB 에 포인트를 갖고 있지 않은지. (위반, 못 잰 사유)."""
    if not bound:
        return [], ""
    try:
        from qdrant_client import QdrantClient
        from qdrant_client.models import FieldCondition, Filter, MatchValue
    except ImportError as e:
        return [], f"qdrant_client 를 불러오지 못했습니다 — {e}"
    try:
        with closing(QdrantClient(url="http://localhost:6333", timeout=120)) as cl:
            cols = [c.name for c in cl.get_collections().collections
                    if "tdoc" in c.name or "_cr_" in c.name]
            if not cols:
                return [], "연결 대상을 조회할 TDoc/CR 컬렉션이 없습니다"
            bad: list[str] = []
            for tdoc in sorted(set(bound)):
                for col in cols:
                    pts, _ = cl.scroll(
                        col,
                        scroll_filter=Filter(must=[FieldCondition(
                            key="tdocNumber", match=MatchValue(value=tdoc))]),
                        limit=10, with_payload=["chunkId"], with_vectors=False)
                    for p in pts:
                        bad.append(f"{tdoc}: 원장에 미변환으로 적혀 있는데 VDB 포인트가 있다 — "
                                   f"{col}/{(p.payload or {}).get('chunkId')}")
        return bad, ""
    except Exception as e:                                    # noqa: BLE001
        return [], f"Qdrant 관측 실패 — {e}"


def main() -> int:
    ap = argparse.ArgumentParser(description="파싱 산출 본문 문자군 검사")
    ap.add_argument("--root", default=str(PROJECT_ROOT), help="리포 루트 (시험용)")
    ap.add_argument("--with-vdb", action="store_true", help="VDB 포인트까지 확인")
    args = ap.parse_args()
    root = Path(args.root)

    try:
        chunk_files = parsed_chunk_files(root / PARSED_REL)
        led_bad, n_rows, n_bound, bound = check_ledger_binding(root, chunk_files)
        leg_bad, n_doc, worst = check_legibility(root, chunk_files)
    except (OSError, ValueError) as exc:
        print(f"🔴 파싱 산출/원장을 읽지 못했습니다: {exc}")
        return 1
    print(f"원장 {n_rows}행 · 연결 대상 {n_bound} · 측정한 파싱 산출물 {n_doc} · 최저 청크 적합도 {worst:.3f}")

    vdb_bad: list[str] = []
    if args.with_vdb:
        vdb_bad, why = check_vdb(bound)
        if why:
            # 못 잰 것을 통과로 적지 않는다.
            print(f"🔴 VDB 불변식을 재지 못했습니다: {why}")
            return 1
        print(f"VDB 조회 {n_bound}문서 — 포인트 {len(vdb_bad)}건")

    bad = led_bad + leg_bad + vdb_bad
    if n_doc == 0:
        bad.append("문자군을 측정한 문서가 없다. 200자 이상 본문을 가진 파싱 산출을 확인한다")
    if not bad:
        print("✅ 열지 못한 바이트가 본문으로 남아 있는 자리 없음")
        return 0
    print(f"🔴 위반 {len(bad)}건")
    for b in bad[:50]:
        print(f"   {b}")
    if len(bad) > 50:
        print(f"   … 그리고 {len(bad) - 50}건 더")
    return 1


if __name__ == "__main__":
    sys.exit(main())
