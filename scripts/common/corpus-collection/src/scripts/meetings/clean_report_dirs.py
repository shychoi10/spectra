#!/usr/bin/env python3
"""clean_report_dirs.py — 회의 보고서 분류와 확정된 구버전 정리.

Spec: scripts/common/corpus-collection/docs/cleanup-guide.md §6c.
Ontology: 없음. Cycle: 없음. LLM 호출: 없음.
배경: 파일명으로 최신본을 확정할 수 있는 경우에만 초안을 줄인다.

규칙 4: <meeting>/Report/ 에는 **최종 회의록만, 미팅당 1개**(또는 서로 다른 정식 보고서).
draft/skeleton(옛 이력), 의장노트/CC노트/email-approval(미팅 중 작업물)은 보유하지 않는다.
FTP Report/ 폴더를 통째로 받으면 이들이 섞여 들어오므로, 수집 후/정기적으로 이 스크립트로 강제한다.

분류 (파일명 기준, Report/ 내 모든 파일 — zip뿐 아니라 docx 등 포함):
  FINAL    : approved | _v100/_v200 | auto(generated)?report | (report|minutes 포함, draft/skeleton/interim 아님)
  DRAFT    : draft | skeleton
  INTERIM  : chairman/chairs notes | "notes of"·CC#N(컨퍼런스콜 노트) | conf call | email_approval
  LIST     : participant(list) | tdoc_list | doc_list   (비대상 — 기본 삭제, --keep-lists로 보존; 절대 규칙 4의 Tdoclist 비대상과 일치)
  OTHER    : 그 외 (서로 다른 정식 보고서 등 — 보존)

정리 정책 (per Report dir):
  - FINAL(또는 OTHER 정식 보고서)이 있으면 → DRAFT·INTERIM 전부 삭제, FINAL/OTHER 보존.
  - FINAL 없고 DRAFT만 → 최신 DRAFT 1개만 유지(파일명 날짜/버전, mtime 금지), 나머지 DRAFT·SKELETON·INTERIM 삭제.
  - INTERIM만(FINAL·DRAFT 없음) → 전부 보존(유일 기록, 예: 정식보고서 없는 긴급 e-meeting).
  - 날짜-리비전 충돌이나 최신 순위 동률은 모든 초안을 보존하고 보류로 표시.
  - 어떤 Report dir도 0개로 비우지 않는다.

사용:
  python3 src/scripts/meetings/clean_report_dirs.py            # dry-run (기본)
  python3 src/scripts/meetings/clean_report_dirs.py --apply    # 실제 삭제 (삭제 경로 기록)
  python3 src/scripts/meetings/clean_report_dirs.py --apply --keep-lists   # 부수 목록 보존
"""
import argparse, os, re, glob, time
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[3]
MEETINGS = WORKSPACE / "data" / "data_raw" / "meetings"
LOGDIR = WORKSPACE / "logs" / "audit"

DRAFT = re.compile(r'draft|skeleton', re.I)
INTERIM = re.compile(r'chair.?man|chair.?s|chair.?note|cc#?\s*\d|notes\s*of|conf.?call|email_approval', re.I)
FINAL = re.compile(r'approved|_v[12]\d\d|auto.?(generated.?)?report', re.I)
REPORTW = re.compile(r'report|minutes', re.I)
LIST = re.compile(r'participant|part.?list|tdoc[_ ]?list|doc[_ ]?list|delegate|roster', re.I)
MONTHS = {m: i for i, m in enumerate(
    ['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'], 1)}


def classify(fn):
    s = fn.lower()
    if LIST.search(s):
        return 'list'
    if INTERIM.search(s):
        return 'interim'
    if DRAFT.search(s):
        return 'draft'
    if FINAL.search(s) or REPORTW.search(s):
        return 'final'
    return 'other'


def vkey(fn):
    """파일명 날짜/버전 토큰으로 recency 키 (mtime 금지)."""
    s = fn.lower()
    iso = re.search(r'(20\d{2})[-_](\d{2})[-_](\d{2})', s)
    iso_d = (int(iso.group(1)), int(iso.group(2)), int(iso.group(3))) if iso else (0, 0, 0)
    yymd = (0, 0, 0)
    for m in re.finditer(r'(?<![\d-])(\d{2})(\d{2})(\d{2})(?!\d)', s):
        yy, mm, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 9 <= yy <= 40 and 1 <= mm <= 12 and 1 <= dd <= 31:
            yymd = max(yymd, (2000 + yy, mm, dd))
    md = (0, 0)
    mn = re.search(r'(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-_ ]?(\d{1,2})?', s)
    if mn:
        md = (MONTHS[mn.group(1)], int(mn.group(2)) if mn.group(2) else 0)
    v = re.search(r'_v\s*(\d{1,3})', s)
    r = re.search(r'_r(?:ev)?\s*(\d{1,2})(?![0-9])', s)
    return (iso_d, yymd, md, int(v.group(1)) if v else 0, int(r.group(1)) if r else 0)


def rnum(fn):
    r = re.search(r'_r(?:ev)?\s*(\d{1,2})(?![0-9])', fn.lower())
    return int(r.group(1)) if r else 0


def plan_dir(zips, drop_lists):
    """반환: (keep set, delete list, deferred list)"""
    cls = {f: classify(f) for f in zips}
    finals = [f for f in zips if cls[f] in ('final', 'other')]
    drafts = [f for f in zips if cls[f] == 'draft']
    interim = [f for f in zips if cls[f] == 'interim']
    lists = [f for f in zips if cls[f] == 'list']
    delete, deferred = [], []

    if finals:
        # 최종/정식 보고서 보존, draft·interim 삭제
        keep = set(finals)
        delete += drafts + interim
        keep |= set([] if drop_lists else lists)
        if drop_lists:
            delete += lists
    elif drafts:
        # 최신 draft 1개만 (충돌 보류)
        ranked = sorted(drafts, key=vkey)
        best = ranked[-1]
        rest = ranked[:-1]
        conflict = any(rnum(o) > vkey(best)[4] for o in rest)
        tied = any(vkey(other) == vkey(best) for other in rest)
        if conflict or tied:
            # 충돌 당사자가 정렬상 세 번째 이하일 수 있다. 확정 못 한 초안은 모두 보존.
            deferred += ranked
            delete += interim
            keep = set(drafts) | set([] if drop_lists else lists)
        else:
            keep = {best} | set([] if drop_lists else lists)
            delete += rest + interim
        if drop_lists:
            delete += lists
    else:
        # interim만 (유일 기록) → 전부 보존
        keep = set(zips)
    # 안전: keep 비면 전체 보존
    if not keep:
        keep = set(zips); delete = []
    return keep, list(dict.fromkeys(delete)), deferred


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="실제 삭제 (기본 dry-run)")
    ap.add_argument("--keep-lists", action="store_true",
                    help="ParticipantList/TDoc_List 등 부수목록 보존 (기본은 절대규칙4에 따라 삭제)")
    args = ap.parse_args()
    drop_lists = not args.keep_lists

    from collections import defaultdict
    dd = defaultdict(list)
    for z in glob.glob(str(MEETINGS / "**" / "Report" / "*"), recursive=True):
        if os.path.isfile(z):
            dd[os.path.dirname(z)].append(os.path.basename(z))

    total_del = total_def = dirs_touched = 0
    logf = None
    for d, fs in dd.items():
        if len(fs) <= 1:
            continue
        keep, delete, deferred = plan_dir(fs, drop_lists)
        if not delete and not deferred:
            continue
        dirs_touched += 1
        total_del += len(delete)
        total_def += len(deferred)
        rel = d.replace(str(MEETINGS) + "/", "")
        print(f"{rel}")
        print(f"   KEEP: {sorted(keep)}")
        print(f"   DEL ({len(delete)}): {delete}")
        if deferred:
            print(f"   DEFER(충돌): {deferred}")
        if args.apply and delete:
            if logf is None:
                LOGDIR.mkdir(parents=True, exist_ok=True)
                logf = open(LOGDIR / f"cleaned_report_dirs_{time.strftime('%Y%m%d_%H%M%S')}.txt", "w")
            for f in delete:
                fp = os.path.join(d, f)
                if os.path.exists(fp):
                    logf.write(fp + "\n")
                    os.remove(fp)
            assert os.listdir(d), f"빈 Report! {d}"
    if logf:
        logf.close()
    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"\n[{mode}] 정리 대상 dir: {dirs_touched}, 삭제: {total_del}, 보류(충돌): {total_def}")


if __name__ == "__main__":
    main()
