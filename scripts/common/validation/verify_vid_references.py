#!/usr/bin/env python3
"""V-ID 참조 무결성 검증 스크립트.

각 WG(RAN1~RAN5)의 Spec 문서(`docs/tsg/RAN/formal/RAN{N}/phase-*/design-spec/**/*.md`)를 스캔하여
`[Pn-Vxx]` 형식의 검증 ID 참조와 Appendix A 표에 정의된 V-ID를 대조한다.

── 판정 규칙 (기본) ────────────────────────────────────────────────
  - 유령 참조 (ghost): 본문에서 참조되지만 Appendix A 표 정의에 없는 V-ID.
  - 죽은 ID (dead): Appendix A 표에 정의되었지만 **본문에서 참조되지 않는** V-ID.
    * 기본 판정은 "엄격" — Appendix 내부 자기 참조는 "참조됨"으로 인정하지 않는다
      (V-ID는 본문→Appendix 증거 포인터가 존재 의의이므로 자기 참조는 무의미).
    * `--allow-appendix-internal` 플래그를 주면 Appendix 내부 참조도 인정하여
      과거의 느슨한 판정을 복원한다.

── Exit 동작 ────────────────────────────────────────────────────────
  * 판정 규칙과 별개로, **FAIL exit(code=1) 조건은 아래와 같이 분리**된다:
    - 유령 참조 > 0 → 항상 exit 1
    - 죽은 ID > 0 → **`--strict` 지정 시에만** exit 1 (기본은 ⚠️ 경고만 표시하고 exit 0)
  * 즉 "판정은 기본부터 엄격"하지만 "CI 실패 처리는 `--strict` 옵션으로 활성화".

CLI:
  python verify_vid_references.py --wg RAN1
  python verify_vid_references.py --all
  python verify_vid_references.py --all --json report.json
  python verify_vid_references.py --all --strict                 # 죽은 ID도 FAIL exit
  python verify_vid_references.py --all --allow-appendix-internal  # 과거 느슨 판정

Exit code:
  0: 유령 참조 없음 (+ `--strict` 미지정이면 죽은 ID 존재해도 0)
  1: 유령 참조 존재, 또는 `--strict` + 죽은 ID 존재
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/common/common"))
import axis  # noqa: E402
sys.path.insert(0, str(axis.PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_text_atomic

PROJECT_ROOT = axis.PROJECT_ROOT

#: 인자 없이 `--all` 로 부를 때의 범위. 넓히는 것은 검증 절차의 변경이다.
DEFAULT_SCOPE = axis.wgs_of("RAN")

VID_INLINE_RE = re.compile(r"\[(P\d+-V\d+)\]")
VID_TABLE_ROW_RE = re.compile(r"^\s*\|\s*(P\d+-V\d+)\s*\|")
APPENDIX_HEADER_RE = re.compile(r"^\s*##+\s*Appendix\s+A\b", re.IGNORECASE)


@dataclass
class WGResult:
    wg: str
    files_scanned: int = 0
    body_refs: Set[str] = field(default_factory=set)
    appendix_refs: Set[str] = field(default_factory=set)
    appendix_defs: Set[str] = field(default_factory=set)
    ghost: Set[str] = field(default_factory=set)
    dead: Set[str] = field(default_factory=set)
    ghost_locations: Dict[str, List[str]] = field(default_factory=lambda: defaultdict(list))

    def to_dict(self) -> dict:
        return {
            "wg": self.wg,
            "files_scanned": self.files_scanned,
            "body_ref_count": len(self.body_refs),
            "appendix_ref_count": len(self.appendix_refs),
            "appendix_def_count": len(self.appendix_defs),
            "ghost_count": len(self.ghost),
            "dead_count": len(self.dead),
            "ghost_ids": sorted(self.ghost),
            "dead_ids": sorted(self.dead),
            "ghost_locations": {k: v for k, v in self.ghost_locations.items()},
        }


def find_spec_files(wg: str) -> List[Path]:
    root = axis.tree_path("docs", wg=wg)
    if not root.exists():
        return []
    # phase-11 design-spec 디렉토리 파일 이름에 공백 포함 가능 → 재귀 glob 사용
    return sorted(p for p in root.glob("phase-*/design-spec/**/*.md") if p.is_file())


def scan_file(path: Path) -> Tuple[Set[str], Set[str], Set[str], Dict[str, List[str]]]:
    """한 파일에서 (body_refs, appendix_refs, appendix_defs, body_ref_locations)를 추출."""
    body_refs: Set[str] = set()
    appendix_refs: Set[str] = set()
    appendix_defs: Set[str] = set()
    body_locations: Dict[str, List[str]] = defaultdict(list)

    lines = path.read_text(encoding="utf-8").splitlines()

    in_appendix = False
    appendix_level = None
    for lineno, line in enumerate(lines, start=1):
        if APPENDIX_HEADER_RE.match(line):
            in_appendix = True
            appendix_level = len(line.lstrip().split()[0])
        elif in_appendix:
            heading = re.match(r"^\s*(#{1,6})\s+", line)
            if heading and len(heading.group(1)) <= appendix_level:
                in_appendix = False

        # Appendix A 표 정의 행
        if in_appendix:
            m = VID_TABLE_ROW_RE.match(line)
            if m:
                appendix_defs.add(m.group(1))

        # 인라인 참조
        for vid in VID_INLINE_RE.findall(line):
            if in_appendix:
                appendix_refs.add(vid)
            else:
                body_refs.add(vid)
                body_locations[vid].append(f"{path.name}:{lineno}")

    return body_refs, appendix_refs, appendix_defs, body_locations


def verify_wg(wg: str, allow_appendix_internal: bool = False) -> WGResult:
    result = WGResult(wg=wg)
    files = find_spec_files(wg)
    if not files:
        raise ValueError(f"{wg}: 검사할 design-spec Markdown 파일이 없습니다")
    result.files_scanned = len(files)

    for path in files:
        body, appx_ref, appx_def, locs = scan_file(path)
        result.body_refs.update(body)
        result.appendix_refs.update(appx_ref)
        result.appendix_defs.update(appx_def)
        for vid, lines in locs.items():
            result.ghost_locations[vid].extend(lines)

    # 유령: 본문 참조 - Appendix 정의
    result.ghost = result.body_refs - result.appendix_defs
    # 죽은 ID (기본 엄격): Appendix 정의 - 본문 참조
    #   V-ID는 본문→Appendix 증거 포인터이므로 Appendix 내부 자기 참조는 무시.
    #   --allow-appendix-internal 플래그로 과거 느슨 판정 복원.
    if allow_appendix_internal:
        referenced = result.body_refs | result.appendix_refs
    else:
        referenced = result.body_refs
    result.dead = result.appendix_defs - referenced

    # ghost_locations는 ghost에 해당하는 것만 남김
    result.ghost_locations = {
        vid: result.ghost_locations[vid] for vid in result.ghost if vid in result.ghost_locations
    }
    return result


def print_report(results: List[WGResult], strict: bool) -> int:
    print("=== V-ID 참조 무결성 검증 ===\n")
    total_ghost = 0
    total_dead = 0
    for r in results:
        ghost_ok = "✅" if not r.ghost else "❌"
        dead_ok = "✅" if not r.dead else ("❌" if strict else "⚠️")
        print(
            f"[{r.wg}] files={r.files_scanned}, "
            f"본문 참조={len(r.body_refs)}, Appendix 참조={len(r.appendix_refs)}, "
            f"Appendix 정의={len(r.appendix_defs)}"
        )
        print(f"  유령 참조: {len(r.ghost)} {ghost_ok}")
        if r.ghost:
            for vid in sorted(r.ghost):
                locs = r.ghost_locations.get(vid, [])
                loc_str = ", ".join(locs[:3]) + (" ..." if len(locs) > 3 else "")
                print(f"    - {vid}  @ {loc_str}")
        print(f"  죽은 ID: {len(r.dead)} {dead_ok}")
        if r.dead:
            print(f"    - {', '.join(sorted(r.dead))}")
        print()
        total_ghost += len(r.ghost)
        total_dead += len(r.dead)

    verdict = "PASS" if total_ghost == 0 and (not strict or total_dead == 0) else "FAIL"
    print(
        f"총합: {len(results)} WG / 유령 {total_ghost} / 죽은 {total_dead} — {verdict}"
    )
    if total_ghost > 0:
        return 1
    if strict and total_dead > 0:
        return 1
    return 0


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="V-ID 참조 무결성 검증")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--wg", choices=list(DEFAULT_SCOPE))
    group.add_argument("--all", action="store_true",
                       help=f"{DEFAULT_SCOPE[0]}~{DEFAULT_SCOPE[-1]} 전부 검증")
    parser.add_argument("--json", dest="json_out", help="JSON 리포트 경로")
    parser.add_argument("--strict", action="store_true", help="죽은 ID도 FAIL 처리")
    parser.add_argument(
        "--allow-appendix-internal",
        action="store_true",
        help="Appendix 내부 자기 참조도 '참조됨'으로 인정 (과거 느슨 판정)",
    )
    args = parser.parse_args(argv)

    wgs = list(DEFAULT_SCOPE) if args.all else [args.wg]
    try:
        results = [verify_wg(wg, allow_appendix_internal=args.allow_appendix_internal) for wg in wgs]
    except (OSError, ValueError) as exc:
        print(f"검사 입력 오류: {exc}", file=sys.stderr)
        return 2

    exit_code = print_report(results, strict=args.strict)

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "strict": args.strict,
            "allow_appendix_internal": args.allow_appendix_internal,
            "results": [r.to_dict() for r in results],
            "summary": {
                "wg_count": len(results),
                "total_ghost": sum(len(r.ghost) for r in results),
                "total_dead": sum(len(r.dead) for r in results),
                "exit_code": exit_code,
            },
        }
        write_text_atomic(out_path, json.dumps(payload, ensure_ascii=False, indent=2))
        print(f"\nJSON 리포트: {out_path}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
