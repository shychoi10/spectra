#!/usr/bin/env python3
"""phase11_cr_collection.py — 회의별 CR 목록을 갱신하고 TSG 문서 팩을 수집한다.

Spec: docs/common/process/internal_update_guide.md §4;
      docs/tsg/build/standards/meeting_id_normalization.md §3.3.
Ontology: 직접 적재하지 않음. 후속 CR 적재는 ontology/schema/tdoc-ontology.ttl을 따른다.
Cycle: Phase-11 CR-0의 CSV 갱신·대상 선택·ZIP 수집·완료 기록.
배경: WG별 회의 정규화와 설정을 받아 URL·문서 SHA로 수집 결과를 확인한다.
사용: WG tasks/cr_collect.py에서 TSGDownloader와 run_cr_collect를 호출한다.
LLM 호출: 없음.
"""

import csv
import hashlib
import json
import logging
import os
import sys
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import requests


logger = logging.getLogger(__name__)

MAX_RETRIES = 3

PROJECT_ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import zip_names  # noqa: E402 — ZIP 인코딩 플래그와 파일명을 함께 검사한다
from atomic_io import write_json_atomic  # noqa: E402
from source_http import describe_request_failure, source_headers  # noqa: E402
from tls_policy import require_tls_verification  # noqa: E402


def _refresh_cr_csv(config, *, task_logger=None) -> str | None:
    """Portal 크롤러로 Release 별 cr_list.csv 를 갱신한다. 실패하면 그 사유를, 성공하면 None 을 돌려준다.

    크롤러(config.cr_crawler_script)는 fetch_release(wg, release) 와 write_release_csv(crs, path) 를
    제공한다. 대상 Release 는 config.cr_releases 이고, 비면 크롤러의 열린 규칙(discover_releases: 코드를
    아는 Release 와 원본 슬롯의 Rel-N(N ≥ 15) 폴더의 합)에 config.cr_csv_dir 의 Rel-N 폴더를 더한 것이다.
    코드 표에 없다는 이유로 Release 를 빼지 않는다. 대상 꼴(Rel-N, N ≥ 15)이 아닌 이름이나 크롤러가 Portal
    코드를 확인하지 않은 Release(release_code 의 LookupError, 보류)가 있으면 갱신하지 못한 것이므로 아무것도
    받기 전에 실패로 돌려준다. 한 Release 라도 실패하면 거기서 멈춘다. 크롤러가 0건이나 기존 CSV 보다 줄어든
    결과를 거절한 것도 실패다.
    """
    task_logger = logger if task_logger is None else task_logger
    crawler_path = config.cr_crawler_script
    if not crawler_path.exists():
        return f"CR 크롤러 미존재: {crawler_path}"

    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(f"cr_crawler_{config.wg_name}", crawler_path)
        crawler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(crawler)

        if config.cr_releases:
            releases = list(config.cr_releases)
        else:
            names = set(crawler.discover_releases(config.wg_name))
            if config.cr_csv_dir.is_dir():
                names |= {p.name for p in config.cr_csv_dir.iterdir()
                          if p.is_dir() and crawler.is_target_release(p.name)}
            releases = sorted(names, key=lambda n: int(crawler.RELEASE_NAME.match(n).group(1)))
        invalid = [r for r in releases if not crawler.is_target_release(r)]
        if invalid:
            return f"대상 Release 가 아님(Rel-N, N ≥ {crawler.NR_FIRST_RELEASE}): {', '.join(invalid)} ({crawler_path.name})"
        pending = []
        for r in releases:
            try:
                crawler.release_code(r)
            except LookupError:
                pending.append(r)
        if pending:
            return (f"크롤러가 Portal Release 코드를 확인하지 않아 보류: {', '.join(pending)} "
                    f"({crawler_path.name}, 대상 {', '.join(releases)})")

        for rel_name in releases:
            task_logger.info("CR CSV 갱신: %s %s 크롤링 중...", config.wg_name, rel_name)
            crs = crawler.fetch_release(config.wg_name, rel_name)
            output_path = config.cr_csv_dir / rel_name / "metadata" / "cr_list.csv"
            count = crawler.write_release_csv(crs, output_path)
            task_logger.info("CR CSV 갱신 완료: %s → %d건", rel_name, count)
    except (Exception, SystemExit) as e:
        # 크롤러 모듈은 매핑 파일이 없으면 import 시점에 SystemExit 를 올린다.
        detail = describe_request_failure(e) if isinstance(e, requests.RequestException) else f"{type(e).__name__}: {e}"
        return f"CR CSV 갱신 실패: {detail}"
    return None


# cr_list.csv 필수 칼럼
REQUIRED_COLUMNS = {"spec_number", "cr_number", "wg_meeting", "tsg_tdoc"}


def _load_cr_csv(csv_path: Path) -> list[dict]:
    """필수 열과 각 행의 열 수를 검사한 CR 목록을 반환한다."""
    rows = []
    with open(csv_path, encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        fields = reader.fieldnames or []
        missing = REQUIRED_COLUMNS - set(fields)
        if missing or len(fields) != len(set(fields)):
            raise ValueError(f"Invalid CR CSV header: {csv_path}; missing={sorted(missing)}")
        for line, row in enumerate(reader, 2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"CR CSV column count mismatch: {csv_path}:{line}")
            rows.append(row)
    return rows


def _find_cr_csvs(cr_csv_dir: Path) -> list[Path]:
    """CR CSV 파일 검색. Release별 + 루트 cr_list.csv 모두 수집."""
    if not cr_csv_dir.is_dir():
        return []
    csvs = []
    # 루트 cr_list.csv
    root_csv = cr_csv_dir / "cr_list.csv"
    if root_csv.exists():
        csvs.append(root_csv)
    # Release별 metadata/cr_list.csv
    for rel_dir in sorted(cr_csv_dir.iterdir()):
        if rel_dir.is_dir() and rel_dir.name.startswith("Rel-"):
            meta_csv = rel_dir / "metadata" / "cr_list.csv"
            if meta_csv.exists():
                csvs.append(meta_csv)
    return csvs


def _filter_by_meeting(rows: list[dict], meeting_id: str, *, canonicalize_meeting_id) -> list[dict]:
    """wg_meeting 칼럼으로 회의 필터링.

    Portal CR 목록의 wg_meeting 은 개최 형식 표시를 남긴 형태(`RAN1#122-bis`,
    `RAN3#108-e`)이고, --auto 가 넘기는 회의 ID 는 Phase-10 이력을 정본형으로 접은
    값(`RAN1#122bis`, `RAN3#108`)이다. 글자 그대로 견주면 bis·e 회의는 CR 이 있어도
    0건으로 읽혀 수집 실패로 기록되므로, 표준(docs/tsg/build/standards/
    meeting_id_normalization.md §3.3)대로 양쪽을 정본형으로 접은 뒤 비교한다.
    """
    target = canonicalize_meeting_id(meeting_id)
    filtered = []
    for row in rows:
        wg_meeting = row.get("wg_meeting", "").strip()
        if wg_meeting and canonicalize_meeting_id(wg_meeting) == target:
            filtered.append(row)
    return filtered


def _detect_release_dir(row: dict) -> str | None:
    """CSV 행에서 Release 디렉토리명 추출. 값이 없거나 `Rel-숫자` 형식이 아니면 None.

    빈 값을 특정 Release 로 메우면 다른 Release 의 CR 이 그 폴더에 섞여 들어가고, 새 Release 가
    나와도 옛 이름으로 떨어진다. 호출자는 None 을 실패(보류)로 센다.
    """
    release = row.get("target_release", "").strip()
    if re.fullmatch(r"Rel-\d+", release):
        return release
    return None


class TSGDownloader:
    """TSG FTP ZIP 다운로드 유틸."""

    def __init__(self, tsg_ftp_url: str, timeout: int = 60,
                 verify_ssl: bool = True, *, session_factory=None, task_logger=None,
                 max_retries: int = MAX_RETRIES):
        if type(max_retries) is not int or max_retries < 1:
            raise ValueError("max_retries must be a positive integer")
        self._logger = logger if task_logger is None else task_logger
        self._max_retries = max_retries
        self._tsg_ftp_url = tsg_ftp_url.rstrip("/")
        self._timeout = timeout
        self._verify = require_tls_verification(verify_ssl)
        self._session = (requests.Session if session_factory is None else session_factory)()
        self._session.headers.update(source_headers())

    def close(self) -> None:
        """수집이나 연결 점검에 사용한 HTTP 세션을 닫는다."""
        self._session.close()

    def extract_ftp_url(self, portal_url: str) -> str | None:
        """Portal URL에서 실제 FTP 다운로드 URL 추출.

        Portal 페이지의 JavaScript redirect에서 FTP URL을 추출한다.
        """
        if not portal_url:
            return None

        for attempt in range(1, self._max_retries + 1):
            try:
                resp = self._session.get(
                    portal_url, timeout=self._timeout, verify=require_tls_verification(self._verify),
                )
                try:
                    resp.raise_for_status()
                    # JavaScript redirect 패턴: window.location.href='...'
                    m = re.search(
                        r"window\.location\.href\s*=\s*['\"]([^'\"]+)['\"]",
                        resp.text,
                    )
                    if m:
                        return m.group(1)

                    # 직접 FTP URL이 href에 있는 경우
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(resp.text, "html.parser")
                    for a in soup.find_all("a", href=True):
                        href = a["href"]
                        if "3gpp.org/ftp" in href and href.endswith(".zip"):
                            return href

                    return None
                finally:
                    resp.close()
            except requests.RequestException as e:
                self._logger.debug("FTP URL 추출 시도 %d/%d 실패: %s",
                                   attempt, self._max_retries, describe_request_failure(e))
                if attempt == self._max_retries:
                    return None

    def guess_ftp_url(self, tsg_tdoc: str, tsg_meeting: str | None = None) -> str | None:
        """CSV의 TSG 회의에서 FTP URL을 확인하고, 회의가 없으면 기존 번호 추정을 쓴다.

        회의가 명시되면 해당 번호의 폴더만 확인한다. 전자회의의 e 표기 차이는
        같은 회의의 후보로 다루지만, 다른 번호로 검색 범위를 넓히지 않는다.
        회의가 없는 기존 CSV와 1인자 호출은 연도별 회의 추정 경로를 유지한다.
        """
        if not tsg_tdoc.startswith("RP-"):
            return None

        try:
            num = int(tsg_tdoc.replace("RP-", ""))
        except ValueError:
            return None

        if tsg_meeting and tsg_meeting.strip():
            match = re.fullmatch(
                r"RAN\s*#\s*(?P<number>[1-9]\d*)(?P<bis>[-_]?bis)?"
                r"(?P<electronic>[-_]?(?:e|electronic))?",
                tsg_meeting.strip(), re.IGNORECASE,
            )
            if not match:
                self._logger.warning("TSG 회의 표기를 확인하지 못해 URL 추정을 보류: %s", tsg_meeting)
                return None
            stem = f"TSGR_{match.group('number')}"
            stems = [stem + suffix for suffix in ("bis", "-bis", "_bis")] if match.group("bis") else [stem]
            if match.group("electronic"):
                folders = [base + suffix for base in stems
                           for suffix in ("-e", "_e", "e", "_Electronic", "")]
            else:
                folders = stems
        else:
            # 회의 메타데이터가 없는 기존 입력의 추정 범위를 그대로 유지한다.
            if num >= 250000:
                meetings = range(110, 106, -1)
            elif num >= 240000:
                meetings = range(106, 102, -1)
            elif num >= 230000:
                meetings = range(102, 98, -1)
            elif num >= 220000:
                meetings = range(98, 94, -1)
            elif num >= 210000:
                meetings = range(94, 90, -1)
            elif num >= 200000:
                meetings = range(90, 86, -1)
            elif num >= 190000:
                meetings = range(86, 82, -1)
            else:
                meetings = range(82, 78, -1)
            folders = [f"TSGR_{meeting}" for meeting in meetings]

        for folder in folders:
            url = f"{self._tsg_ftp_url}/{folder}/Docs/{tsg_tdoc}.zip"
            try:
                resp = requests.head(url, timeout=10, headers=source_headers(),
                                     allow_redirects=True)
                try:
                    if resp.status_code < 400:
                        return url
                finally:
                    resp.close()
            except requests.RequestException:
                continue

        return None

    @staticmethod
    def _sha256_stream(stream) -> str:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(64 * 1024), b''):
            digest.update(chunk)
        return digest.hexdigest()

    def _sha256_file(self, path: Path) -> str:
        with path.open('rb') as stream:
            return self._sha256_stream(stream)

    def _sha256_member(self, archive, info) -> str:
        with archive.open(info) as stream:
            return self._sha256_stream(stream)

    def download_zip(self, ftp_url: str, dest_dir: Path) -> dict:
        """TSG ZIP 다운로드 → 해제 → DOCX 배치.

        받기와 풀기는 팩 폴더 밖의 임시 자리 `dest_dir.parent/.{팩}.partial/` 에서 하고, 다
        풀린 뒤에만 팩 폴더 `dest_dir/{팩}/` 에 게시한다. URL·문서 바이트에 연결된
        완료 기록으로 재사용하며, 이전 부분 추출물은 충돌 없이 누락분을 보충한다.
        임시 자리는 `TSG/` 밖이라 CR 파서 입력(`cr_inputs.collect`)에 잡히지 않는다.
        """
        filename = ftp_url.rsplit("/", 1)[-1]
        stem = filename.replace(".zip", "")
        dest_dir.mkdir(parents=True, exist_ok=True)

        # 폴더의 존재가 아니라 검증했던 URL·문서 바이트가 일치해야 재사용한다.
        extract_dir = dest_dir / stem
        receipt_name = ".collection.json"
        if extract_dir.is_symlink() or (extract_dir / receipt_name).is_symlink():
            return {"status": "FAILED", "docx_files": [], "tsg_tdoc": stem,
                    "error": "CR 팩/완료 기록 심볼릭 링크는 재사용·수정하지 않음"}
        try:
            receipt = json.loads((extract_dir / receipt_name).read_text(encoding="utf-8"))
            documents = receipt["documents"]
            if (receipt["source_url"] == ftp_url and isinstance(documents, dict) and documents
                    and all(isinstance(name, str) and Path(name).name == name
                            and name.lower().endswith((".docx", ".doc"))
                            and (extract_dir / name).is_file()
                            and not (extract_dir / name).is_symlink()
                            and self._sha256_file(extract_dir / name) == digest
                            for name, digest in documents.items())):
                return {"status": "SKIPPED", "docx_files": list(documents),
                        "tsg_tdoc": stem, "error": ""}
        except (OSError, ValueError, KeyError, TypeError):
            pass

        # 앞 실행이 중간에 끊겨 남긴 임시 자리는 버리고 처음부터 받는다.
        staging = dest_dir.parent / f".{stem}.partial"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        zip_path = staging / filename
        unpack_dir = staging / stem
        try:
            # 다운로드 (재시도 최대 3회)
            for attempt in range(1, self._max_retries + 1):
                try:
                    resp = self._session.get(
                        ftp_url, timeout=120, stream=True, verify=require_tls_verification(self._verify),
                    )
                    try:
                        resp.raise_for_status()
                        with open(zip_path, "wb") as f:
                            for chunk in resp.iter_content(chunk_size=8192):
                                f.write(chunk)
                    finally:
                        resp.close()
                    break
                except requests.RequestException as e:
                    # 404로 파일 부재가 확인된 경우만 건너뛰며 다른 연결 오류는 실패로 기록한다.
                    response = getattr(e, "response", None)
                    if response is not None and response.status_code == 404:
                        self._logger.warning("TSG ZIP FTP 미존재 [%s]: %s", filename, ftp_url)
                        return {"status": "MISSING", "docx_files": [],
                                "tsg_tdoc": stem,
                                "error": "FTP 파일 미존재 (404)"}
                    detail = describe_request_failure(e)
                    self._logger.warning("TSG ZIP 다운로드 시도 %d/%d 실패 [%s]: %s",
                                         attempt, self._max_retries, filename, detail)
                    if attempt == self._max_retries:
                        return {"status": "FAILED", "docx_files": [],
                                "tsg_tdoc": stem,
                                "error": f"다운로드 실패 ({self._max_retries}회): {detail}"}

            # ZIP 해제 → 임시 자리에 배치
            try:
                unpack_dir.mkdir()
                with zipfile.ZipFile(zip_path, "r") as zf:
                    if zf.testzip() is not None:
                        return {"status": "FAILED", "docx_files": [],
                                "tsg_tdoc": stem,
                                "error": "ZIP 무결성 검증 실패"}
                    # 아래 추출은 폴더를 버리고 파일 이름만 쓴다. 이름이 같고 내용이 다르면
                    # 뒤 것이 앞 것을 덮으므로, 풀기 전에 멈춘다. 내용까지 같은 사본은 하나만 푼다.
                    by_name: dict[str, list] = {}
                    for info in zip_names.members(zf):
                        if info.filename.lower().endswith((".docx", ".doc")):
                            by_name.setdefault(Path(info.filename).name, []).append(info)
                    conflicts = sorted(
                        name for name, infos in by_name.items()
                        if len({self._sha256_member(zf, i) for i in infos}) > 1)
                    if conflicts:
                        return {"status": "FAILED", "docx_files": [],
                                "tsg_tdoc": stem,
                                "error": f"ZIP 안 서로 다른 경로에 이름이 같고 내용이 다른 파일: {conflicts}"}

                    docx_files = []
                    for info in zip_names.members(zf):
                        member = info.filename
                        if member.lower().endswith((".docx", ".doc")):
                            fname = Path(member).name
                            if fname in docx_files:
                                continue
                            target = unpack_dir / fname
                            with zf.open(info) as src, open(target, "wb") as dst:
                                shutil.copyfileobj(src, dst, length=64 * 1024)
                            docx_files.append(fname)

            except Exception as e:
                return {"status": "FAILED", "docx_files": [],
                        "tsg_tdoc": stem,
                        "error": f"ZIP 해제 실패: {e}"}

            if not docx_files:
                self._logger.warning("ZIP 내 DOCX/DOC 없음: %s", filename)
                return {"status": "FAILED", "docx_files": [],
                        "tsg_tdoc": stem,
                        "error": "ZIP 내 DOCX/DOC 파일 없음"}

            documents = {name: self._sha256_file(unpack_dir / name)
                         for name in docx_files}
            receipt = {"source_url": ftp_url, "documents": documents}
            write_json_atomic(unpack_dir / receipt_name, receipt)
            created = []
            try:
                if not extract_dir.exists():
                    unpack_dir.rename(extract_dir)
                else:
                    # 기존 팩은 원문과 같은 파일만 재사용한다. 누락분만 더하고 고유 파일은 보존한다.
                    for name, digest in documents.items():
                        target = extract_dir / name
                        if target.exists() or target.is_symlink():
                            if (target.is_symlink() or not target.is_file()
                                    or self._sha256_file(target) != digest):
                                raise ValueError(f"기존 CR 파일과 다운로드 내용 충돌: {target}")
                    for name in docx_files:
                        target = extract_dir / name
                        if not target.exists():
                            source = unpack_dir / name
                            created.append((source, target))
                            os.link(source, target)
                    write_json_atomic(extract_dir / receipt_name, receipt)
            except BaseException as exc:
                for source, target in reversed(created):
                    if target.exists() and not target.is_symlink() and os.path.samefile(source, target):
                        target.unlink()
                if not isinstance(exc, Exception):
                    raise
                return {"status": "FAILED", "docx_files": [],
                        "tsg_tdoc": stem, "error": f"CR 팩 게시 실패: {exc}"}
        finally:
            # 받은 ZIP 과 옮기지 못한 파일을 함께 정리한다
            shutil.rmtree(staging, ignore_errors=True)

        self._logger.debug("TSG ZIP 수집 완료: %s → %d 파일", filename, len(docx_files))
        return {"status": "SUCCESS", "docx_files": docx_files,
                "tsg_tdoc": stem, "error": ""}

    def check_tsg_ftp_connectivity(self) -> bool:
        """V-7: TSG FTP 접근 가능 여부 확인."""
        try:
            resp = self._session.get(
                self._tsg_ftp_url + "/",
                timeout=self._timeout, verify=require_tls_verification(self._verify),
                allow_redirects=True,
            )
            try:
                return resp.status_code < 400
            finally:
                resp.close()
        except requests.RequestException:
            return False


def run_cr_collect(config, state, meetings: list[str] | None = None,
                   dry_run: bool = False, *, refresh_csv, find_csvs, load_csv,
                   filter_meeting, detect_release, downloader_factory, task_logger) -> dict:
    """Task CR-0 실행: CSV에서 CR 목록 로드 → TSG FTP 다운로드 → DOCX 배치.

    Portal 크롤링으로 cr_list.csv 자동 갱신 후, CSV에서 대상 회의 CR을 필터링하여
    TSG FTP에서 DOCX를 다운로드한다.

    Args:
        config: Phase11Config
        state: Phase11StateManager
        meetings: 대상 회의 식별자 목록 (예: ["RAN3#130"]).
        dry_run: True면 디스크의 CSV 조회만 수행한다. CSV 갱신·다운로드·상태 기록을 하지 않는다.

    회의별 task 0 은 그 회의의 TSG TDoc 을 모두 받거나 FTP 미존재(404)로 건너뛰고, DOCX 를 하나 이상
    두었을 때만 완료로 기록한다. 그 밖에는 실패로 기록한다.

    Returns:
        {"status": "SUCCESS"|"PARTIAL"|"FAILED",
         "collected": [...], "skipped": [...], "failed": [...],
         "collected_count": N, "skipped_count": N, "failed_count": N}
    """
    start_time = datetime.now(timezone.utc)

    if not meetings:
        task_logger.error("CR-0: 대상 회의 미지정")
        return {
            "status": "FAILED",
            "collected": [], "skipped": [], "failed": [],
            "collected_count": 0, "skipped_count": 0, "failed_count": 0,
            "total_crs": 0,
            "start_time": start_time.isoformat(),
            "end_time": datetime.now(timezone.utc).isoformat(),
            "error": "대상 회의 미지정",
        }

    def _fail_all(msg: str) -> dict:
        task_logger.error(msg)
        if not dry_run:
            for m in meetings:
                state.fail_cr_task(m, 0, msg)
        return {
            "status": "FAILED",
            "collected": [], "skipped": [], "failed": [],
            "collected_count": 0, "skipped_count": 0, "failed_count": 0,
            "total_crs": 0,
            "start_time": start_time.isoformat(),
            "end_time": datetime.now(timezone.utc).isoformat(),
            "error": msg,
        }

    # CR CSV 자동 갱신 (Portal 크롤링). 갱신하지 못하면 낡은 CSV 로 이어 가지 않고 멈춘다.
    cr_csv_dir = config.cr_csv_dir
    if dry_run:
        task_logger.info("[DRY-RUN] CR CSV 갱신 안 함 — 디스크의 CSV 를 읽는다")
    else:
        task_logger.info("CR CSV 자동 갱신 시작 (3GPP Portal 크롤링, WG=%s)...", config.wg_name)
        refresh_error = refresh_csv(config)
        if refresh_error:
            return _fail_all(refresh_error)

    # CSV 로드
    csv_files = find_csvs(cr_csv_dir)
    if not csv_files:
        return _fail_all(f"CR CSV 파일 없음: {cr_csv_dir}")

    # 모든 CSV에서 CR 행 로드
    all_rows = []
    try:
        for csv_path in csv_files:
            rows = load_csv(csv_path)
            task_logger.info("CR CSV 로드: %s (%d건)", csv_path.name, len(rows))
            all_rows.extend(rows)
    except (OSError, ValueError, csv.Error) as exc:
        return _fail_all(f"CR CSV 입력 검증 실패: {exc}")

    task_logger.info("전체 CR CSV: %d건 로드", len(all_rows))

    # TSG 다운로더 초기화
    downloader = downloader_factory(
        tsg_ftp_url=config.cr_tsg_ftp_url,
        timeout=config.ftp_timeout,
        verify_ssl=config.ftp_verify_ssl,
    )

    try:
        all_collected = []
        all_skipped = []
        all_failed = []

        for meeting_id in meetings:
            task_logger.info("CR-0 시작: %s", meeting_id)

            # 회의별 CR 필터링
            meeting_crs = filter_meeting(all_rows, meeting_id)

            if not meeting_crs:
                task_logger.warning(
                    "[%s] CR CSV에서 해당 회의의 CR 없음. "
                    "Portal에 해당 회의의 approved CR이 없거나 크롤링 실패.",
                    meeting_id,
                )
                all_failed.append({
                    "meeting": meeting_id,
                    "reason": "CSV에 해당 회의 CR 없음.",
                })
                if not dry_run:
                    state.fail_cr_task(meeting_id, 0, "CSV에 해당 회의 CR 없음")
                continue

            task_logger.info("[%s] CSV에서 %d건 CR 발견", meeting_id, len(meeting_crs))

            if dry_run:
                task_logger.info("[DRY-RUN] [%s] %d건 CR 발견 (다운로드 안 함)",
                            meeting_id, len(meeting_crs))
                for cr in meeting_crs:
                    all_collected.append({
                        "meeting": meeting_id,
                        "spec": cr.get("spec_number", ""),
                        "cr_number": cr.get("cr_number", ""),
                        "tsg_tdoc": cr.get("tsg_tdoc", ""),
                        "dry_run": True,
                    })
                continue

            # 이번 실행이 이 회의를 다시 수집한다. 지난 실행의 완료 표시를 내리고 끝에서 다시 적는다.
            state.reopen_cr(meeting_id)

            # 고유 TSG TDoc 추출 (여러 CR이 하나의 TSG ZIP에 묶일 수 있음)
            tsg_tdocs = {}
            no_release = set()
            for cr in meeting_crs:
                tdoc = cr.get("tsg_tdoc", "").strip()
                if tdoc and tdoc not in tsg_tdocs:
                    # tsg_ftp_url 칼럼이 있으면 사용, 없으면 tsg_tdoc_url로 추출
                    ftp_url = cr.get("tsg_ftp_url", "").strip()
                    portal_url = cr.get("tsg_tdoc_url", "").strip()
                    release = detect_release(cr)
                    if release is None:
                        no_release.add(tdoc)
                        continue
                    tsg_tdocs[tdoc] = {
                        "ftp_url": ftp_url,
                        "portal_url": portal_url,
                        "tsg_meeting": cr.get("tsg_meeting", "").strip(),
                        "release": release,
                    }
                elif tdoc in tsg_tdocs and not tsg_tdocs[tdoc]["tsg_meeting"]:
                    # 같은 팩의 첫 CR 행에 회의가 없어도 뒤 행의 실제 메타데이터를 사용한다.
                    tsg_tdocs[tdoc]["tsg_meeting"] = cr.get("tsg_meeting", "").strip()

            # 같은 TSG TDoc 의 어느 CR 에도 Release 가 없으면 둘 폴더를 정할 수 없다. 받지 않고 실패로
            # 세어 이 회의의 완료 표시를 막는다(다음 실행이 다시 시도한다).
            for tsg_tdoc in sorted(no_release - tsg_tdocs.keys()):
                all_failed.append({
                    "meeting": meeting_id,
                    "tsg_tdoc": tsg_tdoc,
                    "reason": "target_release 없음: Release 폴더를 정하지 못해 보류",
                })
                task_logger.warning("[%s] target_release 없음, 보류: %s", meeting_id, tsg_tdoc)

            task_logger.info("[%s] 고유 TSG TDoc %d건 (CR %d건)",
                        meeting_id, len(tsg_tdocs), len(meeting_crs))

            # TSG ZIP 다운로드
            dest_base = config.cr_docx_input_dir
            for tsg_tdoc, info in tsg_tdocs.items():
                ftp_url = info["ftp_url"]

                # FTP URL이 CSV에 없으면 Portal URL에서 추출 시도
                if not ftp_url and info["portal_url"]:
                    ftp_url = downloader.extract_ftp_url(info["portal_url"])

                # CSV의 TSG 회의를 우선 사용하고, 회의가 없을 때만 TDoc 번호에서 추측한다.
                if not ftp_url:
                    if info["tsg_meeting"]:
                        ftp_url = downloader.guess_ftp_url(tsg_tdoc, tsg_meeting=info["tsg_meeting"])
                    else:
                        ftp_url = downloader.guess_ftp_url(tsg_tdoc)

                # URL 을 못 얻은 것은 파일이 없다는 확인이 아니므로 실패로 센다.
                if not ftp_url:
                    all_failed.append({
                        "meeting": meeting_id,
                        "tsg_tdoc": tsg_tdoc,
                        "reason": "FTP URL 확보 실패",
                    })
                    task_logger.warning("[%s] FTP URL 확보 실패: %s", meeting_id, tsg_tdoc)
                    continue

                # Release별 하위 디렉토리에 배치 (WG 는 dest_base 안에 있다)
                dest_dir = dest_base / info["release"] / "TSG"

                result = downloader.download_zip(ftp_url, dest_dir)

                if result["status"] in ("SUCCESS", "SKIPPED"):
                    all_collected.append({
                        "meeting": meeting_id,
                        "tsg_tdoc": tsg_tdoc,
                        "docx_files": result["docx_files"],
                        "status": result["status"],
                    })
                elif result["status"] == "MISSING":
                    all_skipped.append({
                        "meeting": meeting_id,
                        "tsg_tdoc": tsg_tdoc,
                        "reason": result["error"],
                    })
                else:
                    all_failed.append({
                        "meeting": meeting_id,
                        "tsg_tdoc": tsg_tdoc,
                        "reason": result["error"],
                    })

            # 상태 기록: 이 회의의 실패가 없고 DOCX 를 하나 이상 두었을 때만 Task 0 완료 (S-CR-0)
            collected = len([c for c in all_collected if c.get("meeting") == meeting_id])
            failed = [f for f in all_failed if f.get("meeting") == meeting_id]
            if not failed and collected == 0:
                failed = [{"meeting": meeting_id,
                           "reason": "입력 경로에 둔 CR DOCX 0건 (모든 TSG TDoc 이 FTP 미존재)"}]
                all_failed.extend(failed)
            if failed:
                state.fail_cr_task(meeting_id, 0, "; ".join(
                    f"{f.get('tsg_tdoc', meeting_id)}: {f['reason']}" for f in failed[:5]))
            else:
                state.complete_cr_task(meeting_id, 0, {
                    "cr_count": len(meeting_crs),
                    "tsg_count": len(tsg_tdocs),
                    "collected": collected,
                })

        # 결과 집계
        end_time = datetime.now(timezone.utc)
        status = "SUCCESS"
        if all_failed and not all_collected:
            status = "FAILED"
        elif all_failed:
            status = "PARTIAL"

        metrics = {
            "status": status,
            "collected": all_collected,
            "skipped": all_skipped,
            "failed": all_failed,
            "collected_count": len(all_collected),
            "skipped_count": len(all_skipped),
            "failed_count": len(all_failed),
            "total_crs": len(all_collected) + len(all_skipped) + len(all_failed),
            "start_time": start_time.isoformat(),
            "end_time": end_time.isoformat(),
        }

        task_logger.info("CR-0 완료: 수집 %d / 건너뜀 %d / 실패 %d",
                    len(all_collected), len(all_skipped), len(all_failed))
        return metrics
    finally:
        downloader.close()
