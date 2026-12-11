# -*- coding: utf-8 -*-
"""발행 전 검증 함수(synthesize.assert_*)의 정상·오류 입력 검사.

값 범위 미확보 주장과 인용 기록을 검증하는 함수가 오류 입력에서 SystemExit를 발생시키고,
정상 입력에서는 반환하는지 확인한다. 조회 실패와 정상 부재, 실제 조회 기록과 단순 본문
캐시를 구분하며 입력과 판정의 보존 여부도 검사한다.

표시 문자열·상수 표기·식별자 구분자는 축 지도 선언에서 읽는다. bounds_probe.verdict_for의
다섯 판정 중 중단 대상 세 가지와 허용 대상 absent/no_range를 모두 대조한다.

실행: python3 scripts/capability/feature-planning/test_publish_assertions.py
exit 0 = 이 파일의 모든 정상·오류 입력이 기대한 결과와 일치, exit 1 = 불일치가 한 건 이상.
"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_doc  # noqa: E402
import synthesize as S  # noqa: E402
import check_feature_decidability as D  # noqa: E402
import planning_common  # noqa: E402

CB = plan_doc.constraint_bounds()
DOM = (CB.get("table") or {}).get("cell_domain") or {}
NR = str(DOM.get("not_recovered") or "")
NO_BOUND = str(DOM.get("no_bound_in_spec") or "")
DELIM = str(CB.get("identifier_form") or "")
assert NR and DELIM, "cell_domain.not_recovered / identifier_form 선언이 없다 — 시험 성립 불가"

IDENT = "fixtureBoundsIdentifier-r99"
ITEM = f"보고 주기 상한 {DELIM}{IDENT}{DELIM}"


def synth_with(item: str, lo: str, hi: str) -> dict:
    """제약 행 하나를 포함하는 합성 입력을 반환한다. 검증 대상은 axes[*].bounds[*]이다."""
    return {"axes": {"mac": {"bounds": [{"item": item, "min": lo, "max": hi,
                                         "unit": "ms", "evidence": ""}]}}}


def step5_with(verdict: str, **extra) -> dict:
    rec = {"identifier": IDENT, "verdict": verdict, "ranges": [], "symbols": []}
    rec.update(extra)
    return {"identifiers": [rec]}


def raised(fn) -> tuple[bool, str]:
    """SystemExit 발생 여부와 사유를 별도로 반환한다. 빈 사유도 중단이다."""
    try:
        fn()
    except SystemExit as e:
        return True, str(e)
    return False, ""


def exit_signal_probes() -> list:
    """정상 반환과 빈 사유·None·0의 SystemExit를 구분하는 합성 대조군."""
    def signal(code):
        raise SystemExit(code)

    probes = [
        ("normal", lambda: None, False, ""),
        ("empty", lambda: signal(""), True, ""),
        ("none", lambda: signal(None), True, "None"),
        ("zero", lambda: signal(0), True, "0"),
    ]
    out = []
    for name, fn, expected_stop, expected_reason in probes:
        stopped, reason = raised(fn)
        out.append((name, stopped == expected_stop and reason == expected_reason))
    return out


# --- 제약값 되짚기 단언 -------------------------------------------------------
RANGE_FOUND = step5_with("range_found",
                         ranges=[{"raw": "INTEGER (1..8)", "form": "integer",
                                  "symbolic": [], "distance": 0}])
RANGE_SYM = step5_with("range_symbolic_out_of_corpus",
                       ranges=[{"raw": "INTEGER (1..maxFixtureSymbol-r99)",
                                "form": "integer",
                                "symbolic": ["maxFixtureSymbol-r99"], "distance": 0}],
                       symbols=[{"symbol": "maxFixtureSymbol-r99",
                                 "resolved": False, "definitions": []}])

BOUNDS_CASES = [
    # (이름, 무엇을 만든 입력인가, synth, step5, 멈춰야 하는가)
    ("대조군 — 되짚어도 없더라",
     f"'{NR}' 를 적었고 되짚기 판정이 `absent` — 찾아봤고 없었다",
     synth_with(ITEM, NR, NR), step5_with("absent"), False),
    ("대조군 — 되짚었으나 범위 표기가 없더라",
     f"'{NR}' 를 적었고 되짚기 판정이 `no_range` — 자리는 있으나 범위가 안 적혀 있다",
     synth_with(ITEM, NR, NR), step5_with("no_range"), False),
    ("대조군 — 미회수 주장이 아예 없음",
     "값을 적은 행은 되짚기 기록이 없어도 막지 않는다 — 막는 것은 미회수 주장뿐",
     synth_with(ITEM, "1", "8"), {"identifiers": []}, False),
    ("되물을 표기 없는 미회수 주장",
     f"항목 칸에서 표준 표기를 걷어냄 — 무엇으로 찾았는지 말할 수 없다(그러면 '{NO_BOUND}')",
     synth_with("보고 주기 상한", NR, NR), step5_with("absent"), True),
    ("되짚기 기록에 없는 식별자",
     "표가 되짚기보다 새롭다 — 이 표기는 되짚어 본 적이 없다",
     synth_with(ITEM, NR, NR), {"identifiers": []}, True),
    ("corpus 에 값 범위가 있는데 미회수 주장",
     "찾을 수 있는 값을 찾을 수 없는 값으로 적었다",
     synth_with(ITEM, NR, NR), RANGE_FOUND, True),
    ("범위의 끝이 corpus 밖 상수",
     "미회수가 아니라 '저 상수를 저기서 찾아라' 다 — 구현자에게 전혀 다른 상태",
     synth_with(ITEM, NR, NR), RANGE_SYM, True),
    ("되짚기 조회 자체가 실패",
     "실패한 질의는 부재의 근거가 되지 못한다",
     synth_with(ITEM, NR, NR), step5_with("probe_error"), True),
]


# --- 지속층 인용 기록 단언 ----------------------------------------------------
CITE_OK = "TS-38331-Rel-18-0001"
CITE_MISSING = "TS-38331-Rel-18-9999"


def synth_cite(cid: str) -> dict:
    return {"axes": {"mac": {"actions": [{"text": "하위 계층 보고", "evidence": cid}]}}}


CITE_CASES = [
    ("대조군 — 회수 기록 안의 인용", "본문 인용이 회수 기록에 있는 chunkId",
     synth_cite(CITE_OK), {CITE_OK: ({}, {}, {})}, False),
    ("회수 기록에 없는 인용", "본문에는 남고 원장에서는 사라지는 인용 — 조용한 누락",
     synth_cite(CITE_MISSING), {CITE_OK: ({}, {}, {})}, True),
]


# --- 선언이 사라지면 어디가 잡는가 -------------------------------------------
RECOVERED_SURFACE = {v: k for k, v in plan_doc.verdict_surfaces().items()}[planning_common.VERDICT_RECOVERED]

PLAN_STUB = f"""# 01 feature plan — FIXTURE

### 매체 접근 제어 {DELIM}mac{DELIM}

{plan_doc.verdict_label()}: {RECOVERED_SURFACE}

#### {plan_doc.item_label('constraint_bounds')}

| {' | '.join(str(c) for c in ((CB.get('table') or {}).get('columns') or []))} |
| {' | '.join('---' for _ in ((CB.get('table') or {}).get('columns') or []))} |
| {ITEM} | {NR} | {NR} | ms | {NR} |
"""


def declaration_removed_probe() -> tuple:
    """not_recovered 선언이 없을 때 단언과 독자 계약 검사의 반환을 함께 확인한다.

    선언을 제거하면 발행 단언은 대조를 생략하고, 같은 상태의 값 칸 부류 검사는
    FAIL을 반환하는지 검사한다."""
    orig = plan_doc.constraint_bounds
    stripped = copy.deepcopy(CB)
    ((stripped.get("table") or {}).get("cell_domain") or {}).pop("not_recovered", None)
    try:
        plan_doc.constraint_bounds = lambda: stripped
        quiet = not raised(lambda: S.assert_bounds_recovered(
            synth_with(ITEM, NR, NR), RANGE_FOUND))[0]
        doc = plan_doc.Doc(PLAN_STUB)
        row = D.check_bounds_domain(doc, D.axis_heads(doc))
    finally:
        plan_doc.constraint_bounds = orig
    return quiet, row


def citation_priority_probes() -> list:
    """used 조회 기록의 표시 누락과 dropped 결과의 잘못된 승격을 합성 입력으로 검사한다.

    used 23건 중 마지막 결과를 인용하고 표시 상한을 16으로 설정한다. 입력의
    처분·본문·순서와 표시 상한을 유지하면서 인용한 결과가 직렬화되는지 확인한다.
    """
    aid, coll, top = "phy_channels", "ran1_ts_sections", 16
    ids = [f"fixture-{i}" for i in range(23)]
    hits = [{"chunkId": cid, "disposition": "used", "reason": "본문 식별 어휘 일치",
             "spec": "38.211", "sectionNumber": str(i), "score": None}
            for i, cid in enumerate(ids)]
    hits += [{"chunkId": f"dropped-{i}", "disposition": "dropped",
              "reason": "feature 식별 어휘 없음", "spec": "38.211",
              "sectionNumber": f"drop-{i}"} for i in range(3)]
    axis = {"axis_id": aid, "verdict": planning_common.VERDICT_RECOVERED,
            "probes": [{"kind": "lexical", "collection": coll,
                        "query": "PUSCH", "hits": hits}], "census": []}
    sweep = {"axes": [axis]}
    bodies = S.Bodies({cid: [{"collection": coll, "body": f"PUSCH 본문 {cid}"}]
                       for cid in ids})
    target = ids[-1]
    synth = {"axes": {aid: {"actions": [{"evidence": [ids[top - 1], target]}]}}}
    original = copy.deepcopy((sweep, bodies, synth))
    baseline = {"axes": [S._axis_entry(axis, top)]}
    keys = S._required_used_keys(synth, baseline, sweep, bodies)
    fixed = {"axes": [S._axis_entry(axis, top, keys)]}
    before = S._log_chunk_index(baseline)
    after = S._log_chunk_index(fixed)
    stopped, _ = raised(lambda: S.assert_citations_recorded(synth, before))
    fixed_stop, _ = raised(lambda: S.assert_citations_recorded(synth, after))
    out = [
        ("실used 표시유실 양성 재현", stopped and target not in before),
        ("인용된 실used 두자리 보존", not fixed_stop and {target, ids[top - 1]} <= set(after)),
        ("원 top과 생략회계 유지", baseline["axes"][0]["serialized"] == fixed["axes"][0]["serialized"]
         and len(fixed["axes"][0]["probes"][0]["hits"]) == top),
        ("원 회수·본문·합성 입력 불변", (sweep, bodies, synth) == original),
    ]

    def rejected(cid, raw=sweep, cache=bodies):
        return raised(lambda: S._required_used_keys(synth_cite(cid), baseline, raw, cache))[0]

    out += [("dropped 승격 거절", rejected("dropped-0")),
            ("미회수 인용 거절", rejected("never-retrieved")),
            ("정확 본문 부재 거절", rejected(target, cache=S.Bodies()))]
    wrong = S.Bodies({target: [{"collection": "another_collection", "body": "PUSCH"}]})
    out.append(("다른 collection 본문 대체 거절", rejected(target, cache=wrong)))
    body_only = S.Bodies(copy.deepcopy(bodies))
    body_only.put("never-retrieved", coll, "PUSCH")
    out.append(("본문만 있는 근거 승격 거절", rejected("never-retrieved", cache=body_only)))
    ambiguous = copy.deepcopy(sweep)
    other_probe = copy.deepcopy(axis["probes"][0])
    other_probe["collection"] = "another_collection"
    ambiguous["axes"][0]["probes"].append(other_probe)
    out.append(("bare ID의 collection 모호성 거절", rejected(target, raw=ambiguous)))
    bound = synth_cite(target)
    bound["evidence_bindings"] = {target: {
        "collection": coll,
        "body_sha256": S.sha256_bytes(bodies.at(target, coll).encode("utf-8"))}}
    keys_bound = S._required_used_keys(bound, baseline, ambiguous, bodies)
    out.append(("명시 collection·본문 SHA의 실제used binding 허용",
                keys_bound == frozenset({(aid, coll, target)})))
    wrong_hash = copy.deepcopy(bound)
    wrong_hash["evidence_bindings"][target]["body_sha256"] = "0" * 64
    out.append(("명시 binding의 본문 SHA 불일치 거절",
                raised(lambda: S._required_used_keys(wrong_hash, baseline, ambiguous, bodies))[0]))
    wrong_collection = copy.deepcopy(bound)
    wrong_collection["evidence_bindings"][target]["collection"] = "never-retrieved"
    out.append(("명시 binding만으로 미회수 collection 승격 거절",
                raised(lambda: S._required_used_keys(wrong_collection, baseline, ambiguous, bodies))[0]))
    dropped_bound = synth_cite("dropped-0")
    dropped_cache = S.Bodies(copy.deepcopy(bodies))
    dropped_cache.put("dropped-0", coll, "PUSCH dropped 본문")
    dropped_bound["evidence_bindings"] = {"dropped-0": {
        "collection": coll, "body_sha256": S.sha256_bytes("PUSCH dropped 본문".encode())}}
    out.append(("명시 binding·본문이 있어도 dropped 승격 거절",
                raised(lambda: S._required_used_keys(dropped_bound, baseline, sweep, dropped_cache))[0]))
    alternate = S.Bodies(copy.deepcopy(bodies))
    alternate.put(target, "another_collection", "다른 실제 본문 PUSCH")
    pick_other = copy.deepcopy(bound)
    pick_other["evidence_bindings"][target] = {
        "collection": "another_collection",
        "body_sha256": S.sha256_bytes("다른 실제 본문 PUSCH".encode())}
    selected_log = {"axes": [S._axis_entry(ambiguous["axes"][0], top,
        S._required_used_keys(pick_other, baseline, ambiguous, alternate))],
        "evidence_bindings": pick_other["evidence_bindings"]}
    out.append(("색인이 첫 collection 대신 명시 binding을 사용",
                S._log_chunk_index(selected_log)[target][1]["collection"] == "another_collection"))
    selected_hits = S._cited_hits(selected_log["axes"][0], alternate, ["PUSCH"],
                                   top, {target}, pick_other["evidence_bindings"])
    out.append(("표·원장 span도 명시 collection 본문에서 생성",
                next(r for r in selected_hits if r["chunkId"] == target)["collection"]
                == "another_collection"))
    bad_key = frozenset({(aid, coll, "dropped-0")})
    out.append(("우선key만으로 dropped 처분변경 불가",
                "dropped-0" not in S._log_chunk_index({"axes": [S._axis_entry(axis, top, bad_key)]})))
    wrong_key = frozenset({(aid, "another_collection", target)})
    out.append(("다른 collection의 우선key 무효",
                S._axis_entry(axis, top, wrong_key) == baseline["axes"][0]))

    overflow = {"axes": {aid: {"actions": [{"evidence": ids[:top + 1]}]}}}
    too_many = S._required_used_keys(overflow, baseline, sweep, bodies)
    out.append(("필수 서로다른 자리 top초과 거절",
                raised(lambda: S._axis_entry(axis, top, too_many))[0]))
    variants = copy.deepcopy(axis)
    variants["probes"][0]["hits"] = [
        dict(hits[0], chunkId="same-Rel-18"), dict(hits[0], chunkId="same-Rel-19"), hits[1]]
    variant_keys = frozenset({(aid, coll, "same-Rel-18"), (aid, coll, "same-Rel-19")})
    variant_result = S._axis_entry(variants, 1, variant_keys)
    out.append(("동일자리 release변종은 한자리 예산",
                {h["chunkId"] for h in variant_result["probes"][0]["hits"]}
                == {"same-Rel-18", "same-Rel-19"}
                and variant_result["serialized"]["omitted_over_top"] == 1))
    duplicates = copy.deepcopy(axis)
    duplicates["probes"][0]["hits"].append(copy.deepcopy(hits[22]))
    duplicate_result = S._axis_entry(duplicates, top, keys)
    out.append(("실used 중복회계 유지",
                duplicate_result["serialized"]["omitted_duplicate"] == 1
                and duplicate_result["serialized"]["used_hits"] == top))

    # 다른 채널의 원 회수 기록이 있으면 축 dropped/body cache 를 used 로 만들 필요가 없다.
    other_log = dict(baseline, bounds_probes=[
        {"axis_ids": [aid], "receipts": [{"chunkId": "dropped-0", "collection": coll}]}])
    out.append(("되짚기 채널 인용의 축재승격 없음",
                not S._required_used_keys(synth_cite("dropped-0"), other_log, sweep, S.Bodies())))
    definition_log = dict(baseline, definition_sites=[
        {"query": "fixtureDefinition", "receipts": [
            {"chunkId": "never-retrieved", "collection": coll, "axis_id": aid}]}])
    out.append(("정의자리 채널 인용의 축재승격 없음",
                not S._required_used_keys(synth_cite("never-retrieved"), definition_log,
                                          sweep, S.Bodies())))
    return out


def release_metadata_probes() -> list:
    """조회 기록의 컬렉션·본문 SHA·현재 포인트가 일치할 때만 release 메타데이터를 근거로 사용하는지 검사한다."""
    import hashlib
    from unittest.mock import patch
    registry = S.release_registry
    cid, coll, body = "fixture-section", "ran2_ts_sections", "actual complete source body"
    point = {"chunkId": cid, "isLatest": True, "specReleases": ["Rel-19"], "text": body}
    log = {"axes": [{"probes": [{"collection": coll, "hits": [
        {"chunkId": cid, "disposition": "used"}]}]}]}
    bodies = {cid: [{"collection": coll, "body": body}]}
    bound = {"collection": coll, "body_sha256": hashlib.sha256(body.encode()).hexdigest()}
    out = []

    def run(name, *, raw_log=log, raw_bodies=bodies, points=None, expected=None,
            failure=False, error=None):
        evidence = registry.EvidenceReleases(raw_log, raw_bodies)
        with patch.object(registry.planning_common, "qscroll_all",
                          return_value=[point] if points is None else points,
                          side_effect=error):
            got = evidence.cited(f"`{cid}`")
        out.append((name, got == (expected or set()) and bool(evidence.errors) == failure))

    run("현재 원문 판본과 보관 본문 일치", expected={19})
    import check_feature_reader_contract as reader
    row = {"line": 0, "text": f"- 동작 — `{cid}`"}
    for rel, expected in [("Rel-18", "FAIL"), ("Rel-19", "PASS")]:
        evidence = registry.EvidenceReleases(log, bodies)
        with patch.object(registry.planning_common, "qscroll_all", return_value=[point]), \
                patch.object(reader, "_group_rows", return_value=[
                    ("fixture-axis", {}, {"release": rel}, row)]):
            result = reader.check_release_row_evidence(None, evidence)
        out.append((f"Rel19 원문만 든 {rel} 행의 실제 {expected} 판정", result[2] == expected))
    wrong = copy.deepcopy(bodies); wrong[cid][0]["body"] += " altered"
    run("보관 본문 변조 거절", raw_bodies=wrong, failure=True)
    run("보관 본문 부재 거절", raw_bodies={}, failure=True)
    run("현재 점 부재 거절", points=[], failure=True)
    run("중복 현재 점 모호성 거절", points=[point, point], failure=True)
    run("현재 점 본문 변조 거절", points=[dict(point, text=body + " altered")], failure=True)
    run("과거 점으로 현재 판본 주장 거절", points=[dict(point, isLatest=False)], failure=True)
    run("판본 metadata 부재 거절", points=[dict(point, specReleases=None)], failure=True)
    run("판본 metadata 문자열 형식 거절", points=[dict(point, specReleases="Rel-19")], failure=True)
    run("판본 metadata 혼합 표기 거절", points=[dict(point, specReleases=["Rel-19", "unknown"])], failure=True)
    run("조회 실패를 판본 부재로 숨기지 않음", error=OSError("offline"), failure=True)
    dropped = copy.deepcopy(log); dropped["axes"][0]["probes"][0]["hits"][0]["disposition"] = "dropped"
    run("dropped 근거를 used로 승격하지 않음", raw_log=dropped)
    ambiguous = copy.deepcopy(log)
    ambiguous["axes"][0]["probes"].append({"collection": "other_ts_sections", "hits": [
        {"chunkId": cid, "disposition": "used"}]})
    run("bare ID의 컬렉션 모호성 거절", raw_log=ambiguous, failure=True)
    explicit = dict(ambiguous, evidence_bindings={cid: bound})
    run("명시 컬렉션과 원문 SHA로 모호성 해소", raw_log=explicit, expected={19})
    run("명시 SHA 변조 거절", raw_log=dict(log, evidence_bindings={cid: dict(bound, body_sha256="0" * 64)}), failure=True)
    run("미회수 컬렉션 binding 거절", raw_log=dict(log, evidence_bindings={cid: dict(bound, collection="other_ts_sections")}), failure=True)
    run("식별자 불일치 점 거절", points=[dict(point, chunkId="another-section")], failure=True)
    return out


def body_cache_receipt_probes() -> list:
    """선택된 원문과 바이트가 같은 보조 캐시만 중복이며, 출처·내용 결손은 실패로 남는다."""
    import hashlib
    from unittest.mock import patch
    import check_feature_span_provenance as gate

    cid, selected, auxiliary = "fixture-body", "selected", "auxiliary"
    body = "PUSCH 전체 본문\n  조건을 보존한다."
    log = {"axes": [{"axis_id": "mac", "probes": [{"collection": selected,
           "hits": [{"chunkId": cid, "disposition": "used"}]}]}]}
    entries = [{"collection": selected, "body": body},
               {"collection": auxiliary, "body": body}]
    binding = {"collection": selected,
               "body_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()}
    out = []

    class Corpus:
        live = {selected, auxiliary, "second"}

        def bodies(self, collection, chunk_id):
            return [body] if collection == selected and chunk_id == cid else []

    def run(name, cache=entries, recorded=log, corpus=None, expected="FAIL"):
        raw = {cid: copy.deepcopy(cache)}
        before = copy.deepcopy((raw, recorded))
        with patch.object(gate, "_body_cache", return_value=(raw, "")):
            row = gate.check_body_cache_receipted(recorded, [cid], corpus or Corpus())
        out.append((name, row[2] == expected and (raw, recorded) == before))

    run("유일한 조회 기록 본문만 보관한 대조군", cache=entries[:1], expected="PASS")
    run("선택 원문과 UTF8 바이트 동일한 보조 캐시", expected="PASS")
    run("보조 캐시의 목록 순서로 출처를 바꾸지 않음",
        cache=list(reversed(entries)), expected="PASS")
    bound = dict(log, evidence_bindings={cid: binding})
    run("명시 collection·SHA까지 일치하는 중복", recorded=bound, expected="PASS")
    run("다른 보조 본문은 중복 아님",
        cache=[entries[0], dict(entries[1], body=body + " 다른 글")])
    run("보조 본문의 앞부분은 중복 아님",
        cache=[entries[0], dict(entries[1], body=body.split("\n")[0])])
    run("공백 정규화만 같은 보조 본문은 중복 아님",
        cache=[entries[0], dict(entries[1], body=body.replace("\n  ", " "))])
    run("없는 컬렉션의 바이트 동일 주장 거절",
        cache=[entries[0], dict(entries[1], collection="unknown")])
    run("조회 기록 본문 없이 보조 캐시로 대체하지 않음", cache=entries[1:])
    run("빈 선택 본문을 보조 캐시로 대체하지 않음",
        cache=[dict(entries[0], body=""), entries[1]])
    run("복수 선택 캐시로 중복 근거를 만들지 않음",
        cache=[entries[0], copy.deepcopy(entries[0]), entries[1]])
    run("변조된 선택 본문은 중복 근거 아님",
        cache=[dict(entries[0], body=body + " 변조"), entries[1]])
    run("정규화만 일치하는 선택 본문도 중복 근거 아님",
        cache=[dict(entries[0], body=body.replace("\n  ", " ")), entries[1]])
    run("빈 보조 본문은 중복 아님", cache=[entries[0], dict(entries[1], body="")])
    run("UTF8이 아닌 보조 본문은 중복 아님",
        cache=[entries[0], dict(entries[1], body="\ud800")])
    for name, bad in [
            ("SHA 변조", dict(binding, body_sha256="0" * 64)),
            ("다른 collection", dict(binding, collection=auxiliary)),
            ("SHA 타입", dict(binding, body_sha256=1)),
            ("SHA 형식", dict(binding, body_sha256="z" * 64)),
            ("unknown binding 필드", dict(binding, command="current")),
            ("빈 binding", {}),
            ("binding 타입", [])]:
        run(name + "는 중복 근거 아님", recorded=dict(log, evidence_bindings={cid: bad}))
    run("binding 사전 타입 오류는 중복 근거 아님",
        recorded=dict(log, evidence_bindings=[]))
    multiple = copy.deepcopy(log)
    multiple["axes"][0]["probes"].append({"collection": "second", "hits": [{"chunkId": cid}]})
    run("복수 조회 기록은 유일 출처 중복으로 취급하지 않음", recorded=multiple)

    class MissingCorpus(Corpus):
        def bodies(self, collection, chunk_id):
            return []

    run("실제 원문 부재는 기존 미검증 상태 유지", corpus=MissingCorpus(), expected="SKIP")

    class FailedCorpus(Corpus):
        def bodies(self, collection, chunk_id):
            raise ConnectionError("corpus unavailable")

    try:
        run("실제 조회 실패", corpus=FailedCorpus())
    except ConnectionError:
        out.append(("실제 조회 실패를 중복으로 숨기지 않음", True))
    else:
        out.append(("실제 조회 실패를 중복으로 숨기지 않음", False))
    source = S._log_chunk_index(log)[cid][1]["collection"]
    out.append(("실제 생성기 선택도 유일한 조회 기록 collection",
                source == selected and S.Bodies({cid: entries}).at(cid, source) == body))
    return out



def bounds_body_collection_probes() -> list:
    """동일 ID의 다른 컬렉션 본문이 값 범위 출처 기록을 가리지 않는가."""
    cid, selected, other = "fixture-bounds-body", "selected", "other"
    span = "fixtureSymbol INTEGER (1..8)"
    original = "PUSCH source from another collection"
    log = {"axes": [], "bounds_probes": [{"axis_ids": ["mac"], "receipts": [
        {"chunkId": cid, "collection": selected, "span": span, "of": "fixtureSymbol",
         "raw": "INTEGER (1..8)", "spec": "38.321", "sectionNumber": "1"}]}]}
    bodies = S.Bodies()
    bodies.put(cid, other, original)
    recorded = copy.deepcopy(log)
    S._merge_bounds_bodies(bodies, log)
    index = S._log_chunk_index(log)
    rows = S._ledger_hits(log | {"axes": [{"axis_id": "mac"}]}, {},
                          synth_cite(cid), bodies, ["fixtureSymbol"])
    out = [
        ("동일ID의 값 범위 컬렉션 본문 보충",
         bodies.at(cid, selected) == span),
        ("원장의 값 범위 인용이 정확 컬렉션의 본문으로 연결",
         index[cid][1]["collection"] == selected and rows["mac"][0]["span"] == span),
        ("다른 컬렉션 원문과 원 조회 기록 불변",
         bodies.at(cid, other) == original and log == recorded),
    ]
    again = copy.deepcopy(bodies)
    S._merge_bounds_bodies(bodies, log)
    out.append(("같은 조회 기록 재병합은 멱등", bodies == again))

    complete = S.Bodies()
    complete.put(cid, selected, "fixtureSymbol complete source with conditions")
    before = copy.deepcopy(complete)
    S._merge_bounds_bodies(complete, log)
    out.append(("기존 정확 컬렉션 전체본문은 짧은 범위 인용으로 덮지 않음",
                complete == before))

    absent = S.Bodies()
    S._merge_bounds_bodies(absent, log)
    out.append(("기존ID 없는 범위 인용 보충 대조군", absent.at(cid, selected) == span))
    invalid = {"bounds_probes": [{"receipts": [
        {"chunkId": "", "collection": selected, "span": span},
        {"chunkId": "empty-span", "collection": selected, "span": ""}]}]}
    S._merge_bounds_bodies(absent, invalid)
    out.append(("빈ID 또는 빈인용으로 본문을 만들지 않음",
                set(absent) == {cid}))
    return out

def release_registry_probes() -> list:
    """미판정과 알려진 release 위반, 조회 실패를 서로 바꾸지 않는 대조군."""
    original = S.release_registry.index
    out = []
    try:
        S.release_registry.index = lambda: {}
        S._assert_row_release([{"actor": "UE-PHY", "release": None,
                                "text": "`M_RB^PUSCH` 자원 매핑", "evidence": []}])
        out.append(("빈등록부의 무관 PHY항목은 미판정 유지", True))
        token = "fixtureControl-r19"
        S.release_registry.index = lambda: {
            "fixturecontrol": {"bare_seen": False, "releases": {19}},
            "fixtureControl": {"bare_seen": False, "releases": {19}}}
        low = {"actor": "UE-RRC", "release": "Rel-18", "text": f"`{token}` 설정"}
        try:
            S._assert_row_release([low])
        except ValueError:
            out.append(("알려진 r19의 Rel18귀속 거절", True))
        else:
            out.append(("알려진 r19의 Rel18귀속 거절", False))
        S._assert_row_release([dict(low, release="Rel-19")])
        out.append(("알려진 r19의 Rel19귀속 허용", True))

        problem = RuntimeError("fixture registry retrieval failed")
        def failed():
            raise problem
        S.release_registry.index = failed
        try:
            S._assert_row_release([])
        except RuntimeError as exc:
            out.append(("등록부 조회실패 그대로 전파", exc is problem))
        else:
            out.append(("등록부 조회실패 그대로 전파", False))
    finally:
        S.release_registry.index = original
    return out


def order_disclosure_probes() -> list:
    """외부 선행 조건을 미판정으로 남긴 원행과 독자에게 보이는 계수를 함께 대조한다."""
    import check_feature_judgment_output as J

    ch = next(c for c, kid in J.judgment_blocks() if kid == "order")
    kind = plan_doc.judgment_kind("order")
    undecided = str(kind["verdicts"]["undecided"])
    verdict_index = list(kind["columns"]).index(kind["evidence_roles"]["verdict"])
    original_blocks = J.judgment_blocks

    def render(rows):
        ctx = {"judgment_rows": {"order": rows}, "judgment_site": {}}
        lines, _ = S._blk_judgment_order(ctx, ch, 1, 0)
        return [f"## 1 {ch['title']}", ""] + lines

    def gate(lines):
        return J.check_rows_adjudicated(lines, {str(ch["id"]): (1, len(lines))})[2]

    def lane(external):
        steps = [{"text": "입력 준비"},
                 {"text": "내부 조건 적용", "precondition": {
                     "text": "입력이 준비됨", "satisfied_by": [1]}}]
        if external:
            steps.append({"text": "외부 조건 적용", "precondition": {
                "text": "외부 설정을 제공받음", "satisfied_by": []}})
        return {"synth": {"procedure_lanes": [{"name": "fixture", "steps": steps}]}}

    try:
        J.judgment_blocks = lambda: [(ch, "order")]
        rows = S._order_rows(lane(True))
        original_rows = copy.deepcopy(rows)
        lines = render(rows)
        disclosures = [ln for ln in lines if ln.startswith(">") and undecided in ln]
        without = [ln for ln in lines if ln not in disclosures]
        mixed = (len(rows) == 2 and rows[-1][verdict_index] == undecided
                 and rows == original_rows and gate(lines) == "PASS"
                 and bool(disclosures) and gate(without) == "FAIL")

        consistent = S._order_rows(lane(False))
        clean_lines = render(consistent)
        empty_lines = render([])
        clean = (gate(clean_lines) == "PASS" and any(
            undecided in ln and "0건" in ln and "1건" in ln for ln in clean_lines)
            and not any(undecided in ln for ln in empty_lines))

        inverted = lane(False)
        inverted["synth"]["procedure_lanes"][0]["steps"][1]["precondition"]["satisfied_by"] = [2]
        try:
            S._order_rows(inverted)
        except ValueError:
            refused = True
        else:
            refused = False
        return [("혼합행 미판정 계수 공시·공시 제거는 원게이트 거절", mixed),
                ("전행 일치의 미판정0·빈표의 부재 표기 유지", clean),
                ("역순 선행 관계의 원발행 거절 유지", refused)]
    finally:
        J.judgment_blocks = original_blocks


def reader_display_probes() -> list:
    """구조 조회 결과의 표시 문구를 바꾸어도 원래 조회 기록·행·판정은 유지되는지 검사한다."""
    class Bodies:
        def at(self, cid, collection):
            return "PUSCH modulation symbols are mapped to layers."

    hit = {"chunkId": "38.211-6.3.1.3", "spec": "38.211",
           "sectionNumber": "6.3.1.3", "score": None, "disposition": "used",
           "reason": "실제 직접 자식; P3/P7/KG/Qdrant exact 대조 (의미검색 점수 아님)"}

    def ledger(methods, source=None):
        axis = {"axis_id": "phy_channels", "probes": [
            {"kind": "lexical", "method": m, "collection": "RAN1_ts_sections",
             "query": "PUSCH", "hits": [copy.deepcopy(hit)]} for m in methods],
            "serialized": {"used_hits": 1, "omitted_duplicate": 0,
                           "omitted_over_top": 0, "dropped_hits": 0}}
        if source is not None:
            axis["probes"][0]["query"] = "PUSCH | Unrelated parent"
            axis["probes"][0]["structural_provenance"] = source
            # 실제 발행은 원 probe를 직렬화한 뒤 렌더한다. 렌더만 시험하면 그 사이
            # 부모 절 회수 기록이 탈락하는 결함을 놓친다.
            axis = S._axis_entry(axis, 1)
        log = {"feature_keyword": "PUSCH", "axes": [axis], "cross_layer_joins": [],
               "wi_binding": {"codes": [], "evidence": []}, "activity": {},
               "study": {"trs": [], "scanned": {"elements": 0, "dropped": 0,
                                                 "drop_reasons": {}}},
               "truncation": {"effective_top": 1, "join_triage": {
                   "generic_anchor_joins": {"count": 0, "reason": "없음"},
                   "rejected_anchors": {"count": 0, "by_reason": {}}}}}
        rows = S._cited_hits(axis, Bodies(), ["PUSCH"], 1)
        before_log, before_rows = copy.deepcopy(log), copy.deepcopy(rows)
        text = S.render_ledger(log, {}, {"phy_channels": rows},
                               {"phy_channels": rows}, [])
        return text, log == before_log and rows == before_rows

    structural, untouched = ledger(["section_ancestry_enum"])
    generic, generic_untouched = ledger(["MatchText", "section_ancestry_enum"])
    first_structural, first_untouched = ledger(["section_ancestry_enum", "MatchText"])
    display = "TS 38.211 §6.3.1.3 원문 확인 — PUSCH의 동일 버전 하위 조항"
    grouped, grouped_untouched = ledger(["section_ancestry_enum"], {
        "children": [{"sectionNumber": "6.3.1.3", "parentSectionId": "parent-one"}],
        "parents": [{"sectionId": "parent-one", "sectionTitle": "PUSCH"},
                    {"sectionId": "parent-two", "sectionTitle": "Unrelated parent"}],
    })

    kind = plan_doc.judgment_kind("value_novelty")
    ch = {"owner": "fixture"}
    row = ["fixture"] * len(kind["columns"])
    ridx = list(kind["columns"]).index(str(kind["rule_column"]))
    row[ridx] = str(plan_doc.judgment_kind("novelty")["rule_cell"]["not_in_registry"])

    def value_note(pairs, n):
        data = {"per_owner": {"fixture": pairs}, "out_per_owner": {"fixture": n}}
        original = copy.deepcopy(data)
        ctx = {"judgment_rows": {"value_novelty": data}, "judgment_site": {}}
        lines, _ = S._blk_judgment_value_novelty(ctx, ch, 1, 0)
        return "\n".join(lines), data == original

    outside, outside_untouched = value_note([], 2)
    mixed, mixed_untouched = value_note([("undecided", row)], 2)
    none, _ = value_note([], 0)
    return [
        ("구조 조회 결과를 절·표준 이름으로 표시하고 원래 조회 기록과 행을 보존",
         display in structural and hit["reason"] not in structural and untouched),
        ("동일 triplet의 비구조적 최초회수 사유 유지·실제 최초 구조적 회수만 표시",
         hit["reason"] in generic and display not in generic and generic_untouched
         and display in first_structural and first_untouched),
        ("다중 부모 회수의 개별 원장 사유는 그 절의 실제 부모에만 대응",
         display in grouped and "Unrelated parent" not in grouped and grouped_untouched),
        ("이름 미선언2건의 독자표시·미등록 이름 미판정행·0건 경계 보존",
         "2건" in outside and "규정값과 대조할 표준 파라미터 이름" in outside
         and "등록부" not in outside and outside_untouched and mixed_untouched
         and "이름의 release 표기는 관련 이름의 관측 근거" in mixed
         and "판정 못 함 1건" in mixed and "등록부" not in mixed
         and "규정값과 대조할 표준 파라미터 이름" not in none),
    ]


def observed_verdict_probes() -> list:
    """동질 표본의 판정·규칙·근거 재검증과 필수 규칙 누락 거부를 확인한다."""
    import check_feature_constant_column as C

    kid = "value_novelty"
    kind = plan_doc.judgment_kind(kid)
    columns = list(kind["columns"])
    verdict_index = columns.index(kind["verdict_column"])
    rule_index = columns.index(kind["evidence_roles"]["rule"])
    verdicts = list(plan_doc.judgment_verdicts(kid).values())
    rows = [[f"합성 입력 {i} 열 {j}" for j in range(len(columns))]
            for i in range(2)]
    for row in rows:
        row[verdict_index] = verdicts[0]
    before = copy.deepcopy(rows)
    lines = S._judgment_table({}, kid, rows)

    def decoded(content):
        return [table for table in plan_doc.tables(content)
                if table["columns"] == columns]

    restored = decoded(lines)
    kept = list(C.tables("\n".join(lines)))
    mixed = copy.deepcopy(rows)
    mixed[1][verdict_index] = verdicts[1]
    mixed_tables = decoded(S._judgment_table({}, kid, mixed))
    missing = copy.deepcopy(rows)
    missing[0][rule_index] = ""
    try:
        S._judgment_table({}, kid, missing)
        refused = False
    except ValueError:
        refused = True
    return [
        ("동질 판정도 전체 열·행별 규칙·근거 exact 왕복하며 입력 불변",
         len(restored) == 1 and restored[0]["rows"] == before and rows == before),
        ("공통 판정은 관측 건수와 규칙을 보존하고 가시 표의 반복 열만 접음",
         len(kept) == 1 and kind["verdict_column"] not in kept[0][1]
         and "2행" in "\n".join(lines)
         and all(row[rule_index] in "\n".join(lines) for row in rows)),
        ("혼합 판정은 두 판정을 그대로 유지하며 규칙 결손은 발행 거절",
         len(mixed_tables) == 1 and mixed_tables[0]["rows"] == mixed and refused),
    ]


def anchor_surface_probes() -> list:
    """표에서 읽은 이름의 원형 보존과 exact 대조의 실제 누락 검출을 확인한다."""
    import check_feature_judgment_output as J

    ai = plan_doc.anchor_index()
    columns = list(ai["columns"])
    name_column = str(ai["name_column"])
    position = columns.index(name_column)
    names = ["ANCHOR\tL1", "ANCHOR L1", "ANCHOR  L1", "ANCHOR | L1"]
    rows = []
    for name in names:
        row = ["값"] * len(columns)
        row[position] = f"`{name}`"
        rows.append(row)
    before = copy.deepcopy(rows)

    def render(values):
        return S._table(columns, "l" * len(columns), values, fold=False)

    lines = render(rows)
    decoded = [str(plan_doc.row_map(table, row)[name_column]).strip("`")
               for table in plan_doc.tables(lines) for row in table["rows"]]
    original_joins = J.joins
    try:
        J.joins = lambda case_dir: [{"anchor": name} for name in names]

        def verdict(values):
            content = render(values)
            return J.check_anchor_recorded(Path("fixture"), content,
                                           {"anchors": (0, len(content))})[2]

        kept = verdict(rows) == "PASS"
        missing = verdict(rows[1:]) == "FAIL"
        duplicated = verdict([rows[1], *rows[1:]]) == "FAIL"
    finally:
        J.joins = original_joins
    return [
        ("탭·단일공백·연속공백·파이프의 서로다른 이름 exact 왕복",
         decoded == names and rows == before),
        ("원형 이름은 통과·탭 이름 삭제 또는 공백 이름 대체는 원게이트 거절",
         kept and missing and duplicated),
        ("셀은 CRLF·CR·LF 행경계만 접고 0·False·빈값을 구분",
         S._tc("a\r\nb\rc\nd") == "a b c d" and S._tc(0) == "0"
         and S._tc(False) == "False" and S._tc(None) == "-"
         and S._tc("") == "-"),
    ]


def main() -> int:
    bad = []
    print("=== 중단 신호 대조 ===")
    signals = exit_signal_probes()
    for name, ok in signals:
        bad += [] if ok else ["exit-signal-" + name]
        print(f"  [{'PASS' if ok else 'FAIL'}] exit-signal-{name}")

    print("=== 제약값 되짚기 단언 반증 ===")
    for name, what, synth, step5, must_stop in BOUNDS_CASES:
        stopped, why = raised(lambda: S.assert_bounds_recovered(synth, step5))
        ok = stopped == must_stop
        bad += [] if ok else [name]
        head = (why.splitlines() or ["SystemExit (사유 문자열 없음)"])[-1] if stopped else "통과"
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {what}")
        print(f"        멈춤 기대 {must_stop} · 실제 {stopped}"
              + (f" · {head[:90]}" if stopped else ""))

    print("\n=== 지속층 인용 기록 단언 반증 ===")
    for name, what, synth, index, must_stop in CITE_CASES:
        stopped, why = raised(lambda: S.assert_citations_recorded(synth, index))
        ok = stopped == must_stop
        bad += [] if ok else [name]
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} — {what}")
        print(f"        멈춤 기대 {must_stop} · 실제 {stopped}")

    print("\n=== 선언을 지우면 어디가 막는가 ===")
    quiet, row = declaration_removed_probe()
    ok = quiet and row[2] == "FAIL"
    bad += [] if ok else ["선언 제거 시 하류 차단"]
    print(f"  [{'PASS' if ok else 'FAIL'}] not_recovered 선언 제거 — "
          f"단언은 조용해짐={quiet} · 독자 계약 `{row[0]}`={row[2]}")
    print(f"        {row[3][:140]}")

    print("\n=== 실제 used 인용의 표시 우선순위 ===")
    priorities = citation_priority_probes()
    for name, ok in priorities:
        bad += [] if ok else [name]
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    print("\n=== 선택 본문과 보조 캐시의 출처 경계 ===")
    body_caches = body_cache_receipt_probes() + bounds_body_collection_probes()
    for name, ok in body_caches:
        bad += [] if ok else [name]
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    print("\n=== 식별자 release 등록부의 미판정 경계 ===")
    releases = release_registry_probes() + release_metadata_probes()
    for name, ok in releases:
        bad += [] if ok else [name]
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    print("\n=== 단계 선행 관계의 미판정 공시 ===")
    orders = order_disclosure_probes()
    for name, ok in orders:
        bad += [] if ok else [name]
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    print("\n=== 근거·값 신규성의 독자 표시 ===")
    displays = reader_display_probes()
    for name, ok in displays:
        bad += [] if ok else [name]
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    print("\n=== 관측 공통 판정의 근거 보존 ===")
    observed = observed_verdict_probes()
    for name, ok in observed:
        bad += [] if ok else [name]
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    print("\n=== 이름 표면형의 표 셀 왕복 ===")
    surfaces = anchor_surface_probes()
    for name, ok in surfaces:
        bad += [] if ok else [name]
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")

    total = (len(signals) + len(BOUNDS_CASES) + len(CITE_CASES) + 1
             + len(priorities) + len(body_caches) + len(releases) + len(orders)
             + len(displays) + len(observed) + len(surfaces))
    print(f"\n[요약] 확인 {total}건 중 반증 확인 {total - len(bad)}건, 미확인 {len(bad)}건"
          + ("" if not bad else " — " + " · ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
