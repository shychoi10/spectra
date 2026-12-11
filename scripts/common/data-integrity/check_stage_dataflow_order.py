#!/usr/bin/env python3
"""Check bootstrap dependency order and declared file/KG/collection handoffs.

Every executable graph declares dataflow_contract_version and
resource_contract_version. requires/dependency_root express prerequisite order;
resource_catalog and stage_io separately describe the actual file families,
Neo4j node/relationship labels, services, remote roots and Qdrant collections.
Each stage/WG needs reads and writes, or a reason for no downstream data output.
External inputs carry an explicit reason. Generated graph/vector artifacts may
only come from a preceding producer, including read-modify-write stages.

inputs/outputs snapshots and existing produces/consumes join the same check.
Broad snapshots spanning several producers use snapshot_reads to bind their
actual read families explicitly. A directory /** is a managed family, not a
claim that every possible file exists. Runtime parsers, structure/SHACL/CQ gates
and content-hash contracts check actual file contents and database constraints.
This static checker neither executes stage scripts nor proves every dynamic I/O.

Usage: python3 check_stage_dataflow_order.py [--stages PATH] [--verbose]
No DB, model or network calls are made.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "bootstrap"))
import stage_graph as sg  # noqa: E402

NAMESPACES = ("qdrant", "file", "neo4j", "service", "remote")
DECL_KEYS = ("produces", "consumes")
MAPPING_KEYS = {"resource", "wgs"}


def _file_covers(producer: str, consumer: str) -> bool:
    """Compare declared path families; a child writer cannot satisfy a parent read.

    A trailing /** denotes the contents managed by that producer, rather than a
    claim that every possible filename exists. Other glob patterns must agree
    exactly. Actual file existence and contents remain runtime input contracts.
    """
    if producer == consumer:
        return True
    return producer.endswith('/**') and consumer.startswith(producer[:-2])


def _covers(producer: str, consumer: str) -> bool:
    return _file_covers(producer, consumer) if producer.startswith('file:') else producer == consumer


def io_declarations(graph: dict, errors: list[str]) -> tuple[dict, list[tuple[str, set[str]]]]:
    """Resolve the central catalog and each stage's real input/output families.

    Existing inputs/outputs participate automatically. The catalog adds disk
    families omitted there, graph labels, services and explicit external roots.
    Merely declaring a requires edge never creates an I/O resource.
    """
    if graph.get('resource_contract_version') is None:
        return {}, []
    if type(graph['resource_contract_version']) is not int or graph['resource_contract_version'] != 1:
        errors.append('지원하지 않는 resource_contract_version')
        return {}, []
    catalog, contracts = graph.get('resource_catalog'), graph.get('stage_io')
    if not isinstance(catalog, dict) or not isinstance(contracts, dict):
        errors.append('resource_catalog와 stage_io 객체가 필요하다')
        return {}, []
    stage_ids = {stage['id'] for stage in graph['stages']}
    for sid in set(contracts) - stage_ids:
        errors.append(f'{sid}: 없는 단계의 stage_io 선언')
    external = []
    for alias, entry in catalog.items():
        if not isinstance(entry, dict) or set(entry) - {'resource', 'external'} or not isinstance(entry.get('resource'), str):
            errors.append(f'{alias}: 자원은 resource와 선택적 external 사유로 선언한다')
            continue
        if 'external' in entry:
            if not isinstance(entry['external'], str) or not entry['external'].strip():
                errors.append(f'{alias}: 외부 입력 사유가 필요하다')
            if not entry['resource'].startswith(('file:', 'remote:')):
                errors.append(f'{alias}: DB·컬렉션·서비스를 외부 입력으로 우회할 수 없다')
            # Generated artifacts belong to a producer, never to an external root.
            if entry['resource'].startswith(('file:ontology/output/', 'file:ontology/intermediate/', 'file:vectordb/')):
                errors.append(f'{alias}: 구축 산출물을 외부 입력으로 선언할 수 없다')
    out = {}
    partitions = graph.get('partitions', {})
    for stage in graph['stages']:
        sid = stage['id']
        wgs = sg.resolve_wgs(stage['wgs'], partitions)
        contract = contracts.get(sid)
        if not isinstance(contract, dict) or set(contract) - {'reads', 'writes', 'no_output', 'snapshot_reads'}:
            errors.append(f'{sid}: 읽기·쓰기 stage_io 선언 없음 또는 형식 오류')
            continue
        expanded = {'consumes': [], 'produces': []}
        bindings = contract.get('snapshot_reads', {})
        if not isinstance(bindings, dict):
            errors.append(f'{sid}: snapshot_reads는 입력 경로와 자원 별칭 목록의 매핑이어야 한다')
            bindings = {}
        declared_snapshots = set()
        for item in stage.get('inputs', []):
            path = item if isinstance(item, str) else item.get('path')
            pattern = item.get('glob') if isinstance(item, dict) else None
            if isinstance(path, str):
                declared_snapshots.add('file:' + path.rstrip('/') + ('/' + pattern if pattern else ''))
        if set(bindings) - declared_snapshots:
            errors.append(f'{sid}: snapshot_reads에 실제 inputs가 아닌 경로가 있다')
        for field, key in (('reads', 'consumes'), ('writes', 'produces')):
            aliases = contract.get(field)
            if not isinstance(aliases, list):
                errors.append(f'{sid}: {field} 목록이 필요하다')
                continue
            for item in aliases:
                name, subset = (item, wgs) if isinstance(item, str) else (None, None)
                if isinstance(item, dict) and set(item) == {'name', 'wgs'}:
                    name = item['name']
                    try:
                        subset = sg.resolve_wgs(item['wgs'], partitions)
                    except (TypeError, ValueError, KeyError):
                        subset = []
                if not isinstance(name, str) or name not in catalog or not subset or set(subset) - set(wgs):
                    errors.append(f'{sid}: {field} 자원 별칭·WG 범위 오류: {item!r}')
                    continue
                entry = catalog[name]
                if not isinstance(entry, dict) or not isinstance(entry.get('resource'), str):
                    continue
                expanded[key].append({'resource': entry['resource'], 'wgs': subset})
                if 'external' in entry:
                    if field == 'writes':
                        errors.append(f'{sid}: 외부 입력 {name}을 산출물로 선언할 수 없다')
                    external.append((entry['resource'], set(subset)))
            # Existing runtime I/O declarations are part of this static contract.
            for item in stage.get('inputs' if field == 'reads' else 'outputs', []):
                path = item if isinstance(item, str) else item.get('path')
                if not isinstance(path, str):
                    errors.append(f'{sid}: 파일 path 문자열이 필요하다')
                    continue
                pattern = item.get('glob') if isinstance(item, dict) else None
                resource = 'file:' + path.rstrip('/') + ('/' + pattern if pattern else '')
                # A broad runtime snapshot can span several independent WG
                # producers. Bind it explicitly to their real I/O families;
                # accepting just one intersecting writer would hide omissions.
                if field == 'reads' and resource in bindings:
                    names = bindings[resource]
                    if not isinstance(names, list) or not names or any(name not in aliases for name in names):
                        errors.append(f'{sid}: snapshot_reads는 reads에 선언한 자원 별칭 목록이어야 한다')
                    continue
                expanded[key].append({'resource': resource, 'wgs': wgs})
        reason = contract.get('no_output')
        if reason is not None and (not isinstance(reason, str) or not reason.strip()):
            errors.append(f'{sid}: no_output에는 후속 인계 산출물이 없는 이유를 적는다')
        existing_reads = _entries(stage, 'consumes', wgs, partitions, errors)
        existing_writes = _entries(stage, 'produces', wgs, partitions, errors)
        for wg in wgs:
            reads = any(wg in item['wgs'] for item in expanded['consumes']) or any(wg in active for _, active in existing_reads)
            writes = any(wg in item['wgs'] for item in expanded['produces'])
            for _raw, active in existing_writes:
                writes |= wg in active
            if not reads:
                errors.append(f'{sid}@{wg}: 읽는 자원 선언 없음')
            if not writes and not reason:
                errors.append(f'{sid}@{wg}: 쓰는 자원 또는 no_output 사유 선언 없음')
        out[sid] = expanded
    return out, external


def check_dependencies(graph: dict, *, required: bool = False) -> list[str]:
    """모든 단계의 선행 조건을 검사한다. 실행 대상의 부분 선택과 무관한 전체 그래프 검사다."""
    version = graph.get("dataflow_contract_version")
    if version is None:
        return ["dataflow_contract_version: 1 선언 필요"] if required else []
    if type(version) is not int or version != 1:
        return ["지원하지 않는 dataflow_contract_version"]
    errors = []
    partitions = graph.get("partitions", {})
    steps = sg.expand(graph)
    positions = {step.key: i for i, step in enumerate(steps)}
    if len(positions) != len(steps):
        errors.append("중복 단계/WG 신원")
    for stage in graph["stages"]:
        sid = stage["id"]
        wgs = sg.resolve_wgs(stage["wgs"], partitions)
        if not wgs or len(set(wgs)) != len(wgs):
            errors.append(f"{sid}: WG 목록은 비어 있지 않고 중복이 없어야 한다")
        if set(wgs) - (set(sg.axis.ALL_PARTITIONS) | set(sg.SPECIAL_WGS)):
            errors.append(f"{sid}: 등록되지 않은 WG")
        root = stage.get("dependency_root")
        required = stage.get("requires")
        if root is not None:
            if not isinstance(root, str) or not root.strip() or required is not None:
                errors.append(f"{sid}: dependency_root는 이유를 적고 requires와 함께 사용하지 않는다")
            continue
        if not isinstance(required, list) or not required:
            errors.append(f"{sid}: 선행 조건 선언 없음 (requires 또는 dependency_root 필요)")
            continue
        for wg in wgs:
            seen = set()
            for item in required:
                active_wgs = wgs
                raw = item
                if isinstance(item, dict):
                    if set(item) != {"stage", "wgs"}:
                        errors.append(f"{sid}: requires 매핑은 stage와 wgs만 사용한다")
                        continue
                    raw = item["stage"]
                    try:
                        active_wgs = sg.resolve_wgs(item["wgs"], partitions)
                    except (ValueError, KeyError, TypeError):
                        errors.append(f"{sid}: requires WG 형식 오류")
                        continue
                    if not active_wgs or set(active_wgs) - set(wgs):
                        errors.append(f"{sid}: requires WG가 단계 범위 밖이거나 비었다")
                        continue
                if not isinstance(raw, str) or not raw.strip():
                    errors.append(f"{sid}: requires 단계 ID 형식 오류")
                    continue
                if wg not in active_wgs:
                    continue
                key = raw if "@" in raw else f"{raw}@{wg}"
                if key in seen:
                    errors.append(f"{sid}@{wg}: 중복 선행 단계 {key}")
                seen.add(key)
                if key not in positions:
                    errors.append(f"{sid}@{wg}: 선행 단계 없음 {key}")
                elif positions[key] >= positions[f"{sid}@{wg}"]:
                    errors.append(f"{sid}@{wg}: 선행 순서 오류 {key}")
            if not seen:
                errors.append(f"{sid}@{wg}: 적용되는 선행 조건 없음")
    return errors


def _entries(stage: dict, key: str, stage_wgs: list[str], partitions: dict,
             errors: list[str]) -> list[tuple[str, set[str]]]:
    """선언 한 칸을 (원문 자원, 걸리는 WG 집합) 목록으로 푼다. 형식이 틀리면 errors 에 적는다."""
    sid = stage.get("id", "?")
    raw = stage.get(key)
    if raw is None:
        return []
    if not isinstance(raw, list):
        errors.append(f"{sid}: {key} 는 목록이어야 한다")
        return []
    out = []
    for item in raw:
        if isinstance(item, str):
            out.append((item, set(stage_wgs)))
            continue
        if not isinstance(item, dict) or set(item) - MAPPING_KEYS or "resource" not in item:
            errors.append(f"{sid}: {key} 항목 {item!r} 은 문자열이거나 {{resource, wgs}} 여야 한다")
            continue
        try:
            wgs = set(sg.resolve_wgs(item.get("wgs", stage["wgs"]), partitions))
        except (KeyError, ValueError) as e:
            errors.append(f"{sid}: {key} 항목 wgs {e}")
            continue
        outside = wgs - set(stage_wgs)
        if outside:
            errors.append(f"{sid}: {key} 항목 {item['resource']} 의 wgs {sorted(outside)} 가 단계 wgs 밖이다")
        out.append((str(item["resource"]), wgs & set(stage_wgs)))
    return out


def check(graph: dict, *, require_contract: bool = False) -> tuple[list[str], dict[str, dict[str, list[str]]], int]:
    """(위반 목록, 자원별 {"produces": [...], "consumes": [...]}, 소비 선언 수) 를 돌려준다."""
    partitions = graph.get("partitions", {})
    errors: list[str] = check_dependencies(graph, required=require_contract)
    if require_contract and graph.get('resource_contract_version') is None:
        errors.append('resource_contract_version: 1 선언 필요')
    io, external = io_declarations(graph, errors)
    # 펼친 차례: stage_graph.expand 와 같다(선언 순서, 단계 안에서는 WG 순서).
    order: list[tuple[str, str, dict]] = []
    for st in graph["stages"]:
        for wg in sg.resolve_wgs(st["wgs"], partitions):
            order.append((st["id"], wg, st))
    expanded = [(s.stage_id, s.wg) for s in sg.expand(graph)]
    if expanded != [(sid, wg) for sid, wg, _ in order]:
        errors.append("펼친 차례가 stage_graph.expand 와 다르다 — 이 검사의 차례 해석을 고쳐야 한다")

    decls: dict[str, tuple[list, list]] = {}
    for st in graph["stages"]:
        stage_wgs = sg.resolve_wgs(st["wgs"], partitions)
        merged = dict(st)
        for key in DECL_KEYS:
            merged[key] = list(st.get(key, [])) + io.get(st['id'], {}).get(key, [])
        decls[st["id"]] = tuple(
            _entries(merged, key, stage_wgs, partitions, errors) for key in DECL_KEYS)

    def resolve(sid: str, raw: str, wg: str) -> str | None:
        name = sg.substitute(raw, wg)
        ns, sep, rest = name.partition(":")
        if not sep or ns not in NAMESPACES or not rest:
            errors.append(f"{sid}@{wg}: 자원 {raw!r} 의 이름공간은 {NAMESPACES} 중 하나여야 한다")
            return None
        if "{" in name or "}" in name:
            errors.append(f"{sid}@{wg}: 자원 {raw!r} 에 바뀌지 않은 자리표시가 남았다 → {name}")
            return None
        if ns == 'file' and (rest.startswith('/') or '..' in Path(rest).parts or '\\' in rest):
            errors.append(f'{sid}@{wg}: file 자원은 저장소 상대경로여야 한다')
            return None
        return name

    usage: dict[str, dict[str, list[str]]] = defaultdict(lambda: {"produces": [], "consumes": []})
    produced_at: dict[str, list[int]] = defaultdict(list)
    consumed: list[tuple[int, str, str, str]] = []
    for pos, (sid, wg, _st) in enumerate(order):
        prod, cons = decls[sid]
        for raw, wgs in prod:
            if wg in wgs and (name := resolve(sid, raw, wg)):
                produced_at[name].append(pos)
                usage[name]["produces"].append(f"{sid}@{wg}")
        for raw, wgs in cons:
            if wg in wgs and (name := resolve(sid, raw, wg)):
                consumed.append((pos, sid, wg, name))
                usage[name]["consumes"].append(f"{sid}@{wg}")

    def producer_positions(name):
        places = list(produced_at.get(name, []))
        if name.startswith('file:'):
            parts = name.split('/')
            for length in range(1, len(parts)):
                family = '/'.join(parts[:length]) + '/**'
                if family != name:
                    places.extend(produced_at.get(family, []))
        return places

    for pos, sid, wg, name in consumed:
        if any(wg in active and _covers(sg.substitute(raw, wg), name) for raw, active in external):
            continue
        positions = producer_positions(name)
        before = [p for p in positions if p < pos]
        if before:
            continue
        later = [p for p in positions if p > pos]
        if later:
            psid, pwg, _ = order[later[0]]
            errors.append(f"뒤에 생산: {sid}@{wg} 가 {name} 을 읽는데 처음 만드는 단계 {psid}@{pwg} 가 뒤에 있다")
        else:
            errors.append(f"생산자 없음: {sid}@{wg} 가 읽는 {name} 을 앞에서 만드는 단계가 없다")
    return errors, dict(usage), len(consumed)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stages", type=Path, default=sg.STAGES_FILE, help="검사할 stages.yaml")
    ap.add_argument("--verbose", action="store_true", help="자원별 생산 · 소비 단계 출력")
    args = ap.parse_args()

    graph = sg.load(args.stages)
    errors, usage, n_consumed = check(graph, require_contract=True)
    if args.verbose:
        for name in sorted(usage):
            u = usage[name]
            print(f"{name}\n  produces: {', '.join(u['produces']) or '-'}\n  consumes: {', '.join(u['consumes']) or '-'}")
    try:
        shown = args.stages.resolve().relative_to(PROJECT_ROOT)
    except ValueError:
        shown = args.stages
    print(f"[stage_dataflow_order] {shown}: 자원 {len(usage)} · 소비 선언 (단계, WG) {n_consumed}")
    if graph.get("dataflow_contract_version") == 1:
        print(f"  선행 조건 선언: {len(graph['stages'])}개 단계 전수 검사")
    if errors:
        for e in errors:
            print(f"  - {e}")
        print(f"FAIL — 위반 {len(errors)}건")
        return 1
    if n_consumed == 0:
        print("SKIP — consumes 선언이 없어 판정 대상 0")
        return 0
    print("PASS — 모든 소비 선언에 앞선 생산 단계가 있다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
