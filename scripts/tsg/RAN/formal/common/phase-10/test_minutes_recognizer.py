#!/usr/bin/env python3
"""회의록을 알아보는 판정을 공통 구현으로 사용하는지, 그리고 그 판정이 실제 코퍼스와
어긋나지 않는지 시험한다. 기본 실행은 고정 이름과 임시 DOCX를 사용하는 합성
회귀다. `--audit-local`을 붙이면 기존 다섯 WG의 source·derived 코퍼스도 감사한다.
로컬 감사는 두 디렉토리 모두의 회의 폴더가 필요하며 누락은 실패로 기록한다.

이 시험이 확인하는 오류 상황: **회의록 문법을 판정하는 자리가 여럿이면 둘이 어긋나고,
어긋남은 "아직 발행되지 않았다"라는 정상 상태로 표시된다.** 실제로 그랬다 —
회의록을 이미 보유한 RAN2~RAN5 가 D-5 에서 영구 NOT_READY 였고(네 WG 는
신규 회의를 한 건도 처리할 수 없었다), 로컬 쪽 판정은 보유 회의 약 270건 가운데
2건에서만 회의록을 찾았다. 어느 쪽도 오류를 내지 않았다.

세 가지를 확인한다.

1. **상수를 코퍼스에서 다시 유도한다.** `DRAFT_IS_A_STATE` 는 고른 숫자가 아니라
   "이 WG 에서 회의록이 발행본 이름으로 나오는 것이 상례인가"라는 관측이다. 상수가
   작용하는 자리가 초안밖에 없는 회의 하나뿐이므로 세는 모집단도 그쪽이어야 한다.
   시험은 모듈이 적어 둔 값을 베끼지 않고 `source/` 에서 직접 세어 맞춰 본다.
   3GPP 가 관행을 바꾸면 여기서 깨져야 한다 — 조용히 미발행으로 읽히면 안 된다.
2. **알아보지 못하는 이름이 0 인지 본다.** 명명 규칙이 바뀌는 날, 그 회의는
   "없다"가 아니라 UNRECOGNIZED 로 드러나야 한다.
3. **되돌아가지 않는지 본다.** 수리 전 판정이 찾던 수(270건 중 2건)를 최소 기준으로
   삼아, 회의록을 찾는 회의 수가 그 아래로 내려가면 실패시킨다.

파일 선정 규칙도 함께 확인한다. 보관 폴더 밖 우선(`History/`·`Archive/` 는 보관이라
옛 판본을 담는다. `Reports/` 는 보관이 아니다), 그다음 나중 판본(`newer`) — TDoc
번호는 (연도, 일련)으로, 이름 속 숫자열은 형식이 같은 이름끼리만, 그래도 모르면
문서가 적은 저장 시각으로. `%23` 같은 URL 인코딩 흔적은 풀어서 비교. 보관 표지는
폴더 깊이가 아니라 폴더 이름으로 정하므로, 추출기가 zip 을 제 이름 폴더로 풀든
평면으로 풀든 같은 판정이 나와야 한다.

다섯 WG 진입점이 같은 공통 구현에 연결되고 WG별 정책을 유지하는지도 확인한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-10/test_minutes_recognizer.py
    python3 scripts/tsg/RAN/formal/common/phase-10/test_minutes_recognizer.py --audit-local

네트워크·DB 호출과 실제 코퍼스 쓰기는 없다. 기본 합성 회귀의 통과와 기존
코퍼스에서 명명 관행·전량 인식률을 측정한 결과는 별도로 표시한다.
"""

import argparse
import collections
import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
import axis  # noqa: E402  (PROJECT_ROOT 를 구한 뒤에야 실린다)

WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]

# 기존의 Report/ 고정·비재귀 탐색·RAN1 파일명 패턴이 derived에서 인식한 회의록 수.
# 이전보다 회의록 인식 수가 줄었는지 확인하는 최소 기준이다.
BEFORE_REPAIR_FOUND = {"RAN1": 2, "RAN2": 0, "RAN3": 0, "RAN4": 0, "RAN5": 0}

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def load(wg: str):
    path = PROJECT_ROOT / "scripts/tsg/RAN/formal" / wg / "phase-10/core/minutes_recognizer.py"
    spec = importlib.util.spec_from_file_location(f"minutes_recognizer_{wg}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def meetings(wg: str, slot: str):
    # 층이 하나 늘 때 손으로 적은 경로는 조용히 빈 결과가 되고, 그러면 이 시험의
    # 모든 사례가 "코퍼스가 비어 있어 잴 수 없습니다"로 통과도 실패도 아니게 된다.
    base = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot=slot,
                          root=PROJECT_ROOT)
    if not base.is_dir():
        return []
    return [m for m in sorted(base.iterdir()) if m.is_dir()]


def write_docx(path: Path, cited: list[str], modified: str | None, *,
               prefix: str = "dcterms", namespace: str = "http://purl.org/dc/terms/") -> None:
    """시험용 DOCX — 본문 문단마다 TDoc 번호 하나, 저장 시각은 `docProps/core.xml` 에."""
    path.parent.mkdir(parents=True, exist_ok=True)
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body = "".join(f"<w:p><w:r><w:t>{c}</w:t></w:r></w:p>" for c in cited)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml",
                   f'<w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>')
        if modified is not None:
            z.writestr("docProps/core.xml",
                       '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
                       f'metadata/core-properties" xmlns:{prefix}="{namespace}">'
                       f'<{prefix}:modified>{modified}</{prefix}:modified></cp:coreProperties>')


def metadata_namespace_cases(m) -> None:
    """작은 DOCX로 namespace 신원과 후보별 메타데이터 대응을 확인한다."""
    with tempfile.TemporaryDirectory() as tmp:
        for prefix, namespace, expected in (
                ("dcterms", "http://purl.org/dc/terms/", True),
                ("dc", "http://purl.org/dc/terms/", True),
                ("dcterms", "urn:synthetic-unrelated", False)):
            path = Path(tmp) / "metadata.docx"
            write_docx(path, [], "2026-01-02T03:04:05Z", prefix=prefix, namespace=namespace)
            stamp = m.saved_at(str(path))
            check(f"{m.WG} 문서 속성 namespace {prefix}/{namespace}",
                  str(stamp) == "2026-01-02 03:04:05+00:00" if expected else stamp is None)
        for content in (b"<broken", b"<properties/>"):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("docProps/core.xml", content)
            check(f"{m.WG} 잘못되거나 속성이 없는 XML", m.saved_at(str(path)) is None)
        path.write_bytes(b"not a zip")
        check(f"{m.WG} 손상된 ZIP", m.saved_at(str(path)) is None)
    names = ["draft_MeetingReport.docx", "final_MeetingReport.docx"]
    for function in (m.pick, m.decide):
        for flags in ([], [0], [0, 1, 0]):
            raised = False
            try:
                function(names, flags)
            except ValueError:
                raised = True
            check(f"{m.WG} {function.__name__} 후보·보관표지 개수 {len(flags)}", raised)
    check(f"{m.WG} 정당한 보관표지와 반복 선택",
          m.pick(names, [0, 0]) == names[1] and m.pick(names, [0, 0]) == names[1])


def cross_grammar_cases(m) -> None:
    """이름 문법이 다른 후보 사이의 앞뒤 — 숫자열이 아니라 판본의 앞뒤로 갈라야 한다."""
    pool = ["R4-2100001", "R4-2100002"]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        meeting = root / "TSGR4_99-e"
        for t in pool:
            (meeting / "Docs" / t).mkdir(parents=True)
        # 회의 중 초안: 이름의 첫 숫자가 연도(2021)라 예전 순서에서는 다음 회의 승인본(첫 숫자 4)을 이겼다
        write_docx(meeting / "Report/MeetingReport__2021-06-01_15h28_UTC.docx", pool,
                   "2021-06-01T17:03:00Z")
        write_docx(root / "TSGR4_100-e/Docs/R4-2111700/R4-2111700_MeetingReport.docx", pool,
                   "2021-07-23T13:05:00Z")
        got = m.find_report(meeting, root, "99-e", [".docx"])
        check("이름 문법이 다르면 숫자열이 아니라 저장 시각으로 — 다음 회의에 제출된 승인본이 이긴다",
              got is not None and got.name == "R4-2111700_MeetingReport.docx", str(got))

        # 같은 이름의 사본: 제출본이 나중에 저장됐으면 제출본, 저장 시각이 같으면 자기 회의
        for stamp, want, label in (("2021-06-01T18:00:00Z", "TSGR4_101-e", "제출본이 나중이면 제출본"),
                                   ("2021-06-01T17:03:00Z", "TSGR4_99-e", "가릴 수 없으면 자기 회의")):
            same = root / "TSGR4_101-e/Docs/R4-2112000/MeetingReport__2021-06-01_15h28_UTC.docx"
            write_docx(same, pool, stamp)
            (root / "TSGR4_100-e/Docs/R4-2111700/R4-2111700_MeetingReport.docx").unlink()
            got = m.find_report(meeting, root, "99-e", [".docx"])
            check(f"같은 이름의 사본 — {label}",
                  got is not None and want in got.parts, str(got))
            write_docx(root / "TSGR4_100-e/Docs/R4-2111700/R4-2111700_MeetingReport.docx", pool,
                       "2021-07-23T13:05:00Z")
            same.unlink()

        # 소속이 서지 않는 더 나중 후보는 자리를 빼앗지 못한다
        write_docx(root / "TSGR4_101-e/Docs/R4-2113000/R4-2113000_MeetingReport.docx", ["R4-2199999"],
                   "2021-09-01T00:00:00Z")
        got = m.find_report(meeting, root, "99-e", [".docx"])
        check("소속 미달인 더 나중 제출본은 건너뛴다",
              got is not None and got.name == "R4-2111700_MeetingReport.docx", str(got))

    check("TDoc 번호는 (연도, 일련)으로 — 7자리 2017년 번호가 6자리 2026년 번호를 이기지 않는다",
          m.newer("R5-260001_meeting_report.docx", "R5-1744528_meeting_report.docx")
          and not m.newer("R5-1744528_meeting_report.docx", "R5-260001_meeting_report.docx"))
    check("뼈대가 같은 이름은 숫자열(판본)로",
          m.newer("Final_Minutes_report_RAN1#100_v200.docx", "Final_Minutes_report_RAN1#100_v100.docx"))


def check_sync_controls() -> None:
    """실제 동기화 CLI와 writer를 임시 사본에서만 실행한다."""
    path = Path(__file__).with_name("sync_minutes_recognizer.py")
    spec = importlib.util.spec_from_file_location("minutes_sync_controls", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    sample = 'WG = "RAN1"\nDRAFT_IS_A_STATE = True\n'
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        base = root / "formal"
        paths = {wg: base / wg / tool.REL for wg in WGS}
        for wg, destination in paths.items():
            destination.parent.mkdir(parents=True)
            destination.write_text(sample if wg == "RAN1" else "old source\n", encoding="utf-8")
        before = {wg: destination.read_bytes() for wg, destination in paths.items()}

        def run(*arguments):
            with patch.object(sys, "argv", [str(path), *arguments]), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                try:
                    return tool.main()
                except SystemExit as error:
                    return error.code

        with patch.object(tool, "BASE", base), patch.object(tool, "PROJECT_ROOT", root):
            for arguments in [("--check", "--apply"), ("--apply", "--unknown"), ("--app",)]:
                code = run(*arguments)
                check(f"동기화 잘못된 옵션 {arguments} 거절·사본 보존",
                      code == 2 and all(p.read_bytes() == before[wg] for wg, p in paths.items()))
            for arguments in [(), ("--check",)]:
                code = run(*arguments)
                check(f"동기화 검사 {arguments}는 어긋남만 보고",
                      code == 1 and all(p.read_bytes() == before[wg] for wg, p in paths.items()))
            writer_os = tool.write_text_atomic.__globals__["os"]
            for operation in ["fsync", "replace"]:
                for error_type in [OSError, KeyboardInterrupt]:
                    raised = False
                    try:
                        with patch.object(writer_os, operation, side_effect=error_type("synthetic failure")):
                            run("--apply")
                    except error_type:
                        raised = True
                    check(f"동기화 {operation}/{error_type.__name__} 기존 사본·임시물 정리",
                          raised and all(p.read_bytes() == before[wg] for wg, p in paths.items())
                          and not list(base.rglob("*.tmp")))
                    code = run("--apply")
                    check(f"동기화 {operation}/{error_type.__name__} 이후 재시도",
                          code == 0 and all(p.read_text(encoding="utf-8") == tool.render(wg)
                                            for wg, p in paths.items()))
                    for wg, destination in paths.items():
                        destination.write_bytes(before[wg])
            check("동기화 적용·반복 적용", run("--apply") == 0 and run("--apply") == 0)


def check_synthetic(mods) -> None:
    metadata_namespace_cases(mods["RAN2"])
    check_sync_controls()
    # --- 사본이 갈라지지 않았는가 -------------------------------------------
    sync = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("sync_minutes_recognizer.py"))],
        capture_output=True, text=True)
    check("WG별 인식기 진입점과 정책이 생성 규칙에 일치", sync.returncode == 0, sync.stdout.strip())

    # --- 폴더 이름을 박아 두지 않았는가 -------------------------------------
    for wg in WGS:
        m = mods[wg]
        ok = (m.is_report_dir("Report") and m.is_report_dir("Reports")
              and m.is_report_dir("report") and not m.is_report_dir("Docs")
              and not m.is_report_dir("Invitation"))
        check(f"{wg} 회의록 폴더 판별", ok,
              "Report·Reports 를 모두 받고 Docs·Invitation 을 거부해야 합니다")

    # --- 고르는 규칙 --------------------------------------------------------
    m1 = mods["RAN1"]
    check("판본이 높은 것을 고른다",
          m1.pick(["Final_Minutes_report_RAN1#100_v100.zip",
                   "Final_Minutes_report_RAN1#100_v200.zip"])
          == "Final_Minutes_report_RAN1#100_v200.zip")
    check("URL 인코딩 흔적(%23)보다 원래 이름을 고른다",
          m1.pick(["Final_Minutes_report_RAN1%23100_v200.zip",
                   "Final_Minutes_report_RAN1#100_v200.zip"])
          == "Final_Minutes_report_RAN1#100_v200.zip")
    check("보관 폴더(History/)가 최신을 이기지 않는다",
          m1.pick(["Report/Final_Minutes_report_RAN1#100_v100.zip",
                   "Report/History/Final_Minutes_report_RAN1#100_v200.zip"],
                  [0, 1]) == "Report/Final_Minutes_report_RAN1#100_v100.zip")
    check("보관 표지는 폴더 이름으로 정한다(History·Histroy·Archive 만, Reports 는 아니다)",
          [m1.archived(d) for d in (["History"], ["Histroy"], ["Archive", "x"], ["Reports"],
                                    ["Final_Minutes_report_RAN1#100_v100"], [])]
          == [1, 1, 1, 0, 0, 0])
    with tempfile.TemporaryDirectory() as tmp:
        layouts = {}
        for kind, rels in {
            "제 이름 폴더": ["Report/Final_Minutes_report_RAN1#100_v100/Final_Minutes_report_RAN1#100_v100.docx",
                         "Report/Reports/Final_Minutes_report_RAN1#100_v110/Final_Minutes_report_RAN1#100_v110.docx",
                         "Report/History/Final_Minutes_report_RAN1#100_v120/Final_Minutes_report_RAN1#100_v120.docx"],
            "평면": ["Report/Final_Minutes_report_RAN1#100_v100.docx",
                   "Report/Reports/Final_Minutes_report_RAN1#100_v110.docx",
                   "Report/History/Final_Minutes_report_RAN1#100_v120.docx"],
        }.items():
            meeting = Path(tmp) / kind / "TSGR1_100"
            for rel in rels:
                (meeting / rel).parent.mkdir(parents=True, exist_ok=True)
                (meeting / rel).write_bytes(b"")
            entries = m1.walk_report_files(meeting)
            best = m1.pick([pth for pth, _ in entries], [a for _, a in entries])
            layouts[kind] = Path(best).name if best else None
        check("추출 배치(제 이름 폴더 · 평면)와 상관없이 같은 판본을 고르고, Reports/ 의 최신 판본이 이긴다",
              set(layouts.values()) == {"Final_Minutes_report_RAN1#100_v110.docx"}, str(layouts))
    check("목록·스켈레톤은 회의록이 아니다",
          m1.classify("TDoc_List_Meeting_RAN1#124b.xlsx") is None
          and m1.classify("R1-Skeleton_v1.zip") is None
          and mods["RAN4"].classify("3gppVotingList_3GPP RAN 4_export_1_2.xlsx") is None)
    cross_grammar_cases(m1)
    check("알아보지 못하는 이름은 NOT_READY 가 아니라 UNRECOGNIZED",
          m1.decide(["something-nobody-planned-for.docx"])["status"] == "UNRECOGNIZED")
    check("전부 회의록이 아닌 줄 아는 이름이면 NOT_READY",
          m1.decide(["TDoc_List.xlsx", "R1-Skeleton_v2.zip"])["status"] == "NOT_READY")

    # 정책의 실행 의미는 배포본에서도 고정 사례로 확인한다. 관측 모집단에서
    # 이 정책을 다시 유도하는 검사는 아래 명시적 로컬 감사의 별도 책임이다.
    draft_states = {"RAN1": "DRAFT", "RAN2": "DRAFT", "RAN3": "DRAFT",
                    "RAN4": "DRAFT", "RAN5": "COMPLETE"}
    for wg, expected in draft_states.items():
        m = mods[wg]
        draft = m.decide([f"draft_MeetingReport_{wg}_100.docx"])
        final = m.decide([f"Final_MeetingReport_{wg}_100.docx"])
        check(f"{wg} 초안·확정본 상태 정책", draft["status"] == expected
              and final["status"] == "COMPLETE", f"초안 {draft['status']} · 확정본 {final['status']}")


def check_local_corpus(mods) -> None:
    # --- 상수를 코퍼스에서 다시 유도한다 -------------------------------------
    for wg in WGS:
        m = mods[wg]
        both = draft_only = published_only = 0
        for meeting in meetings(wg, "source"):
            ranks = {m.classify(p) for p, _ in m.walk_report_files(meeting)} - {None}
            if not ranks:
                continue
            has_draft = m.RANK_DRAFT in ranks
            has_pub = bool(ranks & {m.RANK_PUBLISHED, m.RANK_FINAL})
            both += has_draft and has_pub
            draft_only += has_draft and not has_pub
            published_only += has_pub and not has_draft
        if both == draft_only == published_only == 0:
            check(f"{wg} DRAFT_IS_A_STATE 재유도", False, "source 코퍼스가 비어 있어 잴 수 없습니다")
            continue
        # 상수는 **초안밖에 없는 회의**에서만 작용한다(`decide()` — 둘 다 가진
        # 회의는 발행본이 순위에서 이겨 이 분기에 닿지 않는다). 그러므로 "둘 다
        # 갖는 일이 있는가"로 유도하면 상수가 건드리지도 않는 모집단을 재는 셈이고,
        # 반례 한 건에 WG 전체 정책이 뒤집힌다. 묻는 것은 상례다 — 발행본 이름으로
        # 나오는 회의가 초안만 있는 회의보다 많은가.
        derived = (both + published_only) > draft_only
        check(f"{wg} DRAFT_IS_A_STATE 재유도 = {derived}",
              derived == m.DRAFT_IS_A_STATE,
              (f"코퍼스: 둘 다 {both} · 초안만 {draft_only} · 발행본만 {published_only} "
               f"→ 발행본 쪽 {both + published_only} : 초안만 {draft_only} "
               f"→ {derived} 인데 모듈은 {m.DRAFT_IS_A_STATE} 입니다. "
               f"3GPP 관행이 바뀌었다면 상수와 그 근거표를 함께 고치십시오."))

    # --- 코퍼스 전량 판정 ---------------------------------------------------
    for wg in WGS:
        m = mods[wg]
        for slot in ("source", "derived"):
            found = collections.Counter()
            unknown_samples = []
            targets = meetings(wg, slot)
            if not targets:
                check(f"{wg}/{slot} 코퍼스 입력", False, "회의 폴더가 없어 실측할 수 없습니다")
                continue
            for meeting in targets:
                entries = m.walk_report_files(meeting)
                verdict = m.decide([e[0] for e in entries], [e[1] for e in entries])
                found[verdict["status"]] += 1
                if verdict["status"] == "UNRECOGNIZED" and len(unknown_samples) < 3:
                    unknown_samples.append(f"{meeting.name}: {verdict['reason'][:120]}")
            check(f"{wg}/{slot} 알아보지 못하는 이름 0",
                  found["UNRECOGNIZED"] == 0,
                  " | ".join(unknown_samples))
            if slot == "derived":
                located = found["COMPLETE"] + found["DRAFT"]
                check(f"{wg}/derived 회의록을 찾은 회의 {located} ≥ 수리 전 {BEFORE_REPAIR_FOUND[wg]}",
                      located >= BEFORE_REPAIR_FOUND[wg],
                      f"회의 {len(targets)}건 중 {located}건 — 되돌아갔습니다")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--audit-local", action="store_true",
                        help="합성 회귀에 더해 기존 다섯 WG의 source·derived 코퍼스를 감사한다. 누락은 실패한다")
    args = parser.parse_args()
    RESULTS.clear()
    mods = {wg: load(wg) for wg in WGS}
    check_synthetic(mods)
    if args.audit_local:
        check_local_corpus(mods)
    print("검사 범위: 합성 회귀 + 기존 로컬 코퍼스 감사" if args.audit_local
          else "검사 범위: 합성 회귀 (코퍼스 실측 감사는 --audit-local로 별도 실행)")
    print()
    for label, ok, detail in RESULTS:
        print(f"  {'✅' if ok else '❌'} {label}" + (f" — {detail}" if not ok and detail else ""))

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 통과")
    return 1 if failed or not RESULTS else 0


if __name__ == "__main__":
    sys.exit(main())
