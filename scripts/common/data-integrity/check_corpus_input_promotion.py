#!/usr/bin/env python3
"""check_corpus_input_promotion.py — 코퍼스에는 있으나 Phase-1 산출에는 없는 회의를 검사한다.

입력 승격은 코퍼스의 TDoc 목록을 골라 `ontology/input/.../{WG}/TDoc_List/`에
Phase-1 입력으로 복사하는 과정이다. 이름이 같아도 파일의 실제 행 수나 회의 신원이
다를 수 있으므로, 이 검사는 코퍼스의 후보 파일과 Phase-1 산출의 회의를 대조한다.

검사 순서
---------
1. 코퍼스에 TDoc 목록이 있는 회의와 Phase-1 TDoc 산출에 있는 회의를 대조한다.
   회의 신원은 WG의 실제 meeting_id 모듈로 정규화한다.
2. 산출에 없는 회의만 대상으로, 각 후보를 승격 후 파일명으로 임시 복사하고
   실제 Phase-1 process_file을 실행한다. 파싱되는 행이 있으면 미승격으로 기록하고,
   모든 후보가 0행이면 빈 목록만 있는 회의로 구분한다.
이미 TDoc 산출이 한 건 이상 있는 회의는 2단계를 생략하므로, 회의별 TDoc 전체
행 수나 개별 문서의 누락은 이 검사에서 판정하지 않는다.

후보 파일은 source·derived의 회의 폴더에서 재귀로 찾는다. Report 하위의 목록은
포함한다. Docs에서는 바로 아래 파일만 포함하고, 개별 기고의 첨부 폴더는 제외한다.
파일명의 tdoc_list 조건과 허용 확장자는 실제 입력 생성·파싱 규칙을 따른다.
같은 정본 회의에 여러 폴더가 대응하면 모든 후보의 파싱 결과를 대조한다.

WG마다 이름이 같은 파서 모듈이 있으므로 모듈 캐시가 섞이지 않도록 별도 자식
프로세스로 실행한다. 실제 입력과 Phase-1 산출은 수정하지 않는다.

기준값
------
미승격 회의 신원과 사유를 로컬 baseline에 저장한다. 일반 검사는 신원의 추가·제거,
사유 미기재, 읽기·파싱 오류를 실패로 처리한다. 사유의 사실 여부는 직접 검토해야 한다.
--freeze는 현재 신원을 저장하며 기존 사유를 유지한다. 신규 신원에는 '미기재'를
넣고 저장 완료를 반환한다. 해당 사유를 작성하기 전에는 일반 검사를 통과하지 못한다.

Spec: docs/tsg/build/standards/meeting_id_normalization.md §3.2.
Ontology: Phase-1 Meeting·Tdoc의 정본 회의 신원. Cycle: 없음.
LLM 호출: 없음. 로컬 파서와 회의 신원 집합을 대조한다.

사용:
    python3 check_corpus_input_promotion.py            # 검사
    python3 check_corpus_input_promotion.py --freeze   # 확인한 측정치를 로컬 기준값으로 저장
    python3 check_corpus_input_promotion.py --wg RAN3  # 한 WG (내부용 자식 프로세스)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = next(
    p for p in Path(__file__).resolve().parents if (p / ".git").exists()
)

UNSTATED = "미기재"  # 이유 자리표 — 이 값이 남아 있으면 검사는 통과하지 않는다

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_json_atomic  # noqa: E402

#: 이 게이트가 판정하는 TSG. **사유**: Phase 산출이 아직 RAN 에만 놓여 있다.
#: 다른 TSG 의 산출이 놓이면 여기에 이름을 더한다 — WG 목록도 경로도 다시 적지 않는다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))


def corpus_meetings_root(wg):
    return axis.tree_path("corpus", wg=wg, doc_type="meetings")


def phase1_instances(wg):
    return axis.tree_path("ontology_instances", wg=wg, phase=1)


def wg_scripts(wg):
    return axis.tree_path("scripts", wg=wg)
BASELINE = (
    PROJECT_ROOT / "docs" / "common" / "baselines" / "corpus_input_promotion_baseline.json"
)

RESULT_MARK = "##RESULT##"


def _load(path: Path, alias: str):
    spec = importlib.util.spec_from_file_location(alias, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[alias] = module
    spec.loader.exec_module(module)
    return module


def phase1_dir(wg: str) -> Path:
    return wg_scripts(wg) / "phase-1" / "jsonld"


def input_suffixes(wg: str) -> tuple[str, ...]:
    """phase-1 이 입력으로 인정하는 확장자. 여기에 다시 적지 않고 원문에서 읽는다."""
    import ast

    source = (phase1_dir(wg) / "03_tdoc_instances.py").read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        if (
            isinstance(node, ast.Compare)
            and len(node.ops) == 1
            and isinstance(node.ops[0], ast.In)
            and isinstance(node.left, ast.Call)
            and isinstance(node.left.func, ast.Attribute)
            and node.left.func.attr == "lower"
            and isinstance(node.left.func.value, ast.Attribute)
            and node.left.func.value.attr == "suffix"
            and isinstance(node.comparators[0], (ast.Tuple, ast.List, ast.Set))
        ):
            values = [
                e.value
                for e in node.comparators[0].elts
                if isinstance(e, ast.Constant) and isinstance(e.value, str)
            ]
            if values:
                return tuple(values)
    raise RuntimeError(f"{wg}: phase-1 의 확장자 판정을 찾지 못했다")


def produced_meetings(wg: str) -> set[str] | None:
    """TDoc 산출이 한 건 이상 있는 회의의 정규화된 회의번호 집합을 반환한다.

    예를 들어 `tdoc:meeting/RAN5_86-e`와 `TSGR5_86_Electronic`은 같은 회의로
    대조한다. 파일명 표기의 변경은 별도 생성 코드·산출물 일치 검사에서 확인한다.
    """
    tdocs = phase1_instances(wg) / "tdocs.jsonld"
    meetings = phase1_instances(wg) / "meetings.jsonld"
    if not tdocs.exists() and not meetings.exists():
        return None
    if not tdocs.is_file() or not meetings.is_file():
        raise ValueError(f"{wg}: phase-1 산출 두 파일이 모두 필요합니다")

    def nodes(path):
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
        graph = data.get("@graph") if isinstance(data, dict) else data
        if not isinstance(graph, list) or any(not isinstance(n, dict) for n in graph):
            raise ValueError(f"{path}: JSON-LD graph must be a list of objects")
        return graph

    canonical_of = {}
    for node in nodes(meetings):
        identity = node.get("@id", "")
        if not isinstance(identity, str):
            raise ValueError(f"{meetings}: meeting ID must be a string")
        if identity.startswith("tdoc:meeting/"):
            canonical = node.get("tdoc:canonicalMeetingNumber", node.get("tdoc:meetingNumber"))
            if canonical is not None and (not isinstance(canonical, str) or not canonical):
                raise ValueError(f"{meetings}: meeting number must be a nonempty string")
            slug = identity.rsplit("/", 1)[-1]
            if slug in canonical_of and canonical_of[slug] != canonical:
                raise ValueError(f"{meetings}: conflicting meeting identity {identity}")
            canonical_of[slug] = canonical

    found: set[str] = set()
    for node in nodes(tdocs):
        identity = node.get("presentedAt")
        if identity is None:
            continue
        if not isinstance(identity, str) or not identity.startswith("tdoc:meeting/"):
            raise ValueError(f"{tdocs}: presentedAt must be a meeting IRI")
        slug = identity.rsplit("/", 1)[-1]
        found.add(canonical_of.get(slug) or slug.replace("_", "#", 1))
    return found


def belongs_to_meeting(rel: Path) -> bool:
    """후보 경로를 현재 회의의 TDoc 목록으로 취급할 수 있는지 반환한다.

    `Docs/` 바로 아래 파일은 포함하고 개별 기고의 첨부 폴더는 제외한다.
    첨부된 다른 회의의 목록이 현재 회의에 잘못 연결되는 것을 방지한다.
    `Report/` 등 나머지 경로는 하위 폴더도 포함한다.
    """
    parts = rel.parts
    if parts and parts[0].lower() == "docs":
        return len(parts) == 2      # Docs/<파일> 까지만
    return True


def corpus_meetings(wg: str, suffixes: tuple[str, ...] | None = None) -> dict[str, list[Path]]:
    """코퍼스가 TDoc 목록을 갖고 있는 회의 → 후보 파일들.

    탐색은 재귀(생성 코드의 상위집합)로 하되 소속 경계는 지킨다.
    """
    suffixes = set(input_suffixes(wg) if suffixes is None else suffixes)
    found: dict[str, list[Path]] = {}
    def fail(error):
        raise error
    for slot in ("derived", "source"):
        root = corpus_meetings_root(wg) / slot
        if not root.is_dir():
            continue
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            hits = []
            for directory, dirs, files in os.walk(folder, onerror=fail):
                relative = Path(directory).relative_to(folder)
                if len(relative.parts) == 1 and relative.name.lower() == "docs":
                    dirs.clear()  # 기고 첨부 디렉토리는 이 회의의 목록 범위 밖이다.
                dirs.sort()
                for name in sorted(files):
                    p = Path(directory) / name
                    if (p.is_file() and p.suffix.lower() in suffixes
                            and "tdoc_list" in p.name.lower()
                            and belongs_to_meeting(p.relative_to(folder))):
                        hits.append(p)
            if hits:
                found.setdefault(folder.name, []).extend(hits)
    return found


def run_wg(wg: str) -> dict:
    """한 WG 을 자기 프로세스 안에서 판정한다."""
    meeting_id = _load(phase1_dir(wg) / "meeting_id.py", f"_gate_meeting_id_{wg}")
    produced = produced_meetings(wg)
    if produced is None:
        return {"ready": False}

    suffixes = input_suffixes(wg)
    corpus = corpus_meetings(wg, suffixes)

    def slug_of(folder: str) -> str | None:
        """승격했을 때 붙을 이름을 phase-1 이 어느 회의로 읽는가 → 정본 회의번호."""
        read = meeting_id.extract_meeting_from_filename(
            f"TDoc_List_{folder}{suffixes[0]}"
        )
        if not read:
            return None
        return meeting_id.canonical_meeting_id(read)

    unreadable_names: list[str] = []
    absent: dict[str, list[tuple[str, list[Path]]]] = {}
    for folder, candidates in corpus.items():
        slug = slug_of(folder)
        if slug is None:
            unreadable_names.append(folder)
            continue
        if slug not in produced:
            absent.setdefault(slug, []).append((folder, candidates))

    lost: dict[str, int] = {}
    hollow: list[str] = []
    if absent:
        module = _load(
            phase1_dir(wg) / "03_tdoc_instances.py", f"_gate_tdoc_instances_{wg}"
        )
        for slug, folders in sorted(absent.items()):
            # 정본형은 여러 폴더를 같은 회의로 모은다. 후보는 모두 유지하되
            # 승격 후 이름은 각 후보의 원래 **회의 폴더**로 정해진다.
            best = max(
                (yield_of(module, p, f"TDoc_List_{folder}{p.suffix.lower()}")
                 for folder, candidates in folders for p in candidates),
                default=0,
            )
            if best > 0:
                lost[slug] = best
            else:
                hollow.append(slug)

    return {
        "ready": True,
        "corpus": len(corpus),
        "produced": len(produced),
        "lost": lost,
        "hollow": sorted(hollow),
        "unreadable_names": sorted(unreadable_names),
    }


def yield_of(module, path: Path, as_name: str) -> int:
    """후보를 실제 승격 파일명 `as_name`으로 임시 복사해 파싱되는 TDoc 수를 센다.

    파일명에서 회의를 읽는 파서이므로 원래 이름 대신 승격 후 이름으로 검사한다.
    참가자 명부 등 TDoc 행이 없는 파일과 파싱할 수 있는 목록을 구분한다.
    """
    import contextlib
    import inspect
    import io

    try:
        params = list(inspect.signature(module.process_file).parameters)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / as_name
            shutil.copy2(path, target)
            args = [target, module.load_company_aliases()]
            if len(params) >= 3:
                args.append(set())
            with contextlib.redirect_stdout(io.StringIO()):
                out = module.process_file(*args)
        instances = out[0] if isinstance(out, tuple) else out
        return len(instances)
    except Exception as exc:
        raise RuntimeError(f"Cannot measure promoted input {path}: {exc}") from exc


def report(wg: str, data: dict) -> None:
    if not data.get("ready"):
        print(f"[{wg}] phase-1 산출이 없어 판정 대상 아님")
        return
    print(
        f"[{wg}] 코퍼스 회의 {data['corpus']} · 산출 회의 {data['produced']} · "
        f"승격 안 된 회의 {len(data['lost']) + len(data['hollow'])}"
        f"(알맹이 있음 {len(data['lost'])} · 빈 목록만 {len(data['hollow'])})"
    )
    for slug, rows in sorted(data["lost"].items()):
        print(f"   🔴 {slug}: 코퍼스는 {rows:,}행을 갖고 있는데 산출에 없다")
    for name in data["unreadable_names"]:
        print(f"   ⚠ 승격 이름을 phase-1 이 회의로 읽지 못함: {name}")


def _main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true", help="현 실측을 baseline 으로 동결")
    ap.add_argument("--wg", choices=WGS, help="한 WG 만 판정한다(내부용 자식 프로세스)")
    args = ap.parse_args()

    if args.wg:
        data = run_wg(args.wg)
        report(args.wg, data)
        print(RESULT_MARK + json.dumps(data, ensure_ascii=False))
        return 1 if data.get('unreadable_names') else 0

    observed: dict[str, list[str]] = {}
    skipped: list[str] = []
    observed_corpus = 0
    for wg in WGS:
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--wg", wg],
            capture_output=True,
            text=True,
        )
        data: dict = {}
        result_count = 0
        for line in proc.stdout.splitlines():
            if line.startswith(RESULT_MARK):
                result_count += 1
                data = json.loads(line[len(RESULT_MARK):])
            else:
                print(line)
        if proc.returncode != 0 or result_count != 1 or not isinstance(data, dict) or not data:
            print(f"🔴 [{wg}] 판정 자체가 실패했다\n{proc.stderr[-800:]}")
            return 1
        if type(data.get("ready")) is not bool:
            raise ValueError(f"{wg}: child ready must be a boolean")
        if not data["ready"]:
            skipped.append(wg)
            continue
        if (any(type(data.get(key)) is not int or data[key] < 0
                for key in ("corpus", "produced"))
                or not isinstance(data.get("lost"), dict)
                or any(not isinstance(m, str) or not m or type(n) is not int or n <= 0
                       for m, n in data["lost"].items())
                or any(not isinstance(data.get(key), list)
                       or any(not isinstance(m, str) or not m for m in data[key])
                       for key in ("hollow", "unreadable_names"))):
            raise ValueError(f"{wg}: incomplete or invalid child observation")
        observed_corpus += data["corpus"]
        if data.get('unreadable_names'):
            print(f"🔴 [{wg}] 승격 이름의 회의 신원을 판정하지 못했다")
            return 1
        if data["lost"]:
            observed[wg] = sorted(data["lost"])

    if not observed_corpus:
        print("🔴 검사한 코퍼스 TDoc 목록 회의가 0건입니다. 수집·입력 범위를 확인하십시오.")
        return 1

    prior = {}
    if BASELINE.exists():
        document = json.loads(BASELINE.read_text(encoding="utf-8"))
        prior = document.get("unpromoted") if isinstance(document, dict) else None
        if not isinstance(prior, dict) or any(
            not isinstance(wg, str) or not isinstance(meetings, dict)
            or any(not isinstance(m, str) or not m or not isinstance(why, str)
                   or not why.strip() for m, why in meetings.items())
            for wg, meetings in prior.items()
        ):
            raise ValueError("baseline unpromoted must map meeting identities to reasons")

    if args.freeze:
        # 기존 사유는 유지하고 신규 회의에만 UNSTATED를 저장한다.
        # 일반 검사는 사유가 UNSTATED인 기준 항목을 거절한다.
        frozen = {
            wg: {m: prior.get(wg, {}).get(m, UNSTATED) for m in meetings}
            for wg, meetings in observed.items()
        }
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, {"unpromoted": frozen})
        blank = [f"{wg}/{m}" for wg, ms in frozen.items()
                 for m, why in ms.items() if why == UNSTATED]
        print(
            f"\n동결: {BASELINE.relative_to(PROJECT_ROOT)} — "
            f"미승격 {sum(len(v) for v in frozen.values())}건"
        )
        if blank:
            print(f"🔴 이유 미기재 {len(blank)}: {', '.join(blank)} — 파일에 직접 적을 것")
        return 0

    if not BASELINE.exists():
        print(
            f"\n🔴 baseline 이 없다: {BASELINE.relative_to(PROJECT_ROOT)} — --freeze 로 먼저 얼릴 것"
        )
        return 1

    base = prior
    drift = 0
    for wg in sorted(set(base) | set(observed)):
        before, now = set(base.get(wg, {})), set(observed.get(wg, []))
        added, gone = sorted(now - before), sorted(before - now)
        if added:
            print(f"🔴 [{wg}] baseline 에 없던 미승격 {len(added)}: {', '.join(added)}")
            drift += 1
        if gone:
            print(
                f"🔴 [{wg}] baseline 에 있던 미승격이 사라짐 {len(gone)}: {', '.join(gone)}"
                " — 채웠다면 --freeze 로 다시 얼릴 것"
            )
            drift += 1
        blank = sorted(m for m in now & before if base[wg].get(m, UNSTATED) == UNSTATED)
        if blank:
            print(
                f"🔴 [{wg}] 이유가 적히지 않은 동결 {len(blank)}: {', '.join(blank)}"
                f" — {BASELINE.relative_to(PROJECT_ROOT)} 에 이유를 적을 것"
            )
            drift += 1

    if drift:
        print(f"\n🔴 baseline 대비 표류 {drift}건")
        return 1

    print(
        f"\n✅ 코퍼스가 가졌는데 승격되지 않은 회의 "
        f"{sum(len(v) for v in observed.values())}건이 baseline 과 동일"
        + (f" (판정 대상 아님: {', '.join(skipped)})" if skipped else "")
    )
    return 0


def main() -> int:
    try:
        return _main()
    except (OSError, UnicodeError, ValueError, RuntimeError, SyntaxError) as exc:
        print(f"🔴 승격 검사를 완료하지 못했습니다: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
