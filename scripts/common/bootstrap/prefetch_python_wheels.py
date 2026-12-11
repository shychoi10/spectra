#!/usr/bin/env python3
"""Verify a pip resolution against official sources and cache resumable HTTPS wheels.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: pip dry-run report → official wheel size/SHA256 → resumable wheelhouse.
LLM calls: 0. Downloads require --execute. Existing wheels are always rehashed.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from urllib.parse import quote, unquote, urldefrag, urlsplit

from bounded_download import content_hash, download_verified, validate_transfer_mode
from python_profiles import (CPU_TORCH, PROFILES, canonical_name, cpu_wheel_row,
                             profile_contract_sha256, select_profile, valid_profile)
from resource_budget import DiskBudget, allocated_bytes, existing_parent, read_policy, require_memory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.atomic_io import write_json_atomic  # noqa: E402

WHEEL_CHUNK_BYTES = 4 * 1024 * 1024


def public_json(url: str) -> dict:
    import requests
    for attempt in range(5):
        try:
            response = requests.get(url, timeout=(15, 30))
            response.raise_for_status()
            return response.json()
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(min(attempt + 1, 5))


def official_cpu_wheel() -> dict:
    """Match the one pinned wheel and metadata hash in PyTorch's HTTPS index."""
    import requests
    with requests.get(CPU_TORCH["index_url"], timeout=(15, 30), stream=True) as response:
        response.raise_for_status()
        if response.url != CPU_TORCH["index_url"]:
            raise ValueError("official_cpu_index_redirect_refused")
        chunks, size = [], 0
        for chunk in response.iter_content(64 * 1024):
            size += len(chunk)
            if size > 2 * 1024 * 1024:
                raise ValueError("official_cpu_index_metadata_size_limit")
            chunks.append(chunk)
    matches = []
    class Links(HTMLParser):
        def handle_starttag(self, tag, attrs):
            row = dict(attrs)
            url, fragment = urldefrag(row.get("href", ""))
            if tag == "a" and url == CPU_TORCH["url"]:
                if fragment != "sha256=" + CPU_TORCH["sha256"]:
                    raise ValueError("official_cpu_index_sha256_disagrees")
                if row.get("data-core-metadata", row.get("data-dist-info-metadata")) != "sha256=" + CPU_TORCH["metadata_sha256"]:
                    raise ValueError("official_cpu_index_metadata_sha256_disagrees")
                matches.append(row)
    Links().feed(b"".join(chunks).decode("utf-8"))
    if len(matches) != 1:
        raise ValueError("official_cpu_index_pinned_wheel_missing_or_duplicated")
    return CPU_TORCH


def wheel_rows(report: dict, wheelhouse: Path, profile: str = "gpu") -> list[dict]:
    valid_profile(profile)
    if str(report.get("version")) != "1" or not isinstance(report.get("install"), list):
        raise ValueError("pip_report_schema_unsupported")
    rows = []
    for item in report["install"]:
        info, metadata = item["download_info"], item["metadata"]
        url = urldefrag(info["url"])[0]
        parsed = urlsplit(url)
        filename = unquote(parsed.path.rsplit("/", 1)[-1])
        if not filename.endswith(".whl") or "/" in filename or "\\" in filename or filename in {".", ".."}:
            raise ValueError("wheel_only_resolution_required")
        expected = info.get("archive_info", {}).get("hashes", {}).get("sha256", "")
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("pip_report_sha256_missing")
        name, version = canonical_name(metadata["name"]), metadata["version"]
        cpu_torch = name == "torch" and profile == "cpu"
        if profile == "cpu" and (name.startswith("nvidia-") or name in {"triton", "pytorch-triton"}):
            raise ValueError("cuda_package_in_cpu_resolution")
        if cpu_torch and (version != CPU_TORCH["version"] or filename != CPU_TORCH["filename"] or expected != CPU_TORCH["sha256"]):
            raise ValueError("cpu_resolution_and_pinned_torch_disagree")
        if name == "torch" and profile == "gpu" and "+cpu" in version:
            raise ValueError("cpu_torch_requires_cpu_profile")
        if parsed.scheme == "file":
            local = Path(unquote(parsed.path)).resolve()
            if parsed.netloc or not local.is_relative_to(wheelhouse.resolve()):
                raise ValueError("local_wheel_outside_explicit_wheelhouse")
        elif cpu_torch:
            if url != CPU_TORCH["url"]:
                raise ValueError("official_pinned_cpu_torch_url_required")
        elif parsed.scheme != "https" or parsed.hostname != "files.pythonhosted.org" or parsed.username or parsed.password:
            raise ValueError("official_pypi_https_wheel_required")
        rows.append({"name": metadata["name"], "version": metadata["version"], "filename": filename,
                     "sha256": expected, "url": url, "local": parsed.scheme == "file",
                     "origin": "pytorch-cpu" if cpu_torch else "pypi"})
    if len({row["filename"] for row in rows}) != len(rows):
        raise ValueError("duplicate_resolution_filename")
    return rows


def verified_wheel_size(row: dict, wheelhouse: Path) -> int:
    if row["local"]:
        target = wheelhouse / row["filename"]
        if target.is_symlink():
            raise ValueError("wheelhouse_symlink_refused")
        if not target.is_file() or content_hash(target, row["sha256"]) != row["sha256"]:
            raise ValueError("local_wheel_sha256_mismatch")
        size = target.stat().st_size
        if row.get("origin") == "pytorch-cpu" and size != CPU_TORCH["bytes"]:
            raise ValueError("local_cpu_wheel_size_mismatch")
        return size
    if row.get("origin") == "pytorch-cpu":
        official = official_cpu_wheel()
        if any(row[key] != official[key] for key in ("name", "version", "filename", "url", "sha256")):
            raise ValueError("pip_report_and_official_cpu_pin_disagree")
        return official["bytes"]
    api = "https://pypi.org/pypi/" + quote(row["name"], safe="") + "/" + quote(row["version"], safe="") + "/json"
    official = [item for item in public_json(api)["urls"] if item["filename"] == row["filename"]]
    if len(official) != 1 or official[0]["digests"]["sha256"] != row["sha256"] or official[0]["url"] != row["url"]:
        raise ValueError("pip_report_and_official_pypi_disagree")
    size = official[0]["size"]
    if type(size) is not int or size <= 0:
        raise ValueError("official_wheel_size_invalid")
    return size


def prepare_wheel(row: dict, wheelhouse: Path, connections: int, *, resource_check=None,
                  transfer_mode: str | None = None) -> dict:
    transfer_mode = validate_transfer_mode(transfer_mode if transfer_mode is not None else
                                           os.environ.get("SPECTRA_WHEEL_DOWNLOAD_MODE", "auto"))
    from filelock import FileLock
    target = wheelhouse / row["filename"]
    actual_mode = None
    if target.is_symlink():
        raise ValueError("wheelhouse_symlink_refused")
    with FileLock(str(target) + ".lock", timeout=60):
        if resource_check is not None:
            resource_check()
        if row["local"]:
            if not target.is_file() or content_hash(target, row["sha256"]) != row["sha256"]:
                raise ValueError("local_wheel_sha256_mismatch")
            size, reused = target.stat().st_size, True
            if row.get("origin") == "pytorch-cpu" and size != CPU_TORCH["bytes"]:
                raise ValueError("local_cpu_wheel_size_mismatch")
        else:
            size = row.get("verified_bytes")
            if size is None:
                size = verified_wheel_size(row, wheelhouse)
            reused = target.exists()
            if reused:
                if target.stat().st_size != size or content_hash(target, row["sha256"]) != row["sha256"]:
                    raise ValueError("existing_wheel_size_or_sha256_mismatch")
            else:
                partial = target.with_name(target.name + ".ranges.incomplete")
                transfer = download_verified(row["url"], partial, size, row["sha256"],
                                             transfer_mode=transfer_mode, connections=connections,
                                             chunk_bytes=WHEEL_CHUNK_BYTES)
                actual_mode = transfer["transfer_mode"]
                partial.replace(target)
                partial.with_name(partial.name + ".ranges.json").unlink(missing_ok=True)
        if resource_check is not None:
            resource_check()
    result = {key: row[key] for key in ("name", "version", "filename", "sha256")}
    result.update(bytes=size, reused_verified_wheel=reused,
                  requested_transfer_mode=transfer_mode, transfer_mode=actual_mode)
    print(json.dumps({"state": "wheel_verified", **result}), flush=True)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--report", type=Path, help="pip install --dry-run --report JSON")
    source.add_argument("--cpu-torch-only", action="store_true", help="cache the pinned CPU wheel before dependency resolution")
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--wheelhouse", required=True, type=Path)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--connections", type=int, default=4)
    parser.add_argument("--transfer-mode", choices=("auto", "range", "full"),
                        help="auto uses a full GET when Range is ignored; full never sends Range")
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    if args.cpu_torch_only and args.profile != "cpu":
        parser.error("--cpu-torch-only requires --profile cpu")
    if not 1 <= args.jobs <= 4 or not 1 <= args.connections <= 8 or args.jobs * args.connections > 16:
        parser.error("use at most 16 total HTTP connections")
    try:
        transfer_mode = validate_transfer_mode(args.transfer_mode if args.transfer_mode is not None else
                                               os.environ.get("SPECTRA_WHEEL_DOWNLOAD_MODE", "auto"))
        profile = select_profile(args.profile)
        report_bytes = args.report.read_bytes() if args.report is not None else None
        rows = [cpu_wheel_row()] if args.cpu_torch_only else wheel_rows(json.loads(report_bytes), args.wheelhouse, profile)
        if not args.execute:
            print(json.dumps({"state": "dry_run", "profile": profile, "wheels": len(rows),
                              "requested_transfer_mode": transfer_mode,
                              "packages": [{k: row[k] for k in ("name", "version", "filename", "sha256")} for row in rows]}, indent=2))
            return 0
        if args.wheelhouse.is_symlink():
            raise ValueError("package_wheelhouse_symlink_refused")
        policy = read_policy()
        disk = DiskBudget(minimum_free_bytes=policy["minimum_free_bytes"],
                          maximum_new_bytes=policy["maximum_new_bytes"], baselines=policy["disk_baselines"])
        guard_lock = threading.Lock()
        def check_resources():
            requests = [{"path": args.wheelhouse, "required_bytes": 0}]
            for row in rows:
                if "verified_bytes" not in row:
                    continue
                target = args.wheelhouse / row["filename"]
                allocated = allocated_bytes(target.with_name(target.name + ".ranges.incomplete"))
                unit = os.statvfs(existing_parent(target)).f_frsize
                total = ((row["verified_bytes"] + unit - 1) // unit) * unit
                remaining = 0 if target.exists() else None if allocated is None else max(0, total - allocated)
                requests.append({"path": target, "required_bytes": remaining})
            if args.receipt is not None:
                requests.append({"path": args.receipt, "required_bytes": 0})
            with guard_lock:
                disk.check(requests)
            require_memory(max(2 * 1024 * 1024, 2 * args.jobs * args.connections * WHEEL_CHUNK_BYTES),
                           minimum_available_bytes=policy["minimum_available_bytes"])
        check_resources()
        args.wheelhouse.mkdir(parents=True, exist_ok=True)
        for row in rows:
            check_resources()
            row["verified_bytes"] = verified_wheel_size(row, args.wheelhouse)
        check_resources()
        previous_baselines = os.environ.get("SPECTRA_DISK_BUDGET_BASELINE")
        os.environ["SPECTRA_DISK_BUDGET_BASELINE"] = json.dumps(disk.to_dict()["baselines"], sort_keys=True)
        try:
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                futures = [pool.submit(prepare_wheel, row, args.wheelhouse, args.connections,
                                       resource_check=check_resources, transfer_mode=transfer_mode) for row in rows]
                verified = [future.result() for future in as_completed(futures)]
        finally:
            if previous_baselines is None:
                os.environ.pop("SPECTRA_DISK_BUDGET_BASELINE", None)
            else:
                os.environ["SPECTRA_DISK_BUDGET_BASELINE"] = previous_baselines
        check_resources()
        if args.report is not None and args.report.read_bytes() != report_bytes:
            raise ValueError("pip_report_changed_during_prefetch")
        report = {"state": "python_wheelhouse_verified", "measured_at": datetime.now(timezone.utc).isoformat(),
                  "pip_report_sha256": hashlib.sha256(report_bytes).hexdigest() if report_bytes is not None else None,
                  "profile": profile, "profile_contract_sha256": profile_contract_sha256(profile),
                  "requested_transfer_mode": transfer_mode,
                  "resource_budget": disk.to_dict(),
                  "wheels": sorted(verified, key=lambda row: row["name"].lower()),
                  "total_bytes": sum(row["bytes"] for row in verified), "tls_verification_disabled": False}
        if args.receipt:
            args.receipt.parent.mkdir(parents=True, exist_ok=True)
            write_json_atomic(args.receipt, report)
        print(json.dumps({"state": report["state"], "wheels": len(verified), "total_bytes": report["total_bytes"]}))
        return 0
    except Exception as error:
        # Requests errors can contain URLs; expose only a stable error category.
        failure = {"state": "failed", "error_type": type(error).__name__,
                   "reason": str(error) if isinstance(error, ValueError) else "wheel_prefetch_failed"}
        if hasattr(error, "report"):
            failure["resource_budget"] = error.report
        print(json.dumps(failure))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
