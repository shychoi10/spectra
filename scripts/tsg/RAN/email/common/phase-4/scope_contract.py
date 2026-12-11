#!/usr/bin/env python3
"""scope_contract.py — 메일 E-4 비준 계약(Spec §2.1 스코프와 그 하류 실측치)의 단일 정본 읽기·추가.

계약 수치는 WG 마다 한 파일 `docs/tsg/RAN/email/<WG>/phase-4/ratified_scope_contract.json` 에 둔다.
E-4 스크립트(01~05)와 CQ 게이트(cq_probe_anchor_health)는 이 파일만 읽고, 수치를 코드에 다시 적지 않는다
— 코드 리터럴과 실행 기록이 따로 계약을 들고 있으면 두 벌이 되어 상류 적재가 바뀔 때마다 갈린다.

파일은 append-only 비준 이력이다:

    {"wg": ..., "description": ..., "ratifications": [ {"seq", "ratified_run", "basis",
                                                        "provenance", "sections": {...}}, ... ]}

한 비준 기록은 자기가 다시 잰 절(section)만 담는다. 어느 절의 현재 계약 = 그 절을 담은 **마지막** 기록이다.
옛 기록은 고치지도 지우지도 않는다(재비준 = 새 기록을 뒤에 덧붙임). 실행 기록(logs/)은 실행할 때마다
다시 쓰이므로 계약이 될 수 없다 — 기록을 계약으로 읽으면 다음 실행이 스스로를 비준하게 된다.

계약 파일이 없거나 요구한 절이 없으면 ABORT 한다(빈 대조로 통과시키지 않는다).

재비준(`ratify`)은 절마다 같은 경로를 탄다: 각 스크립트가 READ 세션 · 읽기 전용 scroll 로 그 절을 다시 재고,
이 모듈이 직전 현재값과의 차이를 계산해 provenance 에 남긴 뒤 새 기록 하나를 덧붙인다. 절의 최상위 키 집합이
바뀌는 재측정은 값의 갱신이 아니라 계약 형식(의미)의 변경이므로 여기서 ABORT 한다. 형식 변경은 원문·현행 Spec·실측 근거를 대조하는 별도 기술 검토로 결정한다.
스크립트의 `--ratify-<절> --basis "<근거>"` 플래그는 `add_ratify_args` · `selected_sections` 로 같은 규칙을 쓴다.

## Changelog
- 1.1.0: 공통 재비준 경로 `ratify` · 값 차이 `value_diff` · CLI 헬퍼 `add_ratify_args`/`selected_sections` 추가.
- 1.0.0: 최초 작성.
"""
from __future__ import annotations

__version__ = "1.1.0"

import json
import math
import contextlib
import fcntl
import stat
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis  # noqa: E402

CONTRACT_NAME = "ratified_scope_contract.json"
FRESH_ROOT_ENV = "SPECTRA_EMAIL_E4_CONTRACT_ROOT"
FRESH_ROOT = Path("logs/common/bootstrap/email-e4-contracts")


def contract_path(wg: str) -> Path:
    if os.environ.get(FRESH_ROOT_ENV):
        base = Path(os.environ[FRESH_ROOT_ENV])
        base = base if base.is_absolute() else _ROOT / base
        return base / wg / CONTRACT_NAME
    return axis.tree_path("docs", wg=wg, track="email", phase=4, root=_ROOT) / CONTRACT_NAME


def load_measurement(path: Path):
    """계약이 아직 없는 최초 계수 측정만 연다. main 실행에는 사용하지 못한다."""
    spec = importlib.util.spec_from_file_location("email_e4_measure_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    module._EMAIL_E4_MEASUREMENT_ONLY = True
    spec.loader.exec_module(module)
    return module


def require_execution(namespace: dict) -> None:
    if namespace.get("_EMAIL_E4_MEASUREMENT_ONLY"):
        sys.exit("[ABORT] 계약 없는 측정 모듈의 main 실행은 허용하지 않는다")


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(_ROOT))
    except ValueError:
        return str(path)


def load(wg: str, path: Path | None = None) -> dict:
    path = path or contract_path(wg)
    if not path.exists():
        sys.exit(f"[ABORT] 비준 계약 없음: {_rel(path)} — Spec §2.1 재검증 후 비준이 먼저다")
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("wg") != wg or not isinstance(doc.get("ratifications"), list):
        sys.exit(f"[ABORT] 비준 계약 형식 위반(wg={doc.get('wg')!r}): {_rel(path)}")
    return doc


def current(wg: str, section: str, path: Path | None = None) -> tuple[dict, dict]:
    """절 `section` 의 현재 계약 = 그 절을 담은 마지막 비준 기록. (값, 기록 메타) 를 돌려준다."""
    path = path or contract_path(wg)
    doc = load(wg, path)
    for entry in reversed(doc["ratifications"]):
        if section in entry.get("sections", {}):
            meta = {k: entry.get(k) for k in ("seq", "ratified_run", "basis")}
            meta["path"] = _rel(path)
            return entry["sections"][section], meta
    sys.exit(f"[ABORT] 비준 계약에 절 {section!r} 없음: {_rel(path)} — 비준이 먼저다")


def easy_body_exemptions(wg: str, thread_counts: dict, *, root: Path | None = None) -> set[str]:
    """청크가 없는 easy 스레드가 입력상 실제 빈 본문인지 대조합니다."""
    source_root = root if root is not None else _ROOT
    phase2 = _ROOT / "scripts/tsg/RAN/email/common/phase-2"
    if str(phase2) not in sys.path:
        sys.path.insert(0, str(phase2))
    from vdb_verdicts import source_body_summary
    summary = source_body_summary(
        source_root / "data/corpus/tsg/RAN/email" / wg / "threads.jsonl", wg=wg)
    if (not isinstance(thread_counts, dict) or
            any(not isinstance(key, str) or not key.strip() or type(n) is not int or n < 0
                for key, n in thread_counts.items())):
        raise ValueError("E-4 easy 스레드별 청크 계수가 유효하지 않습니다")
    selected = set(thread_counts)
    if not selected <= summary["threads"]:
        raise ValueError("E-4 easy 그룹에 정규 메일 입력에 없는 스레드가 있습니다")
    expected_empty = selected & summary["empty_threads"]
    observed_empty = {key for key, count in thread_counts.items() if count == 0}
    if observed_empty != expected_empty:
        raise ValueError("E-4 easy 청크 부재가 입력상 빈 본문과 다릅니다. 벡터 누락·이전 포인트를 확인하세요")
    return expected_empty


SCI_CHANNELS = ("tdoc", "resolution", "section", "easy")
SEM_CHANNELS = SCI_CHANNELS[:3]


def _count(value, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"E-4 {label}: 0 이상의 정수 계수가 필요합니다")
    return value


def _counts(value, label: str) -> dict:
    if not isinstance(value, dict) or any(not isinstance(k, str) or not k for k in value):
        raise ValueError(f"E-4 {label}: 이름별 계수 형식이 다릅니다")
    return {k: _count(v, label + "." + k) for k, v in value.items()}


def measure_manifest_section(module) -> tuple[dict, dict]:
    """현재 그래프의 상태·candidate 채널·corroboration 계수를 읽기 전용으로 저장합니다."""
    cypher = """
MATCH ()-[a:ANCHORS]->()
WHERE a.state = 'candidate' AND a.channel = $ch
RETURN count(*) AS n,
 sum(CASE WHEN a.corr_bracketId_match = true THEN 1 ELSE 0 END) AS cbm,
 sum(CASE WHEN a.corr_meeting_match = true THEN 1 ELSE 0 END) AS cmm,
 sum(CASE WHEN a.corr_bracketId_tdoc_direct = true THEN 1 ELSE 0 END) AS cbtd
"""
    driver = module.GraphDatabase.driver(module.NEO4J_URI, auth=module.NEO4J_AUTH)
    try:
        with driver.session(default_access_mode=module.READ_ACCESS) as session:
            before = module.run_audit(session)
            for key in ("nodes", "rels", "anchors"):
                _count(before.get(key), "manifest " + key)
            states = _counts(before.get("states"), "manifest states")
            channels = _counts(before.get("candidate_channels"), "manifest channels")
            if (sum(states.values()) != before["anchors"] or
                    sum(channels.values()) != states.get("candidate", 0)):
                raise ValueError("E-4 manifest 상태·채널 합계가 그래프 감사와 다릅니다")
            corroboration = {}
            for ch in SEM_CHANNELS:
                row = session.run(cypher, ch=ch).single(strict=True)
                if _count(row["n"], ch) != before["candidate_channels"].get(ch, 0):
                    raise ValueError("E-4 manifest 측정 중 의미 채널 계수가 바뀌었습니다")
                corroboration[ch] = {key: _count(row[key], ch + "." + key)
                                      for key in ("cbm", "cmm", "cbtd")}
            if module.run_audit(session) != before:
                raise ValueError("E-4 manifest 측정 전후 그래프 계수가 다릅니다")
    finally:
        driver.close()
    return {"audit": before, "corroboration": corroboration}, {"method": "READ audit and aggregate counts"}


def check_manifest_audit(manifest: dict, audit: dict) -> None:
    """manifest 측정이 같은 전이 후 그래프 감사에 속하는지 확인합니다."""
    measured = manifest["audit"]
    if (any(measured.get(key) != audit[key] for key in ("nodes", "rels")) or
            measured.get("anchors") != audit["anchors_total"] or
            any(measured.get("states", {}).get(key, 0) != audit[key]
                for key in ("active", "stale", "candidate"))):
        raise ValueError("E-4 manifest 측정이 전이 후 보존 감사와 다릅니다")


def sci_measurement_samples(groups: dict, exempt: set) -> dict:
    """현재 그룹에서 SCI 계산 가능 개체 수와 채널별 재현 표본을 선택합니다.

    벡터가 두 개 이상인 그룹 중 멤버 수·URI 순서로 첫 그룹을 선택합니다.
    easy의 빈 본문 스레드는 계산 대상에서 제외하고 원래 그룹 신원도 보존합니다.
    """
    eligible, samples = {}, []
    for ch in SCI_CHANNELS:
        choices = []
        for uri, raw in groups[ch].items():
            if (not isinstance(uri, str) or not uri.strip() or not isinstance(raw, (list, tuple))
                    or any(not isinstance(m, str) or not m.strip() for m in raw)
                    or len(raw) != len(set(raw))):
                raise ValueError("E-4 SCI 그룹 신원·멤버가 없거나 중복되었습니다")
            source_members = sorted(raw)
            members = [m for m in source_members if ch != "easy" or m not in exempt]
            if len(members) >= 2:
                choices.append((len(members), uri, source_members, members))
        eligible[ch] = len(choices)
        if not choices:
            raise ValueError(f"E-4 {ch}: SCI 재현에 필요한 두 멤버 이상의 그룹이 없습니다")
        n, uri, source_members, members = min(choices)
        samples.append({"channel": ch, "entity_URI": uri, "n": n,
                        "source_members": source_members, "members": members})
    return {"eligible_entities": eligible, "samples": samples}


def sci_sample_contract(wg: str, entities: list) -> list[dict]:
    """계약 표본과 실제 SCI 개체를 대조합니다. 과거 고정 표본으로 대체하지 않습니다."""
    frozen, _ = current(wg, "sci")
    eligible = _counts(frozen.get("eligible_entities"), "SCI eligible_entities")
    samples = frozen.get("samples")
    if set(eligible) != set(SCI_CHANNELS) or any(n == 0 for n in eligible.values()):
        raise ValueError("E-4 SCI 계약은 네 채널 모두 계산 가능한 개체를 포함해야 합니다")
    if not isinstance(samples, list) or len(samples) != len(SCI_CHANNELS):
        raise ValueError("E-4 현재 범위의 SCI 표본 계약이 없습니다. 최초 측정·기록 형식을 확인하세요")
    if not isinstance(entities, list):
        raise ValueError("E-4 SCI entities 목록이 없습니다")
    by_key, actual = {}, dict.fromkeys(SCI_CHANNELS, 0)
    for entity in entities:
        ch, uri = entity.get("channel"), entity.get("entity_URI")
        if (ch not in actual or not isinstance(uri, str) or not uri.strip()
                or (ch, uri) in by_key or _count(entity.get("n"), "SCI n") < 2
                or any(type(entity.get(key)) not in (int, float) or not math.isfinite(entity[key])
                       for key in ("sci", "mu", "var"))):
            raise ValueError("E-4 SCI 개체 신원·측정값이 없거나 유효하지 않습니다")
        by_key[ch, uri] = entity
        actual[ch] += 1
    if actual != eligible:
        raise ValueError("E-4 SCI 채널별 계산 개체 수가 현재 범위 계약과 다릅니다")
    seen = set()
    for sample in samples:
        ch, uri = sample.get("channel"), sample.get("entity_URI")
        if ch not in actual or ch in seen or (ch, uri) not in by_key:
            raise ValueError("E-4 SCI 표본이 현재 측정에 없거나 채널이 중복되었습니다")
        seen.add(ch)
        members = sample_members(samples, ch, uri, sample.get("source_members"))
        if len(members) != by_key[ch, uri]["n"]:
            raise ValueError("E-4 SCI 표본의 측정 멤버 수가 계약과 다릅니다")
    return samples


def sample_members(samples: list, ch: str, uri: str, live_members) -> list:
    """저장한 표본의 전체 그룹을 대조하고, 벡터가 있는 멤버만 반환합니다."""
    matches = [s for s in samples if s.get("channel") == ch and s.get("entity_URI") == uri]
    if len(matches) != 1:
        raise ValueError("E-4 SCI 표본 계약은 개체마다 한 개가 필요합니다")
    sample = matches[0]
    source, members = sample.get("source_members"), sample.get("members")
    for values in (source, members, live_members):
        if (not isinstance(values, (list, tuple)) or any(not isinstance(v, str) or not v.strip() for v in values)
                or len(values) != len(set(values))):
            raise ValueError("E-4 SCI 표본 멤버가 없거나 중복되었습니다")
    if (source != sorted(live_members) or members != sorted(members) or
            len(members) < 2 or len(members) != _count(sample.get("n"), "SCI sample n") or
            not set(members) <= set(source) or ch != "easy" and members != source):
        raise ValueError("E-4 SCI 표본의 그룹·유효 멤버가 현재 범위 계약과 다릅니다")
    return members


def theta_expectations(wg: str, tds: dict, sci: dict) -> dict:
    """현재 범위의 동결 계수와 실제 TDS/SCI 기록을 대조해 θ 검사 기대값을 반환합니다."""
    audit, _ = current(wg, "audit")
    manifest = audit.get("manifest")
    if not isinstance(manifest, dict) or not isinstance(manifest.get("audit"), dict):
        raise ValueError("E-4 현재 범위의 manifest 감사 계약이 없습니다. 최초 측정·기록 형식을 확인하세요")
    before = manifest["audit"]
    states = _counts(before.get("states"), "manifest states")
    channels = _counts(before.get("candidate_channels"), "manifest channels")
    graph = {key: _count(before.get(key), "manifest " + key) for key in ("nodes", "rels", "anchors")}
    if (set(states) - {"active", "stale", "candidate", "provisional"} or
            set(channels) - {"tdoc", "resolution", "section", "meeting", "agenda", "cr"} or
            sum(states.values()) != graph["anchors"] or sum(channels.values()) != states.get("candidate", 0)):
        raise ValueError("E-4 manifest 상태·채널 합계가 계약과 다릅니다")
    for key in ("stored", "live"):
        previous = audit.get(key, {})
        if any(previous.get(k) != v for k, v in {
                "nodes": graph["nodes"], "rels": graph["rels"], "anchors_total": graph["anchors"],
                **{s: states.get(s, 0) for s in ("active", "stale", "candidate")}}.items()):
            raise ValueError("E-4 manifest 감사가 전이 후 보존 감사와 다릅니다")
    corr = manifest.get("corroboration")
    if not isinstance(corr, dict) or set(corr) != set(SEM_CHANNELS):
        raise ValueError("E-4 manifest corroboration 계약이 없습니다")
    sci_frozen, _ = current(wg, "sci")
    for ch in SEM_CHANNELS:
        values = _counts(corr[ch], "corroboration " + ch)
        if (set(values) != {"cbm", "cmm", "cbtd"} or any(v > channels.get(ch, 0) for v in values.values())
                or sci_frozen.get("channels", {}).get(ch, {}).get("edges") != channels.get(ch, 0)):
            raise ValueError("E-4 corroboration·SCI 의미 채널 계수가 현재 범위 계약과 다릅니다")
    sci_sample_contract(wg, sci.get("entities"))
    tds_frozen, _ = current(wg, "tds")
    for stored, field in (("points", "points_scrolled"), ("groups", "groups_total"),
                          ("multi_groups", "groups_multi_variant"), ("all_pairs", "pairs_all_c_n_2")):
        if _count(tds.get(field), "TDS " + field) != _count(tds_frozen.get(stored), "TDS " + stored):
            raise ValueError("E-4 TDS 기록의 모집단이 현재 범위 계약과 다릅니다")
    groups, identities, basis, excluded, all_pairs = tds.get("groups"), set(), 0, 0, 0
    if not isinstance(groups, list) or len(groups) != tds_frozen["multi_groups"]:
        raise ValueError("E-4 TDS 다중 판본 그룹 수가 계약과 다릅니다")
    for group in groups:
        identity = group.get("group")
        if (not isinstance(identity, list) or len(identity) != 3 or
                not all(isinstance(v, str) and v.strip() for v in identity[:2]) or
                type(identity[2]) is not int or tuple(identity) in identities):
            raise ValueError("E-4 TDS 그룹 신원이 없거나 중복되었습니다")
        identities.add(tuple(identity))
        n, pairs = _count(group.get("n_variants"), "TDS variants"), group.get("pairs")
        if n < 2 or not isinstance(pairs, list) or len(pairs) != n - 1:
            raise ValueError("E-4 TDS 인접 쌍 수와 판본 수가 다릅니다")
        all_pairs += n * (n - 1) // 2
        n_basis = 0
        for pair in pairs:
            reasons = pair.get("excluded_reasons", [])
            if not isinstance(reasons, list) or any(not isinstance(r, str) or not r for r in reasons):
                raise ValueError("E-4 TDS 제외 사유 형식이 다릅니다")
            if reasons:
                excluded += 1
            else:
                if type(pair.get("tds")) not in (int, float) or not math.isfinite(pair["tds"]):
                    raise ValueError("E-4 TDS 유효 쌍의 측정값이 없습니다")
                n_basis += 1
        if _count(group.get("n_pairs_tds_basis"), "TDS group basis") != n_basis:
            raise ValueError("E-4 TDS 그룹의 유효 쌍 수가 기록과 다릅니다")
        basis += n_basis
    if all_pairs != tds_frozen["all_pairs"]:
        raise ValueError("E-4 TDS 전체 쌍 합계가 현재 범위 계약과 다릅니다")
    detail = tds.get("anchored_intersection", {}).get("detail")
    if not isinstance(detail, list):
        raise ValueError("E-4 TDS anchored 교집합 기록이 없습니다")
    expected_tds = {"pairs": basis + excluded, "basis": basis, "excluded": excluded, "intersection": len(detail)}
    for key, count in (("pairs_adjacent", basis + excluded), ("pairs_tds_basis", basis), ("pairs_excluded", excluded)):
        if _count(tds.get(key), "TDS " + key) != count:
            raise ValueError("E-4 TDS 쌍 요약과 실제 그룹 기록이 다릅니다")
    if _count(tds["anchored_intersection"].get("intersection_count"), "TDS intersection") != len(detail):
        raise ValueError("E-4 TDS 교집합 요약과 상세 기록이 다릅니다")
    return {"graph": graph, "states": states, "channels": channels, "corroboration": corr,
            "tds": expected_tds, "sci_entities": len(sci["entities"])}


@contextlib.contextmanager
def _contract_lock(path: Path):
    """동일 파일의 append를 직렬화한다. lock inode는 교체하지 않는다."""
    lock = path.with_name("." + path.name + ".lock")
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def append_ratification(wg: str, sections: dict, *, ratified_run: str, basis: str,
                        provenance: dict, path: Path | None = None,
                        expected_history: list | None = None) -> dict:
    """동시 비준도 직렬화하여 기존 기록과 파일 권한을 보존한다."""
    path = path or contract_path(wg)
    with _contract_lock(path):
        return _append_ratification_locked(wg, sections, ratified_run=ratified_run,
                                           basis=basis, provenance=provenance, path=path,
                                           expected_history=expected_history)


def _append_ratification_locked(wg: str, sections: dict, *, ratified_run: str, basis: str,
                        provenance: dict, path: Path | None = None,
                        expected_history: list | None = None) -> dict:
    """새 비준 기록을 뒤에 덧붙인다. 기존 기록은 바이트 단위가 아니라 값 단위로 그대로 보존됨을 확인한다."""
    if not sections:
        sys.exit("[ABORT] 비준할 절이 비었다")
    if not basis or not basis.strip():
        sys.exit("[ABORT] 비준 근거(basis)가 비었다 — 왜 다시 비준하는지 적어야 한다")
    path = path or contract_path(wg)
    doc = load(wg, path)
    prior = json.loads(json.dumps(doc["ratifications"]))
    if expected_history is not None and prior != expected_history:
        sys.exit("[ABORT] 비준 이력이 측정 비교 중 바뀌었다 — 현재 계약을 다시 확인하고 재측정한다")
    entry = {"seq": len(prior) + 1, "ratified_run": ratified_run, "basis": basis.strip(),
             "provenance": provenance, "sections": sections}
    doc["ratifications"] = prior + [entry]
    text = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    if json.loads(text)["ratifications"][:len(prior)] != prior:
        sys.exit("[ABORT] 비준 추가가 기존 기록을 바꾸었다 — 쓰지 않는다")
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, tmp = tempfile.mkstemp(prefix=".contract-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fchmod(fh.fileno(), mode)
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return entry


def value_diff(old, new, where: str = "") -> list[str]:
    """두 계약 값의 차이를 경로 단위로 나열한다(빈 목록 = 같음). dict 는 키별로 내려가고 그 밖은 통째로 비교한다."""
    if isinstance(old, dict) and isinstance(new, dict):
        out = []
        for k in sorted(set(old) | set(new), key=str):
            sub = f"{where}.{k}" if where else str(k)
            if k not in new:
                out.append(f"{sub}: 제거 (직전 {json.dumps(old[k], ensure_ascii=False)})")
            elif k not in old:
                out.append(f"{sub}: 추가 {json.dumps(new[k], ensure_ascii=False)}")
            else:
                out.extend(value_diff(old[k], new[k], sub))
        return out
    if old == new and type(old) is type(new):
        return []
    return [f"{where or '(값)'}: {json.dumps(old, ensure_ascii=False)} → {json.dumps(new, ensure_ascii=False)}"]


DIFF_SHOW = 40  # 재비준 출력에 보이는 차이 줄 수(출력 길이 한정일 뿐 기록에는 전량 남긴다)


def ratify(wg: str, measured: dict, *, script: str, kind: str, basis: str, ratified_run: str,
           measure: dict | None = None, diffs: dict | None = None, path: Path | None = None) -> dict:
    """다시 잰 절들(`measured` = {절: 값})을 새 비준 기록 하나로 덧붙인다.

    절마다 직전 현재값(그 절을 담은 마지막 기록)을 읽어 차이를 provenance 에 남긴다. 절의 최상위 키 집합이
    직전과 다르면 계약 형식이 바뀌는 것이므로 ABORT 한다(값 갱신만 재비준으로 연다). `diffs` 로 절별
    차이 표현을 넘기면(예: 스코프의 허브 단위 차이) 그것을 기록하고, 없으면 `value_diff` 를 쓴다.
    측정 · 그래프 · 실행 기록에는 쓰지 않는다 — 쓰는 곳은 계약 파일 하나다.
    """
    if not measured:
        sys.exit("[ABORT] 재비준할 절이 비었다")
    path = path or contract_path(wg)
    expected_history = load(wg, path)["ratifications"]
    previous, diff_vs = {}, {}
    for sec, value in measured.items():
        prior, meta = current(wg, sec, path)
        if isinstance(prior, dict) != isinstance(value, dict) or (
                isinstance(prior, dict) and set(prior) != set(value)):
            got = sorted(value) if isinstance(value, dict) else type(value).__name__
            want = sorted(prior) if isinstance(prior, dict) else type(prior).__name__
            sys.exit(f"[ABORT] {sec} 절 형식 변경(최상위 키 {want} → {got}) — 값 갱신이 아니라 계약 의미 "
                     "변경이므로 재비준으로 쓰지 않는다(원문·현행 Spec·실측 근거 대조 후 별도 기술 검토)")
        previous[sec] = meta
        diff_vs[sec] = (diffs or {}).get(sec, value_diff(prior, value))
    provenance = {"kind": kind, "script": script, "previous": previous,
                  "diff_vs_previous": diff_vs}
    if measure:
        provenance["measure"] = measure
    entry = append_ratification(wg, measured, ratified_run=ratified_run, basis=basis,
                                provenance=provenance, path=path, expected_history=expected_history)
    print(f"[ratify] {wg} 재비준 기록 seq={entry['seq']} 절={sorted(measured)} → {_rel(path)}")
    for sec in sorted(measured):
        d = diff_vs[sec]
        print(f"[ratify]   {sec}: 직전 seq={previous[sec]['seq']} 대비 "
              + ("차이 없음" if not d else f"차이 {len(d)}"))
        for line in d[:DIFF_SHOW]:
            print(f"[ratify]     {line}")
        if len(d) > DIFF_SHOW:
            print(f"[ratify]     … 외 {len(d) - DIFF_SHOW} (기록에는 전량)")
    return entry


def add_ratify_args(ap, sections: dict) -> None:
    """`--ratify-<절>` 플래그(절 이름 → 도움말)와 `--basis` 를 argparse 에 단다."""
    for sec, text in sections.items():
        ap.add_argument(f"--ratify-{sec}", action="store_true", help=text)
    ap.add_argument("--basis", help="재비준 근거 — --ratify-* 와 함께만, 그리고 반드시 준다")


def selected_sections(ap, args, sections) -> list[str]:
    """고른 `--ratify-*` 절 목록. 재비준 플래그와 `--basis` 는 함께 주어야 한다(한쪽만이면 argparse 오류)."""
    chosen = [sec for sec in sections if getattr(args, f"ratify_{sec.replace('-', '_')}")]
    if bool(chosen) != bool(args.basis):
        ap.error("--ratify-* 와 --basis 는 함께 준다")
    return chosen
