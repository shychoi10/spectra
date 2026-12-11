#!/usr/bin/env python3
"""같은 회의에 속한 여러 FTP 폴더의 선택과 중복 처리를 검사한다.

합성 목록으로 다음 다섯 조건을 확인한다.
1. 상위 경로·정렬 링크는 문서 수에 포함하지 않는다.
2. 접근 실패(403)는 문서가 없는 폴더와 구분해 오류로 처리한다.
3. 문서 수가 적은 폴더에 고유한 문서가 있으면 그 폴더를 자동으로 버리지 않는다.
4. 같은 정규 회의 ID의 폴더 후보를 정리해 회의가 중복 처리되지 않게 한다.
5. 하위 디렉터리는 문서 수와 다운로드 대상에서 제외한다.

각 합성 표본이 해당 오류를 재현할 조건을 갖추었는지 먼저 확인한다.
RAN1~RAN5의 진입점에 같은 기대 결과를 적용하며, 네트워크·DB·원문·운영 상태는
사용하지 않는다. 자격정보와 실행 상태도 시험 안에서만 주입한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-10/test_duplicate_folder_resolution.py
"""

import importlib
import logging
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

import requests
from bs4 import BeautifulSoup

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]

# 회의별 두 후보를 (비교 대상 폴더, 문서 수가 더 많은 폴더) 순서로 적는다.
# 파일명 정렬 순서와 무관하게 문서 집합을 비교하도록 구성한다.
PAIRS = {
    "RAN1": {900: ("TSGR1_900", "TSGR1_900_e"),
             901: ("TSGR1_901", "TSGR1_901_e"),
             902: ("TSGR1_902", "TSGR1_902_e"),
             903: ("TSGR1_903", "TSGR1_903_e")},
    "RAN2": {900: ("TSGR2_900", "TSGR2_900_e"),
             901: ("TSGR2_901", "TSGR2_901_e"),
             902: ("TSGR2_902", "TSGR2_902_e"),
             903: ("TSGR2_903", "TSGR2_903_e")},
    "RAN3": {900: ("TSGR3_900", "TSGR3_900-e"),
             901: ("TSGR3_901", "TSGR3_901-e"),
             902: ("TSGR3_902", "TSGR3_902-e"),
             903: ("TSGR3_903", "TSGR3_903-e")},
    "RAN4": {900: ("TSGR4_900", "TSGR4_900_e"),
             901: ("TSGR4_901", "TSGR4_901_e"),
             902: ("TSGR4_902", "TSGR4_902_e"),
             903: ("TSGR4_903", "TSGR4_903_e")},
    "RAN5": {900: ("TSGR5__900_Springfield", "TSGR5__900_Shelbyville"),
             901: ("TSGR5__901_Springfield", "TSGR5__901_Shelbyville"),
             902: ("TSGR5__902_Springfield", "TSGR5__902_Shelbyville"),
             903: ("TSGR5__903_Springfield", "TSGR5__903_Shelbyville")},
}

# 각 후보의 Docs/ 문서 목록. None은 접근 실패(403)를 뜻한다.
#   900: 비교 대상의 문서가 다른 후보에도 모두 있어 그 후보를 제외할 수 있다.
#   901: 비교 대상에만 있는 문서가 있어 문서 수만으로 제외하면 안 된다.
#   902: 비교 대상에 접근할 수 없어 자동 선택을 오류로 중단해야 한다.
#   903: 비교 대상에는 문서가 없고 목록 HTML에 상위 경로 링크만 있다.
DOCS = {
    900: {"shell": ["R-9000001.zip"], "real": ["R-9000001.zip", "R-9000002.zip", "R-9000003.zip"]},
    901: {"shell": ["R-9010001.zip", "R-9010099.zip"],
          "real": ["R-9010001.zip", "R-9010002.zip", "R-9010003.zip"]},
    902: {"shell": None, "real": ["R-9020001.zip", "R-9020002.zip"]},
    903: {"shell": [], "real": ["R-9030001.zip", "R-9030002.zip"]},
}

# 900번 비교 대상에 하위 디렉터리 네 개를 두어, 모든 링크를 문서로 세면
# 문서 수의 대소 관계가 뒤집히게 한다(1+4 > 3+1).
# 문서 수가 많은 후보에도 디렉터리 하나를 두어 양쪽 모두 제외하는지 검사한다.
SUBDIRS = {
    (900, "shell"): ["Archive", "History", "Inbox", "__MACOSX"],
    (900, "real"): ["__MACOSX"],
}

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def load(wg: str):
    """WG 사본을 패키지로 읽어 들인다. 사본끼리 모듈명이 같아 매번 비워야 한다."""
    for key in [k for k in sys.modules if key_is_core(k)]:
        del sys.modules[key]
    sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-10"))
    try:
        return (importlib.import_module("core.config_loader"),
                importlib.import_module("core.change_detector"))
    finally:
        sys.path.pop(0)


def key_is_core(k: str) -> bool:
    return k == "core" or k.startswith("core.")


class FakeResponse:
    def __init__(self, text: str, status: int = 200):
        self.text = text
        self.status_code = status

    def raise_for_status(self):
        if self.status_code != 200:
            raise requests.exceptions.HTTPError(f"{self.status_code} Client Error")


class FakeSession:
    """합성 폴더 트리로 3GPP 목록 페이지 형태의 응답을 반환한다.

    문서 수에서 제외해야 할 상위 경로·정렬 링크도 응답에 포함한다.
    """

    def __init__(self, tree: dict[str, list[str] | None], base: str):
        self._tree = tree
        self._base = base
        self.asked: list[str] = []

    def get(self, url, **kwargs):
        self.asked.append(url)
        entries = self._tree.get(url, "missing")
        if entries == "missing":
            return FakeResponse("", 404)
        if entries is None:
            return FakeResponse("", 403)

        # 빵부스러기: 표 밖(<h2>)에 실린 상위 경로 절대 URL 링크
        parts = url[len(self._base):].strip("/").split("/") if url != self._base else []
        crumbs = [f'<a href="{self._base}">root</a>']
        for i in range(1, len(parts) + 1):
            crumbs.append(f'<a href="{self._base}{"/".join(parts[:i])}/">{parts[i - 1]}</a>')
        head = "<h2>" + "".join(crumbs) + "</h2>"

        # 항목 표. 머리 행에는 정렬 링크가 실린다.
        rows = ['<tr><th>&nbsp;</th><th>&nbsp;</th>'
                '<th><a href="?sortby=name">sort by name</a></th>'
                '<th><a href="?sortby=date">sort by date</a></th><th></th></tr>']
        for name in entries:
            if name.endswith("/"):
                # 하위 디렉토리: 링크에 class 가 없고 크기 칸이 비어 있다.
                rows.append('<tr><td></td><td></td>'
                            f'<td><a href="{url}{name[:-1]}">{name[:-1]}</a></td>'
                            '<td>2026/01/02 03:04</td><td></td></tr>')
            else:
                rows.append('<tr><td></td><td></td>'
                            f'<td><a class="file" href="{url}{name}">{name}</a></td>'
                            '<td>2026/01/02 03:04</td><td>123,4 KB</td></tr>')
        return FakeResponse("<html><body>" + head
                            + "<table>" + "".join(rows) + "</table></body></html>")


def raw_anchor_count(session: FakeSession, url: str) -> int:
    """빵부스러기를 거르지 않고 세면 몇 건으로 보이는가.

    옛 판정이 쓰던 거름(‘?’ 로 시작하거나 ‘/’ 로 시작하는 href, ‘../’ 는 제외)을
    그대로 적용한다. 표본이 판별력을 갖는지 확인하는 데만 쓴다.
    """
    resp = session.get(url)
    soup = BeautifulSoup(resp.text, "html.parser")
    n = 0
    for a in soup.find_all("a"):
        href = unquote(a.get("href", ""))
        if not href or href.startswith("?") or href.startswith("/") or href == "../":
            continue
        n += 1
    return n


def build_tree(wg: str, base: str) -> dict[str, list[str] | None]:
    pairs = PAIRS[wg]
    tree: dict[str, list[str] | None] = {base: [f for p in pairs.values() for f in p]}
    for num, (shell, real) in pairs.items():
        for role, folder in (("shell", shell), ("real", real)):
            docs = DOCS[num][role]
            if docs is not None:
                docs = list(docs) + [f"{d}/" for d in SUBDIRS.get((num, role), [])]
            tree[f"{base}{folder}/Docs/"] = docs
            # Report/ 는 두 폴더 모두 갖고 있다 — D-5 로는 껍데기가 갈리지 않는다는
            # 사실 자체가 이 판정이 필요한 이유다.
            tree[f"{base}{folder}/Report/"] = [f"Final_Minutes_report_{wg}#{num}_v100.zip"]
            # 회의 폴더 자신의 목록. 회의록 폴더 이름은 박아 두지 않고 이 목록에서
            # 찾으므로(`minutes_recognizer.find_report_dirs`), 이 한 층을 짓지
            # 않으면 D-5 가 전부 ERROR 가 되어 회의가 한 건도 돌아오지 않는다 —
            # 그러면 아래 판정은 무엇도 반증하지 못한 채 빈 결과만 견준다.
            tree[f"{base}{folder}/"] = ["Docs/", "Report/"]
    return tree


def run_wg(wg: str, state_path: Path) -> None:
    cfg_mod, det_mod = load(wg)
    cfg = cfg_mod.PipelineConfig.load()
    cfg.meeting_start = 900
    cfg.meeting_end = 903
    base = cfg.ftp_base_url

    state = cfg_mod.StateManager(state_path)
    det = det_mod.ChangeDetector(cfg, state)
    session = FakeSession(build_tree(wg, base), base)
    det._session = session

    pairs = PAIRS[wg]

    # 0. 표본이 판별력을 갖는지 먼저 못 박는다. 이것이 깨지면 아래 판정은
    #    무엇도 반증하지 못한 채 통과한다.
    shell903 = f"{base}{pairs[903][0]}/Docs/"
    real903 = f"{base}{pairs[903][1]}/Docs/"
    raw_shell = raw_anchor_count(session, shell903)
    files_shell, dirs_shell = det._list_entries(shell903)
    files_real, _ = det._list_entries(real903)
    check(f"{wg} 표본① 빈 폴더가 세기로는 비어 있지 않다", raw_shell > 0, f"{raw_shell}건")
    check(f"{wg} 표본① 항목으로 세면 0", files_shell == set() == dirs_shell,
          f"{files_shell} / {dirs_shell}")
    check(f"{wg} 표본① 실제 폴더는 항목이 있다", bool(files_real), f"{files_real}")
    check(f"{wg} 표본② 물어보지 못하는 폴더가 있다",
          det._list_entries(f"{base}{pairs[902][0]}/Docs/") is None)
    lost = set(DOCS[901]["shell"]) - set(DOCS[901]["real"])
    check(f"{wg} 표본③ 껍데기에만 있는 문서가 있다", bool(lost), f"{sorted(lost)}")

    # ⑤ 하위 디렉토리는 문서가 아니다. 표본은 항목으로 세면 껍데기가 이기도록 짜여 있다.
    shell900 = f"{base}{pairs[900][0]}/Docs/"
    real900 = f"{base}{pairs[900][1]}/Docs/"
    f_shell900, d_shell900 = det._list_entries(shell900)
    f_real900, d_real900 = det._list_entries(real900)
    check(f"{wg} 표본⑤ 항목으로 세면 껍데기가 이긴다",
          len(f_shell900) + len(d_shell900) > len(f_real900) + len(d_real900),
          f"{len(f_shell900)}+{len(d_shell900)} vs {len(f_real900)}+{len(d_real900)}")
    check(f"{wg} 표본⑤ 문서로 세면 실제 폴더가 이긴다",
          len(f_shell900) < len(f_real900), f"{len(f_shell900)} vs {len(f_real900)}")
    check(f"{wg} ⑤ 하위 디렉토리는 문서에 섞이지 않는다",
          d_shell900 == set(SUBDIRS[(900, "shell")]) and not (f_shell900 & d_shell900),
          f"파일={sorted(f_shell900)} 디렉토리={sorted(d_shell900)}")
    check(f"{wg} ⑤ 문서 판정은 파일만 센다",
          det._list_docs(pairs[900][0]) == f_shell900, f"{sorted(det._list_docs(pairs[900][0]))}")

    # 1. 실제 판정
    records: list[logging.LogRecord] = []

    class Capture(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.getLogger(det_mod.__name__)
    handler = Capture()
    logger.addHandler(handler)
    prev_level, logger.level = logger.level, logging.DEBUG
    try:
        error = ""
        cfg.meeting_start = 902
        cfg.meeting_end = 902
        try:
            det.scan_new_meetings(check_reports=True)
        except RuntimeError as exc:
            error = str(exc)
        check(f"{wg} 못 물어본 목록은 감지 오류로 전달한다",
              f"{wg}#902" in error and "Docs/ 목록 접근 실패" in error, error)

        cfg.meeting_start = 901
        cfg.meeting_end = 901
        loss_error = ""
        try:
            det.scan_new_meetings(check_reports=True)
        except RuntimeError as exc:
            loss_error = str(exc)
        check(f"{wg} 고유 문서가 있는 중복 폴더는 선택을 중단한다",
              f"{wg}#901" in loss_error and sorted(lost)[0] in loss_error, loss_error)
        cfg.meeting_start = 900
        cfg.meeting_end = 903

        # 정상 조회 표본을 따로 검증한다. 실패한 회의를 정상 결과에서 조용히
        # 제외하는 대신, 앞의 호출은 오류로 끝나고 이번 호출은 정상 입력만 쓴다.
        session._tree[base] = [folder for num, pair in pairs.items()
                               if num not in {901, 902} for folder in pair]
        found = det.scan_new_meetings(check_reports=True)
    finally:
        logger.removeHandler(handler)
        logger.level = prev_level

    got = {m.meeting_id: m.ftp_folder for m in found}

    # 조회와 부분집합 판정을 통과한 두 회의는 실제 폴더로 돌아온다.
    expected = {f"{wg}#{n}": pairs[n][1] for n in (900, 903)}
    check(f"{wg} 안전하게 선택한 두 회의만 돌아온다", set(got) == set(expected), f"{sorted(got)}")
    # 같은 회의가 두 줄로 오르면 두 번 처리된다. dict 로 모으면 그 중복이 보이지
    # 않으므로 목록 길이로 따로 못 박는다.
    check(f"{wg} 한 회의는 한 줄", len(found) == len(expected),
          f"{len(found)}줄: {[ (m.meeting_id, m.ftp_folder) for m in found ]}")
    check(f"{wg} 폴더는 실제로 회의를 담은 쪽", got == expected, f"{got}")
    check(f"{wg} 정상 표본 범위만 반환한다", f"{wg}#902" not in got, f"{sorted(got)}")

    # 2. 판정이 무엇을 근거로 삼았는지 원장에 남는다
    msgs = [r.getMessage() for r in records]
    errors = [m for m in msgs if any(r.levelno >= logging.ERROR and r.getMessage() == m
                                     for r in records)]
    lost_name = sorted(lost)[0]
    check(f"{wg} 잃는 문서 이름이 원장에 남는다",
          any(lost_name in m for m in errors), f"{[m[:80] for m in errors]}")
    check(f"{wg} 오류에 접근 실패한 폴더를 담는다", pairs[902][0] in error, error)
    check(f"{wg} 잃는 것이 없으면 오류가 아니라 경고",
          not any(f"{wg}#900" in m for m in errors),
          f"{[m[:80] for m in errors if f'{wg}#900' in m]}")
    check(f"{wg} 버린 쪽이 부분집합임을 밝힌다",
          any(f"{wg}#900" in m and "에도 있습니다" in m for m in msgs))


def main() -> int:
    RESULTS.clear()
    with patch.dict(os.environ, {"NEO4J_PASSWORD": "synthetic-fixture", "NEO4J_USER": "neo4j"}):
        for wg in WGS:
            with tempfile.TemporaryDirectory() as tmp:
                run_wg(wg, Path(tmp) / "state.json")

    print()
    for label, ok, detail in RESULTS:
        print(f"  {'✅' if ok else '❌'} {label}" + (f" — {detail}" if not ok else ""))

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 통과")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
