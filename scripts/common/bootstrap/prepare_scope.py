#!/usr/bin/env python3
"""prepare_scope.py — WG·자료별 선택 조건을 고르고 초기 입력을 준비한다.

Spec: docs/common/process/internal_install_guide.md 범위 고르기.
Ontology: 선택한 WG·회의 범위와 초기 입력의 신원 계약.
배경: 관리 중인 초기 입력만 갱신하고 저장소 안의 일반 파일에만 기록한다.
Cycle: 최초 범위 선택과 재개 시 초기 입력 보호.

초기 입력(stages.yaml 의 seeds)은 data/ 아래에 있어야 하는데 data/ 는 git 밖이라 clone 에는
없다. 이 스크립트가 추적되는 사본(seeds/)에서 초기 입력을 제자리에 놓는다. 회의 목록은
고른 회의 번호와 포함·제외 폴더 조건으로 줄여서 놓는다. 수집기는 목록에 있는 회의만 받으므로, 회의 범위를
줄이면 회의 문서 · TDoc 목록과 그것으로 짓는 그래프 · 벡터가 그 회의로 줄어든다.

full 구축의 WG·회의 조건(--scope 를 여러 번 줄 수 있다):
  RAN1            RAN1 전체
  RAN1:110-120    RAN1 회의 110 ~ 120 (bis 회의는 본 회의와 번호가 같아 함께 들어간다)
  RAN1:110-       110 부터 목록 끝까지
  RAN1:-99        목록 처음부터 99 까지
  RAN1:115        115 한 번(115bis 가 있으면 함께)
  TSG_RAN         TSG RAN 전체(회의 목록이 없어 번호로 줄이지 못한다)

--scope 를 생략하면 앞서 고른 범위를 다시 놓는다. 최초 준비에는 --scope 와 --build-mode 를
명시한다. bounded는 RAN1~5의 선택 TS/TR·회의 TDoc·최종 회의록·CR 팩·정확 메일 메시지를
자료별 전용 경로로 구축한다. full은 선택한 WG의 전체 구축 경로이며, 회의 조건은 회의·TDoc 계열에
적용한다. full의 TS·TR·CR·메일은 WG 범위를 유지한다.
전체 WG 가 필요하면 각 WG 를 --scope 로 나열한다. 회의 번호 범위는 seeds/ 의
회의 목록 안에서 고르며, 그 밖의 회의는 대조할 기준이 없어 받지 않는다.

지키는 것:
  - 실행기가 실행 문맥이나 단계 상태를 기록한 뒤에는 범위를 바꾸지 않는다. 끝낸 단계는 다시 돌지 않으므로
    범위를 바꾸면 앞 단계와 뒤 단계가 서로 다른 범위로 지어진다. 같은 범위를 다시 놓는 것은 된다.
  - 이미 있는 초기 입력 파일이 놓으려는 내용과 다르면, 이 스크립트가 놓은 그대로(scope.json 의 해시)
    일 때만 바꾼다. 그 밖에는 아무 파일도 쓰지 않고 멈춘다. 손으로 고친 목록이나 이미 지어 둔
    저장소의 목록을 덮지 않기 위해서다.
  - 모든 파일을 먼저 점검하고, 거절할 것이 없을 때만 쓴다.

기록: logs/common/bootstrap/scope.json (실행기 · doctor · 검사기가 읽는다)

사용:
  python3 scripts/common/bootstrap/prepare_scope.py --build-mode bounded --scope RAN1 --data-kind TS --spec RAN1:38.214 --release 18
  python3 scripts/common/bootstrap/prepare_scope.py --build-mode bounded --scope RAN1 --scope RAN3 --document RAN1:TS:38.211:18 --document RAN3:TR:38.743:19
  python3 scripts/common/bootstrap/prepare_scope.py --build-mode bounded --scope RAN1:115-116 --data-kind tdoc
  python3 scripts/common/bootstrap/prepare_scope.py --build-mode full --scope RAN1:110-120 --scope RAN2
  python3 scripts/common/bootstrap/prepare_scope.py --build-mode full --scope RAN1 --meeting RAN1:TSGR1_115
  python3 scripts/common/bootstrap/prepare_scope.py --list-meetings RAN1
  python3 scripts/common/bootstrap/prepare_scope.py --show

LLM 호출: 0건. 네트워크 접근: 0건.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stage_graph as sg  # noqa: E402
import bounded_scope as bounded  # noqa: E402
from bootstrap_runtime import Refused, bootstrap_lock, lock_path, relative_file  # noqa: E402
from atomic_io import write_json_atomic, write_text_atomic  # noqa: E402

PROJECT_ROOT = sg.PROJECT_ROOT
STATE_FILE = sg.SCOPE_FILE.parent / "state.json"   # run_bootstrap.py 의 상태 파일

SCOPE_RE = re.compile(r"^(?P<wg>[A-Za-z0-9_]+)(?::(?P<lo>\d*)(?:-(?P<hi>\d*))?)?$")
SCOPE_REQUIRED_MESSAGE = (
    "처음 범위를 준비할 때는 --scope와 --build-mode를 명시하세요. "
    "소량 업무 구축 예: --build-mode bounded --scope RAN1 --data-kind TS "
    "--spec RAN1:38.214 --release 18. 회의·TDoc 예: --build-mode bounded --scope RAN1:115-116 "
    "--data-kind tdoc. 소량 통합 검증은 install.sh --smoke를 사용하세요."
)


def rel(p: Path) -> str:
    return str(p.relative_to(PROJECT_ROOT))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_scope(text: str) -> tuple[str, list[int | None] | None]:
    """`RAN1:110-120` → ("RAN1", [110, 120]). 번호를 주지 않으면 범위는 None(전체)."""
    m = SCOPE_RE.match(text.strip())
    if not m:
        raise SystemExit(f"--scope {text!r}: WG 또는 WG:시작-끝 꼴이어야 한다")
    wg = m["wg"]
    if text.count(":") == 0:
        return wg, None
    lo, hi = m["lo"], m["hi"]
    if "-" not in text.split(":", 1)[1]:          # RAN1:115
        if not lo:
            raise SystemExit(f"--scope {text!r}: 회의 번호가 없다")
        hi = lo
    if not lo and not hi:
        raise SystemExit(f"--scope {text!r}: 시작과 끝이 모두 비었다")
    rng = [int(lo) if lo else None, int(hi) if hi else None]
    if rng[0] is not None and rng[1] is not None and rng[0] > rng[1]:
        raise SystemExit(f"--scope {text!r}: 시작이 끝보다 크다")
    return wg, rng


def run_started() -> bool:
    if not STATE_FILE.exists():
        return False
    state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return bool(state.get("context")) or bool(state.get("steps"))


def validate_saved_scope(scope: dict | None) -> None:
    """저장된 선택 조건이 손상되었을 때 일부 조건을 무시한 채 다시 기록하지 않는다."""
    if scope is None:
        return
    if not isinstance(scope, dict):
        raise Refused("저장된 범위는 JSON 객체여야 한다")
    mode = scope.get('build_mode', 'full')
    if mode not in {'full', 'bounded'}:
        raise Refused('저장된 build_mode를 확인하지 못했다')
    if mode == 'bounded':
        bounded.validate_selection(scope)
    elif scope.get('selection') is not None or scope.get('namespace') is not None:
        raise Refused('full 범위에 제한 구축 선택 조건이 섞여 있다')
    sg.company_min_tdocs(scope)
    wgs, requested = scope.get("wgs"), scope.get("requested")
    if (not isinstance(wgs, list) or not wgs or any(not isinstance(wg, str) for wg in wgs)
            or len(wgs) != len(set(wgs)) or not isinstance(requested, dict)
            or set(wgs) != set(requested)):
        raise Refused("저장된 WG 목록과 요청 범위가 비었거나 서로 다르다")
    for wg, bounds in requested.items():
        sg.select_meetings([], wg, bounds)
    meetings, written = scope.get("meetings"), scope.get("written")
    if (not isinstance(meetings, dict) or set(meetings) - set(wgs)
            or any(not isinstance(names, list) or any(not isinstance(n, str) for n in names)
                   for names in meetings.values())
            or not isinstance(written, dict)
            or any(not isinstance(name, str) or not isinstance(value, str)
                   or re.fullmatch(r"[a-f0-9]{64}", value) is None for name, value in written.items())):
        raise Refused("저장된 회의 목록 또는 초기 입력 SHA 형식이 다르다")
    filters = scope.get("meeting_filters", {})
    if not isinstance(filters, dict) or set(filters) - set(wgs):
        raise Refused("회의 폴더 조건은 선택한 WG 안에서 지정한다")
    for wg, group in filters.items():
        if (not isinstance(group, dict) or set(group) - {"include", "exclude"}
                or any(not isinstance(values, list) or any(not isinstance(n, str) for n in values)
                       for values in group.values())):
            raise Refused(f"{wg}: 저장된 회의 폴더 조건 형식이 다르다")


def show(scope: dict | None, *, details: bool = False) -> None:
    if scope is None:
        print("고른 범위가 없다(prepare_scope.py 를 아직 돌리지 않았다).")
        return
    print(f"Company 생성 기준: 회사별 기고 {sg.company_min_tdocs(scope)}건 이상")
    if bounded.is_bounded(scope):
        selected = bounded.validate_selection(scope)
        print(f"구축 모드: bounded · namespace {scope['namespace']}")
        print(f"자료: {', '.join(selected['data_kinds'])}")
        for row in bounded.selected_documents(scope):
            print(f"{row['wg']}: {row['kind']} {row['spec']} · {row['release']}")
        for row in selected.get('cr_packs', []):
            print(f"{row['wg']}: CR {bounded.cr_pack_identity(row['url'])} · Rel-{row['release']}")
        for row in (selected.get('mail') or {}).get('messages', []):
            print(f"{row['wg']}: 메일 {row['archive_code']} · {row['msg_id']}")
        print('검증: 선택 범위 CQ · 전체 authored CQ는 원래 full 구축에서 실행한다')
        if not bounded.is_meeting_scope(scope):
            print(f"초기 입력 SHA {len(scope['written'])}개")
            return
    for wg in scope["wgs"]:
        rng = scope["requested"].get(wg)
        names = scope["meetings"].get(wg)
        if names is None:
            print(f"{wg}: 전체")
        else:
            if rng is None:
                what = "전체"
            elif rng[0] is not None and rng[0] == rng[1]:
                what = str(rng[0])
            else:
                what = f"{rng[0] or ''}-{rng[1] or ''}"
            nums = [k for k in map(sg.meeting_number, names) if k is not None]
            span = f"번호 {min(nums)}~{max(nums)}" if nums else "선택 없음"
            print(f"{wg}: 회의 {what} → {len(names)}개 ({span})")
            filters = scope.get("meeting_filters", {}).get(wg, {})
            for key, label in (("include", "포함"), ("exclude", "제외")):
                if filters.get(key):
                    print(f"  {label}: {', '.join(filters[key])}")
            if details:
                for name in names:
                    print(f"  {name}")
    print(f"이 스크립트가 놓은 그대로인 초기 입력 파일 {len(scope['written'])}개(앞서 고른 범위에서 놓은 것 포함)")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 allow_abbrev=False)
    ap.add_argument("--scope", action="append", default=[], metavar="WG[:시작-끝]",
                    help="지을 WG 와 회의 번호 범위(여러 번 줄 수 있다)")
    ap.add_argument("--show", action="store_true", help="지금 고른 범위만 보여 준다")
    ap.add_argument("--details", action="store_true", help="--show에서 선택한 회의 폴더를 모두 표시한다")
    ap.add_argument("--list-meetings", metavar="WG", help="기준 목록의 폴더 이름만 읽는다(쓰기 없음)")
    ap.add_argument("--meeting", action="append", default=[], metavar="WG:폴더",
                    help="정확한 회의 폴더를 포함한다(반복 가능, 숫자 범위와 교집합)")
    ap.add_argument("--exclude-meeting", action="append", default=[], metavar="WG:폴더",
                    help="정확한 회의 폴더를 제외한다(반복 가능)")
    ap.add_argument("--min-company-tdocs", type=int, metavar="N",
                    help="Company 생성에 필요한 최소 기고 수(기본 10, 소량 입력은 1)")
    ap.add_argument('--build-mode', choices=('full', 'bounded'),
                    help='새 범위에 필수. full은 선택 WG 전체 구축, bounded는 지원 자료의 전용 DAG')
    ap.add_argument('--data-kind', action='append', default=[], choices=bounded.KINDS,
                    help='제한 구축의 자료 종류(TS·TR·CR·tdoc·meetings·email)')
    ap.add_argument('--document', action='append', default=[], metavar='WG:TS|TR:규격:Release',
                    help='자료별 종류·규격·Release를 정확히 지정한다(반복 가능, --spec·--release와 별도 사용)')
    ap.add_argument('--spec', action='append', default=[], metavar='WG:번호',
                    help='제한 구축의 정확한 규격 번호(반복 가능)')
    ap.add_argument('--release', action='append', type=int, default=[], metavar='N',
                    help='기존 --spec 선택에 적용할 공통 Release 한 개. 자료별 Release는 --document로 지정')
    ap.add_argument('--cr-pack', action='append', default=[], metavar='WG:Release:공식ZIP_URL',
                    help='CR 팩의 공식 RP ZIP URL과 WG·Release를 지정한다(반복 가능)')
    ap.add_argument('--mail-message', action='append', default=[], metavar='WG:archive_code:msg_id',
                    help='독립 메일 구축의 정확한 메시지를 선택한다(반복 가능)')
    ap.add_argument('--mail-from', help='메일 기간 선택은 지원하지 않는다. --mail-message로 정확 메시지를 지정한다')
    ap.add_argument('--mail-until', help='메일 기간 선택은 지원하지 않는다. --mail-message로 정확 메시지를 지정한다')
    return ap.parse_args()


def selected_materials(args: argparse.Namespace, prev: dict | None, wgs: list[str],
                       requested: dict, filters: dict, minimum: int) -> dict:
    """옵션 생략은 기존 자료 선택을 계승하며 지원 범위는 쓰기 전에 확정한다."""
    materials = bounded.selection_from_options(build_mode=getattr(args, 'build_mode', None),
        data_kinds=getattr(args, 'data_kind', []), specs=getattr(args, 'spec', []),
        releases=getattr(args, 'release', []), documents=getattr(args, 'document', []),
        cr_packs=getattr(args, 'cr_pack', []), mail_messages=getattr(args, 'mail_message', []),
        mail_from=getattr(args, 'mail_from', None),
        mail_until=getattr(args, 'mail_until', None), previous=prev, wgs=wgs,
        requested=requested, meeting_filters=filters, company_min_tdocs=minimum)
    if not bounded.is_spec_scope(materials):
        return materials
    # 배포 초기 입력의 실제 WG 매핑과 대조하며 로컬의 전체 corpus는 읽지 않는다.
    mapping_path = sg.SEED_STORE / 'wg_spec_mapping_ran.json'
    relative_file(PROJECT_ROOT, mapping_path)
    mapping = json.loads(mapping_path.read_text(encoding='utf-8'))
    selected_scope = {**materials, 'wgs': wgs, 'requested': requested, 'full': False,
                      'company_min_tdocs': minimum}
    if filters:
        selected_scope['meeting_filters'] = filters
    for row in bounded.selected_documents(selected_scope):
        if row['spec'] not in mapping.get(row['wg'], {}).get(row['kind'], []):
            raise Refused(f"{row['wg']}: {row['kind']} 초기 매핑에 없는 규격을 선택했다: {row['spec']}")
    return materials


def validate_meeting_seed_range(names: list[str], wg: str, bounds: list[int | None] | None) -> None:
    """제한 회의 구축의 범위 오타를 전체 기준 목록 선택으로 바꾸지 않는다."""
    if bounds is None:
        return
    numbers = [number for name in names if (number := sg.meeting_number(name)) is not None]
    if (not numbers or any(end is not None and not min(numbers) <= end <= max(numbers) for end in bounds)):
        raise Refused(f'{wg}: 제한 회의 범위의 양끝은 배포 기준 목록 안에서 지정한다. '
                      '새 회의 추가는 완료된 구축의 별도 추가 절차에서 정확한 폴더로 지정한다')


def validate_meeting_identities(names: list[str], wg: str) -> None:
    """같은 정규 회의의 대체 FTP 폴더와 처리할 수 없는 폴더를 쓰기 전에 거절한다."""
    identities = [sg.meeting_identity(name, wg) for name in names]
    if not all(identities):
        invalid = ', '.join(name for name, identity in zip(names, identities) if not identity)
        raise Refused(f'{wg}: 처리 대상 회의로 식별되지 않는 폴더: {invalid}. '
                      '미리보기의 실제 폴더를 확인하고 --meeting 또는 --exclude-meeting으로 선택한다')
    if len(identities) != len(set(identities)):
        groups: dict[str, list[str]] = {}
        for name, identity in zip(names, identities):
            groups.setdefault(identity, []).append(name)
        overlap = '; '.join(f'{identity}: {", ".join(folders)}'
                            for identity, folders in groups.items() if len(folders) > 1)
        raise Refused(f'{wg}: 같은 회의의 대체 폴더가 겹친다({overlap}). '
                      '--meeting으로 사용할 정확한 폴더를 하나 선택한다')


def check_control_paths() -> None:
    for path in (sg.SCOPE_FILE, STATE_FILE, sg.SCOPE_FILE.with_suffix(".tmp"),
                 lock_path(PROJECT_ROOT)):
        relative_file(PROJECT_ROOT, path)


def _main(args: argparse.Namespace | None = None, *, validate_only: bool = False) -> int:
    """범위를 대조한다. validate_only에서는 잠금·초기 입력·범위 기록을 만들지 않는다."""
    if args is None:
        args = parse_args()

    if args.list_meetings:
        steps = sg.expand(sg.load())
        stores = {sg.seed_store(spec, step.wg) for step in steps if step.wg == args.list_meetings
                  for spec in step.seed_specs if sg.is_meeting_list(spec)}
        if len(stores) != 1:
            raise Refused(f"{args.list_meetings}: 회의 기준 목록을 하나로 확인하지 못했다")
        store = stores.pop()
        relative_file(PROJECT_ROOT, store)
        print("\n".join(sg.meeting_names(store.read_text(encoding="utf-8"), args.list_meetings)))
        return 0
    if args.show:
        relative_file(PROJECT_ROOT, sg.SCOPE_FILE)
    else:
        check_control_paths()
    prev = sg.load_scope()
    validate_saved_scope(prev)
    if args.show:
        show(prev, details=args.details)
        return 0
    if not args.scope and prev is None:
        print(SCOPE_REQUIRED_MESSAGE, file=sys.stderr)
        return 2

    prev_written = dict((prev or {}).get("written", {}))
    for name in prev_written:
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise Refused("초기 입력 기록은 저장소 상대경로를 사용한다")
        relative_file(PROJECT_ROOT, PROJECT_ROOT / name)

    steps = sg.expand(sg.load())
    all_wgs = list(dict.fromkeys(s.wg for s in steps if s.wg not in sg.SPECIAL_WGS))

    # 초기 입력: 대상 경로 → (stages.yaml 원문, WG). 같은 초기 입력을 여러 단계가 읽는다.
    seeds_by_wg: dict[str, dict[Path, dict]] = {}
    for s in steps:
        for target, spec in zip(s.seeds, s.seed_specs):
            seeds_by_wg.setdefault(s.wg, {})[target] = spec
    meeting_wgs = {wg for wg, d in seeds_by_wg.items() if any(sg.is_meeting_list(sp) for sp in d.values())}
    if prev is not None and (set(prev['requested']) - set(all_wgs)
            or set(prev.get('meeting_filters', {})) - meeting_wgs
            or any(rng is not None and wg not in meeting_wgs for wg, rng in prev['requested'].items())):
        raise Refused("저장된 범위에 지원하지 않는 WG 또는 회의 조건이 있다")

    # 1. 범위
    if args.scope:
        requested: dict[str, list[int | None] | None] = {}
        for text in args.scope:
            wg, rng = parse_scope(text)
            if wg not in all_wgs:
                raise SystemExit(f"--scope {text!r}: 고를 수 있는 WG 는 {', '.join(all_wgs)} 이다")
            if wg in requested:
                raise SystemExit(f"--scope: {wg} 를 두 번 주었다")
            if rng is not None and wg not in meeting_wgs:
                raise SystemExit(f"--scope {text!r}: {wg} 에는 회의 목록이 없어 번호로 줄이지 못한다. {wg} 로만 준다")
            requested[wg] = rng
    else:
        requested = prev["requested"]
    wgs = [wg for wg in all_wgs if wg in requested]
    minimum = getattr(args, 'min_company_tdocs', None)
    if minimum is None:
        minimum = sg.company_min_tdocs(prev or {})
    minimum = sg.company_min_tdocs({'company_min_tdocs': minimum})

    # 명시한 폴더는 WG·숫자 범위와 함께 저장한다. 옵션 없이 재호출할 때만 이전 조건을 재사용한다.
    meeting_filters: dict[str, dict[str, list[str]]] = {}
    if not args.scope and not args.meeting and not args.exclude_meeting:
        meeting_filters = (prev or {}).get("meeting_filters", {})
    else:
        for key, values in (("include", args.meeting), ("exclude", args.exclude_meeting)):
            for value in values:
                wg, separator, name = value.partition(":")
                if not separator or not name or wg not in wgs or wg not in meeting_wgs:
                    raise Refused(f"{value!r}: 선택한 WG의 정확한 회의 폴더를 WG:폴더로 지정한다")
                group = meeting_filters.setdefault(wg, {}).setdefault(key, [])
                if name in group:
                    raise Refused(f"{value!r}: 회의 폴더 조건을 두 번 지정했다")
                group.append(name)
        for group in meeting_filters.values():
            for names in group.values():
                names.sort()

    missing = sg.missing_scope_dependencies(wgs)
    if missing:
        for wg, dependencies in missing.items():
            print(f"{wg}의 구축 입력을 생산할 WG가 범위에 필요하다: {', '.join(dependencies)}", file=sys.stderr)
        print("회사 별칭은 WG별로 생성한다. TSG_RAN 영향 계산에는 RAN1~5의 TS 산출물이 필요하다.\n"
              "필요한 WG를 --scope로 함께 선택한다. 예: --scope TSG_RAN --scope RAN1 --scope RAN2 --scope RAN3 --scope RAN4 --scope RAN5", file=sys.stderr)
        return 2

    materials = selected_materials(args, prev, wgs, requested, meeting_filters, minimum)

    if run_started() and (prev is None or prev["requested"] != requested
                          or prev.get("meeting_filters", {}) != meeting_filters
                          or sg.company_min_tdocs(prev) != minimum
                          or any(prev.get(key) != materials.get(key)
                                 for key in ('build_mode', 'selection', 'namespace'))):
        print("실행기가 이미 구축 상태를 기록했다. 범위를 바꾸면 앞 단계와 뒤 단계의 범위가 달라지므로 바꾸지 않는다.")
        if prev is not None:
            show(prev)
            if prev.get('build_mode') is None and materials.get('build_mode') == 'full':
                print('기존 실행을 재개하려면 새로 추가한 --build-mode를 생략하고 저장된 범위를 그대로 사용한다.')
        print("다른 범위로 지으려면 새 위치에 저장소를 받아 처음부터 짓는다.")
        return 2

    # 2. 놓을 내용
    plan: list[tuple[Path, dict, str, bytes]] = []   # (대상, 원문, WG, 내용)
    meetings: dict[str, list[str]] = {}
    seen: set[Path] = set()
    for wg in [*wgs, *sg.SPECIAL_WGS]:
        for target, spec in seeds_by_wg.get(wg, {}).items():
            if materials.get('build_mode') == 'bounded':
                if bounded.is_meeting_scope(materials):
                    if not sg.is_meeting_list(spec):
                        continue
                elif 'inventory' not in spec:
                    continue
            if target in seen:
                continue
            seen.add(target)
            relative_file(PROJECT_ROOT, target)
            store = sg.seed_store(spec, wg)
            relative_file(PROJECT_ROOT, store)
            if not store.exists():
                raise SystemExit(f"초기 입력 사본이 없다: {rel(store)}")
            if sg.is_meeting_list(spec):
                names = sg.meeting_names(store.read_text(encoding="utf-8"), wg)
                nums = [sg.meeting_number(n) for n in names]
                rng = requested.get(wg)
                if bounded.is_meeting_scope(materials):
                    validate_meeting_seed_range(names, wg, rng)
                picked = sg.select_meetings(names, wg, rng, meeting_filters.get(wg))
                if not any(k is not None for k in nums):
                    raise Refused(f"{wg}: 기준 목록에서 회의 번호를 확인하지 못했다")
                lo, hi = min(k for k in nums if k is not None), max(k for k in nums if k is not None)
                if rng is not None:
                    for end, label in ((rng[0], "시작"), (rng[1], "끝")):
                        if end is not None and not lo <= end <= hi:
                            print(f"{wg}: {label} {end} 는 기준 목록({lo}~{hi}) 밖이다. 목록 밖의 회의는 받지 않는다.")
                if not picked:
                    raise SystemExit(f"{wg}: 고른 범위에 기준 목록의 회의가 하나도 없다(기준 목록 {lo}~{hi})")
                if bounded.is_meeting_scope(materials):
                    validate_meeting_identities(picked, wg)
                meetings[wg] = picked
                plan.append((target, spec, wg, ("\n".join(picked) + "\n").encode("utf-8")))
            else:
                plan.append((target, spec, wg, store.read_bytes()))

    if bounded.is_meeting_scope(materials) and set(meetings) != set(wgs):
        raise Refused('선택한 각 WG의 회의 기준 목록을 확인하지 못했다')
    if bounded.is_meeting_scope(materials) and run_started() and meetings != prev.get('meetings'):
        raise Refused('실행기가 이미 기록한 실제 회의 폴더 목록을 유지한다. 추가 회의는 별도 갱신 절차로 처리한다')

    # 3. 덮어쓰기 점검(쓰기 전에 전부)
    refused, to_write, unchanged = [], [], []
    for target, spec, wg, data in plan:
        r = rel(target)
        if not target.exists():
            to_write.append((target, data))
            continue
        desired = (sg.meeting_names(data.decode("utf-8"), wg) if sg.is_meeting_list(spec) else data)
        if sg.seed_view(target, spec, wg) == desired:
            unchanged.append(r)
        elif prev_written.get(r) == sha256(target.read_bytes()):
            to_write.append((target, data))
        else:
            refused.append(r)
    if refused:
        print("이미 있는 초기 입력이 놓으려는 내용과 다르고, 이 스크립트가 놓은 그대로도 아니어서 아무것도 쓰지 않았다:")
        for r in refused:
            print(f"  {r}")
        print("이 저장소에 이미 지어 둔 데이터가 있는지 확인한다. 처음부터 지으려면 새 위치에 저장소를 받는다.")
        return 2

    if validate_only:
        return 0

    # 4. 쓰기
    written = {r: h for r, h in prev_written.items()
               if (PROJECT_ROOT / r).exists() and sha256((PROJECT_ROOT / r).read_bytes()) == h}
    # Accepted pre-existing seeds are inputs to the same downstream SHA contract.
    for r in unchanged:
        written[r] = sha256((PROJECT_ROOT / r).read_bytes())
    for target, data in to_write:
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(target, data.decode("utf-8"))
        written[rel(target)] = sha256(data)

    full = (set(wgs) == set(all_wgs) and all(rng is None for rng in requested.values())
            and not meeting_filters and materials.get('build_mode') != 'bounded')
    scope = {"requested": requested, "wgs": wgs, "full": full, "meetings": meetings, "written": written}
    scope['company_min_tdocs'] = minimum
    if meeting_filters:
        scope["meeting_filters"] = meeting_filters
    scope.update(materials)
    sg.SCOPE_FILE.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(sg.SCOPE_FILE, scope)

    print(f"초기 입력 {len(to_write)}개를 준비했다 · 이미 같은 것 {len(unchanged)}개.")
    show(scope)
    if not full and not bounded.is_bounded(scope):
        print("\n범위를 줄이면 회의 문서 · TDoc 목록은 고른 회의만 받는다. TS · TR · CR · 메일은 아직 회의 범위로")
        print("줄이지 않고 고른 WG 전체를 받는다.")
    return 0


def main() -> int:
    args = parse_args()
    try:
        if args.details and not args.show:
            raise Refused("--details는 --show와 함께 사용한다")
        if ((args.show or args.list_meetings) and (args.scope or args.meeting or args.exclude_meeting
                                                  or args.min_company_tdocs is not None
                                                  or args.build_mode or args.data_kind or args.spec or args.release
                                                  or args.document or args.cr_pack or args.mail_message
                                                  or args.mail_from or args.mail_until)
                or args.show and args.list_meetings):
            raise Refused("조회 옵션과 범위 변경 옵션은 별도로 실행한다")
        if args.show or args.list_meetings:
            return _main(args)
        check_control_paths()
        if not args.scope and not sg.SCOPE_FILE.is_file():
            print(SCOPE_REQUIRED_MESSAGE, file=sys.stderr)
            return 2
        # Reject implicit full selections before the lock creates its log directory.
        # Recheck inside the lock so another preparer cannot change the saved contract.
        checked = _main(args, validate_only=True)
        if checked != 0:
            return checked
        with bootstrap_lock(PROJECT_ROOT):
            return _main(args)
    except (Refused, ValueError) as exc:
        print(f"거절: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
