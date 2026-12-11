#!/usr/bin/env python3
"""기존 feature 교훈의 배포 이력과 새 PC의 로컬 실행 기록을 준비한다.

Spec: docs/capability/feature-planning/steps/process.md; .claude/skills/flywheel-cycle/SKILL.md.
Ontology: 교훈 ID·참조·규칙·강제 검사·역사 상태와 계수를 유지한다.
Cycle: 배포 제외 사례의 경로 부재를 기존 양방향 부재 선언으로 기록한다.
배경: 과거 private 사례가 없는 새 설치에서도 실제 저장소 게이트를 실행해야 한다.
사용: --source-root SOURCE --target-root STAGING [--history-root HISTORY]; --prepare-runtime ROOT.
LLM 호출: 없음. 역사 SHA는 신규 실행·품질 검증·종결의 증거로 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import yaml

sys.dont_write_bytecode = True
BASE = Path("docs/capability/feature-planning/flywheel")
LESSONS = BASE / "lessons"
FILES = ("taxonomy.yaml", "patterns.yaml", "fix_recipes.yaml", "antipatterns.yaml", "rule_registry.yaml", "stats.yaml")
MANIFEST = BASE / "distribution.json"
GATE = Path("scripts/capability/feature-planning/check_feature_flywheel_store.py")
CASE_PREFIX = "docs/capability/feature-planning/cases/"
MEANING = "curated rules plus historical metadata; no new installation execution or quality acceptance"
RUNTIME_CREATION = "run_case.py invokes planning_common.log_dir before step execution; --prepare-runtime is available for standalone store checks"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".distribution-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def inside(root: Path, relative: str) -> Path:
    path = root / relative
    if Path(relative).is_absolute() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("배포 경로가 저장소 밖을 가리킵니다")
    return path


def ensure_runtime_directories(root: Path) -> None:
    # run_case.py도 첫 단계 전 log_dir(case_id)를 통해 이 부모를 만든다.
    inside(root, "logs/capability/feature-planning").mkdir(parents=True, exist_ok=True)


def load_gate(root: Path):
    directory = str(root / GATE.parent)
    if directory not in sys.path:
        sys.path.insert(0, directory)
    spec = importlib.util.spec_from_file_location("_distribution_original_gate", root / GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def history_identity(history: Path | None, relative: str) -> dict:
    """현재 바이트의 SHA·가용 여부·개수만 반환한다. 경로·이름·본문은 반환하지 않는다."""
    if history is None:
        return {"availability": "not_supplied"}
    path = inside(history, relative)
    if not path.exists():
        return {"availability": "absent_at_preparation"}
    if path.is_file():
        return {"availability": "file", "sha256": sha(path.read_bytes())}
    rows = []
    for item in sorted(path.rglob("*")):
        if item.is_symlink():
            raise ValueError("역사 근거 디렉터리의 symlink는 허용하지 않습니다")
        if item.is_file():
            rows.append({"path": item.relative_to(history).as_posix(), "sha256": sha(item.read_bytes())})
    return {"availability": "directory_inventory",
            "inventory_sha256": sha(canonical(rows)), "file_count": len(rows)}


def project_citation(gate, value: str, where: str, replacements: dict) -> str:
    parts = []
    for part in value.split(gate.EVIDENCE_SEP):
        raw, _probe, marked = next(gate._split_citation(part))
        parts.append(gate.EVIDENCE_ABSENT_MARK + " " + part
                     if not marked and (where, raw) in replacements else part)
    return gate.EVIDENCE_SEP.join(parts)


def historical_cycle(row: dict) -> dict:
    """과거 원문을 해시하고 배포에 필요한 ID·상태만 반환한다."""
    if isinstance(row, dict) and "source_record_sha256" in row:
        raise ValueError("이미 배포된 통계는 검증한 기존 배포 이력과 함께 재사용해야 합니다")
    if (not isinstance(row, dict) or not isinstance(row.get("id"), str)
            or not re.fullmatch(r"fp-cycle-[A-Za-z0-9-]+", row["id"])
            or not isinstance(row.get("status"), str)
            or not re.fullmatch(r"[a-z][a-z0-9_]*", row["status"])):
        raise ValueError("역사 cycle ID/status가 유효하지 않습니다")
    return {"id": row["id"], "status": row["status"], "source_record_sha256": sha(canonical(row))}


def project_statistics(docs: dict) -> dict:
    """통계의 필수 숫자와 역사 ID를 복사한다. 검토·사례 본문은 복사하지 않는다."""
    stats = docs["stats.yaml"]
    cumulative = stats.get("cumulative", {})
    if not isinstance(cumulative, dict):
        raise ValueError("역사 통계 계수 형식이 유효하지 않습니다: cumulative")
    totals = {"total_cycles", "cycles_closed", "total_taxonomy_categories", "total_patterns",
              "total_fix_recipes", "total_antipatterns", "total_near_misses", "total_gates"}
    maps = {
        "gate_rows": {"blocking", "advisory_only", "named_in_falsification_source"},
        "recipes_by_status": {"active", "advisory", "enforced", "experimental", "deprecated", "superseded"},
        "patterns_by_root_cause": {row["id"] for row in docs["taxonomy.yaml"]["categories"]},
    }
    counts = {}
    for key in sorted(totals | maps.keys()):
        if key not in cumulative:
            continue
        value = cumulative[key]
        if key in totals:
            valid = type(value) is int and value >= 0
        else:
            valid = (isinstance(value, dict) and set(value) <= maps[key]
                     and all(isinstance(k, str) and type(v) is int and v >= 0
                             for k, v in value.items()))
        if not valid:
            raise ValueError(f"역사 통계 계수 형식이 유효하지 않습니다: {key}")
        counts[key] = copy.deepcopy(value)
    return {"cycles": [historical_cycle(row) for row in stats["cycles"]], "cumulative": counts}


def preserve_prepared_distribution(source_root: Path, target_root: Path,
                                   *, source_records: list[dict] | None = None) -> dict:
    """이전 manifest에 바인딩된 공개 메타데이터를 검증한 뒤 바이트 그대로 복사한다.

    새 PC의 feedback이나 실행 기록은 배포 이력으로 바꾸지 않는다. exporter는
    별도 donor의 helper로 이 함수를 호출하며 원래 저장소에서는 지정 메타데이터만 읽는다.
    """
    source_root, target_root = source_root.resolve(), target_root.resolve()
    if source_root == target_root or source_root.is_relative_to(target_root):
        raise ValueError("기존 배포 이력의 입력과 출력은 분리되어야 합니다")

    def read(relative):
        path = inside(source_root, str(relative))
        if any(parent.is_symlink() for parent in (path, *path.parents)
               if parent.is_relative_to(source_root)) or not path.is_file():
            raise ValueError("기존 배포 이력은 일반 파일이어야 합니다")
        return path.read_bytes()

    manifest_raw = read("internal_release_manifest.json")
    release = json.loads(manifest_raw)
    proof_raw = read(MANIFEST)
    proof = json.loads(proof_raw)
    if release.get("feature_flywheel_projection") != proof:
        raise ValueError("기존 배포 manifest와 feature 배포 이력이 일치하지 않습니다")
    keys = {"schema", "kind", "source_manifest_sha256", "source_inventory_sha256",
            "source_identity_kind", "source_files", "original_gate_sha256", "projected_files",
            "excluded_citations", "historical_cycles", "historical_cycle_records", "initial_local_cycles",
            "meaning", "runtime_directory", "git_clone_runtime_creation"}
    is_sha = lambda value: isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None
    if (not isinstance(proof, dict) or set(proof) != keys or type(proof["schema"]) is not int
            or proof["schema"] != 2 or proof["kind"] != "curated_feature_flywheel_distribution"
            or proof["source_identity_kind"] not in {"release_manifest", "exporter_file_inventory"}
            or not (proof["source_manifest_sha256"] is None or is_sha(proof["source_manifest_sha256"]))
            or (proof["source_identity_kind"] == "release_manifest") != (proof["source_manifest_sha256"] is not None)
            or not is_sha(proof["source_inventory_sha256"]) or not is_sha(proof["original_gate_sha256"])
            or type(proof["initial_local_cycles"]) is not int or proof["initial_local_cycles"] != 0
            or proof["meaning"] != MEANING
            or proof["runtime_directory"] != "logs/capability/feature-planning"
            or proof["git_clone_runtime_creation"] != RUNTIME_CREATION):
        raise ValueError("기존 feature 배포 이력의 공개 형식이 유효하지 않습니다")
    ids = proof["historical_cycles"]
    if (not isinstance(ids, list) or any(not isinstance(value, str)
            or not re.fullmatch(r"fp-cycle-[A-Za-z0-9-]+", value) for value in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("기존 feature 배포 이력의 cycle 신원이 유효하지 않습니다")
    lessons = {str(LESSONS / name) for name in FILES}
    expected = lessons | {str(BASE / "cycles" / value / "historical-provenance.json")
                          for value in proof["historical_cycles"]}
    if (not isinstance(proof["source_files"], dict) or set(proof["source_files"]) != lessons
            or not all(is_sha(value) for value in proof["source_files"].values())
            or not isinstance(proof["projected_files"], dict) or set(proof["projected_files"]) != expected
            or not all(is_sha(value) for value in proof["projected_files"].values())
            or not isinstance(proof["excluded_citations"], list)):
        raise ValueError("기존 feature 배포 이력의 파일 목록이 유효하지 않습니다")
    for citation in proof["excluded_citations"]:
        if (not isinstance(citation, dict)
                or set(citation) != {"reference_kind", "source_path_sha256", "citation_identity_sha256",
                                     "historical_source_metadata"}
                or citation["reference_kind"] not in {"historical_case", "historical_cycle_body"}
                or not is_sha(citation["source_path_sha256"]) or not is_sha(citation["citation_identity_sha256"])):
            raise ValueError("기존 제외 인용 메타데이터의 공개 형식이 유효하지 않습니다")
        metadata = citation["historical_source_metadata"]
        if not isinstance(metadata, dict):
            raise ValueError("기존 제외 인용 메타데이터의 공개 형식이 유효하지 않습니다")
        availability = metadata.get("availability")
        valid = ((availability in {"not_supplied", "absent_at_preparation"} and set(metadata) == {"availability"})
                 or (availability == "file" and set(metadata) == {"availability", "sha256"}
                     and is_sha(metadata["sha256"]))
                 or (availability == "directory_inventory"
                     and set(metadata) == {"availability", "inventory_sha256", "file_count"}
                     and is_sha(metadata["inventory_sha256"])
                     and type(metadata["file_count"]) is int and metadata["file_count"] >= 0))
        if not valid:
            raise ValueError("기존 제외 인용 메타데이터의 공개 형식이 유효하지 않습니다")
    # Only the whitelisted public files reach the existing identity/local-record checker.
    _, commits = verify_distribution(source_root)
    if commits:
        raise ValueError("로컬 feedback 실행 기록이 있는 입력은 기존 배포 이력으로 재수출할 수 없습니다")
    recorded = {}
    for row in [*release.get("files", []), *release.get("generated_files", [])]:
        if not isinstance(row, dict) or not isinstance(row.get("path"), str) or row["path"] in recorded:
            raise ValueError("기존 배포 manifest의 파일 신원이 유효하지 않습니다")
        recorded[row["path"]] = row.get("sha256")
    selected = {row["path"]: row["sha256"] for row in source_records} if source_records is not None else recorded
    raw_files = {relative: read(relative) for relative in expected | {str(MANIFEST), str(GATE)}}
    if any(recorded.get(relative) != sha(raw) for relative, raw in raw_files.items()):
        raise ValueError("기존 배포 manifest의 공개 메타데이터 SHA가 일치하지 않습니다")
    if any(selected.get(relative) != sha(raw_files[relative]) for relative in lessons | {str(GATE)}):
        raise ValueError("현재 선별 입력과 기존 배포 이력의 SHA가 일치하지 않습니다")
    docs = {name: yaml.safe_load(raw_files[str(LESSONS / name)]) for name in FILES}
    stats = docs["stats.yaml"]
    # Reuse the cumulative count contract without hashing already projected cycle rows.
    numeric_docs = copy.deepcopy(docs)
    numeric_docs["stats.yaml"]["cycles"] = []
    if (set(stats) != {"cycles", "cumulative"}
            or project_statistics(numeric_docs)["cumulative"] != stats["cumulative"]):
        raise ValueError("기존 배포 통계의 공개 형식이 유효하지 않습니다")
    for relative, raw in raw_files.items():
        target = inside(target_root, relative)
        if relative in lessons | {str(GATE)} or target.exists():
            if target.is_symlink() or not target.is_file() or target.read_bytes() != raw:
                raise ValueError(f"staging이 검증한 기존 배포 입력과 다릅니다: {relative}")
    if read("internal_release_manifest.json") != manifest_raw or any(
            read(relative) != raw for relative, raw in raw_files.items()):
        raise ValueError("기존 배포 이력이 준비 중 변경되었습니다")
    for relative in sorted(expected | {str(MANIFEST)}):
        atomic(inside(target_root, relative), raw_files[relative])
    ensure_runtime_directories(target_root)
    return proof


def prepare_distribution(source_root: Path, target_root: Path, history_root: Path | None = None,
                         *, source_records: list[dict] | None = None) -> dict:
    source_root, target_root = source_root.resolve(), target_root.resolve()
    if source_root == target_root or source_root.is_relative_to(target_root) or target_root.is_relative_to(source_root):
        raise ValueError("원본과 배포 staging은 분리된 디렉터리여야 합니다")
    if (source_root / MANIFEST).exists():
        return preserve_prepared_distribution(source_root, target_root, source_records=source_records)
    if (target_root / MANIFEST).exists():
        raise ValueError("기존 배포·신규 회전 원장을 덮어쓸 수 없습니다")
    manifest_path = source_root / "internal_release_manifest.json"
    manifest_sha = None
    if source_records is None:
        release = json.loads(manifest_path.read_text())
        source_records = release["files"]
        manifest_sha = sha(manifest_path.read_bytes())
    records = {row["path"]: row for row in source_records}
    originals, docs = {}, {}
    for name in FILES:
        relative = (LESSONS / name).as_posix()
        raw = inside(source_root, relative).read_bytes()
        if records.get(relative, {}).get("sha256") != sha(raw):
            raise ValueError(f"동결 원본 SHA 불일치: {relative}")
        target = inside(target_root, relative)
        if target.read_bytes() != raw:
            raise ValueError(f"staging이 동결 원본과 다릅니다: {relative}")
        originals[relative] = sha(raw)
        docs[name] = yaml.safe_load(raw)
    gate_sha = sha((source_root / GATE).read_bytes())
    if records.get(str(GATE), {}).get("sha256") != gate_sha:
        raise ValueError("원래 gate의 동결 SHA가 일치하지 않습니다")
    if sha((target_root / GATE).read_bytes()) != sha((source_root / GATE).read_bytes()):
        raise ValueError("staging의 원래 저장소 게이트가 다릅니다")
    gate = load_gate(source_root)
    cycles = docs["stats.yaml"]["cycles"]
    ids = [str(row["id"]) for row in cycles]
    if len(ids) != len(set(ids)) or any(not re.fullmatch(r"fp-cycle-[A-Za-z0-9-]+", value) for value in ids):
        raise ValueError("역사 cycle 신원이 유효하지 않습니다")
    cycle_paths = {str(BASE / "cycles" / value) for value in ids}
    citations = []
    replacements = {}
    # projected cycle 디렉터리는 provenance로 생긴다. 원래 개별 본문은 포함하지 않는다.
    for where, raw, probe, marked in gate._evidence_citations(docs):
        if not probe or marked:
            continue
        future = probe == "logs/capability/feature-planning"
        projected_cycle = probe == str(BASE / "cycles") or probe in cycle_paths
        if inside(target_root, probe).exists() or future or projected_cycle:
            continue
        if not (probe.startswith(CASE_PREFIX) or probe.startswith(str(BASE / "cycles") + "/")):
            raise ValueError(f"미승인 경로 결손을 부재 선언으로 숨길 수 없습니다: {probe}")
        replacements[(where, raw)] = gate.EVIDENCE_ABSENT_MARK + " " + raw
        citations.append({"reference_kind": "historical_case" if probe.startswith(CASE_PREFIX) else "historical_cycle_body",
                          "source_path_sha256": sha(probe.encode()),
                          "citation_identity_sha256": sha(canonical({"where": where, "citation": raw})),
                          "historical_source_metadata": history_identity(history_root, probe)})
    projected = copy.deepcopy(docs)
    for item in projected["patterns.yaml"]["patterns"]:
        where = f"patterns.yaml:patterns/{item['id']}.affected_components"
        if "affected_components" in item:
            item["affected_components"] = [project_citation(gate, value, where, replacements)
                                            for value in item["affected_components"]]
    for item in projected["fix_recipes.yaml"]["recipes"]:
        for layer_name, layer in (item.get("layers") or {}).items():
            if not isinstance(layer, dict) or not layer.get("location"):
                continue
            where = f"fix_recipes.yaml:recipes/{item['id']}.layers.{layer_name}.location"
            layer["location"] = project_citation(gate, layer["location"], where, replacements)
    # 두 citation 필드 외의 구조는 원래 값과 정확히 같다.
    check = copy.deepcopy(projected)
    for old, new in zip(docs["patterns.yaml"]["patterns"], check["patterns.yaml"]["patterns"]):
        if "affected_components" in old:
            new["affected_components"] = old["affected_components"]
        else:
            new.pop("affected_components", None)
    for old, new in zip(docs["fix_recipes.yaml"]["recipes"], check["fix_recipes.yaml"]["recipes"]):
        for key, layer in (old.get("layers") or {}).items():
            if isinstance(layer, dict) and "location" in layer:
                new["layers"][key]["location"] = layer["location"]
    if check != docs:
        raise ValueError("원래 교훈의 citation 외 의미가 변경되었습니다")
    projected["stats.yaml"] = project_statistics(docs)
    generated = {}
    for name in FILES:
        relative = (LESSONS / name).as_posix()
        data = (yaml.safe_dump(projected[name], allow_unicode=True, sort_keys=False)
                if name in {"patterns.yaml", "fix_recipes.yaml", "stats.yaml"} else (source_root / relative).read_text()).encode()
        generated[relative] = data
    for row in projected["stats.yaml"]["cycles"]:
        relative = (BASE / "cycles" / row["id"] / "historical-provenance.json").as_posix()
        generated[relative] = canonical({"schema": 2, "kind": "historical_source_metadata", "cycle": row,
            "original_cycle_record_sha256": row["source_record_sha256"],
            "source_stats_sha256": originals[str(LESSONS / "stats.yaml")],
            "local_execution": False, "replay_verified": False, "completion_claim": False})
    proof = {"schema": 2, "kind": "curated_feature_flywheel_distribution",
             "source_manifest_sha256": manifest_sha,
             "source_inventory_sha256": sha(canonical(sorted(source_records, key=lambda row: row["path"]))),
             "source_identity_kind": "release_manifest" if manifest_sha else "exporter_file_inventory",
             "source_files": originals,
             "original_gate_sha256": sha((source_root / GATE).read_bytes()),
             "projected_files": {p: sha(b) for p, b in generated.items()}, "excluded_citations": citations,
             "historical_cycles": ids,
             "historical_cycle_records": {row["id"]: row["source_record_sha256"]
                                          for row in projected["stats.yaml"]["cycles"]},
             "initial_local_cycles": 0,
             "meaning": MEANING,
             "runtime_directory": "logs/capability/feature-planning",
             "git_clone_runtime_creation": RUNTIME_CREATION}
    if any(sha((source_root / path).read_bytes()) != expected for path, expected in originals.items()):
        raise ValueError("원본 교훈이 준비 중 변경되었습니다")
    if sha((source_root / GATE).read_bytes()) != gate_sha:
        raise ValueError("원래 gate가 준비 중 변경되었습니다")
    for relative, data in generated.items():
        path = inside(target_root, relative)
        if relative.endswith("historical-provenance.json") and path.exists():
            raise ValueError("기존 역사 provenance를 덮어쓸 수 없습니다")
        atomic(path, data)
    ensure_runtime_directories(target_root)
    atomic(target_root / MANIFEST, canonical(proof))
    return proof


def verify_distribution(root: Path) -> tuple[dict, list]:
    root = root.resolve()
    proof = json.loads((root / MANIFEST).read_text())
    identities = proof.get("historical_cycle_records")
    ids = proof.get("historical_cycles")
    if (proof.get("schema") != 2 or not isinstance(ids, list)
            or any(not isinstance(value, str) or not re.fullmatch(r"fp-cycle-[A-Za-z0-9-]+", value)
                   for value in ids)
            or len(ids) != len(set(ids)) or not isinstance(identities, dict)
            or set(identities) != set(ids)
            or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
                   for value in identities.values())):
        raise ValueError("역사 cycle 원본 SHA 목록이 유효하지 않습니다")
    if sha((root / GATE).read_bytes()) != proof["original_gate_sha256"]:
        raise ValueError("원래 gate 신원이 변경되었습니다")
    journal = root / BASE / "local-cycle-commits"
    commits = []
    local_rows = []
    previous = proof["projected_files"][str(LESSONS / "stats.yaml")]
    for path in sorted(journal.glob("*.json")):
        commit = json.loads(path.read_text())
        if commit.get("sequence") != len(commits) + 1 or commit.get("previous_stats_sha256") != previous:
            raise ValueError("신규 cycle append-only 원장이 변경되었습니다")
        if sha(inside(root, commit["feedback_path"]).read_bytes()) != commit["feedback_sha256"]:
            raise ValueError("해시를 기록한 실제 feedback이 변경되었습니다")
        record = inside(root, commit["cycle_record_path"])
        if sha(record.read_bytes()) != commit["cycle_record_sha256"]:
            raise ValueError("해시를 기록한 신규 cycle 기록이 변경되었습니다")
        value = json.loads(record.read_text())
        row = value.get("cycle")
        cycle_id = commit.get("cycle_id")
        if (not isinstance(cycle_id, str) or not re.fullmatch(r"fp-cycle-[A-Za-z0-9-]+", cycle_id)
                or cycle_id in proof["historical_cycles"]
                or cycle_id in {item["cycle_id"] for item in commits}
                or path.name != f"{len(commits) + 1:06d}.json"
                or commit["cycle_record_path"] != str(BASE / "cycles" / cycle_id / "local-feedback.json")
                or value.get("kind") != "local_actual_feedback"
                or any(value.get(key) is not False for key in
                       ("local_execution_completed", "quality_accepted", "historical_record"))
                or not isinstance(row, dict)
                or row.get("id") != cycle_id
                or row.get("feedback_path") != commit["feedback_path"]
                or row.get("feedback_sha256") != commit["feedback_sha256"]
                or row.get("status") != "open"
                or row.get("trigger_kind") != "external_review"
                or row.get("trigger_case") != "actual-feedback"
                or not isinstance(row.get("name"), str) or not row["name"].strip()
                or any(row.get(key) != [] for key in
                       ("defects_found", "recipes_introduced", "taxonomy_added"))
                or row.get("closure_condition") !=
                   "original flywheel process, original gates, actual regeneration and independent review"):
            raise ValueError("신규 cycle commit·기록의 의미와 열린 상태가 일치하지 않습니다")
        local_rows.append(row)
        previous = commit["stats_sha256"]
        commits.append(commit)
    for relative, expected in proof["projected_files"].items():
        if relative == str(LESSONS / "stats.yaml"):
            expected = previous
        if sha(inside(root, relative).read_bytes()) != expected:
            raise ValueError(f"배포 교훈/역사/회전 신원 변조: {relative}")
    historical_rows = []
    for cycle_id in ids:
        value = json.loads((root / BASE / "cycles" / cycle_id / "historical-provenance.json").read_text())
        row = value.get("cycle")
        if (set(value) != {"schema", "kind", "cycle", "original_cycle_record_sha256",
                           "source_stats_sha256", "local_execution", "replay_verified", "completion_claim"}
                or value.get("schema") != 2 or value.get("kind") != "historical_source_metadata"
                or not isinstance(row, dict) or set(row) != {"id", "status", "source_record_sha256"}
                or row.get("id") != cycle_id or not isinstance(row.get("status"), str)
                or not re.fullmatch(r"[a-z][a-z0-9_]*", row["status"])
                or row.get("source_record_sha256") != identities[cycle_id]
                or value.get("original_cycle_record_sha256") != identities[cycle_id]
                or value.get("source_stats_sha256") != proof["source_files"][str(LESSONS / "stats.yaml")]
                or any(value.get(key) is not False for key in
                       ("local_execution", "replay_verified", "completion_claim"))):
            raise ValueError("역사 cycle 최소 필드·원본 SHA가 일치하지 않습니다")
        historical_rows.append(row)
    stats = yaml.safe_load((root / LESSONS / "stats.yaml").read_text())
    if (stats.get("cycles") != historical_rows + local_rows
            or stats.get("cumulative", {}).get("total_cycles") != len(historical_rows) + len(local_rows)):
        raise ValueError("cycle 통계·역사 provenance·신규 기록의 의미가 일치하지 않습니다")
    expected_cycles = set(proof["historical_cycles"]) | {commit["cycle_id"] for commit in commits}
    actual_cycles = {p.name for p in (root / BASE / "cycles").iterdir() if p.is_dir()}
    if actual_cycles != expected_cycles:
        raise ValueError("미등재·중단된 cycle 디렉터리가 있습니다")
    return proof, commits


def append_cycle(root: Path, cycle_id: str, feedback: Path, name: str) -> dict:
    """실제 feedback 한 건으로 open cycle만 추가한다. 종결·품질 상태는 부여하지 않는다."""
    import fcntl
    root = root.resolve()
    if not re.fullmatch(r"fp-cycle-[A-Za-z0-9-]+", cycle_id) or not name.strip():
        raise ValueError("신규 cycle ID/name이 유효하지 않습니다")
    feedback = feedback.resolve()
    if not feedback.is_relative_to(root) or not feedback.is_file():
        raise ValueError("저장소 내부의 비어 있지 않은 실제 feedback 파일이 필요합니다")
    feedback_bytes = feedback.read_bytes()
    if not feedback_bytes.decode("utf-8").strip():
        raise ValueError("저장소 내부의 비어 있지 않은 실제 feedback 파일이 필요합니다")
    lock = root / BASE / ".distribution.lock"
    with lock.open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        proof, commits = verify_distribution(root)
        stats_path = root / LESSONS / "stats.yaml"
        stats = yaml.safe_load(stats_path.read_text())
        if any(c["id"] == cycle_id for c in stats["cycles"]):
            raise ValueError("기존 역사·신규 cycle을 덮어쓸 수 없습니다")
        record_path = BASE / "cycles" / cycle_id / "local-feedback.json"
        if (root / record_path).parent.exists():
            raise ValueError("기존 또는 중단된 cycle 디렉터리를 덮어쓸 수 없습니다")
        feedback_sha = sha(feedback_bytes)
        relative = feedback.relative_to(root).as_posix()
        row = {"id": cycle_id, "name": name, "trigger_kind": "external_review", "status": "open",
               "trigger_case": "actual-feedback", "feedback_path": relative, "feedback_sha256": feedback_sha,
               "defects_found": [], "recipes_introduced": [], "taxonomy_added": [],
               "closure_condition": "original flywheel process, original gates, actual regeneration and independent review"}
        record = {"kind": "local_actual_feedback", "cycle": row, "local_execution_completed": False,
                  "quality_accepted": False, "historical_record": False}
        before = sha(stats_path.read_bytes())
        stats["cycles"].append(row)
        stats["cumulative"]["total_cycles"] = len(stats["cycles"])
        after = yaml.safe_dump(stats, allow_unicode=True, sort_keys=False).encode()
        commit = {"sequence": len(commits) + 1, "cycle_id": cycle_id, "previous_stats_sha256": before,
                  "stats_sha256": sha(after), "feedback_path": relative, "feedback_sha256": feedback_sha,
                  "cycle_record_path": str(record_path), "cycle_record_sha256": sha(canonical(record))}
        if feedback.read_bytes() != feedback_bytes:
            raise ValueError("실제 feedback이 준비 중 변경되었습니다")
        # commit을 마지막에 승격한다. 중단 시 SHA/미등재 디렉터리가 fail-closed로 남는다.
        atomic(root / record_path, canonical(record))
        atomic(stats_path, after)
        atomic(root / BASE / "local-cycle-commits" / f"{len(commits) + 1:06d}.json", canonical(commit))
        verify_distribution(root)
        return commit


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--target-root", type=Path)
    parser.add_argument("--history-root", type=Path)
    parser.add_argument("--prepare-runtime", type=Path)
    parser.add_argument("--append-cycle")
    parser.add_argument("--feedback", type=Path)
    parser.add_argument("--name")
    args = parser.parse_args()
    if args.prepare_runtime:
        verify_distribution(args.prepare_runtime)
        ensure_runtime_directories(args.prepare_runtime)
    elif args.append_cycle:
        if not args.target_root or not args.feedback or not args.name:
            parser.error("--append-cycle은 --target-root --feedback --name이 필요합니다")
        append_cycle(args.target_root, args.append_cycle, args.feedback, args.name)
    else:
        if not args.source_root or not args.target_root:
            parser.error("--source-root와 --target-root가 필요합니다")
        prepare_distribution(args.source_root, args.target_root, args.history_root)
    print("feature flywheel 배포 입력 준비 완료 (신규 기능/품질 인수와 별도)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
