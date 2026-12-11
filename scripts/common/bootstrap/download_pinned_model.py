#!/usr/bin/env python3
"""Download the pinned local encoder into a Hugging Face cache, with byte hashes.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: pinned metadata → resumable public download → verified cache snapshot.
LLM calls: 0. Network access requires --execute; no host model cache is copied.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from local_model import BGE_M3_FILES, BGE_M3_REPO, BGE_M3_REVISION, validate_snapshot_layout  # noqa: E402
from atomic_io import write_json_atomic  # noqa: E402
from bounded_download import content_hash, content_fingerprint, download_verified  # noqa: E402
from process_stream import stream_command  # noqa: E402


def hash_file(path: Path, expected: str) -> str:
    """Use the shared transfer hash contract with the model-specific error category."""
    return content_hash(path, expected, changed_error="model_content_changed_during_hash")


def check_metadata(meta, expected: str, revision: str) -> dict:
    if meta.commit_hash != revision:
        raise ValueError("upstream_revision_mismatch")
    if str(meta.etag).strip('"') != expected:
        raise ValueError("upstream_content_hash_mismatch")
    if not isinstance(meta.size, int) or meta.size <= 0:
        raise ValueError("upstream_size_missing_or_invalid")
    return {"revision": meta.commit_hash, "etag": expected, "bytes": meta.size}


def safe_path(root: Path, *parts: str) -> Path:
    candidate = root.joinpath(*parts)
    if not candidate.resolve().is_relative_to(root.resolve()):
        raise ValueError("cache_path_escape")
    return candidate


def check_contract(files: dict[str, str]) -> None:
    for name, digest in files.items():
        rel = PurePosixPath(name)
        if rel.is_absolute() or ".." in rel.parts or "\\" in name:
            raise ValueError("invalid_allowlisted_path")
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", digest):
            raise ValueError("invalid_allowlisted_hash")


def sanitize_line(line: str) -> str:
    # Signed CDN query parameters may appear in downloader errors.
    return re.sub(r"https?://[^\s\x1b]+", "<download-url>", line)


def aria_download(url: str, partial: Path, expected: str, connections: int) -> None:
    argv = ["aria2c", "--continue=true", "--auto-file-renaming=false",
            "--allow-overwrite=false", "--file-allocation=none", "--check-certificate=true",
            "--max-connection-per-server=" + str(connections), "--split=" + str(connections),
            "--min-split-size=4M", "--max-tries=30", "--retry-wait=3", "--timeout=30",
            "--connect-timeout=15", "--summary-interval=30", "--console-log-level=warn",
            "--download-result=hide", "--dir=" + str(partial.parent), "--out=" + partial.name]
    certificate = os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE")
    if certificate:
        argv.append("--ca-certificate=" + certificate)
    if len(expected) == 64:
        argv.append("--checksum=sha-256=" + expected)
    argv.append(url)
    def record(line):
        print(sanitize_line(line), end="", flush=True)
    if stream_command(argv, record):
        raise ValueError("aria2_download_failed_partial_preserved")


def link_snapshot(blob: Path, target: Path, cache: Path, expected: str) -> None:
    safe_path(cache, str(target.relative_to(cache)))
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        if not target.is_file() or hash_file(target, expected) != expected:
            raise ValueError("existing_snapshot_content_mismatch")
        return
    target.symlink_to(os.path.relpath(blob, target.parent))


def verified_snapshot(cache: Path, *, transport: str, connections: int | None,
                      metadata: dict | None = None, allow_missing: bool = False) -> dict | None:
    repository = "models--" + BGE_M3_REPO.replace("/", "--")
    snapshot = safe_path(cache, repository, "snapshots", BGE_M3_REVISION)
    validate_snapshot_layout(snapshot)
    paths = {name: safe_path(cache, repository, "snapshots", BGE_M3_REVISION, name) for name in BGE_M3_FILES}
    if allow_missing and any(not path.is_file() for path in paths.values()):
        return None
    rows = []
    for name, expected in BGE_M3_FILES.items():
        path = paths[name]
        fingerprint = content_fingerprint(path, expected, changed_error="model_content_changed_during_hash")
        actual, size = fingerprint["hash"], fingerprint["bytes"]
        if actual != expected or (metadata is not None and size != metadata[name]["bytes"]):
            raise ValueError("final_snapshot_size_or_hash_mismatch")
        rows.append({"path": name, "bytes": size, "hash": actual, "expected_hash": expected, "match": True,
                     "contract_hash_algorithm": "sha256" if len(expected) == 64 else "git-blob-sha1",
                     "sha256": fingerprint["sha256"]})
    return {"state": "pinned_model_verified", "measured_at": datetime.now(timezone.utc).isoformat(),
            "repo": BGE_M3_REPO, "revision": BGE_M3_REVISION, "transport": transport,
            "connections": connections, "snapshot_relative_to_cache": str(snapshot.relative_to(cache)), "files": rows,
            "total_bytes": sum(row["bytes"] for row in rows), "tls_verification_disabled": False,
            "network_required": transport != "verified-cache",
            "mutable_refs_updated": False, "mutable_refs_policy": "pinned commit snapshot; existing branch refs are preserved"}


def download_model(cache_dir: str | Path | None = None, *, transport: str = "auto",
                   connections: int = 8) -> dict:
    """Use the standard pinned cache contract; return only public hash evidence."""
    if transport not in {"auto", "aria2", "http-range", "huggingface"} or not 1 <= connections <= 16:
        raise ValueError("invalid_transport_or_connections")
    check_contract(BGE_M3_FILES)
    if cache_dir is None:
        from huggingface_hub.constants import HF_HUB_CACHE
        cache_dir = HF_HUB_CACHE
    cache = Path(cache_dir).expanduser().resolve()
    cache.mkdir(parents=True, exist_ok=True)
    cached = verified_snapshot(cache, transport="verified-cache", connections=None, allow_missing=True)
    if cached is not None:
        return cached
    from filelock import FileLock
    from huggingface_hub import get_hf_file_metadata, hf_hub_url, snapshot_download
    effective = ("aria2" if shutil.which("aria2c") else "http-range") if transport == "auto" else transport
    if effective == "aria2" and not shutil.which("aria2c"):
        raise ValueError("aria2_requested_but_not_installed")
    metadata = {}
    # Check every allowlisted file before any payload writer starts. Locations
    # contain signed CDN URLs and deliberately stay out of reports and logs.
    for name, expected in BGE_M3_FILES.items():
        url = hf_hub_url(BGE_M3_REPO, filename=name, revision=BGE_M3_REVISION)
        metadata[name] = check_metadata(get_hf_file_metadata(url, timeout=30), expected, BGE_M3_REVISION)
    repository = "models--" + BGE_M3_REPO.replace("/", "--")
    snapshot = safe_path(cache, repository, "snapshots", BGE_M3_REVISION)
    transfers = set()
    if effective == "huggingface":
        snapshot = Path(snapshot_download(BGE_M3_REPO, revision=BGE_M3_REVISION,
                                         allow_patterns=list(BGE_M3_FILES), cache_dir=str(cache)))
    else:
        for name, expected in BGE_M3_FILES.items():
            blob = safe_path(cache, repository, "blobs", expected)
            blob.parent.mkdir(parents=True, exist_ok=True)
            lock = safe_path(cache, ".locks", repository, expected + ".lock")
            lock.parent.mkdir(parents=True, exist_ok=True)
            # This is the same per-blob lock name used by huggingface_hub. A
            # second downloader waits, rather than writing the same partial.
            with FileLock(str(lock), timeout=60):
                failed_aria_partial = None
                if blob.exists():
                    if not blob.is_file() or hash_file(blob, expected) != expected:
                        raise ValueError("existing_cache_blob_hash_mismatch")
                else:
                    url = hf_hub_url(BGE_M3_REPO, filename=name, revision=BGE_M3_REVISION)
                    if effective == "aria2":
                        partial = safe_path(cache, repository, "blobs", expected + ".incomplete")
                        try:
                            aria_download(url, partial, expected, connections)
                        except ValueError as error:
                            if transport != "auto" or str(error) != "aria2_download_failed_partial_preserved":
                                raise
                            # Preserve aria2's files until the verified HTTP
                            # replacement has been published and linked.
                            failed_aria_partial = partial
                            effective = "http-range"
                        else:
                            transfers.add("aria2")
                    if effective == "http-range":
                        partial = safe_path(cache, repository, "blobs", expected + ".ranges.incomplete")
                        result = download_verified(url, partial, metadata[name]["bytes"], expected,
                                                   transfer_mode="auto" if transport == "auto" else "range",
                                                   connections=connections)
                        transfers.add("http-" + result["transfer_mode"])
                    if partial.stat().st_size != metadata[name]["bytes"] or hash_file(partial, expected) != expected:
                        raise ValueError("downloaded_size_or_content_hash_mismatch")
                    os.replace(partial, blob)
                    # The final blob now carries the verified payload. Keeping
                    # its consumed journal would obstruct a later new transfer
                    # if the final cache entry were deliberately removed.
                    partial.with_name(partial.name + ".ranges.json").unlink(missing_ok=True)
                link_snapshot(blob, snapshot / name, cache, expected)
                if failed_aria_partial is not None:
                    failed_aria_partial.with_name(failed_aria_partial.name + ".aria2").unlink(missing_ok=True)
                    failed_aria_partial.unlink(missing_ok=True)
    used = sorted(transfers or {effective})
    connection_count = 1 if "http-full" in transfers else None
    if transfers & {"aria2", "http-range"}:
        connection_count = connections
    report = verified_snapshot(cache, transport=used[0] if len(used) == 1 else "mixed", metadata=metadata,
                               connections=connection_count)
    if len(used) > 1:
        report["transports"] = used
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--cache-dir", type=Path)
    parser.add_argument("--transport", choices=("auto", "aria2", "http-range", "huggingface"), default="auto")
    parser.add_argument("--connections", type=int, default=8)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    if not args.execute:
        print(json.dumps({"state": "dry_run", "repo": BGE_M3_REPO, "revision": BGE_M3_REVISION,
                          "files": list(BGE_M3_FILES), "transport": args.transport,
                          "tls_verification_disabled": False}, indent=2))
        return 0
    try:
        report = download_model(args.cache_dir, transport=args.transport, connections=args.connections)
        if args.receipt:
            args.receipt.parent.mkdir(parents=True, exist_ok=True)
            write_json_atomic(args.receipt, report)
        print(json.dumps(report, indent=2))
        return 0
    except Exception as error:
        print(json.dumps({"state": "failed", "error_type": type(error).__name__,
                          "reason": sanitize_line(str(error))}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
