#!/usr/bin/env python3
"""Bounded receipts for the original Phase-10/11 update entry points.

The runner uses official pinned inputs and original CLI commands. Collection,
task state and post-CQ evidence are separate receipts; unit fixtures never count
as live pipeline evidence. The caller checks its private work/daemon identity.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


P10 = "scripts/tsg/RAN/formal/RAN1/phase-10"
P11 = "scripts/tsg/RAN/formal/RAN1/phase-11"
LOG = "logs/tsg/RAN/formal/RAN1"
CONFIG = LOG + "/smoke-updates/pipeline_config.json"
SOURCE_MANIFEST = LOG + "/smoke-updates/meeting-source.json"
P10_CQS = frozenset([f"CQ-K{i}" for i in range(1, 7)] +
                    ["CQ-K2a", "CQ-K3a", "CQ-K3b"] +
                    [f"CQ-V{i}" for i in range(1, 5)])
TS_CQS = frozenset(["CQ-TS-C1", "CQ-TS-C2", "CQ-TS-E1"] +
                   [f"CQ-TS-K{i}" for i in range(1, 6)] +
                   [f"CQ-TS-V{i}" for i in range(1, 4)])


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _relative(value):
    require(isinstance(value, str) and value and "\\" not in value,
            "update path must be a repository-relative POSIX path")
    path = PurePosixPath(value)
    require(not path.is_absolute() and not {".", ".."}.intersection(value.split("/")),
            "update path must stay within its work tree")
    require(str(path) == value, "update path must use a canonical spelling")
    return path


def _bounded_path(root, value):
    root = Path(root).resolve()
    candidate = root.joinpath(*_relative(value).parts)
    require(candidate.resolve().is_relative_to(root), "update path escapes its work tree")
    current = candidate
    while current != root:
        require(not current.is_symlink(), "update path contains a symlink")
        current = current.parent
    return candidate


def _pinned(row):
    require(isinstance(row, dict), "pinned update input must be an object")
    require(type(row.get("bytes")) is int and 0 < row["bytes"] <= 8 * 1024 * 1024,
            "update input must pin a positive size of at most 8 MiB")
    require(isinstance(row.get("sha256"), str) and
            re.fullmatch(r"[0-9a-f]{64}", row["sha256"]),
            "update input must pin its SHA256")
    parsed = urlsplit(row.get("url", ""))
    require(parsed.scheme == "https" and parsed.netloc == "www.3gpp.org" and
            not parsed.query and not parsed.fragment and
            not {".", ".."}.intersection(unquote(parsed.path).split("/")),
            "update input requires an exact official HTTPS URL")
    return parsed


def validate_profile(profile):
    """Validate only fixed small input identities, without I/O or connections."""
    require(isinstance(profile, dict), "update profile must be an object")
    samples = profile.get("formal_samples", {})
    require(samples.get("wg") == "RAN1", "update smoke supports RAN1")
    meeting = samples.get("meeting", "")
    require(re.fullmatch(r"TSGR1_\d+(?:[-_]?e)?(?:[-_]?bis|b)?", meeting, re.I),
            "update smoke requires one explicit meeting FTP folder")
    number = re.match(r"TSGR1_(\d+)(.*)", meeting, re.I)
    suffix = number.group(2).lower().replace("-", "").replace("_", "")
    if suffix.startswith("e"):
        suffix = suffix[1:]
    require(samples.get("meeting_id") == "RAN1#" + number.group(1) + suffix,
            "meeting canonical ID and FTP folder disagree")
    rows = [r for r in samples.get("inputs", [])
            if r.get("kind") in {"meeting_list", "report", "tdoc"}]
    kinds = [r["kind"] for r in rows]
    require(kinds.count("meeting_list") == 1 and kinds.count("report") == 1 and
            1 <= kinds.count("tdoc") <= 2 and len(rows) <= 4,
            "update smoke requires one list, one report and one or two TDocs")
    prefix = "data/corpus/tsg/RAN/formal/meetings/RAN1/source/" + meeting + "/"
    remote_prefix = "/ftp/tsg_ran/WG1_RL1/" + meeting + "/"
    paths = set()
    for row in rows:
        parsed = _pinned(row)
        source = str(_relative(row.get("source_path", "")))
        require(source.startswith(prefix), "update source belongs to another meeting")
        relative = source[len(prefix):]
        require(unquote(parsed.path) == remote_prefix + relative,
                "update URL and local source identity disagree")
        require(relative not in paths, "duplicate update source path")
        paths.add(relative)
        require(relative.startswith("Docs/") if row["kind"] == "tdoc" else
                relative.startswith(("Docs/", "Report/", "Reports/")),
                "update source must be within Docs or a report directory")
    require(sum(row["bytes"] for row in rows) <= 16 * 1024 * 1024,
            "selected meeting update inputs exceed 16 MiB")
    ts = profile.get("inputs", [])
    require(len(ts) == 1, "update smoke requires one pinned TS archive")
    parsed = _pinned(ts[0])
    require(ts[0].get("wg") == "RAN1" and ts[0].get("spec") == "38.211" and
            parsed.path == "/ftp/Specs/archive/38_series/38.211/38211-j50.zip",
            "update smoke TS scope is TS38.211 version j50")
    return {"meeting": meeting, "meeting_id": samples["meeting_id"],
            "meeting_inputs": rows, "ts": ts[0]}


def plan(profile):
    validate_profile(profile)
    return [{"id": name, "before_formal": name in {"updates.prepare", "updates.p10.collect"},
             "argv": ["scripts/common/bootstrap/run_smoke.py", "--_step", name]}
            for name in ("updates.prepare", "updates.p10.collect", "updates.p10.complete",
                         "updates.p10.evidence", "updates.p11.ts.complete", "updates.p11.ts.evidence")]


def _write(root, relative, value):
    path = _bounded_path(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)


def _prepare(root, selected):
    meeting = selected["meeting"]
    prefix = "data/corpus/tsg/RAN/formal/meetings/RAN1/source/" + meeting + "/"
    files = [{"path": row["source_path"][len(prefix):], "url": row["url"],
              "bytes": row["bytes"], "sha256": row["sha256"]}
             for row in selected["meeting_inputs"]]
    source = {"schema": 1, "wg": "RAN1", "meeting": meeting,
              "scope": "selected_files", "files": files}
    _write(root, SOURCE_MANIFEST, source)
    path = _bounded_path(root, P10 + "/config/pipeline_config.json")
    config = json.loads(path.read_text(encoding="utf-8"))
    require(config.get("scope", {}).get("wg") == "RAN1", "base update config is not RAN1")
    number = int(re.match(r"TSGR1_(\d+)", meeting).group(1))
    config["scope"]["meeting_range"] = {"start": number, "end": number}
    config["collection"] = {"source_manifest": SOURCE_MANIFEST}
    config.setdefault("neo4j", {})["uri"] = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    ts = selected["ts"]
    p11 = config.setdefault("phase11", {})
    p11.setdefault("ts", {}).update({"scope_specs": ["38.211"],
        "pinned_archives": {"38.211": {"filename": "38211-j50.zip", "bytes": ts["bytes"], "sha256": ts["sha256"]}}})
    p11["state_file"] = LOG + "/phase-11/smoke_state.json"
    _write(root, CONFIG, config)
    return {"meeting": meeting, "meeting_sources": len(files), "ts_archives": 1,
            "selected_bytes": sum(row["bytes"] for row in files),
            "config": CONFIG, "source_manifest": SOURCE_MANIFEST,
            "coverage": "configuration_prepared"}


def _run_cli(root, argv):
    """Execute the original CLI; injected fixtures are absent from this path."""
    require(_bounded_path(root, CONFIG).is_file(), "update config was not prepared")
    command = [sys.executable, "-B", *argv]
    result = subprocess.run(command, cwd=root, check=False)
    require(result.returncode == 0, "original update CLI failed with exit " + str(result.returncode))
    return {"argv": argv, "returncode": result.returncode, "original_cli": True,
            "coverage": "cli_execution"}


def _hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_receipts(root, selected):
    receipts = []
    for row in selected["meeting_inputs"]:
        path = _bounded_path(root, row["source_path"])
        require(path.is_file() and path.stat().st_size == row["bytes"] and _hash(path) == row["sha256"],
                "actual selected meeting source failed size/SHA256 verification: " + row["source_path"])
        receipts.append({"path": row["source_path"], "bytes": row["bytes"], "sha256": row["sha256"]})
    return receipts


def _cq_receipt(report, expected):
    rows = report.get("cq_results", [])
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows) and
            {row.get("cq_id") for row in rows} == expected and
            len(rows) == len(expected), "update CQ report is incomplete or has duplicate IDs")
    require(all(row.get("passed") is True for row in rows), "actual post-update CQ failed")
    # P10 omits status; P11 uses an empty string for measured results and SKIP otherwise.
    require(all(row.get("status", "") in {"", "PASS", "SKIP"} for row in rows),
            "update CQ report contains an invalid check status")
    measured = [row["cq_id"] for row in rows if row.get("status") != "SKIP"]
    skipped = [row["cq_id"] for row in rows if row.get("status") == "SKIP"]
    require(bool(measured), "post-update CQ report contains no measured check")
    population_ids = ({"CQ-K1", "CQ-K2", "CQ-K3", "CQ-V1"} if expected == P10_CQS
                      else {"CQ-TS-C1", "CQ-TS-K1", "CQ-TS-V1"})
    populations = {}
    for row in rows:
        if row["cq_id"] in population_ids:
            value = row.get("value")
            require(row["cq_id"] in measured and type(value) is int and value > 0,
                    "post-update CQ lacks a measured nonempty population: " + row["cq_id"])
            populations[row["cq_id"]] = value
    return {"measured": measured, "skipped": skipped, "populations": populations, "results": rows}


def _task_metrics(report, phase):
    """Require actual parsing/loading populations, including valid idempotent reuse."""
    expected = ({"task_1", "task_2", "task_3", "task_4"} if phase == "p10"
                else {"TS-0", "TS-1", "TS-2", "TS-3"})
    metrics = report.get("metrics", {})
    require(isinstance(metrics, dict) and set(metrics) == expected and
            all(isinstance(value, dict) and value for value in metrics.values()),
            "actual update report lacks nonempty task metrics")

    def count(task, key):
        value = metrics[task].get(key)
        require(type(value) is int and value >= 0,
                "actual update task lacks a valid count: " + task + "." + key)
        return value

    if phase == "p10":
        require(count("task_2", "total_nodes") > 0 and count("task_2", "total_relationships") > 0,
                "actual P10 metadata graph population is empty")
        require(sum(count("task_3", key) for key in
                    ("agreements", "conclusions", "working_assumptions")) > 0,
                "actual P10 meeting report population is empty")
        require(count("task_4", "input_chunks") > 0 and
                count("task_4", "upserted_points") + count("task_4", "skipped_points") > 0 and
                count("task_4", "collection_total") > 0 and count("task_4", "embed_failed") == 0,
                "actual P10 vector input or stored population is empty or failed")
    else:
        for task in ("TS-1", "TS-2"):
            value = metrics[task]
            require(value.get("status") == "SUCCESS" and value.get("processed_specs") == ["38.211"] and
                    value.get("failed_specs") == [] and value.get("skipped_specs") == [],
                    "actual P11 task did not process its selected TS: " + task)
        require(count("TS-1", "kg_sections_created") > 0 and
                count("TS-2", "vdb_points_created") > 0 and count("TS-2", "embedding_failures") == 0,
                "actual P11 TS graph or vector population is empty or failed")
        require(metrics["TS-3"].get("status") == "SUCCESS",
                "actual P11 TS entity synchronization did not succeed")
    return metrics


def _latest_report(root, phase, target, *, pipeline=None):
    base = _bounded_path(root, LOG + "/" + phase)
    reports = []
    if base.is_dir():
        for path in base.glob("*/validation_report.json"):
            _bounded_path(root, str(path.relative_to(root)))
            value = json.loads(path.read_text(encoding="utf-8"))
            if (value.get("meeting_id") == target if pipeline is None else
                    value.get("target") == target and value.get("pipeline") == pipeline):
                reports.append((path.stat().st_mtime_ns, path, value))
    require(bool(reports), "actual update post-CQ report was not found")
    _, path, report = max(reports, key=lambda row: row[0])
    return path, report


def _evidence(root, selected, phase):
    if phase == "p10":
        state_path = _bounded_path(root, str(PurePosixPath(CONFIG).parent / "incremental_state.json"))
        state = json.loads(state_path.read_text(encoding="utf-8"))
        entry = state.get("meeting_details", {}).get(selected["meeting_id"], {})
        require(entry.get("status") == "completed" and entry.get("tasks_completed") == [1, 2, 3, 4] and
                selected["meeting_id"] in state.get("processed_meetings", []),
                "actual P10 state is missing a completed task or meeting")
        path, report = _latest_report(root, "phase-10", selected["meeting_id"])
        _task_metrics(report, phase)
        return {"coverage": "original_cli_tasks_state_and_post_cq", "state": entry,
                "sources": _source_receipts(root, selected), "body_inputs": sum(
                    row["kind"] == "tdoc" for row in selected["meeting_inputs"]),
                "meeting_download_scope": "selected_files", "whole_meeting_downloaded": False,
                "report": str(path.relative_to(root)), "cq": _cq_receipt(report, P10_CQS)}
    state_path = _bounded_path(root, LOG + "/phase-11/smoke_state.json")
    state = json.loads(state_path.read_text(encoding="utf-8"))
    entry = state.get("ts_pipeline", {}).get("38.211", {})
    require(entry.get("status") == "completed" and entry.get("tasks_completed") == [0, 1, 2, 3],
            "actual P11 TS state is missing a completed task or spec")
    path, report = _latest_report(root, "phase-11", "38.211", pipeline="TS")
    _task_metrics(report, phase)
    collected = report["metrics"]["TS-0"].get("collected", [])
    require(len(collected) == 1 and collected[0].get("spec") == "38.211" and
            collected[0].get("version") == "j50", "actual P11 collection target/version differs from its pin")
    source = collected[0].get("source", {})
    require(source.get("filename") == "38211-j50.zip" and
            source.get("bytes") == selected["ts"]["bytes"] and
            source.get("sha256") == selected["ts"]["sha256"] and
            source.get("transport") == "verified_https",
            "actual P11 collection lacks its pinned HTTPS byte/SHA receipt")
    return {"coverage": "original_cli_tasks_state_and_post_cq", "state": entry,
            "specs": ["38.211"], "archive": "38211-j50.zip",
            "actual_collection": source,
            "report": str(path.relative_to(root)), "cq": _cq_receipt(report, TS_CQS)}


def run_step(name, root, profile):
    selected = validate_profile(profile)
    root = Path(root).resolve()
    if name.startswith("updates.") and name != "updates.prepare":
        name = name[len("updates."):]
    if name == "updates.prepare":
        return _prepare(root, selected)
    if name == "p10.collect":
        result = _run_cli(root, [P10 + "/pipelines/meeting_pipeline.py", selected["meeting_id"],
                                 "--task", "1", "--config", str(_bounded_path(root, CONFIG).parent)])
        result["verified_sources"] = _source_receipts(root, selected)
        state = json.loads((_bounded_path(root, CONFIG).parent / "incremental_state.json").read_text())
        task = state.get("meeting_details", {}).get(selected["meeting_id"], {}).get("task_results", {}).get("task_1", {})
        collection = task.get("collection", {})
        expected = {row["source_path"].split("/" + selected["meeting"] + "/", 1)[1]
                    for row in selected["meeting_inputs"]}
        rows = collection.get("files", [])
        require(collection.get("scope") == "selected_files" and
                len(rows) == len(expected) and {row.get("path") for row in rows} == expected and
                all(row.get("status") in {"downloaded", "verified_existing"} for row in rows),
                "original P10 collection did not produce its exact selected-source receipt")
        result["actual_collection"] = collection
        result["downloaded_files"] = sum(row["status"] == "downloaded" for row in rows)
        result["verified_existing_files"] = sum(row["status"] == "verified_existing" for row in rows)
        return result
    if name == "p10.complete":
        return _run_cli(root, [P10 + "/pipelines/meeting_pipeline.py", selected["meeting_id"],
                               "--config", str(_bounded_path(root, CONFIG).parent)])
    if name == "p11.ts.complete":
        return _run_cli(root, [P11 + "/pipelines/ts_pipeline.py", "38.211", "--config", CONFIG])
    if name == "p10.evidence":
        return _evidence(root, selected, "p10")
    if name == "p11.ts.evidence":
        return _evidence(root, selected, "p11")
    raise ValueError("unknown bounded update smoke step: " + str(name))
