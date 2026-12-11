#!/usr/bin/env python3
"""stage_graph.py — stages.yaml 을 읽어 WG 별 실행 단계로 펼친다.

Spec: docs/common/process/internal_deployment_readiness.md 작업 3.
Cycle: 검사기와 실행기의 구축 단계 해석 공유.

검사기(check_stage_graph.py)와 실행기(run_bootstrap.py)가 같은 해석을 쓰도록 둘이
이 모듈 하나를 import 한다. 해석이 두 곳에 있으면 검사기가 통과시킨 그래프와
실행기가 실제로 도는 그래프가 갈릴 수 있기 때문이다.

스크립트 위치는 경로 문자열이 아니라 axis 좌표(`at`)로 적혀 있고, 여기서
`axis.tree_path("scripts", ...)` 로 경로를 만든다. 경로 문법은 axis 한 곳에만 있다.

LLM 호출: 0건.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

STAGES_FILE = Path(__file__).resolve().parent / "stages.yaml"
# 초기 입력의 추적되는 사본. data/ 는 git 밖이라 clone 에는 초기 입력이 없고, prepare_scope.py 가
# 이 사본에서 초기 입력을 제자리에 놓는다.
SEED_STORE = Path(__file__).resolve().parent / "seeds"
# prepare_scope.py 가 고른 범위와 그것이 놓은 초기 입력을 적는 곳. 실행기 · 검사기 · doctor 가 읽는다.
SCOPE_FILE = PROJECT_ROOT / "logs" / "common" / "bootstrap" / "scope.json"

KINDS = ("infra", "collect", "extract", "parse", "load_kg", "embed", "gate")
NETWORKS = ("3gpp", "etsi")
# `wgs` 에 쓸 수 있는 이름. `common` 은 WG 와 무관하게 한 번만 도는 단계다.
SPECIAL_WGS = ("common",)


from company_scope import company_min_tdocs  # noqa: E402


def missing_scope_dependencies(wgs: list[str]) -> dict[str, list[str]]:
    """현재 생성 코드가 실제로 읽는 다른 WG를 첫 다운로드 전에 확인한다.

    각 WG는 자체 회사 별칭으로 독립 구축한다. Plenary 영향 계산에 필요한
    5WG의 TS Section 생산물은 같은 구축 범위에 포함한다.
    """
    selected = set(wgs)
    required = {"TSG_RAN": {f"RAN{n}" for n in range(1, 6)}}
    return {wg: sorted(required[wg] - selected) for wg in wgs
            if wg in required and required[wg] - selected}


@dataclass
class Step:
    """펼친 단계 하나 — (단계, WG) 쌍."""
    stage_id: str
    wg: str
    kind: str
    script: Path | None          # 실행할 스크립트. shell 단계면 None
    argv: list[str]              # 스크립트 뒤에 붙는 인자
    shell: str | None            # 스크립트 대신 실행할 셸 명령
    gpu: bool = False
    network: str | None = None
    env: list[str] = field(default_factory=list)
    seeds: list[Path] = field(default_factory=list)
    seed_specs: list[dict] = field(default_factory=list)   # seeds 와 같은 순서의 stages.yaml 원문
    open: str | None = None
    inputs: list[dict | str] = field(default_factory=list)
    outputs: list[dict | str] = field(default_factory=list)
    processing_scope: str | None = None

    @property
    def key(self) -> str:
        return f"{self.stage_id}@{self.wg}"


def load(path: Path = STAGES_FILE) -> dict:
    import yaml

    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def resolve_wgs(spec, partitions: dict) -> list[str]:
    if isinstance(spec, str):
        if spec in partitions:
            return list(partitions[spec])
        raise ValueError(f"알 수 없는 wgs 묶음: {spec!r}")
    return list(spec)


def resolve_at(at: dict, wg: str) -> Path:
    """`at` 좌표를 스크립트 폴더로 바꾼다."""
    if "common" in at:
        return PROJECT_ROOT / "scripts" / "common" / at["common"]
    if "capability" in at:
        # scripts/capability/ 아래의 업무 기능은 TREE_LAYOUT의 파티션 트리에 속하지 않는다.
        return PROJECT_ROOT / "scripts" / "capability" / at["capability"]
    track = at.get("track", "formal")
    kwargs = {"tsg": axis.tsg_of(wg) if wg in axis.ALL_PARTITIONS else "RAN", "track": track}
    if track != "domain-vocab":
        kwargs["wg"] = at.get("wg", wg)
    if "phase" in at:
        kwargs["phase"] = at["phase"]
    return axis.tree_path("scripts", **kwargs)


def resolve_seed(seed: dict, wg: str) -> Path:
    if "inventory" in seed:
        return PROJECT_ROOT / "data" / "inventory" / seed["inventory"]
    tree = seed["tree"]
    kw = {k: seed[k] for k in ("doc_type", "slot") if k in seed}
    base = axis.tree_path(tree, wg=wg, **kw)
    return base / seed["file"] if "file" in seed else base


def is_meeting_list(seed: dict) -> bool:
    """회의 목록인가. 범위(prepare_scope.py --scope)로 줄여 놓는 초기 입력은 이것뿐이다."""
    return seed.get("doc_type") == "meetings" and seed.get("file") == "meeting_list.txt"


# 수집기(phase-0/meetings/collect_urls.py)가 회의 목록에서 건너뛰는 머리줄의 시작.
# `RAN<N>` 머리줄은 WG 마다 달라 meeting_names 에서 따로 본다.
MEETING_HEADER_PREFIXES = ("==", "Source:", "Total:")
# 회의 이름의 번호. TSGR1_100b_e · TSGR2_109bis-e · TSGR3_107-cancelled · TSGR5__100_Toulouse 처럼
# 뒤에 붙는 것은 WG 와 회의마다 다르지만 앞의 `TSGR<N>_<번호>` 는 같다. bis 회의는 본 회의와 번호가 같다.
MEETING_RE = re.compile(r"^TSGR(\d)_+(\d+)")


def meeting_names(text: str, wg: str) -> list[str]:
    """회의 목록 파일에서 수집기가 읽는 회의 이름만, 파일 순서대로."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith(MEETING_HEADER_PREFIXES) and not line.startswith(wg):
            out.append(line)
    return out


def meeting_number(name: str) -> int | None:
    m = MEETING_RE.match(name)
    return int(m.group(2)) if m else None


def meeting_identity(name: str, wg: str) -> str:
    """설치 전 표준 라이브러리만으로 Phase-10의 정규 회의 ID를 계산한다.

    전자회의·개최지 접미사는 같은 회의를 가리키고 bis 표시는 별도 회의를
    가리킨다. 이 문법은 다섯 WG의 실제 normalize_meeting_id와 회귀 대조한다.
    """
    prefix = f'TSGR{wg[-1]}_'
    if name.upper().startswith(prefix.upper()):
        name = name[len(prefix):]
    match = re.match(r'(\d+)(.*)$', name.lstrip('_'))
    if not match:
        return ''
    number, rest = match.groups()
    if re.search(r'cancel', rest, flags=re.IGNORECASE):
        return ''
    rest = re.sub(r'[-_]e(?=bis$)', '', rest, flags=re.IGNORECASE)
    rest = re.sub(r'[-_]?e$', '', rest, flags=re.IGNORECASE)
    rest = re.sub(r'_[A-Za-z][A-Za-z\-]*$', '', rest)
    rest = rest.replace('-', '').replace('_', '').lower()
    return f'{wg}#{number}{rest}' if re.fullmatch(r'[a-z]{0,3}', rest) else ''


def select_meetings(names: list[str], wg: str, bounds: list[int | None] | None,
                    filters: dict | None = None) -> list[str]:
    """숫자 구간과 명시 폴더 조건의 교집합을 초기 입력 순서대로 고른다.

    준비기와 CQ 사전검사가 같은 선택을 재현한다. 명시한 폴더가 구간 밖이거나
    기준 목록에 없으면 오타·조건 충돌을 빈 다운로드로 넘기지 않고 거절한다.
    """
    if bounds is not None and (not isinstance(bounds, list) or len(bounds) != 2
            or any(v is not None and (not isinstance(v, int) or isinstance(v, bool) or v < 0)
                   for v in bounds)
            or (bounds[0] is not None and bounds[1] is not None and bounds[0] > bounds[1])):
        raise ValueError(f"{wg}: 회의 범위 형식이 다르다")
    filters = {} if filters is None else filters
    if not isinstance(filters, dict) or set(filters) - {"include", "exclude"}:
        raise ValueError(f"{wg}: 회의 폴더 조건은 include·exclude 목록을 사용한다")
    for key, values in filters.items():
        if (not isinstance(values, list) or any(not isinstance(v, str) for v in values)
                or len(values) != len(set(values))):
            raise ValueError(f"{wg}: {key} 회의 폴더 조건에 중복되거나 잘못된 값이 있다")
    include, exclude = set(filters.get("include", [])), set(filters.get("exclude", []))
    if include & exclude:
        raise ValueError(f"{wg}: 같은 회의 폴더를 포함·제외 조건에 함께 지정했다")
    picked = [name for name in names if (n := meeting_number(name)) is not None
              and (bounds is None or ((bounds[0] is None or n >= bounds[0])
                                      and (bounds[1] is None or n <= bounds[1])))]
    unknown = (include | exclude) - set(names)
    if unknown:
        raise ValueError(f"{wg}: 기준 목록에 없는 회의 폴더: {', '.join(sorted(unknown))}")
    outside = (include | exclude) - set(picked)
    if outside:
        raise ValueError(f"{wg}: 숫자 범위 밖의 회의 폴더 조건: {', '.join(sorted(outside))}")
    return [name for name in picked if (not include or name in include) and name not in exclude]


def seed_store(seed: dict, wg: str) -> Path:
    """초기 입력의 추적되는 사본 위치.

    WG 폴더 밖에 놓이는 파일이라 파티션을 파일 이름 접미사로 붙인다
    (트리 초기 입력은 그 WG, inventory 초기 입력은 첫 경로 성분인 TSG).
    """
    if "inventory" in seed:
        rel = Path(seed["inventory"])
        part = rel.parts[0]
    else:
        rel = Path(seed["file"])
        part = wg
    return SEED_STORE / f"{rel.stem}_{part.lower()}{rel.suffix}"


def seed_view(path: Path, seed: dict, wg: str) -> list[str] | bytes:
    """두 초기 입력 파일이 같은지 비교할 때 쓰는 값.

    회의 목록은 수집기가 읽는 회의 이름의 순서만 본다(머리줄은 수집기가 버린다).
    다른 초기 입력은 바이트 그대로 본다.
    """
    if is_meeting_list(seed):
        return meeting_names(path.read_text(encoding="utf-8"), wg)
    return path.read_bytes()


def load_scope() -> dict | None:
    if SCOPE_FILE.exists():
        return json.loads(SCOPE_FILE.read_text(encoding="utf-8"))
    return None


def substitute(text: str, wg: str) -> str:
    out = text.replace("{WG}", wg).replace("{wg}", wg.lower())
    if "{logs_p0}" in out:
        logs_p0 = axis.tree_path("logs", wg=wg, phase=0).relative_to(PROJECT_ROOT)
        out = out.replace("{logs_p0}", str(logs_p0))
    return out


def expand(graph: dict) -> list[Step]:
    """선언 순서대로 (단계, WG) 를 펼친다. 같은 단계 안에서는 WG 순서를 지킨다."""
    partitions = graph.get("partitions", {})
    steps: list[Step] = []
    for st in graph["stages"]:
        for wg in resolve_wgs(st["wgs"], partitions):
            script = None
            if "run" in st:
                script = resolve_at(st.get("at", {}), wg) / st["run"]
            steps.append(Step(
                stage_id=st["id"],
                wg=wg,
                kind=st["kind"],
                script=script,
                argv=[substitute(str(a), wg) for a in st.get("args", [])],
                shell=substitute(st["shell"], wg) if "shell" in st else None,
                gpu=bool(st.get("gpu", False)),
                network=st.get("network"),
                env=list(st.get("env", [])),
                seeds=[resolve_seed(s, wg) for s in st.get("seeds", [])],
                seed_specs=list(st.get("seeds", [])),
                open=st.get("open"),
                inputs=list(st.get("inputs", [])),
                outputs=list(st.get("outputs", [])),
                processing_scope=substitute(st["processing_scope"], wg) if st.get("processing_scope") else None,
            ))
    return steps


def bounded_registry(graph: dict, scope: dict) -> list[dict]:
    """자료 종류별 제한 DAG의 처리기와 필수 검증 순서를 대조한다."""
    import bounded_scope as bounded
    bounded.validate_selection(scope)
    if bounded.is_tdoc_scope(scope):
        from bounded_meetings import ACTIONS
        definitions = [('bounded_meeting_stages', 'bounded.meetings.',
                        'bounded_meetings.py', '회의·TDoc', ACTIONS)]
    elif scope['selection']['data_kinds'] == ['meetings']:
        from bounded_meeting_reports import ACTIONS
        definitions = [('bounded_report_stages', 'bounded.meeting_reports.',
                        'bounded_meeting_reports.py', '회의록', ACTIONS)]
    elif scope['selection']['data_kinds'] == ['CR']:
        from bounded_cr import ACTIONS
        definitions = [('bounded_cr_stages', 'bounded.cr.', 'bounded_cr.py', 'CR', ACTIONS)]
    elif scope['selection']['data_kinds'] == ['email']:
        from bounded_email import ACTIONS
        definitions = [('bounded_email_stages', 'bounded.email.', 'bounded_email.py', '메일', ACTIONS)]
    else:
        from bounded_ts import ACTIONS as TS_ACTIONS
        from bounded_tr import ACTIONS as TR_ACTIONS
        definitions = [entry for entry in (
            ('bounded_stages', 'bounded.ts.', 'bounded_ts.py', 'TS', TS_ACTIONS),
            ('bounded_tr_stages', 'bounded.tr.', 'bounded_tr.py', 'TR', TR_ACTIONS),
        ) if entry[3] in scope['selection']['data_kinds']]
    combined = []
    for key, prefix, script, label, actions in definitions:
        registry = graph.get(key)
        if (not isinstance(registry, list) or any(not isinstance(row, dict) for row in registry)
                or [row.get('id') for row in registry] != [prefix + action for action in actions]):
            raise ValueError(f'제한 {label} DAG의 필수 단계·검증 순서가 다르다')
        previous = None
        for row in registry:
            expected = [] if previous is None else [previous]
            if (row.get('requires', []) != expected or row.get('wgs') != 'RAN'
                    or row.get('run') != script or row.get('at') != {'common': 'bootstrap'}
                    or row.get('args') != ['--wg', '{WG}', '--action', row['id'].removeprefix(prefix)]):
                raise ValueError(f'제한 {label} DAG의 소비 처리기 또는 선행 조건이 다르다')
            previous = row['id']
        combined.extend(registry)
    return combined


def bounded_spec_contract(item: dict | str, scope: dict, wg: str, kind: str) -> dict | str:
    """선언의 공통 경로를 선택 자료별 실제 생성 위치에 연결한다.

    RAN4·5 TS는 기존 적재기가 parsed JSON을 직접 읽으므로 JSON-LD 위치에는
    검증 전용 투영이 들어간다. 파일 신원 snapshot은 그 실제 위치를 사용한다.
    """
    from bounded_spec_sources import paths
    if not isinstance(item, dict):
        return item
    locations = paths(PROJECT_ROOT, scope, wg, kind)
    replacements = {
        f'logs/common/bootstrap/bounded/{{scope_namespace}}/{wg}': locations['work'],
        f'ontology/output/tsg/RAN/formal/instances/phase-1/{wg}': locations['references'],
        f'ontology/output/tsg/RAN/formal/instances/phase-{3 if kind == "TS" else 5}/{wg}'
            + ('/release-aware' if kind == 'TS' else ''): locations['instances'],
    }
    path = substitute(item['path'], wg)
    for old, actual in replacements.items():
        if path == old or path.startswith(old + '/'):
            path = actual.relative_to(PROJECT_ROOT).as_posix() + path[len(old):]
            break
    return {**item, 'path': path.replace('{scope_namespace}', scope['namespace'])}


def expand_for_scope(graph: dict, scope: dict | None) -> list[Step]:
    """전체 구축의 단계와 명시 자료 선택의 전용 DAG를 같은 실행 계약으로 펼친다."""
    import bounded_scope as bounded
    if not bounded.is_bounded(scope):
        return expand(graph)
    registry = bounded_registry(graph, scope)
    specs = bounded.is_spec_scope(scope)
    steps = [step for step in expand({**graph, 'stages': registry})
             if step.wg in scope['wgs'] and (not specs or bounded.selected_documents(
                 scope, step.wg, 'TS' if step.stage_id.startswith('bounded.ts.') else 'TR'))]
    if {step.wg for step in steps} != set(scope['wgs']):
        raise ValueError('제한 DAG가 선택한 WG의 단계를 모두 제공하지 않는다')
    for step in steps:
        kind = 'TS' if step.stage_id.startswith('bounded.ts.') else 'TR'
        for contracts in (step.inputs, step.outputs):
            contracts[:] = [({**item, 'path': item['path'].replace('{scope_namespace}', scope['namespace'])}
                             if isinstance(item, dict) else item) if not specs
                            else bounded_spec_contract(item, scope, step.wg, kind)
                            for item in contracts]
        if bounded.is_meeting_scope(scope):
            meetings = scope.get('meetings', {}).get(step.wg, [])
            label = '회의·TDoc' if bounded.is_tdoc_scope(scope) else '회의록'
            step.processing_scope = ('선택 ' + label + ' ' + ', '.join(meetings)
                                     + ' · 회의 목록·원문 SHA로 파싱·KG·VDB 신원을 대조')
        elif specs:
            documents = bounded.selected_documents(scope, step.wg, kind)
            step.processing_scope = ('선택 ' + kind + ' ' + ', '.join(
                                        f"{row['spec']} {row['release']}" for row in documents)
                                     + ' · 검증 입력 manifest로 파싱·KG·VDB 신원을 대조')
        else:
            selection = scope['selection']
            if selection['data_kinds'] == ['CR']:
                items = [bounded.cr_pack_identity(row['url']) + f" Rel-{row['release']}"
                         for row in selection['cr_packs'] if row['wg'] == step.wg]
                label = 'CR 문서'
            else:
                items = [row['msg_id'] for row in selection['mail']['messages'] if row['wg'] == step.wg]
                label = '메일 메시지'
            step.processing_scope = ('선택 ' + label + ' ' + ', '.join(items)
                                     + ' · 검증 입력 manifest로 파싱·KG·VDB 신원을 대조')
    return steps


def require_scope_dependencies(graph: dict, scope: dict | None, picked: list[Step], state: dict) -> None:
    """제한 DAG의 --from이 아직 실행하지 않은 검증·생성 단계를 생략하지 못하게 한다."""
    import bounded_scope as bounded
    if not bounded.is_bounded(scope):
        return
    available = {key for key, record in state.get('steps', {}).items() if record.get('status') == 'done'}
    requirements = {row['id']: row.get('requires', []) for row in bounded_registry(graph, scope)}
    for step in picked:
        if step.stage_id not in requirements:
            raise ValueError(f'{step.key}: 선택한 제한 DAG 밖의 단계이다')
        preceding = list(requirements[step.stage_id])
        if (step.stage_id == 'bounded.tr.preflight'
                and bounded.selected_documents(scope, step.wg, 'TS')):
            preceding.append('bounded.ts.cq')
        for stage in preceding:
            if f'{stage}@{step.wg}' not in available:
                raise ValueError(f'{step.key}: 검증된 선행 단계가 필요하다: {stage}@{step.wg}')
        available.add(step.key)


def excluded_paths(graph: dict) -> dict[Path, str]:
    """excluded 항목을 모든 WG 에 대해 펼쳐 {경로: 이유} 로 돌려준다."""
    partitions = graph.get("partitions", {})
    out: dict[Path, str] = {}
    for ex in graph.get("excluded", []):
        wgs = resolve_wgs(ex.get("wgs", "RAN"), partitions)
        for wg in wgs:
            out[resolve_at(ex.get("at", {}), wg) / ex["run"]] = ex["why"]
    return out
