#!/usr/bin/env python3
"""transform_ts_doc_to_docx.py — Release별 TS DOC 파일을 derived의 DOCX로 변환한다.

`download_ts_releases.py`로 수집한 구형 Word `.doc` 파일을 LibreOffice의
headless 모드로 변환한다. 원본은 `source`에 유지하고, 같은 상대 경로의
`derived` 디렉토리에 DOCX를 저장한다. 내용이 이미 유효한 OOXML이면
재인코딩 없이 원본 바이트를 보존한다. 파서는 `ts_release_slots.release_docx`로
source의 배포 문서와 derived의 변환 문서를 함께 선택한다.

Spec:     docs/tsg/build/improvement-plans/release-aware-redesign-plan.md §4 Stage 4 (DOC→DOCX 인계)
Ontology: 해당 없음. 파서 입력 형식을 변환하는 단계다.
Cycle:    RAN1에서 도입한 Release별 수집·변환 경로를 5개 WG에 적용한다.
배경:     기존 개발 기록의 DOC 대상은 57건(RAN3 41/RAN5 10/RAN1 5/RAN2 1)이었다.
          현재 대상 수는 선택 WG의 source/derived 파일을 조회해 계산한다.
          병렬 변환은 프로세스별 UserInstallation으로 프로파일 잠금 충돌을 피한다.
          임시 출력의 검사를 통과한 DOCX를 기존 최종 파일을 보존하며 게시한다.
사용:     python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN3 [--workers 4]
          python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --all
LLM 호출: 없음
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(Path(__file__).parent))
from ts_release_slots import twin_slot  # noqa: E402
from native_word_conversion import validate_docx  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
from bootstrap.process_stream import stop_process_group  # noqa: E402

WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]

# 변환 제한 시간은 환경변수로 지정한다. 기존 개발 기록에서는 851KB 문서가
# 300초를 넘기고, 1.77MB/4.95MB 문서는 각각 127초/37초가 걸렸다.
# 따라서 파일 크기를 제한 시간의 기준으로 삼지 않고, 기본 600초를 실행별로 조정한다.
CONVERT_TIMEOUT_SEC = int(os.environ.get("SPECTRA_DOC_CONVERT_TIMEOUT", "600"))


def is_ooxml(path: Path) -> bool:
    """확장자와 관계없이 ZIP 서명과 validate_docx 검사를 통과하면 True를 반환한다."""
    try:
        with path.open("rb") as fh:
            if fh.read(2) != b"PK":
                return False
        validate_docx(path)
        return True
    except (OSError, zipfile.BadZipFile, ValueError, ET.ParseError):
        return False


def output_path(doc_path: Path) -> Path:
    """source 입력과 같은 상대 경로의 derived에 소문자 .docx 출력 경로를 만든다."""
    twin = twin_slot(doc_path.parent)
    assert twin is not None, f"슬롯이 없는 경로: {doc_path}"
    return twin / f"{doc_path.stem}.docx"


def find_doc_files(wg: str) -> list[Path]:
    """선택 WG의 Release 폴더에서 변환이 필요한 DOC 파일을 반환한다.

    확장자를 제외한 파일명이 같은 유효 DOCX가 source나 derived에 있으면 제외한다.
    확장자의 대소문자는 구분하지 않으며, 디렉토리는 파일 후보에 포함하지 않는다.
    두 슬롯의 DOCX 목록은 현재 Release 폴더별로 한 번씩 조회한다.
    """
    base = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "TS" / wg / "source"
    out: list[Path] = []
    current_directory: Path | None = None
    counterparts: dict[str, list[Path]] = {}
    for doc in sorted(base.glob("*/Rel-*/*")):
        if not doc.is_file() or doc.suffix.lower() != ".doc":
            continue
        if doc.parent != current_directory:
            current_directory = doc.parent
            counterparts = {}
            for directory in (doc.parent, twin_slot(doc.parent)):
                if directory is None or not directory.is_dir():
                    continue
                for candidate in directory.iterdir():
                    if candidate.is_file() and candidate.suffix.lower() == ".docx":
                        counterparts.setdefault(candidate.stem, []).append(candidate)
        if any(is_ooxml(candidate) for candidate in counterparts.get(doc.stem, [])):
            continue
        out.append(doc)
    return out


def convert_one(doc_path_str: str) -> dict:
    """DOC 한 개를 검사한 DOCX로 게시하고 상태를 반환한다. 변환 프로파일은 따로 생성한다."""
    doc_path = Path(doc_path_str)
    out_docx = output_path(doc_path)
    if out_docx.exists() or out_docx.is_symlink():
        if is_ooxml(out_docx):
            return {"doc": doc_path_str, "status": "skip"}
        return {"doc": doc_path_str, "status": "fail",
                "msg": "Existing derived output is not valid DOCX; preserved for review"}
    out_docx.parent.mkdir(parents=True, exist_ok=True)

    # 출력 디렉토리의 임시 폴더에서 검사한 뒤 hard link로 새 파일을 게시한다.
    # 최종 경로에 다른 파일이 먼저 생기면 FileExistsError로 중단해 기존 파일을 보존한다.
    try:
        with tempfile.TemporaryDirectory(prefix=".ts-docx-", dir=out_docx.parent) as tmp:
            directory = Path(tmp)
            candidate = directory / out_docx.name
            # 유효 OOXML의 확장자만 .doc인 경우 원본 바이트를 그대로 복사하거나 연결한다.
            if is_ooxml(doc_path):
                try:
                    os.link(doc_path, candidate)
                except OSError:
                    shutil.copy2(doc_path, candidate)
                if not is_ooxml(candidate):
                    return {"doc": doc_path_str, "status": "fail",
                            "msg": "Copied source is not valid DOCX"}
                os.link(candidate, out_docx)
                return {"doc": doc_path_str, "status": "ok", "named_only": True}

            profile = (directory / "profile").as_uri()
            cmd = [
                "soffice", "--headless", f"-env:UserInstallation={profile}",
                "--convert-to", "docx", "--outdir", str(directory), str(doc_path),
            ]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, preexec_fn=os.setsid)
            try:
                _, stderr = proc.communicate(timeout=CONVERT_TIMEOUT_SEC)
            except subprocess.TimeoutExpired:
                stop_process_group(proc)
                return {"doc": doc_path_str, "status": "timeout"}
            except BaseException:
                stop_process_group(proc)
                raise
            if proc.returncode == 0 and is_ooxml(candidate):
                os.link(candidate, out_docx)
                return {"doc": doc_path_str, "status": "ok"}
            return {"doc": doc_path_str, "status": "fail", "msg": (stderr or "").strip()[:120]}
    except Exception as e:
        return {"doc": doc_path_str, "status": "error", "msg": str(e)}


def run_wg(wg: str, workers: int) -> tuple[int, int, int, int]:
    docs = find_doc_files(wg)
    print(f"\n[{wg}] 변환 대상 .doc: {len(docs)}건")
    if not docs:
        return 0, 0, 0, 0
    ok = skip = fail = 0
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(convert_one, str(d)): d for d in docs}
        for fut in as_completed(futs):
            r = fut.result()
            name = Path(r["doc"]).name
            if r["status"] == "ok":
                ok += 1; print(f"  ✓ {name}")
            elif r["status"] == "skip":
                skip += 1
            else:
                fail += 1
                print(f"  ✗ {name} [{r['status']}] {r.get('msg', '')}")
    print(f"[{wg}] ok={ok} skip={skip} fail={fail}")
    return len(docs), ok, skip, fail


def main() -> None:
    parser = argparse.ArgumentParser(description="release 레이아웃 TS .doc → .docx")
    parser.add_argument("--wg", choices=WGS)
    parser.add_argument("--all", action="store_true", help="5 WG 전체")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if not args.wg and not args.all:
        parser.error("--wg RAN{N} 또는 --all 필요")

    targets = WGS if args.all else [args.wg]
    print("=" * 60)
    print(f"TS DOC→DOCX 변환 — {', '.join(targets)} | workers={args.workers}")
    print("=" * 60)
    tot = tok = tskip = tfail = 0
    for wg in targets:
        n, ok, skip, fail = run_wg(wg, args.workers)
        tot += n; tok += ok; tskip += skip; tfail += fail
    print("\n" + "=" * 60)
    print(f"총계: 대상 {tot} | 변환 {tok} | skip {tskip} | 실패 {tfail}")
    print("=" * 60)
    if tfail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
