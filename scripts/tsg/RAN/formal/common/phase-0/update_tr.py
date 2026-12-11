#!/usr/bin/env python3
"""
TR 최신 버전 다운로드 (전 WG 공통)

3GPP FTP에서 각 WG의 대상 TR 최신 ZIP을 다운로드하고,
data/corpus/tsg/RAN/formal/TR/{WG}/source/ 에 배치.

WG-Spec 매핑은 data/inventory/RAN/wg_spec_mapping.json 참조.
전체 LIVE 수집은 tr-download-{WG}.json에 기록하며, --specs 부분 선택과 --dry-run은
선택 조건 SHA가 붙은 별도 검증 기록에 기록한다. 콘솔에 실제 검증 기록 경로를 표시한다.
부분 선택은 원문 수집 범위다. bootstrap의 TR 입력 검증에는 매핑 전체의 수집 기록을 사용한다.

Usage:
    # RAN2 TR 다운로드
    python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN2

    # dry-run (스캔만)
    python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN4 --dry-run

    # 특정 TR만
    python3 scripts/tsg/RAN/formal/common/phase-0/update_tr.py --wg RAN3 --specs 38.801 38.821
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup


PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
# source의 동일 내용 파일은 하드링크로 inode를 공유할 수 있다.
# 기존 경로에 직접 쓰면 다른 링크의 내용도 바뀌므로, 새 inode로 교체해 저장한다.
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "data-integrity"))
from source_slot import extractall_unshared, write_bytes_atomic
# 버전 코드 해석은 release 별 수집기와 한 곳에서 정한다. 코드가 3글자 base-36 이 아닌 이름
# (`38903-j20_attachments.zip` 등)은 판이 아니므로 최신판 후보에서 빠진다.
from download_ts_releases import decode_version, extract_code, selection_receipt_path
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
import axis
from source_http import describe_request_failure, describe_response_failure, source_headers

FTP_ARCHIVE = "https://www.3gpp.org/ftp/Specs/archive"
MAPPING_JSON = PROJECT_ROOT / "data" / "inventory" / "RAN" / "wg_spec_mapping.json"

SESSION = requests.Session()


def _load_wg_tr_specs() -> dict[str, list[str]]:
    """JSON에서 WG별 TR 목록 로드. JSON 없으면 에러."""
    if not MAPPING_JSON.exists():
        print(f"[ERROR] WG-Spec 매핑 파일이 없습니다: {MAPPING_JSON}")
        print("  먼저 3GPP List_of_Specifications에서 매핑을 생성하세요.")
        raise SystemExit(1)
    with open(MAPPING_JSON) as f:
        mapping = json.load(f)
    return {wg: data["TR"] for wg, data in mapping.items() if data.get("TR")}


def _get_ftp_series(spec_number: str) -> str:
    """Spec 번호에서 FTP 시리즈 경로 결정."""
    series = spec_number.split(".")[0]
    return f"{FTP_ARCHIVE}/{series}_series"


# 원문이 현재 공식 archive 목록에 없다는 판정이며 과거 발행 이력을 추정하지 않는다.
UNPUBLISHED = "<unpublished>"
LAST_SPEC_RESULT: dict = {}
ARCHIVE_CACHE: dict = {}
HTTP_HISTORY: list[dict] = []


def _atomic_json(path: Path, value: dict) -> None:
    write_bytes_atomic(path, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def http_receipt(url: str) -> tuple[requests.Response, dict]:
    """TLS 검증을 유지하며 받은 실제 HTTP 본문을 본문 SHA를 파일명으로 쓰는 검증 기록으로 남긴다."""
    SESSION.headers.update(source_headers())
    response = SESSION.get(url, timeout=60)
    raw = response.content
    sha256 = hashlib.sha256(raw).hexdigest()
    path = PROJECT_ROOT / "logs/common/bootstrap/inputs/tr-http" / f"{sha256}.html"
    if path.exists() and path.read_bytes() != raw:
        raise ValueError("TR HTTP content-address 충돌")
    if not path.exists():
        write_bytes_atomic(path, raw)
    receipt = {"url": url, "response_url": response.url, "http_status": response.status_code,
               "retrieved_at": datetime.now(timezone.utc).isoformat(), "sha256": sha256,
               "size_bytes": len(raw), "raw_html": path.relative_to(PROJECT_ROOT).as_posix(),
               "tls_ca_bundle": os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("CURL_CA_BUNDLE") or "requests-default"}
    key = hashlib.sha256(url.encode("utf-8")).hexdigest()
    _atomic_json(path.parent / f"{key}-{sha256}.json", receipt)
    HTTP_HISTORY.append(receipt)
    if response.url.rstrip("/") != url.rstrip("/"):
        raise ValueError("공식 archive 요청 URL과 응답 URL이 다름")
    return response, receipt


def parse_archive_listing(html: str, url: str) -> dict[str, str]:
    """공식 디렉터리 표 전체와 직접 자식 링크만 읽는다. 로그인·403·절단·구조변경은 거절한다."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != "www.3gpp.org" or not parsed.path.startswith("/ftp/Specs/archive/"):
        raise ValueError("3GPP 공식 archive URL이 아님")
    soup = BeautifulSoup(html, "html.parser")
    expected_title = "Directory Listing " + parsed.path.rstrip("/") + "/"
    if not soup.title or soup.title.get_text(strip=True) != expected_title:
        raise ValueError("공식 archive 디렉터리 표지 불일치")
    if "</html>" not in html.lower() or "</table>" not in html.lower():
        raise ValueError("공식 archive HTML이 절단됨")
    tables = [table for table in soup.find_all("table")
              if {"name", "date", "size"} <= {urlparse(a.get("href", "")).query.removeprefix("sortby=")
                                               for a in table.select("th a[href]")}]
    if len(tables) != 1:
        raise ValueError("공식 archive 전체 목록 표 구조 변경")
    base = url.rstrip("/") + "/"
    entries = {}
    for a in tables[0].select("td a[href]"):
        target = urljoin(base, a["href"])
        child = urlparse(target)
        if child.scheme != "https" or child.netloc != parsed.netloc or child.query or child.fragment:
            continue
        parent, _, name = unquote(child.path.rstrip("/")).rpartition("/")
        if parent != parsed.path.rstrip("/") or not name:
            continue
        if a.get_text(strip=True) != name or name in entries:
            raise ValueError("공식 archive 직접 자식 표시명/중복 충돌")
        entries[name] = target.rstrip("/") + ("/" if not name.lower().endswith(".zip") else "")
    if not entries:
        raise ValueError("공식 archive 목록에 확인 가능한 직접 자식이 없음")
    return entries


def archive_listing(url: str) -> tuple[dict, dict]:
    if url not in ARCHIVE_CACHE:
        response, receipt = http_receipt(url)
        # 403/404는 미발행 증거가 아니다. 현재 존재 여부는 성공한 상위 목록에서만 확인한다.
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError("공식 archive 목록이 HTTP 200이 아님")
        entries = parse_archive_listing(response.text, url)
        ARCHIVE_CACHE[url] = (entries, receipt)
    return ARCHIVE_CACHE[url]


def inspect_archive(spec_number: str) -> dict:
    parent_url = _get_ftp_series(spec_number) + "/"
    entries, parent = archive_listing(parent_url)
    selected = spec_number if spec_number in entries else None
    if selected is None and "-" not in spec_number and spec_number + "-1" in entries:
        selected = spec_number + "-1"  # 기존 호환: 실제 목록에 있는 첫 part만 사용한다.
    if selected is None:
        if any(name.startswith(spec_number + "-") for name in entries):
            raise ValueError(f"{spec_number}: 분할 문서는 있으나 매핑의 정확한 part가 없음")
        return {"spec": spec_number, "availability": "absent_verified", "parent_listing": parent,
                "reason": "현재 공식 상위 archive 전체 목록에 정확한 규격/기존 호환 part가 없음"}
    files, listing = archive_listing(entries[selected])
    doc_id = selected.replace(".", "").replace("-", "").lower()
    names = [name for name in files if name.lower().endswith(".zip")
             and name.rsplit("-", 1)[0].replace(".", "").replace("-", "").lower() == doc_id
             and decode_version(extract_code(name)) is not None]
    latest = _latest_zip(names)
    if latest is None:
        raise ValueError(f"{spec_number}: 공식 디렉터리에 읽을 수 있는 본문 버전 ZIP 없음")
    return {"spec": spec_number, "availability": "available", "parent_listing": parent,
            "directory_listing": listing, "archive_directory": selected, "latest_zip": latest,
            "download_url": files[latest], "version_zips": sorted(names),
            "download_urls": {name: files[name] for name in names}}


def get_ftp_latest(spec_number: str) -> str | None:
    """성공한 공식 상위 목록으로 존재 여부를 확인한다. 접근 실패를 미발행으로 분류하지 않는다."""
    LAST_SPEC_RESULT.clear()
    start = len(HTTP_HISTORY)
    try:
        result = inspect_archive(spec_number)
        LAST_SPEC_RESULT.update(result)
        if result["availability"] == "absent_verified":
            print(f"  - {spec_number}: 현재 공식 archive 목록에 없음(상위 HTML 근거 보존)")
            return UNPUBLISHED
        return result["latest_zip"]
    except Exception as error:
        detail = describe_request_failure(error) if isinstance(error, requests.RequestException) else str(error)
        LAST_SPEC_RESULT.update(spec=spec_number, availability="failed", reason=detail,
                                http_receipts=HTTP_HISTORY[start:])
        print(f"  ✗ {spec_number}: FTP 확인 실패 — {detail}")
        return None


def _latest_zip(names) -> str | None:
    """버전 코드가 가장 큰 판의 zip 이름. 사전순 정렬은 `_attachments` 를 본문 뒤에 둬서 쓰지 않는다."""
    versioned = [(decode_version(extract_code(n)), n) for n in names]
    versioned = [(v, n) for v, n in versioned if v is not None]
    return max(versioned)[1] if versioned else None


def zip_intact(zip_path: Path) -> bool:
    """ZIP 을 열 수 있고 모든 멤버의 CRC 가 맞는가."""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            return zf.testzip() is None
    except (zipfile.BadZipFile, OSError, EOFError):
        return False


def source_outputs(dest: Path, zip_name: str) -> list[dict]:
    """보유 ZIP의 모든 해제본이 실제 ZIP 멤버와 같은지 확인한다. 이름만 최신인 원문은 수용하지 않는다."""
    archive_path = dest / zip_name
    paths = [archive_path]
    with zipfile.ZipFile(archive_path) as archive:
        if archive.testzip() is not None:
            raise ValueError("TR ZIP CRC 불일치")
        names = [info.filename for info in archive.infolist() if not info.is_dir()]
        if len(names) != len(set(names)) or not any(name.lower().endswith((".doc", ".docx")) for name in names):
            raise ValueError("TR ZIP 본문 없음 또는 중복 멤버")
        for name in names:
            relative = Path(name)
            target = dest / relative
            if relative.is_absolute() or ".." in relative.parts or target.is_symlink() or not target.is_file():
                raise ValueError("TR ZIP 해제본이 없거나 안전하지 않은 경로")
            if hashlib.sha256(target.read_bytes()).digest() != hashlib.sha256(archive.read(name)).digest():
                raise ValueError("TR ZIP과 해제 원문 내용이 다름")
            paths.append(target)
    return [{"path": path.relative_to(PROJECT_ROOT).as_posix(),
             "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "size_bytes": path.stat().st_size}
            for path in sorted(set(paths))]


def download_and_extract(spec_number: str, zip_name: str, dest_dir: Path) -> bool:
    """ZIP 다운로드 + 해제. 새 버전을 임시 디렉토리에서 검증·해제한 뒤 기존 파일을 교체한다.

    응답 실패 · ZIP 검증 실패 · 본문(.doc/.docx) 없음 · 해제 실패는 기존 입력을 그대로 둔다.
    배치 실패 시 옛 파일을 복구하며, 복구 중 오류가 나면 남은 사전이미지와 경로를 보존한다.
    일반 예외는 False를 반환하고 중단 예외는 복구 시도 후 다시 전달한다.
    """
    ftp_root = _get_ftp_series(spec_number)
    verified = LAST_SPEC_RESULT.get("spec") == spec_number and LAST_SPEC_RESULT.get("latest_zip") == zip_name
    url = LAST_SPEC_RESULT["download_url"] if verified else f"{ftp_root}/{spec_number}/{zip_name}"
    SESSION.headers.update(source_headers())
    resp = SESSION.get(url, timeout=120)
    if not verified and resp.status_code in (403, 404) and "-" not in spec_number:
        url = f"{ftp_root}/{spec_number}-1/{zip_name}"
        resp = SESSION.get(url, timeout=120)

    if resp.status_code != 200:
        print(f"  ✗ 다운로드 실패: {describe_response_failure(resp)}")
        return False
    if verified:
        if resp.url.rstrip("/") != url.rstrip("/"):
            print("  ✗ ZIP 응답 URL 불일치 — 기존 파일 유지")
            return False
        LAST_SPEC_RESULT["download_receipt"] = {
            "url": url, "response_url": resp.url, "http_status": resp.status_code,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "sha256": hashlib.sha256(resp.content).hexdigest(), "size_bytes": len(resp.content),
            "tls_ca_bundle": os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("CURL_CA_BUNDLE") or "requests-default"}

    try:
        with zipfile.ZipFile(io.BytesIO(resp.content), "r") as zf:
            if zf.testzip() is not None:
                print("  ✗ ZIP 무결성 검증 실패 — 기존 파일 유지")
                return False
            if not any(n.lower().endswith((".doc", ".docx")) for n in zf.namelist()):
                print("  ✗ ZIP 안에 본문(.doc/.docx) 없음 — 기존 파일 유지")
                return False
    except (zipfile.BadZipFile, OSError, EOFError, RuntimeError, ValueError) as e:
        print(f"  ✗ ZIP 아님: {e} — 기존 파일 유지")
        return False

    dest_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dest_dir / zip_name
    preserve_staging = False
    try:
        staging = Path(tempfile.mkdtemp(dir=dest_dir, prefix=".update-"))
        try:
            unpacked = staging / "unpacked"
            unpacked.mkdir()
            new_zip = staging / zip_name
            new_zip.write_bytes(resp.content)
            with zipfile.ZipFile(new_zip, "r") as zf:
                extractall_unshared(zf, unpacked)
            new_files = sorted(p.relative_to(unpacked) for p in unpacked.rglob("*") if p.is_file())

            # 최상위 ZIP·Word 파일은 확장자 대소문자와 무관하게 이전 판으로 보존한다.
            # 디렉터리와 그 안의 첨부 파일은 이 후보에 포함하지 않는다.
            old = {p for p in dest_dir.iterdir()
                   if p.is_file() and p.suffix.lower() in {".zip", ".doc", ".docx"}}
            old.update(dest_dir / rel for rel in new_files if (dest_dir / rel).is_file())
            previous = staging / "previous"
            previous.mkdir()
            moved: list[tuple[Path, Path, int, int]] = []
            placed: list[tuple[Path, int, int]] = []
            kept = None
            try:
                for i, path in enumerate(sorted(old)):
                    keep = previous / f"{i}-{path.name}"
                    identity = path.lstat()
                    moved.append((path, keep, identity.st_dev, identity.st_ino))
                    os.replace(path, keep)
                for rel in new_files:
                    (dest_dir / rel).parent.mkdir(parents=True, exist_ok=True)
                    identity = (unpacked / rel).lstat()
                    placed.append((dest_dir / rel, identity.st_dev, identity.st_ino))
                    os.replace(unpacked / rel, dest_dir / rel)
                identity = new_zip.lstat()
                placed.append((zip_path, identity.st_dev, identity.st_ino))
                os.replace(new_zip, zip_path)
                if moved:
                    # 최신 flat 계약은 유지하면서 이전 원문 바이트도 source 안에 보존한다.
                    history = dest_dir / ".history"
                    history.mkdir(exist_ok=True)
                    kept = history / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" +
                                      hashlib.sha256(resp.content).hexdigest()[:12])
                    os.replace(previous, kept)
            except BaseException:
                # 복구가 끝나기 전에는 임시 폴더에 보관한 기존 파일을 자동 삭제하지 않는다.
                preserve_staging = True
                recovery_errors = []
                for path, device, inode in reversed(placed):
                    try:
                        identity = path.lstat()
                        if (identity.st_dev, identity.st_ino) != (device, inode):
                            raise OSError(f"동시 변경된 신규 파일 보존: {path}")
                        path.unlink()
                    except FileNotFoundError:
                        pass
                    except BaseException as error:
                        recovery_errors.append((path, error))
                for path, keep, device, inode in reversed(moved):
                    backup = keep
                    try:
                        if not backup.exists() and kept is not None:
                            backup = kept / keep.name
                        if backup.exists():
                            identity = backup.lstat()
                            if (identity.st_dev, identity.st_ino) != (device, inode):
                                raise OSError(f"백업 신원 변경: {backup}")
                            if path.exists() or path.is_symlink():
                                raise OSError(f"동시 생성된 대상 보존: {path}")
                            os.replace(backup, path)
                        else:
                            identity = path.lstat()
                            if (identity.st_dev, identity.st_ino) != (device, inode):
                                raise OSError(f"원본 복구 확인 필요: {path}")
                    except BaseException as error:
                        recovery_errors.append((backup, error))
                if kept is not None:
                    try:
                        kept.rmdir()
                    except FileNotFoundError:
                        pass
                    except OSError as error:
                        recovery_errors.append((kept, error))
                if recovery_errors:
                    print(f"  ! 복구 자료 보존: {staging}; history={kept}; {recovery_errors}")
                else:
                    preserve_staging = False
                raise
        finally:
            if not preserve_staging:
                shutil.rmtree(staging, ignore_errors=True)
        print(f"  ✓ 해제 완료: {len(list(dest_dir.glob('*')))}개 파일")
    except Exception as e:
        print(f"  ✗ 해제·배치 실패: {e} — 복구 시도 완료; 복구 자료 보존 안내가 있으면 해당 경로 확인")
        return False

    return True


def main():
    wg_tr_specs = _load_wg_tr_specs()
    valid_wgs = [wg for wg in wg_tr_specs if wg_tr_specs[wg]]

    parser = argparse.ArgumentParser(description="TR 최신 버전 다운로드", allow_abbrev=False)
    parser.add_argument("--wg", required=True, choices=valid_wgs)
    parser.add_argument("--specs", nargs="+", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    specs = args.specs or wg_tr_specs[args.wg]
    if len(specs) != len(set(specs)) or not set(specs) <= set(wg_tr_specs[args.wg]):
        parser.error("--specs는 WG 매핑에 있는 서로 다른 TR이어야 합니다")
    raw_dir = axis.tree_path("corpus", wg=args.wg, doc_type="TR", slot="source", root=PROJECT_ROOT)
    contract = {"wg": args.wg, "specs": sorted(specs), "dry_run": args.dry_run}
    full = set(specs) == set(wg_tr_specs[args.wg]) and not args.dry_run
    stem = f"tr-download-{args.wg}"
    receipt_path = selection_receipt_path(PROJECT_ROOT, stem, contract, full=full)
    # 새 선별 실행에서도 기존 전체 수집의 검증된 ZIP 검증 기록을 재사용한다.
    previous_path = receipt_path if receipt_path.exists() else selection_receipt_path(
        PROJECT_ROOT, stem, {}, full=True)
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else {}
    prior_specs = {row.get("spec"): row for row in previous.get("specs", [])}
    report = {"schema": 1, "kind": "tr-download", "wg": args.wg, "status": "in_progress",
              "mapping_sha256": hashlib.sha256(MAPPING_JSON.read_bytes()).hexdigest(),
              "selected_specs": specs, "dry_run": args.dry_run, "specs": [],
              "receipt_path": receipt_path.relative_to(PROJECT_ROOT).as_posix(),
              "started_at": datetime.now(timezone.utc).isoformat()}
    ARCHIVE_CACHE.clear()
    _atomic_json(receipt_path, report)

    print("=" * 60)
    print(f"TR 최신 버전 다운로드 — {args.wg}")
    print(f"대상: {len(specs)}개 TR")
    print(f"검증 기록: {receipt_path.relative_to(PROJECT_ROOT).as_posix()}")
    print(f"시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    updated = 0
    unchanged = 0
    unpublished = 0
    failed = 0

    for spec in specs:
        dest = raw_dir / spec
        current_zip = _latest_zip(z.name for z in dest.glob("*.zip"))

        print(f"\n{spec}:")
        print(f"  현재: {current_zip or '(없음)'}")

        latest = get_ftp_latest(spec)
        result = dict(LAST_SPEC_RESULT)
        report["specs"].append(result)
        _atomic_json(receipt_path, report)
        if latest == UNPUBLISHED:
            unpublished += 1
            continue
        if not latest:
            failed += 1
            continue

        print(f"  최신: {latest}")

        # 이름이 같아도 받다가 끊기거나 깨진 ZIP 이면 「변경 없음」으로 넘기지 않고 다시 받는다.
        # 재다운로드를 생략하면 다음 단계가 손상된 ZIP을 최신판 입력으로 처리할 수 있다.
        if current_zip == latest:
            if zip_intact(dest / current_zip):
                try:
                    proof = prior_specs.get(spec, {}).get("download_receipt", {})
                    if (proof.get("http_status") != 200 or proof.get("url") != result["download_url"]
                            or proof.get("sha256") != hashlib.sha256((dest / current_zip).read_bytes()).hexdigest()
                            or proof.get("size_bytes") != (dest / current_zip).stat().st_size):
                        raise ValueError("이 ZIP의 이전 실제 다운로드 검증 기록 없음")
                    result.update(operation="unchanged_verified", outputs=source_outputs(dest, latest))
                    result["download_receipt"] = proof
                except (ValueError, OSError, zipfile.BadZipFile):
                    print("  → ZIP 다운로드 검증 기록/해제본 누락·변경 — 다시 받음")
                else:
                    print("  → 변경 없음(전체 ZIP 멤버 검증)")
                    unchanged += 1
                    _atomic_json(receipt_path, report)
                    continue
            else:
                print("  → 이름은 최신과 같지만 ZIP 이 손상됨 — 다시 받음")

        if args.dry_run:
            print("  → [DRY-RUN] 다운로드 대상")
            result["operation"] = "not_downloaded"
            updated += 1
            continue

        try:
            if not download_and_extract(spec, latest, dest):
                raise ValueError("최신 TR 다운로드·원자 배치 실패")
            result.update(LAST_SPEC_RESULT)
            result.update(operation="downloaded_verified", outputs=source_outputs(dest, latest))
        except Exception as error:
            detail = describe_request_failure(error) if isinstance(error, requests.RequestException) else str(error)
            result.update(availability="failed", reason=detail)
            failed += 1
        else:
            updated += 1
        _atomic_json(receipt_path, report)

    print(f"\n{'=' * 60}")
    print(f"결과: 갱신 {updated}, 변경 없음 {unchanged}, 공식 archive 부재 {unpublished}, 실패 {failed}")
    print(f"{'=' * 60}")
    report.update(status="failed" if failed else ("dry_run" if args.dry_run else "complete"),
                  completed_at=datetime.now(timezone.utc).isoformat(),
                  counts={"updated": updated, "unchanged": unchanged, "absent_verified": unpublished, "failed": failed})
    _atomic_json(receipt_path, report)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
