#!/usr/bin/env python3
"""입력 ZIP과 압축 해제 산출물의 식별자를 비교한다.

비교 전에 URL 인코딩과 이름 앞뒤 공백을 정규화하고, 확장자는 대소문자를 구분하지
않는다. Phase-0의 ZIP별 디렉터리와 Phase-10 회의록의 직접 파일 산출을 모두
인정한다. 대응 산출물이 없는 후보는 실제 아카이브를 열어 다음 상태로 구분한다.

- 부분 잔여: 읽을 수 있는 항목이 있으나 산출물에 해당 식별자가 없다.
- 열 수 없음: ZIP과 현재 추출기의 대체 경로로 내용을 읽지 못했다.
- 내용 없음: 아카이브를 열었으나 항목이 없다.
- 회의 통째 미변환: 회의의 산출 디렉터리가 없거나 비어 있다.

부분 잔여는 실패로 처리한다. 열 수 없는 입력은 식별자와 사유를 함께 baseline에
저장하고, 어느 한쪽이 달라지면 실패한다. 내용이 없는 입력은 산출물이 없어도
허용한다. 회의 전체가 아직 처리되지 않은 경우는 별도 대기 목록으로 모두 출력하며
부분 잔여와 구분한다.

검사한 입력 ZIP이 0개이면 실패한다. `--freeze`도 빈 관측은 저장하지 않는다.

사용:
    python3 check_unextracted_inputs.py
    python3 check_unextracted_inputs.py --freeze
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path
from urllib.parse import unquote

PROJECT_ROOT = next(
    p for p in Path(__file__).resolve().parents if (p / ".git").exists()
)

# TSG_RAN 은 이 검사의 대상이 아니다 — 그 트리의 수집 범위는 별도로 확정된 결정이다.
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_json_atomic  # noqa: E402
import axis  # noqa: E402
import zip_names  # noqa: E402 — 항목 이름이 중앙 목록과 지역 머리에서 다른 zip 도 내용을 읽는다
import rar_archive  # noqa: E402 — 추출기가 7z 다음에 여는 RAR 경로와 같은 판정

#: 이 게이트가 판정하는 TSG. **사유**: Phase 산출이 아직 RAN 에만 놓여 있다.
#: 다른 TSG 의 산출이 놓이면 여기에 이름을 더한다 — WG 목록도 경로도 다시 적지 않는다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))


def corpus_meetings(wg):
    return axis.tree_path("corpus", wg=wg, doc_type="meetings")
BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "unextracted_inputs_baseline.json"

# 슬롯은 회의 디렉토리 바로 아래 한 마디와, Report 아래 한 마디까지 본다.
# (`Report/History` 와 오타판 `Report/Histroy` 가 실재한다.)
SLOTS = ["Docs", "Report", "Report/History", "Report/Histroy"]


def fold(name: str) -> str:
    """URL 인코딩을 해제하고 이름 앞뒤 공백을 제거한다."""
    return unquote(name).strip()


def zip_stems(slot_dir: Path) -> dict[str, Path]:
    """ZIP 확장자를 대소문자 구분 없이 찾아 {정규화한 stem: 경로}로 반환한다."""
    out: dict[str, Path] = {}
    if not slot_dir.is_dir():
        return out
    with os.scandir(slot_dir) as it:
        for e in it:
            if not e.is_file():
                continue
            p = Path(e.path)
            if p.suffix.lower() != ".zip":
                continue
            out.setdefault(fold(p.stem), p)
    return out


def has_content(path: Path) -> bool:
    """직접 파일 또는 하위 디렉터리에 1바이트 이상인 파일이 있는지 검사한다."""
    try:
        if path.is_file():
            return path.stat().st_size > 0
        for root, _dirs, files in os.walk(path):
            for name in files:
                try:
                    if os.path.getsize(os.path.join(root, name)) > 0:
                        return True
                except OSError:
                    continue
        return False
    except OSError:
        return False


def derived_keys(slot_dir: Path) -> set[str]:
    """산출 슬롯의 신원 집합. 디렉토리 이름과 파일 stem 을 모두 담는다 —
    추출기는 디렉토리를, 새-회의 파이프라인은 파일을 남긴다.

    파일이 없거나 모든 파일이 0바이트인 산출은 신원 집합에서 제외한다. 실패한 해제가
    목적지 디렉토리나 0바이트 파일만 남겼을 수 있으므로, 경로 존재 여부만으로 처리
    완료를 판정하지 않는다. has_content()가 0바이트보다 큰 파일을 확인한 항목만 센다.
    """
    keys: set[str] = set()
    if not slot_dir.is_dir():
        return keys
    with os.scandir(slot_dir) as it:
        for e in it:
            if not has_content(Path(e.path)):
                continue
            keys.add(fold(e.name))
            keys.add(fold(Path(e.name).stem))
    return keys


def entries_landed(path: Path, keys: set[str]) -> bool:
    """아카이브 항목이 모두 산출 슬롯에 있으면 평평하게 풀린 것이다.

    해제기는 아카이브 이름의 디렉토리를 만들지만 새-회의 파이프라인은 슬롯에 바로
    푼다. 그때 아카이브의 이름은 산출 어디에도 남지 않으므로 이름만으로 물으면,
    아카이브 안에 자기 이름과 같은 파일이 우연히 들어 있을 때만 통과한다 —
    판정이 남의 명명 습관에 걸린다. 이름이 없으면 항목으로 다시 묻는다.

    항목 이름은 확장자까지, 없으면 stem 으로 접어서 맞댄다. 파이프라인이 `.doc` 을
    `.docx` 로 바꾸어 남기므로 확장자만으로 물으면 변환된 자리가 부재로 보인다.

    항목이 0 이면 참을 돌려주지 않는다 — 그 자리는 '내용 없음' 으로 남아야 한다.
    열 수 없는 아카이브도 참이 아니다. 열지 못한 것을 풀렸다고 적으면 실패가
    성공한 산출물의 모습을 얻는다.
    """
    try:
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
    except Exception:
        return False
    if not names:
        return False
    return all(
        fold(Path(n).name) in keys or fold(Path(n).stem) in keys for n in names
    )


def scan(wg: str) -> tuple[list[str], list[tuple[str, int, int]], int]:
    """(부분 잔여 신원 목록, 미변환 회의 목록, 입력 신원 수)를 돌려준다.

    입력 수는 각 회의·슬롯에서 이름을 접은 뒤의 신원 수다. 산출에 이미 있거나
    미변환 backlog인 입력도 센다. 같은 신원으로 접히는 파일 수를 뜻하지 않는다.
    """
    leftover: list[str] = []
    unconverted: list[tuple[str, int, int]] = []
    scanned = 0
    src_root, drv_root = corpus_meetings(wg) / "source", corpus_meetings(wg) / "derived"
    if not src_root.is_dir():
        return leftover, unconverted, scanned

    for mtg in sorted(p.name for p in src_root.iterdir() if p.is_dir()):
        for slot in SLOTS:
            zips = zip_stems(src_root / mtg / slot)
            scanned += len(zips)
            if not zips:
                continue
            drv = drv_root / mtg / slot
            keys = derived_keys(drv)
            missing = sorted(k for k in zips if k not in keys)
            missing = [k for k in missing if not entries_landed(zips[k], keys)]
            if not missing:
                continue
            if not keys:
                # 산출 슬롯이 없거나 비었다 — 아직 처리되지 않은 회의.
                unconverted.append((f"{mtg}/{slot}", len(missing), len(zips)))
            else:
                leftover.extend(f"{mtg}/{slot}/{k}" for k in missing)
    return leftover, unconverted, scanned


def content_face(src, budget: int) -> str:
    """아카이브 안에 실을 내용이 있는가 — 중첩 아카이브는 뚫고 들어가서 묻는다.

    상류는 기고를 zip 안의 zip 으로 올리기도 한다. 한 겹만 보면 안쪽이 빈
    아카이브인 자리가 "22바이트짜리 내용" 으로 보여, 판정이 내용이 아니라
    남이 몇 겹으로 쌌는지에 걸린다. 겹수는 우리가 묻는 사실이 아니다.

    내려갈 때 예산으로 그 항목의 압축 크기를 넘긴다 — 항목의 압축 바이트는
    자기를 담은 것 안에 실제로 들어 있으므로 언제나 더 작다. 예산이 단조
    감소하니 재귀는 스스로 멈추고, 임의의 깊이 상한을 두지 않아도 된다.

    얼굴: 있음 · 빈zip · 빈항목 · 암호화 · 깨짐.
    """
    try:
        with zipfile.ZipFile(src) as z:
            infos = [i for i in z.infolist() if not i.filename.endswith("/")]
            if not infos:
                return "빈zip"
            encrypted = False
            for i in infos:
                if i.file_size == 0:
                    continue
                if i.flag_bits & 0x1:
                    # 암호가 걸린 항목은 어떤 해제기로도 열리지 않는다. "내용 있는데
                    # 풀리지 않았다" 로 적으면 다시 풀면 고쳐질 것처럼 보인다.
                    encrypted = True
                    continue
                if i.filename.lower().endswith(".zip") and i.compress_size < budget:
                    inner = content_face(io.BytesIO(z.read(i)), i.compress_size)
                    if inner in ("빈zip", "빈항목"):
                        continue
                    # 열지 못한 안쪽을 비었다고 적지 않는다 — 모르는 것은 있음 쪽으로
                    # 남겨 붉게 드러나게 한다.
                    return "있음"
                return "있음"
            return "암호화" if encrypted else "빈항목"
    except Exception:
        return "깨짐"


def archive_reads(path: Path) -> bool:
    """추출기가 이 아카이브를 풀 수 있는가 — 항목을 끝까지 읽어 CRC 를 맞춰 본다.

    목록이 열린다고 내용이 읽히는 것은 아니다. 끝이 잘린 zip 안에 같은 zip 의 앞부분이
    한 벌 더 들어 있으면 zipfile 은 안쪽 한 벌의 중앙 목록을 찾아 항목을 내놓지만, 항목을
    읽으면 지역 머리가 맞지 않아 멈춘다. 회의 추출기는 zipfile 이 멈추면 7z 로 한 번 더
    풀고, 7z 도 종료코드 0 이 아니면 부분 산출을 지운다. 여기서도 같은 두 도구로 묻는다.
    """
    try:
        with zipfile.ZipFile(path) as z:
            if zip_names.testzip(z) is None:
                return True
    except (zipfile.BadZipFile, NotImplementedError, zlib.error, EOFError, RuntimeError, ValueError):
        pass
    try:
        cp = subprocess.run(["7z", "t", "-p-", "--", str(path)], capture_output=True, timeout=600)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return cp.returncode == 0


def probe(wg: str, ident: str) -> str:
    """부분 잔여 하나를 열어 본다 — 빈 파일과 깨진 파일은 다른 사실이다."""
    rel, stem = ident.rsplit("/", 1)
    p = zip_stems(corpus_meetings(wg) / "source" / rel).get(stem)
    if p is None:
        return "사라짐"
    size = p.stat().st_size
    if size == 0:
        return "0바이트"
    with p.open("rb") as handle:
        head = handle.read(8)
    if head[:2] != b"PK":
        # 확장자가 `.zip` 이어도 내용은 다른 포맷일 수 있다(RAR 로 압축해 올린 기고 등).
        # "깨짐" 과 한 칸에 담으면 재수집으로 고칠 것과 다른 해제기가 필요한 것이 섞인다.
        kind = {b"Rar!": "RAR", b"7z\xbc\xaf": "7z"}.get(head[:4], "비zip:" + head[:4].hex())
        # 추출기는 7z 가 못 푼 RAR 를 libarchive 로 한 번 더 연다. 그 경로로 읽히는 RAR 가
        # 산출에 없으면 다시 풀어 고칠 자리이므로 "열 수 없음" 으로 얼리지 않는다.
        if kind == "RAR" and rar_archive.reads(p):
            return "미해제"
        return kind
    face = content_face(p, size)
    if face == "있음" and not archive_reads(p):
        return "깨짐"
    return "미해제" if face == "있음" else face


def load_baseline() -> dict[str, dict[str, str]]:
    """동결한 WG·신원·사유 구조를 확인하고 중복 키를 거절한다."""
    def unique_object(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"baseline 중복 키: {key}")
            out[key] = value
        return out

    data = json.loads(BASELINE.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(data, dict) or not isinstance(data.get("leftover"), dict):
        raise ValueError("baseline leftover는 WG별 객체여야 한다")
    known = data["leftover"]
    if set(known) - set(WGS):
        raise ValueError("baseline WG 집합이 검사 범위와 다르다")
    for wg, records in known.items():
        if not isinstance(records, dict) or any(
            not ident.strip() or not isinstance(reason, str) or not reason.strip()
            for ident, reason in records.items()
        ):
            raise ValueError(f"baseline 신원·사유는 비어 있지 않은 문자열이어야 한다: {wg}")
    return known


def _run(freeze: bool) -> int:
    # 열려서 항목이 나오는 아카이브만이 산출에 신원을 기여한다. 나머지 얼굴은
    # 결함(열 수 없음)이거나 정상(내용 없음)이며, 셋을 한 칸에 담으면 안 된다.
    BENIGN = ("빈zip", "빈항목")
    REAL = "미해제"

    observed: dict[str, dict[str, str]] = {}
    benign_total = 0
    backlog_total = 0
    scanned_total = 0

    for wg in WGS:
        leftover, unconverted, scanned = scan(wg)
        scanned_total += scanned
        faces: dict[str, str] = {}
        benign = 0
        for ident in leftover:
            face = probe(wg, ident)
            if face in BENIGN:
                benign += 1
                continue
            faces[ident] = face
        if faces:
            observed[wg] = faces
        benign_total += benign

        n = sum(m for _, m, _ in unconverted)
        backlog_total += n
        if unconverted:
            print(f"[{wg}] 미변환 회의 {len(unconverted)} · zip {n:,}")
            for name, m, tot in unconverted:
                print(f"   {name}: {m:,}/{tot:,}")

        tally: dict[str, int] = {}
        for face in faces.values():
            tally[face] = tally.get(face, 0) + 1
        real = tally.get(REAL, 0)
        print(f"[{wg}] 부분 잔여 {real} · 열 수 없음 {len(faces) - real}"
              + (f" · {tally}" if tally else "")
              + (f" · 내용 없음 {benign}" if benign else ""))

    print(f"\n검사한 입력 zip 신원 {scanned_total:,}건")
    if scanned_total == 0:
        print("🔴 검사한 입력 zip 신원이 0 — 검사·동결할 관측이 없다")
        return 1

    if freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, {"leftover": observed})
        print(f"\n동결: {BASELINE.relative_to(PROJECT_ROOT)} — "
              f"신원 {sum(len(v) for v in observed.values())}건(사유 포함)")
        return 0

    if not BASELINE.exists():
        print(f"\n🔴 baseline 이 없다: {BASELINE.relative_to(PROJECT_ROOT)} — --freeze 로 먼저 얼릴 것")
        return 1

    base = load_baseline()
    drift = 0
    for wg in sorted(set(base) | set(observed)):
        b, o = base.get(wg, {}), observed.get(wg, {})
        added, gone = sorted(set(o) - set(b)), sorted(set(b) - set(o))
        # 신원이 그대로여도 사유가 달라지면 상류가 바뀐 것이다 — 같은 자리를 다른
        # 이유로 못 푸는 것과 원래 이유로 못 푸는 것은 같은 사실이 아니다.
        changed = sorted(k for k in set(b) & set(o) if b[k] != o[k])
        if added:
            print(f"🔴 [{wg}] baseline 에 없던 잔여 {len(added)}: "
                  + ", ".join(f"{k}({o[k]})" for k in added[:5]) + (" …" if len(added) > 5 else ""))
            drift += 1
        if gone:
            print(f"🔴 [{wg}] baseline 에 있던 잔여가 사라짐 {len(gone)}: {', '.join(gone[:5])}"
                  + (" …" if len(gone) > 5 else "")
                  + " — 풀었다면 --freeze 로 다시 얼릴 것")
            drift += 1
        if changed:
            print(f"🔴 [{wg}] 사유가 바뀐 잔여 {len(changed)}: "
                  + ", ".join(f"{k} {b[k]}→{o[k]}" for k in changed[:5])
                  + (" …" if len(changed) > 5 else ""))
            drift += 1

    if drift:
        print(f"\n🔴 baseline 대비 표류 {drift}건")
        return 1

    print(f"\n✅ 잔여 {sum(len(v) for v in observed.values())}건이 baseline 과 신원·사유 모두 동일 "
          f"— 새 손실 없음 (미변환 backlog {backlog_total:,} zip 은 종료코드에 싣지 않는다)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--freeze", action="store_true", help="현 실측을 baseline 으로 동결")
    args = ap.parse_args()
    try:
        return _run(args.freeze)
    except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
        print(f"🔴 검사 또는 baseline 저장 실패: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
