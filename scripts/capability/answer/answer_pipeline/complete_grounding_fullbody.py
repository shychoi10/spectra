#!/usr/bin/env python3
"""complete_grounding_fullbody.py — 인용 본문 조회 결과를 retrieval_log 에 추가 저장.

Spec: scripts/capability/answer/answer_pipeline/system_prompt.md Rule 17 (CLAIM-GROUNDING)
      + .claude/skills/spectra-answer/SKILL.md Stage 5 (적재 span ∈ 그 chunkId 자신의 retrieved text)
Ontology: n/a (검증-증거 기록 도구)
Cycle: 2026-06-13 (Flag 1 일반화 — 절단된 검색 본문 때문에 인용 span 을 찾지 못한 경우 보완)
동작: 모든 *_audit_trail.md 의 ledger 행을 감사 모듈로 파싱한다. 적재/direct 상태로 분류된
      행 중 유효 대상으로 남은 chunkId/span 을 회수 본문별로 대조하고,
      필요하면 A._qdrant_fullbody(chunkId, collection) 를 호출한다. 반환 본문에서 span 이
      매칭된 항목만 grounding_fullbody 에 chunkId 기준으로 병합한다. 조회가 None 이거나
      span 이 매칭되지 않으면 해당 케이스의 기록을 거부한다. 상태 label/verdict 는 수정하지 않는다.
범위: 조회·정규화·span 매칭은 audit_answer 에 위임한다. 이 파일 자체는 반환 본문의 전체성,
      권위성·식별자 진위나 인용의 의미적 지지를 별도로 검증하지 않는다. skip 은 유효 대상이
      없을 때도 나오며, ok 는 기록 또는 dry-run 대상 확인 상태다. 모든 인용의 검증 완료를 뜻하지 않는다.
      기존 grounding_fullbody._note 문구는 실행 증거나 감사 통과 판정이 아니다.
사용:
    python3 complete_grounding_fullbody.py --case-dir "docs/capability/answer/cases/TEAM/CASE_ID"
    python3 complete_grounding_fullbody.py --all-board        # BOARD_ROOT 아래 retrieval_log 전체 탐색
    # --dry-run 은 파일을 쓰지 않지만 필요한 본문 조회는 그대로 수행한다.
이 파일에는 직접 임베딩·chat 호출이 없다. 실제 조회 동작과 import 의존성은 감사 모듈을 따른다.
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import audit_answer as A  # noqa: E402  (재사용: 게이트와 동일 정규화·fetch 로직)

PROJECT_ROOT = next(p for p in _HERE.resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
from common.atomic_io import write_json_atomic  # noqa: E402
BOARD_ROOT = PROJECT_ROOT / "docs" / "capability" / "answer" / "cases"

_NOTE = (
    "Payload bodies retrieved by chunkId for direct ledger spans absent from the "
    "retained source observations. Each span was checked within one returned body. "
    "Source authority, edition and semantic support are assessed in the case review."
)


def _trails(case_dir: Path):
    """case 의 모든 *_audit_trail.md (regen 포함)를 정렬해 반환한다.
    최신·권위 버전 선택이나 ledger 전체성 판정은 하지 않는다."""
    return sorted(case_dir.glob("*_audit_trail.md"))


def _ledger_rows(case_dir: Path):
    rows = []
    for t in _trails(case_dir):
        block = A._slice_heading_block(t.read_text(encoding="utf-8"), A._LEDGER_MARKERS)
        if block:
            rows.extend(A._parse_ledger_rows(block))
    return rows


def process_case(case_dir: Path, dry_run: bool = False):
    """반환: (status, detail), status ∈ {ok, refuse, skip}.
    기록 대상의 조회·span 대조 상태이며, 케이스 전체의 감사 판정은 아니다."""
    log_path = case_dir / "retrieval_log.json"
    if not log_path.exists() or not _trails(case_dir):
        return "skip", "retrieval_log.json 또는 *_audit_trail.md 부재"

    log = json.loads(log_path.read_text(encoding="utf-8"))
    rows = _ledger_rows(case_dir)
    if not rows:
        return "skip", "Claim-Grounding Ledger 행 0"

    observations = A._retrieval_body_observations(log)
    coll_map = A._chunk_collection_map(log)

    need = {}     # chunkId -> {chunkId, collection, text}
    refuse = []   # (chunkId, span): 조회한 본문에서 인용 span을 확인하지 못한 항목
    eligible = 0
    for cells in rows:
        if len(cells) < 3:
            continue
        chunk = A._clean_cell(cells[1])
        span = A._clean_cell(cells[2])
        status = cells[-1].lower()
        if not A._ledger_status_is_direct(status):   # 적재/direct 행만
            continue
        if chunk.lower() in A._LEDGER_NULL_CHUNK or len(span) < 8:
            continue
        eligible += 1
        asn1 = "-asn1-" in chunk or "asn1" in (coll_map.get(chunk) or "")
        if any(A._span_in_body(span, body, asn1=asn1)
               for body in observations.get(chunk, [])):
            continue
        full = A._qdrant_fullbody(chunk, coll_map.get(chunk))
        if full is None:
            return "refuse", f"Qdrant 본문 미확인 — {chunk}: 연결·응답 형식·식별자·중복 본문 확인 필요"
        if not A._span_in_body(span, full, asn1=asn1):           # live 에도 없음
            refuse.append((chunk, span[:60]))
            continue
        need.setdefault(chunk, {"chunkId": chunk, "collection": coll_map.get(chunk), "text": full})

    if refuse:
        lines = "\n".join(f"   {c}: {s}" for c, s in refuse)
        return "refuse", f"조회한 본문에서 인용 span 확인 불가 → 기록 거부:\n{lines}"

    if not eligible:
        return "skip", "직접 인용 검사 대상 0건 — 본문 대조 미실행"
    if not need:
        return "skip", "모든 적재 인용이 이미 stored text 로 자족 — 기록 불필요"

    detail = ", ".join(f"{c}({len(e['text'])}c)" for c, e in need.items())
    if dry_run:
        return "ok", f"[dry-run] 기록 대상 {len(need)} chunk: {detail}"

    # 기존 grounding_fullbody 와 chunkId 기준 merge(dedup, 최신 full body 우선).
    existing = {c["chunkId"]: c for c in log.get("grounding_fullbody", {}).get("chunks", [])}
    existing.update(need)
    log["grounding_fullbody"] = {"_note": _NOTE, "chunks": list(existing.values())}
    write_json_atomic(log_path, log)
    return "ok", f"grounding_fullbody {len(need)} chunk 기록(총 {len(existing)}): {detail}"


def main():
    ap = argparse.ArgumentParser(description="인용 적재 chunk full body 를 retrieval_log 에 영속화")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--case-dir", type=Path, help="단일 케이스 디렉토리")
    g.add_argument("--all-board", action="store_true", help="docs/capability/answer/cases 전 케이스 walk")
    ap.add_argument("--dry-run", action="store_true", help="기록 없이 진단만")
    args = ap.parse_args()

    if args.all_board:
        cases = sorted({p.parent for p in BOARD_ROOT.rglob("retrieval_log.json")})
    else:
        cases = [args.case_dir]

    n_ok = n_refuse = n_skip = 0
    for case in cases:
        status, detail = process_case(case, dry_run=args.dry_run)
        rel = case.relative_to(PROJECT_ROOT) if case.is_relative_to(PROJECT_ROOT) else case
        if status == "refuse":
            print(f"🔴 REFUSE  {rel}\n   {detail}")
            n_refuse += 1
        elif status == "ok":
            print(f"✅ OK      {rel}\n   {detail}")
            n_ok += 1
        else:
            print(f"·  SKIP    {rel} — {detail}")
            n_skip += 1

    print(f"\n요약: ok={n_ok} refuse={n_refuse} skip={n_skip} (총 {len(cases)} 케이스)")
    sys.exit(2 if n_refuse else 0)


if __name__ == "__main__":
    main()
