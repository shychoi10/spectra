#!/usr/bin/env python3
"""phase11_ftp.py — TS·TR FTP 판본을 확인하고 원문을 수집한다.

Spec: docs/common/process/internal_update_guide.md §3~4.
Ontology: 직접 적재하지 않음. 후속 TS·TR 적재는 ontology/schema/tdoc-ontology.ttl을 따른다.
Cycle: Phase-11 TS-0·TR-0의 판본 비교·ZIP 다운로드·원문 게시.
배경: WG별 ZIP 내부 파일명 규칙을 명시하고 해시·복사를 일정 크기로 처리한다.
사용: WG core/ftp_scanner.py가 파일명 정책·HTTP 세션·게시 함수를 전달한다.
LLM 호출: 없음.
"""

import logging
import os
import tempfile
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

import requests
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "scripts" / "common" / "common"))
import zip_names  # noqa: E402 — ZIP 인코딩 플래그와 파일명을 함께 검사한다
from source_http import describe_request_failure, source_headers  # noqa: E402
from tls_policy import require_tls_verification  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collection_publication import publish_collected_documents  # noqa: E402

# CA 설정은 requests의 표준 REQUESTS_CA_BUNDLE 환경변수를 따른다.

logger = logging.getLogger(__name__)

MAX_RETRIES = 3  # 파일 다운로드 재시도 상한


@dataclass
class FTPScanResult:
    """문서별 FTP 판본·저장 판본과 변경·신규 여부를 반환한다."""
    doc_number: str        # "38.214" 또는 "38.769"
    ftp_version: str       # "j20" (FTP 최신), "" if 접근 실패
    state_version: str     # 상태 정보의 마지막 처리 버전
    changed: bool          # 버전 변경 여부
    is_new: bool           # 상태에 미등록 (신규)
    zip_filename: str      # "38214-j20.zip"
    error: str = ""        # 에러 메시지 (있으면)


def _doc_to_prefix(doc_number: str) -> str:
    """문서 번호를 파일 접두사로 변환. '38.214' → '38214', '38.760-1' → '38760-1'."""
    return doc_number.replace(".", "")


_SERIES_DIR = re.compile(r"/\d{2}_series$")


class FTPScanner:
    """TS·TR의 FTP 판본 조회와 ZIP 수집을 실행한다."""

    def __init__(self, ftp_root_url: str, timeout: int = 60,
                 verify_ssl: bool = True, pinned_archives: dict | None = None, *,
                 body_match: str = "document_number", session_factory=None,
                 task_logger=None, max_retries: int = MAX_RETRIES):
        if body_match not in {"document_number", "archive_stem"}:
            raise ValueError(f"unsupported DOCX selection policy: {body_match}")
        if type(max_retries) is not int or max_retries < 1:
            raise ValueError("max_retries must be a positive integer")
        self._body_match = body_match
        self._logger = logger if task_logger is None else task_logger
        self._max_retries = max_retries
        self._root_url = ftp_root_url.rstrip("/")
        # 루트가 한 계열 디렉토리(…/38_series)를 가리키면 그 위(archive)를 따로 둔다.
        # 문서마다 제 계열 디렉토리로 가야 37.324 같은 다른 계열 문서가 404 로 빠지지 않는다.
        m = _SERIES_DIR.search(self._root_url)
        self._archive_url = self._root_url[:m.start()] if m else None
        from collection_sources import validate_archive_pins
        self._pinned_archives = validate_archive_pins({} if pinned_archives is None else pinned_archives)
        self._allowed_releases = None
        self._timeout = timeout
        self._verify = require_tls_verification(verify_ssl)
        self._session = (requests.Session if session_factory is None else session_factory)()
        self._session.headers.update(source_headers())

    def close(self) -> None:
        """이 스캐너가 소유한 HTTP 세션을 닫는다."""
        self._session.close()

    def restrict_releases(self, releases: list[int]) -> None:
        """저장된 구축 범위의 Release에서만 최신 ZIP을 선택한다."""
        if (not releases or any(type(value) is not int or not 1 <= value <= 35 for value in releases)
                or len(releases) != len(set(releases))):
            raise ValueError("Release 범위는 서로 다른 1~35의 정수 목록이어야 한다")
        self._allowed_releases = frozenset(releases)
        for pin in self._pinned_archives.values():
            if not self._release_allowed(pin["filename"]):
                raise ValueError("고정 ZIP의 Release가 저장된 구축 범위를 벗어난다")

    def _release_allowed(self, filename: str) -> bool:
        if self._allowed_releases is None:
            return True
        match = re.search(r"-([a-z0-9]{3})\.zip$", filename, re.IGNORECASE)
        return bool(match and int(match.group(1)[0], 36) in self._allowed_releases)

    # FTP 디렉토리 조회

    def _doc_dir_url(self, doc_number: str) -> str:
        """문서의 FTP 디렉토리 URL. 계열은 문서 번호 앞 두 자리(37.324 → 37_series)로 정한다."""
        if self._archive_url is None:
            return f"{self._root_url}/{doc_number}"
        series = doc_number.split(".", 1)[0]
        return f"{self._archive_url}/{series}_series/{doc_number}"

    def _fetch_directory(self, doc_number: str) -> list[str]:
        """FTP 디렉토리에서 ZIP 파일명 목록 추출. BeautifulSoup HTML 파싱."""
        url = f"{self._doc_dir_url(doc_number)}/"
        resp = self._session.get(url, timeout=self._timeout, verify=require_tls_verification(self._verify))
        try:
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            zip_files = []
            for link in soup.find_all("a", href=True):
                href = link["href"]
                fname = href.rsplit("/", 1)[-1] if "/" in href else href
                if fname.lower().endswith(".zip"):
                    zip_files.append(fname)
            return zip_files
        finally:
            resp.close()

    # ZIP 파일명에서 판본 코드 추출

    def _detect_latest(self, zip_files: list[str],
                       file_prefix: str) -> tuple[str, str] | None:
        """ZIP 파일명에서 최신 버전 판별. 알파벳순 정렬 (j20 > j10).

        반환: (version_code, filename) 또는 None.
        """
        pattern = re.compile(
            rf"^{re.escape(file_prefix)}-([a-z0-9]+)\.zip$",
            re.IGNORECASE,
        )
        versions = []
        for fname in zip_files:
            m = pattern.match(fname)
            if m and self._release_allowed(fname):
                versions.append((m.group(1).lower(), fname))

        if not versions:
            return None

        versions.sort(key=lambda x: x[0])
        return versions[-1]

    # --- 공개 API ---

    def scan_versions(self, doc_numbers: list[str],
                      state_versions: dict[str, str]) -> list[FTPScanResult]:
        """복수 문서의 FTP 최신 버전을 상태 정보와 비교.

        state_versions: {doc_number: last_processed_version}
        """
        if self._pinned_archives and set(doc_numbers) - set(self._pinned_archives):
            raise ValueError("requested specs are outside pinned_archives")
        results = []
        for doc_num in doc_numbers:
            prefix = _doc_to_prefix(doc_num)
            state_ver = state_versions.get(doc_num, "")

            try:
                zip_files = self._fetch_directory(doc_num)
            except requests.RequestException as e:
                detail = describe_request_failure(e)
                self._logger.warning("FTP 접근 실패 [%s]: %s", doc_num, detail)
                results.append(FTPScanResult(
                    doc_number=doc_num, ftp_version="", state_version=state_ver,
                    changed=False, is_new=not state_ver, zip_filename="",
                    error=detail,
                ))
                continue

            pin = self._pinned_archives.get(doc_num)
            if self._pinned_archives and pin is None:
                raise ValueError("requested spec has no pinned archive: " + doc_num)
            if pin is not None:
                filename = pin["filename"]
                latest = ((filename.rsplit("-", 1)[1][:-4].lower(), filename)
                          if filename in zip_files else None)
            else:
                latest = self._detect_latest(zip_files, prefix)
            if not latest:
                self._logger.warning("버전 감지 실패 [%s]: ZIP 파일 %d개 중 매칭 없음",
                               doc_num, len(zip_files))
                results.append(FTPScanResult(
                    doc_number=doc_num, ftp_version="", state_version=state_ver,
                    changed=False, is_new=not state_ver, zip_filename="",
                    error="버전 감지 실패",
                ))
                continue

            ftp_ver, zip_fname = latest
            is_new = not state_ver
            changed = is_new or (ftp_ver.lower() != state_ver.lower())

            results.append(FTPScanResult(
                doc_number=doc_num, ftp_version=ftp_ver,
                state_version=state_ver, changed=changed,
                is_new=is_new, zip_filename=zip_fname,
            ))
            if changed:
                self._logger.info("[%s] 변경 감지: %s → %s (%s)",
                            doc_num, state_ver or "(신규)", ftp_ver, zip_fname)
            else:
                self._logger.debug("[%s] 변경 없음: %s", doc_num, ftp_ver)

        return results

    def download_and_extract(self, doc_number: str, zip_filename: str,
                             dest_dir: Path) -> dict:
        """새 본문을 임시 폴더에서 검증·해제한 뒤 배치하고 옛 판을 정리한다.

        다운로드·검증·해제 실패와 본문 부재는 기존 입력을 보존한다.
        배치 도중 실패하면 교체·정리한 파일을 임시 폴더의 사본으로 되돌려 기존 입력을 보존한다.
        """
        pattern = rf"{re.escape(_doc_to_prefix(doc_number))}-[a-z0-9]+\.zip"
        if not re.fullmatch(pattern, zip_filename, flags=re.IGNORECASE):
            return {"status": "FAILED", "docx_files": [],
                    "error": f"잘못된 ZIP 파일명: {zip_filename}"}
        if not self._release_allowed(zip_filename):
            return {"status": "FAILED", "docx_files": [],
                    "error": "ZIP의 Release가 저장된 구축 범위를 벗어난다"}
        url = f"{self._doc_dir_url(doc_number)}/{zip_filename}"
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(
                dir=dest_dir.parent, prefix=f".{dest_dir.name}.download-",
            ) as temporary:
                staging = Path(temporary)
                zip_path = staging / zip_filename
                pin = self._pinned_archives.get(doc_number)
                if self._pinned_archives and (pin is None or pin["filename"] != zip_filename):
                    raise ValueError("download does not match the pinned archive selection")
                if pin is not None:
                    from collection_sources import download_verified
                    download_verified(self._session, url, zip_path, pin)
                for attempt in range(1, (0 if pin is not None else self._max_retries) + 1):
                    try:
                        with self._session.get(
                            url, timeout=120, stream=True, verify=require_tls_verification(self._verify),
                        ) as resp:
                            resp.raise_for_status()
                            with open(zip_path, "wb") as stream:
                                for chunk in resp.iter_content(chunk_size=8192):
                                    stream.write(chunk)
                        break
                    except requests.RequestException as e:
                        detail = describe_request_failure(e)
                        self._logger.warning("[%s] 다운로드 시도 %d/%d 실패: %s",
                                             doc_number, attempt, self._max_retries, detail)
                        if attempt == self._max_retries:
                            return {"status": "FAILED", "docx_files": [],
                                    "error": f"다운로드 실패 ({self._max_retries}회): {detail}"}

                with zipfile.ZipFile(zip_path, "r") as zf:
                    if zf.testzip() is not None:
                        return {"status": "FAILED", "docx_files": [],
                                "error": "ZIP 무결성 검증 실패"}
                    by_name: dict[str, list] = {}
                    for info in zip_names.members(zf):
                        name = Path(info.filename).name
                        if self._matches_body(name, doc_number, zip_filename):
                            by_name.setdefault(name, []).append(info)
                    if not by_name:
                        return {"status": "FAILED", "docx_files": [],
                                "error": "ZIP 내 DOCX 파일 없음"}
                    conflicts = sorted(
                        name for name, infos in by_name.items()
                        if len({zip_names.sha256_member(zf, i) for i in infos}) > 1
                    )
                    if conflicts:
                        return {"status": "FAILED", "docx_files": [],
                                "error": f"ZIP 안 이름이 같고 내용이 다른 DOCX: {conflicts}"}
                    unpack_dir = staging / "unpacked"
                    unpack_dir.mkdir()
                    for name, infos in by_name.items():
                        with open(unpack_dir / name, "wb") as dst:
                            zip_names.copy_member(zf, infos[0], dst)

                # 복구 사본은 자동 삭제되는 수집 임시 폴더 밖에 보존한다.
                self._publish_documents(unpack_dir, dest_dir, list(by_name))
                extracted = list(by_name)
        except (OSError, zipfile.BadZipFile, RuntimeError, ValueError) as e:
            detail = describe_request_failure(e) if isinstance(e, requests.RequestException) else str(e)
            return {"status": "FAILED", "docx_files": [],
                    "error": f"ZIP 수집·배치 실패: {detail}"}

        self._logger.info("[%s] 수집 완료: %d DOCX (%s)",
                    doc_number, len(extracted), ", ".join(extracted))
        result = {"status": "SUCCESS", "docx_files": extracted, "error": ""}
        if pin is not None:
            result["source"] = {"filename": zip_filename, "bytes": pin["bytes"],
                                "sha256": pin["sha256"], "transport": "verified_https"}
        return result

    def _matches_body(self, filename: str, doc_number: str, archive_name: str) -> bool:
        """RAN2의 ZIP 판본명 일치와 다른 WG의 문서번호 기준을 구분한다."""
        if self._body_match == "archive_stem":
            return re.fullmatch(
                rf"{re.escape(Path(archive_name).stem)}(?:[._-].*)?\.docx",
                filename, re.IGNORECASE,
            ) is not None
        body_id = doc_number.replace(".", "").replace("-", "").lower()
        return (filename.lower().endswith(".docx")
                and body_id in filename.replace("-", "").replace(".", "").lower())

    def _publish_documents(self, unpack_dir: Path, dest_dir: Path, names: list[str]) -> None:
        """검증된 새 입력을 복구 가능한 공통 배치기로 게시한다."""
        publish_collected_documents(unpack_dir, dest_dir, names)

    def check_connectivity(self, doc_number: str | None = None) -> bool:
        """V-7: FTP 접근 가능 여부 확인. HTTP HEAD 요청.

        doc_number가 None이면 루트 URL만 확인.
        """
        url = self._root_url + "/"
        if doc_number:
            url = f"{self._doc_dir_url(doc_number)}/"
        try:
            resp = self._session.head(
                url, timeout=self._timeout, verify=require_tls_verification(self._verify),
                allow_redirects=True,
            )
            try:
                return resp.status_code < 400
            finally:
                resp.close()
        except requests.RequestException:
            return False
