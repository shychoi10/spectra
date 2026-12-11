#!/usr/bin/env python3
"""download_ts_releases.py — release별 TS/TR final 버전 수집 (release-aware 코퍼스)

각 3GPP spec에 대해 선택한 release의 final 버전을 수집한다(기본 Rel-15 이상).
release당 final 1개씩 보존하며 어떤 파일도 삭제하지 않는다(additive·resumable).
출력: data/corpus/tsg/RAN/formal/{TS|TR}/{WG}/source/{spec}/{release}/{file}.zip (+해제 doc/docx)
      + data/corpus/tsg/RAN/formal/{TS|TR}/{WG}/source/metadata/release_download_metadata.csv

Spec:     docs/tsg/build/improvement-plans/release-aware-redesign-plan.md §4 Stage 1 (D1=release별 final, 확정)
          + docs/tsg/build/improvement-plans/tr-release-aware-plan.md §3 Stage 1
Ontology: N/A (raw 수집 단계; release 축은 Stage 3 스키마에서 반영)
Cycle:    release-aware-redesign (RAN1 pilot) → tr-release-aware (선별 확장)
배경:     도입 전 최신판 하나만 보유하던 수집 방식을 release별로 확장한다.
          실패한 해제가 기존 원문을 덮지 않도록 임시 해제·검증 후 새 파일만 배타 게시한다.
          release별 final 수집으로 해소. version code = 3-char base-36 {major}{minor}{patch},
          첫 글자 major → Rel-{major} (f=15,g=16,h=17,i=18,j=19,k=20).
          기본 최소 release는 15이고, --specs 생략 시 선택 WG·문서 유형의 매핑 전체를 받는다.
사용:     python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN1 [--doc-type TS|TR] [--specs 38.214] [--min-release 15 --max-release 19 | --releases 17 19] [--dry-run]
          --releases는 각 선택 spec에 요청한 판이 모두 있는지 확인하며 누락을 실패로 기록한다.
          이 옵션은 원문 수집 도구에 적용한다. 전체 bootstrap의 범위 계약은 prepare_scope.py가 관리한다.
LLM 호출: 없음
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import requests


PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
# source의 동일 내용 파일은 하드링크로 inode를 공유할 수 있다.
# 기존 파일에 직접 쓰면 다른 링크의 내용도 바뀌므로 새 inode로 교체해 저장한다.
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "data-integrity"))
from source_slot import extractall_unshared, open_atomic, write_bytes_atomic
import zip_names  # noqa: E402 — source_slot과 같은 이름·CRC 해석
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
import axis  # noqa: E402
from source_http import describe_request_failure, describe_response_failure, source_headers  # noqa: E402
FTP_ARCHIVE = "https://www.3gpp.org/ftp/Specs/archive"
MAPPING_JSON = PROJECT_ROOT / "data" / "inventory" / "RAN" / "wg_spec_mapping.json"

SESSION = requests.Session()

META_FIELDS = ["spec", "release", "version", "version_code", "filename", "status", "size_kb", "timestamp"]
LAST_ZIP_LIST_RESULT: dict = {}


def load_wg_specs(wg: str, doc_type: str) -> list[str]:
    """wg_spec_mapping.json(SoT)에서 WG별 TS/TR 목록 로드."""
    with open(MAPPING_JSON, encoding="utf-8") as f:
        mapping = json.load(f)
    if (wg not in axis.wgs_in(("RAN",), include_plenary=True) or not isinstance(mapping, dict)
            or not isinstance(mapping.get(wg), dict) or not mapping[wg].get(doc_type)):
        raise ValueError(f"{wg} {doc_type} 목록이 WG 매핑에 없습니다")
    specs = mapping[wg][doc_type]
    if (not isinstance(specs, list) or not specs
            or any(not isinstance(spec, str) or not re.fullmatch(r"\d{2}\.\d{3}(?:-\d+)*", spec)
                   for spec in specs) or len(specs) != len(set(specs))):
        raise ValueError(f"{wg} {doc_type} 매핑은 서로 다른 규격 번호 목록이어야 합니다")
    return specs


def ftp_series(spec_number: str) -> str:
    """Spec 번호 → FTP 시리즈 경로 (38.xxx → 38_series)."""
    series = spec_number.split(".")[0]
    return f"{FTP_ARCHIVE}/{series}_series"


def extract_code(filename: str) -> str:
    """파일명에서 버전 코드 추출. 38214-fg0.zip→fg0, 38101-1-fg0.zip→fg0."""
    return filename.rsplit("-", 1)[-1].replace(".zip", "")


def decode_version(code: str) -> tuple[int, int, int] | None:
    """3GPP 3-char 버전 코드 → (major,minor,patch). 각 글자 base-36."""
    if len(code) != 3:
        return None
    try:
        return int(code[0], 36), int(code[1], 36), int(code[2], 36)
    except ValueError:
        return None


def fetch_zip_list(spec_number: str) -> list[str] | None:
    """최신 flat 수집과 같은 공식 목록 검증을 사용한다. 403/404를 부재로 추정하지 않는다.

    버전 해석 함수는 이 모듈에 있고 archive 검증은 update_tr에 있으므로 실행 시에만 읽는다.
    None은 성공한 상위 목록의 부재, []는 접근/구조 오류다.
    """
    import update_tr as archive_audit
    LAST_ZIP_LIST_RESULT.clear()
    try:
        result = archive_audit.inspect_archive(spec_number)
        LAST_ZIP_LIST_RESULT.update(result)
        if result["availability"] == "absent_verified":
            print(f"  - {spec_number}: 현재 공식 archive 목록에 없음(HTML 근거 보존)")
            return None
        return result["version_zips"]
    except Exception as error:
        detail = describe_request_failure(error) if isinstance(error, requests.RequestException) else str(error)
        LAST_ZIP_LIST_RESULT.update(spec=spec_number, availability="failed", reason=detail)
        print(f"  ✗ {spec_number}: 공식 archive 확인 실패 — {detail}")
        return []


def select_release_finals(zips: list[str], min_release: int = 15,
                          max_release: int | None = None,
                          releases: list[int] | None = None) -> dict[int, dict]:
    """선택한 major마다 (minor,patch)가 가장 큰 판을 고른다."""
    requested = None if releases is None else set(releases)
    best: dict[int, tuple[int, int, str]] = {}
    for fn in zips:
        dec = decode_version(extract_code(fn))
        if dec is None:
            continue
        major, minor, patch = dec
        if ((requested is not None and major not in requested)
                or (requested is None and (major < min_release
                    or (max_release is not None and major > max_release)))):
            continue
        candidate = (minor, patch, fn)
        if major not in best or candidate > best[major]:
            best[major] = candidate
    return {
        major: {
            "release": f"Rel-{major}",
            "version": f"{major}.{minor}.{patch}",
            "code": extract_code(fn),
            "filename": fn,
        }
        for major, (minor, patch, fn) in sorted(best.items())
    }


def other_finals(dest_dir: Path, filename: str) -> list[str]:
    """같은 release 폴더에 이미 있는, 이 파일과 판 코드가 다른 같은 spec 의 판 zip 이름.

    이 수집기는 기존 판을 삭제하지 않는다. 기존 판 본문과 derived 변환본을
    함께 교체하는 처리는 Phase-11에서 담당한다. 같은 release 폴더에 새 판을 추가하면
    멀티파트 배포본의 body_parts가 두 판의 파일을 함께 선택할 수 있다.
    """
    prefix = filename[: -len(extract_code(filename) + ".zip")]
    code = extract_code(filename)
    if not dest_dir.is_dir():
        return []
    return sorted(
        z.name for z in dest_dir.glob(f"{prefix}*.zip")
        if z.name != filename
        and z.name[: -len(extract_code(z.name) + ".zip")] == prefix
        and extract_code(z.name) != code
        and decode_version(extract_code(z.name)) is not None
    )


def unusable_reason(zip_path: Path) -> str | None:
    """이미 있는 release zip 을 「이미 존재」로 건너뛰어도 되는지 본다. 쓸 수 있으면 None.

    본문(.doc/.docx)은 해제 뒤 derived 슬롯으로 옮겨 가기도 하므로 source 폴더의 해제본 유무는
    보지 않고 zip 자체만 본다. 고치지 않고 알리기만 한다(바이트를 지우거나 다시 받지 않는다).
    """
    if zip_path.stat().st_size == 0:
        return "0 byte"
    if not zipfile.is_zipfile(zip_path):
        return "zip 아님"
    try:
        with zipfile.ZipFile(zip_path) as zf:
            names = [member.filename for member in zip_names.members(zf)]
            if bad := zip_names.testzip(zf):
                return f"zip CRC 오류 ({bad})"
    except Exception as e:
        return f"zip 목록 읽기 실패 ({type(e).__name__})"
    if not any(n.lower().endswith((".doc", ".docx")) for n in names):
        return "본문(.doc/.docx) 없음"
    return None

def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download_release(spec_number: str, filename: str, dest_dir: Path) -> tuple[bool, int]:
    """단일 release zip 다운로드+해제 (삭제 없음). 반환 (성공, byte)."""
    root = ftp_series(spec_number)
    resp = None
    verified = LAST_ZIP_LIST_RESULT.get("spec") == spec_number and filename in LAST_ZIP_LIST_RESULT.get("download_urls", {})
    urls = ([LAST_ZIP_LIST_RESULT["download_urls"][filename]] if verified else
            [f"{root}/{spec_number}/{filename}", f"{root}/{spec_number}-1/{filename}"])
    SESSION.headers.update(source_headers())
    failure = ""
    for url in urls:
        try:
            resp = SESSION.get(url, timeout=180)
        except Exception as exc:
            detail = describe_request_failure(exc) if isinstance(exc, requests.RequestException) else str(exc)
            print(f"    ✗ 다운로드 실패: {detail}")
            return False, 0
        if resp.status_code != 200:
            failure = describe_response_failure(resp)
        if resp.status_code in (403, 404):
            resp = None
            continue
        break
    if resp is None or resp.status_code != 200:
        print(f"    ✗ 다운로드 실패: {filename} — {failure}")
        return False, 0
    if verified and resp.url.rstrip("/") != url.rstrip("/"):
        print("    ✗ 공식 목록의 ZIP URL과 응답 URL 불일치")
        return False, 0
    dest_dir.mkdir(parents=True, exist_ok=True)
    size = len(resp.content)
    published: list[tuple[Path, int, int, str]] = []
    created_dirs: list[tuple[Path, int, int]] = []
    try:
        with tempfile.TemporaryDirectory(prefix=".release-download-", dir=dest_dir) as tmp:
            stage = Path(tmp)
            zip_path = stage / filename
            if Path(filename).name != filename:
                raise ValueError("Release ZIP filename must be a direct child")
            write_bytes_atomic(zip_path, resp.content)
            if reason := unusable_reason(zip_path):
                raise ValueError(reason)
            unpacked = stage / "members"
            unpacked.mkdir()
            with zipfile.ZipFile(zip_path, "r") as zf:
                extractall_unshared(zf, unpacked)
            candidates = [(zip_path, dest_dir / filename)]
            candidates.extend((member, dest_dir / member.relative_to(unpacked))
                              for member in sorted(unpacked.rglob("*")) if member.is_file())
            planned: dict[Path, tuple[Path, str]] = {}
            for candidate, target in candidates:
                expected = _file_sha256(candidate)
                if target in planned:
                    raise ValueError(f"Release ZIP member collides with archive: {target}")
                for parent in (target, *target.parents):
                    if parent == dest_dir.parent:
                        break
                    if parent.is_symlink():
                        raise ValueError(f"Release destination is a symlink: {parent}")
                if target.exists():
                    if not target.is_file() or _file_sha256(target) != expected:
                        raise ValueError(f"Existing release file differs; preserved: {target}")
                    continue
                planned[target] = (candidate, expected)
            for target, (candidate, expected) in planned.items():
                missing = []
                parent = target.parent
                while not parent.exists():
                    missing.append(parent)
                    parent = parent.parent
                for parent in reversed(missing):
                    try:
                        parent.mkdir()
                    except FileExistsError:
                        pass
                    else:
                        identity = parent.stat()
                        created_dirs.append((parent, identity.st_dev, identity.st_ino))
                identity = candidate.stat()
                # Record the intended inode before link: a syscall can succeed
                # and then raise, including an asynchronous interruption.
                published.append((target, identity.st_dev, identity.st_ino, expected))
                os.link(candidate, target)
    except BaseException as e:
        for target, device, inode, expected in reversed(published):
            try:
                current = target.lstat()
                if (current.st_dev, current.st_ino) == (device, inode) and _file_sha256(target) == expected:
                    target.unlink()
                else:
                    print(f"    ! 동시 변경된 신규 파일 보존: {target}")
            except FileNotFoundError:
                pass
            except OSError as rollback_error:
                print(f"    ! 신규 파일 정리 확인 필요: {target}: {rollback_error}")
        for directory, device, inode in reversed(created_dirs):
            try:
                current = directory.lstat()
                if (current.st_dev, current.st_ino) == (device, inode):
                    directory.rmdir()
            except FileNotFoundError:
                pass
            except OSError as cleanup_error:
                print(f"    ! 새 디렉터리 보존/확인 필요: {directory}: {cleanup_error}")
        print(f"    ✗ 해제/게시 실패: {e}")
        if not isinstance(e, Exception):
            raise
        return False, size
    return True, size


# 폴더에 그 판이 있다는 것을 확인한 상태. 이 밖의 상태(실패 · 다른 판 있음 · 못 쓰는 zip)의 행은
# 아직 폴더에 없는 판 번호를 담으므로, 같은 (spec, release) 의 기존 행을 덮지 않는다.
# 읽는 쪽(TR release 적재기)은 status 를 보지 않고 version 을 쓴다.
ON_DISK_STATUSES = {"Downloaded", "Exists"}


def merge_metadata(meta_path: Path, new_rows: list[dict]) -> list[dict]:
    """기존 CSV와 (spec,release) 키로 병합(부분 실행 시 데이터 손실 방지)."""
    merged: dict[tuple[str, str], dict] = {}
    if meta_path.exists():
        with open(meta_path, newline="") as f:
            for row in csv.DictReader(f):
                merged[(row["spec"], row["release"])] = row
    for row in new_rows:
        key = (row["spec"], row["release"])
        if row["status"] in ON_DISK_STATUSES or key not in merged:
            merged[key] = row
    return [merged[k] for k in sorted(merged)]


def write_metadata(meta_path: Path, new_rows: list[dict]) -> int:
    """마지막 행까지 쓰기에 성공한 CSV만 게시한다. 새 inode로 교체해 이전 CSV의 하드링크 경로를 보존한다."""
    rows = merge_metadata(meta_path, new_rows)
    with open_atomic(meta_path, "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=META_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """선택 조건을 네트워크 접근과 산출 파일 쓰기 전에 검증한다."""
    parser = argparse.ArgumentParser(description="release별 TS/TR final 버전 수집", allow_abbrev=False)
    parser.add_argument("--wg", required=True)
    parser.add_argument("--doc-type", choices=["TS", "TR"], default="TS")
    parser.add_argument("--specs", nargs="+", default=None,
                        help="선택 WG·문서 유형 매핑에 있는 규격 번호")
    parser.add_argument("--min-release", type=int, help="수집 최소 release major (생략 시 15)")
    parser.add_argument("--max-release", type=int, help="수집 최대 release major (생략 시 상한 없음)")
    parser.add_argument("--releases", type=int, nargs="+",
                        help="정확한 release major 목록. 각 선택 spec에 요청한 release가 모두 있어야 한다")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.releases is not None and (args.min_release is not None or args.max_release is not None):
        parser.error("--releases는 --min-release·--max-release와 함께 사용하지 않습니다")
    if args.releases is not None and len(args.releases) != len(set(args.releases)):
        parser.error("--releases에 같은 release를 두 번 지정했습니다")
    numbers = (args.releases or []) + [n for n in (args.min_release, args.max_release) if n is not None]
    if any(not 1 <= number <= 35 for number in numbers):
        parser.error("release major는 현재 3글자 base-36 판 코드가 표현하는 1~35에서 지정합니다")
    args.min_release = 15 if args.min_release is None else args.min_release
    if args.max_release is not None and args.min_release > args.max_release:
        parser.error("--min-release가 --max-release보다 큽니다")
    try:
        mapped = load_wg_specs(args.wg, args.doc_type)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if args.specs is not None and (len(args.specs) != len(set(args.specs)) or not set(args.specs) <= set(mapped)):
        parser.error("--specs는 선택 WG·문서 유형 매핑에 있는 서로 다른 규격 번호여야 합니다")
    args.specs = mapped if args.specs is None else args.specs
    args.mapped_specs = mapped
    if args.releases is not None:
        args.releases = sorted(args.releases)
    return args


def selection_contract(args: argparse.Namespace) -> dict:
    """수집 조건을 사전으로 반환한다. specs는 옵션 나열 순서와 무관하도록 정렬한다."""
    return {"wg": args.wg, "doc_type": args.doc_type, "specs": sorted(args.specs),
            "min_release": None if args.releases is not None else args.min_release,
            "max_release": args.max_release, "releases": args.releases,
            "dry_run": args.dry_run}


def selection_receipt_path(root: Path, stem: str, contract: dict, *, full: bool) -> Path:
    """기본 전체 수집 기록과 선택 조건별 실행 기록에 서로 다른 이름을 준다."""
    if not full:
        raw = json.dumps(contract, sort_keys=True, separators=(",", ":")).encode("utf-8")
        stem += "-selection-" + hashlib.sha256(raw).hexdigest()
    return root / "logs/common/bootstrap/inputs" / (stem + ".json")


def release_receipt_path(args: argparse.Namespace) -> Path:
    """전체 LIVE 수집과 선별 수집·목록 점검의 검증 기록에 서로 다른 경로를 사용한다."""
    full = (set(args.specs) == set(args.mapped_specs) and args.min_release == 15
            and args.max_release is None and args.releases is None and not args.dry_run)
    return selection_receipt_path(PROJECT_ROOT, f"spec-archive-{args.doc_type}-{args.wg}",
                                  selection_contract(args), full=full)


def main() -> None:
    args = parse_args()
    specs = args.specs
    import update_tr as archive_audit
    archive_audit.ARCHIVE_CACHE.clear()
    receipt_path = release_receipt_path(args)
    report = {"schema": 1, "kind": "release-archive", "wg": args.wg, "doc_type": args.doc_type,
              "selected_specs": specs, "mapping_sha256": hashlib.sha256(MAPPING_JSON.read_bytes()).hexdigest(),
              "dry_run": args.dry_run,
              "selection": {"min_release": None if args.releases is not None else args.min_release,
                            "max_release": args.max_release, "releases": args.releases},
              "receipt_path": receipt_path.relative_to(PROJECT_ROOT).as_posix(),
              "started_at": datetime.now(timezone.utc).isoformat(), "status": "in_progress", "specs": []}
    wg_dir = axis.tree_path("corpus", wg=args.wg, doc_type=args.doc_type,
                            slot="source", root=PROJECT_ROOT)

    print("=" * 64)
    selected = (", ".join(f"Rel-{major}" for major in args.releases) if args.releases is not None
                else f"Rel-{args.min_release}~{args.max_release if args.max_release is not None else '상한 없음'}")
    print(f"release별 {args.doc_type} final 수집 — {args.wg} | {selected} | {'DRY-RUN' if args.dry_run else 'LIVE'}")
    print(f"대상 {len(specs)} spec | {datetime.now():%Y-%m-%d %H:%M:%S}")
    print(f"수집 검증 기록: {receipt_path.relative_to(PROJECT_ROOT).as_posix()}")
    print("=" * 64)

    tot_dl = tot_skip = tot_fail = tot_files = tot_unpub = 0
    new_rows: list[dict] = []
    for spec in specs:
        print(f"\n{spec}:")
        zips = fetch_zip_list(spec)
        result = dict(LAST_ZIP_LIST_RESULT)
        report["specs"].append(result)
        write_bytes_atomic(receipt_path, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
        if zips is None:
            tot_unpub += 1
            if args.releases is not None:
                result["missing_requested_releases"] = args.releases
                tot_fail += 1
            continue
        if not zips:
            tot_fail += 1
            continue
        finals = select_release_finals(zips, args.min_release, args.max_release, args.releases)
        result["selected_release_finals"] = list(finals.values())
        missing = sorted(set(args.releases or []) - set(finals))
        if missing:
            result["missing_requested_releases"] = missing
            print(f"  ! 요청한 release가 공식 목록에 없음: {', '.join(f'Rel-{major}' for major in missing)}")
            tot_fail += 1
            continue
        if not finals:
            result["no_matching_release"] = True
            print(f"  (선택한 release의 판 없음, 전체 {len(zips)} zip)")
            continue
        print("  " + ", ".join(f"{v['release']}={v['code']}(V{v['version']})" for _, v in sorted(finals.items())))
        for major, info in sorted(finals.items()):
            tot_files += 1
            rel_dir = wg_dir / spec / info["release"]
            target = rel_dir / info["filename"]
            ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if target.exists() and (bad := unusable_reason(target)):
                print(f"    ! {info['release']} {info['filename']} — 이미 있는 zip 을 쓸 수 없다({bad}). 지우거나 다시 받지 않는다")
                tot_fail += 1
                status, size = "ExistsUnusable", target.stat().st_size
            elif target.exists():
                print(f"    = {info['release']} {info['filename']} (이미 존재, skip)")
                tot_skip += 1
                status, size = "Exists", target.stat().st_size
            elif others := other_finals(rel_dir, info["filename"]):
                print(f"    ! {info['release']} {info['filename']} — 다른 판 {len(others)}개가 이미 있다. 판 교체는 Phase-11 에서 한다")
                tot_fail += 1
                status, size = "OtherFinalPresent", 0
            elif args.dry_run:
                print(f"    → {info['release']} {info['filename']} [DRY-RUN]")
                status, size = "DryRun", 0
            else:
                ok, size = download_release(spec, info["filename"], rel_dir)
                if ok:
                    print(f"    ✓ {info['release']} {info['filename']} ({size // 1024} KB)")
                    tot_dl += 1
                    status = "Downloaded"
                else:
                    tot_fail += 1
                    status = "Failed"
            new_rows.append({
                "spec": spec, "release": info["release"], "version": info["version"],
                "version_code": info["code"], "filename": info["filename"],
                "status": status, "size_kb": (size // 1024) if size else 0, "timestamp": ts,
            })

    if not args.dry_run and new_rows:
        meta_path = wg_dir / "metadata/release_download_metadata.csv"
        count = write_metadata(meta_path, new_rows)
        print(f"\n메타 기록: {meta_path} ({count} rows)")

    print(f"\n{'=' * 64}")
    print(f"결과: 다운로드 {tot_dl}, skip {tot_skip}, 공식 archive 부재 {tot_unpub}, 실패 {tot_fail} | 총 release-file {tot_files}")
    print("=" * 64)
    report.update(status="failed" if tot_fail else ("dry_run" if args.dry_run else "complete"),
                  completed_at=datetime.now(timezone.utc).isoformat(),
                  counts={"downloaded": tot_dl, "existing": tot_skip, "absent_verified": tot_unpub, "failed": tot_fail})
    write_bytes_atomic(receipt_path, (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
    if tot_fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
