#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_feature_span_provenance.py 의 반증력 시험 — 원장 인용을 실제로 되짚는가.

무엇을 확인하는가
  원문 인용의 실재를 확인하는 변이는 실제 corpus 가 필요하다. 합성 chunkId 만으로는
  그 확인이 성립하지 않는다 — 지어낸 chunkId 는 어차피 corpus 에 없으니 정상 입력조차 통과하지
  못하고, 그러면 "깨진 입력에서 FAIL" 이 아니라 "무엇을 넣어도 FAIL" 이 되어 반증이 아니다.
  그래서 **실제 케이스 산출물을 대조군으로 쓰고** 원장의 한 행씩만 고의로 깨뜨려, 그 자리를
  보는 검사가 FAIL 로 뒤집히고 나머지 검사는 그대로인지 본다.

  합성 입력으로 실제 CLI의 읽기·형식 오류, 중단·복구와 조회 실패 캐시의 케이스별 전파도
  확인한다. 이 격리 시험은 입력 처리와 판정 규칙을 검증하며, 실제 corpus 인용은 위 대조군
  시험에서 확인한다.

  주요 변이는 다음 게이트 갈래를 겨냥한다.
    ledger.receipt_resolvable — 로그 회수 기록에도 없고 위치 칸으로도 컬렉션이 풀리지 않는 인용
    ledger.chunk_present      — 컬렉션은 풀리는데 그 안에 그 chunkId 가 없는 인용
    ledger.span_in_body       — 본문이 아니라 메타데이터(위치 칸)를 인용으로 올린 행
    axis.verdict_grounded     — 회수라고 판정한 축인데 그 축 hit 본문에 feature 식별 어휘가 없음
    bounds.numeric_in_cited_evidence — 수치를 적은 양끝 칸의 그 수가 그 행이 인용한 자리의
        값 범위에 없음
    bounds.not_recovered_absent · bounds.symbolic_out_of_corpus — '근거 못 찾음'·'상수 이름'
        을 적은 칸인데 지금 물으면 값이(정의가) 나옴. 이 둘은 대조군에서 대상 행이 0건이라
        변이로 닿지 않는다 — 행을 심어 양방향으로 확인한다.
    span.body_citations_in_ledger — 본문이 든 근거인데 원장에 되짚을 행이 없음. 이 갈래는
        두 방향으로 깨뜨린다. ① 본문이 인용한 id 의 원장 행 하나를 지운다(되짚을 곳 소멸)
        ② 본문에서 인용 자리를 통째로 없앤다 — 그러면 뜨는 인용이 0건이 되는데, 0건을
        통과로 접는 게이트는 렌더러가 표기를 바꾸는 순간 조용해진다.

자기 점검 의무 (memory lesson_replay_fixture_must_selfcheck)
  변이마다 (a) 파일이 실제로 달라졌는지 (b) 대조군이 그 검사에서 원래 PASS 였는지를 먼저
  단언한다. 둘 중 하나라도 아니면 그 확인은 통과가 아니라 **무효**다. 대조군 케이스도 픽스처
  행도 리터럴로 박지 않는다 — cases/ 를 돌며 blocking FAIL 0건인 첫 케이스를 고르고, 그 안에서
  변이 전제(회수 기록 해소 · 본문 실재 · 인용 왕복 성립 · 위치 값은 본문에 없음)를 모두 만족하는
  행을 골라 그 전제들을 실측으로 확인한 뒤에 깨뜨린다. 판정 근거 변이가 쓸 "식별 어휘 없는
  chunk" 도 지어내지 않는다 — 실제 컬렉션에서 하나 회수해 어휘 부재를 확인하고 쓴다.

실행: python3 scripts/capability/feature-planning/test_span_provenance_gate.py
exit 0 = 모든 입력이 기대 판정과 일치, exit 1 = 기대 판정 불일치 또는 검사 전제 미충족.
리포의 케이스 디렉토리는 건드리지 않는다 — 임시 디렉토리 사본만 깨뜨린다. LLM 호출 0건.
임시 케이스와 심은 로그는 성공·실패·중단 뒤 모두 정리한다.

## Changelog
- 1.11.0: 한 Corpus 를 공유하는 여러 케이스에서 실패 캐시를 재사용해도 각 케이스의
  `corpus.retrieval_complete` 가 FAIL 인지 확인한다. 컬렉션·chunk 조회 두 경로, 무관한
  후속 케이스, 중복 실패 집계와 조회 캐시 보존을 격리된 mock 규칙 시험으로 확인한다.
- 1.10.0: 되묻기 반증이 고를 상수를 지워질 부산물에서 얻지 않게 했다. 종전에는 step5 의 실행
  기록(`logs/capability/feature-planning/<case>/step5_bounds_probe.json`)에서 이름을 골랐는데
  그것은 파이프라인이 다시 만드는 부산물이라, 그 기록이 지워지자 이 반증은 잴 대상을 잃고
  영영 무효로 닫혔다 — 게이트는 멀쩡한데 하네스만 붉다. 이제 이름을 케이스의 제약 표와 회수
  기록에서 얻고 값은 지금 corpus 에 직접 되물어 뜬다. 쓸 수 있는지(정의가 서는가 · 정의값이
  이름 속 수와 겹치지 않는가)를 고르는 자리 안에서 함께 보므로, 먼저 하나를 골라 두고 뒤에
  물러나 무효로 닫히는 길도 없앴다. 무효를 적을 때는 훑은 케이스를 함께 적는다 — '쓸 수 있는
  상수가 없다' 와 '훑을 케이스가 없다' 는 읽는 쪽에 다른 뜻이다.
- 1.9.0: 변이를 걸 줄을 찾는 자리를 접기 규칙에 맞췄다. 종전에는 제약 행의 값 전부가 그 줄에
  글자로 있어야 짚었고 머리글도 물리 줄에서 선언 열 전부를 찾아야 인정했는데, 지면이 한 열을
  접어 둔 제약 표에서는 둘 다 어긋나 그 표의 행이 통째로 후보에서 빠졌다(실측 97행 중 3행).
  빠진 자리는 붉어지지 않고 그냥 다른 행이 뽑혀서, 줄어든 대상이 그대로 '반증 확인' 으로
  읽힌다. 표를 끊는 자리와 접은 열은 `plan_doc.tables` 에서 받아 줄 → 표 색인으로 쥔다.
- 1.7.0: 잘린 사슬 자리표(`m_cond_cut`)의 반증을 더했다. 게이트가 자리표를 하나 더 받게
  됐으므로, 그 표기만으로 조건 생략을 허용하면 연결이 완전한 행도 조건을 누락할 수 있다.
  조건 경로가 최상위 조건까지 연결되는 행에 해당 표기를 넣고 FAIL로 판정되는지 확인한다. 당시 확인 30건
  (변이 18 · 심기 6 · 가드 규칙 6).
- 1.6.0: 앞 개정에서 추가한 세 검사의 변이를 더했다 — 조건 트리 연결 세 유형(`m_cond_outside` ·
  `m_cond_deep` · `m_cond_placeholder`) · 본문 캐시 왕복(`m_body_cache_cut`) · 실재하지 않는
  컬렉션을 회수 기록에 달아 회수 자체를 실패시키는 변이(`m_dead_receipt`). 마지막 것은 예외를
  흉내 내는 mock 이 아니라 산출물이 실패를 밟게 만든 변이라, 회수 실패를 부재로 읽던 옛
  코드에서 통과하던 자리가 새 코드에서 FAIL로 판정된다. 무검증 가드 규칙도 둘 늘어 확인 29건
  (변이 17 · 심기 6 · 가드 규칙 6)이 됐다.
- 1.5.0: 제어 아티팩트 표 두 행의 반증 추가(정의 자리에 서지 않는 표기 · 남의 종류 자리에서
  서는 이름). 대조군을 행마다 고르게 했다 — 종전 하나뿐인 대조군은 이 표를 싣지 않는
  케이스였고, 그 케이스에서는 두 행이 SKIP 이라 무엇을 깨뜨려도 뒤집히지 않는다. 그 상태의
  통과는 "검사가 못 잡았다" 와 "잡을 것이 없었다" 를 구분하지 못하므로 반증이 아니다.
  `pick_baseline_for()` 가 적어 둔 행이 PASS 로 선 첫 깨끗한 케이스를 고르고, 그런 케이스가
  없으면 그 변이는 통과가 아니라 무효로 센다.
- 1.4.0: 제약 표 값 칸 세 갈래의 반증 추가. 수치 되짚기는 게이트가 실제로 판정하는 행을
  골라 그 자리의 범위 밖 수로 바꾸고, '근거 못 찾음'·'상수 이름' 두 갈래는 대조군에서
  대상이 0건(SKIP)이라 변이로 닿지 않으므로 행을 심어 양방향으로 확인한다 — 깨진 쪽은
  FAIL로 판정되고 성한 쪽은 통과해야 한다. 한 방향만 보면 '무엇을 넣어도 FAIL로 판정되는' 검사와
  구분되지 않는다.
- 1.8.0: 물러난 자리표 표기 갈래 반증 추가 — 선언이 자리표 문면을 고친 뒤 렌더된 적 없는
  판본의 칸을 게이트가 사람이 써 넣은 값으로 읽지 않는지 네 방향으로 확인. 대조군 선정
  앞에 둔다 — 이 갈래가 필요한 상황이 곧 어느 케이스도 깨끗하지 않은 상황이다.
- 1.3.0: 형식별 상수 되묻기 반증 추가 — 열거 형식이 나열한 이름을 상수로 되물어 남의 정의값이
  범위에 섞이는지를 양방향으로 확인. 대조군 선정 앞에 두어 케이스가 붉어도 선다.
- 1.2.0: id 를 바꾸는 변이가 본문 인용까지 같은 값으로 바꾸도록 정정(부수 적중 제거) ·
  무검증 가드는 산출물 변이로 닿지 않는 자리임을 확인하고 판정 규칙 직접 반증 + 그 상태가
  PASS로 보고되지 않는지 확인으로 대체.
- 1.1.0: 본문→원장 왕복 두 갈래 추가(원장 행 삭제 · 본문 인용 자리 소멸).
- 1.0.0: 신설. 원장 세 검사(회수 기록 대조 · chunk 존재 · 본문 일치)와 판정 근거 연결의 변이 검사.
"""
from __future__ import annotations

import json
import copy
import io
from contextlib import redirect_stdout
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bounds_probe  # noqa: E402
import planning_common  # noqa: E402
import layer_sweep  # noqa: E402
import plan_doc  # noqa: E402
import check_feature_span_provenance as gate  # noqa: E402

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

__version__ = "1.11.0"

GATE = HERE / "check_feature_span_provenance.py"
WORK: Path
ROW_RE = re.compile(r"^\[(PASS|FAIL|SKIP)\] blocking\s+\S+/(\S+)", re.M)
FIXTURE_LOG_PREFIX = "fp-span-gate-fixture-"
PLANTED: list = []      # 회수 기록 자리에 심은 픽스처 — 끝나면 지운다


def run_gate(case_dir: Path) -> tuple:
    p = subprocess.run([sys.executable, str(GATE), "--case-dir", str(case_dir)],
                       capture_output=True, text=True)
    rows = {chk: st for st, chk in ROW_RE.findall(p.stdout)}
    fails = {c for c, st in rows.items() if st == "FAIL"}
    return p.returncode, fails, rows, gate.BLOCKING_TOKEN in p.stdout, p.stdout + p.stderr


_BASE_RUNS: dict = {}


def _case_status(d: Path) -> tuple:
    """케이스의 게이트 판정을 반환하고 대조군 선택 과정에서 결과를 재사용한다."""
    if d not in _BASE_RUNS:
        _BASE_RUNS[d] = run_gate(d)
    return _BASE_RUNS[d]


def _candidates() -> list:
    out = []
    for d in gate.iter_cases(None):
        if not (d / gate.LEDGER_NAME).is_file() or not (d / gate.LOG_NAME).is_file():
            print(f"  후보 제외: {d.name} — 원장 또는 로그 부재")
            continue
        out.append(d)
    return out


def pick_baseline() -> tuple:
    """blocking FAIL이 없는 첫 케이스를 대조군으로 반환한다."""
    for d in _candidates():
        rc, fails, rows, _tok, _out = _case_status(d)
        if rc == 0 and not fails:
            return d, rows
        print(f"  후보 제외: {d.name} — exit={rc} blocking-FAIL={sorted(fails) or '없음'}")
    return None, set()


def pick_baseline_for(rows_needed: tuple) -> tuple:
    """지정한 검사 행이 모두 PASS인 첫 케이스를 반환한다."""
    for d in _candidates():
        rc, fails, rows, _tok, _out = _case_status(d)
        missing = [f"{r}={rows.get(r) or '없음'}" for r in rows_needed
                   if rows.get(r) != "PASS"]
        if rc == 0 and not fails and not missing:
            return d, rows
        print(f"  후보 제외: {d.name} — exit={rc} blocking-FAIL={sorted(fails) or '없음'}"
              + (f" · {', '.join(missing)}" if missing else ""))
    return None, {}


def strip_collections(loc: str, live) -> str:
    out = loc
    for c in sorted(live, key=len, reverse=True):
        out = out.replace(c, "")
    return re.sub(r"\s*/\s*$", "", re.sub(r"\s{2,}", " ", out)).strip() or "위치 미상"


def pick_row(case_dir: Path, corpus) -> dict | None:
    """변이 조건을 만족하는 원장 행과 본문 인용 위치 여부를 반환한다.

    body_citation 선언 위치에서 실제로 인용한 행을 우선하고, 없으면 다른 적합한 행을
    고른다. in_seat 값으로 변이에 따라 확인할 검사 행을 구분한다."""
    text = (case_dir / gate.LEDGER_NAME).read_text(encoding="utf-8")
    lines = text.splitlines()
    log = json.loads((case_dir / gate.LOG_NAME).read_text(encoding="utf-8"))
    receipts = gate._receipts(log)
    placeholders = {gate._norm(v) for v in plan_doc.ledger_placeholder().values()}
    plan_f = case_dir / plan_doc.PLAN_NAME
    seat_ids: set = set()
    if plan_f.is_file():
        pt = plan_f.read_text(encoding="utf-8")
        seat_ids = ({c for c, *_ in gate._body_citations(pt)}
                    | {c for c, *_ in gate._pointer_citations(pt)})
    rows, _found, _contracts = gate._ledger_rows(text)
    cands: list = []
    for name, spec, row, _tl in rows:
        cid = gate._cell(row, spec.get("id_column")).strip("`").strip()
        span = gate._cell(row, spec.get("span_column"))
        loc = gate._cell(row, spec.get("location_column"))
        if not cid or not span or not loc or gate._norm(span) in placeholders:
            continue
        if text.count(cid) != 1:            # 여러 행이 나눠 쓰는 id 면 변이가 다른 행까지 흔든다
            continue
        idx = [i for i, ln in enumerate(lines) if cid in ln]
        if len(idx) != 1:
            continue
        colls = sorted(receipts.get(cid) or [])
        if not colls:
            continue
        cands.append((name, spec, row, cid, span, loc, colls, idx[0]))
    # 자리에 서는 후보를 앞으로 당긴다. corpus 되묻기가 후보마다 비싸므로 순서만 바꾸고
    # 나머지 전제는 그대로 하나씩 확인한다(정렬은 안정적이라 같은 무게 안의 순서는 그대로다).
    cands.sort(key=lambda c: c[3] not in seat_ids)
    for name, spec, row, cid, span, loc, colls, lineno in cands:
        bodies = [b for c in colls for b in corpus.bodies(c, cid)]
        if not bodies:
            continue
        if not any(gate._norm(span) in gate._norm(b) for b in bodies):
            continue                        # 대조군에서 이미 안 잡히는 행은 전제가 깨진 것
        if any(gate._norm(loc) in gate._norm(b) for b in bodies):
            continue                        # 위치 값이 본문에도 있으면 span 변이가 반증이 못 된다
        return {"table": name, "spec": spec, "row": row, "line": lines[lineno], "lineno": lineno,
                "cid": cid, "span": span, "loc": loc, "colls": colls, "bodies": len(bodies),
                "in_seat": cid in seat_ids}
    return None


def pick_tree_row(case_dir: Path, corpus) -> dict | None:
    """규범 조건 트리와 트리 밖 원문 줄, 깊이 2 이상 조건이 있는 제약 행을 고른다.

    조건을 모두 만족하는 행이 없으면 대조군 부재를 반환한다."""
    text = (case_dir / gate.LEDGER_NAME).read_text(encoding="utf-8")
    lines = text.splitlines()
    log = json.loads((case_dir / gate.LOG_NAME).read_text(encoding="utf-8"))
    receipts = gate._receipts(log)
    placeholders = {gate._norm(v) for v in plan_doc.ledger_placeholder().values()}
    rows, _found, _contracts = gate._ledger_rows(text)
    for name, spec, row, _tl in rows:
        col = spec.get("condition_column")
        if not col:
            continue
        cid = gate._cell(row, spec.get("id_column")).strip("`").strip()
        cond = gate._cell(row, col)
        if not cid or not cond or gate._norm(cond) in placeholders:
            continue
        if text.count(cid) != 1:
            continue
        idx = [i for i, ln in enumerate(lines) if cid in ln]
        if len(idx) != 1:
            continue
        for coll in sorted(receipts.get(cid) or []):
            for b in corpus.bodies(coll, cid):
                bl = b.split("\n")
                dep = plan_doc.tree_depths(b)
                outside = next((l.strip() for l, d in zip(bl, dep)
                                if d is None and len(l.strip()) > 20 and "|" not in l), "")
                deep = next((l.strip() for l, d in zip(bl, dep)
                             if d and d >= 2 and "|" not in l), "")
                if outside and deep:
                    return {"spec": spec, "line": lines[idx[0]], "lineno": idx[0], "cid": cid,
                            "table": name, "cond": cond, "outside": outside, "deep": deep}
    return None


def pick_body_cite(case_dir: Path) -> dict | None:
    """본문 인용 중 원장에 해당 ID를 가진 행이 정확히 하나인 대상을 고른다.

    해당 원장 행을 삭제했을 때 다른 중복 행이 인용 대응을 유지하지 않도록 한다."""
    plan = case_dir / plan_doc.PLAN_NAME
    if not plan.is_file():
        return None
    lines = (case_dir / gate.LEDGER_NAME).read_text(encoding="utf-8").splitlines()
    for cid, body_line, where in gate._body_citations(plan.read_text(encoding="utf-8")):
        idx = [i for i, ln in enumerate(lines) if cid in ln]
        if len(idx) != 1 or not lines[idx[0]].lstrip().startswith("|"):
            continue
        return {"cid": cid, "lineno": idx[0], "where": where, "body_line": body_line}
    return None


def ungrounded_chunk(log: dict, corpus, terms) -> tuple:
    """식별 어휘를 포함하지 않는 실제 chunk의 컬렉션과 chunkId를 반환한다.

    실제 본문이 있는 후보를 선택해 본문 부재 검사와 식별 어휘 검사를 구분한다."""
    seen = []
    for ax in log.get("axes") or []:
        for pr in ax.get("probes") or []:
            c = pr.get("collection")
            if c and c in corpus.live and c not in seen:
                seen.append(c)
    for coll in seen:
        kind = planning_common.contract_kind_for_collection(coll)
        try:
            pts = planning_common.qscroll(coll, [], limit=32)
        except Exception:                                   # noqa: BLE001
            continue
        for p in pts:
            cid = str(p.get(gate.ID_FIELD) or "")
            body = planning_common.body_of(p, coll, kind) or ""
            if cid and body and not layer_sweep._identity_hit(body, terms):
                return coll, cid
    return "", ""


def cell_index(spec: dict, column) -> int:
    return [str(c) for c in (spec.get("columns") or [])].index(str(column))


def replace_cell(line: str, spec: dict, column, value: str) -> str:
    parts = line.split("|")      # `| a | b |` → parts[0]='' · parts[1..n]=셀 · parts[-1]=''
    parts[1 + cell_index(spec, column)] = f" {value} "
    return "|".join(parts)


def table_at(lines: list) -> dict:
    """물리 줄이 포함된 표를 plan_doc.tables로 찾아 반환한다.

    선언 열 형식·실제 머리글·접힌 열 정보를 함께 사용해 변이할 셀의 위치를 정한다."""
    out: dict = {}
    for t in plan_doc.tables(lines):
        head = t["line"]
        phys = [c.strip() for c in plan_doc.split_cells(lines[head])]
        folded = frozenset(c for c in t["columns"] if c not in phys)
        for k in range(len(t["rows"])):
            out[head + 2 + k] = {"columns": t["columns"], "header": phys, "folded": folded}
    return out


def row_on_line(line: str, row: dict, folded=frozenset()) -> bool:
    """물리 줄의 셀 값이 대상 제약 행과 일치하는지 반환한다.

    행 번호는 표마다 반복될 수 있으므로 비교에 사용하지 않는다. 접힌 열의 값은
    표시되지 않으므로 해당 열을 제외한 셀 값을 비교한다."""
    cells = [c.strip() for c in plan_doc.split_cells(line)]
    want = {plan_doc.bounds_item_column(): row["item"]}
    ev = plan_doc.bounds_evidence_column()
    if ev:
        want[ev] = row["evidence"]
    want.update(row["cells"])
    return all(v in cells for c, v in want.items() if v and c not in folded)


def numeric_target(case_dir: Path, corpus, log: dict) -> dict | None:
    """게이트의 _cited_pool로 대조 가능한 제약 행과 수치 변이 후보를 고른다.

    인용 본문에서 수집한 수치 집합의 최댓값에 1을 더해 변이 후보를 계산한다."""
    doc, heads = gate._bounds_doc(case_dir)
    vform = plan_doc.grounding_value_form_re()
    if doc is None or vform is None:
        return None
    colls = gate._sweep_collections(log)
    receipts = gate._receipts(log)
    cache: dict = {}
    lines = (case_dir / plan_doc.PLAN_NAME).read_text(encoding="utf-8").splitlines()
    cols, _bcols, _dom = plan_doc.bounds_table_cfg()
    tmap = table_at(lines)
    for r in gate._all_bounds_rows(doc, heads):
        vals = {c: v for c, v in r["cells"].items() if vform.fullmatch(v)}
        ids = plan_doc.bounds_identifiers(r["item"])
        if not vals or not ids:
            continue
        pool = gate._cited_pool(r, ids, colls, receipts, corpus, cache)
        if not pool or any(float(v) not in pool for v in vals.values()):
            continue                    # 대조군에서 이미 FAIL이거나 판정 대상이 아닌 행
        idx = [i for i, ln in enumerate(lines)
               if i in tmap and set(cols) <= set(tmap[i]["columns"])
               and row_on_line(ln, r, tmap[i]["folded"])]
        if len(idx) != 1:
            continue                    # 같은 행이 두 줄이면 변이가 다른 줄까지 흔든다
        header = tmap[idx[0]]["header"]
        col, val = sorted(vals.items())[0]
        if col in tmap[idx[0]]["folded"]:
            continue                    # 접어 둔 칸은 그 줄에 글자로 없다 — 바꿔 넣을 자리가 없다
        if [c.strip() for c in plan_doc.split_cells(lines[idx[0]])].count(val) != 1:
            continue                    # 같은 값이 그 줄에 두 번이면 어느 칸을 바꿨는지 갈린다
        off = max(pool) + 1
        off_s = str(int(off)) if float(off).is_integer() else f"{off:.6f}".rstrip("0")
        if not vform.fullmatch(off_s):
            continue                    # 값 칸 형태가 아니면 게이트가 그 칸을 보지 않는다
        return {"lineno": idx[0], "line": lines[idx[0]], "header": header, "col": col,
                "val": val, "off": off_s, "pool": sorted(pool), "ids": ids,
                "axis_id": r["axis_id"], "item": r["item"], "colls": colls}
    return None


def pick_resolved_symbol() -> tuple:
    """케이스의 제약 표에서 식별자를 얻고 현재 corpus에서 해소되는 상수와 정의값을 고른다.

    회수 로그·제약 표에서 후보와 컬렉션을 얻고 probe_identifier 결과의 symbolic 후보를
    resolve_symbol로 해소한다. 정의의 수치 중 이름에 포함된 수를 제외한 값이 있으면
    후보 정보와 빈 설명을 반환한다. 적합한 후보가 없으면 None과 순회한 케이스별
    식별자·파티션 수 설명을 반환한다. 순회 대상이 없을 때는 케이스 없음으로 표시한다."""
    walked = []
    for case_dir in gate.iter_cases(None):
        f = case_dir / gate.LOG_NAME
        if not f.is_file():
            continue
        try:
            log = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        doc, heads = gate._bounds_doc(case_dir)
        colls = gate._sweep_collections(log) if doc is not None else []
        idents = []
        for r in (gate._all_bounds_rows(doc, heads) if doc is not None else []):
            for i in plan_doc.bounds_identifiers(r["item"]):
                if i not in idents:
                    idents.append(i)
        walked.append(f"{case_dir.name}(식별자 {len(idents)} · 파티션 {len(colls)})")
        if not colls or not idents:
            continue
        cache: dict = {}
        for ident in idents:
            rec = bounds_probe.probe_identifier(ident, colls)
            for s in sorted({s for rr in rec["ranges"] for s in rr["symbolic"]}):
                live = bounds_probe.resolve_symbol(s, colls, cache)
                if not live.get("resolved"):
                    continue
                vals = {float(x) for d in (live.get("definitions") or [])
                        for x in re.findall(r"-?\d+(?:\.\d+)?", str(d.get("raw") or ""))}
                probe_vals = vals - {float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", s)}
                if probe_vals:
                    return ({"symbol": s, "case_id": str(log.get("case_id") or case_dir.name),
                             "log": log, "colls": colls, "cache": cache,
                             "probe_vals": probe_vals, "definitions": sorted(vals)}, "")
    return None, " · ".join(walked) or "케이스 없음"


def artifact_targets(case_dir: Path, corpus) -> dict:
    """아티팩트 이름 누락과 종류 불일치 변이에 사용할 표의 셀·이름을 고른다.

    이름 누락 후보는 corpus에서 해소되지 않는지 확인한다. 종류 불일치 후보는 실제
    정의 spec이 대상 칸에 선언된 spec 집합 밖에 있는지 확인한다."""
    plan = case_dir / plan_doc.PLAN_NAME
    if not plan.is_file():
        return {}
    src = plan.read_text(encoding="utf-8")
    lines = src.splitlines()
    doc = plan_doc.Doc.load(plan)
    kinds = plan_doc.artifact_kinds()
    if not kinds:
        return {}

    def declared_specs(kid: str) -> set:
        w = (kinds[kid].get("definition_site") or {}).get("spec")
        return {str(x) for x in (w if isinstance(w, list) else [w]) if x}

    def site_specs(cid: str, name: str, kid: str) -> set:
        """게이트와 같은 해소 경로로 확인한 정의 위치의 spec 집합을 반환한다."""
        out = set()
        for coll, pl in gate._site_confirms(corpus, cid, name, kid, kinds[kid]):
            ck = planning_common.contract_kind_for_collection(coll)
            cn = (planning_common.load_axis_map().get("collection_contracts") or {}).get(ck) or {}
            sf = str(cn.get("spec_field") or "")
            if sf:
                out.add(str(gate._field(pl, sf) or ""))
        return out

    num_c = str((plan_doc.control_artifact_map().get("table") or {}).get("number_column") or "")
    cells_by_line = {}
    for e in plan_doc.artifact_tables(doc):
        tb, base = e["table"], e["table"]["line"]
        for i, r in enumerate(tb["rows"]):
            ln = base + 2 + i
            if ln >= len(lines) or plan_doc.split_cells(lines[ln]) != r:
                continue
            num = str(plan_doc.row_map(tb, r).get(num_c, "")).strip()
            cells_by_line[ln] = (tb, [c for c in plan_doc.artifact_cells(e)
                                      if c["number"] == num])

    out = {}
    probe = "fixtureAbsentArtifactProbe-r99"
    for ln, (tb, cells) in sorted(cells_by_line.items()):
        for c in cells:
            if out.get("name"):
                break
            if not any(site_specs(cid, c["name"], c["kind"]) for cid in c["sites"]):
                continue                      # 현재 정의를 확인할 수 없는 이름은 대조군에서도 FAIL이므로 제외한다
            if any(gate._site_confirms(corpus, cid, probe, c["kind"], kinds[c["kind"]])
                   for cid in c["sites"]):
                continue                      # 심을 표기가 우연히 서면 변이가 무효다
            out["name"] = {"lineno": ln, "line": lines[ln], "columns": tb["columns"],
                           "col": c["column"], "name": c["name"], "probe": probe}
        if out.get("kind"):
            continue
        for c in cells:
            specs = set()
            for cid in c["sites"]:
                specs |= site_specs(cid, c["name"], c["kind"])
            if not specs:
                continue
            for kid, kd in kinds.items():
                col = str(kd.get("column") or "")
                if kid == c["kind"] or col not in tb["columns"]:
                    continue
                if specs & declared_specs(kid):
                    continue                  # 받는 칸의 종류로도 맞으면 어긋남이 아니다
                out["kind"] = {"lineno": ln, "line": lines[ln], "columns": tb["columns"],
                               "col": col, "name": c["name"], "from_kind": c["kind"],
                               "to_kind": kid, "site_specs": sorted(specs),
                               "want_specs": sorted(declared_specs(kid))}
                break
            if out.get("kind"):
                break
    return out


def cached_failure_probes() -> list:
    """한 실행의 공유 캐시가 실패를 사용하는 각 케이스에 전파하는가. 실제 corpus 조회 0건."""
    cases = {
        "reach-first": (["dead-reach"], []),
        "reach-cached": (["dead-reach"], []),
        "reach-unrelated": (["healthy"], []),
        "point-first": (["live"], [("live", "dead-cid")] * 2),
        "point-cached": (["live"], [("live", "dead-cid")] * 2),
        "point-unrelated": (["live"], [("live", "healthy-cid")] * 2),
    }
    original = [("fixture.pass", "blocking", "PASS", "synthetic pass"),
                ("fixture.fail", "advisory", "FAIL", "synthetic fail"),
                ("fixture.skip", "blocking", "SKIP", "synthetic skip")]
    queries = []

    def qscroll(collection, conditions, *, limit=None, page=256):
        cid = conditions[0]["match"]["value"] if conditions else ""
        queries.append((collection, cid))
        if collection == "dead-reach" or cid == "dead-cid":
            raise RuntimeError("synthetic query failure")
        return [{"synthetic": True}]

    def case_rows(case_dir, corpus, **_kwargs):
        for collection, cid in cases[case_dir][1]:
            corpus.points(collection, cid)
        return list(original)

    with patch.object(planning_common, "live_collections", return_value=("live", "healthy")), \
            patch.object(planning_common, "qscroll", side_effect=qscroll), \
            patch.object(planning_common, "qscroll_all", side_effect=qscroll), \
            patch.object(gate, "_read_case_log", return_value={}), \
            patch.object(gate, "_receipt_collections", side_effect=lambda d, **_kw: cases[d][0]), \
            patch.object(gate, "_case_rows", side_effect=case_rows):
        corpus = gate.Corpus()
        results = {name: gate.check_case(name, corpus) for name in cases}

    probes = []
    for name, rows in results.items():
        broken = name in {"reach-first", "reach-cached", "point-first", "point-cached"}
        retrieval = rows[-1]
        ok = retrieval[:3] == ("corpus.retrieval_complete", "blocking", "FAIL" if broken else "PASS")
        if broken:
            ok = ok and all(row[2] == "SKIP" for row in rows[:-1]) and rows[2] == original[2]
            ok = ok and "RuntimeError: synthetic query failure" in retrieval[3]
        else:
            ok = ok and rows[:-1] == original
        probes.append((name, ok, f"회수={retrieval[2]} · 다른 행={[r[2] for r in rows[:-1]]}"))
    for name in ("point-first", "point-cached"):
        probes.append((f"{name}: duplicate", "corpus 회수 실패 1건:" in results[name][-1][3],
                       results[name][-1][3]))
    expected = [("dead-reach", ""), ("healthy", ""), ("live", ""),
                ("live", "dead-cid"), ("live", "healthy-cid")]
    probes.append(("query cache", queries == expected, f"합성 조회 {len(queries)}건: {queries}"))
    return probes


def bounds_query_failure_probes() -> list:
    """제약 조회의 부분 실패도 부재 판정으로 바뀌지 않는가. 실제 corpus 조회 0건."""
    error = {"collection": "unavailable", "query": "fixtureSymbol",
             "error": "RuntimeError: synthetic count failure"}
    definition = {"form": "constant", "raw": "7", "chunk_id": "fixture-definition",
                  "distance": 0}
    variants = {
        "partial": (2, [error], []),
        "total": (0, [error], []),
        "observed-partial": (2, [error], [definition]),
        "healthy-absent": (0, [], []),
        "healthy-defined": (2, [], [definition]),
    }
    probes = []
    with patch.object(planning_common, "live_collections", return_value=("healthy",)), \
            patch.object(gate, "_read_case_log", return_value={}), \
            patch.object(gate, "_receipt_collections", return_value=[]), \
            patch.object(gate, "_bounds_doc", return_value=(object(), [])), \
            patch.object(plan_doc, "bounds_table_cfg", return_value=(
                ["item", "min", "max"], ["min", "max"],
                {"not_recovered": "unrecovered"})), \
            patch.object(plan_doc, "bounds_claims", return_value=[
                {"line": 1, "axis_id": "fixture", "item": "field"}]), \
            patch.object(plan_doc, "bounds_identifiers", return_value=["fixtureSymbol"]), \
            patch.object(plan_doc, "constant_definition_forms", return_value=["constant"]), \
            patch.object(plan_doc, "cell_domain_form_res", return_value={}), \
            patch.object(plan_doc, "is_symbolic_bound", return_value=True), \
            patch.object(plan_doc, "symbol_reference_forms", return_value=["integer"]), \
            patch.object(gate, "_sweep_collections", return_value=["healthy", "unavailable"]), \
            patch.object(gate, "_all_bounds_rows", return_value=[
                {"line": 1, "axis_id": "fixture", "cells": {"min": "fixtureSymbol"}}]):
        for variant, (hits, errors, ranges) in variants.items():
            record = {"hits_total": hits, "errors": errors, "ranges": ranges,
                      "range_receipts": [], "scanned": hits}
            for route in ("not-recovered", "symbolic", "numeric-symbol"):
                cache = {}

                def case_rows(case_dir, corpus, **_kwargs):
                    if route == "not-recovered":
                        return [gate.check_bounds_not_recovered(case_dir, {}, corpus, cache)]
                    if route == "symbolic":
                        return [gate.check_bounds_symbolic(case_dir, {}, corpus, cache)]
                    pool = gate._pool_numbers("fixtureSymbol", ["healthy", "unavailable"],
                                              cache, "integer")
                    assert pool == ({7.0} if ranges else set())
                    return [("fixture.numeric_pool", "blocking", "PASS", "synthetic pool")]

                with patch.object(bounds_probe, "probe_identifier", return_value=record) as query, \
                        patch.object(gate, "_case_rows", side_effect=case_rows):
                    corpus = gate.Corpus()
                    results = [gate.check_case(Path("synthetic"), corpus) for _ in range(2)]
                if errors:
                    ok = all(len(rows) == 1 and rows[0][:3] == (
                        "corpus.retrieval_complete", "blocking", "FAIL")
                        and "synthetic count failure" in rows[0][3] for rows in results)
                else:
                    expected = ("FAIL" if ranges and route != "numeric-symbol" else "PASS")
                    ok = all(len(rows) == 2 and rows[0][2] == expected and rows[-1][:3] == (
                        "corpus.retrieval_complete", "blocking", "PASS") for rows in results)
                ok = ok and query.call_count == 1
                probes.append((f"{variant}/{route}", ok,
                               f"cold/warm 조회 {query.call_count}회 · "
                               f"판정 {[[row[2] for row in rows] for rows in results]}"))
    return probes


def input_contract_probes() -> list:
    """합성 본문으로 실제 CLI의 입력 오류·중단·복구를 확인한다. 원본 corpus 조회 0건."""
    results = []
    with tempfile.TemporaryDirectory(prefix="spectra-span-inputs-") as tmp:
        root = Path(tmp)
        case, logs = root / "case", root / "logs"
        case.mkdir()
        logs.mkdir()
        coll, cid, body = "ran4_ts_sections", "fixture-cid", "Synthetic normative sentence."
        log = {"case_id": "fixture-span", "axes": [{"axis_id": "synthetic",
               "verdict": "not_recovered", "probes": [{"collection": coll,
               "hits": [{"chunkId": cid}]}]}], "cross_layer_joins": [],
               "study": {"trs": []}, "bounds_probes": [], "definition_sites": []}
        log_path, cache_path = case / gate.LOG_NAME, logs / planning_common.BODIES_NAME
        log_path.write_text(json.dumps(log), encoding="utf-8")
        cache_path.write_text(json.dumps({cid: {"collection": coll, "body": body}}),
                              encoding="utf-8")
        parts = []
        for name, spec in plan_doc.evidence_ledger()["tables"].items():
            cols = spec["columns"]
            parts += ["| " + " | ".join(cols) + " |",
                      "| " + " | ".join("---" for _ in cols) + " |"]
            if name == "chunk":
                values = {spec["id_column"]: f"`{cid}`", spec["span_column"]: body,
                          spec["condition_column"]: plan_doc.ledger_placeholder()["no_tree"],
                          spec["location_column"]: coll + " / fixture"}
                parts += ["| " + " | ".join(values.get(c, "fixture") for c in cols) + " |"]
            parts += [""]
        ledger, plan = case / gate.LEDGER_NAME, case / plan_doc.PLAN_NAME
        ledger.write_text("\n".join(parts), encoding="utf-8")
        col = plan_doc.body_citation()["columns"][0]
        plan.write_text(f"| {col} |\n| --- |\n| `{cid}` |\n", encoding="utf-8")
        originals = {p: p.read_bytes() for p in (log_path, cache_path, ledger, plan)}

        def run():
            out = io.StringIO()
            with patch.object(sys, "argv", [str(GATE), "--case-dir", str(case)]), redirect_stdout(out):
                rc = gate.main()
            rows = {}
            for line in out.getvalue().splitlines():
                if line.startswith(("[PASS]", "[FAIL]", "[SKIP]")) and "/" in line:
                    label = line.split(" — ", 1)[0].rsplit("/", 1)[-1]
                    rows[label] = line.split("]", 1)[0][1:]
            return rc, {name for name, status in rows.items() if status == "FAIL"}, rows

        def healthy(label):
            rc, fails, rows = run()
            good = rc == 0 and not fails and rows.get("span.body_cache_receipted") == "PASS"
            results.append((label, good, f"exit={rc}, FAIL={sorted(fails)}"))

        def reject(label, path, data, expected):
            path.write_bytes(data)
            try:
                rc, fails, _rows = run()
                good = rc == 1 and fails == {expected}
                results.append((label, good, f"exit={rc}, FAIL={sorted(fails)}"))
            finally:
                path.write_bytes(originals[path])
            healthy(label + ": 복구")

        def scroll(*_args, **_kwargs):
            return [{"chunkId": cid, "text": body}]

        with patch.object(planning_common, "live_collections", return_value=[coll]), \
                patch.object(planning_common, "qscroll", side_effect=scroll), \
                patch.object(planning_common, "qscroll_all", side_effect=scroll), \
                patch.object(planning_common, "log_dir_ro", return_value=logs), \
                patch.object(planning_common, "log_dir", return_value=logs):
            healthy("정상 CLI")
            with patch.object(planning_common, "live_collections", return_value=[]):
                rc, fails, _rows = run()
                good = rc == 1 and fails == {"corpus.retrieval_complete"}
                results.append(("컬렉션 0건을 검증 통과로 처리하지 않음", good, str(good)))
            healthy("컬렉션 목록 복구")
            for service in ("live_collections", "qscroll", "qscroll_all"):
                for error in (OSError("synthetic query failure"), KeyboardInterrupt("synthetic stop")):
                    with patch.object(planning_common, service, side_effect=error):
                        try:
                            rc, fails, _rows = run()
                            good = isinstance(error, OSError) and rc == 1 and fails == {
                                "corpus.retrieval_complete"}
                        except KeyboardInterrupt:
                            good = isinstance(error, KeyboardInterrupt)
                    results.append((service + ": " + type(error).__name__, good, str(good)))
                    healthy(service + ": 조회 오류/중단 복구")
            bad_logs = [[], True, None, "text", 7, {"case_id": []}, {"case_id": "../bad"},
                        {"axes": {}}, {"axes": [False]}, {"axes": [{"probes": True}]},
                        {"axes": [{"probes": [{"collection": [], "hits": []}]}]},
                        {"axes": [{"probes": [{"hits": [False]}]}]},
                        {"axes": [{"probes": [{"hits": [{"chunkId": []}]}]}]},
                        {"cross_layer_joins": {}}, {"cross_layer_joins": [False]},
                        {"cross_layer_joins": [{"pairs": {}}]},
                        {"cross_layer_joins": [{"pairs": [{"collection": True}]}]},
                        {"study": []}, {"study": {"trs": {}}}, {"study": {"trs": [False]}},
                        {"bounds_probes": [{"receipts": {}}]},
                        {"bounds_probes": [{"receipts": [{"chunkId": []}]}]},
                        {"definition_sites": True}, {"definition_sites": [{"receipts": [False]}]}]
            for n, raw in enumerate(bad_logs, 1):
                reject(f"회수 기록 형식 {n}", log_path, json.dumps(raw).encode(), "artifact.ledger")
            bad_caches = [[], True, None, {"bodies": []}, {cid: True}, {cid: [False]},
                          {cid: {"body": []}}, {cid: {"collection": []}}, {cid: ""},
                          {cid: []}, {"other-cid": body}]
            for n, raw in enumerate(bad_caches, 1):
                reject(f"본문 사전 형식 {n}", cache_path, json.dumps(raw).encode(),
                       "span.body_cache_receipted")
            targets = ((log_path, "artifact.ledger"), (ledger, "artifact.ledger"),
                       (plan, "artifact.plan_doc"), (cache_path, "span.body_cache_receipted"))
            read_text = Path.read_text
            for path, expected in targets:
                reject(path.name + ": UTF-8", path, b"\xff", expected)
                for error in (PermissionError("synthetic denied"), KeyboardInterrupt("synthetic stop")):
                    def fail_one(p, *args, **kwargs):
                        if p == path:
                            raise error
                        return read_text(p, *args, **kwargs)
                    with patch.object(Path, "read_text", fail_one):
                        try:
                            rc, fails, _rows = run()
                            good = isinstance(error, PermissionError) and rc == 1 and fails == {expected}
                        except KeyboardInterrupt:
                            good = isinstance(error, KeyboardInterrupt)
                    results.append((path.name + ": " + type(error).__name__, good, str(good)))
                    healthy(path.name + ": 오류/중단 후 복구")
                for kind in ("directory", "broken-link"):
                    path.unlink()
                    if kind == "directory":
                        path.mkdir()
                    else:
                        path.symlink_to(root / "absent")
                    try:
                        rc, fails, _rows = run()
                        good = rc == 1 and fails == {expected}
                        results.append((path.name + ": " + kind, good, str(good)))
                    finally:
                        path.rmdir() if kind == "directory" else path.unlink()
                        path.write_bytes(originals[path])
                    healthy(path.name + ": 경로 복구")
            reads = []
            def count_read(p, *args, **kwargs):
                if p in originals:
                    reads.append(p)
                return read_text(p, *args, **kwargs)
            with patch.object(Path, "read_text", count_read):
                healthy("정상 CLI 읽기 횟수")
            good = reads.count(log_path) == 2 and reads.count(plan) == 1
            results.append(("공유 회수 기록 1회 + 이름 표시 1회, 본문 1회", good,
                            f"log={reads.count(log_path)}, plan={reads.count(plan)}"))
            changed = copy.deepcopy(log)
            changed["axes"][0]["verdict"] = gate.VERDICT_CLAIM
            log_path.write_text(json.dumps(changed), encoding="utf-8")
            step0 = logs / gate.STEP0_NAME
            for raw in (b"[]", b"\xff", b"{"):
                step0.write_bytes(raw)
                rc, fails, _rows = run()
                good = rc == 1 and fails == {"axis.verdict_grounded"}
                results.append(("손상된 Step 0 판정 근거", good, f"exit={rc}, FAIL={sorted(fails)}"))
            step0.unlink()
            log_path.write_bytes(originals[log_path])
            healthy("최종 복구")
            cache_path.unlink()
            rc, fails, rows = run()
            good = rc == 0 and not fails and rows.get("span.body_cache_receipted") == "SKIP"
            results.append(("선택 본문 사전의 실제 부재는 SKIP", good, str(good)))
    return results


def _run() -> int:
    print(f"=== test_span_provenance_gate v{__version__} ===")
    input_probes = input_contract_probes()
    print("\n=== 합성 입력·중단·복구 규칙 ===")
    for label, ok, detail in input_probes:
        print(f"  [{'PASS' if ok else 'FAIL'}] {label} — {detail}")
    if any(not ok for _label, ok, _detail in input_probes):
        return 1
    print("\n=== 케이스 간 실패 캐시 규칙 ===")
    cache_probes = cached_failure_probes()
    for label, ok, detail in cache_probes:
        print(f"  [{'PASS' if ok else 'FAIL'}] {label} — {detail}")
    if any(not ok for _label, ok, _detail in cache_probes):
        return 1
    print("\n=== 제약 되짚기 조회 실패 규칙 ===")
    bounds_probes = bounds_query_failure_probes()
    for label, ok, detail in bounds_probes:
        print(f"  [{'PASS' if ok else 'FAIL'}] {label} — {detail}")
    if any(not ok for _label, ok, _detail in bounds_probes):
        return 1
    corpus = gate.Corpus()
    print(f"corpus   : {'컬렉션 ' + str(len(corpus.live)) + '건' if corpus.reachable else corpus.reason}")
    if not corpus.reachable:
        print("corpus 에 닿지 못하면 게이트가 SKIP 으로 빠져 변이가 잡히지 않는다 — 무효.")
        return 1

    print("\n=== 형식별 상수 되묻기 반증 ===")
    # 범위의 끝이 상수 이름이면 그 정의값까지 범위로 치는데, 그 되묻기를 어느 선언 형식에서
    # 하는지는 `range_declaration.symbol_reference_forms` 가 정한다. 열거 형식이 나열한
    # 토막은 상수 참조가 아니라 열거값 이름이라, 그것을 상수로 되물으면 corpus 어딘가의 같은
    # 철자 상수가 걸려 이 항목과 무관한 수가 범위로 섞인다. 두 방향으로 확인한다 —
    # 선언된 형식에서는 되묻기가 서고, 선언 밖 형식에서는 서지 않는다.
    sym, walked = pick_resolved_symbol()
    refs = plan_doc.symbol_reference_forms()
    others = [f for f in sorted(plan_doc.range_declaration_res()) if f not in refs]
    if sym is None or not refs or not others:
        print(f"  되묻기 반증 성립 안 함(무효) — 정의가 서고 정의값이 이름 속 수와 겹치지 "
              f"않는 상수를 코퍼스에서 찾지 못했다 · 훑은 케이스 {walked or '(안 훑음)'} · "
              f"되묻는 형식 {refs} · 그 밖 형식 {others}")
        return 1
    ref_form, other_form = refs[0], others[0]
    colls, cache, probe_vals = sym["colls"], sym["cache"], sym["probe_vals"]
    print(f"  상수 `{sym['symbol']}` (케이스 {sym['case_id']} · 정의값 {sym['definitions']})")
    ref_pool = gate._pool_numbers(f"1..{sym['symbol']}", colls, cache, ref_form)
    oth_pool = gate._pool_numbers(f"{sym['symbol']}, 1", colls, cache, other_form)
    sym_bad = []
    for label, want, pool in (
            (f"{ref_form} — 되묻는다고 선언한 형식", True, ref_pool),
            (f"{other_form} — 되묻는다고 선언하지 않은 형식", False, oth_pool)):
        got = bool(probe_vals & pool)
        ok = got is want
        if not ok:
            sym_bad.append(label)
        print(f"  [{'PASS' if ok else 'FAIL'}] {label} — 정의값 {sorted(probe_vals)} 유입 "
              f"기대 {want} · 실제 {got} (범위: {sorted(pool)})")
    if sym_bad:
        print(f"  되묻기가 선언대로 갈리지 않는다 — {sym_bad}")
        return 1

    print("\n=== 물러난 자리표 표기 갈래 반증 ===")
    # 선언 변경 전의 자리표시자와 임의 문구를 구분하는 술어를 합성 문자열로 검사한다.
    # 현재 선언과 일치하는 케이스 대조군이 없어도 실행할 수 있다.
    ph_now = plan_doc.ledger_placeholder()
    axes_now = plan_doc.absence_axes()
    if not ph_now or not axes_now:
        print(f"  갈래 반증 성립 안 함(무효) — 자리표 {len(ph_now)}종 · 부재 축 {len(axes_now)}종")
        return 1
    axis_id = sorted(axes_now)[0]
    ph_bad = []
    for label, cell, want in (
            ("현행 자리표", sorted(ph_now.values())[-1], False),
            ("선언 밖 대상을 단 부재 표기",
             plan_doc.absence_phrase(axis_id, "어느 상태 선언도 이 대상을 적지 않는다"), True),
            ("부재 표기가 아닌 값", "1>for each value in the list:", False),
            ("빈 칸", "", False)):
        got = bool(gate._retired_placeholder(cell))
        ok = got is want
        if not ok:
            ph_bad.append(label)
        print(f"  [{'PASS' if ok else 'FAIL'}] {label} — 기대 {want} · 실제 {got} · "
              f"칸=\"{str(cell)[:44]}\"")
    if ph_bad:
        print(f"  물러난 표기 갈래가 선언대로 갈리지 않는다 — {ph_bad}")
        return 1

    print("\n=== 대조군 선정 ===")
    base, base_rows = pick_baseline()
    if base is None:
        print("blocking FAIL 0건인 케이스가 없다 — 변이 확인이 성립하지 않는다(무효).")
        return 1
    print(f"  대조군: {base.name} · 대조군 blocking 행 "
          f"{ {k: v for k, v in sorted(base_rows.items())} }")

    t = pick_row(base, corpus)
    if t is None:
        print("변이 전제를 만족하는 원장 행 0건 — 확인이 성립하지 않는다(무효).")
        return 1
    spec, line, lineno = t["spec"], t["line"], t["lineno"]
    forged = f"{t['cid']}-FORGED"
    loc_bare = strip_collections(t["loc"], corpus.live)
    print(f"  변이 대상: 표 {t['table']} · 원장 {lineno + 1}행 · chunkId {t['cid']}")
    print(f"    조회 기록 컬렉션 {t['colls']} · 본문 {t['bodies']}건 · 인용 왕복 성립 확인")
    print("    선언된 본문 인용 자리에 이 id 가 서는가: "
          + ("예 — 본문 태그를 함께 갈아 끼우는 변이가 회수 기록 대조 행까지 뒤집는다"
             if t["in_seat"] else
             "아니오 — 그 행의 입력을 이 변이가 손대지 않으므로 기대에서 뺀다"))
    print(f"    위치 {t['loc']!r} → 컬렉션 지운 값 {loc_bare!r}")
    if any(c in loc_bare for c in corpus.live):
        print("  위치 값에서 컬렉션 이름을 못 지웠다 — 조회 기록 변이가 무효다.")
        return 1

    log = json.loads((base / gate.LOG_NAME).read_text(encoding="utf-8"))
    step0 = planning_common.log_dir(log.get("case_id") or "") / gate.STEP0_NAME
    terms = layer_sweep.identity_terms(
        layer_sweep.vocabulary(json.loads(step0.read_text(encoding="utf-8"))))
    bc = pick_body_cite(base)
    print(f"    본문 인용 변이 대상: "
          f"{bc['cid'] + ' (본문 ' + str(bc['body_line']) + '행 ' + bc['where'] + ' → 원장 ' + str(bc['lineno'] + 1) + '행)' if bc else '못 찾음'}")
    ug_coll, ug_cid = ungrounded_chunk(log, corpus, terms)
    print(f"    식별 어휘 {len(terms)}종 · 어휘 없는 실재 chunk "
          f"{ug_coll + '/' + ug_cid if ug_cid else '못 찾음'}")
    num = numeric_target(base, corpus, log)
    print(f"    수치 되짚기 변이 대상: "
          + (f"{num['lineno'] + 1}행 `{num['axis_id']}` {num['col']}=\"{num['val']}\" → "
             f"\"{num['off']}\" (그 자리의 범위 {len(num['pool'])}종, 최대 "
             f"{num['pool'][-1]:g})" if num else "못 찾음"))

    ART_ROWS = ("artifact.name_at_definition_site", "artifact.kind_from_definition_site")
    print("\n=== 아티팩트 대조군 선정 ===")
    art_base, art_rows = pick_baseline_for(ART_ROWS)
    if art_base is None:
        print("  제어 아티팩트 표를 싣고 깨끗한 케이스가 없다 — 두 행의 변이는 무효로 센다.")
        art = {}
    else:
        print(f"  아티팩트 대조군: {art_base.name} · "
              + " · ".join(f"{r}={art_rows.get(r)}" for r in ART_ROWS))
        art = artifact_targets(art_base, corpus)
    print("    아티팩트 변이 대상: " + (
        f"{art['name']['lineno'] + 1}행 [{art['name']['col']}] `{art['name']['name']}` → "
        f"`{art['name']['probe']}`(서지 않음 확인)" if art.get("name") else "이름 변이 자리 못 찾음")
        + " · " + (
        f"{art['kind']['lineno'] + 1}행 `{art['kind']['name']}`({art['kind']['from_kind']}, "
        f"실제 {art['kind']['site_specs']}) → [{art['kind']['col']}] "
        f"{art['kind']['to_kind']} 선언 {art['kind']['want_specs']}"
        if art.get("kind") else "종류 변이 자리 못 찾음"))

    TREE_ROWS = ("ledger.condition_in_tree",)
    print("\n=== 조건 열 대조군 선정 ===")
    tree_base, tree_rows_st = pick_baseline_for(TREE_ROWS)
    if tree_base is None:
        print("  조건 열 판정이 PASS 로 선 깨끗한 케이스가 없다 — 세 변이는 무효로 센다.")
        tr = None
    else:
        print(f"  조건 열 대조군: {tree_base.name} · "
              + " · ".join(f"{r}={tree_rows_st.get(r)}" for r in TREE_ROWS))
        tr = pick_tree_row(tree_base, corpus)
    print("    조건 변이 대상: " + (
        f"{tr['lineno'] + 1}행 [{tr['table']}] `{tr['cid']}` 조건=\"{tr['cond'][:40]}\" · "
        f"트리 밖 줄=\"{tr['outside'][:40]}\" · 깊이 2 이상 줄=\"{tr['deep'][:40]}\""
        if tr else "전제(트리 보유 + 트리 밖 줄 + 깊이 2 이상 줄)를 만족하는 행 못 찾음"))

    def edit_ledger(d: Path, fn) -> bool:
        f = d / gate.LEDGER_NAME
        src = f.read_text(encoding="utf-8")
        ls = src.splitlines()
        fn(ls)
        out = "\n".join(ls) + ("\n" if src.endswith("\n") else "")
        f.write_text(out, encoding="utf-8")
        return out != src

    def retag_body(d: Path, old_id: str, new_id: str) -> None:
        """계획 본문의 인용 ID를 원장 변이와 같은 새 ID로 치환한다.

        본문과 원장의 ID 불일치로 발생하는 별도 검사 FAIL을 방지하고, corpus·회수 기록과의
        불일치 검사 결과를 확인할 수 있게 한다."""
        f = d / plan_doc.PLAN_NAME
        if f.is_file():
            f.write_text(f.read_text(encoding="utf-8").replace(old_id, new_id), encoding="utf-8")

    def m_receipt(d: Path) -> bool:
        def fn(ls):
            ln = replace_cell(line, spec, spec.get("id_column"), f"`{forged}`")
            ls[lineno] = replace_cell(ln, spec, spec.get("location_column"), loc_bare)
        changed = edit_ledger(d, fn)
        retag_body(d, t["cid"], forged)
        return changed

    def m_chunk(d: Path) -> bool:
        changed = edit_ledger(d, lambda ls: ls.__setitem__(
            lineno, replace_cell(line, spec, spec.get("id_column"), f"`{forged}`")))
        retag_body(d, t["cid"], forged)
        return changed

    def m_numeric(d: Path) -> bool:
        """값 칸의 수치를 인용 본문에서 수집한 수치 집합 밖의 값으로 바꾼다.

        숫자 형식은 유지하며, 인용 근거와 값의 대응을 검사하는 행이 실패하는지 확인한다."""
        if num is None:
            return False
        f = d / plan_doc.PLAN_NAME
        src = f.read_text(encoding="utf-8")
        ls = src.splitlines()
        if ls[num["lineno"]] != num["line"]:
            return False
        ls[num["lineno"]] = replace_cell(num["line"], {"columns": num["header"]},
                                         num["col"], num["off"])
        f.write_text("\n".join(ls) + ("\n" if src.endswith("\n") else ""), encoding="utf-8")
        return True

    def m_span(d: Path) -> bool:
        return edit_ledger(d, lambda ls: ls.__setitem__(
            lineno, replace_cell(line, spec, spec.get("span_column"), t["loc"])))

    def m_verdict(d: Path) -> bool:
        """식별 어휘가 없는 근거 hit를 사용한 회수 판정 축을 로그에 추가한다.

        기존 축과 probe를 유지해 다른 축의 회수 기록은 바꾸지 않는다."""
        if not ug_cid:
            return False
        f = d / gate.LOG_NAME
        doc = json.loads(f.read_text(encoding="utf-8"))
        claimed = [a for a in doc.get("axes") or [] if a.get("verdict") == gate.VERDICT_CLAIM]
        if not claimed:
            return False
        doc["axes"].append({
            "axis_id": str(claimed[0].get("axis_id")) + "__ungrounded_probe",
            "verdict": gate.VERDICT_CLAIM,
            "probes": [{"collection": ug_coll, "hits": [{gate.ID_FIELD: ug_cid,
                                                         "disposition": "used"}]}],
        })
        f.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return True

    def m_body_cite_orphan(d: Path) -> bool:
        """본문 인용은 유지하고 해당 chunkId의 원장 행을 삭제한다."""
        if not bc:
            return False
        return edit_ledger(d, lambda ls: ls.pop(bc["lineno"]))

    def m_body_no_seat(d: Path) -> bool:
        """계획 본문을 인용이 없는 내용으로 교체한다."""
        f = d / plan_doc.PLAN_NAME
        if not f.is_file():
            return False
        f.write_text("# 구현 계획\n\n인용 자리 없음.\n", encoding="utf-8")
        return True

    def m_empty_ledger(d: Path) -> bool:
        # 원장 표와 계획 본문을 모두 제거해 내용 판정이 없는 케이스를 만든다.
        # 본문이 남으면 인용 대조가 실행되므로 함께 제거하고 진입점의 무판정 거부를 검사한다.
        f = d / gate.LEDGER_NAME
        f.write_text("# 근거 원장\n\n표 없음.\n", encoding="utf-8")
        pf = d / plan_doc.PLAN_NAME
        if pf.is_file():
            pf.unlink()
        return True

    def m_no_plan(d: Path) -> bool:
        f = d / plan_doc.PLAN_NAME
        if not f.is_file():
            return False
        f.unlink()
        return True

    def m_no_case_dir(d: Path) -> bool:
        shutil.rmtree(d)
        return True

    def m_no_ledger(d: Path) -> bool:
        f = d / gate.LEDGER_NAME
        if not f.is_file():
            return False
        f.unlink()
        return True

    def _edit_plan_row(d: Path, tgt: dict, cellv: str) -> bool:
        f = d / plan_doc.PLAN_NAME
        if not f.is_file() or not tgt:
            return False
        src = f.read_text(encoding="utf-8")
        ls = src.splitlines()
        if tgt["lineno"] >= len(ls) or ls[tgt["lineno"]] != tgt["line"]:
            return False
        ls[tgt["lineno"]] = replace_cell(tgt["line"], {"columns": tgt["columns"]},
                                         tgt["col"], cellv)
        f.write_text("\n".join(ls) + ("\n" if src.endswith("\n") else ""), encoding="utf-8")
        return True

    def m_art_name(d: Path) -> bool:
        """아티팩트 이름을 corpus에서 해소되지 않는 식별자로 바꾼다.

        식별자 형식은 유지하며 정의 위치 검사에서 실패하는지 확인한다."""
        tg = art.get("name")
        if not tg:
            return False
        cur = plan_doc.split_cells(tg["line"])[cell_index({"columns": tg["columns"]}, tg["col"])]
        return _edit_plan_row(d, tg, cur.replace(f"`{tg['name']}`", f"`{tg['probe']}`"))

    def m_art_kind(d: Path) -> bool:
        """현재 종류와 다른 아티팩트 종류에서 확인된 이름을 해당 종류의 칸에 쓴다."""
        tg = art.get("kind")
        return _edit_plan_row(d, tg, f"`{tg['name']}`") if tg else False

    def _edit_cond(d: Path, value: str) -> bool:
        """다른 셀은 유지하고 대상 행의 조건 셀만 변경한다."""
        if not tr:
            return False

        def fn(ls):
            ls[tr["lineno"]] = replace_cell(ls[tr["lineno"]], tr["spec"],
                                            tr["spec"]["condition_column"], value)
        return edit_ledger(d, fn)

    def m_cond_outside(d: Path) -> bool:
        """조건 셀을 원문에 존재하지만 규범 조건 트리에 속하지 않는 줄로 바꾼다.

        본문 인용의 실재 검사와 조건 트리 소속 검사를 구분한다."""
        return _edit_cond(d, tr["outside"]) if tr else False

    def m_cond_deep(d: Path) -> bool:
        """깊이 2 이상의 조건 줄만 기록하고 상위 조건을 생략한다.

        조건 트리 소속 여부뿐 아니라 상위 조건의 포함 여부도 검사하는지 확인한다."""
        return _edit_cond(d, tr["deep"]) if tr else False

    def m_cond_placeholder(d: Path) -> bool:
        """조건 트리가 있는 본문에 선언된 no_tree 자리표를 기록한다.

        허용된 자리표라도 실제 본문의 조건 트리와 모순되면 거절하는지 확인한다."""
        ph = plan_doc.ledger_placeholder().get("no_tree")
        return _edit_cond(d, str(ph)) if (tr and ph) else False

    def m_cond_cut(d: Path) -> bool:
        """최상위 조건까지 연결된 행에 선언된 cut_tree 자리표를 기록한다.

        자리표의 형식만 허용하는 대신 실제 본문이 잘린 상태인지 대조하는지 확인한다."""
        ph = plan_doc.ledger_placeholder().get("cut_tree")
        return _edit_cond(d, str(ph)) if (tr and ph) else False

    def m_body_cache_cut(d: Path) -> bool:
        """케이스가 참조하는 본문 하나를 앞부분만 남긴 임시 본문으로 교체한다."""
        lg = d / gate.LOG_NAME
        if not lg.is_file():
            return False
        log = json.loads(lg.read_text(encoding="utf-8"))
        origin = planning_common.log_dir_ro(str(log.get("case_id") or ""))
        src_p = origin / planning_common.BODIES_NAME
        if not src_p.is_file():
            return False
        raw = json.loads(src_p.read_text(encoding="utf-8"))
        cache = raw.get("bodies") if isinstance(raw, dict) and "bodies" in raw else raw
        receipts = gate._receipts(log)
        led = d / gate.LEDGER_NAME
        if not led.is_file():
            return False
        rows, _found, _contracts = gate._ledger_rows(led.read_text(encoding="utf-8"))
        tgt, head = "", ""
        for _name, spec, row, _line in rows:
            cid = gate._cell(row, spec.get("id_column")).strip("`").strip()
            if not cid or cid not in cache or not receipts.get(cid):
                continue
            body = planning_common.body_text(planning_common.body_entries(cache[cid])[0])
            lines = body.split("\n")
            depths = plan_doc.tree_depths(body)
            first = next((i for i, dep in enumerate(depths) if dep is not None), None)
            # 자를 자리는 임의의 글자 수가 아니라 **규범 조건 트리가 시작되는 줄**이다.
            # 트리 시작 전까지만 남겨 조건 트리가 잘린 본문을 재현한다.
            if first:
                tgt, head = cid, "\n".join(lines[:first])
                break
        if not tgt or not head:
            return False
        cut = {}
        for cid, v in cache.items():
            es = planning_common.body_entries(v)
            cut[cid] = [{"collection": planning_common.body_collection(e),
                         "body": (head if cid == tgt else planning_common.body_text(e))} for e in es]
        # 병렬 검증도 각 실행이 만든 디렉터리만 소유한다.
        log_root = planning_common.log_dir_ro("fixture-root").parent
        log_root.mkdir(parents=True, exist_ok=True)
        planted = Path(tempfile.mkdtemp(prefix=FIXTURE_LOG_PREFIX, dir=log_root))
        fid = planted.name
        PLANTED.append(planted)
        for f in origin.iterdir():
            if f.name != planning_common.BODIES_NAME and f.is_file():
                (planted / f.name).symlink_to(f.resolve())
        (planted / planning_common.BODIES_NAME).write_text(
            json.dumps(cut, ensure_ascii=False), encoding="utf-8")
        log["case_id"] = fid
        lg.write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
        return True

    def m_dead_receipt(d: Path) -> bool:
        """기존 hit를 복사해 현재 corpus에 없는 컬렉션을 참조하는 probe를 추가한다.

        기존 probe는 유지하며 회수 실패가 검사의 FAIL로 보고되는지 확인할 입력을 만든다.
        추가할 수 있는 probe가 없으면 False를 반환한다."""
        f = d / gate.LOG_NAME
        doc = json.loads(f.read_text(encoding="utf-8"))
        live = set(corpus.live)
        for ax in doc.get("axes") or []:
            probes = ax.get("probes") or []
            for pr in probes:
                coll = pr.get("collection")
                hits = [h for h in (pr.get("hits") or []) if h.get(gate.ID_FIELD)]
                dead = f"{coll}__unreachable"
                if not coll or not hits or dead in live:
                    continue
                probes.append({"collection": dead, "hits": [dict(hits[0])]})
                f.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
                return True
        return False

    # 대조군 ID가 body_citation 위치에 있으면 회수 기록 검사도 FAIL로 바뀌어야 한다.
    # pick_row의 실제 인용 위치 판정으로 기대 검사 목록을 정한다.
    retag_rows = ("span.body_citations_recorded",) if t["in_seat"] else ()

    mutations = [
        ("케이스 디렉토리 부재", "지정한 케이스 경로 자체를 지운다",
         "artifact.case_dir", m_no_case_dir),
        ("원장 파일 부재", "02_evidence_ledger.md 를 지운다 — 되짚을 지면 자체가 없음",
         "artifact.ledger", m_no_ledger),
        ("본문 파일 부재", "01_feature_plan.md 를 지운다 — 왕복을 뜰 본문이 없음",
         "artifact.plan_doc", m_no_plan),
        # 원장과 본문의 ID를 함께 바꿔 두 자료 간 대응은 유지한다.
        # 회수 기록 검사에도 영향을 주는지는 retag_rows에 반영하며 FAIL 목록을 정확 대조한다.
        ("조회 기록 미해소 인용", "chunkId 를 조회 기록에 없는 값으로 + 위치 칸에서 컬렉션 이름 제거",
         ("ledger.receipt_resolvable",) + retag_rows, m_receipt),
        ("corpus 에 없는 chunkId", "지어낸 id — 위치 칸의 컬렉션 이름으로 해소만 되고 실재는 없음",
         ("ledger.chunk_present",) + retag_rows, m_chunk),
        ("메타데이터를 인용으로", "verbatim 칸을 그 행의 위치 값으로 교체",
         "ledger.span_in_body", m_span),
        ("인용한 자리에 없는 수", "제약 표 값 칸을 그 행이 인용한 자리의 범위 밖 수로 교체",
         "bounds.numeric_in_cited_evidence", m_numeric),
        ("어휘 없는 근거로 회수 판정", "회수 판정 축을 하나 더 세우고 근거는 식별 어휘 없는 실재 chunk",
         "axis.verdict_grounded", m_verdict),
        ("되짚을 원장 행 없는 본문 인용", "본문이 든 chunkId 의 원장 행 하나를 지운다",
         "span.body_citations_in_ledger", m_body_cite_orphan),
        # 본문 교체로 근거 인용과 정의 위치 참조를 모두 없애면 두 인용 검사가 FAIL이어야 한다.
        # 각 검사의 단독 FAIL은 원장 행 제거와 정의 위치 참조 추가 입력으로 따로 확인한다.
        ("본문 인용 자리 소멸", "본문을 인용 자리 없는 지면으로 갈아 끼운다 — 뜨는 인용 0건",
         ("span.body_citations_in_ledger", "span.body_citations_recorded"), m_body_no_seat),
        ("정의 자리에 서지 않는 아티팩트 표기", "아티팩트 칸 이름을 corpus 어디에도 서지 않는 표기로 교체",
         "artifact.name_at_definition_site", m_art_name, art_base),
        ("남의 종류 자리에서 서는 이름", "그 이름이 실제로 서는 spec 이 받는 칸의 선언 밖인 칸에 옮겨 적는다",
         "artifact.kind_from_definition_site", m_art_kind, art_base),
        ("트리 밖 줄을 조건으로", "조건 칸을 그 본문의 트리 밖 온전한 줄로 교체",
         "ledger.condition_in_tree", m_cond_outside, tree_base),
        ("조상 사슬 벗긴 조건", "깊이 2 이상 트리 줄을 뿌리 조건 없이 혼자 싣는다",
         "ledger.condition_in_tree", m_cond_deep, tree_base),
        ("트리 있는 본문에 트리 없음 자리표", "조건 칸을 선언된 `no_tree` 자리표로 교체",
         "ledger.condition_in_tree", m_cond_placeholder, tree_base),
        ("사슬 닿는 행에 잘림 자리표", "조건 칸을 선언된 `cut_tree` 자리표로 교체",
         "ledger.condition_in_tree", m_cond_cut, tree_base),
        ("조회 기록 자리와 다른 본문을 들고 있음", "케이스가 들고 있는 인용 chunk 본문 하나를 앞부분만 남긴 글로 교체",
         "span.body_cache_receipted", m_body_cache_cut),
        # 존재하지 않는 컬렉션의 회수 실패를 corpus.retrieval_complete의 FAIL로 확인한다.
        ("회수되지 않는 자리를 이름한 조회 기록", "조회 기록에 실재하지 않는 컬렉션을 하나 더 단다 — 왕복이 실패한다",
         "corpus.retrieval_complete", m_dead_receipt),
    ]

    print("\n=== 가드 규칙 반증 ===")
    # case.nothing_adjudicated는 합성 판정 목록으로 직접 확인한다.
    # 산출물 변이는 다른 인용 검사의 FAIL도 만들 수 있으므로, 실제 진입점의 거부도 따로 확인한다.
    bad = []
    fam = gate.PRECONDITION_FAMILY
    probes = [
        ("판정 0건 · 붉은 행 없음", True,
         [(f"{fam}.x", "advisory", "FAIL", ""), ("real.x", "blocking", "SKIP", "")]),
        ("판정 0건이지만 blocking FAIL 이 서 있음", False,
         [(f"{fam}.x", "blocking", "FAIL", ""), ("real.x", "blocking", "SKIP", "")]),
        ("실제 판정이 하나라도 섬", False,
         [(f"{fam}.x", "advisory", "FAIL", ""), ("real.x", "blocking", "PASS", "")]),
    ]
    for label, want, rows in probes:
        got = gate.vacuous(rows)
        ok = got is want
        if not ok:
            bad.append(f"규칙:{label}")
        print(f"  [{'PASS' if ok else 'FAIL'}] {label} — 가드 발동 기대 {want} · 실제 {got}")

    cond_probes = [
        ("조건 열을 선언한 계약이 하나도 없음", False,
         {"chunk": {"columns": ["#", "chunk ID"], "id_column": "chunk ID"}}),
        ("조건 열을 선언한 계약이 하나 있음", True,
         {"chunk": {"columns": ["#", "chunk ID", "조건"], "id_column": "chunk ID",
                    "condition_column": "조건"},
          "join": {"columns": ["#", "chunk ID"], "id_column": "chunk ID"}}),
    ]
    for label, want, contracts in cond_probes:
        got = gate.condition_contract_declared(contracts)
        ok = got is want
        if not ok:
            bad.append(f"규칙:{label}")
        print(f"  [{'PASS' if ok else 'FAIL'}] {label} — 조건 판정 성립 기대 {want} · 실제 {got}")

    d = WORK / "판정_대상_소멸"
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(base, d)
    m_empty_ledger(d)
    rc, fails, _rows, tok, _stdout = run_gate(d)
    ok = rc == 1 and tok
    if not ok:
        bad.append("규칙:판정 대상 소멸 상태가 녹색")
    print(f"  [{'PASS' if ok else 'FAIL'}] 판정 대상 소멸 상태 — 원장 표와 본문 지면을 함께 "
          f"없앤 케이스가 녹색으로 보고되지 않는다 · exit={rc} token={tok} "
          f"먼저 잡은 행={sorted(fails)}")

    rows_of_base = {str(b): r for b, r in
                    ((base, base_rows), (art_base, art_rows), (tree_base, tree_rows_st))
                    if b is not None}

    print("\n=== 변이별 반증력 ===")
    for entry in mutations:
        name, what, expect, fn = entry[:4]
        # 다섯째 자리는 이 변이만의 대조군이다. 케이스마다 있을 수도 없을 수도 있는 지면을
        # 보는 행은 그 지면을 싣는 케이스에서만 변이가 성립한다(pick_baseline_for).
        mut_base = entry[4] if len(entry) > 4 else base
        d = WORK / re.sub(r"\W+", "_", name)
        if d.exists():
            shutil.rmtree(d)
        if mut_base is None:
            print(f"  [무효] {name} — {what}")
            print("        이 변이의 대조군이 없다 — 적어 둔 행이 PASS 로 선 깨끗한 케이스 0건")
            bad.append(name)
            continue
        shutil.copytree(mut_base, d)
        changed = fn(d)
        rc, fails, _rows, tok, stdout = run_gate(d)
        exp = {expect} if isinstance(expect, str) else set(expect)
        mut_rows = rows_of_base.get(str(mut_base), base_rows)
        pre = {r: mut_rows.get(r, "없음(결손 시에만 서는 행)") for r in sorted(exp)}
        dirty = [f"{r}={v}" for r, v in pre.items() if v in ("FAIL", "SKIP")]
        if not changed:
            verdict, note = "무효", "변이가 파일에 적용되지 않았다"
        elif dirty:
            verdict, note = "무효", f"대조군에서 이미 붉거나 SKIP 이었다: {'; '.join(dirty)}"
        elif not (rc == 1 and tok and exp <= fails):
            verdict, note = "FAIL", f"깨뜨렸는데 뒤집히지 않은 검사: {sorted(exp - fails)}"
        elif fails - exp:
            verdict, note = "FAIL", f"엉뚱한 검사까지 붉어졌다: {sorted(fails - exp)}"
        else:
            verdict, note = "PASS", ("그 검사만 뒤집혔다" if len(exp) == 1
                                     else f"적어 둔 {len(exp)}행만 뒤집혔다")
        if verdict != "PASS":
            bad.append(name)
        print(f"  [{verdict}] {name} — {what}")
        print(f"        기대 {' · '.join(sorted(exp))}"
              f"(대조군 {', '.join(f'{r}={v}' for r, v in pre.items())}) · "
              f"실제 exit={rc} token={tok} blocking-FAIL={sorted(fails)} · {note}")
        if verdict != "PASS":
            print(stdout)

    print("\n=== 값 칸 주장 심어 양방향 반증 ===")
    # '근거 못 찾음'·'상수 이름' 두 갈래는 대조군에 대상 행이 0건(SKIP)이라 변이로 닿지 않는다.
    # 없는 대상을 두고 "안 잡혔다" 를 확인하는 것은 아무 말도 아니므로, 행을 심어 두 방향으로
    # 본다 — 깨진 주장을 심으면 그 검사만 FAIL로 판정되고, 성한 주장을 심으면 통과해야 한다. 한 방향만
    # 보면 무엇을 넣어도 FAIL로 판정되는 검사와 구분되지 않는다. 심는 값도 지어내지 않는다: 있는
    # 표기·없는 표기·정의 있는 상수·정의 없는 상수 넷을 심기 전에 corpus 에 물어 확인한다.
    inj_bad: list = []
    _cols, _bcols, _dom = plan_doc.bounds_table_cfg()
    delim = str(plan_doc.constraint_bounds().get("identifier_form") or "")
    nr_lit = _dom.get("not_recovered", "")
    nb_lit = _dom.get("no_bound_in_spec", "")
    if num is None or not delim or not nr_lit or not nb_lit or len(_bcols) < 2 or not _cols:
        print("  행을 심을 자리를 못 잡았다(무효) — 대상 행 · 식별자 표기 · 값 어휘 선언 필요")
        return 1
    icache: dict = {}
    dead_id = "fixtureAbsentIdentifierProbe-r99"
    dead_sym = "fixtureUndefinedSymbolProbe-r99"
    live_id = num["ids"][0]
    live_rec = gate._probe_ranges(live_id, num["colls"], icache)
    dead_rec = gate._probe_ranges(dead_id, num["colls"], icache)
    sym_live = bounds_probe.resolve_symbol(sym["symbol"], num["colls"], icache)
    sym_dead = bounds_probe.resolve_symbol(dead_sym, num["colls"], icache)
    prem = []
    if not live_rec["ranges"]:
        prem.append(f"`{live_id}` 를 지금 물으면 범위가 없다 — '못 찾음' 이 거짓이 되지 않는다")
    if dead_rec["ranges"] or dead_rec["errors"]:
        prem.append(f"`{dead_id}` 가 실제로 걸린다 — 범위 {len(dead_rec['ranges'])}건 · "
                    f"조회 오류 {len(dead_rec['errors'])}건")
    if not sym_live["resolved"]:
        prem.append(f"`{sym['symbol']}` 의 정의가 이 케이스가 뒤진 파티션에서 서지 않는다")
    if sym_dead["resolved"]:
        prem.append(f"`{dead_sym}` 이 실제로 정의돼 있다")
    if prem:
        print("  심기 전제가 깨졌다(무효) — " + " · ".join(prem))
        return 1
    print(f"  심을 값: 있는 표기 `{live_id}`(범위 {len(live_rec['ranges'])}건) · "
          f"없는 표기 `{dead_id}`(hit {dead_rec['hits_total']}건) · "
          f"정의 있는 상수 `{sym['symbol']}` · 정의 없는 상수 `{dead_sym}`")
    item_col = _cols[0]
    injections = [
        ("'근거 못 찾음' + 지금 물으면 나오는 표기", "bounds.not_recovered_absent", True,
         {item_col: f"{delim}{live_id}{delim}", _bcols[0]: nr_lit, _bcols[1]: nr_lit}),
        ("'근거 못 찾음' + 지금 물어도 없는 표기", "bounds.not_recovered_absent", False,
         {item_col: f"{delim}{dead_id}{delim}", _bcols[0]: nr_lit, _bcols[1]: nr_lit}),
        ("'상수 이름' + 정의가 corpus 에 있는 상수", "bounds.symbolic_out_of_corpus", True,
         {_bcols[0]: sym["symbol"], _bcols[1]: nb_lit}),
        ("'상수 이름' + 정의가 corpus 에 없는 상수", "bounds.symbolic_out_of_corpus", False,
         {_bcols[0]: dead_sym, _bcols[1]: nb_lit}),
    ]
    for label, expect, broken, repl in injections:
        d = WORK / re.sub(r"\W+", "_", label)
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(base, d)
        f = d / plan_doc.PLAN_NAME
        src = f.read_text(encoding="utf-8")
        ls = src.splitlines()
        if ls[num["lineno"]] != num["line"]:
            print(f"  [FAIL] {label} — 심을 자리를 놓쳤다(무효)")
            inj_bad.append(label)
            continue
        forged = num["line"]
        for c, v in repl.items():
            forged = replace_cell(forged, {"columns": num["header"]}, c, v)
        ls.insert(num["lineno"] + 1, forged)
        f.write_text("\n".join(ls) + ("\n" if src.endswith("\n") else ""), encoding="utf-8")
        rc, fails, rows, tok, stdout = run_gate(d)
        got = rows.get(expect, "없음")
        base_status = base_rows.get(expect, "없음")
        ok = (rc == 1 and tok and fails == {expect}) if broken \
            else (rc == 0 and not fails and got == "PASS")
        if not ok:
            inj_bad.append(label)
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}")
        print(f"        기대 {expect}={'FAIL' if broken else 'PASS'}(대조군 {base_status}) · "
              f"실제 {got} · exit={rc} token={tok} blocking-FAIL={sorted(fails)}")
        if not ok:
            print(stdout)
    bad += inj_bad

    print("\n=== 가리키는 자리 심어 양방향 반증 ===")
    # 정의 위치 참조는 원장 행을 요구하지 않으므로 회수 기록 검사로 별도 대조한다.
    # 대조군에 해당 열이 없어도 합성 표를 추가해 확인한다. 기록 안 ID는 통과하고
    # 기록 밖 ID는 span.body_citations_recorded만 FAIL이어야 한다.
    ptr_bad: list = []
    ptr_cols = gate._seat_surfaces("pointer_column_sources")
    base_log = json.loads((base / gate.LOG_NAME).read_text(encoding="utf-8"))
    base_rec = gate._receipts(base_log)
    base_plan = (base / plan_doc.PLAN_NAME).read_text(encoding="utf-8")
    base_led = (base / gate.LEDGER_NAME).read_text(encoding="utf-8")
    live_ptr = next((c for c in sorted(base_rec) if c in base_plan), "")
    dead_ptr = "fixtureUnrecordedChunkProbe-r99-001"
    prem = []
    if not ptr_cols:
        prem.append("가리키는 자리 열이 선언에서 풀리지 않는다")
    if not live_ptr:
        prem.append("회수 기록 안에 있으면서 본문에도 서 있는 chunkId 를 못 골랐다")
    if dead_ptr in base_rec or dead_ptr in base_plan or dead_ptr in base_led:
        prem.append(f"`{dead_ptr}` 가 대조군에 이미 있다 — 기록 밖 값이 되지 못한다")
    if prem:
        print("  심기 전제가 깨졌다(무효) — " + " · ".join(prem))
        return 1
    ptr_col = ptr_cols[0]
    print(f"  심을 자리: 표 열 「{ptr_col}」 · 기록 안 `{live_ptr}` · 기록 밖 `{dead_ptr}` "
          f"(대조군 기록 chunkId {len(base_rec)}종)")
    ptr_injections = [
        ("가리키는 자리 + 회수 기록 안 chunkId", "span.body_citations_recorded", False, live_ptr),
        ("가리키는 자리 + 회수 기록 밖 chunkId", "span.body_citations_recorded", True, dead_ptr),
    ]
    for label, expect, broken, cid in ptr_injections:
        d = WORK / re.sub(r"\W+", "_", label)
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(base, d)
        f = d / plan_doc.PLAN_NAME
        src = f.read_text(encoding="utf-8")
        table = (f"\n| 단계 | {ptr_col} |\n| --- | --- |\n"
                 f"| 픽스처가 심은 행 | `{cid}` |\n")
        f.write_text(src + table, encoding="utf-8")
        rc, fails, rows, tok, stdout = run_gate(d)
        got = rows.get(expect, "없음")
        base_status = base_rows.get(expect, "없음")
        ok = (rc == 1 and tok and fails == {expect}) if broken \
            else (rc == 0 and not fails and got == "PASS")
        if not ok:
            ptr_bad.append(label)
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}")
        print(f"        기대 {expect}={'FAIL' if broken else 'PASS'}(대조군 {base_status}) · "
              f"실제 {got} · exit={rc} token={tok} blocking-FAIL={sorted(fails)}")
        if not ok:
            print(stdout)
    bad += ptr_bad

    total = (len(mutations) + len(probes) + len(cond_probes) + len(injections)
             + len(ptr_injections) + len(cache_probes) + len(bounds_probes) + len(input_probes) + 1)
    print(f"\n[요약] 확인 {total}건(변이 {len(mutations)} · 심기 "
          f"{len(injections) + len(ptr_injections)} · "
          f"가드 규칙 {len(probes) + len(cond_probes) + 1} · 캐시 규칙 {len(cache_probes)} · "
          f"제약 조회 규칙 {len(bounds_probes)} · 입력 규칙 {len(input_probes)}) "
          f"중 반증 확인 {total - len(bad)}건, 미확인 {len(bad)}건")
    return 1 if bad else 0


def main() -> int:
    global WORK
    with tempfile.TemporaryDirectory(prefix="fp-span-gate-") as tmp:
        WORK = Path(tmp)
        try:
            return _run()
        finally:
            while PLANTED:
                try:
                    shutil.rmtree(PLANTED[-1])
                except FileNotFoundError:
                    pass
                PLANTED.pop()


if __name__ == "__main__":
    raise SystemExit(main())
