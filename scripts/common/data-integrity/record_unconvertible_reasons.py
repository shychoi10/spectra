#!/usr/bin/env python3
"""미변환 후보 파일의 바이트 표지와 변환 기록을 원장에 적는다.

`check_doc_conversion_debt` 가 모은 미설명 경로를 대상으로 한다. 파일의 머리와
이름 바이트열, 과거 변환 기록의 예산 초과·실패 문구를 확인하며 어느 규칙에도
해당하지 않거나 읽지 못한 파일은 기록하지 않는다. 기본은 출력만 하며 `--write`
때 사용 코드가 있다고 선언된 자리의 분류 항목을 원장에 덧적는다.

PK·OLE·DRM 머리가 아닌 `.docx` 는 변환기가 받지 않으므로, 그 바이트 분포가
균등분포와 구별되지 않을 때(카이제곱) 그 관측만 적는다. 형식이나 암호화를 단정하지 않는다.

`streams` 는 파일 전체에서 UTF-16LE 이름 바이트열을 찾는 탐침이다. OLE 디렉토리
구조를 파싱하지 않으므로 실제 스트림의 존재·부재, 문서 무결성, 손상 원인이나
어떤 도구로도 변환할 수 없다는 결론을 보증하지 않는다. 변환 기록도 당시 결과이며
현재 재시도의 결과가 아니다. 원장 표현은 확인한 표지·기록 범위로 제한한다.

쓰기 전에 `self_check` 로 형제 `.docx` 가 있는 CFB 머리의 `.doc` 다섯 개에서
WordDocument 바이트 표지가 발견되는지 대조한다. 형제 이름은 변환 성공의 증명이
아니며, 이 대조는 탐침의 양성 표지만 확인한다.

Usage:
    python3 scripts/common/data-integrity/record_unconvertible_reasons.py
    python3 scripts/common/data-integrity/record_unconvertible_reasons.py --write
"""

import argparse
import collections
import importlib.util
import json
import math
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_text_atomic  # noqa: E402

GATE = Path(__file__).resolve().parent / "check_doc_conversion_debt.py"
# WG별 변환 기록은 실행 시각이 붙은 이름과 고정 이름을 모두 사용한다.
# 시간 초과 목록의 키도 timeouts와 timeout_files 두 형식을 지원한다.
# 검사 대상과 기록의 범위가 같도록 레지스트리의 모든 TSG를 순회하고,
# WG 위치는 glob으로 탐색한다(TSG_RAN·common 아래 기록도 포함한다).
STATS_GLOB = "*/phase-0/transform/**/transform_stats*.json"
TIMEOUT_KEYS = ("timeouts", "timeout_files")

CFB = bytes.fromhex("d0cf11e0a1b11ae1")
# UTF-16LE 이름 바이트열만 찾는다. 디렉토리 사슬이나 실제 스트림은 확인하지 않는다.
#
# 주의: 확장자가 `.docx` 인 CFB 가운데 `WordDocument` 표지 없이 `EncryptedPackage` ·
# `DRMEncryptedTransform` · `EncryptionInfo` 표지만 있는 문서가 있다(OOXML 을 암호화해 OLE 에 담은
# 모양). 이 이름들을 찾지 않으면 원장 행이 "발견한 표지: 없음"으로 적혀, 실제로 본 표지가
# 기록에서 빠진다. 표지는 관측일 뿐 권한 관리 방식이나 복호화 키의 존재를 확인하지 않는다.
NAMES = ("Root Entry", "WordDocument", "1Table", "Workbook", "PowerPoint Document",
         "EncryptedPackage", "EncryptionInfo", "DRMEncryptedTransform")

# 바이트 빈도의 카이제곱(자유도 255)을 정규 근사한 ±5σ 범위와 대조한다.
# 칸마다 기대 도수 5 이상(256×5 바이트)인 입력만 비교하며, 이 휴리스틱은
# 바이트 빈도만 설명한다. 파일 형식이나 바이트 생성 과정은 판정하지 않는다.
UNIFORM_MAX_SIGMA = 5.0
UNIFORM_MIN_BYTES = 256 * 5


def load_gate():
    spec = importlib.util.spec_from_file_location("_debt_gate", GATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def streams(blob: bytes) -> set[str]:
    """파일 전체에서 발견한 UTF-16LE 이름 바이트 표지."""
    return {n for n in NAMES if n.encode("utf-16-le") in blob}


def byte_uniformity(blob: bytes) -> tuple[float, float] | None:
    """(카이제곱, 균등분포 기댓값에서의 σ). 바이트가 근사를 세우기에 모자라면 None."""
    n = len(blob)
    if n < UNIFORM_MIN_BYTES:
        return None
    counts = collections.Counter(blob)
    expected = n / 256
    chi = sum((counts.get(b, 0) - expected) ** 2 for b in range(256)) / expected
    return chi, (chi - 255) / math.sqrt(2 * 255)


def stats_files():
    """변환기 실행 기록 — 선언된 TSG 마다 `logs/tsg/{TSG}/formal` 아래에서 찾는다."""
    for tsg in axis.VALID_TSGS:
        yield from axis.tree_path("logs", tsg=tsg, track="formal", root=PROJECT_ROOT).glob(STATS_GLOB)


def _recorded_path(path) -> str:
    """통계의 상대 경로는 프로젝트 루트 기준으로 읽고 외부 경로는 그대로 둔다."""
    if not isinstance(path, str) or not path or any(c in path for c in "\t\r\n\0"):
        raise ValueError("변환 기록의 file/timeout 경로는 비어 있지 않은 한 줄 문자열이어야 한다")
    value = Path(path)
    if not value.is_absolute():
        value = PROJECT_ROOT / value
    try:
        return str(value.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def conversion_history() -> tuple[set[str], dict[str, str]]:
    """지원하는 두 통계 형식에서 과거 시간 초과 경로와 실패 문구를 모은다.

    읽기·형식 오류는 호출자에게 전달한다. 잘못된 기록을 빈 관측으로 바꾸지 않는다.
    같은 경로의 실패 문구는 정렬된 기록 경로 중 마지막 값을 사용한다.
    """
    budget: set[str] = set()
    refusals: dict[str, str] = {}
    for stats in sorted(stats_files()):
        payload = json.loads(stats.read_text(encoding="utf-8"))
        for target in payload if isinstance(payload, list) else [payload]:
            if not isinstance(target, dict):
                raise ValueError(f"변환 기록 항목은 객체여야 한다: {stats}")
            for key in TIMEOUT_KEYS:
                paths = target.get(key, [])
                if not isinstance(paths, list):
                    raise ValueError(f"{stats}: {key}는 경로 목록이어야 한다")
                budget.update(_recorded_path(path) for path in paths)
            if not isinstance(target.get("errors", []), list):
                raise ValueError(f"{stats}: errors는 목록이어야 한다")
            for entry in target.get("errors", []):
                if not isinstance(entry, dict) or "file" not in entry:
                    raise ValueError(f"{stats}: errors 항목에 file 경로가 필요하다")
                key = _recorded_path(entry["file"])
                message = " ".join(str(entry.get("error", "")).split())[:200]
                if message:
                    refusals[key] = message
    return budget, refusals


def timed_out() -> set[str]:
    """과거 기록의 예산 초과 경로를 반환하는 호환 진입점."""
    return conversion_history()[0]


def refused() -> dict[str, str]:
    """과거 기록의 실패 문구를 반환하는 호환 진입점. 현재 재시도 결과는 아니다."""
    return conversion_history()[1]


def classify(rel: str, budget: set[str], root: Path = PROJECT_ROOT,
             refusals: dict[str, str] | None = None) -> tuple[str, str] | None:
    """(관측 분류, 표지·기록 설명) 또는 None. None 이면 원장에 적지 않는다.

    `root`에는 합성 시험의 임시 디렉터리를 지정할 수 있다.
    실제 코퍼스를 읽지 않고 파일 형식별 분류를 확인할 때 사용한다.
    """
    path = root / rel
    try:
        blob = path.read_bytes()
    except OSError:
        # 파일을 읽지 못하면 문서 형식이나 변환 실패 사유를 판정할 수 없다.
        # 원장에 분류를 기록하지 않고, 이후 미분류 항목으로 남긴다.
        return None

    if not blob:
        return ("빈 파일 (0바이트)",
                "읽은 파일은 0바이트이며 변환할 바이트가 없다. 비어 있는 원인은 확인하지 않음")

    head = blob[:16]
    if b"NASCA" in head:
        return ("NASCA 바이트 표지",
                "머리 16바이트에서 NASCA 바이트 표지 발견. 래퍼·라이선스·변환 가능성은 확인하지 않음")
    if head.startswith(b"%TSD-"):
        return ("TSD 바이트 표지",
                "머리 16바이트가 %TSD- 바이트 표지로 시작. 래퍼·라이선스·변환 가능성은 확인하지 않음")

    if not blob.startswith(CFB):
        # 변환기는 OLE 가 아니라는 이유로 입력을 거르지 않는다. 내용이 OOXML 이면 이름만
        # 붙이고(`is_ooxml` · `copy_docx`), 그 밖은 RTF 를 포함해 모두 LibreOffice 에
        # 보낸다. OLE 표지가 없다는 이유만으로 변환 실패로 분류하지 않는다.
        # 이 분기에서는 해당 파일의 실제 변환 기록이 있을 때 그 결과를 기록한다.
        magic = head[:8]
        shown = "".join(chr(b) if 32 <= b < 127 else "." for b in magic)
        form = f"OLE 가 아닌 입력 (머리 {magic.hex()} `{shown}`)"
        if rel in budget:
            return ("변환 예산 초과",
                    f"{form}. 변환 기록에서 이 경로가 예산 초과로 적힘. 현재 재시도 결과는 아님")
        message = (refusals or {}).get(rel)
        if message:
            return ("변환기가 열지 못함",
                    f"{form}. 변환 기록의 실패 문구: {message}. 현재 재시도 결과는 아님")
        # `.doc` 과 달리 `.docx` 는 머리가 PK·OLE·DRM 이 아니면 변환기가 받지 않는다
        # (`needs_conversion`). 그 가운데 바이트 분포가 균등분포와 구별되지 않는 것만 적는다.
        # 이 탐침은 변환 성공 여부 대신 현재 머리 표지와 바이트 빈도만 기록한다.
        if rel.lower().endswith((".docx", ".docm")) and not head.startswith(b"PK"):
            uniform = byte_uniformity(blob)
            if uniform is not None and abs(uniform[1]) <= UNIFORM_MAX_SIGMA:
                chi, sigma = uniform
                return ("알려진 머리 표지 없음 · 바이트 분포 균등",
                        f"{form}. PK·CFB·NASCA·%TSD- 머리 표지가 없는 {path.suffix.lower()} 입력. "
                        f"바이트 카이제곱 {chi:.1f} (자유도 255, 균등분포에서 {sigma:+.2f}σ) — "
                        f"균등분포와 구별되지 않음. 암호화·압축 방식과 원래 형식은 확인하지 않음")
        return None

    found = streams(blob)
    if "Root Entry" not in found:
        return ("CFB 매직·Root Entry 바이트 표지 없음",
                f"CFB 머리는 있으나 Root Entry 바이트 표지를 찾지 못함 — 크기 {len(blob):,}B"
                f"{' (512 배수 아님)' if len(blob) % 512 else ''}. 실제 디렉토리·잘림 여부는 확인하지 않음")
    if "WordDocument" not in found:
        other = ", ".join(sorted(found - {"Root Entry"})) or "없음"
        return (f"WordDocument 바이트 표지 없음 (발견한 표지: {other})",
                "WordDocument 바이트 표지를 찾지 못함. 실제 스트림·문서 형식은 확인하지 않음")

    if rel in budget:
        return ("변환 예산 초과",
                "CFB·Root Entry·WordDocument 표지 발견. 변환 기록에서 이 경로가 예산 초과로 적힘. 현재 재시도 결과는 아님")

    # 크기나 이름 표지만으로 무결성·잘림을 단정하지 않고 기록의 문구를 남긴다.
    message = (refusals or {}).get(rel)
    if message:
        return ("변환기가 열지 못함",
                f"CFB·Root Entry·WordDocument 표지 발견. 변환 기록의 실패 문구: {message}. 현재 재시도 결과는 아님")

    return None


def self_check() -> bool:
    """형제 `.docx` 가 있는 CFB 머리의 `.doc` 에서 이름 바이트 표지를 대조한다."""
    corpus = axis.tree_root("corpus", root=PROJECT_ROOT)   # 코퍼스 탐색 루트
    seen = 0
    for doc in corpus.glob("*/formal/*/*/derived/**/*.doc"):
        if not doc.is_file() or not doc.with_suffix(".docx").exists():
            continue
        if doc.stat().st_size < 20_000:
            continue
        blob = doc.read_bytes()
        if not blob.startswith(CFB):
            continue
        seen += 1
        if "WordDocument" not in streams(blob):
            print(f"🔴 양성 대조 실패 — 형제 .docx 가 있는 CFB 입력에서 이름 표지를 못 찾는다: {doc}")
            return False
        if seen >= 5:
            break
    if seen < 5:
        print(f"🔴 양성 대조 표본이 {seen}건뿐 — 대조 없이 '없음'을 적을 수 없다")
        return False
    print(f"  양성 대조: .doc {seen}건에서 WordDocument 바이트 표지 확인")
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="원장에 덧적는다 (기본: 재기만)")
    args = ap.parse_args()

    if not self_check():
        return 1

    gate = load_gate()
    # CONSUMED의 키는 파티션·계층의 쌍이다. 사용 코드가 있다고 선언된 항목에서
    # 아직 설명되지 않은 경로만 수집한다. 키를 별도로 복제하지 않는다.
    pending = sorted({rel for cell, consumed in gate.CONSUMED.items() if consumed
                      for rel in gate.collect(cell, unexplained_only=True)})
    try:
        budget, refusals = conversion_history()
    except (ValueError, OSError) as exc:
        print(f"[FAIL] 변환 기록 조회 실패: {exc}", file=sys.stderr)
        return 1
    print(f"  설명되지 않은 미변환 {len(pending):,}건 · 변환기가 적은 예산 초과 "
          f"{len(budget):,}건 · 변환기가 적은 실패 {len(refusals):,}건\n")

    rows, unclassified = [], []
    for rel in sorted(pending):
        verdict = classify(rel, budget, root=PROJECT_ROOT, refusals=refusals)
        if verdict is None:
            unclassified.append(rel)
            continue
        symptom, cause = verdict
        size = (PROJECT_ROOT / rel).stat().st_size
        rows.append((symptom, cause, rel, str(size)))

    tally: dict[str, int] = {}
    for symptom, _, _, _ in rows:
        key = symptom.split(" (")[0]
        tally[key] = tally.get(key, 0) + 1
    for key, n in sorted(tally.items(), key=lambda kv: -kv[1]):
        print(f"  {key:<40s} {n:>6,}")
    print(f"\n  적을 수 있음 {len(rows):,} · 분류되지 않음 {len(unclassified):,}")
    for rel in unclassified[:10]:
        print(f"    미분류: {rel}")

    if not args.write:
        print("\n(재기만 했다. 원장에 적으려면 --write)")
        return 0

    ledger = gate.LEDGER
    if any(any(c in cell for c in "\t\r\n\0") for row in rows for cell in row):
        raise ValueError("원장 항목에는 탭·줄바꿈·NUL을 사용할 수 없다")
    previous = ledger.read_text(encoding="utf-8") if ledger.exists() else ""
    if not previous:
        previous = "증상\t원인\t경로\t바이트\n"
    elif not previous.endswith("\n"):
        previous += "\n"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(ledger, previous + "".join("\t".join(row) + "\n" for row in rows))
    print(f"\n원장에 {len(rows):,}건 덧적음: {ledger.relative_to(PROJECT_ROOT)}")
    if unclassified:
        print(f"분류되지 않은 {len(unclassified):,}건은 적지 않았다 — 게이트는 그만큼 계속 붉다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
