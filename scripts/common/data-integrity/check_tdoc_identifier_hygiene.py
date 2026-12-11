#!/usr/bin/env python3
"""파생 식별자에 파일시스템 이름의 서식 문자가 포함되어 있는지 검사한다.

3GPP 아카이브의 폴더 이름에는 번호 외의 문자가 포함될 수 있다. 예를 들면 앞뒤 공백,
`%20`, 끝 마침표, 소문자 접두, 보이지 않는 서식 문자, 유니코드 대시, 밑줄 구분자다.
코퍼스는 수집한 이름을 보존하므로 폴더 이름 자체는 결함이 아니다. 이를 정규화하지 않고
번호로 사용하면 문제가 발생한다. `tdocNumber`가 'R4-2405197 '나 'r1-1713016'이면
KG의 TDoc 번호와 일치하지 않아 결합이 실패하고, 예외 없이 검색에서 누락될 수 있다.

검사 대상은 코퍼스 폴더 이름이 아니라 자체 생성한 식별자다. 파싱 산출 폴더 이름,
chunks.json의 tdocNumber, 각 chunkId에서 추출한 번호에 정규화 함수
`common.tdoc_number.tdoc_number_of`를 적용하여 값이 달라지면 실패로 판정한다.
파서와 같은 규칙을 사용하므로 새 표기 형식의 정규화 규칙이 추가되면,
그 규칙을 반영하지 않은 식별자도 검출한다. 문서의 번호는 산출 폴더와 같아야 하며,
청크 식별자는 그 번호에 파서의 숫자 접미사를 붙인 형태인지 함께 확인한다.

원인은 파서에서 수정한다. 폴더 이름으로부터 번호를 유도할 때 공통 규칙을 사용하고,
번호가 중복되면 이름을 기록한 뒤 제외한다. 이 검사는 해당 수정의 회귀를 감지한다.
문서 또는 chunkId를 하나도 검사하지 못하면 대상 부족으로 실패한다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
PARSED_BASE = PROJECT_ROOT / "vectordb" / "parsed" / "tdocs"
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.tdoc_number import tdoc_number_of  # noqa: E402


def scan(base: Path) -> tuple[list[str], int, int]:
    """(위반 설명 목록, 검사한 문서 수, 검사한 chunkId 수)."""
    bad: list[str] = []
    n_doc = n_cid = 0
    if not base.is_dir():
        return [f"파싱 산출 트리 부재: {base}"], 0, 0
    for chunks_file in sorted(base.glob("*/*/*/chunks.json")):
        tdoc_dir = chunks_file.parent
        where = tdoc_dir.relative_to(base).as_posix()
        n_doc += 1
        if tdoc_number_of(tdoc_dir.name) != tdoc_dir.name:
            bad.append(f"{where}: 산출 폴더 이름이 번호 규칙과 다름 — "
                       f"{tdoc_dir.name!r} → {tdoc_number_of(tdoc_dir.name)!r}")
        try:
            raw = json.loads(chunks_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as e:
            # 읽기 실패를 정상으로 처리하지 않고 해당 경로와 오류를 기록한다.
            bad.append(f"{where}: chunks.json 을 읽지 못함 — {e}")
            continue
        if not isinstance(raw, dict):
            bad.append(f"{where}: chunks.json의 최상위 값은 객체여야 함")
            continue
        num = raw.get("tdocNumber")
        if not isinstance(num, str) or not num.strip():
            bad.append(f"{where}: tdocNumber는 비어 있지 않은 문자열이어야 함")
            continue
        if tdoc_number_of(num) != num:
            bad.append(f"{where}: tdocNumber 가 번호 규칙과 다름 — {num!r} → {tdoc_number_of(num)!r}")
        if num != tdoc_dir.name:
            bad.append(f"{where}: tdocNumber가 산출 폴더 이름과 다름 — {num!r}")
        chunks = raw.get("chunks")
        if not isinstance(chunks, list):
            bad.append(f"{where}: chunks는 배열이어야 함")
            continue
        # :03d는 최소 너비다. 천 번째 청크와 재분할 접미사도 같은 계약으로 읽는다.
        identity = re.compile(re.escape(num) + r"(?:-[0-9]{3,})+")
        for c in chunks:
            if not isinstance(c, dict):
                bad.append(f"{where}: 청크는 객체여야 함")
                continue
            cid = c.get("chunkId")
            if not isinstance(cid, str) or not cid:
                bad.append(f"{where}: chunkId는 비어 있지 않은 문자열이어야 함")
                continue
            n_cid += 1
            if not identity.fullmatch(cid):
                bad.append(f"{where}: chunkId 의 번호가 번호 규칙과 다름 — {cid!r}")
                break   # 한 문서에서 같은 사유를 반복해 세지 않는다
    if n_doc == 0 or n_cid == 0:
        bad.append(f"식별자 검사 대상 부족: 문서 {n_doc} · chunkId {n_cid}")
    return bad, n_doc, n_cid


def main() -> int:
    ap = argparse.ArgumentParser(description="파생 tdoc 식별자가 번호 규칙과 같은지 검사")
    ap.add_argument("--base", default=str(PARSED_BASE),
                    help="파싱 산출 트리 (기본: vectordb/parsed/tdocs)")
    args = ap.parse_args()

    bad, n_doc, n_cid = scan(Path(args.base))
    print(f"검사: 문서 {n_doc} · chunkId {n_cid}")
    if not bad:
        print("✅ 번호 규칙과 다른 파생 식별자 없음")
        return 0
    print(f"🔴 위반 {len(bad)}건")
    for b in bad[:50]:
        print(f"   {b}")
    if len(bad) > 50:
        print(f"   … 그리고 {len(bad) - 50}건 더")
    return 1


if __name__ == "__main__":
    sys.exit(main())
