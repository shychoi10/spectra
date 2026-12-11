#!/usr/bin/env python3
"""minutes_recognizer_common.py — 회의록 후보를 분류하고 파싱할 문서를 선택한다.

Spec: docs/common/process/internal_update_guide.md §2;
      docs/tsg/build/standards/meeting_id_normalization.md.
Ontology: 직접 적재하지 않음. 후속 회의·결정 적재는 ontology/schema/tdoc-ontology.ttl을 따른다.
Cycle: Phase-10의 원격 회의록 상태 확인 및 로컬 파싱 입력 선택.
배경: WG별 TDoc 접두사·draft 정책을 받아 파일명·인용 TDoc·저장 시각을 대조한다.
사용: WG core/minutes_recognizer.py의 MinutesRecognizer 인스턴스로 호출한다.
LLM 호출: 없음.
"""
from __future__ import annotations

import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence
from urllib.parse import unquote

from lxml import etree

PROJECT_ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
import decision_marks
import docx_text


RANK_FINAL = 3

RANK_PUBLISHED = 2

RANK_DRAFT = 1

_REPORT_DIR_RE = re.compile(r"reports?", re.IGNORECASE)

_ARCHIVE_DIR_RE = re.compile(r"history|histroy|archive", re.IGNORECASE)

_NOT_MINUTES_RE = re.compile(
    r"skeleton|tdoc[_\s-]*list|partlist|agenda|attendance|participants?[_\s-]*list"
    r"|votinglist|annex|^tmp$",
    re.IGNORECASE,
)

_REPORT_WORD_RE = re.compile(
    r"minutes[_\s-]*report|meeting[_\s-]*report|meetingreport|report", re.IGNORECASE
)

_DRAFT_RE = re.compile(r"draft", re.IGNORECASE)

_FINAL_RE = re.compile(r"final", re.IGNORECASE)

_MEETING_REPORT_SHAPE_RE = re.compile(
    r"minutes[_\s-]*report|meeting[_\s-]*report|meetingreport", re.IGNORECASE
)

_DECLARES_MEETING_RE = re.compile(r"(?:RAN\d\s*[#_\- ]\s*|#)\d{2,3}", re.IGNORECASE)

COVERAGE_MIN = 50

COVERAGE_BAND = (33, 96)

_TDOC_ID_RE = re.compile(r"R\d-\d{6,7}")

_W_P = f"{{{docx_text.W_NS}}}p"

_CORE_MODIFIED_TAG = "{http://purl.org/dc/terms/}modified"


class MinutesRecognizer:
    """하나의 WG 정책으로 회의록을 분류하고 로컬 파싱 입력을 선택한다.

    RAN1~4는 draft를 초안 상태로 구분한다. RAN5는 발행본에도 draft 이름을
    사용하는 정책을 유지한다. 정책은 WG 인스턴스마다 보관하며 공유 전역을 바꾸지 않는다.
    """

    def __init__(self, *, wg: str, draft_is_a_state: bool):
        if not re.fullmatch(r"RAN[1-5]", wg):
            raise ValueError(f"unsupported meeting WG: {wg}")
        if type(draft_is_a_state) is not bool:
            raise ValueError("draft_is_a_state must be a boolean")
        self.wg = wg
        self.draft_is_a_state = draft_is_a_state
        self._tdoc_only_re = re.compile(
            rf"^R{wg[-1]}[-_]\d{{6,7}}(?:[-_ ]*(?:rev|r|v)?\d+)?[^A-Za-z]*$",
            re.IGNORECASE,
        )


    def is_report_dir(self, name: str) -> bool:
        """회의 폴더 아래의 Report 또는 Reports 폴더인지 확인한다."""
        return bool(_REPORT_DIR_RE.fullmatch(name))

    def is_archive_dir(self, name: str) -> bool:
        """History·Histroy·Archive 보관 폴더인지 확인한다."""
        return bool(_ARCHIVE_DIR_RE.fullmatch(name))

    def archived(self, dir_names: Iterable[str]) -> int:
        """회의록 폴더 아래 경로의 폴더 이름들 가운데 보관 폴더가 있으면 1, 없으면 0."""
        return int(any((self.is_archive_dir(n) for n in dir_names)))

    def find_report_dirs(self, names: Iterable[str]) -> list[str]:
        """디렉토리 이름들 가운데 회의록 폴더를 고른다(정렬된 목록)."""
        return sorted((n for n in names if self.is_report_dir(n)))

    def is_known_non_minutes(self, filename: str) -> bool:
        """목록·부록처럼 회의록 후보에서 제외하는 파일명인지 확인한다."""
        return bool(_NOT_MINUTES_RE.search(Path(filename).stem))

    def classify(self, filename: str) -> int | None:
        """이름 하나를 순위로 옮긴다. 회의록이 아니거나 알아보지 못하면 None."""
        stem = Path(filename).stem
        if _NOT_MINUTES_RE.search(stem):
            return None
        if not (_REPORT_WORD_RE.search(stem) or self._tdoc_only_re.match(stem)):
            return None
        (draft, final) = (bool(_DRAFT_RE.search(stem)), bool(_FINAL_RE.search(stem)))
        if final and (not draft):
            return RANK_FINAL
        if draft and (not final):
            return RANK_DRAFT
        return RANK_PUBLISHED

    def sort_key(self, filename: str, in_archive: int=0) -> tuple:
        """원격 목록의 정렬 키. 보관 폴더 밖, 파일명의 숫자열, 원래 이름 순서로 비교한다.

        로컬 DOCX의 판본 비교는 newer의 TDoc 번호·저장 시각 대조도 사용한다.
        """
        plain = unquote(Path(filename).stem)
        digits = tuple((int(x) for x in re.findall('\\d+', plain)))
        return (-in_archive, digits, plain == Path(filename).stem, plain)

    def pick(self, filenames: Sequence[str], in_archive: Sequence[int] | None=None) -> str | None:
        """후보 가운데 회의록 한 건을 정한다. 없으면 None.

        `in_archive` 는 후보마다 보관 폴더 아래이면 1(`archived`), 아니면 0.
        """
        if in_archive is None:
            in_archive = [0] * len(filenames)
        if len(in_archive) != len(filenames):
            raise ValueError('회의록 후보와 보관 표지의 개수가 같아야 합니다')
        ranked = [(self.classify(f), d, f) for (f, d) in zip(filenames, in_archive)]
        ranked = [(r, d, f) for (r, d, f) in ranked if r is not None]
        if not ranked:
            return None
        return max(ranked, key=lambda t: (t[0], self.sort_key(t[2], t[1])))[2]

    def decide(self, filenames: Sequence[str], in_archive: Sequence[int] | None=None) -> dict:
        """회의록 발행 상태를 판정한다.

        status 는 넷이다.
          COMPLETE      확정본(또는 이 WG 에서 발행본에 해당하는 것)이 있다
          DRAFT         초안만 있다 — 아직 확정 전이다
          NOT_READY     회의록이 없다. 있는 것은 전부 회의록이 아닌 줄 아는 이름이다
          UNRECOGNIZED  알아보지 못하는 이름이 있다 — '없다'로 읽으면 안 된다
        """
        if in_archive is None:
            in_archive = [0] * len(filenames)
        best = self.pick(filenames, in_archive)
        if best is not None:
            rank = self.classify(best)
            if rank == RANK_DRAFT and self.draft_is_a_state:
                return {'status': 'DRAFT', 'file': best, 'reason': f'초안만 있습니다: {best}'}
            if rank == RANK_DRAFT:
                return {'status': 'COMPLETE', 'file': best, 'reason': f'{self.wg} 은 발행본을 draft 로 이름 짓습니다(DRAFT_IS_A_STATE=False): {best}'}
            return {'status': 'COMPLETE', 'file': best}
        unknown = [f for f in filenames if not self.is_known_non_minutes(f)]
        if unknown:
            shown = ', '.join(sorted(unknown)[:5])
            more = ' …' if len(unknown) > 5 else ''
            return {'status': 'UNRECOGNIZED', 'file': None, 'reason': f"알아보지 못하는 이름 {len(unknown)}건이 있습니다. '아직 발행되지 않음'과 구별해야 합니다: {shown}{more}"}
        if not filenames:
            return {'status': 'NOT_READY', 'file': None, 'reason': '회의록 폴더가 비어 있습니다'}
        return {'status': 'NOT_READY', 'file': None, 'reason': f'파일 {len(filenames)}건 모두 목록·템플릿 등 회의록 제외 규칙에 해당합니다'}

    def meeting_tdoc_ids(self, docs_dir: Path) -> set[str]:
        """Docs 폴더에 존재하는 TDoc 번호를 수집한다. 회의 소속 비율의 분모로 쓴다."""
        if not docs_dir.is_dir():
            return set()
        return {d.name for d in docs_dir.iterdir() if d.is_dir() and _TDOC_ID_RE.fullmatch(d.name)}

    def cited_tdoc_ids(self, path: Path) -> set[str] | None:
        """DOCX의 표시되는 본문에서 인용 TDoc 번호를 읽는다. 읽기 실패는 None이다.

        변경 추적의 삭제 문자와 필드 명령은 제외하고, 표·글상자의 문단도 읽는다.
        번호 표기는 decision_marks.tdoc_ids 규칙으로 정규화한다.
        """
        try:
            with zipfile.ZipFile(path) as z:
                body = docx_text.zip_part(z, 'word/document.xml')
            root = etree.fromstring(body, etree.XMLParser(huge_tree=True, resolve_entities=False))
        except (OSError, zipfile.BadZipFile, KeyError, etree.XMLSyntaxError):
            return None
        cited: set[str] = set()
        for p in root.iter(_W_P):
            cited.update(decision_marks.tdoc_ids(docx_text.final_text(p)))
        return cited

    def tdoc_coverage(self, path: Path, docs_dir: Path) -> float | None:
        """후보 본문이 회의의 TDoc을 인용한 비율(%). 회의 목록이나 본문이 없으면 None이다."""
        pool = self.meeting_tdoc_ids(docs_dir)
        if not pool:
            return None
        cited = self.cited_tdoc_ids(path)
        if cited is None:
            return None
        return len(cited & pool) * 100.0 / len(pool)

    def find_submitted_candidates(self, wg_root: Path, meeting_number: str, suffixes: Sequence[str] | None=None) -> list[str]:
        """다른 회의의 Docs에서 해당 회의의 회의록 후보를 찾는다.

        파일명이 해당 회의 번호를 포함하거나 회의 번호 없이 MeetingReport 형식을
        사용하면 후보로 삼는다. 다른 회의 번호를 명시한 파일은 포함하지 않는다.
        최종 소속 판정은 find_report에서 본문의 인용 TDoc을 대조하여 수행한다.
        """
        if not wg_root.is_dir() or not meeting_number:
            return []
        allowed = {s.lower() for s in suffixes} if suffixes is not None else None
        digits = re.search('\\d+', meeting_number)
        if not digits:
            return []
        num_re = re.compile(f'(?<!\\d){digits.group()}(?!\\d)')
        out: list[str] = []
        for docs in wg_root.glob('*/Docs'):
            if not docs.is_dir():
                continue
            for f in docs.rglob('*'):
                if not f.is_file():
                    continue
                if allowed is not None and f.suffix.lower() not in allowed:
                    continue
                name = unquote(f.name)
                if _REPORT_WORD_RE.search(name) and num_re.search(name):
                    out.append(str(f))
                elif _MEETING_REPORT_SHAPE_RE.search(name) and (not _DECLARES_MEETING_RE.search(Path(name).stem)):
                    out.append(str(f))
        return sorted(out)

    def walk_report_files(self, meeting_dir: Path) -> list[tuple[str, int]]:
        """로컬 회의 폴더에서 (파일 경로, 보관 폴더 아래이면 1 아니면 0) 목록을 모은다."""
        out: list[tuple[str, int]] = []
        if not meeting_dir.is_dir():
            return out
        for d in sorted(meeting_dir.iterdir()):
            if not (d.is_dir() and self.is_report_dir(d.name)):
                continue
            for f in sorted(d.rglob('*')):
                if f.is_file():
                    out.append((str(f), self.archived(f.relative_to(d).parts[:-1])))
        return out

    def saved_at(self, path: str) -> datetime | None:
        """DOCX 가 스스로 적은 마지막 저장 시각. 없거나 열지 못하거나 읽지 못하면 None.

        시간대가 없는 값은 UTC 로 읽는다(`dcterms:modified` 는 W3CDTF 이고 코퍼스의
        후보는 전부 `Z` 로 끝난다). 이름만 있고 파일이 없으면(원격 목록) None 이다.
        """
        try:
            with zipfile.ZipFile(path) as z:
                body = z.read('docProps/core.xml')
            root = etree.fromstring(body, etree.XMLParser(resolve_entities=False, no_network=True))
            modified = root.find(_CORE_MODIFIED_TAG)
        except (OSError, zipfile.BadZipFile, KeyError, etree.XMLSyntaxError, RuntimeError):
            return None
        if modified is None or modified.text is None:
            return None
        text = modified.text.strip()
        try:
            stamp = datetime.fromisoformat(text[:-1] + '+00:00' if text.endswith('Z') else text)
        except ValueError:
            return None
        return stamp if stamp.tzinfo is not None else stamp.replace(tzinfo=timezone.utc)

    def tdoc_order(self, filename: str) -> tuple[int, int] | None:
        """이름에 든 TDoc 번호를 (연도 두 자리, 일련번호)로. 번호가 없으면 None."""
        m = _TDOC_ID_RE.search(unquote(Path(filename).stem))
        if not m:
            return None
        number = m.group().split('-', 1)[1]
        return (int(number[:2]), int(number[2:]))

    def name_shape(self, filename: str) -> str:
        """파일명 숫자열을 제거한 형식. 같은 형식끼리 숫자열을 비교할 때 사용한다."""
        return re.sub('\\d+', '#', unquote(Path(filename).stem))

    def newer(self, f: str, g: str) -> bool:
        """같은 등급의 두 후보 가운데 `f` 가 `g` 보다 나중 판본인가. 가릴 수 없으면 거짓.

        다음 조건을 순서대로 적용하고 차이가 확인되면 결과를 반환한다.
        1. 두 TDoc 번호가 다르면 연도와 연도 내 일련번호를 비교한다.
           일련번호 자릿수가 달라도 연도가 먼저 비교된다.
        2. 숫자를 제외한 파일명 형식이 같으면 판본·날짜 숫자열을 비교한다.
        3. 두 문서의 저장 시각이 다르면 저장 시각을 비교한다.
        4. 차이를 판단할 수 없으면 sort_key의 숫자열·파일명을 비교한다.
        """
        (tf, tg) = (self.tdoc_order(f), self.tdoc_order(g))
        if tf is not None and tg is not None and (tf != tg):
            return tf > tg
        (kf, kg) = (self.sort_key(f), self.sort_key(g))
        if self.name_shape(f) == self.name_shape(g) and kf[1] != kg[1]:
            return kf[1] > kg[1]
        (sf, sg) = (self.saved_at(f), self.saved_at(g))
        if sf is not None and sg is not None and (sf != sg):
            return sf > sg
        return kf[1:] > kg[1:]

    def find_report(self, meeting_dir: Path, wg_root: Path | None=None, meeting_number: str | None=None, suffixes: Sequence[str] | None=None, log=None) -> Path | None:
        """선택 회의의 로컬 회의록과 다른 회의에 제출된 승인본을 비교한다.

        로컬 후보는 TDoc 목록·본문을 읽을 수 있으면 회의 소속 비율을 검사한다.
        다른 회의의 Docs에서 가져온 후보는 소속 비율을 측정할 수 있을 때만 포함한다.
        등급이 같으면 newer의 TDoc 번호·파일명·저장 시각 비교로 선택한다.
        판본을 구분할 수 없으면 로컬 후보를 유지한다. 보관 폴더 우선순위는
        로컬 후보 사이에만 적용한다.

        newer는 파일명 형식에 따라 비교 기준이 달라 추이성을 보장하지 않는다.
        따라서 정렬 비교자로 사용하지 않고 고정 순서로 한 번씩 비교한다.
        """
        say = log.info if log is not None else lambda *a, **k: None
        warn = log.warning if log is not None else lambda *a, **k: None
        entries = self.walk_report_files(meeting_dir)
        if suffixes is not None:
            allowed = {s.lower() for s in suffixes}
            entries = [e for e in entries if Path(e[0]).suffix.lower() in allowed]

        def ordered(pairs: Sequence[tuple[str, int]]) -> list[tuple[int, tuple, str]]:
            """후보를 등급·파일명 정렬 키로 나열하여 검사 순서를 고정한다."""
            r = [(self.classify(f), self.sort_key(f, d), f) for (f, d) in pairs]
            r = [t for t in r if t[0] is not None]
            r.sort(key=lambda t: (t[0], t[1]), reverse=True)
            return r
        docs_dir = meeting_dir / 'Docs'

        def local_belongs(f: str) -> bool:
            """로컬 후보는 인용 비율이 확인될 때 최소 비율을 적용한다."""
            covered = self.tdoc_coverage(Path(f), docs_dir)
            if covered is None:
                return True
            if covered < COVERAGE_MIN:
                warn('  로컬 후보의 TDoc 인용 비율 %.0f%%가 회의록 최소 기준 %d%%에 미달하여 제외합니다: %s', covered, COVERAGE_MIN, Path(f).name)
                return False
            return True

        def foreign_belongs(f: str) -> bool:
            """다른 회의의 제출본은 인용 비율을 측정하고 최소 비율을 적용한다."""
            covered = self.tdoc_coverage(Path(f), docs_dir)
            if covered is None:
                say('  TDoc 목록 또는 후보 본문을 읽을 수 없어 제출본을 제외합니다: %s', Path(f).name)
                return False
            if covered < COVERAGE_MIN:
                say('  소속 미달 %.0f%% — 이 회의의 회의록이 아닙니다: %s', covered, Path(f).name)
                return False
            if COVERAGE_BAND[0] < covered < COVERAGE_BAND[1]:
                say('  [재측정 신호] TDoc 인용 비율 %.0f%%가 추가 확인 구간(%d%%~%d%%)에 해당합니다. 회의록 또는 세션 보고서인지 확인하세요: %s', covered, COVERAGE_BAND[0], COVERAGE_BAND[1], Path(f).name)
            return True
        candidates = [(r, k[0], f, True) for (r, k, f) in ordered(entries)]
        if wg_root is not None and meeting_number:
            seen = {f for (f, _) in entries}
            candidates += [(r, 0, f, False) for (r, _k, f) in ordered([(f, 0) for f in self.find_submitted_candidates(wg_root, meeting_number, suffixes) if f not in seen])]

        def later(c: tuple, best: tuple) -> bool:
            if c[3] and best[3] and (c[1] != best[1]):
                return c[1] > best[1]
            return self.newer(c[2], best[2])
        for rank in sorted({c[0] for c in candidates}, reverse=True):
            best = None
            for c in (c for c in candidates if c[0] == rank):
                if best is not None and (not later(c, best)):
                    continue
                if local_belongs(c[2]) if c[3] else foreign_belongs(c[2]):
                    best = c
            if best is not None:
                if not best[3]:
                    say('  제출된 회의록 채택: %s', Path(best[2]).name)
                return Path(best[2])
        return None
