# -*- coding: utf-8 -*-
"""check_feature_flywheel_store의 결함 검출 회귀 검사.

저장소 사본에 결함을 하나씩 주입해 해당 검사가 PASS에서 FAIL로 바뀌는지 확인한다.
각 검사에는 `copy.deepcopy`로 만든 사본을 전달해 원본을 보존한다.

실행: python3 scripts/capability/feature-planning/test_flywheel_store_gate.py
exit 0 = 모든 검사가 자기 결함을 잡음, exit 1 = 놓친 검사 있음.
"""
import contextlib
import copy
import io
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_feature_flywheel_store as G  # noqa: E402

BASE, missing = G.load_store()
assert not missing, f"기준 저장소부터 결손: {missing}"


def status(rows, check):
    """검사 결과 상태. 행 자체가 없으면 ABSENT — 결손 시에만 행을 내는 검사가 있다."""
    hits = [r for r in rows if r[0] == check]
    assert len(hits) <= 1, f"{check}: 결과행 {len(hits)}건"
    return hits[0][2] if hits else "ABSENT"


def mutate(fn):
    d = copy.deepcopy(BASE)
    fn(d)
    return d


CASES = []


def case(name, check, runner, mut, expect_base="PASS"):
    CASES.append((name, check, runner, mut, expect_base))


# --- id 형식 ---------------------------------------------------------------
case("taxonomy 규칙 id 접두를 타 트랙 형식으로", "store.id_format", G.check_ids,
     lambda d: d["taxonomy.yaml"]["categories"][0].__setitem__("id", "XX-R1"))

# --- id 유일성 -------------------------------------------------------------
case("patterns 리스트 안 id 중복", "store.id_unique", G.check_ids,
     lambda d: d["patterns.yaml"]["patterns"].append(
         copy.deepcopy(d["patterns.yaml"]["patterns"][0])))
case("pattern id 와 recipe id 충돌", "store.id_unique", G.check_ids,
     lambda d: d["fix_recipes.yaml"]["recipes"][0].__setitem__(
         "id", d["patterns.yaml"]["patterns"][0]["id"]))

# --- 참조 무결성 -----------------------------------------------------------
case("pattern.fix_recipe 가 없는 처방 지목", "store.fk_integrity", G.check_refs,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__("fix_recipe", "FP-FR-999"))
case("recipe.applies_to_patterns 가 없는 패턴 지목", "store.fk_integrity", G.check_refs,
     lambda d: d["fix_recipes.yaml"]["recipes"][0].__setitem__(
         "applies_to_patterns", ["FP-P-404"]))
case("near_miss.related_recipe 가 없는 처방 지목", "store.fk_integrity", G.check_refs,
     lambda d: d["antipatterns.yaml"]["near_misses"][0].__setitem__(
         "related_recipe", "FP-FR-777"))

# --- 번호공간 격리 ---------------------------------------------------------
case("참조 자리에 답변 트랙 규칙번호 유입", "store.number_space_isolation", G.check_refs,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__("root_cause_category", "R53"))
case("id 자리에 답변 트랙 패턴번호 유입", "store.number_space_isolation", G.check_refs,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__("id", "P-048"))

# --- taxonomy ↔ registry 대응 ---------------------------------------------
case("registry 에만 있고 taxonomy 에 없는 규칙", "store.taxonomy_registry_parity", G.check_parity,
     lambda d: d["taxonomy.yaml"]["categories"].pop())

# --- 카운터 ---------------------------------------------------------------
# 카운터 변이는 실제 값에서 한 칸 옮긴다. 숫자를 박아 두면 저장소가 자라 그 숫자에 닿는 날
# 변이가 아무것도 바꾸지 않게 되고, 그때부터 이 시험은 조용히 통과한다(실제로 한 번 그렇게 됐다).
def _bump(d, path, key):
    node = d
    for k in path:
        node = node[k]
    node[key] = int(node.get(key) or 0) + 1


case("파일 선언 카운터 부풀리기", "store.counters", G.check_counters,
     lambda d: _bump(d, ["patterns.yaml"], "total_patterns"))
case("stats.cumulative 누적치 부풀리기", "store.counters", G.check_counters,
     lambda d: _bump(d, ["stats.yaml", "cumulative"], "total_fix_recipes"))
case("게이트 수 누적치가 enforced 규칙 수와 어긋남", "store.counters", G.check_counters,
     lambda d: _bump(d, ["stats.yaml", "cumulative"], "total_gates"))
case("compounding_metrics 만 따로 어긋남", "store.counters", G.check_counters,
     lambda d: _bump(d, ["patterns.yaml", "compounding_metrics"], "total_patterns"))
case("상태별 내역만 어긋남(총계는 그대로)", "store.counters", G.check_counters,
     lambda d: d["fix_recipes.yaml"]["recipes"][0].__setitem__(
         "status", "advisory" if d["fix_recipes.yaml"]["recipes"][0].get("status") != "advisory"
         else "enforced"))

# 총계가 같아도 내역별 건수는 다를 수 있으므로 선언된 세 내역표를 각각 변조한다.
case("심각도 내역만 어긋남(총계는 그대로)", "store.counters", G.check_counters,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__(
         "severity", "medium" if d["patterns.yaml"]["patterns"][0].get("severity") != "medium"
         else "high"))
case("뿌리 범주 내역만 어긋남(총계는 그대로)", "store.counters", G.check_counters,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__(
         "root_cause_category", d["patterns.yaml"]["patterns"][-1]["root_cause_category"]))
case("등재되지 않은 회전에서 발견된 패턴", "store.counters", G.check_counters,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__(
         "discovered_in", "fp-cycle-99 · 등재 밖 회전"))

# --- 실측 계수 선언 --------------------------------------------------------
# 네 방향을 따로 본다. 값이 틀린 것 · 도출되는데 선언하지 않은 것 · 도출되지 않는데 선언한 것 ·
# 선언 블록 자체가 없는 것. 마지막이 없으면 선언을 지우는 것으로 이 검사를 끌 수 있다.
case("선언 계수를 실측에서 한 칸 옮김", "contract.figures_current", G.check_declared_figures,
     lambda d: _bump(d, ["stats.yaml", "cumulative", G.FIGURES_KEY], "blocking"))
case("도출되는 계수를 선언에서 뺌", "contract.figures_current", G.check_declared_figures,
     lambda d: d["stats.yaml"]["cumulative"][G.FIGURES_KEY].pop(
         "named_in_falsification_source"))
case("게이트가 도출하지 못하는 이름을 선언", "contract.figures_current", G.check_declared_figures,
     lambda d: d["stats.yaml"]["cumulative"][G.FIGURES_KEY].__setitem__("no_such_figure", 1))
case("선언 블록 자체를 제거", "contract.figures_current", G.check_declared_figures,
     lambda d: d["stats.yaml"]["cumulative"].pop(G.FIGURES_KEY))

# --- doctrine-enforcement 짝 ----------------------------------------------
case("enforced 규칙의 게이트 파일 부재", "store.doctrine_enforcement_pair", G.check_enforcement,
     lambda d: d["rule_registry.yaml"]["rules"][0].__setitem__(
         "gate_path", "scripts/capability/feature-planning/no_such_gate.py"))
case("게이트는 있으나 러너 소스에 도구명 등록이 없음", "store.doctrine_enforcement_pair", G.check_enforcement,
     lambda d: d["rule_registry.yaml"]["rules"][0].__setitem__(
         "gate_path", "scripts/capability/feature-planning/synthesize.py"))
case("enforcement_path 가 실재하지 않음", "store.doctrine_enforcement_pair", G.check_enforcement,
     lambda d: d["rule_registry.yaml"]["rules"][0].__setitem__(
         "enforcement_path", "scripts/nowhere/runner.py"))

# --- 사이클 기록 -----------------------------------------------------------
def _closed_without_records(d):
    c = d["stats.yaml"]["cycles"][0]
    c["id"], c["status"] = "fp-cycle-99", "closed"


case("기록 없이 closed 로 선언한 사이클", "store.cycle_records", G.check_cycles,
     _closed_without_records)
# 이 검사는 결손이 있을 때만 행을 낸다 — 평시 base 는 ABSENT 다.
case("열린 사이클의 기록 디렉토리 부재", "store.open_cycle_records", G.check_cycles,
     lambda d: d["stats.yaml"]["cycles"][0].__setitem__("id", "fp-cycle-99"),
     expect_base="ABSENT")
# 기록 디렉터리가 있지만 stats.cycles에서 빠진 사이클도 검출되는지 확인한다.
case("기록 디렉토리가 있는데 등재에서 빠진 사이클", "store.cycle_registered", G.check_cycles,
     lambda d: d["stats.yaml"]["cycles"].pop())
case("기록 디렉토리가 있는데 등재 목록 전체를 비움", "store.cycle_registered", G.check_cycles,
     lambda d: d["stats.yaml"]["cycles"].clear())


# --- 근거 경로 인용 ---------------------------------------------------------
# 케이스 트리·스크립트를 지우면 저장소는 내부적으로 정합한 채 인용만 고아가 된다. 문서 참조
# 게이트는 `*.md` 만 훑으므로 yaml 안의 이 자리는 어느 검사의 입력도 아니었다.
case("pattern.affected_components 가 없는 자리를 가리킴", "store.evidence_paths",
     G.check_evidence_paths,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__(
         "affected_components", ["docs/capability/feature-planning/cases/NOT_A_CASE/01_feature_plan.md — 없는 자리"]))
case("recipe layer location 이 없는 자리를 가리킴", "store.evidence_paths",
     G.check_evidence_paths,
     lambda d: next(iter(d["fix_recipes.yaml"]["recipes"][0]["layers"].values())).__setitem__(
         "location", "scripts/capability/feature-planning/no_such_gate.py"))
# 경로의 <판본> 같은 자리표 앞부분은 실제 경로로 검사해야 한다.
# 존재하지 않는 앞부분이 자리표 때문에 검사에서 제외되지 않는지 확인한다.
case("자리표 인용의 앞 마디가 실재하지 않음", "store.evidence_paths",
     G.check_evidence_paths,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__(
         "affected_components", ["docs/capability/feature-planning/cases/NOT_A_CASE/<판본>/01_feature_plan.md"]))
# (삭제됨) 표기가 있더라도 실제 경로가 남아 있으면 잘못된 삭제 선언으로 검출해야 한다.
case("살아 있는 자리에 (삭제됨) 을 달아 선언이 거짓", "store.evidence_paths",
     G.check_evidence_paths,
     lambda d: d["patterns.yaml"]["patterns"][0].__setitem__(
         "affected_components", [f"{G.EVIDENCE_ABSENT_MARK} docs/capability/feature-planning/steps/process.md"]))
# 경로 인용이 0건이면 검사 대상이 사라진 것으로 보아 FAIL 처리한다.
case("경로 인용이 하나도 남지 않음", "store.evidence_paths", G.check_evidence_paths,
     lambda d: (d["patterns.yaml"].__setitem__("patterns", []),
                d["fix_recipes.yaml"].__setitem__("recipes", [])))


def cycle_directory_count_probe() -> list:
    """등록 목록과 실제 디렉토리 수가 다를 때 보고 건수가 정확한지 확인한다."""
    with tempfile.TemporaryDirectory(prefix="fp-cycle-count-") as tmp:
        saved = G.CYCLES
        G.CYCLES = Path(tmp)
        try:
            docs = {"stats.yaml": {"cycles": [{"id": "open-a", "status": "open"}]}}
            empty = next(r for r in G.check_cycles(docs) if r[0] == "store.cycle_registered")
            (G.CYCLES / "open-a").mkdir()
            present = next(r for r in G.check_cycles(docs) if r[0] == "store.cycle_registered")
            (G.CYCLES / "unregistered").mkdir()
            stray = status(G.check_cycles(docs), "store.cycle_registered")
            return [
                ("등록된 open 사이클에 기록 디렉토리 없음",
                 empty[2] == "PASS" and "기록 디렉토리 0건" in empty[3], "실제 0건"),
                ("등록된 기록 디렉토리 하나",
                 present[2] == "PASS" and "기록 디렉토리 1건" in present[3], "실제 1건"),
                ("미등록 디렉토리 추가", stray == "FAIL", "미등록 감지 유지"),
            ]
        finally:
            G.CYCLES = saved


def store_unreadable_probe() -> tuple:
    """저장소 파일이 누락된 경우 실제 main이 실패하는지 확인한다.

    파일 하나를 뺀 임시 사본과 전체 파일을 복사한 대조군에서 main을 실행한다.
    store.nothing_adjudicated는 누락 사본에서만 발생해야 한다.
    """
    tmp = Path(tempfile.mkdtemp(prefix="fp-store-probe-"))
    try:
        def run(dst: Path) -> tuple:
            saved = G.LESSONS
            buf = io.StringIO()
            G.LESSONS = dst
            try:
                with contextlib.redirect_stdout(buf):
                    rc = G.main()
            finally:
                G.LESSONS = saved
            text = buf.getvalue()
            return rc, f"[FAIL] blocking store/store.nothing_adjudicated" in text

        full = tmp / "full"
        full.mkdir()
        for n in G.STORE_FILES:
            shutil.copy2(G.LESSONS / n, full / n)
        ctl_rc, ctl_row = run(full)

        broken = tmp / "broken"
        broken.mkdir()
        for n in G.STORE_FILES[1:]:
            shutil.copy2(G.LESSONS / n, broken / n)
        mut_rc, mut_row = run(broken)
        return (ctl_rc == 0 and not ctl_row), (mut_rc == 1 and mut_row), G.STORE_FILES[0]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)



def process_doc_probe() -> list:
    """문서 표의 검사 누락과 존재하지 않는 검사 이름을 각각 검출하는지 확인한다.

    임시 문서 사본을 변조하고 PROCESS_DOC만 해당 사본으로 바꾼다.
    비교 대상인 실제 게이트 소스는 유지한다.
    """
    src = G.PROCESS_DOC.read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    start = next(i for i, l in enumerate(lines)
                 if l.startswith("###") and G.ROW_TABLE_SECTION in l)
    victim = next(i for i in range(start + 1, len(lines))
                  if re.match(r"\|\s*`[a-z_0-9]+\.[a-z_0-9]+`\s*\|", lines[i]))
    victim_name = re.search(r"`([a-z_0-9.]+)`", lines[victim]).group(1)
    # 같은 이름이 여러 표에 실릴 수 있다(공통 진입점 행). 한 줄만 지우면 다른 줄이 남아
    # 검사가 정당하게 PASS 하므로, 첫 칸에 그 이름을 싣는 행을 전부 지운다.
    doomed = {i for i in range(start + 1, len(lines))
              if lines[i].lstrip().startswith("|")
              and f"`{victim_name}`" in lines[i].split("|")[1]}

    tmp = Path(tempfile.mkdtemp(prefix="fp-doc-probe-"))
    try:
        def run(text: str) -> str:
            f = tmp / "process.md"
            f.write_text(text, encoding="utf-8")
            saved = G.PROCESS_DOC
            G.PROCESS_DOC = f
            try:
                return status(G.check_gate_rows_documented(), "contract.gate_rows_documented")
            finally:
                G.PROCESS_DOC = saved

        out = []
        out.append(("사본 원문 그대로", run(src) == "PASS", "PASS 유지"))

        dropped = [l for i, l in enumerate(lines) if i not in doomed]
        out.append((f"판정 행 `{victim_name}` 문서에서 {len(doomed)}곳 전부 제거",
                    run("".join(dropped)) == "FAIL", "코드→문서 방향"))

        planted = lines[:victim + 1] + ["| `zzz.retired_check` | 이미 사라진 검사 |\n"] \
            + lines[victim + 1:]
        out.append(("게이트가 내지 않는 이름을 표에 심음",
                    run("".join(planted)) == "FAIL", "문서→코드 방향"))

        renamed = list(lines)
        renamed[start] = "### 4.1 딴 제목\n"
        out.append(("대조할 절 자체를 못 찾음",
                    run("".join(renamed)) == "FAIL", "대상 0건은 통과가 아님"))
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def gate_version_probe():
    """임시 모듈 사본의 버전·이력 불일치를 실제 검사로 검출하는지 확인한다.

    SCRIPT_DIR만 임시 사본으로 바꾸고 원본은 유지한다.
    변조하기 전 전체 사본은 PASS여야 한다.
    """
    src_dir = Path(__file__).resolve().parent
    files = sorted(src_dir.glob("*.py"))
    victim = next(f for f in files
                  if G._VERSION_DECL.search(f.read_text(encoding="utf-8"))
                  and G._CHANGELOG_ENTRY.findall(
                      G._module_docstring(f.read_text(encoding="utf-8"))))

    tmp = Path(tempfile.mkdtemp(prefix="fp-ver-probe-"))
    try:
        full = tmp / "full"
        full.mkdir()
        for f in files:
            shutil.copy2(f, full / f.name)

        def run(d: Path) -> str:
            saved = G.SCRIPT_DIR
            G.SCRIPT_DIR = d
            try:
                return status(G.check_gate_versions(), "contract.gate_version_current")
            finally:
                G.SCRIPT_DIR = saved

        out = [("사본 전량 그대로", run(full) == "PASS", "PASS 유지")]

        target = full / victim.name
        base = target.read_text(encoding="utf-8")
        cur = G._VERSION_DECL.search(base).group(1)
        top = max(G._CHANGELOG_ENTRY.findall(G._module_docstring(base)), key=G._ver)

        target.write_text(base.replace(f'__version__ = "{cur}"', '__version__ = "99.0.0"'),
                          encoding="utf-8")
        out.append((f"{victim.name} 선언만 99.0.0 으로 올림", run(full) == "FAIL", "선언이 앞섬"))

        target.write_text(base.replace(f"- {top}:", f"- 99.0.0: 있지도 않은 판\n- {top}:", 1),
                          encoding="utf-8")
        out.append((f"{victim.name} 이력에만 99.0.0 항목을 심음", run(full) == "FAIL", "이력이 앞섬"))

        target.write_text(re.sub(r"(?m)^- \d+(?:\.\d+)*:", "- 판 표기 없음:", base),
                          encoding="utf-8")
        out.append((f"{victim.name} 이력 항목을 전부 지움", run(full) == "FAIL", "이력 항목 0건"))

        target.write_text(base, encoding="utf-8")
        empty = tmp / "empty"
        empty.mkdir()
        out.append(("버전을 선언한 모듈이 없는 자리", run(empty) == "FAIL",
                    "대상 0건은 통과가 아님"))
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    print(f"기준 저장소: {len(BASE)}종 로드")
    fail = 0
    for name, check, runner, mut, expect_base in CASES:
        base_status = status(runner(BASE), check)
        got = status(runner(mutate(mut)), check)
        ok = base_status == expect_base and got == "FAIL"
        fail += 0 if ok else 1
        print(f"[{'OK  ' if ok else 'MISS'}] {check:<34s} {base_status}→{got}  {name}")

    # 무검증 통과 차단: 저장소를 전혀 읽지 못한 상태
    rows = [("artifact.store_files", "blocking", "FAIL", "x")]
    guard = G.adjudicated(rows) == 0
    print(f"[{'OK  ' if guard else 'MISS'}] adjudicated                        "
          f"전제 검사만 있는 결과를 무판정으로 취급={guard}")
    fail += 0 if guard else 1

    cycle_probes = cycle_directory_count_probe()
    for name, ok, note in cycle_probes:
        fail += 0 if ok else 1
        print(f"[{'OK  ' if ok else 'MISS'}] store.cycle_registered             {note} — {name}")

    ctl_ok, mut_ok, dropped = store_unreadable_probe()
    probe_ok = ctl_ok and mut_ok
    fail += 0 if probe_ok else 1
    print(f"[{'OK  ' if probe_ok else 'MISS'}] store.nothing_adjudicated          "
          f"사본 전량={'통과' if ctl_ok else '이미 붉음'} · {dropped} 제거="
          f"{'FAIL 로 뒤집힘' if mut_ok else '뒤집히지 않음'}")

    doc_probes = process_doc_probe()
    for name, ok, note in doc_probes:
        fail += 0 if ok else 1
        print(f"[{'OK  ' if ok else 'MISS'}] contract.gate_rows_documented      "
              f"{note} — {name}")

    ver_probes = gate_version_probe()
    for name, ok, note in ver_probes:
        fail += 0 if ok else 1
        print(f"[{'OK  ' if ok else 'MISS'}] contract.gate_version_current      "
              f"{note} — {name}")

    total = len(CASES) + 2 + len(cycle_probes) + len(doc_probes) + len(ver_probes)
    print(f"\n반증 시험 {total}건 — 잡음 {total - fail}, 놓침 {fail}")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
