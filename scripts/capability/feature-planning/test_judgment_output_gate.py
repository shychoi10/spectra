# -*- coding: utf-8 -*-
"""check_feature_judgment_output 의 반증력 시험.

선언을 따르는 최소 산출물에서 판정 행의 PASS를 확인한 뒤, 입력을 한 곳씩 바꿔
해당 행이 FAIL로 전환되는지 확인한다. 정상 입력과 결함을 넣은 입력을 함께 대조한다.

시험 지면은 코드가 문구를 지어내지 않는다 — 장 제목·판정 제목·표의 열·판정어·담당 표기·
앵커 색인 열은 전부 축 지도 선언에서 읽어 만든다. 게이트가 보는 이름을 시험이 따로 들면
선언을 바꿨을 때 시험만 통과하는 자리가 생긴다.

배정 경로 표의 숫자만은 선언에서 사람이 따로 짚는다. 주체 태그가 없는 항목이 소유자가 있는
축에 실리면 축 소유 경로 하나로만 가므로 분포는 [n, 0, n, 0] 이다. 이 숫자를 게이트의
`route()` 로 만들면 산출물과 재계산이 같은 함수에서 나와 늘 일치한다.

실제 케이스 트리는 읽지 않는다 — 산출물은 전부 `tempfile` 안에서 만들고 지운다.

실행: python3 scripts/capability/feature-planning/test_judgment_output_gate.py
exit 0 = 모든 판정 행이 자기 결함을 잡음, exit 1 = 놓친 행 있음.
"""
import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch as mock_patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_feature_judgment_output as G  # noqa: E402
import plan_doc as P  # noqa: E402

FILL = "값"
ANCHORS = ("ANCHOR ALPHA", "ANCHOR BETA")


# ---------------------------------------------------------------------------
# 선언에서 시험 지면의 뼈대를 읽는다
# ---------------------------------------------------------------------------

def target_owner() -> tuple:
    """항목을 실을 담당 그룹과 그 그룹이 소유한 축. 담당 장이 있는 그룹만 고른다."""
    view = G.owner_view()
    owners = {str(c.get("owner")) for c in P.chapters() if c.get("owner")}
    for gid, v in view.items():
        if gid in owners and v["owning"]:
            return gid, sorted(v["owning"])[0], v
    raise SystemExit("축을 소유한 담당 그룹이 선언에 없다 — 시험을 세울 수 없다")


def axis_title(axis_id: str) -> str:
    """레이어 소절 제목. 축 지도가 그 축을 부르는 이름을 그대로 쓴다."""
    for a in (P.axis_map().get("axes") or []):
        if str(a.get("id")) == axis_id:
            return str(a.get("standard_concept") or axis_id)
    return axis_id


def undecided_kid() -> str:
    """판정 못 한 것을 세어 밝히는지 볼 판정 종류.

    순서 판정은 뺀다 — 그 종류의 미결 행은 만족 단계를 지목하지 않은 행이어서, 미결 공시를
    보려고 넣은 행이 순서 정합 판정까지 함께 흔든다.
    """
    for _c, kid in G.judgment_blocks():
        if P.judgment_verdicts(kid).get("undecided") \
                and not P.judgment_kind(kid).get("satisfier_column"):
            return kid
    return ""


def order_kid() -> str:
    for _c, kid in G.judgment_blocks():
        if P.judgment_kind(kid).get("satisfier_column"):
            return kid
    return ""


# ---------------------------------------------------------------------------
# 지면 생성 — flags 하나가 결함 하나를 심는다
# ---------------------------------------------------------------------------

def table(cols: list, rows: list) -> list:
    out = ["| " + " | ".join(str(c) for c in cols) + " |",
           "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join(str(c) for c in r) + " |")
    return out


def judgment_table(kid: str, flags: frozenset) -> list:
    """판정 종류 하나의 표와, 표가 요구하는 곁줄(도출 규칙·미결 공시)."""
    cols = P.judgment_columns(kid)
    roles = P.judgment_roles(kid)
    kind = P.judgment_kind(kid)
    vmap = P.judgment_verdicts(kid)
    vcol = str(kind.get("verdict_column") or roles.get("verdict") or "")
    why_col = str(kind.get("why_column") or "")
    why = [str(v) for v in (kind.get("why_kinds") or {}).values()]
    decided = [v for k, v in vmap.items() if k != "undecided"]
    und = vmap.get("undecided")
    step_col = str(kind.get("step_column") or "")
    sat_col = str(kind.get("satisfier_column") or "")

    def row(verdict, sat=None):
        cells = []
        for c in cols:
            if c == vcol and verdict is not None:
                cells.append(verdict)
            elif why_col and c == why_col and why:
                cells.append(why[0])
            elif step_col and c == step_col:
                cells.append("2")
            elif sat_col and c == sat_col:
                cells.append(sat if sat is not None else "1")
            else:
                cells.append(FILL)
        return cells

    first = row(decided[0] if decided else None,
                sat="3" if "bad_order" in flags else None)
    if "blank_cell" in flags:
        role_cols = [c for c in roles.values() if c]
        if role_cols:
            first[cols.index(role_cols[0])] = ""
    if "bad_verdict" in flags and vcol in cols and vmap:
        first[cols.index(vcol)] = FILL + "?"
    rows = [first]
    lines = []
    n_und = 0
    if und and "undecided_row" in flags:
        rows.append(row(und))
        n_und = 1
    if "empty_judgment_rows" in flags:
        rows = []
    lines += table(cols, rows)
    if roles.get("rule") is None and kind.get("constant_rule"):
        lines += ["", str(kind["constant_rule"])]
    if n_und and "drop_disclosure" not in flags:
        lines += ["", f"> 전체 {len(rows)}건 가운데 {und} {n_und}건."]
    return lines


def page_text(flags=frozenset()) -> str:
    gid, axis_id, gview = target_owner()
    lv = G.chapter_level()
    H, H2 = "#" * lv, "#" * (lv + 1)
    und_kid, ord_kid = undecided_kid(), order_kid()
    nav = P.navigation()
    ncols = [str(c) for c in nav["columns"]]
    tcol = next(c for c in ncols if c not in (str(nav.get("place_column") or ""),
                                              str(nav.get("owner_column") or ""),
                                              str(nav.get("count_column") or "")))
    blocks = G.judgment_blocks()
    seen_und = set()
    n_items = 3  # actions 2 + bounds 1 — 아래 synthesis 와 같은 수

    out = ["# 판정 게이트 시험 지면", ""]
    entries = P.chapters() + P.appendices()
    for ch in entries:
        cid = str(ch.get("id"))
        out += [f"{H} {ch.get('title')}", ""]

        if ch is entries[0]:
            rows = []
            for e in entries:
                if "drop_toc_row" in flags and e is entries[-1]:
                    continue
                rows.append([FILL if c != tcol else str(e.get("title")) for c in ncols])
            out += table(ncols, rows) + [""]
            rk = "routing"
            out += [f"{H2} {P.judgment_kind(rk).get('title')}", ""]
            total = n_items + (1 if "bad_routing_count" in flags else 0)
            # 주체 태그 없는 항목이 소유자 있는 축에 실리면 축 소유 경로 하나로만 간다.
            out += table(P.judgment_columns(rk),
                         [[gview["surface"], total, 0, n_items, 0]]) + [""]

        if "depth_skip" in flags and cid == str(entries[1].get("id")):
            out += ["#" * (lv + 2) + " 깊이를 건너뛴 자리", ""]

        for c2, kid in blocks:
            if c2 is not ch:
                continue
            title = str(P.judgment_kind(kid).get("title") or "")
            if "drop_kind_heading" in flags and kid == und_kid and kid not in seen_und:
                title = "다른 제목"
            f = set(flags)
            if kid == und_kid and kid not in seen_und:
                f.add("undecided_row")
                seen_und.add(kid)
            else:
                f -= {"blank_cell", "bad_verdict", "drop_disclosure"}
            if kid != ord_kid:
                f -= {"bad_order"}
            if {"fenced_absence", "absence_only"} & flags and kid == und_kid and "undecided_row" in f:
                absence = G.absence_starts()[0]
                content = ["```", absence, "```"] if "fenced_absence" in flags else [f"> {absence}"]
            else:
                content = judgment_table(kid, frozenset(f))
            out += [f"{H2} {title}", ""] + content + [""]

        if cid == gid and "drop_layer_sub" not in flags:
            out += [f"{H2} {axis_title(axis_id)}", "", FILL, ""]

        if str(ch.get("id")) == str(P.anchor_index().get("title_key")):
            decl = P.anchor_index()
            acols = [str(c) for c in decl["columns"]]
            names = ANCHORS[:-1] if "drop_anchor_row" in flags else ANCHORS
            rows = [[n if c == str(decl["name_column"]) else FILL for c in acols]
                    for n in names]
            out += table(acols, rows) + [""]
    return "\n".join(out) + "\n"


def build(root: Path, flags=frozenset(), synth_flags=frozenset()) -> Path:
    """선언을 지키는 최소 산출물 한 벌."""
    root.mkdir(parents=True, exist_ok=True)
    (root / P.audience_body_files()[0]).write_text(page_text(flags), encoding="utf-8")
    gid, axis_id, gview = target_owner()
    actor = sorted(gview["surfaces"])[0] if gview["surfaces"] else ""
    tag = {"actor": actor} if "tag_one_kind" in synth_flags else {}
    (root / "synthesis.json").write_text(json.dumps({
        "case_id": root.name,
        "axes": {axis_id: {"actions": [{"text": FILL, **tag}, {"text": FILL, **tag}],
                           "bounds": [{"text": FILL}]}},
    }, ensure_ascii=False), encoding="utf-8")
    (root / "retrieval_log.json").write_text(json.dumps({
        "case_id": root.name,
        "cross_layer_joins": [{"anchor": a} for a in ANCHORS],
    }, ensure_ascii=False), encoding="utf-8")
    return root


_LINE = re.compile(r"^\[(PASS|FAIL|SKIP)\]\s+\S+\s+(.*?) — ")


def run(case_dir: Path, patch=None) -> tuple[dict, int]:
    """실제 main의 판정 행과 종료 코드를 함께 반환한다."""
    argv, buf, restore = sys.argv, io.StringIO(), None
    sys.argv = ["check_feature_judgment_output.py", "--case-dir", str(case_dir)]
    try:
        if patch:
            restore = patch()
        with contextlib.redirect_stdout(buf):
            exit_code = G.main()
    finally:
        sys.argv = argv
        if restore:
            restore()
    out = {}
    for ln in buf.getvalue().split("\n"):
        m = _LINE.match(ln)
        if m:
            check = m.group(2).strip().split("/")[-1]
            if check in out:
                raise AssertionError(f"판정 행 중복: {check}")
            out[check] = m.group(1)
    return out, exit_code


ROWS = ("artifact.plan_doc", "judgment.kinds_present", "judgment.rows_adjudicated",
        "judgment.anchor_recorded", "judgment.order_consistency",
        "navigation.entry_points", "owner.self_sufficiency", "routing.kind_tag_parity")

CASES = []


def case(name, check, flags=frozenset(), synth_flags=frozenset(), mut=None, patch=None):
    CASES.append((name, check, frozenset(flags), frozenset(synth_flags), mut, patch))


# --- 산출물 전제 ------------------------------------------------------------
case("케이스 디렉토리 자체가 없다", "artifact.case_dir",
     mut=lambda root: shutil.rmtree(root))
case("판정을 볼 지면이 없다", "artifact.plan_doc",
     mut=lambda root: (root / P.audience_body_files()[0]).unlink())
case("판정 지면의 UTF8이 손상됐다", "artifact.plan_doc",
     mut=lambda root: (root / P.audience_body_files()[0]).write_bytes(b"\xff"))


# JSON 오류가 빈 결과(SKIP)로 바뀌거나 예외로 종료되는 대신 해당 판정 행을 실패시킨다.
for filename, check, malformed in (
    ("retrieval_log.json", "judgment.anchor_recorded",
     [b"{", b"[]", b"null", b"\xff", b"{}", b'{"cross_layer_joins":null}',
      b'{"cross_layer_joins":{}}', b'{"cross_layer_joins":[null]}',
      b'{"cross_layer_joins":[{}]}', b'{"cross_layer_joins":[{"anchor":"  "}]}']),
    ("synthesis.json", "owner.self_sufficiency",
     [b"{", b"[]", b"null", b"\xff", b"{}", b'{"axes":null}',
      b'{"axes":[]}', b'{"axes":{"mac":null}}',
      b'{"axes":{"mac":{"actions":{}}}}', b'{"axes":{"mac":{"actions":[null]}}}']),
):
    for index, raw in enumerate(malformed):
        case(f"{filename} 형식 오류 {index + 1}", check,
             mut=lambda root, name=filename, data=raw: (root / name).write_bytes(data))


def _patch_unreadable(filename):
    read_text = Path.read_text
    def denied(path, *args, **kwargs):
        if path.name == filename:
            raise PermissionError("synthetic read failure")
        return read_text(path, *args, **kwargs)
    def start():
        context = mock_patch.object(Path, "read_text", denied)
        context.start()
        return context.stop
    return start


case("회수 기록의 읽기 거절", "judgment.anchor_recorded",
     patch=_patch_unreadable("retrieval_log.json"))
case("합성 결과의 읽기 거절", "owner.self_sufficiency",
     patch=_patch_unreadable("synthesis.json"))

# --- 판정 자리 --------------------------------------------------------------
case("판정 제목 하나가 사라졌다", "judgment.kinds_present", flags={"drop_kind_heading"})
case("판정 표 대신 코드 예시 안에만 없음 표기가 있다", "judgment.kinds_present",
     flags={"fenced_absence"})

# --- 판정 행 ----------------------------------------------------------------
case("역할이 가리키는 칸이 비었다", "judgment.rows_adjudicated", flags={"blank_cell"})
case("선언 밖 판정어를 적었다", "judgment.rows_adjudicated", flags={"bad_verdict"})
case("판정 못 한 건수를 밝히지 않았다", "judgment.rows_adjudicated", flags={"drop_disclosure"})
case("판정 표의 머리글만 있고 행이 한 건도 없다", "judgment.rows_adjudicated",
     flags={"empty_judgment_rows"})

# --- 무기록 드롭 ------------------------------------------------------------
case("회수한 앵커 하나가 색인에 없다", "judgment.anchor_recorded", flags={"drop_anchor_row"})

# --- 순서 정합 --------------------------------------------------------------
case("뒤 단계가 앞 단계의 선행 조건을 만족시킨다", "judgment.order_consistency",
     flags={"bad_order"})

# --- 항해 ------------------------------------------------------------------
case("목차에서 한 장이 빠졌다", "navigation.entry_points", flags={"drop_toc_row"})
case("제목 깊이를 건너뛰었다", "navigation.entry_points", flags={"depth_skip"})

# --- 담당 자족성 ------------------------------------------------------------
case("경로 표 숫자가 재계산과 어긋난다", "owner.self_sufficiency", flags={"bad_routing_count"})
case("담당 항목이 실린 레이어 소절이 그 장에 없다", "owner.self_sufficiency",
     flags={"drop_layer_sub"})

# --- 종류별 경로 갈림 --------------------------------------------------------
case("한 축 안에서 한 종류에만 주체 태그가 붙었다", "routing.kind_tag_parity",
     synth_flags={"tag_one_kind"})


# --- 선언·집계 자리의 결함 (지면이 아니라 게이트가 선 자리를 흔든다) ---------------
def _patch_no_kinds():
    orig = P.judgment_kinds
    P.judgment_kinds = lambda: []
    def restore():
        P.judgment_kinds = orig
    return restore


def _patch_all_skip():
    orig = G.check_case
    G.check_case = lambda cd: [("judgment.kinds_present", "blocking", "SKIP", "시험"),
                               ("owner.self_sufficiency", "blocking", "SKIP", "시험")]
    def restore():
        G.check_case = orig
    return restore


case("축 지도가 판정 종류를 하나도 선언하지 않았다", "judgment.declared", patch=_patch_no_kinds)
case("blocking 검사가 전부 SKIP 인 케이스", "case.nothing_adjudicated", patch=_patch_all_skip)


def main() -> int:
    print(f"=== check_feature_judgment_output 반증력 시험 (게이트 v{G.__version__}) ===")
    fails = []

    with tempfile.TemporaryDirectory() as td:
        root = build(Path(td) / "case")
        base, base_exit = run(root)
    missing = [r for r in ROWS if r not in base]
    bad = [r for r in ROWS if base.get(r) != "PASS"]
    print(f"[기준] 선언을 지키는 산출물 — 판정 행 {len(base)}건, "
          f"PASS {sum(1 for s in base.values() if s == 'PASS')}건")
    if missing:
        print(f"  [FAIL] 판정 행 자체가 나오지 않음: {missing}")
        fails.append(("기준 산출물", "행 부재"))
    if bad:
        print("  [FAIL] 깨끗한 산출물인데 PASS 가 아님: "
              + " · ".join(f"{r}={base.get(r)}" for r in bad))
        fails.append(("기준 산출물", "오탐"))
    if base_exit != 0:
        print(f"  [FAIL] 정상 입력 종료 코드: {base_exit} (기대 0)")
        fails.append(("기준 산출물", "종료 코드"))
    unexpected = [r for r, status in base.items() if status == "FAIL" and r not in ROWS]
    if unexpected:
        print(f"  [FAIL] 정상 입력의 추가 실패 행: {unexpected}")
        fails.append(("기준 산출물", "추가 실패"))
    if not missing and not bad and base_exit == 0 and not unexpected:
        print(f"  [OK] 판정 {len(ROWS)}행 전부 PASS — 정상 입력에서 오탐 없음")

    with tempfile.TemporaryDirectory() as td:
        root = build(Path(td) / "case", flags={"absence_only"})
        got, exit_code = run(root)
        kinds_detail = next(detail for check, _, _, detail in G.check_case(root)
                            if check == "judgment.kinds_present")
    expected_tables = len(G.judgment_blocks()) - 1
    if (exit_code != 0 or any(got.get(row) != "PASS" for row in ROWS)
            or f"표를 실제로 세운 자리 {expected_tables}건" not in kinds_detail):
        fails.append(("정상 없음 표기", "오탐"))
    else:
        print("  [OK] 본문의 정상 없음 표기는 판정 자리로 인정")

    for name, check, flags, synth_flags, mut, patch in CASES:
        with tempfile.TemporaryDirectory() as td:
            root = build(Path(td) / "case", flags, synth_flags)
            if mut:
                mut(root)
            got, exit_code = run(root, patch)
            # 손상·읽기 거절 뒤 정상 입력을 다시 검사해 상태가 남지 않는지도 확인한다.
            shutil.rmtree(root, ignore_errors=True)
            build(root)
            recovered, recovered_exit = run(root)
        st = got.get(check, "ABSENT")
        ok = (st == "FAIL" and exit_code == 1 and recovered_exit == 0
              and all(recovered.get(row) == "PASS" for row in ROWS))
        print(f"[{'OK  ' if ok else 'MISS'}] {check:<30s} {name} → {st}, exit {exit_code}")
        if not ok:
            fails.append((check, name))

    print(f"\n[요약] 변이 {len(CASES)}건 + 정상 기준 2건 — 놓친 것 {len(fails)}건")
    for check, name in fails:
        print(f"  · {check}: {name}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
