#!/usr/bin/env python3
"""회의록 입력의 원본 신원과 회의 소속을 검사한다.

입력은 `ontology/input/.../{WG}/Final_Report/Final_Report_{WG}-{label}.docx`다.
입력 파일명 자체를 판정 근거로 쓰지 않고, 해당 회의의 회의록 폴더와 다른 회의의
`Docs/`에서 파일 전체의 MD5가 일치하는 원본 후보를 찾는다. 전체 파일이 일치하지
않으면 DOCX의 `word/document.xml` MD5를 비교한다. 이 비교는 포장 메타데이터가
다른 파일의 동일 본문을 찾는 보조 기준이다.

원본 후보의 이름은 Phase-10 `minutes_recognizer`의 기존 분류 규칙으로 판정한다.
초안·게시·발행 등급은 회의록으로 인정하고, 회의록이 아닌 것으로 분류된 후보는
위반으로 기록한다. 두 위치에서 원본을 찾지 못한 파일은 판정불가로 따로 집계한다.

회의 소속은 본문이 인용한 TDoc과 대상 회의의 TDoc 집합을 비교한다. 측정한
`tdoc_coverage`가 `COVERAGE_MIN`보다 낮으면 위반이며, 분모가 없거나 문서를 열지
못했거나 회의 폴더를 유일하게 선택하지 못하면 미측정으로 별도 기록한다.

입력에 대응하는 회의 경로를 찾지 못하거나, 전체 WG에서 검사한 입력이 0개이면
실패한다. WG마다 이름이 같은 Phase-10 모듈을 사용하므로 WG별 검사는 자식
프로세스로 분리한다.

사용:
    python3 check_promoted_report_identity.py
    python3 check_promoted_report_identity.py --wg RAN4  # 내부용 WG 자식 실행
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_ROOT = next(
    p for p in Path(__file__).resolve().parents if (p / ".git").exists()
)

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

#: 현재 RAN의 Phase 산출물을 검사한다. 다른 TSG를 지원하면 이 선언을 확장한다.
#: WG 목록과 경로는 axis 레지스트리에서 얻는다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))


def corpus_meetings(wg):
    return axis.tree_path("corpus", wg=wg, doc_type="meetings")


def input_meetings(wg):
    return axis.tree_path("ontology_input", wg=wg, doc_type="meetings")


def wg_scripts(wg):
    return axis.tree_path("scripts", wg=wg)
RESULT_MARK = "##RESULT##"

# classify가 회의록 등급을 부여하지 않은 이름은 0으로 분류한다.
# 파이프라인의 `_reports_below_best` 가 쓰는 값과 같게 둔다.
RANK_NOT_MINUTES = 0
RANK_NAME = {0: "회의록아님", 1: "초안", 2: "게시", 3: "발행"}


def digest(path: Path) -> str | None:
    h = hashlib.md5()
    try:
        with path.open("rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
    except OSError:
        return None
    return h.hexdigest()


# 정본형 `RAN1#104`의 첫 숫자는 WG 번호이므로 회의 번호로 사용하지 않는다.
# 회의 번호는 `#` 뒤에서 읽고(`#` 이 없는 라벨은 맨 앞), bis 표시(`b`·`bis`)는 다른
# 회의를 구분하므로 비교 키에 유지한다. 그 밖의 표기 접미사(`104-M`의 `m`)는 제거한다.
_MEETING_KEY_RE = re.compile(r"(?:#|^)(\d+)(bis|b)?", re.IGNORECASE)


def _meeting_key(text: str) -> str:
    """회의 번호와 bis 표시를 추출해 후보 검색 키로 사용한다."""
    m = _MEETING_KEY_RE.search(text or "")
    if not m:
        return ""
    return m.group(1) + ("bis" if m.group(2) else "")


def body_digest(path: Path) -> str | None:
    """DOCX의 word/document.xml MD5를 반환하며 읽기 실패 시 None을 반환한다.

    ZIP 포장 메타데이터가 달라 전체 파일 해시가 다른 경우에도 동일 본문을 비교한다.
    본문 바이트까지 달라진 변환의 동일성은 이 값만으로 판단할 수 없다.
    """
    try:
        with zipfile.ZipFile(path) as z:
            return hashlib.md5(z.read("word/document.xml")).hexdigest()
    except (OSError, zipfile.BadZipFile, KeyError):
        return None


def rank_of(mr, raw: str) -> int:
    """파일명 분류 등급을 반환하며 분류하지 못한 이름은 0으로 처리한다."""
    rank = mr.classify(raw)
    return RANK_NOT_MINUTES if rank is None else rank


def best_match(mr, candidates, want_raw: str, want_body: str | None) -> int | None:
    """MD5가 일치하는 후보의 파일명 분류 등급 중 가장 높은 값을 반환한다.

    전체 파일 MD5를 먼저 비교하고 일치 후보가 없을 때 본문 XML MD5를 비교한다.
    본문 일치는 해당 XML 바이트에 대한 비교이며 원본 생성 이력 전체를 증명하지 않는다.
    """
    docx = [c for c in candidates if Path(c).suffix.lower() == ".docx"]
    found: int | None = None
    for raw in docx:
        if digest(Path(raw)) == want_raw:
            r = rank_of(mr, raw)
            found = r if found is None else max(found, r)
    if found is not None or want_body is None:
        return found
    for raw in docx:
        if body_digest(Path(raw)) == want_body:
            r = rank_of(mr, raw)
            found = r if found is None else max(found, r)
    return found


def _has_digest(mr, meeting_dir: Path, want: str) -> bool:
    """이 회의 폴더의 회의록 후보 가운데 같은 바이트가 있는가."""
    for raw, _depth in mr.walk_report_files(meeting_dir):
        if Path(raw).suffix.lower() == ".docx" and digest(Path(raw)) == want:
            return True
    return False


def load_wg_modules(wg: str):
    """선택 WG의 Phase-10 모듈을 import하고 기존 core 모듈 캐시를 제거한다."""
    core = wg_scripts(wg) / "phase-10"
    sys.path.insert(0, str(core))
    for name in [m for m in sys.modules if m == "core" or m.startswith("core.")]:
        del sys.modules[name]
    from core import config_loader, minutes_recognizer  # noqa: E402

    return config_loader, minutes_recognizer


def run_wg(wg: str) -> dict:
    config_loader, mr = load_wg_modules(wg)
    normalize = config_loader.normalize_meeting_id

    promoted_dir = input_meetings(wg) / "Final_Report"
    derived_dir = corpus_meetings(wg) / "derived"
    if not promoted_dir.is_dir():
        return {"ready": False, "why": f"승격 자리가 없다: {promoted_dir}"}
    if not derived_dir.is_dir():
        return {"ready": False, "why": f"코퍼스 자리가 없다: {derived_dir}"}

    # 회의 폴더명과 입력 라벨을 같은 회의 식별자로 정규화해 비교한다.
    canon: dict[str, Path] = {}
    canon_count: dict[str, int] = {}
    by_number: dict[str, list[Path]] = {}
    for d in derived_dir.iterdir():
        if not d.is_dir():
            continue
        ident = normalize(d.name, wg)
        canon.setdefault(ident, d)
        canon_count[ident] = canon_count.get(ident, 0) + 1
        digits = _meeting_key(ident)
        if digits:
            by_number.setdefault(digits, []).append(d)

    prefix = f"Final_Report_{wg}-"
    verdicts: dict[str, list[str]] = {"회의록아님": [], "초안": [], "게시": [], "발행": []}
    unjudged: list[str] = []
    unresolved: list[str] = []
    widened_labels: list[str] = []
    not_ours: list[str] = []
    unmeasured: list[str] = []
    folded_seats: list[str] = []
    total = 0

    for f in sorted(promoted_dir.glob("*.docx")):
        if not f.name.startswith(prefix):
            continue
        total += 1
        label = f.stem[len(prefix):]
        ident = normalize(label, wg)
        meeting_dir = canon.get(ident)
        want = digest(f)
        if want is None:
            unresolved.append(label)
            continue
        # 입력 라벨과 폴더의 정규화 결과가 다르면 같은 회의 번호의 폴더를 탐색한다.
        # 예: 104-M과 TSGR3_104. 후보 채택에는 전체 파일 MD5 일치를 요구한다.
        # 번호 후보는 있지만 일치 파일이 없으면 원본 판정불가로 따로 기록한다.
        widened = False
        if meeting_dir is None:
            for cand in by_number.get(_meeting_key(ident) or _meeting_key(label), []):
                if _has_digest(mr, cand, want):
                    meeting_dir, widened = cand, True
                    break
        if meeting_dir is None:
            if by_number.get(_meeting_key(ident) or _meeting_key(label)):
                unjudged.append(label)
            else:
                unresolved.append(label)
            continue
        if widened:
            widened_labels.append(f"{label}→{meeting_dir.name}")

        want_body = body_digest(f)

        # ① 이 회의의 회의록 폴더.
        found = best_match(
            mr, [raw for raw, _d in mr.walk_report_files(meeting_dir)], want, want_body
        )

        # ② 다른 회의의 Docs에 TDoc으로 제출된 후보. 파이프라인과 같은 선택 함수를 쓴다.
        if found is None:
            found = best_match(
                mr,
                mr.find_submitted_candidates(derived_dir, label, [".docx"]),
                want,
                want_body,
            )

        if found is None:
            unjudged.append(label)
        else:
            verdicts[RANK_NAME[found]].append(label)

        # 회의록 등급과 대상 회의 소속을 별도로 검사한다. 다른 회의의 회의록도
        # 제출 문서에 포함될 수 있으므로 선택자와 같은 tdoc_coverage를 사용한다.
        # 문서 열기나 분모 확인에 실패하면 위반 대신 미측정으로 기록한다.
        if canon_count.get(ident, 0) > 1 and not widened:
            # 두 폴더가 같은 이름으로 정규화되면 비교할 Docs 폴더가 유일하지 않다.
            folded_seats.append(label)
        else:
            covered = mr.tdoc_coverage(f, meeting_dir / "Docs")
            if covered is None:
                unmeasured.append(label)
            elif covered < mr.COVERAGE_MIN:
                not_ours.append(f"{label}({covered:.0f}%)")

    return {
        "ready": True,
        "total": total,
        "verdicts": verdicts,
        "unjudged": sorted(unjudged),
        "unresolved": sorted(unresolved),
        "widened": sorted(widened_labels),
        "not_ours": sorted(not_ours),
        "unmeasured": sorted(unmeasured),
        "folded_seats": sorted(folded_seats),
    }


def report(wg: str, data: dict) -> None:
    if not data.get("ready"):
        print(f"[{wg}] 판정 대상 아님 — {data.get('why', '')}")
        return
    v = data["verdicts"]
    print(
        f"[{wg}] 승격본 {data['total']} · 발행 {len(v['발행'])} · 게시 {len(v['게시'])} · "
        f"초안 {len(v['초안'])} · 회의록아님 {len(v['회의록아님'])} · "
        f"판정불가 {len(data['unjudged'])} · 경로미해결 {len(data['unresolved'])} · "
        f"남의회의 {len(data.get('not_ours', []))} · "
        f"소속못잼 {len(data.get('unmeasured', []))} · "
        f"접힌자리 {len(data.get('folded_seats', []))}"
    )
    if data.get("not_ours"):
        print(f"   🔴 이 회의의 TDoc 을 거의 덮지 않는다 — 남의 회의 보고서가 이 이름을 "
              f"이고 있다: {' '.join(data['not_ours'])}")
    if data.get("folded_seats"):
        print(f"   · 두 폴더가 한 이름으로 접혀 분모를 고르지 못해 소속을 묻지 않았다: "
              f"{' '.join(data['folded_seats'])}")
    if v["회의록아님"]:
        print(f"   🔴 회의록이 아닌 문서가 최종 회의록의 이름을 이고 있다: "
              f"{' '.join(v['회의록아님'])}")
    if data["unjudged"]:
        print(f"   ⚠ 원본 바이트를 두 자리 어디에서도 찾지 못했다(표지, 실패 아님): "
              f"{' '.join(data['unjudged'])}")
    if data.get("widened"):
        print(f"   · 이름 방언이 접히지 않아 숫자열로 좁혀 바이트로 확인했다: "
              f"{' '.join(data['widened'])}")
    if data["unresolved"]:
        print(f"   🔴 승격본의 회의 폴더를 풀지 못했다: {' '.join(data['unresolved'])}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", help="한 WG 만 판정한다(내부용 자식 프로세스)")
    args = ap.parse_args()

    if args.wg:
        data = run_wg(args.wg)
        report(args.wg, data)
        print(RESULT_MARK + json.dumps(data, ensure_ascii=False))
        return 0

    bad = 0
    total = 0
    unjudged = 0
    unmeasured = 0
    for wg in WGS:
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--wg", wg],
            capture_output=True,
            text=True,
        )
        data: dict = {}
        for line in proc.stdout.splitlines():
            if line.startswith(RESULT_MARK):
                data = json.loads(line[len(RESULT_MARK):])
            else:
                print(line)
        if proc.returncode != 0 or not data:
            print(f"🔴 [{wg}] 판정 자체가 실패했다\n{proc.stderr[-800:]}")
            return 1
        if not data.get("ready"):
            continue
        total += data["total"]
        unjudged += len(data["unjudged"])
        unmeasured += len(data.get("unmeasured", [])) + len(data.get("folded_seats", []))
        bad += (len(data["verdicts"]["회의록아님"]) + len(data["unresolved"])
                + len(data.get("not_ours", [])))

    if total == 0:
        print("🔴 다섯 WG 를 통틀어 조사한 승격본이 0 건이다 — 위반 0 이 아니라 검사가 "
              "아무것도 보지 않았다는 뜻이다.")
        return 1
    print(f"\n조사한 승격본 {total} · 판정불가 {unjudged} · 소속미측정 {unmeasured} · "
          f"어긋남 {bad}")
    if bad:
        print("🔴 승격본의 이름이 단언하는 것을 내용이 부정한다.")
        return 1
    print(f"✅ 조사한 {total}개 승격본 중 측정 가능한 항목의 신원 위반 0건. "
          f"원본 판정불가 {unjudged}건 · 소속미측정 {unmeasured}건은 별도로 기록했다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
