#!/usr/bin/env python3
"""
Phase-10 변경 감지 모듈. Spec §2.3 D-1~D-5 구현.

ChangeDetector: FTP 스캔 → processed_meetings 대조 → 미처리 회의 감지.
시나리오 C (전체 자동 실행)의 핵심 모듈.

Spec: docs/tsg/RAN/formal/RAN2/phase-10/design-spec/new_meeting_update.md §2.3.
Ontology: 정본 회의 ID와 처리 이력을 대조한다.
Cycle: 원격 목록 → 폴더 분류 → 후보 회의 → 회의록 완료 확인.
배경: 회의 이름과 같은 파일을 디렉터리로 오인하는 경로를 차단한다.
사용: pipelines.meeting_pipeline의 --auto 시나리오에서 호출한다.
LLM: 회의 후보는 목록 분류·정규화·범위와 처리 이력으로 판정한다.
"""

import logging
from dataclasses import dataclass
from urllib.parse import unquote

import requests
from bs4 import BeautifulSoup

from .config_loader import (
    PipelineConfig,
    StateManager,
    extract_meeting_number,
    normalize_meeting_id,
)

from source_http import describe_request_failure, source_headers
from tls_policy import require_tls_verification

# CA 설정은 requests의 표준 REQUESTS_CA_BUNDLE 환경변수를 따른다.

from . import minutes_recognizer

logger = logging.getLogger(__name__)


@dataclass
class NewMeeting:
    """미처리 회의 정보."""
    meeting_id: str         # canonical: RAN{N}#{number}
    ftp_folder: str         # FTP 폴더명: TSGR{N}_{number}
    report_status: str      # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR
    report_file: str | None = None


class ChangeDetector:
    """FTP 스캔으로 미처리 회의를 감지한다 (Spec §2.3).

    동작 흐름:
    1. FTP 루트 스캔 → TSGR{N}_* 폴더 목록 (D-1)
    2. 폴더명 → canonical 정규화 (D-3)
    3. 범위 필터: meeting_start ≤ 번호 ≤ meeting_end
    4. processed_meetings 대조 → 미처리 추출 (D-2)
    5. Report/ 확인 → Final Report 여부 (D-5)
    6. 오래된 회의 우선 정렬 (D-4)
    """

    def __init__(self, config: PipelineConfig, state: StateManager):
        require_tls_verification(config.ftp_verify_ssl)
        self._config = config
        self._state = state
        self._session = requests.Session()
        self._session.headers.update(source_headers())

    def close(self) -> None:
        """원격 목록 조회에 사용한 HTTP 세션을 닫는다."""
        self._session.close()

    # === D-1: 원격 저장소 접근 (FTP 루트 스캔) ===

    def _scan_ftp_root(self) -> list[str]:
        """FTP 루트에서 TSGR{N}_* 폴더명 목록을 반환한다.

        3GPP FTP 루트의 HTML을 파싱하여
        해당 WG의 TSGR{N}_ 접두사를 가진 디렉토리 링크를 추출한다.
        """
        url = self._config.ftp_base_url
        wg_num = self._config.wg[-1]  # "RAN2" → "2"
        prefix = f"TSGR{wg_num}_"
        logger.info("FTP 루트 스캔: %s (prefix=%s)", url, prefix)

        listing = self._list_entries(url)
        if listing is None:
            raise RuntimeError(f"FTP 루트 목록 접근 실패: {url}")
        _, subdirs = listing
        # 회의 후보는 디렉터리로 확인한 항목에서 고른다. 루트 목록의 분류를
        # 읽지 못한 경우는 _list_entries가 오류로 전달한다.
        entries = subdirs

        folders = []
        rejected = []

        for name in sorted(entries):
            if not name.upper().startswith(prefix.upper()):
                continue
            # 폴더명 문법은 normalize_meeting_id 한 곳에만 둔다. 스캐너가 제
            # 정규식을 따로 들면 둘이 어긋나 회의가 조용히 사라진다.
            if normalize_meeting_id(name, wg=self._config.wg):
                folders.append(name)
            else:
                rejected.append(name)

        if rejected:
            logger.info("회의 아님으로 제외한 %s* 폴더 %d개: %s",
                        prefix, len(rejected), ", ".join(sorted(rejected)[:5]))
        logger.info("FTP에서 %d개 %s* 폴더 발견", len(folders), prefix)
        return folders

    # === D-5: 회의 완료 확인 (Report/ 스캔) ===

    def _list_entries(self, url: str) -> tuple[set[str], set[str]] | None:
        """3GPP FTP 목록을 읽어 (파일명 집합, 하위 디렉터리명 집합)을 반환한다.

        항목 표의 행을 읽어 상위 경로·정렬 링크를 제외한다. 파일 여부는 링크의
        class="file"과 크기 칸을 함께 확인하고, 두 판정이 다르면 경고한다.
        표에서 항목을 읽지 못했는데 자식 링크가 있으면 별도 경로로 처리한다.
        FTP 루트는 파일·디렉터리 분류가 필수이므로 이 경우 예외를 발생시킨다.

        접근 실패는 None, 정상적으로 읽은 빈 목록은 빈 집합 두 개로 구분한다.
        """
        base = url if url.endswith("/") else url + "/"

        try:
            resp = self._session.get(
                base,
                verify=require_tls_verification(self._config.ftp_verify_ssl),
                timeout=self._config.ftp_timeout,
            )
            resp.raise_for_status()
        except requests.RequestException as e:
            logger.warning("FTP 목록 접근 실패: %s", describe_request_failure(e))
            return None

        soup = BeautifulSoup(resp.text, "html.parser")
        files: set[str] = set()
        subdirs: set[str] = set()
        for row in soup.find_all("tr"):
            cells = row.find_all("td")
            if len(cells) < 5:
                continue
            anchor = cells[2].find("a")
            href = unquote(anchor.get("href", "")) if anchor else ""
            name = href.rstrip("/").rsplit("/", 1)[-1] if href else ""
            if not name:
                continue
            by_class = "file" in (anchor.get("class") or [])
            by_size = bool(cells[4].get_text(strip=True))
            if by_class != by_size:
                logger.warning("목록 문법이 어긋납니다: %s%s — class=%s 크기칸=%r",
                               base, name, anchor.get("class"),
                               cells[4].get_text(strip=True))
            # 두 표지 중 하나라도 파일을 나타내면 파일 목록에 포함하여 누락을 막는다.
            (files if (by_class or by_size) else subdirs).add(name)

        if not files and not subdirs:
            # 표를 읽지 못한 것과 진짜 빈 폴더는 다르다. 자식 링크가 있는데 표에서
            # 아무것도 나오지 않았다면 문법이 어긋난 것이므로, 0 을 적지 않고
            # 알린 뒤 링크 쪽 판정으로 되돌아간다.
            prefix = unquote(base)
            loose = set()
            for link in soup.find_all("a"):
                href = unquote(link.get("href", ""))
                if not href.startswith(prefix):
                    continue
                rest = href[len(prefix):].strip("/")
                if rest and "/" not in rest:
                    loose.add(rest)
            if loose:
                if base.rstrip("/") == self._config.ftp_base_url.rstrip("/"):
                    raise RuntimeError(
                        f"FTP 루트 항목의 파일·디렉터리 분류를 읽지 못했습니다: {base}")
                logger.warning("목록 표를 읽지 못했습니다 — 링크 %d건을 항목으로 봅니다: %s",
                               len(loose), base)
                return loose, set()

        return files, subdirs

    def _list_docs(self, ftp_folder: str) -> set[str] | None:
        """회의 폴더 Docs/의 파일명 집합을 반환한다.

        같은 정본 ID의 폴더를 비교할 때 실제 문서만 비교하도록 하위 디렉터리를 제외한다.
        """
        listing = self._list_entries(f"{self._config.ftp_base_url}{ftp_folder}/Docs/")
        if listing is None:
            return None
        files, subdirs = listing
        if subdirs:
            logger.debug("%s/Docs/ 하위 디렉토리 %d건은 문서로 세지 않습니다: %s",
                         ftp_folder, len(subdirs), ", ".join(sorted(subdirs)))
        return files

    def _check_final_report(self, ftp_folder: str) -> dict:
        """회의록 발행 상태를 판정한다 (Spec §2.3 D-5).

        `core/minutes_recognizer`의 WG별 규칙으로 회의록 폴더를 찾고,
        파일명과 보관 폴더 여부를 전달하여 완료·초안·미인식 등의 상태를 받는다.
        원격 목록 접근 실패는 완료 상태 판정과 구분하여 ERROR로 반환한다.
        """
        meeting_url = f"{self._config.ftp_base_url}{ftp_folder}/"
        root = self._list_entries(meeting_url)
        if root is None:
            return {"status": "ERROR",
                    "reason": f"회의 폴더 목록을 읽지 못했습니다: {meeting_url}"}
        _, root_subdirs = root

        report_dirs = minutes_recognizer.find_report_dirs(root_subdirs)
        if not report_dirs:
            shown = ", ".join(sorted(root_subdirs)[:6]) or "(없음)"
            return {"status": "NOT_READY",
                    "reason": (f"회의록 폴더가 아직 없습니다"
                               f"(하위 디렉토리 {len(root_subdirs)}건: {shown})")}

        names: list[str] = []
        in_archive: list[int] = []
        for report_dir in report_dirs:
            dir_url = f"{meeting_url}{report_dir}/"
            listing = self._list_entries(dir_url)
            if listing is None:
                return {"status": "ERROR",
                        "reason": f"{report_dir}/ 목록을 읽지 못했습니다: {dir_url}"}
            files, subdirs = listing
            names.extend(files)
            in_archive.extend([0] * len(files))
            # 한 단계만 더 내려간다. 확정 회의록이 ZIP 이름의 폴더 안에 있는 회의가
            # 실제로 있고(RAN3#105bis), RAN4 는 `Report/Reports/` 를 쓴다. 보관 폴더
            # 표지를 판정에 함께 넘긴다 — `History/`·`Archive/` 가 최신을 이기지 않도록.
            # 깊이를 넘기면 zip 이름 폴더와 `Reports/` 의 판본까지 보관으로 낮아진다.
            for sub in sorted(subdirs):
                sub_listing = self._list_entries(f"{dir_url}{sub}/")
                if sub_listing is None:
                    return {"status": "ERROR",
                            "reason": f"회의록 하위 폴더 목록 접근 실패: {dir_url}{sub}/"}
                sub_files, _ = sub_listing
                names.extend(sub_files)
                in_archive.extend([minutes_recognizer.archived([sub])] * len(sub_files))

        return minutes_recognizer.decide(names, in_archive)

    # === 공개 API ===

    def scan_new_meetings(self, check_reports: bool = True) -> list[NewMeeting]:
        """미처리 회의 목록을 반환한다.

        Args:
            check_reports: True이면 각 미처리 회의의 Report/ 폴더를
                확인하여 COMPLETE인 것만 반환한다 (D-5).
                False이면 Report/ 확인 없이 미처리 목록 전체를 반환한다.

        Returns:
            NewMeeting 리스트. D-4에 따라 오래된 회의 우선 정렬.
        """
        # D-1: FTP 루트 스캔
        ftp_folders = self._scan_ftp_root()
        if not ftp_folders:
            logger.warning("FTP에서 TSGR%s_* 폴더를 찾지 못했습니다.", self._config.wg[-1])
            return []

        # D-2: 처리 이력 조회
        processed = set(self._state.get_processed_meetings())
        logger.info("처리 완료 회의: %d개", len(processed))

        # D-3: 정규화 + 범위 필터 + 미처리 추출
        candidates = []
        for folder in ftp_folders:
            canonical = normalize_meeting_id(folder, wg=self._config.wg)
            if not canonical:
                continue

            # 범위 필터
            try:
                num = extract_meeting_number(canonical)
            except ValueError:
                logger.debug("회의 번호 추출 실패 (건너뜀): %s", folder)
                continue

            if num < self._config.meeting_start or num > self._config.meeting_end:
                continue

            # 미처리 여부
            if canonical in processed:
                continue

            candidates.append((canonical, folder, num))

        logger.info("미처리 후보: %d개", len(candidates))

        if not candidates:
            return []

        # 개최 형식·개최지 표기가 다른 폴더가 같은 정본 회의 ID를 가리킬 수 있다.
        # Docs/ 파일 수가 가장 많은 폴더를 선택하되, 제외 폴더의 모든 파일이 선택
        # 폴더에도 있어야 한다. 고유 파일이 남거나 목록 조회에 실패하면 중단한다.
        grouped: dict[str, list[tuple[str, str, int]]] = {}
        for cand in candidates:
            grouped.setdefault(cand[0], []).append(cand)

        candidates = []
        for canonical, group in sorted(grouped.items()):
            if len(group) == 1:
                candidates.append(group[0])
                continue

            listings = {c[1]: self._list_docs(c[1]) for c in group}
            unreachable = sorted(f for f, docs in listings.items() if docs is None)
            if unreachable:
                raise RuntimeError(
                    f"{canonical}: 중복 회의 폴더의 Docs/ 목록 접근 실패: "
                    + ", ".join(unreachable))

            ranked = sorted(group, key=lambda c: (-len(listings[c[1]]), c[1]))
            winner = ranked[0]
            won = listings[winner[1]]
            candidates.append(winner)
            for loser in ranked[1:]:
                lost = sorted(listings[loser[1]] - won)
                if lost:
                    logger.error(
                        "%s: %s(%d건) 를 쓰면 %s 에만 있는 문서 %d건을 잃습니다 — %s%s",
                        canonical, winner[1], len(won), loser[1], len(lost),
                        ", ".join(lost[:10]),
                        " …" if len(lost) > 10 else "")
                    raise RuntimeError(
                        f'{canonical}: 중복 회의 폴더에 고유 문서가 있습니다. '
                        f'{loser[1]}: {", ".join(lost)}. '
                        'Docs/ 구성을 확인하고 사용할 원본 폴더를 명시하세요.')
                else:
                    logger.warning(
                        "같은 회의를 가리키는 폴더가 여럿입니다: %s — 문서 %d건인 %s 를 쓰고"
                        " %s(%d건) 는 제외합니다. 제외분은 모두 %s 에도 있습니다.",
                        canonical, len(won), winner[1], loser[1],
                        len(listings[loser[1]]), winner[1])

        if len(candidates) != len(grouped):
            raise RuntimeError(
                f"중복 정리 후 회의 수 불일치: {len(candidates)} ≠ {len(grouped)}")

        # D-4: 오래된 회의 우선 정렬 (회의 번호 오름차순)
        # 같은 번호의 bis 회의는 원래 회의 뒤에 위치 (b suffix)
        candidates.sort(key=lambda x: (x[2], x[0]))

        # D-5: Report/ 확인
        results = []
        for canonical, folder, _ in candidates:
            if check_reports:
                report = self._check_final_report(folder)
                status = report["status"]
                if status == "ERROR":
                    raise RuntimeError(f"{canonical}: {report.get('reason', '회의록 조회 실패')}")
                report_file = report.get("file")

                if status != "COMPLETE":
                    # 왜 제외했는지를 함께 남긴다. UNRECOGNIZED 는 "아직 발행되지
                    # 않았다"가 아니라 "이 이름을 알아보지 못한다"는 뜻이라,
                    # 상태 낱말만 적으면 문법이 바뀐 날 조용히 미발행으로 읽힌다.
                    logger.info("미완료 회의 제외: %s (%s) — %s", canonical, status,
                                report.get("reason", "사유 없음"))
                    continue
            else:
                status = "UNCHECKED"
                report_file = None

            results.append(NewMeeting(
                meeting_id=canonical,
                ftp_folder=folder,
                report_status=status,
                report_file=report_file,
            ))

        logger.info("처리 대상 신규 회의: %d개", len(results))
        return results
