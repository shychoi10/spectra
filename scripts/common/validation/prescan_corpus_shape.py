#!/usr/bin/env python3
"""사전 스캔 — WG별 원본 코퍼스의 파일 구조와 표기 분포를 측정한다.

Spec 작성 전 `docs/common/process/spec_writing_process_checklist.md`의 코퍼스 확인에 사용한다.
파일명 문법, 회의 디렉토리, 문서 형식과 수를 집계하고 기준 WG의 집계와 비교한다.
측정 결과를 Spec에 반영할지는 검토자가 결정한다.

회의 접두사, TDoc 문법, 코퍼스·로그 경로는 `common/axis.py` 레지스트리에서 읽는다.
TDoc 목록의 읽기 규칙은 `check_tdoc_input_coverage.workbook_tdocs`를 사용하고,
목록 파일의 회의 번호는 `check_meeting_folders.extract_tdoc_list_meeting_num`으로 해석한다.
실제 처리 파이프라인의 파일 탐색 규칙은 해당 모듈에서 불러와 대조한다.

측정하지 못한 대상과 사유는 `ScanLedger`에 기록한다. 입력 디렉토리 부재,
지원 문법 밖 이름, 읽기 오류와 빈 입력을 분리해 보고하고 각 절에 `absences`와
`vacuous`를 싣는다. 사전 스캔이 정의되지 않은 Phase는 거부한다.

비교할 때 대소문자를 정규화하되 원래 철자의 차이도 별도로 집계한다.
알려진 형식과 맞지 않는 이름도 별도 항목으로 남긴다. 정규화 후의 일치가
원문 식별자의 일치인지 판단하는 기준은 Spec에서 정한다.

사용:
  python3 prescan_corpus_shape.py --wg RAN2 --phase 0 --reference RAN1
  python3 prescan_corpus_shape.py --wg RAN2 --phase 0 --stdout
  python3 prescan_corpus_shape.py --wg RAN2 --phase 3 --consumer RAN1 --reference RAN1

`--consumer`는 적용할 읽기 규칙을 제공하는 파이프라인이며,
`--reference`는 같은 기준으로 집계해 비교할 파티션이다."""

from __future__ import annotations

import argparse
import functools
import io
import json
import os
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import NamedTuple

_REPO = Path(__file__).resolve().parents[3]
_SCRIPTS_COMMON = _REPO / "scripts" / "common"
for _package in ("common", "data-integrity", "validation"):
    sys.path.insert(0, str(_SCRIPTS_COMMON / _package))
import axis  # noqa: E402
sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.atomic_io import write_text_atomic
from common.docx_reader import main_part
from check_meeting_folders import extract_tdoc_list_meeting_num  # noqa: E402
from check_tdoc_input_coverage import WORKBOOK_SUFFIXES, workbook_tdocs  # noqa: E402

# 사용 코드(이식 대상 파이프라인)가 **스스로 선언한 읽기 규칙**은 여기에 베끼지 않고 그 모듈에서
# 직접 부른다. 베끼는 순간 같은 규칙의 두 번째 구현이 생기고, 사용 코드가 규칙을 고쳐도 이 쪽은
# 옛 읽기 규칙으로 계속 측정한다(`lesson_second_implementation_of_reading_rule`).
# 아래 둘은 WG 를 타지 않는 자리(`RAN/formal/common`)에 산다. `verify_wg`/`TS_DIR` 처럼 RAN 축을
# 고정해 둔 이름도 그 모듈에 있으나 여기서는 부르지 않는다 — 쓰는 것은 발견 규칙뿐이다.
sys.path.insert(0, str(_REPO / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-0"))
import ts_cover_metadata  # noqa: E402
import ts_release_slots  # noqa: E402


def _ts_parser_path(consumer: str) -> Path:
    """자료를 처리할 WG의 TSG를 레지스트리에서 읽어 TS 파서 경로를 반환한다.

    모듈 로드와 release glob 확인에 같은 경로를 사용한다.
    레지스트리에 없는 WG는 axis.tsg_of에서 예외로 보고한다."""
    return (_REPO / "scripts" / "tsg" / axis.tsg_of(consumer) / "formal" / consumer
            / "phase-3" / "ts-parser" / "parse_ts_docx.py")


@functools.lru_cache(maxsize=None)
def _reference_parser(wg: str):
    """WG별 TS 파서를 파일 경로로 로드한다.

    같은 파일 이름을 쓰는 WG 파서가 모듈 캐시를 공유하지 않도록 WG별 이름을 사용한다."""
    path = _ts_parser_path(wg)
    if not path.is_file():
        return None
    return _load_muted(path, f"_ref_parse_ts_docx_{wg}")

PROJECT_ROOT = axis.PROJECT_ROOT

#: 숫자를 지운 이름꼴. 파일명 하나하나가 아니라 **몇 가지 모양이 있는가**를 보기 위한 접기다.
_DIGITS = re.compile(r"\d+")

#: 파일명 안의 낱말. 판별 어휘를 규칙으로 심지 않고 실측하기 위한 것이다.
_WORD = re.compile(r"[A-Za-z]{2,}")

#: 조각 속 숫자·글자 덩어리. 산문 조각을 꼴로 접을 때 둘을 한 번에 지운다.
_RUNS = re.compile(r"[0-9]+|[A-Za-z]+")

#: 조각 양끝의 비-영숫자. 식별자의 일부가 될 수 없는 자리다.
_OUTER_NON_ALNUM = re.compile(r"^[^0-9A-Za-z]+|[^0-9A-Za-z]+$")

#: 접두를 벗긴 나머지에서 회의 번호와 그 뒤를 가른다.
_NUMBER_THEN_REST = re.compile(r"^(\d+)(.*)$")

#: 회의 폴더 꼬리에 붙을 수 있는 개최 연월(`_YYYY-MM`). 이 꼴 밖에서 꼬리에 남은
#: 숫자는 따로 이름을 적는다 — 다른 날짜 표기가 "날짜 꼬리 없음" 으로 흡수되지 않게.
_DATE_TAIL = re.compile(r"_(\d{4})-(\d{2})$")

#: 이름을 조각으로 가른다. 회의 폴더 꼬리에서는 번호에 붙은 표기와 구분자 뒤 조각을 가르고,
#: 파일명에서는 TDoc 번호가 이름 **속에** 박혀 있는지를 레지스트리 문법으로 조각마다 묻는다
#: (문법 자체는 새로 쓰지 않는다).
_NAME_PIECES = re.compile(r"[_\s]+")

#: 회의 폴더 바로 아래 이름은 3GPP FTP 배치가 정한다. 표기 형식은 두 갈래로 접는다 —
#: 대소문자와 복수형
#: (`Reports/`; `docs/tsg/build/phase-0/step_1_meetings.md`). 그래서 **접어서** 맞대고,
#: 선언 밖 이름은 따로 센다 — 새 표기 형식이 "리포트 없음" 으로 흡수되지 않게.
_MEETING_CHILDREN = {"docs": ("docs",), "report": ("report", "reports")}
_ROLE_OF = {spelling: role for role, spellings in _MEETING_CHILDREN.items()
            for spelling in spellings}

#: HTML 이 글을 문단으로 가르는 자리. 이름은 손으로 고른 어휘가 아니라 HTML 표준의 블록
#: 원소다. 안쪽 것이 문단이 되므로 `table`·`ul` 같은 상위 태그를 함께 두어도 겹치지 않는다.
_MARKUP_BLOCKS = frozenset({
    "address", "article", "aside", "blockquote", "caption", "dd", "div", "dl", "dt",
    "figcaption", "figure", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header",
    "li", "main", "nav", "ol", "p", "pre", "section", "table", "tbody", "td", "tfoot",
    "th", "thead", "tr", "ul",
})

#: 안을 열어 보는 아카이브 확장자. 비교 직전에 접는다(`.ZIP` 이 부재가 되지 않게).
_ARCHIVE = ".zip"

#: macOS 가 zip 에 끼워 넣는 자원 포크. 이름이 `._x.docx` 꼴이라 형식 집합을 오염시키므로
#: 집합에는 넣지 않되 **따로 센다**(`docs/tsg/build/phase-0/step_4_extraction.md` 알려진 이슈 4).
_MACOS_FORK = "__MACOSX/"


def _shape(name: str) -> str:
    """파일명에서 숫자를 N으로 치환하고 나머지 문자는 유지한다.

    파일명 형식 집계에 사용한다. 산문 조각·폴더명 접미사·셀 값의 형식 집계에는
    문자도 W로 치환하는 _token_shape를 사용한다."""
    return _DIGITS.sub("N", name)


def _token_shape(piece: str) -> str:
    """산문 조각의 연속된 숫자는 N, 영문자는 W로 치환한다.

    숫자와 영문자에 하나의 정규식을 적용해, 숫자 치환 결과 N이 다시 W로
    치환되는 것을 방지한다. 영문자열과 숫자열은 치환하고 다른 문자는 유지한다."""
    return _RUNS.sub(lambda m: "N" if m.group()[0].isdigit() else "W", piece)


def _shed_outer(piece: str) -> str:
    """조각 양끝의 비영숫자를 제거하고 식별자 내부의 하이픈 등은 보존한다."""
    return _OUTER_NON_ALNUM.sub("", piece)


def _grammar_split(piece: str, grammar: re.Pattern[str], prefix: str) -> tuple[str, str]:
    """레지스트리 문법 대조 결과와 식별자 핵을 반환한다.

    원문 일치, 바깥 문장부호를 제거한 후 일치, 접두가 있으나 문법 불일치를 구분한다."""
    if grammar.match(piece):
        return "맞음", piece
    core = _shed_outer(piece)
    if core != piece and grammar.match(core):
        return "바깥부호를 떼면 맞음", core
    if prefix.casefold() in core.casefold():
        return "문법 밖", core
    return "해당 없음", core


#: 확장자가 없는 이름의 형식 표지. 빈 문자열로 두면 형식 집합을 `"+".join` 으로 이은 이름이
#: "아무것도 없음" 과 같은 글자가 되어, 확장자 없는 멤버만 든 아카이브가 빈 아카이브로 접힌다.
_NO_SUFFIX = "(확장자 없음)"

#: 멤버가 하나도 없는 아카이브와 열지 못한 아카이브의 형식 표지. 회의의 형식 집합에 넣지 않으면
#: 빈 zip 이나 깨진 zip 만 둔 회의가 파일이 아예 없는 회의와 한 집합으로 묶인다.
_EMPTY_ARCHIVE = "(빈 아카이브)"
_UNREADABLE_ARCHIVE = "(열 수 없음)"


def _suffix(name: str) -> str:
    """확장자를 소문자로 반환하며, 확장자가 없으면 _NO_SUFFIX를 반환한다."""
    return PurePosixPath(name).suffix.lower() or _NO_SUFFIX


def _suffix_spelling(name: str) -> str | None:
    """원래 확장자와 소문자 표기가 다르면 원래 확장자를 반환한다.

    대소문자를 구분하는 사용 코드의 파일 선택과 비교하도록 원래 표기를 보존한다."""
    raw = PurePosixPath(name).suffix
    return raw if raw != raw.lower() else None


def _ranked(counter: Counter) -> dict:
    """많은 순, 같으면 이름 순. `most_common` 은 동률을 삽입 순서로 두는데, 삽입 순서가 집합
    순회에서 오면 문자열 해시가 프로세스마다 달라 같은 입력이 다른 바이트를 낸다."""
    return dict(sorted(counter.items(), key=lambda kv: (-kv[1], str(kv[0]))))


def _closed_fork(*branches: str) -> Counter:
    """미리 알려진 분류 항목을 0으로 초기화한 집계를 반환한다.

    관측되지 않은 항목도 산출물에 남겨 미측정 항목과 구분한다."""
    return Counter(dict.fromkeys(branches, 0))


def _rel(path: Path) -> str:
    """기록에 적는 경로는 루트에서 본 상대경로다 — 레지스트리는 절대경로를 돌려준다(§5.6)."""
    return str(path.relative_to(PROJECT_ROOT))


def _corpus(wg: str, doc_type: str, slot: str | None = None) -> Path:
    return axis.tree_path("corpus", wg=wg, doc_type=doc_type, slot=slot)


def _meetings(wg: str) -> list[Path] | None:
    """회의 폴더 목록. 검사 대상이 없으면 빈 목록이 아니라 None — 부재와 0 건을 가른다."""
    base = _corpus(wg, "meetings", "source")
    return sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else None


def _unmeasured(ledger: axis.ScanLedger, surface: Path) -> dict:
    """입력 디렉토리 부재를 기록하고 measured=False와 원장의 부재 정보를 반환한다."""
    ledger.absent(_rel(surface), "디렉토리 없음 — 이 표면은 측정되지 않았다")
    return {"measured": False, "reason": f"{_rel(surface)} 없음",
            "absences": ledger.absences, "vacuous": ledger.vacuous}


def _name_empty_surface(ledger: axis.ScanLedger, surface: Path, targets: str) -> None:
    """집계 대상과 부재 기록이 모두 없으면 빈 입력 디렉토리를 부재로 기록한다."""
    if not ledger.scanned and not ledger.absences:
        ledger.absent(_rel(surface), f"표면은 있으나 {targets} 0 — 판정한 것이 없다")


def _meeting_number(folder: str, wg: str) -> int | None:
    rest = axis.strip_meeting_prefix(folder, wg)
    if rest is None:
        return None
    m = _NUMBER_THEN_REST.match(rest.lstrip("_"))
    return int(m.group(1)) if m else None


def _meeting_children(meeting: Path) -> dict[str, list[Path]]:
    """선언된 역할별 하위 디렉토리. 대소문자만 다른 두 벌이 한 회의에 함께 있을 수 있으므로
    (리눅스) 하나를 고르지 않고 전부 돌려준다."""
    by_role: dict[str, list[Path]] = {role: [] for role in _MEETING_CHILDREN}
    for child in sorted(meeting.iterdir()):
        role = _ROLE_OF.get(child.name.casefold())
        if role is not None and child.is_dir():
            by_role[role].append(child)
    return by_role


def _members(archive: zipfile.ZipFile) -> tuple[list[str], int]:
    """디렉토리 항목과 자원 포크를 뺀 멤버 이름, 그리고 따로 센 자원 포크 수."""
    names = [n for n in archive.namelist() if not n.endswith("/")]
    kept = [n for n in names if not n.startswith(_MACOS_FORK)]
    return kept, len(names) - len(kept)


def _fork_marker_elsewhere(names: list[str]) -> list[str]:
    """제외되지 않은 멤버 중 대소문자를 무시하면 자원 포크 표지가 포함된 이름을 반환한다.

    자원 포크 제외는 원래 접두사가 정확히 일치할 때만 적용하므로,
    다른 대소문자나 하위 경로의 표지를 별도로 집계한다."""
    marker = _MACOS_FORK.casefold()
    return [n for n in names if marker in n.casefold()]


def _nested_suffixes(archive: zipfile.ZipFile, member: str) -> list[str] | str:
    """zip 속 zip 의 안쪽 확장자 집합. 못 열면 사유 문자열 — 빈 목록과 섞이지 않게.

    멤버가 없으면 빈 목록이 아니라 `_EMPTY_ARCHIVE` 하나다. 빈 목록은 형식 집합에 아무것도
    더하지 않아 "열어 보니 비어 있음" 이 "열어 보지 않음" 과 같아진다.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(archive.read(member))) as inner:
            names, _ = _members(inner)
        return sorted({_suffix(n) for n in names}) or [_EMPTY_ARCHIVE]
    except Exception as exc:  # 측정 도구다: 어떤 실패든 이름을 붙여 남긴다
        return f"열 수 없음: {type(exc).__name__}"


def _raise_walk_error(error: OSError) -> None:
    """읽지 못한 하위 디렉토리를 빈 측정으로 게시하지 않도록 스캔을 중단한다."""
    raise error


def _files_below(directory: Path) -> tuple[list[Path], list[str]]:
    """디렉토리 아래 모든 파일(깊이 무관)과, 내려가지 않은 심링크 디렉토리의 이름.

    `os.walk` 는 심링크 디렉토리로 내려가지 않는다. 그 자리를 함께 돌려주지 않으면 그 아래
    파일은 계수에서 조용히 빠진다.
    """
    files: list[Path] = []
    not_walked: list[str] = []
    for dirpath, dirnames, filenames in os.walk(directory, onerror=_raise_walk_error):
        dirnames.sort()
        here = Path(dirpath)
        not_walked += [_rel(here / d) for d in dirnames if (here / d).is_symlink()]
        files += [here / name for name in sorted(filenames)]
    return files, not_walked


def _grammar_pieces(name: str, grammar: re.Pattern[str],
                    prefix: str) -> tuple[list[tuple[str, str]], list[str]]:
    """이름 조각을 TDoc 문법 일치 후보와 접두만 포함하는 문법 불일치 후보로 나눈다.

    일치 후보는 바깥 문장부호를 제거한 값과 원래 표기를 함께 반환한다.
    실제 TDoc 존재 여부는 호출자가 Docs 파일명과 목록 식별자에 대조한다."""
    matched: list[tuple[str, str]] = []
    near: list[str] = []
    for piece in _NAME_PIECES.split(PurePosixPath(name).stem):
        verdict, core = _grammar_split(piece, grammar, prefix)
        if verdict in ("맞음", "바깥부호를 떼면 맞음"):
            matched.append((core, piece))
        elif verdict == "문법 밖":
            near.append(core)
    return matched, near


def _piece_group(group: list[dict], prefix_len: int) -> dict:
    return {
        "pieces": len(group),
        "meetings": len({p["member"].split("/")[0] for p in group}),
        "number_digit_widths": _ranked(Counter(str(len(p["piece"]) - prefix_len) for p in group)),
    }


def _classify_pieces(pieces: list[dict], near: list[dict], wg: str) -> dict:
    """리포트 멤버의 번호 후보를 전체 회의의 Docs 파일명과 목록 식별자에 대조한다.

    먼저 원래 대소문자로 비교하고, 대소문자를 통일해야 일치하는 후보는 별도로 센다."""
    index, listed_owners = _docs_index(wg), _listed_owners(wg)
    folded_disk, folded_listed = _casefold_keys(index.owners), _casefold_keys(listed_owners)
    for piece in pieces:
        piece["on_disk_in"] = sorted(index.owners.get(piece["piece"], ()))
        piece["listed_in"] = sorted(listed_owners.get(piece["piece"], ()))
    found = [p for p in pieces if p["on_disk_in"] or p["listed_in"]]
    nowhere = [p for p in pieces if not (p["on_disk_in"] or p["listed_in"])]
    offsets = Counter()
    for piece in found:
        report_number = _meeting_number(piece["member"].split("/")[0], wg)
        for owner in sorted(set(piece["on_disk_in"]) | set(piece["listed_in"])):
            owner_number = _meeting_number(owner, wg)
            offsets["번호 없음" if None in (report_number, owner_number)
                    else str(owner_number - report_number)] += 1
    prefix = axis.tdoc_prefix(wg)
    prefix_len = len(prefix)
    return {
        "member_name_pieces_matching_tdoc_grammar": {
            "prefix_spelling_differs_from_registry": [
                p["member"] for p in pieces if not p["piece"].startswith(prefix)],
            "written_with_outer_punctuation": [
                p["member"] for p in pieces if p["piece"] != p["as_written"]],
            "found_on_an_identity_surface": {**_piece_group(found, prefix_len),
                                             "owner_number_minus_report_number": _ranked(offsets)},
            "found_on_no_identity_surface": {
                **_piece_group(nowhere, prefix_len),
                "found_only_when_case_folded": [
                    p["member"] for p in nowhere
                    if p["piece"].casefold() in folded_disk or p["piece"].casefold() in folded_listed],
            },
            "where": pieces,
        },
        "member_name_pieces_near_tdoc_grammar": {
            "pieces": len(near),
            # 문법 밖 조각도 레지스트리 접두사는 포함한다. 숫자만 치환해 `E`·`AHE`·`rN` 등
            # 문법 이탈 표기를 구분한다. 형식 종류 수가 해당 회의 수보다 작을 때
            # _reused_vocabulary가 형식별 출현 횟수를 반환한다.
            "skeletons": _reused_vocabulary(
                Counter(_shape(p["piece"]) for p in near),
                len({p["member"].split("/")[0] for p in near})),
            "where": near,
        },
    }


def scan_meeting_folders(wg: str) -> dict:
    """회의 폴더명이 실제로 어떤 조각으로 이루어져 있는가."""
    base = _corpus(wg, "meetings", "source")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/source")
    if not base.is_dir():
        return _unmeasured(ledger, base)

    entries = sorted(base.iterdir())
    folders = [p.name for p in entries if p.is_dir()]
    # 이 층의 낱파일(수집기가 남긴 목록 따위)은 회의가 아니지만, 거르기만 하고 적지 않으면
    # 이 층에 무엇이 더 있었는지가 리포트에서 사라진다.
    loose = [p.name for p in entries if not p.is_dir()]
    prefixes = axis.meeting_folder_prefixes(wg)

    by_number: dict[str, list[str]] = {}
    tail_shapes = Counter()
    glued = Counter()
    after_separator = Counter()
    date_tails = 0
    digits_outside_date: list[str] = []
    prefix_unmatched: list[str] = []
    prefix_spellings: dict[str, list[str]] = {}
    number_missing: list[str] = []
    for name in folders:
        ledger.expect(name)
        rest = axis.strip_meeting_prefix(name, wg)
        if rest is None:
            prefix_unmatched.append(name)
            ledger.absent(name, "레지스트리의 어느 회의 폴더 접두와도 맞지 않음")
            continue
        # 접두사 인식은 대소문자를 무시하므로, 제거된 접두사를 원래 철자로 다시 대조해
        # 대소문자 차이를 기록한다. 접두사 제거에는 레지스트리 함수를 그대로 사용한다.
        head = name[:len(name) - len(rest)]
        if head not in prefixes:
            prefix_spellings.setdefault(head, []).append(name)
        rest = rest.lstrip("_")
        if _DATE_TAIL.search(rest):
            date_tails += 1
        m = _NUMBER_THEN_REST.match(rest)
        if not m:
            # 접두는 맞았는데 번호가 없다 — 접두가 안 맞은 폴더와 한 목록에 두면 원인이 섞인다.
            number_missing.append(name)
            ledger.absent(name, "접두 뒤에 회의 번호가 없음")
            continue
        ledger.scan(name)
        number, tail = m.group(1), m.group(2)
        by_number.setdefault(number, []).append(name)
        # 번호 바로 뒤 조각은 원래 값으로 세고, 구분자 뒤 조각과 접미 전체는
        # _token_shape로 정규화한다. 번호와 구분자 사이가 비어 있는 경우도 별도로 남긴다.
        tail_shapes[_token_shape(tail)] += 1
        glued_piece, *later_pieces = _NAME_PIECES.split(tail)
        glued[glued_piece] += 1
        for piece in later_pieces:
            after_separator[_token_shape(piece) or "(빈 조각)"] += 1
        if _DIGITS.search(_DATE_TAIL.sub("", tail)):
            digits_outside_date.append(name)

    siblings = {n: v for n, v in sorted(by_number.items(), key=lambda kv: int(kv[0]))
                if len(v) > 1}
    _name_empty_surface(ledger, base, "회의 폴더")
    return {
        "measured": True,
        "path": _rel(base),
        "registry_prefixes": list(prefixes),
        "folders": len(folders),
        "non_directory_entries": loose,
        "distinct_meeting_numbers": len(by_number),
        "prefix_unmatched": prefix_unmatched,
        "prefix_spelling_differs_from_registry": prefix_spellings,
        "number_missing_after_prefix": number_missing,
        "date_suffix_folders": date_tails,
        "digits_outside_date_tail": digits_outside_date,
        # 빈 문자열 키 = 그 자리에 아무것도 없음(꼬리가 없거나, 번호 바로 뒤가 구분자).
        "tail_after_number_shapes": _ranked(tail_shapes),
        "suffix_glued_to_number": _ranked(glued),
        "piece_shapes_after_separator": _ranked(after_separator),
        "numbers_with_multiple_folders": siblings,
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_meeting_layout(wg: str) -> dict:
    """회의 폴더 **안**이 어떤 하위 디렉토리와 어떤 파일 형식으로 채워져 있는가."""
    surface = _corpus(wg, "meetings", "source")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/layout")
    meetings = _meetings(wg)
    if meetings is None:
        return _unmeasured(ledger, surface)

    children = Counter()
    spellings = {role: Counter() for role in _MEETING_CHILDREN}
    undeclared = Counter()
    declared_but_not_dir: list[str] = []
    several: dict[str, list[str]] = {}
    without = {role: [] for role in _MEETING_CHILDREN}
    docs_subdirs = Counter()
    suffixes = Counter()
    non_tdoc_shapes = Counter()
    docs_counts: list[tuple[int, str]] = []
    tdoc_digit_widths = Counter()
    report_subdirs = Counter()
    report_shapes = Counter()
    report_words = Counter()
    word_spellings: dict[str, Counter] = {}
    report_per_meeting = Counter()
    subdir_shapes = Counter()
    subdir_files = 0
    not_walked: list[str] = []
    docs_spellings = Counter()
    prefix_spellings: dict[str, list[str]] = {}
    tdoc_pat = axis.tdoc_pattern(wg)
    prefix = axis.tdoc_prefix(wg)

    for meeting in meetings:
        ledger.expect(meeting.name)
        for child in meeting.iterdir():
            children[child.name] += 1
            role = _ROLE_OF.get(child.name.casefold())
            if role is None:
                undeclared[child.name] += 1
            elif child.is_dir():
                spellings[role][child.name] += 1
            else:
                declared_but_not_dir.append(f"{meeting.name}/{child.name}")
        by_role = _meeting_children(meeting)
        for role, dirs in by_role.items():
            if not dirs:
                without[role].append(meeting.name)
            elif len(dirs) > 1:
                several.setdefault(meeting.name, []).extend(d.name for d in dirs)

        if by_role["docs"]:
            n = 0
            for docs in by_role["docs"]:
                for f in docs.iterdir():
                    if f.is_dir():
                        docs_subdirs[f.name] += 1
                        continue
                    n += 1
                    suffixes[_suffix(f.name)] += 1
                    spelling = _suffix_spelling(f.name)
                    if spelling:
                        docs_spellings[spelling] += 1
                    # 레지스트리의 TDoc 정규식은 **번호**(`^S2-\d+$`)를 판정한다 —
                    # 확장자가 붙은 파일명을 그대로 먹이면 전량이 '아님' 으로 떨어진다.
                    if tdoc_pat.match(f.stem):
                        tdoc_digit_widths[len(f.stem) - len(prefix)] += 1
                        # 문법은 접두의 대소문자를 접어 받아들인다. 받아들인 이름의 접두가 레지스트리
                        # 철자와 다른지 적지 않으면, 글자 그대로 맞대는 사용 코드에게 이 파일은 부재다.
                        if not f.stem.startswith(prefix):
                            prefix_spellings.setdefault(meeting.name, []).append(f.name)
                    else:
                        non_tdoc_shapes[_shape(f.name)] += 1
            docs_counts.append((n, meeting.name))

        if by_role["report"]:
            files = []
            for report in by_role["report"]:
                for f in sorted(report.iterdir()):
                    if not f.is_dir():
                        files.append(f.name)
                        continue
                    report_subdirs[f.name] += 1
                    # 하위 디렉토리를 이름만 세고 넘어가면 그 안의 파일이 리포트 계수에서 통째로
                    # 빠진다. 깊이와 무관하게 내려가 이름꼴을 리포트 디렉토리 기준 경로와 함께 센다.
                    below, skipped = _files_below(f)
                    not_walked += skipped
                    for g in below:
                        subdir_shapes[f"{g.relative_to(report).parent.as_posix()}/{_shape(g.name)}"] += 1
                    subdir_files += len(below)
            for name in files:
                report_shapes[_shape(name)] += 1
                # 어느 낱말이 판본을 가르는지는 WG 마다 같으리라는 보장이 없다
                # (RAN 은 Final/Draft). 규칙을 심지 않고 **어휘를 센다** — 무엇이
                # 판별자인지는 이 분포를 보고 사람이 정한다.
                for token in _WORD.findall(name):
                    report_words[token.lower()] += 1
                    word_spellings.setdefault(token.lower(), Counter())[token] += 1
            report_per_meeting[len(files)] += 1
        ledger.scan(meeting.name)

    docs_counts.sort()
    _name_empty_surface(ledger, surface, "회의 폴더")
    return {
        "measured": True,
        "meetings": len(meetings),
        "meeting_child_names": _ranked(children),
        "declared_child_spellings": {r: list(s) for r, s in _MEETING_CHILDREN.items()},
        "child_spellings_seen": {r: _ranked(c) for r, c in spellings.items()},
        "undeclared_children": _ranked(undeclared),
        "declared_name_but_not_directory": declared_but_not_dir,
        "meetings_with_several_spellings": several,
        "meetings_without_docs_dir": without["docs"],
        "meetings_without_report_dir": without["report"],
        "docs_subdirectories": _ranked(docs_subdirs),
        "docs_file_suffixes": _ranked(suffixes),
        "docs_suffix_spellings_not_lowercase": _ranked(docs_spellings),
        "docs_files_total": sum(n for n, _ in docs_counts),
        "docs_count_min": docs_counts[0] if docs_counts else None,
        "docs_count_max": docs_counts[-1] if docs_counts else None,
        "tdoc_number_digit_widths": dict(sorted(tdoc_digit_widths.items())),
        "tdoc_prefix_spelling_differs_from_registry": {
            "files": sum(len(v) for v in prefix_spellings.values()),
            "meetings": {m: sorted(v) for m, v in sorted(prefix_spellings.items())},
        },
        "non_tdoc_docs_shapes": _ranked(non_tdoc_shapes),
        "report_subdirectories": _ranked(report_subdirs),
        "report_subdirectory_files_total": subdir_files,
        "report_subdirectory_filename_shapes": _ranked(subdir_shapes),
        "report_subdirectory_symlinks_not_walked": not_walked,
        "report_filename_shapes": _ranked(report_shapes),
        "report_word_vocabulary": _ranked(report_words),
        # 접힌 한 낱말 아래 철자가 둘 이상인 것만 — 접기가 실제로 합친 자리다.
        "report_word_spellings_merged_by_folding": {
            w: _ranked(c) for w, c in sorted(word_spellings.items()) if len(c) > 1},
        "report_files_per_meeting": {str(k): v for k, v in sorted(report_per_meeting.items())},
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def _report_tally() -> dict:
    """리포트 파일 집계를 초기화한다. 최상위와 하위 디렉토리는 별도로 집계한다."""
    return {
        "by_set": {},
        "archives_by_member_count": Counter(),
        "member_suffixes": Counter(),
        "members_total": 0,
        "loose_suffixes": Counter(),
        "spellings": {"archives": Counter(), "loose_files": Counter(), "members": Counter()},
        "forks": 0,
        "fork_marker_elsewhere": [],
        "empty": [],
        "nested": [],
        "unreadable": [],
        "pieces": [],
        "near": [],
    }


def _tally_report_file(tally: dict, f: Path, where: str, kinds: set[str], kind_prefix: str,
                       grammar: re.Pattern[str], prefix: str) -> None:
    """리포트 파일 하나의 확장자와 아카이브 구성을 tally에 누적한다.

    형식 표지 앞에 kind_prefix를 붙여 하위 디렉토리별 구성을 구분한다.
    빈 아카이브와 읽기 실패도 각각의 표지로 형식 집합에 포함한다."""
    suffix, spelling = _suffix(f.name), _suffix_spelling(f.name)
    if suffix != _ARCHIVE:
        tally["loose_suffixes"][suffix] += 1
        if spelling:
            tally["spellings"]["loose_files"][spelling] += 1
        kinds.add(f"{kind_prefix}낱파일{suffix}")
        return
    if spelling:
        tally["spellings"]["archives"][spelling] += 1
    try:
        with zipfile.ZipFile(f) as z:
            names, n_forks = _members(z)
            tally["forks"] += n_forks
            tally["fork_marker_elsewhere"] += [f"{where}>{n}" for n in _fork_marker_elsewhere(names)]
            tally["archives_by_member_count"][len(names)] += 1
            if not names:
                tally["empty"].append(where)
                kinds.add(f"{kind_prefix}{_EMPTY_ARCHIVE}")
            for name in names:
                member_suffix, member_spelling = _suffix(name), _suffix_spelling(name)
                tally["members_total"] += 1
                tally["member_suffixes"][member_suffix] += 1
                if member_spelling:
                    tally["spellings"]["members"][member_spelling] += 1
                kinds.add(f"{kind_prefix}{member_suffix}")
                matched, near = _grammar_pieces(name, grammar, prefix)
                tally["pieces"] += [{"member": f"{where}>{name}", "piece": core,
                                     "as_written": written} for core, written in matched]
                tally["near"] += [{"member": f"{where}>{name}", "piece": p} for p in near]
                if member_suffix == _ARCHIVE:
                    inner = _nested_suffixes(z, name)
                    tally["nested"].append({"archive": where, "member": name,
                                            "member_suffixes": inner})
                    kinds.update(f"{kind_prefix}{_ARCHIVE}>{i}" for i in
                                 (inner if isinstance(inner, list) else [_UNREADABLE_ARCHIVE]))
    except Exception as exc:  # 측정 도구다: 어떤 실패든 이름을 붙여 남긴다
        tally["unreadable"].append({"archive": where, "error": type(exc).__name__})
        kinds.add(f"{kind_prefix}{_UNREADABLE_ARCHIVE}")


def _report_view(tally: dict, wg: str) -> dict:
    return {
        "meetings_by_member_suffix_set": {
            key: {"meetings": len(names), "names": names}
            for key, names in sorted(tally["by_set"].items(), key=lambda kv: (-len(kv[1]), kv[0]))
        },
        "archives_by_member_count": {str(k): v for k, v in
                                     sorted(tally["archives_by_member_count"].items())},
        "member_suffixes": _ranked(tally["member_suffixes"]),
        "members_total": tally["members_total"],
        "loose_file_suffixes": _ranked(tally["loose_suffixes"]),
        "suffix_spellings_not_lowercase": {k: _ranked(c) for k, c in tally["spellings"].items()},
        "macos_fork_members": tally["forks"],
        "macos_fork_marker_not_verbatim_at_start": tally["fork_marker_elsewhere"],
        "empty_archives": tally["empty"],
        "nested_archives": tally["nested"],
        "unreadable_archives": tally["unreadable"],
        **_classify_pieces(tally["pieces"], tally["near"], wg),
    }


def scan_report_archives(wg: str) -> dict:
    """회의별 리포트 파일과 아카이브 내부 확장자 집합을 집계한다.

    같은 확장자 집합을 가진 회의를 묶고, 최상위 파일과 하위 디렉토리 파일의
    결과를 구분한다. 하위 디렉토리 결과는 in_report_subdirectories에 기록한다."""
    surface = _corpus(wg, "meetings", "source")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/report-archives")
    meetings = _meetings(wg)
    if meetings is None:
        return _unmeasured(ledger, surface)

    grammar, prefix = axis.tdoc_pattern(wg), axis.tdoc_prefix(wg)
    top, below = _report_tally(), _report_tally()
    not_walked: list[str] = []

    for meeting in meetings:
        ledger.expect(meeting.name)
        report_dirs = _meeting_children(meeting)["report"]
        if not report_dirs:
            ledger.absent(meeting.name, "리포트 디렉토리 없음")
            continue
        ledger.scan(meeting.name)
        top_kinds: set[str] = set()
        below_kinds: set[str] = set()
        entries = 0
        for report in report_dirs:
            for f in sorted(report.iterdir()):
                entries += 1
                if not f.is_dir():
                    _tally_report_file(top, f, f"{meeting.name}/{report.name}/{f.name}",
                                       top_kinds, "", grammar, prefix)
                    continue
                files, skipped = _files_below(f)
                not_walked += skipped
                if not files:
                    below_kinds.add(f"{f.name}/(빈 디렉토리)")
                for g in files:
                    rel = g.relative_to(report)
                    _tally_report_file(below, g, f"{meeting.name}/{report.name}/{rel.as_posix()}",
                                       below_kinds, f"{rel.parent.as_posix()}/", grammar, prefix)
        # 최상위 파일이 없다는 것과 리포트 디렉토리가 비었다는 것은 다른 사실이다 — 한 이름으로
        # 접으면 하위 디렉토리에만 리포트를 둔 회의가 리포트가 없는 회의처럼 보인다.
        top_key = "+".join(sorted(top_kinds)) or ("(빈 집합)" if not entries else "(최상위 파일 없음)")
        top["by_set"].setdefault(top_key, []).append(meeting.name)
        below["by_set"].setdefault("+".join(sorted(below_kinds)) or "(빈 집합)", []).append(meeting.name)

    _name_empty_surface(ledger, surface, "회의 폴더")
    return {
        "measured": True,
        **_report_view(top, wg),
        "in_report_subdirectories": {
            **_report_view(below, wg),
            "symlinked_directories_not_walked": not_walked,
        },
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def _workbooks(path: Path) -> tuple[str, list[tuple[str, object]]] | None:
    """파일이 워크북이면 그 자신, 워크북을 품은 zip 이면 안쪽 워크북들. 둘 다 아니면 None.

    zip 을 못 열면 워크북 목록을 비우고 사유를 첫 자리에 담는다 — "목록 아님" 과 섞이지 않게.
    """
    suffix = _suffix(path.name)
    if suffix in WORKBOOK_SUFFIXES:
        return suffix, [(path.name, path)]
    if suffix != _ARCHIVE:
        return None
    try:
        with zipfile.ZipFile(path) as z:
            names, _ = _members(z)
            inner = [n for n in names if _suffix(n) in WORKBOOK_SUFFIXES]
            if not inner:
                return None
            container = f"{_ARCHIVE}>" + "+".join(sorted({_suffix(n) for n in inner}))
            return container, [(n, io.BytesIO(z.read(n))) for n in inner]
    except Exception as exc:  # 측정 도구다: 어떤 실패든 이름을 붙여 남긴다
        return f"열 수 없음: {type(exc).__name__}", []


class _DocsIndex(NamedTuple):
    on_disk: dict[str, set[str]]       # 회의 → Docs 에 실물로 있는 TDoc 번호
    owners: dict[str, set[str]]        # TDoc 번호 → 그 번호를 Docs 에 가진 회의들
    candidates: dict[str, list[Path]]  # 회의 → 번호 문법에 맞지 않는 Docs 파일(목록 후보)


class _WorkbookRead(NamedTuple):
    label: str
    shown: str
    read: tuple[set[str], int] | None  # `workbook_tdocs` 의 반환 그대로


def _shown(file: Path, books: list, label: str) -> str:
    """워크북이 하나면 파일명, 여럿이면 파일명>멤버명으로 기록용 이름을 반환한다."""
    return file.name if len(books) == 1 else f"{file.name}>{label}"


class _CandidateRead(NamedTuple):
    file: Path
    container: str | None              # None = 워크북도, 워크북을 품은 zip 도 아님
    books: list[_WorkbookRead]         # 비었는데 container 가 있으면 zip 을 못 연 것(container = 사유)


@functools.cache
def _docs_index(wg: str) -> _DocsIndex:
    """회의별 Docs 최상위 파일명을 대소문자 그대로 색인화한다.

    목록과 리포트 스캔이 이 색인을 공유한다. 하위 디렉토리 파일은 제외하며,
    해당 파일 수는 scan_meeting_layout에서 별도로 집계한다."""
    grammar = axis.tdoc_pattern(wg)
    on_disk: dict[str, set[str]] = {}
    owners: dict[str, set[str]] = {}
    candidates: dict[str, list[Path]] = {}
    for meeting in _meetings(wg) or []:
        ids: set[str] = set()
        others: list[Path] = []
        for docs in _meeting_children(meeting)["docs"]:
            for f in docs.iterdir():
                if f.is_dir():
                    continue
                if grammar.match(f.stem):
                    ids.add(f.stem)
                else:
                    others.append(f)
        on_disk[meeting.name] = ids
        for tdoc in ids:
            owners.setdefault(tdoc, set()).add(meeting.name)
        candidates[meeting.name] = sorted(others)
    return _DocsIndex(on_disk, owners, candidates)


@functools.cache
def _list_reads(wg: str) -> dict[str, list[_CandidateRead]]:
    """회의마다 목록 후보를 한 번씩 읽은 결과."""
    out: dict[str, list[_CandidateRead]] = {}
    for meeting, files in _docs_index(wg).candidates.items():
        rows: list[_CandidateRead] = []
        for f in files:
            found = _workbooks(f)
            if found is None:
                rows.append(_CandidateRead(f, None, []))
                continue
            container, books = found
            rows.append(_CandidateRead(f, container, [
                _WorkbookRead(label, _shown(f, books, label), workbook_tdocs(source))
                for label, source in books]))
        out[meeting] = rows
    return out


def _listed_owners(wg: str) -> dict[str, set[str]]:
    """TDoc 번호 → 그 번호를 TDoc 칸에 적은 목록이 놓인 회의들."""
    grammar = axis.tdoc_pattern(wg)
    owners: dict[str, set[str]] = {}
    for meeting, rows in _list_reads(wg).items():
        for _, _, books in rows:
            for _, _, read in books:
                if read is None or read[1] == 0:
                    continue
                for value in read[0]:
                    if grammar.match(value):
                        owners.setdefault(value, set()).add(meeting)
    return owners


def _casefold_keys(owners: dict[str, set[str]]) -> dict[str, set[str]]:
    """신원 → 회의 색인을 대소문자를 접은 신원으로 다시 묶는다.

    한 회의 안에서 접힌 칸에 원래 신원이 둘 이상 드는지는 이 색인이 말하지 않는다 — 그 수는
    `scan_tdoc_lists` 가 회의마다 따로 센다.
    """
    folded: dict[str, set[str]] = {}
    for identity, meetings in owners.items():
        folded.setdefault(identity.casefold(), set()).update(meetings)
    return folded


def scan_tdoc_lists(wg: str) -> dict:
    """회의별 TDoc 목록의 식별자를 Docs 최상위 파일명의 식별자와 양방향으로 대조한다.

    목록별 식별자 집합, 다른 회의와의 일치 수, 파일명과 폴더명의 회의 번호 차이를 기록한다.
    원래 대소문자 비교와 casefold 비교의 차이 및 정규화 후 중복도 따로 집계한다."""
    surface = _corpus(wg, "meetings", "source")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/tdoc-lists")
    meetings = _meetings(wg)
    if meetings is None:
        return _unmeasured(ledger, surface)

    grammar = axis.tdoc_pattern(wg)
    prefix = axis.tdoc_prefix(wg)

    index = _docs_index(wg)
    folded_owners = _casefold_keys(index.owners)
    reads = _list_reads(wg)

    containers = Counter()
    lists_per_meeting = Counter()
    not_read_as_list = Counter()
    non_grammar_values = Counter()
    unreadable, no_tdoc_column, several_workbooks = [], [], []
    name_disagrees, covered_elsewhere, cover_differs_folded = [], [], []
    list_spellings = Counter()
    collisions: dict[str, dict[str, list[list[str]]]] = {"on_disk": {}, "listed": {}}
    listed_prefix_spellings: dict[str, list[str]] = {}
    several: dict[str, dict] = {}
    rows = []

    for meeting in meetings:
        ledger.expect(meeting.name)
        folder_number = _meeting_number(meeting.name, wg)
        listed: set[str] = set()
        lists: list[str] = []
        list_ids: list[frozenset[str]] = []
        for f, container, books in reads[meeting.name]:
            if container is None:
                not_read_as_list[_shape(f.name)] += 1
                continue
            if not books:
                unreadable.append({"meeting": meeting.name, "file": f.name, "why": container})
                continue
            read_as_list: list[str] = []
            for label, shown, read in books:
                if read is None:
                    unreadable.append({"meeting": meeting.name, "file": shown,
                                       "why": "workbook_tdocs 가 열지 못함"})
                    continue
                values, sheets = read
                if sheets == 0:
                    no_tdoc_column.append({"meeting": meeting.name, "file": shown})
                    continue
                ids = {v for v in values if grammar.match(v)}
                for value in values - ids:
                    # 셀 값은 파일명이 아니라 산문이다 — 무엇이든 적혀 있을 수 있으므로 낱말을
                    # 남기는 `_shape` 로 접으면 이 칸이 그 낱말들의 목록이 된다. 알아야 하는 것은
                    # 문법 밖 값이 **어떤 꼴**이냐(빈칸·한 낱말·문장)다.
                    non_grammar_values[_token_shape(value)] += 1
                lists.append(shown)
                list_ids.append(frozenset(ids))
                read_as_list.append(label)
                listed |= ids
                spelling = _suffix_spelling(label)
                if spelling:
                    list_spellings[spelling] += 1
                cover = Counter(owner for tdoc in ids for owner in index.owners.get(tdoc, ()))
                own = cover.get(meeting.name, 0)
                better = {m: c for m, c in sorted(cover.items()) if c > own}
                if better:
                    covered_elsewhere.append({"meeting": meeting.name, "list": shown,
                                              "own_cover": own, "better": better})
                # 원래 대소문자 비교와 casefold 비교에서, 목록 식별자가 더 많이 일치하는 다른 회의의
                # 집합이 달라지는 경우를 기록한다. 소속 회의 판정 기준은 이 집계에서 결정하지 않는다.
                cover_folded = Counter(owner for tdoc in {i.casefold() for i in ids}
                                       for owner in folded_owners.get(tdoc, ()))
                own_folded = cover_folded.get(meeting.name, 0)
                better_folded = {m: c for m, c in sorted(cover_folded.items()) if c > own_folded}
                if set(better) != set(better_folded):
                    cover_differs_folded.append({
                        "meeting": meeting.name, "list": shown,
                        "own_cover": own, "better": better,
                        "own_cover_when_case_folded": own_folded,
                        "better_when_case_folded": better_folded,
                    })
            # 컨테이너 형식과 이름 속 회의 번호는 **목록으로 읽힌 파일만** 센다. 이름이 문법에서
            # 벗어난 TDoc zip 이 워크북을 품었을 뿐인데 여기서 세면, 그 TDoc 번호가 "목록 이름
            # 불일치" 로 잡힌다.
            if not read_as_list:
                continue
            containers[container] += 1
            if len(books) > 1:
                several_workbooks.append({"meeting": meeting.name, "file": f.name,
                                          "workbooks": [label for label, _, _ in books],
                                          "read_as_list": read_as_list})
            name_number = extract_tdoc_list_meeting_num(f.name, wg)
            if name_number is None or name_number != folder_number:
                name_disagrees.append({"meeting": meeting.name, "file": f.name,
                                       "name_number": name_number,
                                       "folder_number": folder_number})
        lists_per_meeting[len(lists)] += 1
        if len(lists) > 1:
            several[meeting.name] = {
                "lists": lists,
                "identities_per_list": [len(ids) for ids in list_ids],
                "listed_by_every_list": len(frozenset.intersection(*list_ids)),
                "listed_by_any_list": len(listed),
                "distinct_identity_sets": len(set(list_ids)),
                "distinct_identity_sets_when_case_folded": len(
                    {frozenset(i.casefold() for i in ids) for ids in list_ids}),
            }
        if lists:
            ledger.scan(meeting.name)
        else:
            ledger.absent(meeting.name, "TDoc 목록으로 읽힌 워크북 없음")
        disk = index.on_disk[meeting.name]
        # 한쪽에만 있는 신원 가운데 다른 대소문자로는 반대쪽에 있는 수를 함께 싣는다. 싣지 않으면
        # 대소문자만 다른 한 쌍이 양쪽 불일치에 한 번씩 들어가 있다는 사실이 보이지 않는다.
        disk_folded = {i.casefold() for i in disk}
        listed_folded = {i.casefold() for i in listed}
        off_registry = sorted(i for i in listed if not i.startswith(prefix))
        if off_registry:
            listed_prefix_spellings[meeting.name] = off_registry
        for surface_name, identities in (("on_disk", disk), ("listed", listed)):
            by_fold: dict[str, list[str]] = {}
            for identity in identities:
                by_fold.setdefault(identity.casefold(), []).append(identity)
            clash = sorted(sorted(group) for group in by_fold.values() if len(group) > 1)
            if clash:
                collisions[surface_name][meeting.name] = clash
        rows.append({
            "meeting": meeting.name,
            "lists": lists,
            "listed": len(listed),
            "on_disk": len(disk),
            "on_disk_not_listed": len(disk - listed),
            "on_disk_not_listed_but_listed_in_other_case": sum(
                1 for i in disk - listed if i.casefold() in listed_folded),
            "listed_not_on_disk": len(listed - disk),
            "listed_not_on_disk_but_on_disk_in_other_case": sum(
                1 for i in listed - disk if i.casefold() in disk_folded),
        })

    with_list = [r for r in rows if r["lists"]]
    _name_empty_surface(ledger, surface, "회의 폴더")
    return {
        "measured": True,
        "lists_per_meeting": {str(k): v for k, v in sorted(lists_per_meeting.items())},
        "meetings_without_list": [r["meeting"] for r in rows if not r["lists"]],
        "meetings_with_several_lists": several,
        "several_lists_by_distinct_identity_sets": _ranked(Counter(
            str(s["distinct_identity_sets"]) for s in several.values())),
        "several_lists_by_distinct_identity_sets_when_case_folded": _ranked(Counter(
            str(s["distinct_identity_sets_when_case_folded"]) for s in several.values())),
        "list_containers": _ranked(containers),
        "archives_with_several_workbooks": several_workbooks,
        "unreadable": unreadable,
        "lists_without_tdoc_column": no_tdoc_column,
        "list_name_number_disagrees_with_folder": name_disagrees,
        "list_covered_better_by_another_folder": covered_elsewhere,
        "list_covered_better_by_another_folder_differs_when_case_folded": cover_differs_folded,
        "identities_colliding_when_case_folded": collisions,
        "listed_identity_prefix_spelling_differs_from_registry": {
            "identities": sum(len(v) for v in listed_prefix_spellings.values()),
            "meetings": listed_prefix_spellings,
        },
        "list_suffix_spellings_not_lowercase": _ranked(list_spellings),
        "non_grammar_value_shapes_in_tdoc_column": _ranked(non_grammar_values),
        "non_tdoc_files_not_read_as_list": _ranked(not_read_as_list),
        "totals": {
            "meetings_with_list": len(with_list),
            "on_disk_in_meetings_with_list": sum(r["on_disk"] for r in with_list),
            "on_disk_not_listed": sum(r["on_disk_not_listed"] for r in with_list),
            "on_disk_not_listed_but_listed_in_other_case": sum(
                r["on_disk_not_listed_but_listed_in_other_case"] for r in with_list),
            "listed_not_on_disk": sum(r["listed_not_on_disk"] for r in with_list),
            "listed_not_on_disk_but_on_disk_in_other_case": sum(
                r["listed_not_on_disk_but_on_disk_in_other_case"] for r in with_list),
            "on_disk_in_meetings_without_list": sum(r["on_disk"] for r in rows if not r["lists"]),
        },
        "per_meeting": rows,
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_document_trees(wg: str) -> dict:
    """TS·TR·CR 원본 트리의 디렉토리별 파일 수와 아카이브 내부 확장자를 집계한다."""
    out = {}
    for doc_type in ("TS", "TR", "change-requests"):
        base = _corpus(wg, doc_type, "source")
        ledger = axis.ScanLedger(name=f"{wg}/{doc_type}/source")
        if not base.is_dir():
            out[doc_type] = _unmeasured(ledger, base)
            continue
        entry_names = sorted(p.name for p in base.iterdir())
        outer = Counter()
        by_second_level = Counter()
        files_per_directory = Counter()
        member_sets = Counter()
        containing = Counter()
        forks = 0
        fork_marker_elsewhere: list[str] = []
        spellings = {"outer": Counter(), "members": Counter()}
        empty, nested, unreadable = [], [], []
        not_walked: list[str] = []
        for dirpath, dirnames, filenames in os.walk(base, onerror=_raise_walk_error):
            dirnames.sort()
            here = Path(dirpath)
            # os.walk 는 심링크 디렉토리로 내려가지 않는다. 내려가지 않은 자리를 적지 않으면
            # 그 아래 파일은 계수에서 조용히 빠진다.
            not_walked += [str((here / d).relative_to(base)) for d in dirnames
                           if (here / d).is_symlink()]
            parts = here.relative_to(base).parts
            if filenames:
                files_per_directory[len(filenames)] += 1
            for name in sorted(filenames):
                path = here / name
                rel = str(path.relative_to(base))
                outer[_suffix(name)] += 1
                if _suffix_spelling(name):
                    spellings["outer"][_suffix_spelling(name)] += 1
                # 깊이가 모자란 자리를 한 칸으로 접으면 "트리 바로 아래 낱파일" 과
                # "항목 폴더 바로 아래 낱파일" 이 구별되지 않는다 — 깊이별로 이름을 둔다.
                by_second_level[parts[1] if len(parts) > 1
                                else ("(트리 바로 아래)" if not parts else "(첫 층 바로 아래)")] += 1
                if _suffix(name) != _ARCHIVE:
                    continue
                ledger.expect(rel)
                try:
                    with zipfile.ZipFile(path) as z:
                        names, n_forks = _members(z)
                        forks += n_forks
                        fork_marker_elsewhere += [f"{rel}>{n}" for n in _fork_marker_elsewhere(names)]
                        kinds = sorted({_suffix(n) for n in names})
                        member_sets["+".join(kinds) or _EMPTY_ARCHIVE] += 1
                        for k in kinds:
                            containing[k] += 1
                        if not names:
                            empty.append(rel)
                        for n in names:
                            if _suffix_spelling(n):
                                spellings["members"][_suffix_spelling(n)] += 1
                            if _suffix(n) == _ARCHIVE:
                                nested.append({"archive": rel, "member": n,
                                               "member_suffixes": _nested_suffixes(z, n)})
                    ledger.scan(rel)
                except Exception as exc:  # 측정 도구다: 어떤 실패든 이름을 붙여 남긴다
                    unreadable.append({"archive": rel, "error": type(exc).__name__})
                    ledger.absent(rel, type(exc).__name__)
        _name_empty_surface(ledger, base, "아카이브")
        out[doc_type] = {
            "measured": True,
            "path": _rel(base),
            "entries": len(entry_names),
            "entry_names": entry_names,
            "symlinked_directories_not_walked": not_walked,
            "files_by_second_level_dir": _ranked(by_second_level),
            "files_per_directory": {str(k): v for k, v in sorted(files_per_directory.items())},
            "outer_suffixes": _ranked(outer),
            "archives_expected": len(ledger.expected),
            "archives_opened": len(ledger.scanned),
            "member_suffix_sets": _ranked(member_sets),
            "archives_containing_suffix": _ranked(containing),
            "suffix_spellings_not_lowercase": {k: _ranked(c) for k, c in spellings.items()},
            "macos_fork_members": forks,
            "macos_fork_marker_not_verbatim_at_start": fork_marker_elsewhere,
            "empty_archives": empty,
            "nested_archives": nested,
            "unreadable_archives": unreadable,
            "absences": ledger.absences,
            "vacuous": ledger.vacuous,
        }
    return out


#: ZIP 로컬 파일 헤더를 식별하는 4바이트 서명.
_ZIP_LOCAL_HEAD = b"PK\x03\x04"

#: 파일 형식 이름 하나를 두 자리(표의 첫 줄, 일치 칸의 이름)에서 쓰므로 이름을 한 번만 적는다.
_ZIP = "zip"

#: 이름이 `.zip` 이라고 해서 파일 형식이 zip 인 것은 아니다. 앞머리 바이트가 실제 파일 형식을 말한다.
#: 표의 줄은 손으로 고른 어휘가 아니라 각 형식의 규격이 정한 서명이다. 판독기가 거절한 파일을
#: 그대로 "코퍼스가 깨졌다" 로 적으면 **읽는 쪽의 판정을 데이터의 상태로** 옮겨 적게 된다
#: (`lesson_content_type_gates_the_parser`). 그래서 파일 형식과 판정을 따로 재어 나란히 놓는다.
_CONTAINER_MAGIC = (
    (_ZIP_LOCAL_HEAD, _ZIP),
    (b"PK\x05\x06", "zip(빈 아카이브 머리)"),
    (b"PK\x07\x08", "zip(분할 아카이브 머리)"),
    (b"7z\xbc\xaf\x27\x1c", "7z"),
    (b"Rar!\x1a\x07", "rar"),
    (b"\x1f\x8b", "gzip"),
    (b"BZh", "bzip2"),
    (b"\xd0\xcf\x11\xe0", "ole(doc/xls)"),
    (b"%PDF-", "pdf"),
    (b"{\\rtf", "rtf"),
)

#: 판정에 필요한 앞머리 길이는 표가 정한다 — 숫자를 손으로 적으면 표에 더 긴 서명이 들어올 때
#: 그 줄만 조용히 맞지 않게 된다.
_HEAD_BYTES = max(len(signature) for signature, _ in _CONTAINER_MAGIC)

#: 표의 어느 줄과도 맞지 않는 두 갈래. 0 바이트는 머리가 아예 없어 맞을 수가 없는데 그것을
#: "표에 없는 머리" 로 접으면 **파일이 비었다는 사실**이 산출물에서 사라진다.
_EMPTY_FILE = "(0 바이트)"
_UNKNOWN_HEAD = "(표에 없는 머리)"

#: 판독기가 내놓는 판정 중 스캔 전에 **미리 아는** 둘. 거절은 예외 이름을 달고 오므로 그 쪽은
#: 미리 심지 않는다(없는 어휘를 지어 심으면 재지 않은 것을 잰 것으로 적게 된다).
_READER_MEMBERS = "열림 · 멤버 1 이상"
_READER_NO_MEMBER = "열림 · 멤버 0"
_READER_REFUSED = "거절"

#: 이름·파일 형식·판독기 셋이 서로 맞는 칸. 이 칸만 파일 이름을 적지 않는다 — 어긋난 칸에서 알아야
#: 하는 것은 몇 개냐가 아니라 **어느 파일이냐**이기 때문이다. "정상" 이라는 판정이 아니라
#: 세 표기의 일치 여부라, 스캐너가 무엇이 옳은지를 정하지 않는다.
_AGREEING_CELL = f"{_ZIP} × {_READER_MEMBERS}"


def _container_of(head: bytes, size: int) -> str:
    """파일 앞부분의 바이트 서명으로 형식을 판별한다. 이름과 확장자는 사용하지 않는다."""
    if size == 0:
        return _EMPTY_FILE
    for signature, name in _CONTAINER_MAGIC:
        if head.startswith(signature):
            return name
    return _UNKNOWN_HEAD


def _disagreement_probe(path: Path, size: int, cell: str) -> dict:
    """확장자, 바이트 형식, 판독 결과가 불일치한 파일의 구조를 조사한다.

    앞부분 바이트, ZIP 로컬 파일 헤더 서명의 등장 횟수와 첫 헤더의 멤버 이름을 반환한다.
    파일 전체를 메모리에 적재하지 않고 조각 단위로 읽는다."""
    span = len(_ZIP_LOCAL_HEAD)
    occurrences = 0
    first_at: int | None = None
    head = b""
    with path.open("rb") as fh:
        carry = b""
        base = 0  # 이번 창이 파일에서 시작하는 자리 = carry 의 시작
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            if not head:
                head = chunk[:_HEAD_BYTES]
            window = carry + chunk
            at = window.find(_ZIP_LOCAL_HEAD)
            while at >= 0:
                occurrences += 1
                if first_at is None:
                    first_at = base + at
                at = window.find(_ZIP_LOCAL_HEAD, at + 1)
            # 다음 창에 걸쳐 시작하는 머리를 놓치지 않게 꼬리를 물린다. 서명보다 짧은 꼬리만
            # 남기므로 이미 센 머리가 다시 세어지지 않는다(꼬리 안에서 시작한 머리는 서명을
            # 다 담을 수 없어 이번 창에서 세어지지 않았다).
            carry = window[-(span - 1):] if span > 1 else b""
            base += len(window) - len(carry)
        first = None
        if first_at is not None:
            fh.seek(first_at)
            local = fh.read(1 << 16)
            if len(local) >= 30:
                length = int.from_bytes(local[26:28], "little")
                raw = local[30:30 + length]
                if length and len(raw) == length:
                    first = raw.decode("utf-8", "replace")
    return {
        "archive": _rel(path),
        "cell": cell,
        "bytes": size,
        "head_hex": head[:_HEAD_BYTES].hex(),
        # 바이트열은 압축된 본문 안에서도 우연히 나온다. 그래서 '머리 수' 가 아니라
        # **등장 수**로 적는다 — 세는 규칙을 이름이 넘겨짚지 않게.
        "local_head_occurrences": occurrences,
        "first_member_in_local_head": first,
    }


def _container_tally(ledger: axis.ScanLedger, surface: Path,
                     files: list[Path], not_walked: list[str]) -> dict:
    """한 디렉토리의 `.zip` 파일을 바이트 형식과 판독 결과별로 집계한다."""
    containers = _closed_fork(*(name for _, name in _CONTAINER_MAGIC),
                              _EMPTY_FILE, _UNKNOWN_HEAD)
    readers = _closed_fork(_READER_MEMBERS, _READER_NO_MEMBER)
    cells = Counter()
    disagreeing: list[dict] = []
    spellings = Counter()
    other_names = 0
    for path in files:
        if _suffix(path.name) != _ARCHIVE:
            other_names += 1
            continue
        rel = _rel(path)
        spelling = _suffix_spelling(path.name)
        if spelling:
            spellings[spelling] += 1
        ledger.expect(rel)
        try:
            size = path.stat().st_size
            with path.open("rb") as fh:
                head = fh.read(_HEAD_BYTES)
        except OSError as exc:  # 앞머리도 못 읽은 파일은 파일 형식을 부를 수 없다 — 부재로 적는다
            ledger.absent(rel, type(exc).__name__)
            continue
        container = _container_of(head, size)
        containers[container] += 1
        try:
            with zipfile.ZipFile(path) as z:
                members, _forks = _members(z)
            verdict = _READER_MEMBERS if members else _READER_NO_MEMBER
            ledger.scan(rel)
        except Exception as exc:  # 측정 도구다: 어떤 거절이든 예외 이름을 붙여 남긴다
            verdict = f"{_READER_REFUSED}:{type(exc).__name__}"
            ledger.absent(rel, type(exc).__name__)
        readers[verdict] += 1
        cell = f"{container} × {verdict}"
        cells[cell] += 1
        if cell != _AGREEING_CELL:
            disagreeing.append(_disagreement_probe(path, size, cell))
    _name_empty_surface(ledger, surface, "`.zip` 이름의 파일")
    return {
        "measured": True,
        "path": _rel(surface),
        "files_not_named_archive": other_names,
        "archives_expected": len(ledger.expected),
        "archives_opened": len(ledger.scanned),
        "symlinked_directories_not_walked": not_walked,
        "container_by_head": _ranked(containers),
        "reader_verdicts": _ranked(readers),
        "container_by_reader": _ranked(cells),
        "agreeing_cell": _AGREEING_CELL,
        "disagreeing_archives": disagreeing,
        "suffix_spellings_not_lowercase": _ranked(spellings),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_archive_containers(wg: str) -> dict:
    """`.zip` 확장자 파일의 바이트 형식과 판독 결과를 함께 집계한다.

    확장자, 실제 형식, 판독기의 거절 결과를 분리해 형식 불일치와 손상 검토에 사용한다."""
    out: dict[str, dict] = {}
    meetings_base = _corpus(wg, "meetings", "source")
    meetings = _meetings(wg)
    for role in _MEETING_CHILDREN:
        label = f"meetings/{role}"
        ledger = axis.ScanLedger(name=f"{wg}/{label}")
        if meetings is None:
            out[label] = _unmeasured(ledger, meetings_base)
            continue
        files: list[Path] = []
        not_walked: list[str] = []
        for meeting in meetings:
            for directory in _meeting_children(meeting)[role]:
                below, skipped = _files_below(directory)
                files += below
                not_walked += skipped
        out[label] = _container_tally(ledger, meetings_base, files, not_walked)
    for doc_type in ("TS", "TR", "change-requests"):
        base = _corpus(wg, doc_type, "source")
        ledger = axis.ScanLedger(name=f"{wg}/{doc_type}/source")
        if not base.is_dir():
            out[doc_type] = _unmeasured(ledger, base)
            continue
        files, not_walked = _files_below(base)
        out[doc_type] = _container_tally(ledger, base, files, not_walked)
    return out


#: 머리 칸이 비어 있는 자리를 부르는 이름. 자리 번호를 붙인다 — 이름 없는 열이 둘 이상이면
#: 한 칸으로 접히기 때문이다. 빈 문자열로 두면 값이 선 열이 "열이 아예 없다" 와 같은 글자가 된다.
_UNNAMED_COLUMN = "(머리 칸 없음 · "


def _column_key(header: tuple[str, ...], position: int) -> str:
    """자리를 부르는 이름 — 머리 칸의 글자 그대로, 비어 있으면 자리 번호."""
    name = header[position] if position < len(header) else ""
    return name or f"{_UNNAMED_COLUMN}{position + 1}번째 자리)"


def _fold_header(name: str) -> str:
    """머리 이름 비교용 접기. `workbook_tdocs` 가 `TDoc` 열을 찾을 때 쓰는 접기 그대로다 —
    여기서 다른 접기를 쓰면 그 읽기가 찾는 열과 이 절이 세는 열이 갈린다."""
    return name.rstrip("#").strip().lower()


class _SheetShape(NamedTuple):
    meeting: str
    shown: str
    container: str
    sheet: str
    header: tuple[str, ...]       # 1행 글자 그대로 — 꼬리 빈칸도 자르지 않는다
    named_width: int              # 이름이 선 마지막 자리
    value_width: int              # 값이 선 마지막 자리
    row_slots: int                # 머리행 아래로 워크북이 담은 행 자리
    rows: int                     # 그 가운데 값이 하나라도 선 행
    first_value_offset: int | None  # 머리행에서 몇 행 뒤에 첫 값 행이 오는가
    fill: dict[str, int]          # 자리 이름 → 값이 선 칸 수


class _ColumnValues(NamedTuple):
    """시트와 열별로 각 값이 나타난 판본 수를 누적한다.

    값의 합집합은 누적 키에서, 교집합은 해당 열이 있는 모든 판본의 등장 횟수에서 도출한다."""
    counted: dict[str, dict[str, Counter]]       # 시트 → 자리 → 값 → 그 값을 실은 판본 수
    instances: Counter                           # 시트 이름 → 판본 수(모양 통계 전용)


class _ListSheetReads(NamedTuple):
    shapes: tuple[_SheetShape, ...]
    values: _ColumnValues
    unreadable: tuple[dict, ...]


def _read_sheet(sheet, meeting: str, shown: str, container: str, name: str
                ) -> tuple[_SheetShape, dict[str, set[str]]]:
    """시트 하나를 한 번 걸어 머리행 모양과 자리별 값을 함께 남긴다."""
    stream = sheet.iter_rows(values_only=True)
    try:
        first = next(stream)
    except StopIteration:
        return _SheetShape(meeting, shown, container, name, (), 0, 0, 0, 0, None, {}), {}
    header = tuple(str(c).strip() if c is not None else "" for c in first)
    fill: Counter = Counter()
    local: dict[str, set[str]] = {}
    slots = value_width = rows = 0
    first_offset = None
    for offset, row in enumerate(stream, start=1):
        slots += 1
        # 빈 행을 먼저 싸게 거른다. `any(row)` 로는 거를 수 없다 — 값 0 은 거짓이라
        # 숫자 0 만 든 행이 빈 행으로 흡수된다.
        if row.count(None) == len(row):
            continue
        cells = [str(c).strip() if c is not None else "" for c in row]
        if not any(cells):
            continue
        rows += 1
        if first_offset is None:
            first_offset = offset
        for position, cell in enumerate(cells):
            if not cell:
                continue
            value_width = max(value_width, position + 1)
            key = _column_key(header, position)
            fill[key] += 1
            local.setdefault(key, set()).add(cell)
    named_width = max((i + 1 for i, h in enumerate(header) if h), default=0)
    shape = _SheetShape(meeting, shown, container, name, header, named_width,
                        value_width, slots, rows, first_offset, dict(fill))
    return shape, local


@functools.cache
def _list_sheet_shapes(wg: str) -> _ListSheetReads:
    """목록 후보 워크북의 모든 시트를 읽어 scan_list_schema와 scan_list_columns가 공유한다.

    목록 여부로 워크북을 제외하지 않는다. 시트별로 각 열의 값이 나타난 판본 수를
    _ColumnValues에 누적하여 합집합과 교집합을 같은 결과에서 계산한다."""
    import openpyxl

    shapes: list[_SheetShape] = []
    counted: dict[str, dict[str, Counter]] = {}
    instances: Counter = Counter()
    unreadable: list[dict] = []
    for meeting, rows in _list_reads(wg).items():
        for f, container, books in rows:
            if container is None:
                continue
            if not books:
                unreadable.append({"meeting": meeting, "file": f.name, "why": container})
                continue
            found = _workbooks(f)
            sources = found[1] if found else []
            for label, source in sources:
                shown = _shown(f, sources, label)
                try:
                    book = openpyxl.load_workbook(source, read_only=True, data_only=True)
                except Exception as exc:  # 측정 도구다: 어떤 실패든 이름을 붙여 남긴다
                    unreadable.append({"meeting": meeting, "file": shown,
                                       "why": f"열 수 없음: {type(exc).__name__}"})
                    continue
                try:
                    for name in book.sheetnames:
                        shape, local = _read_sheet(book[name], meeting, shown, container, name)
                        shapes.append(shape)
                        instances[name] += 1
                        into = counted.setdefault(name, {})
                        for key, values in local.items():
                            into.setdefault(key, Counter()).update(values)
                finally:
                    book.close()
    return _ListSheetReads(tuple(shapes), _ColumnValues(counted, instances),
                           tuple(unreadable))


def scan_list_schema(wg: str) -> dict:
    """목록 워크북이 어떤 시트를 담고, 그 1행이 무엇을 이름 붙이는가.

    Phase-1 은 이 머리행의 이름으로 속성을 만든다. 그래서 세 가지가 갈린다 — 이름이 회의마다
    다르면 같은 뜻의 칸이 서로 다른 속성이 되고, 이름이 없는 자리에 값이 서면 그 열은 통째로
    사라지며, 머리행이 1행이 아니면 첫 값 행이 이름으로 읽힌다. 1행을 **글자 그대로** 싣고,
    이름이 선 너비와 값이 선 너비를 따로 센다. 접은 이름도 함께 싣되 접기는 `_fold_header`
    하나만 쓴다.

    행은 **값이 선 행**으로 센다. 워크북이 담은 행 자리는 그보다 훨씬 크다 — 빈 행까지
    파일에 담겨 있기 때문이다. 두 수를 함께 싣는다: 하나만 실으면 이름으로는 어느 쪽을
    쟀는지 구별되지 않는다.
    """
    surface = _corpus(wg, "meetings", "source")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/list-schema")
    if _meetings(wg) is None:
        return _unmeasured(ledger, surface)

    reads = _list_sheet_shapes(wg)
    containers, sheet_names = Counter(), Counter()
    sheets_per_workbook, workbooks_per_meeting = Counter(), Counter()
    header_names: dict[str, Counter] = {}
    folded: dict[str, Counter] = {}
    layouts: dict[str, Counter] = {}
    layout_meetings: dict[str, dict[tuple, set]] = {}
    duplicates, unnamed_columns, without_rows = [], [], []
    offsets: dict[str, Counter] = {}
    rows_with_values, row_slots = Counter(), Counter()
    seen_books: set[tuple[str, str]] = set()

    for miss in reads.unreadable:
        ledger.expect(f"{miss['meeting']}/{miss['file']}")
        ledger.absent(f"{miss['meeting']}/{miss['file']}", miss["why"])
    for shape in reads.shapes:
        key = f"{shape.meeting}/{shape.shown}/{shape.sheet}"
        ledger.expect(key)
        ledger.scan(key)
        book = (shape.meeting, shape.shown)
        if book not in seen_books:
            seen_books.add(book)
            containers[shape.container] += 1
            workbooks_per_meeting[shape.meeting] += 1
        sheet_names[shape.sheet] += 1
        sheets_per_workbook[book] += 1
        rows_with_values[shape.sheet] += shape.rows
        row_slots[shape.sheet] += shape.row_slots
        offsets.setdefault(shape.sheet, Counter())[str(shape.first_value_offset)] += 1
        if not shape.header:
            without_rows.append({"meeting": shape.meeting, "file": shape.shown,
                                 "sheet": shape.sheet, "why": "행이 하나도 없다"})
            continue
        named = [h for h in shape.header if h]
        if not named:
            without_rows.append({"meeting": shape.meeting, "file": shape.shown,
                                 "sheet": shape.sheet, "why": "1행에 이름이 하나도 없다"})
        for name in named:
            header_names.setdefault(shape.sheet, Counter())[name] += 1
            folded.setdefault(_fold_header(name), Counter())[name] += 1
        repeated = {n: c for n, c in Counter(named).items() if c > 1}
        if repeated:
            duplicates.append({"meeting": shape.meeting, "file": shape.shown,
                               "sheet": shape.sheet, "names": _ranked(Counter(repeated))})
        headless = sorted(k for k in shape.fill if k.startswith(_UNNAMED_COLUMN))
        if headless:
            unnamed_columns.append({"meeting": shape.meeting, "file": shape.shown,
                                    "sheet": shape.sheet, "columns": headless,
                                    "named_width": shape.named_width,
                                    "value_width": shape.value_width,
                                    "filled": {k: shape.fill[k] for k in headless}})
        layout = tuple(shape.header[:shape.named_width])
        layouts.setdefault(shape.sheet, Counter())[layout] += 1
        layout_meetings.setdefault(shape.sheet, {}).setdefault(layout, set()).add(shape.meeting)

    _name_empty_surface(ledger, surface, "목록 워크북 시트")
    return {
        "measured": True,
        "workbooks": len(seen_books),
        "workbooks_per_meeting": _ranked(Counter(workbooks_per_meeting.values())),
        "meetings_with_several_workbooks": sorted(
            m for m, c in workbooks_per_meeting.items() if c > 1),
        "containers": _ranked(containers),
        "sheet_names": _ranked(sheet_names),
        "sheets_per_workbook": _ranked(Counter(sheets_per_workbook.values())),
        "header_names_by_sheet": {s: _ranked(c) for s, c in sorted(header_names.items())},
        "header_name_spellings_when_folded": {
            k: _ranked(v) for k, v in sorted(folded.items()) if len(v) > 1},
        "header_layouts": {
            sheet: [{"workbooks": n, "columns": list(layout),
                     "meetings": sorted(layout_meetings[sheet][layout])}
                    for layout, n in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))]
            for sheet, counter in sorted(layouts.items())},
        "duplicate_header_names": duplicates,
        "value_columns_without_header_name": unnamed_columns,
        "sheets_without_header_row": without_rows,
        "first_value_row_offsets": {s: _ranked(c) for s, c in sorted(offsets.items())},
        "rows": {s: {"with_values": rows_with_values[s], "slots_in_file": row_slots[s]}
                 for s in sorted(rows_with_values)},
        "unreadable": list(reads.unreadable),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_list_columns(wg: str) -> dict:
    """시트의 열별 값 수, 공통 값 수와 열 사이의 포함 관계를 집계한다.

    열 값과 판본 수를 함께 기록해 후속 스키마 설계에 사용할 관측값을 제공한다."""
    surface = _corpus(wg, "meetings", "source")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/list-columns")
    if _meetings(wg) is None:
        return _unmeasured(ledger, surface)

    reads = _list_sheet_shapes(wg)
    counted = reads.values.counted
    stats: dict[str, dict[str, dict[str, int]]] = {}
    declared: dict[str, set[str]] = {}
    by_meeting: dict[str, dict[str, dict[str, dict[str, int]]]] = {}
    for miss in reads.unreadable:
        ledger.expect(f"{miss['meeting']}/{miss['file']}")
        ledger.absent(f"{miss['meeting']}/{miss['file']}", miss["why"])
    for shape in reads.shapes:
        key = f"{shape.meeting}/{shape.shown}/{shape.sheet}"
        ledger.expect(key)
        ledger.scan(key)
        for position, name in enumerate(shape.header):
            if name:
                declared.setdefault(shape.sheet, set()).add(_column_key(shape.header, position))
        for column, filled in shape.fill.items():
            entry = stats.setdefault(shape.sheet, {}).setdefault(
                column, {"sheets": 0, "filled": 0, "distinct": 0, "in_every_sheet": 0})
            entry["sheets"] += 1
            entry["filled"] += filled
        by_meeting.setdefault(shape.meeting, {}).setdefault(
            shape.sheet, {})[shape.shown] = shape.fill

    #: 한 자리가 **그 자리가 선 판본 전부에** 실은 값. 분모는 시트 이름의 판본 수가 아니라
    #: 그 열이 값을 인 판본 수다 — `CN` 처럼 73벌 중 23벌에만 서는 열을 73으로 나누면 빌 수밖에
    #: 없고, 그 0 은 "공통 어휘가 없다"가 아니라 "분모를 다른 모집단에서 가져왔다"는 뜻이다.
    #: `stats` 의 `sheets` 가 그 분모다 — `fill` 과 값 집합은 같은 칸에서 함께 쌓이므로
    #: (`_read_sheet`) 두 모집단이 정확히 겹친다. 어긋나면 KeyError 로 드러나야 한다.
    shared = {sheet: {column: {v for v, n in tally.items()
                               if n == stats[sheet][column]["sheets"]}
                      for column, tally in columns.items()}
              for sheet, columns in counted.items()}
    #: 값 종류 수가 값이 존재하는 판본 수보다 작을 때만 값별 출현 횟수를 반환한다.
    #: 그 밖의 열은 종류 수만 남긴다. 이 기준으로 값의 의미나 개인정보 여부를 판별하지는 않는다.
    reused = {sheet: {column: vocabulary
                      for column, tally in sorted(columns.items())
                      if (vocabulary := _reused_vocabulary(
                          tally, stats[sheet][column]["sheets"]))}
              for sheet, columns in sorted(counted.items())}
    for sheet, columns in stats.items():
        for column, entry in columns.items():
            entry["distinct"] = len(counted.get(sheet, {}).get(column, ()))
            entry["in_every_sheet"] = len(shared.get(sheet, {}).get(column, ()))

    sets = {(sheet, column): set(tally)
            for sheet, columns in counted.items() for column, tally in columns.items()}
    keys = sorted(sets)
    containments = []
    for key in keys:
        values = sets[key]
        if not values:
            continue
        inside = [{"sheet": other[0], "column": other[1], "distinct": len(sets[other]),
                   "equal": len(values) == len(sets[other]), "same_sheet": other[0] == key[0]}
                  for other in keys if other != key and values <= sets[other]]
        if inside:
            containments.append({"sheet": key[0], "column": key[1],
                                 "distinct": len(values), "contained_in": inside})

    differs: dict[str, dict[str, dict[str, dict[str, int]]]] = {}
    for meeting, sheets in sorted(by_meeting.items()):
        for sheet, books in sorted(sheets.items()):
            if len(books) < 2:
                continue
            columns = sorted({c for fill in books.values() for c in fill})
            unequal = {c: {b: books[b].get(c, 0) for b in sorted(books)} for c in columns}
            unequal = {c: v for c, v in unequal.items() if len(set(v.values())) > 1}
            if unequal:
                differs.setdefault(meeting, {})[sheet] = unequal

    _name_empty_surface(ledger, surface, "목록 워크북 시트")
    return {
        "measured": True,
        "sheet_instances": _ranked(reads.values.instances),
        "by_sheet": {s: {c: stats[s][c] for c in sorted(stats[s])} for s in sorted(stats)},
        "columns_declared_but_never_filled": {
            s: sorted(declared[s] - set(stats.get(s, {}))) for s in sorted(declared)
            if declared[s] - set(stats.get(s, {}))},
        "values_of_columns_that_reuse_a_vocabulary": {
            sheet: columns for sheet, columns in reused.items() if columns},
        "value_sets_contained_in_another_column": containments,
        "fill_differs_between_workbooks_in_one_meeting": differs,
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


#: 본문을 여는 두 갈래 파일 형식. 여기 없는 확장자는 **여는 길이 없다**고 적는다 — 못 연 것을
#: 계수 0 으로 흡수하면 그 회의는 본문이 아예 없는 회의와 같은 모습이 된다.
_WORD_CONTAINERS = (".docx", ".docm")
_MARKUP_CONTAINERS = (".htm", ".html")
_DOCUMENT_CONTAINERS = _WORD_CONTAINERS + _MARKUP_CONTAINERS + (".doc",)

#: 절 번호를 인 줄머리. 3GPP 리포트는 번호와 제목을 탭으로 가른다.
_SECTION_NUMBER = re.compile(r"^\d+(?:\.\d+)*\t")

#: 줄머리 라벨 — 맨 `Status:` 와 대괄호를 두른 `[Agreement]:` 두 표기 형식을 함께 받는다. 어휘는
#: 여기서 고르지 않고 이 문법으로 **본문에서 캐낸다**. 콜론 뒤 `//` 만 물리치는데, 그 자리는
#: URI 가 authority 를 여는 표지(RFC 3986)라 `https://…` 의 scheme 이 라벨로 잡히기 때문이다.
#: 콜론 뒤 공백을 요구하지는 않는다 — 전자회의 표결이 `Yes:6.` `Objection:1.` 로 적힌다.
_LINE_LABEL = re.compile(r"^\[?\s*([A-Za-z][A-Za-z /]{0,28}?)\s*\]?\s*:(?!//)\s*(.*)$")

#: 사용 코드가 건너뛴다고 선언한 절의 글 조건(`annex.ANNEX_PATTERN`). 사용 코드는 여기에 제목 꼴 조건을 더해
#: 부록 머리를 고르므로(`annex.is_annex_heading`), 이 문법으로 센 줄에는 부록 머리가 아닌 줄도 든다.
_ANNEX_HEADING = re.compile(r"^Annex\s+[A-Z]", re.IGNORECASE)

#: 사용 코드가 **스스로 선언한** 입력. 판본 낱말과 파일 형식은 `docs/tsg/RAN/formal/RAN1/phase-2/README.md`
#: 의 "데이터 소스 = Final Report (DOCX/DOCM)" 에서, 결정 라벨은
#: `scripts/tsg/RAN/formal/RAN1/phase-2/report-parser/decision_extractor.py` 의
#: `DECISION_PATTERNS_HEADER` 에서 가져온다 — 이 스캐너가 고른 낱말이 아니다.
_CONSUMER_EDITION_WORD = "final"
_CONSUMER_DECISION_LABELS = ("agreement", "agreements", "conclusion", "conclusions",
                             "working assumption", "working assumptions")


def _name_words(name: str) -> list[str]:
    """확장자를 뺀 이름 속 낱말. 판본 어휘를 규칙으로 심지 않고 실측하기 위한 것이다."""
    return _WORD.findall(PurePosixPath(name).stem)


def _report_files(meeting: Path) -> list[tuple[Path, Path]]:
    """회의의 리포트 파일 (리포트 디렉토리, 파일) 쌍. 하위 디렉토리도 내려간다."""
    out: list[tuple[Path, Path]] = []
    for report in _meeting_children(meeting)["report"]:
        files, _ = _files_below(report)
        out += [(report, f) for f in files]
    return out


def _archive_documents(path: Path) -> tuple[list[tuple[str, bytes]], str | None]:
    """아카이브 안의 문서 멤버 (이름, 바이트). 못 열면 사유 — 빈 목록과 섞이지 않게."""
    try:
        with zipfile.ZipFile(path) as z:
            names, _ = _members(z)
            return ([(n, z.read(n)) for n in sorted(names)
                     if _suffix(n) in _DOCUMENT_CONTAINERS], None)
    except Exception as exc:  # 측정 도구다: 어떤 실패든 이름을 붙여 남긴다
        return [], f"열 수 없음: {type(exc).__name__}"


def _docx_lines(blob: bytes) -> tuple[list[tuple[str, str]], int]:
    """(문단 스타일, 문단 글) 목록과 표 수.

    표 안의 문단까지 담는다 — `Document.paragraphs` 는 본문 최상위만 돌려주므로 그것만 읽으면
    표에 적힌 줄이 통째로 빠진다. 스타일 이름을 얻지 못하는 문단은 건너뛰지 않고 이름을 붙여
    남긴다(이름 없는 자리가 '스타일 없음' 으로 흡수되지 않게).
    """
    from docx import Document as _Document
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph

    document = _Document(io.BytesIO(blob))
    lines: list[tuple[str, str]] = []
    for element in document.element.body.iter(qn("w:p")):
        paragraph = Paragraph(element, document)
        try:
            style = paragraph.style.name or "(스타일 이름 비어 있음)"
        except Exception as exc:
            style = f"(스타일 이름 없음: {type(exc).__name__})"
        lines.append((style, paragraph.text))
    return lines, len(document.tables)


def _markup_lines(blob: bytes) -> tuple[list[tuple[str, str]], int]:
    """마크업 문서의 문단별 태그 이름과 텍스트, 표 수를 반환한다.

    태그 단위 텍스트 조각을 그대로 세지 않고 문단 단위로 묶어 DOCX 결과와 맞춘다."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(blob, "lxml")
    blocks = [tag for tag in soup.find_all(_MARKUP_BLOCKS) if tag.get_text().strip()]
    outer = set()  # 글을 인 블록을 품은 블록 — 안쪽이 문단이므로 이쪽은 문단이 아니다
    for tag in blocks:
        for parent in tag.parents:
            if parent.name in _MARKUP_BLOCKS:
                outer.add(id(parent))
    carriers = [tag for tag in blocks if id(tag) not in outer]
    covered = {id(tag) for tag in carriers}
    for tag in carriers:
        covered.update(id(d) for d in tag.find_all(True))
    lines = [(tag.name, tag.get_text()) for tag in carriers]
    for tag in soup.find_all(True):
        if id(tag) in covered:
            continue
        own = "".join(child for child in tag.strings if child.parent is tag)
        if own.strip():
            lines.append((tag.name, own))
    return lines, len(soup.find_all("table"))


def _line_pieces(line: str, grammar: re.Pattern[str],
                 prefix: str) -> tuple[list[str], list[str], list[str]]:
    """본문 한 줄을 원문 일치, 문장부호 제거 후 일치, 문법 불일치로 나눈다.

    파일명용 `_grammar_pieces`와 달리 확장자를 제거하지 않는다."""
    matched: list[str] = []
    shed: list[str] = []
    off: list[str] = []
    for piece in _NAME_PIECES.split(line):
        verdict, core = _grammar_split(piece, grammar, prefix)
        if verdict == "맞음":
            matched.append(core)
        elif verdict == "바깥부호를 떼면 맞음":
            shed.append(core)
        elif verdict == "문법 밖":
            off.append(core)
    return matched, shed, off


def _read_document(name: str, blob: bytes) -> tuple[list[tuple[str, str]], int, str | None]:
    suffix = _suffix(name)
    try:
        if suffix in _WORD_CONTAINERS:
            lines, tables = _docx_lines(blob)
        elif suffix in _MARKUP_CONTAINERS:
            lines, tables = _markup_lines(blob)
        else:
            return [], 0, f"{suffix} 형식은 이 스캐너에서 지원하지 않는다"
    except Exception as exc:  # 측정 도구다: 어떤 실패든 이름을 붙여 남긴다
        return [], 0, f"열 수 없음: {type(exc).__name__}"
    return lines, tables, None


def _label_value(matched: re.Match, flat: list[tuple[str, str]], at: int) -> tuple[str, bool]:
    """라벨 뒤 값을 찾고 필요하면 다음 줄의 값을 사용한다.

    다음 줄도 라벨이거나 비어 있으면 값이 없는 것으로 반환한다.
    다음 줄 사용 여부를 함께 반환해 표기 형식을 구분한다."""
    value = matched.group(2).strip()
    if value:
        return value, False
    following = flat[at + 1][1] if at + 1 < len(flat) else ""
    if not following or _LINE_LABEL.match(following):
        return "", False
    return following, True


def _reused_vocabulary(counted: Counter, present: int) -> dict[str, int]:
    """값 종류 수가 문서 수 `present`보다 작을 때만 값별 등장 횟수를 반환한다.

    반환 항목 수는 `present` 미만이다. 이 조건은 관측된 종류 수를 제한하며
    값의 의미나 개인정보 포함 여부를 판별하지 않는다.
    시트명, 열명, 스타일명, 파일명, 회의명 등 이름 항목은 이 함수의 검사 대상이 아니다."""
    if len(counted) >= present:
        return {}
    return dict(sorted(counted.items()))


def _widest_reach(lines: Counter, bodies: dict, counted: dict, from_next: Counter,
                  bare: Counter, opened: int) -> dict:
    """출현 문서 수가 최대인 줄머리 라벨과 해당 라벨의 값별 출현 수를 반환한다.

    bodies_reached는 라벨별 문서 수의 최댓값이고, of_bodies_opened는 읽은 전체 문서 수다.
    두 수가 같으면 반환된 라벨이 읽은 모든 문서에 출현한다. 라벨이 없으면 최댓값은 0이다."""
    reach = max((len(b) for b in bodies.values()), default=0)
    return {
        "bodies_reached": reach,
        "of_bodies_opened": opened,
        "labels": {label: {"lines": lines[label],
                           "lines_without_a_value": bare[label],
                           "values_taken_from_the_next_line": from_next[label],
                           "distinct_values": len(counted.get(label, ())),
                           "reused_vocabulary":
                               _reused_vocabulary(counted.get(label, Counter()),
                                                  len(bodies[label]))}
                   for label in sorted(lines) if len(bodies[label]) == reach},
    }


def scan_report_editions(wg: str) -> dict:
    """리포트 판본별 파일 구성과 사용 코드가 선언한 입력 범위를 집계한다."""
    surface = _corpus(wg, "meetings", "source")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/report-editions")
    meetings = _meetings(wg)
    if meetings is None:
        return _unmeasured(ledger, surface)

    files_per_meeting = Counter()
    name_shapes, word_files = Counter(), Counter()
    word_meetings: dict[str, set[str]] = {}
    word_spellings: dict[str, Counter] = {}
    meeting_word_sets: dict[str, list[str]] = {}
    members_per_archive, member_suffixes = Counter(), Counter()
    member_words = Counter()
    documents_per_archive = Counter()
    several_documents: list[dict] = []
    document_containers: dict[str, set[str]] = {}
    loose_suffixes = Counter()
    nested, unreadable = [], []
    no_report_dir: list[str] = []

    for meeting in meetings:
        ledger.expect(meeting.name)
        found = _report_files(meeting)
        if not found:
            reason = ("리포트 디렉토리 없음" if not _meeting_children(meeting)["report"]
                      else "리포트 디렉토리에 파일 없음")
            ledger.absent(meeting.name, reason)
            no_report_dir.append(f"{meeting.name} — {reason}")
            continue
        ledger.scan(meeting.name)
        words_here: set[str] = set()
        for report, f in found:
            where = f"{meeting.name}/{f.relative_to(report.parent).as_posix()}"
            files_per_meeting[meeting.name] += 1
            name_shapes[_shape(f.name)] += 1
            for word in _name_words(f.name):
                folded = word.casefold()
                word_files[folded] += 1
                word_meetings.setdefault(folded, set()).add(meeting.name)
                word_spellings.setdefault(folded, Counter())[word] += 1
                words_here.add(folded)
            suffix = _suffix(f.name)
            if suffix != _ARCHIVE:
                loose_suffixes[suffix] += 1
                if suffix in _DOCUMENT_CONTAINERS:
                    document_containers.setdefault(suffix, set()).add(meeting.name)
                continue
            try:
                with zipfile.ZipFile(f) as z:
                    names, _ = _members(z)
                    members_per_archive[len(names)] += 1
                    documents = [n for n in names if _suffix(n) in _DOCUMENT_CONTAINERS]
                    documents_per_archive[len(documents)] += 1
                    if len(documents) > 1:
                        several_documents.append({"archive": where,
                                                  "documents": sorted(documents)})
                    for name in sorted(names):
                        member_suffixes[_suffix(name)] += 1
                        for word in _name_words(PurePosixPath(name).name):
                            member_words[word.casefold()] += 1
                        if _suffix(name) in _DOCUMENT_CONTAINERS:
                            document_containers.setdefault(_suffix(name), set()).add(meeting.name)
                        if _suffix(name) == _ARCHIVE:
                            nested.append({"archive": where, "member": name,
                                           "member_suffixes": _nested_suffixes(z, name)})
            except Exception as exc:  # 측정 도구다: 어떤 실패든 이름을 붙여 남긴다
                unreadable.append({"archive": where, "error": type(exc).__name__})
        meeting_word_sets[meeting.name] = sorted(words_here)

    by_word_set: dict[str, list[str]] = {}
    for name, words in meeting_word_sets.items():
        by_word_set.setdefault("+".join(words) or "(낱말 없음)", []).append(name)
    declared_word = sorted(m for m, w in meeting_word_sets.items()
                           if _CONSUMER_EDITION_WORD in w)
    declared_container = sorted(m for suffix in _WORD_CONTAINERS
                                for m in document_containers.get(suffix, ()))

    _name_empty_surface(ledger, surface, "리포트 파일")
    return {
        "measured": True,
        "meetings": len(meetings),
        "meetings_without_report_file": no_report_dir,
        "report_files": sum(files_per_meeting.values()),
        "files_per_meeting": _ranked(Counter(files_per_meeting.values())),
        "meetings_with_several_files": sorted(m for m, c in files_per_meeting.items() if c > 1),
        "file_name_shapes": _ranked(name_shapes),
        "file_name_words": {w: {"files": word_files[w], "meetings": len(word_meetings[w])}
                            for w in sorted(word_files)},
        "file_name_word_spellings_when_folded": {
            w: _ranked(c) for w, c in sorted(word_spellings.items()) if len(c) > 1},
        "meetings_by_file_name_word_set": {
            key: {"meetings": len(names), "names": sorted(names)}
            for key, names in sorted(by_word_set.items(), key=lambda kv: (-len(kv[1]), kv[0]))},
        "members_per_archive": _ranked(Counter(members_per_archive)),
        "member_suffixes": _ranked(member_suffixes),
        "member_name_words": _ranked(member_words),
        "documents_per_archive": _ranked(Counter(documents_per_archive)),
        "archives_with_several_documents": several_documents,
        "meetings_by_document_container": {
            suffix: {"meetings": len(names), "names": sorted(names)}
            for suffix, names in sorted(document_containers.items())},
        "loose_file_suffixes": _ranked(loose_suffixes),
        "nested_archives": nested,
        "unreadable_archives": unreadable,
        "consumer_declared_input": {
            "edition_word": _CONSUMER_EDITION_WORD,
            "containers": list(_WORD_CONTAINERS),
            "meetings_with_edition_word": len(declared_word),
            "meetings_without_edition_word": sorted(set(meeting_word_sets) - set(declared_word)),
            "meetings_with_declared_container": len(set(declared_container)),
            "meetings_without_declared_container": sorted(set(meeting_word_sets)
                                                          - set(declared_container)),
        },
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_report_body(wg: str) -> dict:
    """리포트의 워드프로세싱 문서 본문을 읽고 구조와 어휘를 집계한다.

    표 문서와 그 외 형식은 별도로 분류하고, 열 수 없는 형식도 누락 사유에 기록한다."""
    surface = _corpus(wg, "meetings", "source")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/report-body")
    meetings = _meetings(wg)
    if meetings is None:
        return _unmeasured(ledger, surface)

    opened_by_container = Counter()
    not_opened: list[dict] = []
    lines_total = tables_total = 0
    carrier_lines, carrier_bodies = Counter(), {}
    carrier_section_numbered = Counter()
    label_lines, label_bodies = Counter(), {}
    label_value_bodies: dict[str, Counter] = {}
    label_value_from_next_line, label_lines_without_value = Counter(), Counter()
    annex_headings, annex_bodies = 0, set()
    tdoc_hits, tdoc_shed, tdoc_bodies = 0, 0, set()
    tdoc_seen: set[str] = set()
    tdoc_off, tdoc_off_shapes, tdoc_off_meeting_named = 0, Counter(), 0
    bodies_per_meeting = Counter()
    grammar, prefix = axis.tdoc_pattern(wg), axis.tdoc_prefix(wg)
    # 문법 밖 번호 후보가 회의 번호인지 비교하도록 수집된 폴더명에서 회의 번호를 추출한다.
    # 레지스트리 접두사와 맞지 않는 폴더는 본문 스캔에서 제외하고 사유를 원장에 남긴다.
    stripped = {m: axis.strip_meeting_prefix(m.name, wg) for m in meetings}
    for m, rest in stripped.items():
        if rest is None:
            ledger.absent(m.name, "레지스트리의 어느 회의 폴더 접두와도 맞지 않음 — 본문을 열지 않았다")
    meetings = [m for m in meetings if stripped[m] is not None]
    meeting_labels = {_NAME_PIECES.split(stripped[m])[0].casefold() for m in meetings}

    for meeting in meetings:
        for report, f in _report_files(meeting):
            where = f"{meeting.name}/{f.relative_to(report.parent).as_posix()}"
            if _suffix(f.name) == _ARCHIVE:
                documents, why = _archive_documents(f)
                if why is not None:
                    ledger.expect(where)
                    ledger.absent(where, why)
                    not_opened.append({"document": where, "why": why})
                    continue
                documents = [(f"{where}>{name}", blob) for name, blob in documents]
            elif _suffix(f.name) in _DOCUMENT_CONTAINERS:
                documents = [(where, f.read_bytes())]
            else:
                continue

            for shown, blob in documents:
                ledger.expect(shown)
                lines, tables, why = _read_document(shown.rsplit(">", 1)[-1], blob)
                if why is not None:
                    ledger.absent(shown, why)
                    not_opened.append({"document": shown, "why": why})
                    continue
                ledger.scan(shown)
                opened_by_container[_suffix(shown.rsplit(">", 1)[-1])] += 1
                bodies_per_meeting[meeting.name] += 1
                lines_total += len(lines)
                tables_total += tables
                here_values: dict[str, set[str]] = {}
                flat: list[tuple[str, str]] = []
                for carrier, text in lines:
                    carrier_lines[carrier] += 1
                    carrier_bodies.setdefault(carrier, set()).add(shown)
                    flat += [(carrier, piece.strip()) for piece in text.split("\n")
                             if piece.strip()]
                for at, (carrier, piece) in enumerate(flat):
                    if _SECTION_NUMBER.match(piece):
                        carrier_section_numbered[carrier] += 1
                    if _ANNEX_HEADING.match(piece):
                        annex_headings += 1
                        annex_bodies.add(shown)
                    found, shed, off_grammar = _line_pieces(piece, grammar, prefix)
                    if found or shed:
                        tdoc_hits += len(found)
                        tdoc_shed += len(shed)
                        tdoc_bodies.add(shown)
                        tdoc_seen.update(found)
                        tdoc_seen.update(shed)
                    tdoc_off += len(off_grammar)
                    for off in off_grammar:
                        tdoc_off_shapes[_token_shape(off)] += 1
                        if off[len(prefix):].casefold() in meeting_labels:
                            tdoc_off_meeting_named += 1
                    matched = _LINE_LABEL.match(piece)
                    if matched:
                        label = matched.group(1).casefold()
                        label_lines[label] += 1
                        label_bodies.setdefault(label, set()).add(shown)
                        value, from_next = _label_value(matched, flat, at)
                        label_value_from_next_line[label] += int(from_next)
                        if value:
                            here_values.setdefault(label, set()).add(value)
                        else:
                            label_lines_without_value[label] += 1
                # 문서 안에서 중복을 제거한 값별로 출현 문서 수를 누적한다.
                for label, values in here_values.items():
                    label_value_bodies.setdefault(label, Counter()).update(values)

    _name_empty_surface(ledger, surface, "본문 문서")
    return {
        "measured": True,
        "bodies_opened": sum(opened_by_container.values()),
        "bodies_by_container": _ranked(opened_by_container),
        "bodies_per_meeting": _ranked(Counter(bodies_per_meeting.values())),
        "meetings_with_no_body_opened": sorted(
            m.name for m in meetings if not bodies_per_meeting.get(m.name)),
        "documents_not_opened": not_opened,
        "lines": lines_total,
        "tables": tables_total,
        "carriers": {c: {"lines": carrier_lines[c], "bodies": len(carrier_bodies[c]),
                         "section_numbered_lines": carrier_section_numbered.get(c, 0)}
                     for c in sorted(carrier_lines)},
        "line_head_labels_distinct": len(label_lines),
        "line_head_labels_by_body_count": _ranked(
            Counter(len(bodies) for bodies in label_bodies.values())),
        "line_head_labels_at_widest_reach": _widest_reach(
            label_lines, label_bodies, label_value_bodies, label_value_from_next_line,
            label_lines_without_value, sum(opened_by_container.values())),
        "consumer_declared_decision_labels": {
            label: {"lines": label_lines.get(label, 0),
                    "bodies": len(label_bodies.get(label, ()))}
            for label in _CONSUMER_DECISION_LABELS},
        "annex_headings": {"lines": annex_headings, "bodies": len(annex_bodies)},
        "tdoc_references": {
            "pieces_matching_grammar": tdoc_hits,
            "pieces_matching_after_shedding_outer_punctuation": tdoc_shed,
            "distinct": len(tdoc_seen),
            "bodies": len(tdoc_bodies),
            "pieces_with_prefix_off_grammar": tdoc_off,
            "off_grammar_naming_a_collected_meeting": tdoc_off_meeting_named,
            "off_grammar_shapes": _ranked(tdoc_off_shapes),
        },
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


#: TS 디렉토리 이름에서 release 디렉토리를 고르는 **사용 코드의** glob. 여기 적지 않고 사용 코드
#: 소스에서 읽는다 — 그 규칙이 `main()` 안에 있어 import 로 부를 수 없기 때문이다. 베껴 두면
#: 사용 코드가 규칙을 고쳐도 이쪽은 옛 읽기 규칙으로 계속 측정한다.
_CONSUMER_RELEASE_GLOB = re.compile(r'glob\(\s*["\'](\*/Rel-[^"\']*)["\']\s*\)')

#: 사용 코드가 release 디렉토리 고르기를 공통 함수에 맡긴 경우. 그때는 glob 글자가 소스에 없으므로,
#: 그 함수를 import 해 그대로 부른다(`_ts_cells`). 규칙을 여기서 다시 쓰지 않는다.
_CONSUMER_DELEGATES_SCOPE = re.compile(r"from\s+ts_release_slots\s+import\b[^\n]*\brelease_scope\b")
RELEASE_SCOPE_RULE = "ts_release_slots.release_scope"

#: 문서 번호 표기. **계열을 심지 않는다** — `TS 38.` 처럼 계열을 박으면 다른 파티션의 참조가
#: 조용히 0 이 되고, 그 0 은 "참조가 없다" 와 글자 그대로 같다. 계열 자리를 열어 두고 실측한
#: 계열 분포를 싣는 것이 이 절의 일이다.
_TS_REFERENCE = re.compile(r"\bTS\s+(\d{2})\.(\d{3}(?:-\d+)?)")


def _consumer_release_glob(consumer: str) -> tuple[str | None, str]:
    """사용 코드가 release 디렉토리를 고르는 glob 과, 그것을 어디서 얻었는지."""
    path = _ts_parser_path(consumer)
    if not path.is_file():
        return None, f"{consumer} 의 TS 파서가 없다"
    source = path.read_text(encoding="utf-8")
    found = _CONSUMER_RELEASE_GLOB.findall(source)
    if not found and _CONSUMER_DELEGATES_SCOPE.search(source):
        return RELEASE_SCOPE_RULE, "파서가 `ts_release_slots.release_scope` 에 맡김"
    if not found:
        return None, "파서 소스에서 release glob 을 찾지 못했다"
    if len(set(found)) > 1:
        return None, f"파서 소스에 release glob 이 여럿이다: {sorted(set(found))}"
    return found[0], "파서 소스에서 읽음"


def _ts_cells(wg: str, consumer: str) -> tuple[Path, str | None, list[Path], str]:
    """(TS source 경로, 선택 규칙, 선택된 release 디렉토리 목록, 규칙 출처)를 반환한다."""
    base = _corpus(wg, "TS", "source")
    pattern, origin = _consumer_release_glob(consumer)
    if pattern is None or not base.is_dir():
        return base, pattern, [], origin
    if pattern == RELEASE_SCOPE_RULE:
        # 본문 유무는 이 스캔이 셀마다 따로 잰다. 그래서 본문 판정은 모두 참으로 넘기고,
        # 실제 처리 함수가 선택하는 release 디렉터리 전부를 셀로 받는다.
        scope = ts_release_slots.release_scope(base, lambda rel_dir: [rel_dir])
        return base, pattern, sorted(rel_dir for _, _, rel_dir in scope.pairs), origin
    return base, pattern, sorted(p for p in base.glob(pattern) if p.is_dir()), origin


def scan_ts_release_slots(wg: str, consumer: str) -> dict:
    """TS 원본 디렉토리를 사용 코드의 릴리스 선택 규칙과 대조한다.

    아카이브와 멤버 확장자 집계는 Phase-0 결과를 사용한다."""
    surface = _corpus(wg, "TS", "source")
    ledger = axis.ScanLedger(name=f"{wg}/TS/release-slots")
    base, pattern, cells, origin = _ts_cells(wg, consumer)
    if not base.is_dir():
        return _unmeasured(ledger, surface)
    if pattern is None:
        ledger.absent(_rel(surface), f"소비자 발견 규칙을 읽지 못했다 — {origin}")
        return {"measured": False, "reason": origin,
                "consumer": {"wg": consumer, "release_glob": None, "release_glob_origin": origin},
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    parser = _reference_parser(consumer)
    body_parts = Counter()
    cover_suffixes = Counter()
    twin_present = 0
    disagreement = _closed_fork(*(f"본문 {b} · 표지 {c}"
                                  for b in ("있음", "없음") for c in ("있음", "없음")))
    body_name_suffix_words = Counter()
    no_body: list[str] = []
    specs: set[str] = set()
    release_words = Counter()

    for cell in cells:
        name = f"{cell.parent.name}/{cell.name}"
        ledger.expect(name)
        specs.add(cell.parent.name)
        release_words[cell.name] += 1

        twin = ts_release_slots.twin_slot(cell)
        if twin is not None and twin.is_dir():
            twin_present += 1

        found = ts_release_slots.release_docx(cell)
        body_parts[len(found)] += 1
        for f in found:
            stem = PurePosixPath(f.name).stem
            body_name_suffix_words["_" + stem.split("_")[-1] if "_" in stem else "(접미 없음)"] += 1

        cover = ts_cover_metadata._find_doc(cell)
        cover_suffixes[_suffix(cover.name) if cover is not None else "(없음)"] += 1

        disagreement[f"본문 {'있음' if found else '없음'} · 표지 {'있음' if cover else '없음'}"] += 1
        if found or cover is not None:
            ledger.scan(name)
        else:
            ledger.absent(name, "소비자 발견 규칙 둘 다 아무것도 집지 못했다")
            no_body.append(name)

    _name_empty_surface(ledger, surface, "release 디렉토리")
    out = {
        "measured": True,
        "consumer": {"wg": consumer, "release_glob": pattern, "release_glob_origin": origin,
                     "parser_module_loaded": parser is not None},
        "cells_reached_by_consumer_glob": len(cells),
        "specs": len(specs),
        "release_words": _ranked(release_words),
        "body_parts_per_cell": _ranked(body_parts),
        "body_name_suffix_words": _ranked(body_name_suffix_words),
        "cover_document_suffixes": _ranked(cover_suffixes),
        "discovery_agreement": _ranked(disagreement),
        "cells_with_derived_twin": twin_present,
        "cells_no_rule_reached": len(no_body),  # 이름은 `absences` 가 사유와 함께 인다
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }
    if parser is not None and hasattr(parser, "find_body_parts"):
        chosen = Counter()
        for cell in cells:
            chosen[len(parser.find_body_parts(cell))] += 1
        out["body_parts_chosen_per_cell"] = _ranked(chosen)
    return out


def scan_ts_cover_metadata(wg: str, consumer: str) -> dict:
    """표지의 release·version 추출 결과와 폴더 이름의 일치 여부를 센다.

    사용 코드는 표지 앞부분의 비어 있지 않은 문단에서 값을 읽는다. 문단 0건에는 빈 문서와
    읽기 예외가 함께 포함되며, 문단이 있어도 두 문법에 맞는 값이 없을 수 있다.
    기존 결과 키 "문단 0 — 그릇을 열지 못했다"는 호환성을 위해 유지한다.
    이 키는 비어 있지 않은 문단이 0건이라는 뜻이며, 열기 실패만을 뜻하지 않는다.
    """
    surface = _corpus(wg, "TS", "source")
    ledger = axis.ScanLedger(name=f"{wg}/TS/cover-metadata")
    base, pattern, cells, origin = _ts_cells(wg, consumer)
    if not base.is_dir():
        return _unmeasured(ledger, surface)
    if pattern is None:
        ledger.absent(_rel(surface), f"소비자 발견 규칙을 읽지 못했다 — {origin}")
        return {"measured": False, "reason": origin,
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    outcomes = _closed_fork("표지 문서 없음", "문단 0 — 그릇을 열지 못했다",
                            "문단은 읽히는데 두 문법 다 맞지 않음",
                            "release 만 캠", "version 만 캠", "둘 다 캠")
    version_shapes = Counter()
    release_agreement = _closed_fork("폴더 낱말과 같음")
    paragraphs_seen = Counter()

    for cell in cells:
        name = f"{cell.parent.name}/{cell.name}"
        ledger.expect(name)
        cover = ts_cover_metadata._find_doc(cell)
        if cover is None:
            ledger.absent(name, "표지 규칙이 집을 문서가 없다")
            outcomes["표지 문서 없음"] += 1
            continue
        ledger.scan(name)
        paragraphs = ts_cover_metadata.read_cover_paragraphs(cover)
        paragraphs_seen[len(paragraphs)] += 1
        version = ts_cover_metadata.cover_version(cover)
        release = ts_cover_metadata.cover_release(cover)
        if version is None and release is None:
            outcomes["문단 0 — 그릇을 열지 못했다" if not paragraphs
                     else "문단은 읽히는데 두 문법 다 맞지 않음"] += 1
        elif version is None:
            outcomes["release 만 캠"] += 1
        elif release is None:
            outcomes["version 만 캠"] += 1
        else:
            outcomes["둘 다 캠"] += 1
        if version is not None:
            version_shapes[_shape(version)] += 1
        if release is not None:
            release_agreement["폴더 낱말과 같음" if release == cell.name
                              else f"어긋남 — 표지 {release} · 폴더 {cell.name}"] += 1

    _name_empty_surface(ledger, surface, "release 디렉토리")
    return {
        "measured": True,
        "consumer": {"wg": consumer, "release_glob": pattern},
        "cells": len(cells),
        "outcomes": _ranked(outcomes),
        "cover_paragraphs_read": _ranked(paragraphs_seen),
        "version_shapes": _ranked(version_shapes),
        "release_vs_folder": _ranked(release_agreement),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_ts_body_shape(wg: str, consumer: str) -> dict:
    """TS 문서를 열어 본문 구조를 집계하고 열기 실패 사유를 기록한다."""
    surface = _corpus(wg, "TS", "source")
    ledger = axis.ScanLedger(name=f"{wg}/TS/body-shape")
    base, pattern, cells, origin = _ts_cells(wg, consumer)
    if not base.is_dir():
        return _unmeasured(ledger, surface)
    if pattern is None:
        ledger.absent(_rel(surface), f"소비자 발견 규칙을 읽지 못했다 — {origin}")
        return {"measured": False, "reason": origin,
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    parser = _reference_parser(consumer)
    if parser is None:
        ledger.absent(_rel(surface), f"{consumer} 의 TS 파서를 싣지 못했다")
        return {"measured": False, "reason": f"{consumer} 파서 부재",
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    heading_styles = frozenset(parser.HEADING_LEVEL_MAP)
    # 정규화와 문법 적용 순서를 공유하도록 사용 코드의 캡션 추출 함수를 호출한다.
    # 이 스캔은 TH/TF 스타일로 먼저 제한하지 않고 모든 문단에 적용한다.
    # 캡션이 추출된 문단의 스타일은 caption_carrier_styles에 집계한다.
    caption_readers = [(kind, getattr(parser, fn)) for kind, fn in
                       (("table", "extract_table_info"), ("figure", "extract_figure_info"))
                       if hasattr(parser, fn)]
    # 절 인용의 문법은 파서가 들여오는 공통 모듈(`ts_citation`)에 산다. 그 꼴들을 이름째 싣고,
    # 파서에 남은 TS-only 문법을 곁들인다 — 어느 한쪽만 행사하면 다른 쪽이 조용히 0 이 된다.
    citation = getattr(parser, "ts_citation", None)
    consumer_refs = ([(f"ts_citation.{name}", grammar) for name, grammar, *_ in
                      getattr(citation, "EXTERNAL_FORMS", ())]
                     + [(name, getattr(parser, name)) for name in
                        ("REF_CROSS_TS_ONLY",) if hasattr(parser, name)])

    opened, unopened = 0, Counter()
    styles = Counter()
    heading_numbers = _closed_fork("번호를 떼지 못함", "문법에 맞음", "문법 밖")
    caption_hits = _closed_fork(*(f"{kind}/{verdict}" for kind, _ in caption_readers
                                  for verdict in ("캡션 딸림", "번호만")))
    caption_styles = Counter()
    ref_series = Counter()
    ref_by_consumer = _closed_fork(*(name for name, _ in consumer_refs))
    lines_total, tables_total = 0, 0

    for cell in cells:
        name = f"{cell.parent.name}/{cell.name}"
        ledger.expect(name)
        by_name: dict[str, bytes] = {}
        # 변환본 디렉토리(twin)를 먼저 읽고 원본 디렉토리(cell)를 나중에 읽는다.
        # 파일명이 같으면 원본 바이트를 사용한다. 변환본도 포함하여 변환된 .docx를 검사한다.
        twin = ts_release_slots.twin_slot(cell)
        for place in ((twin,) if twin is not None else ()) + (cell,):
            if not place.is_dir():
                continue
            for archive in sorted(place.glob(f"*{_ARCHIVE}")):
                got, why = _archive_documents(archive)
                if why is not None:
                    unopened[why] += 1
                by_name.update(got)
            for loose in sorted(place.iterdir()):
                if loose.is_file() and _suffix(loose.name) in _DOCUMENT_CONTAINERS:
                    by_name[loose.name] = loose.read_bytes()
        members = [(n, by_name[n]) for n in sorted(by_name)]
        if not members:
            ledger.absent(name, "이 셀에서 열 문서를 찾지 못했다")
            continue
        read_any = False
        for member, blob in members:
            lines, tables, why = _read_document(member, blob)
            if why is not None:
                unopened[why] += 1
                continue
            read_any = True
            opened += 1
            lines_total += len(lines)
            tables_total += tables
            for style, text in lines:
                styles[style] += 1
                text = text.strip()
                if not text:
                    continue
                if style in heading_styles:
                    # 제목 번호 추출과 유효성 판정은 각각 사용 코드의 함수를 호출한다.
                    # 사용 코드가 지원하는 제목 형식과 정규화 순서를 이 스캔에서도 공유한다.
                    number, _ = parser.parse_heading_text(text, style)
                    if not number:
                        heading_numbers["번호를 떼지 못함"] += 1
                    elif parser.is_valid_section_number(number):
                        heading_numbers["문법에 맞음"] += 1
                    else:
                        heading_numbers["문법 밖"] += 1
                for kind, reader in caption_readers:
                    got = reader(text)
                    if got is None:
                        continue
                    _number, caption = got
                    caption_hits[f"{kind}/{'캡션 딸림' if caption else '번호만'}"] += 1
                    caption_styles[style] += 1
                    break
                for series, _number in _TS_REFERENCE.findall(text):
                    ref_series[series] += 1
                for rname, grammar in consumer_refs:
                    ref_by_consumer[rname] += len(grammar.findall(text))
        if read_any:
            ledger.scan(name)
        else:
            ledger.absent(name, "찾은 문서를 하나도 열지 못했다")

    _name_empty_surface(ledger, surface, "release 디렉토리")
    return {
        "measured": True,
        "consumer": {"wg": consumer, "heading_styles": len(heading_styles),
                     "caption_readers": [n for n, _ in caption_readers],
                     "reference_grammars": [n for n, _ in consumer_refs]},
        "cells": len(cells),
        "documents_opened": opened,
        "documents_not_opened": _ranked(unopened),
        "lines": lines_total,
        "tables": tables_total,
        "paragraph_styles_distinct": len(styles),
        "paragraph_styles_in_consumer_map": _ranked(
            Counter({s: n for s, n in styles.items() if s in heading_styles})),
        "paragraph_styles_off_consumer_map": _ranked(
            Counter({s: n for s, n in styles.items() if s not in heading_styles})),
        "heading_number_grammar": _ranked(heading_numbers),
        "caption_grammar_hits": _ranked(caption_hits),
        "caption_carrier_styles": _ranked(caption_styles),
        "reference_series_measured": _ranked(ref_series),
        "reference_hits_by_consumer_grammar": _ranked(ref_by_consumer),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


#: CR 처리 파이프라인에서 **원본 코퍼스에 직접 손을 대는** 두 모듈. 뒤 두 모듈
#: (`03_generate_cr_jsonld.py`·`04_validate_cr_jsonld.py`)은 앞 둘의 산출만 읽으므로 원본을
#: 여는 규칙이 없다 — 그래서 읽기 규칙을 구하러 가는 곳은 여기 둘뿐이다.
_CR_CONSUMER_MODULES = (("cover", "01_parse_cover_sheets.py"),
                        ("docs", "02_parse_cr_documents.py"))

# 처리 코드에서 경로 결합식을 찾을 지역 변수명이다.
# 이 변수가 바뀌어 규칙을 추출하지 못하면 대체 값을 사용하지 않고 사유를 반환한다.
_CR_RELEASE_CELL_VAR = "rel_dir"


def _cr_parser_dir(consumer: str) -> Path:
    return axis.tree_path("scripts", wg=consumer, phase=4) / "cr-parser"


def _load_muted(path: Path, name: str):
    """모듈 로드 중 `logging.FileHandler`와 `logging.basicConfig`를 대체한다.

    최상위 로깅 초기화가 기존 로그를 쓰기 모드로 열지 않도록 대체한 뒤 복원한다.
    다른 모듈 부수효과까지 차단하지는 않는다. WG별 모듈 이름으로 캐시 충돌을 구분한다."""
    import importlib.util
    import logging

    real_handler, real_basic = logging.FileHandler, logging.basicConfig
    missing = object()
    previous = sys.modules.get(name, missing)
    logging.FileHandler = lambda *a, **k: logging.NullHandler()
    logging.basicConfig = lambda *a, **k: None
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        # 실행 **전에** 등록한다 — `@dataclass` 가 `__module__` 로 `sys.modules` 를 되짚는다.
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    except BaseException:
        # 실패·중단한 모듈을 캐시에 남기지 않고 이전 등록 상태를 되돌린다.
        if previous is missing:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        raise
    finally:
        logging.FileHandler, logging.basicConfig = real_handler, real_basic


@functools.lru_cache(maxsize=None)
def _cr_consumer(consumer: str) -> tuple[dict, dict]:
    """CR 파서 모듈과 모듈을 불러오지 못한 사유를 반환한다."""
    base = _cr_parser_dir(consumer)
    modules: dict[str, object | None] = {}
    why: dict[str, str] = {}
    for key, filename in _CR_CONSUMER_MODULES:
        path = base / filename
        if not path.is_file():
            modules[key], why[key] = None, f"{_rel(path)} 없음"
            continue
        try:
            modules[key] = _load_muted(path, f"_cr_{key}_{consumer}")
            why[key] = _rel(path)
        except Exception as exc:  # 싣지 못한 것을 부재로 흡수하지 않는다
            modules[key], why[key] = None, f"{_rel(path)} 를 싣지 못했다: {type(exc).__name__}"
    return modules, why


@functools.lru_cache(maxsize=None)
def _cr_sources(consumer: str) -> dict:
    base = _cr_parser_dir(consumer)
    return {key: (base / filename).read_text(encoding="utf-8")
            for key, filename in _CR_CONSUMER_MODULES if (base / filename).is_file()}


def _ast_call_str_args(source: str, method: str) -> set[str]:
    """`<무엇>.method("리터럴")` 의 문자열 인자."""
    import ast

    out: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == method and len(node.args) == 1
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)):
            out.add(node.args[0].value)
    return out


def _ast_path_join_names(source: str, owner: str) -> set[str]:
    """owner / "문자열" 형태의 경로 결합식에서 오른쪽 문자열을 추출한다."""
    import ast

    out: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
                and isinstance(node.left, ast.Name) and node.left.id == owner
                and isinstance(node.right, ast.Constant)
                and isinstance(node.right.value, str)):
            out.add(node.right.value)
    return out


def _ast_suffix_gate(source: str) -> set[str]:
    """사용 코드가 `suffix.lower()`와 비교하는 확장자 문자열을 추출한다."""
    import ast

    out: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Compare):
            continue
        attrs = {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}
        if not {"suffix", "lower"} <= attrs:
            continue
        for side in [node.left, *node.comparators]:
            # 확장자 비교식의 문자열 상수와 tuple/list/set 안의 문자열 상수를 읽는다.
            # 비교 연산자의 허용·제외 의미까지 해석하는 함수는 아니다.
            for piece in (side.elts if isinstance(side, (ast.Tuple, ast.List, ast.Set))
                          else [side]):
                if isinstance(piece, ast.Constant) and isinstance(piece.value, str):
                    out.add(piece.value)
    return out


def _ast_second_str_args(source: str, func: str) -> set[str]:
    """이름이 func인 두 인자 함수 호출에서 둘째 인자가 문자열 상수이면 추출한다."""
    import ast

    out: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id == func and len(node.args) == 2
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)):
            out.add(node.args[1].value)
    return out


def _mined_one(found: dict, what: str) -> dict:
    """추출된 값들의 합집합이 한 값일 때 반환하고, 없거나 여러 값이면 사유를 반환한다."""
    seen = {key: values for key, values in found.items() if values}
    if not seen:
        return {"value": None, "origin": f"{what} 을 소비자 소스에서 찾지 못했다"}
    union = sorted(set().union(*seen.values()))
    if len(union) > 1:
        return {"value": None, "origin": f"{what} 이 소비자 소스에서 갈린다: {union}"}
    return {"value": union[0], "origin": f"{'·'.join(sorted(seen))} 소스에서 읽음"}


@functools.lru_cache(maxsize=None)
def _cr_reading_rules(consumer: str) -> dict:
    """CR 사용 코드의 키 추출, Form 판정과 문서 확장자 규칙을 읽는다."""
    sources = _cr_sources(consumer)
    if not sources:
        return {"available": False,
                "reason": f"{_rel(_cr_parser_dir(consumer))} 에 CR 파서 소스가 없다"}
    rules = {
        "available": True,
        "release_prefix": _mined_one(
            {k: _ast_call_str_args(t, "startswith") for k, t in sources.items()}, "release 접두"),
        "tsg_dir_name": _mined_one(
            {k: _ast_path_join_names(t, _CR_RELEASE_CELL_VAR) for k, t in sources.items()},
            "팩이 사는 칸 이름"),
        "cover_suffix": _mined_one(
            {k: _ast_call_str_args(t, "endswith") for k, t in sources.items()}, "표지 접미"),
        "document_suffix": _consumer_containers(consumer),
    }
    labels: set[str] = set()
    for text in sources.values():
        labels |= _ast_second_str_args(text, "get_field_value")
    rules["cr_form_field_labels"] = sorted(labels)
    return rules


def _consumer_containers(consumer: str) -> dict:
    """문서 파서가 호출하는 `cr_inputs.collect`의 허용 확장자를 읽는다.

    파서 본문의 다른 확장자 리터럴이 입력 문서 형식에 섞이지 않도록 호출 대상을 사용한다."""
    modules, why = _cr_consumer(consumer)
    inputs = getattr(modules.get("docs"), "cr_inputs", None)
    if inputs is None:
        return {"value": None, "origin": why.get("docs", "") + " — 모으기 모듈 `cr_inputs` 를 부르지 않는다"}
    return {"value": {"open": inputs.DOCUMENT_SUFFIX, "after_conversion": inputs.CONVERTED_SUFFIX},
            "origin": f"{_rel(Path(inputs.__file__))} 의 DOCUMENT_SUFFIX · CONVERTED_SUFFIX"}


def _rule_value(rules: dict, key: str) -> str | None:
    return rules.get(key, {}).get("value") if rules.get("available") else None


def _rules_unread(ledger: axis.ScanLedger, surface: Path, consumer: str,
                  rules: dict, missing: list[str]) -> dict:
    """규칙을 읽지 못해 **재지 못한** 절. 재지 못한 것을 0 으로 적지 않는다."""
    ledger.absent(_rel(surface), f"소비자 읽기 규칙을 읽지 못했다 — {', '.join(missing)}")
    return {"measured": False, "reason": f"소비자 읽기 규칙 미해독: {', '.join(missing)}",
            "consumer": {"wg": consumer, "rules": rules},
            "absences": ledger.absences, "vacuous": ledger.vacuous}


def _cr_archives(wg: str, prefix: str, tsg_name: str) -> list[Path]:
    """원본 CR 팩 아카이브를 열거한다. 사용 코드가 읽는 추출 문서와 구분한다."""
    base = _corpus(wg, "change-requests", "source")
    if not base.is_dir():
        return []
    out: list[Path] = []
    for cell in sorted(p for p in base.iterdir() if p.is_dir()):
        if not cell.name.startswith(prefix):
            continue
        tsg_dir = cell / tsg_name
        if not tsg_dir.is_dir():
            continue
        out.extend(sorted(f for f in tsg_dir.iterdir()
                          if f.is_file() and f.suffix.lower() == _ARCHIVE))
    return out


def _pack_piece_shape(piece: str, stem: str) -> str:
    """팩 이름이 처음 등장하는 위치를 {pack}으로 표시하고 나머지 부분을 구조 패턴으로 바꾼다.

    팩 이름이 없으면 조각 전체에 _token_shape를 적용한다. 원래 이름의 단어는 반환하지 않는다."""
    at = piece.lower().find(stem.lower())
    if at < 0:
        return _token_shape(piece)
    return f"{_token_shape(piece[:at])}{{pack}}{_token_shape(piece[at + len(stem):])}"


def _cr_consumer_discovery(consumer: str, surface: Path) -> dict:
    """실제 CR 처리 모듈의 INPUT_DIR를 측정 대상 경로로 설정한 뒤 세 발견 함수를 호출한다.

    표지, 표지 없는 팩, CR 문서를 각각 집계한다. main()은 호출하지 않으며,
    INPUT_DIR의 원래 값은 성공 여부와 관계없이 finally에서 복원한다."""
    if not surface.is_dir():
        return {"measured": False,
                "reason": f"{_rel(surface)} 없음 — 소비자의 발견 표면이 이 파티션에 없다"}
    modules, why = _cr_consumer(consumer)
    missing = [key for key, module in modules.items() if module is None]
    if missing:
        return {"measured": False, "reason": "; ".join(why[key] for key in missing)}

    saved = {key: module.INPUT_DIR for key, module in modules.items()}
    try:
        for module in modules.values():
            module.INPUT_DIR = surface
        covers = modules["cover"].collect_cover_sheets()
        coverless = modules["cover"].collect_packs_without_covers()
        cr_docs = modules["docs"].collect_cr_documents()
    finally:
        for key, module in modules.items():
            module.INPUT_DIR = saved[key]

    return {
        "measured": True,
        "surface": _rel(surface),
        "covers_found": len(covers),
        "packs_with_cover": len({path.parent.name for path, _ in covers}),
        "packs_without_cover": len(coverless),
        "cr_documents_found": len(cr_docs),
        "covers_by_release": _ranked(Counter(release for _, release in covers)),
        "cr_documents_by_release": _ranked(Counter(release for _, release in cr_docs)),
    }


def scan_cr_pack_slots(wg: str, consumer: str) -> dict:
    """CR 팩의 원본 아카이브 구성을 사용 코드 입력 규칙과 대조한다."""
    surface = _corpus(wg, "change-requests", "source")
    ledger = axis.ScanLedger(name=f"{wg}/CR/pack-slots")
    if not surface.is_dir():
        return _unmeasured(ledger, surface)

    rules = _cr_reading_rules(consumer)
    prefix = _rule_value(rules, "release_prefix")
    tsg_name = _rule_value(rules, "tsg_dir_name")
    missing = [name for name, value in (("release 접두", prefix), ("팩 칸 이름", tsg_name))
               if value is None]
    if missing:
        return _rules_unread(ledger, surface, consumer, rules, missing)

    release_words = Counter()
    off_rule_shapes = Counter()
    children = Counter()
    children_off_rule = Counter()
    archive_suffixes = Counter()
    archives_by_release: dict[str, int] = {}

    for cell in sorted(p for p in surface.iterdir() if p.is_dir()):
        if not cell.name.startswith(prefix):
            off_rule_shapes[_token_shape(cell.name)] += 1
            continue
        ledger.expect(cell.name)
        release_words[cell.name] += 1
        for kid in sorted(p for p in cell.iterdir() if p.is_dir()):
            children[kid.name] += 1
            if kid.name != tsg_name:
                children_off_rule[kid.name] += 1
        tsg_dir = cell / tsg_name
        if not tsg_dir.is_dir():
            ledger.absent(cell.name, f"소비자가 내려가는 {tsg_name!r} 칸이 없다")
            continue
        here = 0
        for entry in sorted(tsg_dir.iterdir()):
            if entry.is_dir():
                children_off_rule[f"{tsg_name}/(디렉토리)"] += 1
                continue
            archive_suffixes[_suffix(entry.name)] += 1
            if entry.suffix.lower() == _ARCHIVE:
                here += 1
        archives_by_release[cell.name] = here
        ledger.scan(cell.name)

    _name_empty_surface(ledger, surface, "release 디렉토리")
    return {
        "measured": True,
        "consumer": {"wg": consumer, "rules": rules},
        "source_surface": _rel(surface),
        "release_cells": len(release_words),
        "release_words": _ranked(release_words),
        "release_cells_off_consumer_prefix": _ranked(off_rule_shapes),
        "release_cell_children": _ranked(children),
        "children_off_consumer_rule": _ranked(children_off_rule),
        "pack_archives": sum(archives_by_release.values()),
        "pack_archives_by_release": dict(sorted(archives_by_release.items())),
        "pack_cell_file_suffixes": _ranked(archive_suffixes),
        "consumer_discovery": _cr_consumer_discovery(
            consumer, _corpus(wg, "change-requests", "derived")),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_cr_pack_cover(wg: str, consumer: str) -> dict:
    """원본 CR 팩에서 사용 코드의 표지 파일 선택 규칙을 적용한다.

    표지 이름 접미와 문서 형식을 나누어 표지 부재와 변환 전 문서를 구분한다."""
    from docx import Document as _Document

    surface = _corpus(wg, "change-requests", "source")
    ledger = axis.ScanLedger(name=f"{wg}/CR/pack-cover")
    if not surface.is_dir():
        return _unmeasured(ledger, surface)

    rules = _cr_reading_rules(consumer)
    prefix = _rule_value(rules, "release_prefix")
    tsg_name = _rule_value(rules, "tsg_dir_name")
    cover_rule = _rule_value(rules, "cover_suffix")
    missing = [name for name, value in (("release 접두", prefix), ("팩 칸 이름", tsg_name),
                                        ("표지 접미", cover_rule)) if value is None]
    if missing:
        return _rules_unread(ledger, surface, consumer, rules, missing)

    modules, why = _cr_consumer(consumer)
    cover_module = modules.get("cover")
    cover_word = PurePosixPath(cover_rule).stem.lower()
    cover_container = _suffix(cover_rule)

    archives = _cr_archives(wg, prefix, tsg_name)
    evidence = _closed_fork("소비자 규칙 그대로 걸림",
                            f"표지 낱말은 있으나 그릇이 {cover_container} 가 아님",
                            "표지 낱말이 없음")
    hits_per_archive = Counter()
    member_suffixes = Counter()
    names_without_cover_word: set[str] = set()
    pieces_without_cover_word = Counter()
    # 이름 패턴의 종류 수와 해당 패턴을 집계한 멤버 수를 함께 기록한다.
    pack_named_members = 0
    archives_with_no_selfnamed_member = 0
    word_containers = Counter()
    unreadable = Counter()
    forks_total = 0
    members_total = 0
    opened = 0
    not_opened = Counter()
    meeting_hits = _closed_fork("값 있음", "빈 값")
    meeting_shapes = Counter()
    tables_per_cover = Counter()
    header_widths = Counter()
    entries_per_cover = Counter()
    rows_without_entry = 0

    for archive in archives:
        ledger.expect(_rel(archive))
        try:
            with zipfile.ZipFile(archive) as bundle:
                names, forks = _members(bundle)
                blobs = {}
                for name in names:
                    leaf = PurePosixPath(name).name
                    member_suffixes[_suffix(leaf)] += 1
                    if leaf.lower().endswith(cover_rule):
                        blobs[name] = None
                    elif cover_word in PurePosixPath(leaf).stem.lower():
                        word_containers[_suffix(leaf)] += 1
                for name in blobs:
                    blobs[name] = bundle.read(name)
        except Exception as exc:
            unreadable[type(exc).__name__] += 1
            ledger.absent(_rel(archive), f"아카이브를 열지 못했다: {type(exc).__name__}")
            continue

        forks_total += forks
        members_total += len(names)
        hits_per_archive[len(blobs)] += 1
        if blobs:
            evidence["소비자 규칙 그대로 걸림"] += 1
        elif any(cover_word in PurePosixPath(n).stem.lower() for n in names):
            evidence[f"표지 낱말은 있으나 그릇이 {cover_container} 가 아님"] += 1
        else:
            evidence["표지 낱말이 없음"] += 1
            selfnamed = [n for n in names if archive.stem.lower() in PurePosixPath(n).name.lower()]
            if selfnamed:
                for name in selfnamed:
                    leaf = PurePosixPath(name).name
                    pack_named_members += 1
                    # 이름 전체 패턴은 종류 수만 남기고, 구분자로 나눈 조각의 패턴은 출현 분포를 남긴다.
                    names_without_cover_word.add(_pack_piece_shape(leaf, archive.stem))
                    for piece in _NAME_PIECES.split(PurePosixPath(leaf).stem):
                        if piece:
                            pieces_without_cover_word[
                                _pack_piece_shape(piece, archive.stem)] += 1
            else:
                archives_with_no_selfnamed_member += 1

        for name, blob in blobs.items():
            try:
                document = _Document(io.BytesIO(blob))
            except Exception as exc:
                not_opened[type(exc).__name__] += 1
                continue
            opened += 1
            if cover_module is None:
                continue
            meeting = cover_module.extract_tsg_meeting(document)
            meeting_hits["값 있음" if meeting else "빈 값"] += 1
            if meeting:
                meeting_shapes[_shape(meeting)] += 1
            tables_per_cover[len(document.tables)] += 1
            if not document.tables:
                continue
            first = document.tables[0]
            header_widths[len(first.rows[0].cells) if first.rows else 0] += 1
            entries = cover_module.parse_cr_table(first)
            entries_per_cover[len(entries)] += 1
            if len(first.rows) >= 2 and not entries:
                rows_without_entry += 1
        ledger.scan(_rel(archive))

    _name_empty_surface(ledger, surface, "팩 아카이브")
    return {
        "measured": True,
        "consumer": {"wg": consumer, "cover_suffix": cover_rule,
                     "cover_word": cover_word, "cover_container": cover_container,
                     "cover_module": why.get("cover"),
                     "rule_origin": rules["cover_suffix"]["origin"]},
        "archives": len(archives),
        "archives_unreadable": _ranked(unreadable),
        "members": members_total,
        "resource_forks": forks_total,
        "member_suffixes": _ranked(member_suffixes),
        "archives_by_cover_evidence": _ranked(evidence),
        "cover_rule_hits_per_archive": _ranked(hits_per_archive),
        "cover_word_containers_off_rule": _ranked(word_containers),
        "pack_named_members_without_cover_word": pack_named_members,
        "name_shapes_without_cover_word_distinct": len(names_without_cover_word),
        "name_piece_shapes_without_cover_word": _ranked(pieces_without_cover_word),
        "archives_without_pack_named_member": archives_with_no_selfnamed_member,
        "covers_opened": opened,
        "covers_not_opened": _ranked(not_opened),
        "meeting_rule_result": _ranked(meeting_hits),
        "meeting_value_shapes": _ranked(meeting_shapes),
        "tables_per_cover": _ranked(tables_per_cover),
        "first_table_width": _ranked(header_widths),
        "entries_kept_by_consumer": _ranked(entries_per_cover),
        "covers_with_rows_but_no_entry": rows_without_entry,
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_cr_document_keys(wg: str, consumer: str) -> dict:
    """CR 사용 코드의 문서 선택 순서와 본문 키 추출기를 적용한다.

    허용 확장자와 표지 접미를 사용 코드와 같은 순서로 대조한다.
    변환 대상 `.doc`는 Phase-0 변환본을 사용하는 입력으로 구분한다."""
    from docx import Document as _Document

    surface = _corpus(wg, "change-requests", "source")
    ledger = axis.ScanLedger(name=f"{wg}/CR/document-keys")
    if not surface.is_dir():
        return _unmeasured(ledger, surface)

    rules = _cr_reading_rules(consumer)
    prefix = _rule_value(rules, "release_prefix")
    tsg_name = _rule_value(rules, "tsg_dir_name")
    cover_rule = _rule_value(rules, "cover_suffix")
    doc_container = _rule_value(rules, "document_suffix")
    missing = [name for name, value in (("release 접두", prefix), ("팩 칸 이름", tsg_name),
                                        ("표지 접미", cover_rule), ("문서 그릇", doc_container))
               if value is None]
    if missing:
        return _rules_unread(ledger, surface, consumer, rules, missing)

    modules, why = _cr_consumer(consumer)
    docs_module = modules.get("docs")
    if docs_module is None:
        ledger.absent(_rel(surface), why.get("docs", "소비자 CR 문서 파서를 싣지 못했다"))
        return {"measured": False, "reason": why.get("docs", ""),
                "consumer": {"wg": consumer, "rules": rules},
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    cover_word = PurePosixPath(cover_rule).stem.lower()
    labels = rules["cr_form_field_labels"]

    archives = _cr_archives(wg, prefix, tsg_name)
    members_total = 0
    excluded_container = Counter()
    excluded_container_cover_like = 0
    excluded_cover = 0
    read_after_conversion = 0
    considered = 0
    filename_keys = _closed_fork(*(f"{key} {verdict}"
                                   for key in ("TDoc", "spec", "release")
                                   for verdict in ("걸림", "안 걸림")))
    pieces_without_tdoc = Counter()
    names_without_tdoc: set[str] = set()
    unreadable = Counter()
    opened = 0
    not_opened = Counter()
    form_hits = _closed_fork("CR Form 있음", "CR Form 없음")
    field_fill = _closed_fork(*labels)
    form_release = _closed_fork("값 있음", "빈 값")
    other_specs = _closed_fork("core", "test", "om")
    document_tdoc = _closed_fork("문서에서 걸림", "문서에서 안 걸림")

    for archive in archives:
        ledger.expect(_rel(archive))
        try:
            with zipfile.ZipFile(archive) as bundle:
                names, _forks = _members(bundle)
                keep: dict[str, bytes] = {}
                for name in names:
                    leaf = PurePosixPath(name).name
                    members_total += 1
                    # 사용 코드의 거르는 순서를 그대로 따른다.
                    if _suffix(leaf) == doc_container["after_conversion"]:
                        if cover_word in PurePosixPath(leaf).stem.lower():
                            excluded_container_cover_like += 1
                        else:
                            read_after_conversion += 1
                        continue
                    if _suffix(leaf) != doc_container["open"]:
                        excluded_container[_suffix(leaf)] += 1
                        if cover_word in PurePosixPath(leaf).stem.lower():
                            excluded_container_cover_like += 1
                        continue
                    if leaf.lower().endswith(cover_rule):
                        excluded_cover += 1
                        continue
                    keep[name] = b""
                for name in keep:
                    keep[name] = bundle.read(name)
        except Exception as exc:
            unreadable[type(exc).__name__] += 1
            ledger.absent(_rel(archive), f"아카이브를 열지 못했다: {type(exc).__name__}")
            continue

        for name, blob in keep.items():
            leaf = PurePosixPath(name).name
            considered += 1
            tdoc = docs_module.extract_tdoc_from_filename(leaf)
            filename_keys[f"TDoc {'걸림' if tdoc else '안 걸림'}"] += 1
            filename_keys[
                f"spec {'걸림' if docs_module.cr_form.filename_spec(leaf) else '안 걸림'}"] += 1
            filename_keys[
                f"release {'걸림' if docs_module.extract_release_from_filename(leaf) else '안 걸림'}"] += 1
            if not tdoc:
                # 이름 전체 패턴은 종류 수만 남기고, 구분자로 나눈 조각의 패턴은 출현 분포를 남긴다.
                names_without_tdoc.add(_token_shape(leaf))
                for piece in _NAME_PIECES.split(PurePosixPath(leaf).stem):
                    if piece:
                        pieces_without_tdoc[_token_shape(piece)] += 1
            try:
                document = _Document(io.BytesIO(blob))
            except Exception as exc:
                not_opened[type(exc).__name__] += 1
                continue
            opened += 1
            form = docs_module.find_cr_form_table(document)
            form_hits["CR Form 있음" if form is not None else "CR Form 없음"] += 1
            if form is not None:
                for label in labels:
                    if docs_module.get_field_value(form, label):
                        field_fill[label] += 1
                form_release["값 있음" if docs_module.extract_release_from_cr_form(form)
                             else "빈 값"] += 1
                core, test, om = docs_module.extract_other_specs(form)
                for kind, got in (("core", core), ("test", test), ("om", om)):
                    if got:
                        other_specs[kind] += 1
            in_document = docs_module.extract_tdoc_from_document(document, form is not None, leaf)
            document_tdoc["문서에서 걸림" if in_document else "문서에서 안 걸림"] += 1
        ledger.scan(_rel(archive))

    _name_empty_surface(ledger, surface, "팩 아카이브")
    return {
        "measured": True,
        "consumer": {"wg": consumer, "document_container": doc_container,
                     "cover_suffix": cover_rule,
                     "tdoc_pattern": docs_module._TDOC_RE.pattern,
                     "release_pattern": docs_module._REL_TOKEN_RE.pattern,
                     "cr_form_field_labels": labels,
                     "docs_module": why.get("docs")},
        "archives": len(archives),
        "archives_unreadable": _ranked(unreadable),
        "members": members_total,
        "excluded_by_container_rule": _ranked(excluded_container),
        "excluded_by_container_rule_bearing_cover_word": excluded_container_cover_like,
        "excluded_by_cover_rule": excluded_cover,
        "documents_read_after_conversion": read_after_conversion,
        "documents_under_consumer_rules": considered,
        "filename_key_results": _ranked(filename_keys),
        "name_shapes_without_tdoc_distinct": len(names_without_tdoc),
        "name_piece_shapes_without_tdoc": _ranked(pieces_without_tdoc),
        "documents_opened": opened,
        "documents_not_opened": _ranked(not_opened),
        "cr_form_presence": _ranked(form_hits),
        "cr_form_field_fill": _ranked(field_fill),
        "release_from_cr_form": _ranked(form_release),
        "other_specs_hits": _ranked(other_specs),
        "tdoc_from_document": _ranked(document_tdoc),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


#: TR 처리 파이프라인에서 **원본 코퍼스에 직접 손을 대는** 모듈. 하나뿐이다 — 뒤의 둘
#: (`02_generate_tr_jsonld.py`·`03_validate_jsonld.py`)은 이 모듈의 산출 JSON 만 읽으므로
#: 원본을 여는 규칙이 없다.
_TR_CONSUMER_MODULE = "01_parse_tr_docs.py"

#: 원본 문서가 spec 칸 **바로 아래** 놓인 자리의 release 표지. 빈 문자열로 두면 release 칸을
#: 거친 자리와 거치지 않은 자리가 한 칸으로 접혀, 어느 쪽이 얼마인지가 사라진다.
_NO_RELEASE_CELL = "(release 칸 없음)"


def _tr_parser_path(consumer: str) -> Path:
    return (axis.tree_path("scripts", wg=consumer, phase=5)
            / "tr-parser" / _TR_CONSUMER_MODULE)


@functools.lru_cache(maxsize=None)
def _tr_consumer(consumer: str) -> tuple[object | None, str]:
    """로깅 초기화를 대체하는 _load_muted로 TR 파서를 로드하고 모듈과 경로를 반환한다.

    파일이 없거나 로드에 실패하면 None과 사유를 반환한다."""
    path = _tr_parser_path(consumer)
    if not path.is_file():
        return None, f"{_rel(path)} 없음"
    try:
        return _load_muted(path, f"_tr_parse_{consumer}"), _rel(path)
    except Exception as exc:  # 싣지 못한 것을 부재로 흡수하지 않는다
        return None, f"{_rel(path)} 를 싣지 못했다: {type(exc).__name__}"


@functools.lru_cache(maxsize=None)
def _tr_source(consumer: str) -> str | None:
    path = _tr_parser_path(consumer)
    return path.read_text(encoding="utf-8") if path.is_file() else None


def _ast_floordiv_denominator_keys(source: str) -> set[str]:
    """정수 나눗셈의 분모가 사전 참조일 때 해당 키를 추출한다.

    사용 코드의 백분율 계산에서 입력 수가 0인 경우를 검토하는 데 사용한다."""
    import ast

    out: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.FloorDiv)):
            continue
        right = node.right
        if (isinstance(right, ast.Subscript) and isinstance(right.value, ast.Name)
                and isinstance(right.slice, ast.Constant)
                and isinstance(right.slice.value, str)):
            out.add(right.slice.value)
    return out


def _ast_returned_strings(source: str, func: str) -> set[str]:
    """이름이 func인 함수의 return 문에서 직접 반환하는 문자열 상수를 추출한다."""
    import ast

    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == func:
            return {n.value.value for n in ast.walk(node)
                    if isinstance(n, ast.Return) and isinstance(n.value, ast.Constant)
                    and isinstance(n.value.value, str)}
    return set()


def _ast_toplevel_shape(source: str) -> dict:
    """소스를 실행하지 않고 최상위 문 종류별 수, 단순 대입 변수명과 독립 호출식을 반환한다.

    함수 내부 호출이나 실행 경로까지 분석하는 부수효과 판정은 수행하지 않는다."""
    import ast

    body = ast.parse(source).body
    return {
        "statement_kinds": _ranked(Counter(type(node).__name__ for node in body)),
        "assigned_names": sorted(target.id for node in body if isinstance(node, ast.Assign)
                                 for target in node.targets if isinstance(target, ast.Name)),
        "bare_calls": sorted({ast.unparse(node.value.func) for node in body
                              if isinstance(node, ast.Expr)
                              and isinstance(node.value, ast.Call)}),
    }


@functools.lru_cache(maxsize=None)
def _tr_reading_rules(consumer: str) -> dict:
    """TR 사용 코드의 함수 내부 리터럴 규칙을 소스에서 추출한다.

    직접 호출할 수 있는 모듈 함수는 사용하고, 폴더 접두, 문서 glob, 분모 키만 추출한다."""
    source = _tr_source(consumer)
    if source is None:
        return {"available": False, "reason": f"{_rel(_tr_parser_path(consumer))} 없음"}
    return {
        "available": True,
        "folder_prefix": _mined_one(
            {"parser": _ast_call_str_args(source, "startswith")}, "TR 폴더 접두"),
        "document_glob": _mined_one(
            {"parser": _ast_call_str_args(source, "glob")}, "문서 그릇 glob"),
        "statistics_denominator": _mined_one(
            {"parser": _ast_floordiv_denominator_keys(source)}, "백분율 분모 칸"),
        "status_vocabulary": sorted(_ast_returned_strings(source, "infer_tr_status")),
        "import_side_effect": _ast_toplevel_shape(source),
    }


def _tr_cells(wg: str) -> list[Path]:
    base = _corpus(wg, "TR", "source")
    return sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else []


class _CellDocuments(NamedTuple):
    """임시 디렉토리에 구성한 TR 파일 목록의 출처와 원본 구성 집계."""

    provenance: dict[str, str]      # 세운 이름 → 그 이름이 온 release 칸
    archives: int
    unreadable: Counter
    members: int
    resource_forks: int
    nested_archives: int
    loose_files: int
    collisions: int
    member_suffixes: Counter
    suffix_spellings: Counter


def _tr_cell_documents(cell: Path, into: Path, *, with_bytes: bool) -> _CellDocuments:
    """원본 아카이브의 문서 이름을 사용 코드 선택 규칙에 적용할 목록으로 구성한다.

    사용 코드가 추출된 `.docx`를 찾는 경로와 원본 ZIP 상태를 구분한다."""
    provenance: dict[str, str] = {}
    unreadable: Counter = Counter()
    member_suffixes: Counter = Counter()
    suffix_spellings: Counter = Counter()
    archives = members = forks = nested = loose = collisions = 0

    def place(leaf: str, release: str, payload: bytes | None) -> None:
        nonlocal collisions
        member_suffixes[_suffix(leaf)] += 1
        spelling = _suffix_spelling(leaf)
        if spelling:
            suffix_spellings[spelling] += 1
        if leaf in provenance:
            # 두 파일 형식이 같은 잎 이름을 낸 자리. 덮어쓰면 추출이 조용히 한 벌을 잃는다.
            collisions += 1
            return
        provenance[leaf] = release
        (into / leaf).write_bytes(payload if with_bytes and payload is not None else b"")

    for entry in sorted(cell.rglob("*")):
        if not entry.is_file():
            continue
        parent = entry.parent
        release = _NO_RELEASE_CELL if parent == cell else parent.name
        if entry.suffix.lower() == _ARCHIVE:
            archives += 1
            try:
                with zipfile.ZipFile(entry) as bundle:
                    names, forked = _members(bundle)
                    forks += forked
                    for name in names:
                        leaf = PurePosixPath(name).name
                        members += 1
                        if _suffix(leaf) == _ARCHIVE:
                            nested += 1
                            continue
                        place(leaf, release, bundle.read(name) if with_bytes else None)
            except Exception as exc:
                unreadable[type(exc).__name__] += 1
            continue
        loose += 1
        place(entry.name, release, entry.read_bytes() if with_bytes else None)

    return _CellDocuments(provenance, archives, unreadable, members, forks, nested,
                          loose, collisions, member_suffixes, suffix_spellings)


def _tr_consumer_discovery(consumer: str, surface: Path, prefix: str, pattern: str) -> dict:
    """사용 코드의 폴더 접두와 glob을 적용하고 select_main_docx의 선택 결과를 집계한다.

    문서 선택 함수에는 해당 폴더를 인자로 전달하며 모듈 전역 경로는 변경하지 않는다."""
    if not surface.is_dir():
        return {"measured": False,
                "reason": f"{_rel(surface)} 없음 — 소비자의 발견 표면이 이 파티션에 없다"}
    module, why = _tr_consumer(consumer)
    if module is None:
        return {"measured": False, "reason": why}

    folders = sorted(p for p in surface.iterdir() if p.is_dir())
    matched = [p for p in folders if p.name.startswith(prefix)]
    candidates = Counter()
    chosen_hits = _closed_fork("본문 고름", "고를 것이 없음")
    for folder in matched:
        found = len(list(folder.glob(pattern)))
        candidates[found] += 1
        chosen_hits["본문 고름" if module.select_main_docx(folder) is not None
                    else "고를 것이 없음"] += 1
    return {
        "measured": True,
        "surface": _rel(surface),
        "folders": len(folders),
        "folders_under_consumer_prefix": len(matched),
        "folders_off_consumer_prefix": _ranked(
            Counter(_token_shape(p.name) for p in folders if p not in matched)),
        "document_candidates_per_folder": _ranked(candidates),
        "main_document_selection": _ranked(chosen_hits),
    }


def scan_tr_release_slots(wg: str, consumer: str) -> dict:
    """TR 사용 코드가 선택하는 릴리스와 원본 아카이브 구성을 대조한다.

    추출된 입력 트리와 spec·release별 원본 트리의 구조 차이를 기록한다."""
    surface = _corpus(wg, "TR", "source")
    ledger = axis.ScanLedger(name=f"{wg}/TR/release-slots")
    if not surface.is_dir():
        return _unmeasured(ledger, surface)

    rules = _tr_reading_rules(consumer)
    prefix = _rule_value(rules, "folder_prefix")
    pattern = _rule_value(rules, "document_glob")
    missing = [name for name, value in (("TR 폴더 접두", prefix), ("문서 그릇 glob", pattern))
               if value is None]
    if missing:
        return _rules_unread(ledger, surface, consumer, rules, missing)

    cell_shapes = Counter()
    off_prefix_shapes = Counter()
    matched_cells = 0
    release_words = Counter()
    release_cells_per_spec = Counter()
    archives_by_release = Counter()
    archives_directly_under_spec = 0
    loose_by_place = Counter()
    archives_total = 0

    for cell in sorted(p for p in surface.iterdir() if p.is_dir()):
        ledger.expect(cell.name)
        cell_shapes[_token_shape(cell.name)] += 1
        if cell.name.startswith(prefix):
            matched_cells += 1
        else:
            off_prefix_shapes[_token_shape(cell.name)] += 1

        releases = sorted(p for p in cell.iterdir() if p.is_dir())
        release_cells_per_spec[len(releases)] += 1
        for release in releases:
            release_words[release.name] += 1
        here = 0
        for entry in sorted(cell.rglob("*")):
            if not entry.is_file():
                continue
            place = ("spec 칸 바로 아래" if entry.parent == cell else "release 칸 아래")
            if entry.suffix.lower() == _ARCHIVE:
                here += 1
                archives_total += 1
                archives_by_release[
                    _NO_RELEASE_CELL if entry.parent == cell else entry.parent.name] += 1
                if entry.parent == cell:
                    archives_directly_under_spec += 1
            else:
                loose_by_place[f"{place} · {_suffix(entry.name)}"] += 1
        if here or any(p.is_file() for p in cell.rglob("*")):
            ledger.scan(cell.name)
        else:
            ledger.absent(cell.name, "spec 칸 아래에 파일이 하나도 없다")

    _name_empty_surface(ledger, surface, "spec 디렉토리")
    return {
        "measured": True,
        "consumer": {"wg": consumer, "rules": rules,
                     "parser": _tr_consumer(consumer)[1]},
        "source_surface": _rel(surface),
        "spec_cells": sum(cell_shapes.values()),
        "spec_cell_name_shapes": _ranked(cell_shapes),
        "spec_cells_under_consumer_prefix": matched_cells,
        "spec_cells_off_consumer_prefix": _ranked(off_prefix_shapes),
        "release_cells_per_spec_cell": _ranked(release_cells_per_spec),
        "release_words": _ranked(release_words),
        "archives": archives_total,
        "archives_by_release": _ranked(archives_by_release),
        "archives_directly_under_spec_cell": archives_directly_under_spec,
        "non_archive_files_by_place": _ranked(loose_by_place),
        "consumer_discovery": _tr_consumer_discovery(
            consumer, axis.tree_path("ontology_input", wg=wg, doc_type="TR"),
            prefix, pattern),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_tr_main_document(wg: str, consumer: str) -> dict:
    """원본 아카이브의 문서 이름에 사용 코드의 본문 선택 함수를 적용한다.

    이 단계는 파일 바이트를 열지 않는다. 선택 규칙을 재구현하는 대신 반환된 이름과
    후보 목록의 관계를 기록한다. 본문 파싱은 다음 단계에서 수행한다."""
    import tempfile

    surface = _corpus(wg, "TR", "source")
    ledger = axis.ScanLedger(name=f"{wg}/TR/main-document")
    if not surface.is_dir():
        return _unmeasured(ledger, surface)

    rules = _tr_reading_rules(consumer)
    pattern = _rule_value(rules, "document_glob")
    if pattern is None:
        return _rules_unread(ledger, surface, consumer, rules, ["문서 그릇 glob"])
    module, why = _tr_consumer(consumer)
    if module is None:
        ledger.absent(_rel(surface), why)
        return {"measured": False, "reason": why,
                "consumer": {"wg": consumer, "rules": rules},
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    archives = members = forks = nested = loose = collisions = 0
    unreadable: Counter = Counter()
    member_suffixes: Counter = Counter()
    suffix_spellings: Counter = Counter()
    candidates_per_cell: Counter = Counter()
    selection = _closed_fork("본문 고름", "고를 것이 없음")
    contradictions = 0
    arbitrated = 0
    arbitrated_traits = _closed_fork("이름 순 마지막", "가장 짧은 이름",
                                     "둘 다 아님")
    chosen_spellings: Counter = Counter()

    for cell in _tr_cells(wg):
        ledger.expect(cell.name)
        with tempfile.TemporaryDirectory(prefix="prescan-tr-") as work:
            folder = Path(work) / cell.name
            folder.mkdir()
            built = _tr_cell_documents(cell, folder, with_bytes=False)
            archives += built.archives
            members += built.members
            forks += built.resource_forks
            nested += built.nested_archives
            loose += built.loose_files
            collisions += built.collisions
            unreadable.update(built.unreadable)
            member_suffixes.update(built.member_suffixes)
            suffix_spellings.update(built.suffix_spellings)

            found = sorted(folder.glob(pattern))
            candidates_per_cell[len(found)] += 1
            chosen = module.select_main_docx(folder)
            if chosen is None:
                selection["고를 것이 없음"] += 1
                if found:
                    contradictions += 1
                ledger.absent(cell.name, "대상 파서의 문서 선택 규칙에 맞는 파일이 이 디렉토리에 없다")
                continue
            selection["본문 고름"] += 1
            spelling = _suffix_spelling(chosen.name)
            chosen_spellings[spelling or _suffix(chosen.name)] += 1
            if len(found) > 1:
                arbitrated += 1
                names = [p.name for p in found]
                last = chosen.name == max(names)
                shortest = len(chosen.name) == min(len(n) for n in names)
                if last and not shortest:
                    arbitrated_traits["이름 순 마지막"] += 1
                elif shortest and not last:
                    arbitrated_traits["가장 짧은 이름"] += 1
                elif last and shortest:
                    arbitrated_traits["이름 순 마지막"] += 1
                    arbitrated_traits["가장 짧은 이름"] += 1
                else:
                    arbitrated_traits["둘 다 아님"] += 1
        ledger.scan(cell.name)

    _name_empty_surface(ledger, surface, "spec 디렉토리")
    return {
        "measured": True,
        "consumer": {"wg": consumer, "document_glob": pattern,
                     "glob_origin": rules["document_glob"]["origin"], "parser": why},
        "source_surface": _rel(surface),
        "archives": archives,
        "archives_unreadable": _ranked(unreadable),
        "members": members,
        "resource_forks": forks,
        "nested_archives_not_opened": nested,
        "non_archive_files": loose,
        "leaf_name_collisions": collisions,
        "member_suffixes": _ranked(member_suffixes),
        "member_suffix_spellings_off_fold": _ranked(suffix_spellings),
        "document_candidates_per_cell": _ranked(candidates_per_cell),
        "main_document_selection": _ranked(selection),
        "cells_with_candidates_but_no_selection": contradictions,
        "cells_where_selection_arbitrated": arbitrated,
        "arbitrated_selection_traits": _ranked(arbitrated_traits),
        "chosen_document_containers": _ranked(chosen_spellings),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_tr_document_keys(wg: str, consumer: str) -> dict:
    """사용 코드의 `parse_single_tr`로 선택 문서의 키와 메타데이터를 추출한다.

    파일명, 표지, 본문에서 값을 보완하는 사용 코드 내부 순서를 그대로 사용한다."""
    import contextlib
    import tempfile

    surface = _corpus(wg, "TR", "source")
    ledger = axis.ScanLedger(name=f"{wg}/TR/document-keys")
    if not surface.is_dir():
        return _unmeasured(ledger, surface)

    rules = _tr_reading_rules(consumer)
    prefix = _rule_value(rules, "folder_prefix")
    pattern = _rule_value(rules, "document_glob")
    denominator_key = _rule_value(rules, "statistics_denominator")
    missing = [name for name, value in (("TR 폴더 접두", prefix),
                                        ("문서 그릇 glob", pattern),
                                        ("백분율 분모 칸", denominator_key)) if value is None]
    if missing:
        return _rules_unread(ledger, surface, consumer, rules, missing)
    module, why = _tr_consumer(consumer)
    if module is None:
        ledger.absent(_rel(surface), why)
        return {"measured": False, "reason": why,
                "consumer": {"wg": consumer, "rules": rules},
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    cells = _tr_cells(wg)
    # 사용 코드는 발견한 폴더 이름 전부를 TR 번호 집합으로 삼아 참조를 거른다. 그 집합을 좁게
    # 주면 E12 가 잴 수 없게 되므로 같은 방식으로 세운다 — 규칙이 아니라 **범위**다.
    all_names = {cell.name for cell in cells}

    records: list[dict] = []
    records_under_prefix = 0
    no_candidate = 0
    not_opened = 0
    tr_number_from_filename = _closed_fork("파일명에서 걸림", "폴더명으로 되돌아감")
    unnamed_shapes: set[str] = set()
    unnamed_pieces: Counter = Counter()
    version_source = _closed_fork("파일명에서 걸림", "표지로 보강", "끝내 unknown")
    version_shapes: Counter = Counter()
    status_fork = _closed_fork(*rules["status_vocabulary"])
    section_counts: Counter = Counter()
    scope_present = _closed_fork("있음", "없음")
    conclusions_present = _closed_fork("있음", "없음")
    scope_len_max = conclusions_len_max = 0
    scope_at_max = conclusions_at_max = 0
    title_present = _closed_fork("있음", "없음")
    title_len_max = 0
    release_present = _closed_fork("있음", "없음")
    release_shapes: Counter = Counter()
    release_divergence: Counter = Counter()
    release_unknown_in_source = 0
    rp_fork = _closed_fork("studyItem 걸림", "workItem 걸림")
    reference_counts: Counter = Counter()

    for cell in cells:
        ledger.expect(cell.name)
        with tempfile.TemporaryDirectory(prefix="prescan-tr-") as work:
            folder = Path(work) / cell.name
            folder.mkdir()
            built = _tr_cell_documents(cell, folder, with_bytes=True)
            chosen = module.select_main_docx(folder)
            if chosen is None:
                no_candidate += 1
                ledger.absent(cell.name, "대상 파서의 문서 선택 규칙에 맞는 파일이 이 디렉토리에 없다")
                continue
            # 대상 파서가 출력하는 진행 메시지를 캡처해 --stdout의 JSON과 섞이지 않게 한다.
            with contextlib.redirect_stdout(io.StringIO()):
                record = module.parse_single_tr(folder, all_names)
            if record is None:
                # `parse_single_tr` 이 None 을 돌려주는 자리는 둘뿐이고, 고른 것이 있으므로
                # 남는 것은 문서를 열지 못한 자리 하나다.
                not_opened += 1
                ledger.absent(cell.name, "고른 본문을 열지 못했다")
                continue
            records.append(record)
            if cell.name.startswith(prefix):
                records_under_prefix += 1

            from_filename = module.extract_tr_number_from_filename(chosen.name)
            if from_filename:
                tr_number_from_filename["파일명에서 걸림"] += 1
            else:
                tr_number_from_filename["폴더명으로 되돌아감"] += 1
                unnamed_shapes.add(_token_shape(chosen.name))
                for piece in _NAME_PIECES.split(PurePosixPath(chosen.name).stem):
                    if piece:
                        unnamed_pieces[_token_shape(piece)] += 1

            named_version = module.extract_tr_version_from_filename(chosen.name)
            version = record["trVersion"]
            version_shapes[_shape(version)] += 1
            if version == "unknown":
                version_source["끝내 unknown"] += 1
            elif version == named_version:
                version_source["파일명에서 걸림"] += 1
            else:
                version_source["표지로 보강"] += 1

            status_fork[record["trStatus"]] += 1
            section_counts[record["sectionCount"]] += 1

            scope_present["있음" if record["scope"] else "없음"] += 1
            conclusions_present["있음" if record["conclusions"] else "없음"] += 1
            # scope와 conclusions의 최대 길이 및 해당 길이의 레코드 수를 집계한다.
            # 값 잘림 여부는 이 집계와 사용 코드의 길이 제한을 별도로 대조한다.
            length = len(record["scope"])
            if length > scope_len_max:
                scope_len_max, scope_at_max = length, 1
            elif length == scope_len_max and length:
                scope_at_max += 1
            length = len(record["conclusions"])
            if length > conclusions_len_max:
                conclusions_len_max, conclusions_at_max = length, 1
            elif length == conclusions_len_max and length:
                conclusions_at_max += 1

            title_present["있음" if record["trTitle"] else "없음"] += 1
            title_len_max = max(title_len_max, len(record["trTitle"]))

            release = record["targetRelease"]
            release_present["있음" if release else "없음"] += 1
            if release:
                release_shapes[_shape(release)] += 1
            source_release = built.provenance.get(chosen.name, _NO_RELEASE_CELL)
            if source_release == _NO_RELEASE_CELL:
                release_unknown_in_source += 1
            elif release and release != source_release:
                release_divergence[f"{source_release}→{release}"] += 1

            if record.get("studyItemRpNumber"):
                rp_fork["studyItem 걸림"] += 1
            if record.get("workItemRpNumber"):
                rp_fork["workItem 걸림"] += 1
            reference_counts[len(record["referencesTR"])] += 1
        ledger.scan(cell.name)

    statistics = module.generate_statistics(records)
    statistics = {**statistics, "byStatus": dict(sorted(statistics["byStatus"].items()))}

    _name_empty_surface(ledger, surface, "spec 디렉토리")
    return {
        "measured": True,
        "consumer": {"wg": consumer, "parser": why,
                     "folder_prefix": prefix, "document_glob": pattern,
                     "status_vocabulary": rules["status_vocabulary"],
                     "import_side_effect": rules["import_side_effect"]},
        "source_surface": _rel(surface),
        "spec_cells": len(cells),
        "records": len(records),
        "cells_without_document": no_candidate,
        "cells_whose_document_would_not_open": not_opened,
        "tr_number_origin": _ranked(tr_number_from_filename),
        "name_shapes_without_tr_number_distinct": len(unnamed_shapes),
        "name_piece_shapes_without_tr_number": _ranked(unnamed_pieces),
        "version_origin": _ranked(version_source),
        "version_value_shapes": _ranked(version_shapes),
        "status_fork": _ranked(status_fork),
        "section_counts": _ranked(section_counts),
        "scope_presence": _ranked(scope_present),
        "scope_length_max": scope_len_max,
        "scope_records_at_length_max": scope_at_max,
        "conclusions_presence": _ranked(conclusions_present),
        "conclusions_length_max": conclusions_len_max,
        "conclusions_records_at_length_max": conclusions_at_max,
        "title_presence": _ranked(title_present),
        "title_length_max": title_len_max,
        "target_release_presence": _ranked(release_present),
        "target_release_value_shapes": _ranked(release_shapes),
        "target_release_divergence_from_source_cell": _ranked(release_divergence),
        "documents_with_no_release_cell_in_source": release_unknown_in_source,
        "rp_number_hits": _ranked(rp_fork),
        "tr_reference_counts": _ranked(reference_counts),
        "consumer_statistics_all_cells": statistics,
        "consumer_denominator_guard": {
            "denominator_key": denominator_key,
            "value_all_cells": statistics[denominator_key],
            "cells_under_consumer_prefix": sum(
                1 for cell in cells if cell.name.startswith(prefix)),
            "records_under_consumer_prefix": records_under_prefix,
            "division_raises_under_consumer_prefix": records_under_prefix == 0,
            "evidence": ("선택 범위의 파싱 결과가 0건이면 백분율 식의 분모는 0입니다. "
                         "현재 RAN1 parse_all_trs는 입력 없음 또는 파싱 실패를 ValueError로 먼저 거절합니다."),
        },
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


# Phase-6 스캔은 압축 해제된 derived 트리의 회의·묶음·문서 파일을 검사한다.
# 회의 탐색, 문서 선택과 회의 ID 변환은 실제 처리 함수를 호출한다.
# 문서 본문 파싱, 본문 유형 판정과 청크 경계 측정은 수행하지 않으며,
# 이 범위는 not_measured_here에 기록한다.

#: 실제 처리에 쓰는 Phase-6 디렉터리와 두 모듈. 발견 규칙은 실행 제어 모듈에,
#: 본문 읽기는 파서에 있다.
_TDOC_CONSUMER_DIR = "tdoc-parser"
_TDOC_CONSUMER_DRIVER = "03_parse_full_scope.py"
_TDOC_CONSUMER_PARSER = "parse_tdoc_lib.py"

#: 실행 제어 모듈의 회의 경로 변수명. 이 변수와 결합하는 문자열에서 문서 디렉토리명을 읽는다.
_TDOC_MEETING_VAR = "meeting_folder"

# 관계 파일이 없는 패키지에서 확인할 관례 본문 이름.
_OOXML_BODY = "word/document.xml"

#: OLE2(구형 .doc) 복합문서의 선두 8바이트로 DOCX 확장자를 가진 구형 문서를 식별한다.
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

#: 이 스캔의 미측정 항목을 결과에 함께 기록한다.
_TDOC_NOT_MEASURED = (
    "본문 유형(LS·보고·논의·CR Form)은 이 스캔에서 판정하지 않으며, Phase-6 step0에서 문단을 읽어 판정한다",
    "청크 경계와 개수는 이 스캔에서 측정하지 않는다",
)


def _tdoc_consumer_dir(consumer: str) -> Path:
    return axis.tree_path("scripts", wg=consumer, phase=6) / _TDOC_CONSUMER_DIR


@functools.lru_cache(maxsize=None)
def _tdoc_sources(consumer: str) -> dict:
    """Phase-6 처리 모듈 두 개의 소스 코드를 반환한다. 모듈이 없으면 해당 키를 생략한다."""
    out: dict[str, str] = {}
    for key, leaf in (("driver", _TDOC_CONSUMER_DRIVER), ("parser", _TDOC_CONSUMER_PARSER)):
        path = _tdoc_consumer_dir(consumer) / leaf
        if path.is_file():
            out[key] = path.read_text(encoding="utf-8")
    return out


@functools.lru_cache(maxsize=None)
def _tdoc_reading_rules(consumer: str) -> dict:
    """TDoc 사용 코드의 함수 내부 리터럴 규칙을 소스에서 추출한다.

    회의·문서 선택과 회의명 변환 함수는 직접 사용하고, 입력 디렉토리 이름,
    허용 확장자, 제외할 이름 접두는 소스에서 읽는다."""
    sources = _tdoc_sources(consumer)
    if "driver" not in sources:
        missing = _tdoc_consumer_dir(consumer) / _TDOC_CONSUMER_DRIVER
        return {"available": False, "reason": f"{_rel(missing)} 없음"}
    driver = sources["driver"]
    gate = sorted(_ast_suffix_gate(driver))
    dropped = sorted(_ast_call_str_args(driver, "startswith"))
    return {
        "available": True,
        "docs_child": _mined_one(
            {"driver": _ast_path_join_names(driver, _TDOC_MEETING_VAR)}, "회의 아래 문서 칸"),
        "document_suffixes": {
            "value": gate or None,
            "origin": ("driver 소스에서 읽음" if gate
                       else "문서 그릇 을 소비자 소스에서 찾지 못했다"),
        },
        "dropped_name_prefixes": {
            "value": dropped or None,
            "origin": ("driver 소스에서 읽음" if dropped
                       else "이름으로 버리는 접두 를 소비자 소스에서 찾지 못했다"),
        },
        "import_side_effect": {key: _ast_toplevel_shape(text)
                               for key, text in sources.items()},
    }


@functools.lru_cache(maxsize=None)
def _tdoc_consumer(consumer: str) -> tuple:
    """Phase-6 실행 제어 모듈을 _load_muted로 로드하고 모듈과 경로를 반환한다.

    회의 발견, 문서 선택과 회의 ID 변환 함수가 이 모듈에 있다.
    로드 실패 시 None과 사유를 반환한다. 로깅 외의 부수효과까지 차단하지는 않는다."""
    path = _tdoc_consumer_dir(consumer) / _TDOC_CONSUMER_DRIVER
    if not path.is_file():
        return None, f"{_rel(path)} 없음"
    try:
        return _load_muted(path, f"_tdoc_drive_{consumer}"), _rel(path)
    except Exception as exc:  # 싣지 못한 것을 부재로 흡수하지 않는다
        return None, f"{_rel(path)} 를 싣지 못했다: {type(exc).__name__}"


def _tdoc_meetings(wg: str) -> list[Path] | None:
    """Phase-6이 읽는 `derived` 디렉토리의 회의를 반환한다.

    압축 해제 전 `source`를 읽는 `_meetings()`와 대상 경로를 구분한다."""
    base = _corpus(wg, "meetings", "derived")
    return sorted(p for p in base.iterdir() if p.is_dir()) if base.is_dir() else None


def _tdoc_pack_key(name: str, wg: str) -> str | None:
    """묶음 디렉토리 이름에서 .zip 접미와 앞뒤 공백을 제거한 뒤 TDoc 문법에 대조한다.

    대조에 성공하면 정리한 이름을 반환하고, 실패하면 None을 반환한다."""
    stem = name[:-len(_ARCHIVE)] if name.lower().endswith(_ARCHIVE) else name
    stem = stem.strip()
    return stem if axis.tdoc_pattern(wg).match(stem) else None


def _tdoc_rules_or_absent(consumer: str, ledger: axis.ScanLedger, surface: Path):
    """공통 입력 규칙 세 항목을 확인하고, 누락 시 미측정 결과와 사유를 반환한다."""
    rules = _tdoc_reading_rules(consumer)
    needed = (("회의 아래 문서 칸", _rule_value(rules, "docs_child")),
              ("문서 그릇", _rule_value(rules, "document_suffixes")),
              ("이름으로 버리는 접두", _rule_value(rules, "dropped_name_prefixes")))
    missing = [name for name, value in needed if value is None]
    if missing:
        return None, _rules_unread(ledger, surface, consumer, rules, missing)
    return rules, None


def _tdoc_docs_cells(meeting: Path, docs_child: str) -> tuple[list, str]:
    """문서 디렉토리 이름의 정확 일치와 대소문자만 다른 일치를 함께 반환한다.

    정확 일치가 있으면 상태는 "이름 그대로", 대소문자만 다르면 "대소문자만 다름"이다."""
    children = [c for c in sorted(meeting.iterdir()) if c.is_dir()]
    exact = [c for c in children if c.name == docs_child]
    folded = [c for c in children
              if c.name != docs_child and c.name.casefold() == docs_child.casefold()]
    if exact:
        return exact + folded, "이름 그대로"
    if folded:
        return folded, "대소문자만 다름"
    return [], "없음"


def scan_tdoc_pack_slots(wg: str, consumer: str) -> dict:
    """회의별 문서 디렉토리와 묶음의 파일 수, 깊이, 형식 및 사용 코드 선택 결과를 집계한다.

    회의 탐색과 문서 선택은 실제 처리 함수를 호출한다. 묶음과 파일의 원래 이름 대신
    개수, 분류 및 이름 구조 패턴을 반환한다. 회의 디렉토리 이름은 ScanLedger에 기록한다."""
    surface = _corpus(wg, "meetings", "derived")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/tdoc-pack-slots")
    meetings = _tdoc_meetings(wg)
    if meetings is None:
        return _unmeasured(ledger, surface)

    rules, refused = _tdoc_rules_or_absent(consumer, ledger, surface)
    if refused is not None:
        return refused
    docs_child = _rule_value(rules, "docs_child")
    gate = set(_rule_value(rules, "document_suffixes"))
    dropped_prefixes = tuple(_rule_value(rules, "dropped_name_prefixes"))

    module, module_origin = _tdoc_consumer(consumer)
    if module is None:
        ledger.absent(_rel(surface), module_origin)
        return {"measured": False, "reason": module_origin,
                "consumer": {"wg": consumer, "rules": rules},
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    # 대상 파서의 회의 발견 결과를 axis의 회의 접두 조건과 비교한다.
    # 파서가 알지 못하는 WG에 빈 접두를 쓰면 모든 폴더 이름이 일치하므로 차이를 집계한다.
    consumer_found = {p.name for p in module.get_all_meeting_folders(surface, wg)}
    axis_prefixes = axis.meeting_folder_prefixes(wg)
    on_axis = {m.name for m in meetings if m.name.startswith(axis_prefixes)}

    docs_cell = _closed_fork("이름 그대로", "대소문자만 다름", "없음")
    docs_spellings: Counter = Counter()
    packs = loose_files = empty_packs = 0
    pack_name_tail = _closed_fork("그릇 이름 자국 있음", "없음")
    pack_key = _closed_fork("번호 꼴", "번호 꼴 아님")
    non_key_shapes: Counter = Counter()
    key_collisions = 0
    claimed: set = set()
    files_per_pack: Counter = Counter()
    docs_per_pack: Counter = Counter()
    depth_per_pack: Counter = Counter()
    suffixes: Counter = Counter()
    suffix_spellings: Counter = Counter()
    dropped_by_name: Counter = Counter()
    chosen = not_chosen = 0
    below_top_level = 0       # 하위 디렉토리에 있어 비재귀 발견이 못 보는 파일 형식 문서
    packs_only_below = 0

    for meeting in meetings:
        ledger.expect(meeting.name)
        cells, how = _tdoc_docs_cells(meeting, docs_child)
        docs_cell[how] += 1
        for cell in cells:
            if cell.name != docs_child:
                docs_spellings[cell.name] += 1
        if not cells:
            continue

        for cell in cells:
            for entry in sorted(cell.iterdir()):
                if not entry.is_dir():
                    loose_files += 1
                    continue
                if meeting.name not in ledger.scanned:
                    ledger.scan(meeting.name)
                packs += 1
                tail = entry.name.lower().endswith(_ARCHIVE)
                pack_name_tail["그릇 이름 자국 있음" if tail else "없음"] += 1
                key = _tdoc_pack_key(entry.name, wg)
                if key is None:
                    pack_key["번호 꼴 아님"] += 1
                    non_key_shapes[_shape(entry.name)] += 1
                else:
                    pack_key["번호 꼴"] += 1
                    slot = (meeting.name, key)
                    if slot in claimed:
                        key_collisions += 1
                    claimed.add(slot)

                files = depth = here = reachable = 0
                # 확장자 조건을 통과한 수(here)와 이름 접두사 제외까지 적용한 수(body)를 구분한다.
                # 하위 디렉토리에만 문서가 있는지는 body가 양수이고 reachable이 0인 경우로 센다.
                body = 0
                for item in entry.rglob("*"):
                    if item.is_dir():
                        continue
                    files += 1
                    rel_depth = len(item.relative_to(entry).parts) - 1
                    depth = max(depth, rel_depth)
                    suffixes[_suffix(item.name)] += 1
                    spelling = _suffix_spelling(item.name)
                    if spelling:
                        suffix_spellings[spelling] += 1
                    if item.suffix.lower() not in gate:
                        continue
                    here += 1
                    if item.name.startswith(dropped_prefixes):
                        dropped_by_name[item.name[:2]] += 1
                        continue
                    body += 1
                    if rel_depth == 0:
                        reachable += 1
                    else:
                        below_top_level += 1
                files_per_pack[files] += 1
                docs_per_pack[body] += 1
                depth_per_pack[depth] += 1
                if files == 0:
                    empty_packs += 1
                if body and reachable == 0:
                    packs_only_below += 1

                # 사용 코드의 문서 선택 함수가 이 묶음에서 파일을 반환하는지 센다.
                if module.find_docx_file(entry) is None:
                    not_chosen += 1
                else:
                    chosen += 1

    if not packs:
        _name_empty_surface(ledger, surface, "묶음")

    return {
        "measured": True,
        "not_measured_here": list(_TDOC_NOT_MEASURED),
        "consumer": {"wg": consumer, "rules": rules, "module": module_origin},
        "derived_surface": _rel(surface),
        "meetings_on_disk": len(meetings),
        "meetings_consumer_finds": len(consumer_found),
        "meetings_under_axis_prefix": len(on_axis),
        "meetings_consumer_finds_beyond_axis_prefix": len(consumer_found - on_axis),
        "meetings_under_axis_prefix_consumer_misses": len(on_axis - consumer_found),
        "axis_meeting_prefixes": list(axis_prefixes),
        "docs_cell": dict(docs_cell),
        "docs_cell_other_spellings": _ranked(docs_spellings),
        "packs": packs,
        "loose_files_under_docs_cell": loose_files,
        "empty_packs": empty_packs,
        "pack_name_archive_tail": dict(pack_name_tail),
        "pack_key_from_name": dict(pack_key),
        "pack_name_shapes_without_key": _ranked(non_key_shapes),
        "pack_key_collisions_within_meeting": key_collisions,
        "files_per_pack": _ranked(files_per_pack),
        "documents_per_pack_at_any_depth": _ranked(docs_per_pack),
        "max_depth_per_pack": _ranked(depth_per_pack),
        "file_suffixes": _ranked(suffixes),
        "suffix_spellings": _ranked(suffix_spellings),
        "documents_dropped_by_name_prefix": _ranked(dropped_by_name),
        "documents_below_top_level_of_pack": below_top_level,
        "packs_whose_documents_are_all_below_top_level": packs_only_below,
        "packs_consumer_chooses_a_document": chosen,
        "packs_consumer_chooses_nothing": not_chosen,
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_tdoc_document_shape(wg: str, consumer: str) -> dict:
    """사용 코드가 선택한 문서의 바이트 형식과 멤버 구성을 검사한다.

    확장자와 실제 형식을 대조하고 OOXML 구조를 확인한다. 문서 본문은 읽지 않는다."""
    surface = _corpus(wg, "meetings", "derived")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/tdoc-document-shape")
    meetings = _tdoc_meetings(wg)
    if meetings is None:
        return _unmeasured(ledger, surface)

    rules, refused = _tdoc_rules_or_absent(consumer, ledger, surface)
    if refused is not None:
        return refused
    docs_child = _rule_value(rules, "docs_child")

    module, module_origin = _tdoc_consumer(consumer)
    if module is None:
        ledger.absent(_rel(surface), module_origin)
        return {"measured": False, "reason": module_origin,
                "consumer": {"wg": consumer, "rules": rules},
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    chosen = 0
    chosen_suffix: Counter = Counter()
    chosen_suffix_spelling: Counter = Counter()
    container = _closed_fork("압축 그릇", "구형 복합문서", "그릇 아님", "읽지 못함")
    open_failures: Counter = Counter()
    body_cell = _closed_fork("있음", "없음")
    members_per_document: Counter = Counter()
    resource_forks = 0
    documents_with_fork = 0
    size_digits: Counter = Counter()
    zero_byte = 0
    member_suffixes: Counter = Counter()

    for meeting in meetings:
        ledger.expect(meeting.name)
        cells, _how = _tdoc_docs_cells(meeting, docs_child)
        if not cells:
            continue
        for cell in cells:
            for entry in sorted(cell.iterdir()):
                if not entry.is_dir():
                    continue
                picked = module.find_docx_file(entry)
                if picked is None:
                    continue
                if meeting.name not in ledger.scanned:
                    ledger.scan(meeting.name)
                chosen += 1
                chosen_suffix[_suffix(picked.name)] += 1
                spelling = _suffix_spelling(picked.name)
                if spelling:
                    chosen_suffix_spelling[spelling] += 1

                size = picked.stat().st_size
                size_digits[len(str(size))] += 1
                if size == 0:
                    zero_byte += 1

                try:
                    with picked.open("rb") as stream:
                        head = stream.read(len(_OLE2_MAGIC))
                except OSError as exc:
                    container["읽지 못함"] += 1
                    open_failures[type(exc).__name__] += 1
                    continue
                if head == _OLE2_MAGIC:
                    container["구형 복합문서"] += 1
                    continue
                try:
                    with zipfile.ZipFile(picked) as archive:
                        names, forks = _members(archive)
                        body_part = main_part(archive)
                        body_present = body_part in names if body_part else _OOXML_BODY in names
                except (zipfile.BadZipFile, OSError) as exc:
                    container["그릇 아님"] += 1
                    open_failures[type(exc).__name__] += 1
                    continue
                container["압축 그릇"] += 1
                body_cell["있음" if body_present else "없음"] += 1
                members_per_document[len(names)] += 1
                resource_forks += forks
                if forks:
                    documents_with_fork += 1
                for name in names:
                    member_suffixes[_suffix(PurePosixPath(name).name)] += 1

    if not chosen:
        _name_empty_surface(ledger, surface, "소비자가 고른 문서")

    return {
        "measured": True,
        "not_measured_here": list(_TDOC_NOT_MEASURED),
        "consumer": {"wg": consumer, "rules": rules, "module": module_origin},
        "documents_chosen": chosen,
        "chosen_suffixes": _ranked(chosen_suffix),
        "chosen_suffix_spellings": _ranked(chosen_suffix_spelling),
        "container_kind": dict(container),
        "open_failures_by_kind": _ranked(open_failures),
        "ooxml_body_cell": dict(body_cell),
        "members_per_document": _ranked(members_per_document),
        "member_suffixes": _ranked(member_suffixes),
        "resource_forks_inside_documents": resource_forks,
        "documents_carrying_a_resource_fork": documents_with_fork,
        "size_digit_widths": _ranked(size_digits),
        "zero_byte_documents": zero_byte,
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


def scan_tdoc_identity_keys(wg: str, consumer: str) -> dict:
    """회의 폴더의 ID 변환 결과와 묶음 번호가 선택 파일명에 포함되는지를 집계한다.

    여러 회의 폴더가 같은 ID로 변환되는 경우도 센다. 그래프 엔터티와의 연결 여부는
    디스크의 폴더명 변환과 구분하여 적재 후 별도로 대조한다."""
    surface = _corpus(wg, "meetings", "derived")
    ledger = axis.ScanLedger(name=f"{wg}/meetings/tdoc-identity-keys")
    meetings = _tdoc_meetings(wg)
    if meetings is None:
        return _unmeasured(ledger, surface)

    rules, refused = _tdoc_rules_or_absent(consumer, ledger, surface)
    if refused is not None:
        return refused
    docs_child = _rule_value(rules, "docs_child")
    gate = set(_rule_value(rules, "document_suffixes"))
    dropped_prefixes = tuple(_rule_value(rules, "dropped_name_prefixes"))

    module, module_origin = _tdoc_consumer(consumer)
    if module is None:
        ledger.absent(_rel(surface), module_origin)
        return {"measured": False, "reason": module_origin,
                "consumer": {"wg": consumer, "rules": rules},
                "absences": ledger.absences, "vacuous": ledger.vacuous}

    meeting_id_shapes: Counter = Counter()
    meeting_id_failures: Counter = Counter()
    # 대상 파서가 접두를 인식하지 못하면 폴더 이름을 그대로 회의 ID로 반환한다.
    # 변환되지 않은 이름의 수를 별도로 집계한다.
    unchanged = 0
    partition_labels: Counter = Counter()
    ids_by_folder: dict[str, str] = {}
    folders_by_id: dict[str, list[str]] = {}

    name_carries_key = _closed_fork("묶음 번호를 담음", "담지 않음", "묶음에 번호가 없음")
    siblings_per_pack: Counter = Counter()
    packs_with_siblings = 0
    sibling_suffix_sets: Counter = Counter()

    for meeting in meetings:
        ledger.expect(meeting.name)
        try:
            meeting_id = module.folder_to_meeting_id(meeting.name, wg)
        except Exception as exc:   # 옮기지 못한 것을 지어내지 않는다
            meeting_id_failures[type(exc).__name__] += 1
            meeting_id = None
        if meeting_id is None:
            meeting_id_shapes[_shape(meeting.name) + " → 없음"] += 1
        else:
            meeting_id_shapes[_shape(str(meeting_id))] += 1
            ids_by_folder[meeting.name] = str(meeting_id)
            folders_by_id.setdefault(str(meeting_id), []).append(meeting.name)
            if str(meeting_id) == meeting.name:
                unchanged += 1
            head, sep, _rest = str(meeting_id).partition("#")
            partition_labels[head if sep else "이름표 없음"] += 1

        cells, _how = _tdoc_docs_cells(meeting, docs_child)
        if not cells:
            continue
        ledger.scan(meeting.name)
        for cell in cells:
            for entry in sorted(cell.iterdir()):
                if not entry.is_dir():
                    continue
                key = _tdoc_pack_key(entry.name, wg)
                docs = [f for f in sorted(entry.iterdir())
                        if f.is_file() and f.suffix.lower() in gate
                        and not f.name.startswith(dropped_prefixes)]
                siblings_per_pack[len(docs)] += 1
                if len(docs) > 1:
                    packs_with_siblings += 1
                    sibling_suffix_sets["·".join(sorted({_suffix(f.name) for f in docs}))] += 1
                picked = module.find_docx_file(entry)
                if picked is None:
                    continue
                if key is None:
                    name_carries_key["묶음에 번호가 없음"] += 1
                elif key.casefold() in picked.stem.casefold():
                    name_carries_key["묶음 번호를 담음"] += 1
                else:
                    name_carries_key["담지 않음"] += 1

    collapsed = {mid: len(names) for mid, names in folders_by_id.items() if len(names) > 1}

    if not ids_by_folder:
        _name_empty_surface(ledger, surface, "회의 ID 로 옮겨진 폴더")

    return {
        "measured": True,
        "not_measured_here": list(_TDOC_NOT_MEASURED) + [
            "번호가 그래프의 어느 자리와 이어지는지는 적재 뒤에 서는 판정이라 재지 않는다",
        ],
        "consumer": {"wg": consumer, "rules": rules, "module": module_origin},
        "meeting_folders": len(meetings),
        "meeting_folders_converted": len(ids_by_folder),
        "meeting_id_shapes": _ranked(meeting_id_shapes),
        "meeting_id_conversion_failures": _ranked(meeting_id_failures),
        "meeting_id_returned_unchanged": unchanged,
        "meeting_id_partition_labels": _ranked(partition_labels),
        "distinct_meeting_ids": len(folders_by_id),
        "meeting_ids_claimed_by_several_folders": len(collapsed),
        "folders_collapsed_into_one_meeting_id": _ranked(Counter(collapsed.values())),
        "chosen_document_name_carries_pack_key": dict(name_carries_key),
        "documents_per_pack_at_top_level": _ranked(siblings_per_pack),
        "packs_offering_several_documents": packs_with_siblings,
        "sibling_suffix_sets": _ranked(sibling_suffix_sets),
        "absences": ledger.absences,
        "vacuous": ledger.vacuous,
    }


# Phase별로 실행할 사전 스캔 함수 목록이다. 등록되지 않은 Phase 요청은 거부한다.
_PHASE_SCANS = {
    0: (
        ("meeting_folders", scan_meeting_folders),
        ("meeting_layout", scan_meeting_layout),
        ("report_archives", scan_report_archives),
        ("tdoc_lists", scan_tdoc_lists),
        ("document_trees", scan_document_trees),
        ("archive_containers", scan_archive_containers),
    ),
    1: (
        ("list_schema", scan_list_schema),
        ("list_columns", scan_list_columns),
    ),
    2: (
        ("report_editions", scan_report_editions),
        ("report_body", scan_report_body),
    ),
    3: (
        ("ts_release_slots", scan_ts_release_slots),
        ("ts_cover_metadata", scan_ts_cover_metadata),
        ("ts_body_shape", scan_ts_body_shape),
    ),
    4: (
        ("cr_pack_slots", scan_cr_pack_slots),
        ("cr_pack_cover", scan_cr_pack_cover),
        ("cr_document_keys", scan_cr_document_keys),
    ),
    5: (
        ("tr_release_slots", scan_tr_release_slots),
        ("tr_main_document", scan_tr_main_document),
        ("tr_document_keys", scan_tr_document_keys),
    ),
    6: (
        ("tdoc_pack_slots", scan_tdoc_pack_slots),
        ("tdoc_document_shape", scan_tdoc_document_shape),
        ("tdoc_identity_keys", scan_tdoc_identity_keys),
    ),
}

#: Phase 3~6은 지정한 파서의 문서 읽기 함수를 사용하므로 consumer WG를 명시한다.
_PHASE_NEEDS_CONSUMER = frozenset({3, 4, 5, 6})


def scan_phase(wg: str, phase: int, consumer: str | None = None) -> dict:
    if phase not in _PHASE_SCANS:
        raise SystemExit(f"Phase {phase} 의 사전 스캔은 아직 정의되지 않았다 "
                         f"(정의된 Phase = {sorted(_PHASE_SCANS)})")
    if phase in _PHASE_NEEDS_CONSUMER:
        if not consumer:
            raise SystemExit(
                f"Phase {phase} 의 사전 스캔은 이식 대상 파이프라인의 문서 읽기 규칙을 적용한다 "
                f"— 그 파이프라인을 `--consumer RAN1` 처럼 밝혀야 한다")
        return {key: scan(wg, consumer) for key, scan in _PHASE_SCANS[phase]}
    return {key: scan(wg) for key, scan in _PHASE_SCANS[phase]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    axis.add_wg_argument(ap, include_plenary=True)
    ap.add_argument("--phase", type=int, required=True, help="사전 스캔할 Phase 번호")
    ap.add_argument("--reference", help="나란히 잴 기준 파티션(예: RAN1)")
    ap.add_argument("--consumer", help="문서 읽기 규칙을 적용할 이식 대상 파이프라인의 WG "
                                       f"(Phase {sorted(_PHASE_NEEDS_CONSUMER)} 에 필요)")
    ap.add_argument("--stdout", action="store_true", help="파일로 쓰지 않고 표준출력으로")
    args = ap.parse_args()

    payload = {
        "producer": str(Path(__file__).resolve().relative_to(PROJECT_ROOT)),
        "partition": args.wg,
        "tsg": axis.tsg_of(args.wg),
        "phase": args.phase,
        "scan": scan_phase(args.wg, args.phase, args.consumer),
    }
    if args.consumer:
        payload["consumer"] = args.consumer
    if args.reference:
        payload["reference"] = {
            "partition": args.reference,
            "tsg": axis.tsg_of(args.reference),
            "scan": scan_phase(args.reference, args.phase, args.consumer),
        }

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.stdout:
        print(text)
        return 0

    out = axis.tree_path("logs", wg=args.wg, phase=args.phase) / f"{Path(__file__).stem}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    data = (text + "\n").encode("utf-8")
    write_text_atomic(out, text + "\n")
    print(f"기록: {out.relative_to(PROJECT_ROOT)}  ({len(data):,} B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
