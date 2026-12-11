#!/usr/bin/env python3
"""파싱 산출물에서 적재 포인트의 식별자 중복과 누락을 검사합니다.

TDoc 적재기는 tdocNumber와 chunkIndex에서, CR·TR·TS 적재기는 chunkId에서
포인트 ID를 생성합니다. 같은 ID에 서로 다른 본문이 있으면 뒤에 적재한 본문이
기존 본문을 덮어쓰므로 포인트 개수만으로는 이 손실을 확인할 수 없습니다.

같은 본문의 중복, 다른 본문의 중복, 식별자 누락을 구분해 집계합니다.
다른 본문의 중복·식별자 누락·입력 읽기 오류·선언된 소유 회의의 자료 부재는
종료 코드 1로 처리합니다. 적재 대상 청크가 0개이면 판정할 수 없어 실패합니다.
회의 간 번호 재사용은 적재기와 같은 tdoc_ownership 선언으로 처리합니다.

첫 순회에서는 이름별 개수만, 두 번째 순회에서는 중복 이름의 본문 해시만
보관합니다. 전체 JSON을 읽으므로 대용량 파싱 트리에서는 오래 걸릴 수 있으며,
통합 검사에는 --with-parity를 지정할 때 포함됩니다. 파일별 gc.collect()는
사용하지 않습니다. JSON 객체는 파일 처리 후 참조를 해제하며, 파일별 전체 객체
탐색으로 인한 추가 비용을 피합니다.

사용:
    python3 check_chunk_name_uniqueness.py
    python3 check_chunk_name_uniqueness.py --kind cr --wg RAN4
    python3 check_chunk_name_uniqueness.py --json OUT.json"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
PARSED = PROJECT_ROOT / "vectordb" / "parsed"

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from tdoc_ownership import DECLARED_OWNER, drop_misplaced  # noqa: E402
from atomic_io import write_json_atomic  # noqa: E402

#: 파싱 트리를 검사할 TSG입니다. WG 목록은 레지스트리에서 조회합니다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))
KINDS = ["ts", "tr", "cr", "tdoc"]

# 트리별 본문 필드(text/content)를 모두 지원해 실제 본문을 비교합니다.
BODY_FIELDS = ("text", "content")


def _rel(p: Path) -> str:
    try:
        return str(p.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def body(chunk: dict) -> str:
    for f in BODY_FIELDS:
        v = chunk.get(f)
        if isinstance(v, str) and v.strip():
            return v
    return ""


def name_of(chunk: dict, kind: str, doc: str | None) -> str | None:
    """적재 포인트 ID를 만드는 데 쓰는 이름을 반환합니다. 필수 값이 없으면 None입니다."""
    if kind == "tdoc":
        idx = chunk.get("chunkIndex")
        if not doc or not isinstance(idx, int):
            return None
        return f"{doc}_{idx}"
    cid = chunk.get("chunkId")
    return cid if isinstance(cid, str) and cid else None


def read_tree(path: Path, kind: str) -> tuple[str | None, list[dict]]:
    """(문서 번호, 청크 목록)을 반환합니다. TDoc 번호는 파일 최상위 필드나 폴더명에서 읽습니다."""
    d = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(d, list) and kind != "tdoc":
        chunks = d
    elif isinstance(d, dict):
        chunks = d.get("chunks")
    else:
        raise ValueError("청크 파일은 객체여야 합니다")
    if not isinstance(chunks, list) or any(not isinstance(c, dict) for c in chunks):
        raise ValueError("chunks는 객체의 목록이어야 합니다")
    if kind != "tdoc":
        return None, chunks
    doc = d.get("tdocNumber", path.parent.name) if kind == "tdoc" else None
    meeting = path.parent.parent.name
    if not isinstance(doc, str) or not doc or doc != path.parent.name:
        raise ValueError("tdocNumber와 문서 폴더가 일치해야 합니다")
    if "meetingId" in d and d["meetingId"] != meeting:
        raise ValueError("meetingId와 회의 폴더가 일치해야 합니다")
    if any("meetingId" in c and c["meetingId"] != meeting for c in chunks):
        raise ValueError("청크 meetingId와 회의 폴더가 일치해야 합니다")
    if doc in DECLARED_OWNER:
        # The loader obtains meetingId from this folder, not from each chunk.
        # Project only the declared documents before invoking its shared rule.
        chunks = [dict(c, tdocNumber=doc, meetingId=meeting) for c in chunks]
    return doc, chunks


def tree_files(kind: str, wg: str) -> list[Path]:
    base = PARSED / ("tdocs" if kind == "tdoc" else kind) / wg
    if not base.exists():
        return []
    if kind == "cr":
        return [p for p in [base / f"{wg.lower()}_cr_chunks.json"] if p.exists()]
    def walk_error(error: OSError) -> None:
        raise error
    if kind == "tdoc":
        return sorted(Path(directory) / "chunks.json"
                      for directory, _, names in os.walk(base, onerror=walk_error)
                      if "chunks.json" in names)
    return sorted(child / "chunks.json" for child in base.iterdir()
                  if child.is_dir() and (child / "chunks.json").exists())


def declared_documents(kind: str, wg: str) -> set[str]:
    """The requested TDoc tree retains its shared canonical-owner obligations."""
    return ({doc for doc, (meeting, _reason) in DECLARED_OWNER.items()
             if meeting.partition("#")[0] == wg} if kind == "tdoc" else set())


def scan(kind: str, wg: str, *, files: list[Path] | None = None) -> dict:
    """트리의 이름 중복을 집계합니다. 중복 이름만 본문 해시를 보관합니다."""
    uses: defaultdict[str, int] = defaultdict(int)
    unnamed: list[str] = []
    unnamed_n = 0
    total = 0
    eligible = excluded = 0
    excluded_documents: list[str] = []
    declared_seen = declared_documents(kind, wg)
    owners_seen: set[str] = set()
    invalid_files: list[str] = []
    valid_files: list[Path] = []
    files = tree_files(kind, wg) if files is None else files
    for f in files:
        try:
            doc, chunks = read_tree(f, kind)
        except (OSError, ValueError, TypeError) as error:
            invalid_files.append(f"{_rel(f)}: {error}")
            continue
        valid_files.append(f)
        total += len(chunks)
        if kind == "tdoc" and doc in DECLARED_OWNER:
            declared_seen.add(doc)
            if f.parent.parent.name == DECLARED_OWNER[doc][0]:
                if chunks:
                    owners_seen.add(doc)
            else:
                excluded_documents.append(_rel(f))
            chunks, dropped = drop_misplaced(chunks)
            excluded += len(dropped)
        eligible += len(chunks)
        for c in chunks:
            n = name_of(c, kind, doc)
            if n is None:
                unnamed_n += 1
                if len(unnamed) < 20:
                    unnamed.append(_rel(f))
                continue
            uses[n] += 1
        del chunks

    dup_names = {n for n, k in uses.items() if k > 1}
    distinct = len(uses)
    del uses

    # 두 번째 통과 — 겹치는 이름의 본문 지문만 모은다.
    prints: defaultdict[str, set] = defaultdict(set)
    counts: defaultdict[str, int] = defaultdict(int)
    if dup_names:
        for f in valid_files:
            try:
                doc, chunks = read_tree(f, kind)
            except (OSError, ValueError, TypeError) as error:
                invalid_files.append(f"{_rel(f)}: {error}")
                continue
            if kind == "tdoc" and doc in DECLARED_OWNER:
                chunks, _ = drop_misplaced(chunks)
            for c in chunks:
                n = name_of(c, kind, doc)
                if n in dup_names:
                    prints[n].add(hashlib.sha1(body(c).encode()).hexdigest())
                    counts[n] += 1
            del chunks

    same = diff = masked_same = masked_diff = 0
    examples: list[str] = []
    for n in dup_names:
        if len(prints[n]) == 1:
            same += 1
            masked_same += counts[n] - 1
        else:
            diff += 1
            masked_diff += counts[n] - 1
            if len(examples) < 5:
                examples.append(n)
    return {
        "kind": kind, "wg": wg, "files": len(files), "chunks": total,
        "eligible_chunks": eligible, "declared_excluded_chunks": excluded,
        "declared_excluded_documents": len(excluded_documents),
        "declared_excluded_files": excluded_documents,
        "canonical_owner_missing": [f"{doc} (정당 소유 {DECLARED_OWNER[doc][0]})"
                                    for doc in sorted(declared_seen - owners_seen)],
        "invalid_files": invalid_files,
        "names": distinct,
        "dup_same_body": same, "masked_same_body": masked_same,
        "dup_other_body": diff, "masked_other_body": masked_diff,
        "unnamed": unnamed_n, "unnamed_files": unnamed,
        "examples": examples,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["tdoc", "cr", "tr", "ts"], action="append")
    ap.add_argument("--wg", choices=WGS, action="append")
    ap.add_argument("--json")
    args = ap.parse_args()
    if any(values is not None and len(values) != len(set(values))
           for values in (args.kind, args.wg)):
        ap.error("--kind와 --wg는 각각 서로 다른 값으로 지정합니다")
    try:
        return _run(args)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"🔴 이름 검사 입력/기록 오류: {error}")
        return 1


def _run(args: argparse.Namespace) -> int:

    kinds = args.kind or KINDS
    wgs = args.wg or WGS

    rows, lost, unnamed, owner_missing, invalid = [], 0, 0, 0, 0
    missing_requested: list[str] = []
    for kind in kinds:
        for wg in wgs:
            files = tree_files(kind, wg)
            if not files and not declared_documents(kind, wg):
                if args.kind is not None and args.wg is not None:
                    missing_requested.append(f"{kind}/{wg}")
                    invalid += 1
                    print(f"🔴 요청한 파싱 트리의 입력 파일이 없다: {kind}/{wg}")
                continue
            r = scan(kind, wg, files=files)
            rows.append(r)
            if args.kind is not None and args.wg is not None and not r["eligible_chunks"]:
                invalid += 1
                print(f"🔴 요청한 트리의 적재 대상 청크가 0개다: {kind}/{wg}")
            lost += r["masked_other_body"]
            unnamed += r["unnamed"]
            owner_missing += len(r["canonical_owner_missing"])
            invalid += len(r["invalid_files"])
            mark = ("🔴" if (r["masked_other_body"] or r["unnamed"]
                             or r["canonical_owner_missing"] or r["invalid_files"]) else
                    "SKIP" if not r["eligible_chunks"] else
                    "🟡" if r["masked_same_body"] else "✅")
            print(f"{mark} {kind:5s} {wg:6s} 청크 {r['chunks']:7d} · "
                  f"대상 {r['eligible_chunks']} · 선언 제외 {r['declared_excluded_chunks']}청크/"
                  f"{r['declared_excluded_documents']}문서 · "
                  f"다른본문 겹침 {r['dup_other_body']:5d}(가려진 본문 {r['masked_other_body']:6d}) · "
                  f"같은본문 겹침 {r['dup_same_body']:5d}(군더더기 {r['masked_same_body']:6d}) · "
                  f"이름없음 {r['unnamed']} · 소유본부재 {len(r['canonical_owner_missing'])} · "
                  f"읽기오류 {len(r['invalid_files'])}", flush=True)
            if r["examples"]:
                print(f"     예: {', '.join(r['examples'][:3])}")
            for message in r["canonical_owner_missing"] + r["invalid_files"]:
                print(f"     {message}")

    # 부분 범위의 합계가 전체 검사 결과로 해석되지 않도록 선택 범위를 표시합니다.
    full = len(KINDS) * len(WGS)
    scope = f"{len(rows)}/{full} 트리"
    if kinds != KINDS or wgs != WGS:
        scope += f" · 요청 범위 kind={'/'.join(kinds)} wg={'/'.join(wgs)}"
    print(f"\n가려진 본문 합계 {lost} · 이름 없는 청크 {unnamed} · "
          f"소유본 부재 {owner_missing} · 읽기 오류 {invalid} · 센 범위 {scope}")
    if args.json:
        payload = {
            "scope": {
                "kinds": kinds,
                "wgs": wgs,
                "trees_scanned": len(rows),
                "trees_full": full,
                "missing_requested_trees": missing_requested,
            },
            "trees": rows,
        }
        write_json_atomic(Path(args.json), payload)
        print(f"기록: {args.json}")
    if not any(r["eligible_chunks"] for r in rows):
        print("🔴 읽은 적재 대상 청크가 0개이므로 이름 겹침과 누락은 무판정이다")
        return 1
    if owner_missing or invalid:
        print("🔴 소유본 부재와 읽기 오류를 해결해야 적재 대상의 이름을 판정할 수 있다.")
        return 1
    if lost or unnamed:
        print("🔴 적재는 이 청크들을 조용히 덮는다 — 코퍼스에 있는데 검색에는 없다.")
        return 1
    # 전체 트리를 읽었는지에 따라 완료 메시지의 검사 범위를 구분합니다.
    if len(rows) == full:
        print("✅ 스무 트리 전부에서 다른 본문을 가리는 이름 겹침과 이름 없는 청크가 0건이다")
    else:
        print(f"✅ 훑은 {len(rows)}/{full} 트리에서 다른 본문을 가리는 이름 겹침과 이름 없는 청크가 0건이다. 나머지 트리는 보지 않았다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
