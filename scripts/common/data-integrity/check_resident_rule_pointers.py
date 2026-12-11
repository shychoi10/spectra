#!/usr/bin/env python3
"""공통 실행 규칙의 참조 파일·절 번호·읽기 조건을 검사한다.

기본 정본은 AGENTS.md이며, 해당 파일이 없는 저장소에서는 CLAUDE.md 본문을 사용한다.
CLAUDE.md가 @AGENTS.md를 가져오는 시작 파일이면 같은 정본을 검사한다. import는
해당 파일의 디렉터리 기준으로 해석하며, 누락·순환·저장소 밖 이동을 거절한다.

검사 조건
---------
1. 파일 참조가 존재하며 파일명만 쓴 참조는 저장소 안의 한 파일로 결정된다.
2. `경로` §절로 지정한 문서에 해당 절 식별자가 있다.
3. 상세 문서를 읽는 조항은 읽기 조건을 목적지 경로보다 먼저 설명한다.
4. 공통 규칙과 상세 문서에 동일한 문장을 중복 작성하지 않는다. 제목과 Markdown
   표 구분선은 문장 중복 비교에서 제외한다.
5. 상세 문서는 자신을 참조하는 공통 규칙 파일을 역참조한다.
6. 상세 문서 읽기 조항을 하나도 확인하지 못하면 검사 실패로 처리한다.

에이전트가 실제 작업 중 문서를 열었는지는 이 정적 검사에서 측정하지 않는다.

검출 대상
---------
- DANGLING          : 실재하지 않는 경로 참조
- AMBIGUOUS         : 저장소 안에서 두 곳 이상으로 풀리는 맨이름
- MISSING_DEST      : 목적지 파일에 지목한 절 식별자가 없음
- COND_AFTER_PATH   : 접힌 조항에서 로드 조건이 목적지 경로보다 뒤
- VERBATIM_DUP      : 상주본과 SoT 에 같은 문장 두 벌
- NO_BACKREF        : 전문을 받은 SoT 가 상주본을 되가리키지 않음
- ORPHAN_TRIGGER    : 로드 지시가 있는데 목적지를 지목하지 않는 조항
- NO_FOLDED_CLAUSE  : 접힌 조항 파싱 0건(검사 대상 소멸)
- GIT_OBSERVATION_FAILED : 저장소의 추적·ignore 상태를 조회하지 못함
- RESIDENT_INPUT_FAILED : 정본 선택·import 해석·입력 읽기 실패

사용:
    python3 scripts/common/data-integrity/check_resident_rule_pointers.py
    python3 scripts/common/data-integrity/check_resident_rule_pointers.py --verbose
    python3 scripts/common/data-integrity/check_resident_rule_pointers.py \
        --resident <파일> --root <루트>      # 반증 픽스처 주입용

LLM 호출: 0건
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 저장소 안에서 이름을 풀 때 훑는 자리. logs/ 는 일부러 뺀다 — 거기 놓인 사본은
# 그 시점을 보존한 기록물이지 주소가 아니다(§5.6 ③ 과 같은 이유).
SEARCH_ROOTS = ("docs", "scripts", ".claude")
SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv"}

# 부류 이름 — 특정 파일이 아니라 "케이스마다 한 벌 있는 산출물"을 가리킨다.
# 여러 벌인 것이 결함이 아니라 설계이므로 모호성 계산에서 뺀다.
ARTIFACT_CLASS_NAMES = {
    "01_spectra_answer.md",
    "retrieval_log.json",
}
# memory 는 저장소 밖(~/.claude/.../memory)이라 리포 안에서 풀리지 않는 것이 정상.
MEMORY_NAME_PREFIXES = (
    "feedback_", "lesson_", "handoff_", "project_", "critical_",
    "env_", "infra_", "user_", "finding_", "rootcause_", "session_",
)

# 로드 조건 표지 — "언제 열어야 하는가"를 말하는 고정 어휘. 목록을 여기 두는 이유는
# 검사가 자연어 추론을 하지 않게 하기 위해서다. 새 표현을 쓰려면 여기 등재한다.
LOAD_CONDITION_MARKERS = (
    "진입 시", "진입할 때", "세션 진입", "들어갈 때",
    "합성 전", "합성하기 전", "합성 직전",
    "audit 시", "감사 시", "검수 시",
    "on-demand", "필요 시", "필요할 때",
    "착수 전", "착수 시", "작성 전", "적기 전",
    "작업 시", "작업할 때", "정리 시",
)
LOAD_VERBS = ("로드", "on-demand")
READ_VERBS = ("읽습니다", "읽는다")


def has_load_directive(text: str) -> bool:
    """로드 지시를 찾으며 다운로드·업로드 등의 다른 단어는 제외한다."""
    return any(re.search(r"(?<!\w)" + re.escape(verb), text) for verb in LOAD_VERBS)

# 백틱 안의 공백 없는 토큰 중 파일 확장자로 끝나는 것. 문자 클래스를 ASCII 로
# 좁히면 게이트가 못 읽는 문법으로 적힌 참조는 검사된 적이 없는 채로 남는다 —
# 부재가 아니라 사각지대인데 리포트에서는 둘이 같아 보인다.
PATH_TOKEN = re.compile(r"`([^`\s]+\.(?:md|py|yaml|yml|json|ttl))`")
# `경로` §절 — 이 조항의 정본이 저 파일 저 절에 있다는 지목.
DEST_PAIR = re.compile(
    r"`([^`\s]+\.(?:md|yaml|yml))`\s*\**\s*(§\s?[0-9][0-9.]*[a-z]?(?:~[a-z0-9.]+)?)"
)


def is_template(name: str) -> bool:
    return any(ch in name for ch in "{}*")


def is_exempt_name(name: str) -> tuple[bool, str]:
    if name in ARTIFACT_CLASS_NAMES:
        return True, "산출물 부류 이름"
    if name.startswith(MEMORY_NAME_PREFIXES):
        return True, "memory(저장소 밖)"
    return False, ""


def index_names(root: Path) -> dict[str, list[str]]:
    """루트 파일과 SEARCH_ROOTS 아래 파일의 이름을 상대경로 목록으로 만든다."""
    idx: dict[str, list[str]] = {}
    for path in root.iterdir():
        if path.is_file():
            idx.setdefault(path.name, []).append(path.name)
    for top in SEARCH_ROOTS:
        base = root / top
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fn in filenames:
                idx.setdefault(fn, []).append(
                    str(Path(dirpath).joinpath(fn).relative_to(root))
                )
    return idx


def split_clauses(text: str) -> list[tuple[str, str]]:
    """규칙 본문을 §번호 제목과 `**N.M` 조항으로 나눈다."""
    units: list[tuple[str, list[str]]] = []
    key, buf = "머리말", []
    for ln in text.splitlines():
        m_sec = re.match(r"^#{1,6}\s*§(\d+)\.", ln)
        m_cl = re.match(r"^\*\*(\d+\.\d+)", ln)
        if m_sec or m_cl:
            units.append((key, buf))
            key = f"§{m_sec.group(1)}" if m_sec else m_cl.group(1)
            buf = []
        buf.append(ln)
    units.append((key, buf))
    return [(k, "\n".join(b)) for k, b in units if "\n".join(b).strip()]


def resolve_resident(resident: Path, root: Path) -> Path:
    """단독 import 시작 파일을 따라 실제 규칙 파일을 선택한다.

    번호가 있는 규칙 본문은 그대로 검사한다. import만 있는 시작 파일에 대해
    상대경로·누락·순환을 확인하며, 심볼릭 링크를 통한 루트 밖 이동도 거절한다.
    """
    root = root.resolve()
    seen: set[Path] = set()
    while True:
        current = resident.resolve()
        if not current.is_relative_to(root):
            raise ValueError(f"규칙 import가 저장소 밖을 가리킵니다: {resident}")
        if current in seen:
            raise ValueError(f"규칙 import가 순환합니다: {current.relative_to(root)}")
        seen.add(current)
        if not current.is_file():
            raise ValueError(f"규칙 파일이 없습니다: {current.relative_to(root)}")
        text = current.read_text(encoding="utf-8")
        imports = re.findall(r"(?m)^[ \t]*@([^\s]+\.md)[ \t]*$", text)
        if not imports or any(key != "머리말" for key, _body in split_clauses(text)):
            return current
        if len(imports) != 1:
            raise ValueError("규칙 시작 파일에는 단독 import 한 개가 필요합니다")
        resident = current.parent / imports[0]


def resolve(name: str, root: Path, idx: dict[str, list[str]]) -> Path | None:
    """참조 이름을 실제 파일 한 곳으로 푼다. 못 풀면 None(검사 1 이 말한다)."""
    if "/" in name:
        return root / name
    cands = idx.get(Path(name).name, [])
    return (root / cands[0]) if len(cands) == 1 else None


def section_number(sec: str) -> str:
    """`§2.1.` / `§0.8a~d` 같은 지목에서 대조할 절 번호만 남긴다."""
    return re.sub(r"\s", "", sec).lstrip("§").split("~")[0].rstrip(".")


def has_section(text: str, num: str) -> bool:
    """목적지가 그 절을 실제로 담고 있는가.

    표기 관례가 두 가지다 — 규칙서는 `# §3.` 처럼 §를 달고, standards 문서는
    `## 5. 약어 규칙` 처럼 번호만 단다. 한 쪽만 보면 멀쩡한 참조가 부재로 보인다.
    """
    esc = re.escape(num)
    if re.search(rf"§\s?{esc}(?![0-9])", text):
        return True
    return bool(re.search(rf"(?m)^#{{1,6}}\s*{esc}(?![0-9])", text))


def sentences(text: str) -> list[str]:
    """표제·표 구분선을 뺀 문장 목록(정규화). 제외 근거는 불변식 4."""
    out = []
    for ln in text.splitlines():
        if ln.lstrip().startswith("#"):
            continue
        row = ln.strip()
        if "|" in row:
            cells = row.removeprefix("|").removesuffix("|").split("|")
            if all(re.fullmatch(r"[ \t]*:?-+:?[ \t]*", cell) for cell in cells):
                continue
        stripped = re.sub(r"[*>`]", " ", ln)
        for s in re.split(r"(?<=\.)\s+", stripped):
            s = re.sub(r"\s+", " ", s).strip(" -—·")
            if s:
                out.append(s)
    return out


def _ancestors(rel: str) -> set[str]:
    parts = rel.split("/")
    return {"/".join(parts[:i]) for i in range(1, len(parts))}


def tracked_paths(root: Path) -> set[str] | None:
    """git 추적 경로. .git 표지가 없는 독립 트리는 추적 검사를 생략한다."""
    if not os.path.lexists(root / ".git"):
        return None
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"],
                             capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ValueError(f"git 추적 경로 조회 실패: {exc}") from exc
    try:
        return {x.decode("utf-8") for x in out.split(b"\0") if x}
    except UnicodeError as exc:
        raise ValueError("git 추적 경로 응답 인코딩 오류") from exc


def ignored_paths(root: Path, names: list[str]) -> set[str]:
    """ignore 규칙에 걸리는 경로만 골라낸다(= 선언된 부재)."""
    if not names:
        return set()
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "check-ignore", "--stdin", "-z"],
            input=b"\0".join(n.encode("utf-8") for n in names),
            capture_output=True)
    except OSError as exc:
        raise ValueError(f"git ignore 조회 실패: {exc}") from exc
    if result.returncode not in (0, 1):
        raise ValueError(f"git ignore 조회 실패: exit {result.returncode}")
    try:
        return {x.decode("utf-8") for x in result.stdout.split(b"\0") if x}
    except UnicodeError as exc:
        raise ValueError("git ignore 응답 인코딩 오류") from exc


def audit(resident: Path, root: Path) -> tuple[list[tuple[str, str]], dict]:
    """(issues, stats) 반환. issues = [(code, message)]."""
    issues: list[tuple[str, str]] = []
    text = resident.read_text(encoding="utf-8")
    idx = index_names(root)

    # --- 검사 1. 참조 실재 + 맨이름 모호성 -------------------------------
    refs = sorted(set(PATH_TOKEN.findall(text)))
    checked_refs = 0
    for name in refs:
        if is_template(name):
            continue
        exempt, _ = is_exempt_name(Path(name).name)
        if "/" in name:
            checked_refs += 1
            if not (root / name).exists():
                issues.append(("DANGLING", f"{name} — 실재하지 않는 경로"))
            continue
        if exempt:
            continue
        checked_refs += 1
        cands = idx.get(name, [])
        if not cands:
            issues.append(("DANGLING", f"{name} — 저장소 안에서 풀리지 않는 맨이름"))
        elif len(cands) > 1:
            issues.append((
                "AMBIGUOUS",
                f"{name} — {len(cands)}곳으로 풀림: " + " | ".join(sorted(cands)),
            ))

    # --- 검사 2. 목적지 절 실재 ------------------------------------------
    dest_pairs = DEST_PAIR.findall(text)
    for name, sec in dest_pairs:
        target = resolve(name, root, idx)
        if target is None or not target.exists():
            continue  # 검사 1 이 말한 자리 — 여기서 되풀이하지 않는다
        num = section_number(sec)
        if not has_section(target.read_text(encoding="utf-8"), num):
            issues.append((
                "MISSING_DEST",
                f"{name} 안에 {num} 없음 — 지목한 절이 목적지에 부재",
            ))

    # --- 검사 3. 접힌 조항의 조건절 선행 ---------------------------------
    exempt_paths = {n for n in refs if is_exempt_name(Path(n).name)[0]}
    folded: list[str] = []
    folded_sots: set[str] = set()
    for key, body in split_clauses(text):
        pairs = [m for m in DEST_PAIR.finditer(body)
                 if Path(m.group(1)).name not in exempt_paths]
        if not pairs:
            continue
        if not (has_load_directive(body) or any(v in body for v in READ_VERBS)):
            continue
        folded.append(key)
        folded_sots.update(m.group(1) for m in pairs)
        first_dest = min(m.start() for m in pairs)
        cond_positions = [match.start() for marker in LOAD_CONDITION_MARKERS
                          for match in re.finditer(re.escape(marker).replace(r"\ ", r"\s+"), body)]
        if not cond_positions:
            issues.append((
                "COND_AFTER_PATH",
                f"{key} — 접힌 조항인데 등재된 로드 조건 표지가 하나도 없음",
            ))
        elif min(cond_positions) > first_dest:
            near = body[max(0, first_dest - 30):first_dest + 60].replace("\n", " ")
            issues.append((
                "COND_AFTER_PATH",
                f"{key} — 조건 표지가 목적지 경로보다 뒤(경로 {first_dest} < 조건 "
                f"{min(cond_positions)}): …{near}…",
            ))

    if not folded:
        issues.append((
            "NO_FOLDED_CLAUSE",
            "접힌 조항 파싱 0건 — 검사 대상이 사라졌다(통과 아님)",
        ))

    # 로드 지시가 있는데 그 조항이 목적지를 들지 않으면 트리거가 가리키는 곳이 없다.
    # 계수를 리포트에 적어 두고 사람이 대조하기를 기대하는 대신, 지시 하나하나가
    # 접힌 조항 안에 있는지를 검사가 직접 묻는다 — 파싱이 깨지면 여기서 떨어진다.
    for key, body in split_clauses(text):
        if not has_load_directive(body):
            continue
        if key in folded:
            continue
        issues.append((
            "ORPHAN_TRIGGER",
            f"{key} — 로드 지시가 있는데 목적지 지목(`경로` §절)이 없음",
        ))

    # --- 검사 4·5. 두 벌 금지 + SoT 역참조 -------------------------------
    # 접힌 조항이 지목한 SoT 에만 적용한다. 접기 관계가 아닌 일반 상세 SoT 는
    # 정본을 넘겨받은 적이 없으므로 되가리킬 의무도 두 벌 위험도 없다.
    resident_sents = set(sentences(text))
    sot_checked = 0
    for name in sorted(folded_sots):
        target = resolve(name, root, idx)
        if target is None or not target.exists():
            continue
        sot_checked += 1
        sot_text = target.read_text(encoding="utf-8")
        dup = sorted(resident_sents & set(sentences(sot_text)))
        for s in dup:
            issues.append((
                "VERBATIM_DUP",
                f"{name} ↔ 상주본 동일 문장: {s[:80]}",
            ))
        if resident.name not in sot_text:
            issues.append((
                "NO_BACKREF",
                f"{name} — 전문을 받았는데 {resident.name} 을 되가리키지 않음",
            ))

    # --- 검사 6. 목적지가 git 추적 안에 있는가 ---------------------------
    # 이 검사기는 디스크를 훑지만 상주본은 git 으로 나간다. 두 모집단이 갈리면
    # 여기서 초록이 나도 클론한 사람 쪽에서는 링크가 끊긴다. ignore 규칙에 걸리는
    # 경로는 선언된 부재이므로 세지 않는다 — 세는 것은 "디스크에 있고 ignore 도
    # 안 됐는데 추적 밖"인 자리뿐이다.
    try:
        tracked = tracked_paths(root)
    except ValueError as exc:
        issues.append(("GIT_OBSERVATION_FAILED", str(exc)))
        tracked = None
    untracked_checked = 0
    if tracked is not None:
        tracked_dirs = {d for t in tracked for d in _ancestors(t)}
        candidates: list[str] = []
        for name in refs:
            if is_template(name):
                continue
            if "/" not in name and is_exempt_name(Path(name).name)[0]:
                continue
            target = resolve(name, root, idx)
            if target is None or not target.exists():
                continue
            rel = str(target.relative_to(root))
            untracked_checked += 1
            if rel in tracked or rel in tracked_dirs:
                continue
            candidates.append(rel)
        try:
            untracked = set(candidates) - ignored_paths(root, sorted(set(candidates)))
        except ValueError as exc:
            issues.append(("GIT_OBSERVATION_FAILED", str(exc)))
            untracked = set()
        for rel in sorted(untracked):
            issues.append((
                "UNTRACKED_DEST",
                f"{rel} — 디스크엔 있으나 git 추적 밖(ignore 규칙도 없음): "
                f"클론한 사람에게는 끊긴 링크",
            ))

    stats = {
        "refs": checked_refs,
        "dest_pairs": len(dest_pairs),
        "folded": folded,
        "sot_checked": sot_checked,
        "tracked_checked": untracked_checked,
        "bytes": len(text.encode("utf-8")),
    }
    return issues, stats


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--resident", default=None, help="공통 규칙 파일(기본 AGENTS.md, 없으면 CLAUDE.md)")
    ap.add_argument("--root", default=None, help="저장소 루트(기본 git 루트)")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    root = Path(args.root).resolve() if args.root else PROJECT_ROOT
    resident = Path(args.resident) if args.resident else root / (
        "AGENTS.md" if os.path.lexists(root / "AGENTS.md") else "CLAUDE.md")

    try:
        resident = resolve_resident(resident, root)
    except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
        print(f"[RESIDENT_INPUT_FAILED] 정본을 읽지 못했습니다: {exc}")
        return 1

    print("=" * 80)
    print(f"상주 규칙 포인터 검사 — {resident.relative_to(root) if resident.is_relative_to(root) else resident}")
    print("=" * 80)

    try:
        issues, stats = audit(resident, root)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"[RESIDENT_INPUT_FAILED] 규칙 참조를 읽지 못했습니다: {exc}")
        return 1

    print(f"\n상주본 {stats['bytes']:,} B / 파일 참조 {stats['refs']}건 검사 / "
          f"목적지 지목 {stats['dest_pairs']}건 / SoT {stats['sot_checked']}벌 대조 / "
          f"git 추적 대조 {stats['tracked_checked']}건")
    print(f"접힌 조항 {len(stats['folded'])}개: {', '.join(stats['folded']) or '(없음)'}")

    if args.verbose:
        for code, msg in issues:
            print(f"  [{code}] {msg}")

    if issues:
        by_code: dict[str, int] = {}
        for code, _ in issues:
            by_code[code] = by_code.get(code, 0) + 1
        print(f"\n🔴 {len(issues)}건 위반")
        for code in sorted(by_code):
            print(f"    {code:<18s} {by_code[code]}건")
        if not args.verbose:
            for code, msg in issues:
                print(f"  [{code}] {msg}")
    else:
        print("\n✅ 포인터 그래프 정합 — dangling 0 · 모호 0 · 조건절 선행 · 두 벌 0 · 추적 밖 0")
    print("=" * 80)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
