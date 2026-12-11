#!/usr/bin/env python3
"""Verified HTTPS transfer with resumable ranges or bounded full responses.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: exact size/hash contract → bounded transfer → complete content hash.
LLM calls: 0. This module performs network access only when called explicitly.
"""
from __future__ import annotations
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resource_budget import DiskBudget, allocated_bytes, existing_parent, read_policy, require_memory


class _RetryableRangeError(ValueError):
    """서버의 일시 오류나 전송 중 잘린 응답을 같은 범위로 다시 요청한다."""


class RangeNotSupportedError(ValueError):
    """The server returned a full response to an explicit Range request."""


class _RetryableFullError(ValueError):
    """A full response ended early or the server reported a temporary error."""


def validate_transfer_mode(value: str) -> str:
    """Validate the transfer selection before creating files or making requests."""
    if value not in ("auto", "range", "full"):
        raise ValueError("invalid_wheel_transfer_mode")
    return value


def content_hash(path: Path, expected: str, *, changed_error: str = "range_content_changed_during_hash") -> str:
    """Hash payload bytes, using Git blob SHA-1 for a 40-character contract."""
    return content_fingerprint(path, expected, changed_error=changed_error)["hash"]


def content_fingerprint(path: Path, expected: str, *, changed_error: str = "range_content_changed_during_hash") -> dict:
    """Bind the contract hash, SHA256 and size to one payload read."""
    before = path.stat()
    digest = hashlib.sha256() if len(expected) == 64 else hashlib.sha1()
    sha256 = digest if len(expected) == 64 else hashlib.sha256()
    if len(expected) == 40:
        digest.update(f"blob {before.st_size}\0".encode())
    received = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            received += len(block)
            digest.update(block)
            if sha256 is not digest:
                sha256.update(block)
    after = path.stat()
    if (received != before.st_size or
            (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino)):
        raise ValueError(changed_error)
    return {"hash": digest.hexdigest(), "sha256": sha256.hexdigest(), "bytes": received}


def save_journal(path: Path, state: dict) -> None:
    if path.is_symlink():
        raise ValueError("range_journal_symlink_refused")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            os.fchmod(stream.fileno(), 0o600)
            json.dump(state, stream, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def fetch_chunk(url: str, start: int, end: int, total: int, retries: int = 30) -> bytes:
    """정확한 범위를 받는다. HTTP 429·5xx, 연결 오류와 잘린 응답만 재시도한다."""
    import requests
    last_error = None
    for attempt in range(retries):
        try:
            with requests.get(url, headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"},
                              timeout=(15, 30), stream=True) as response:
                if response.status_code != 206:
                    if response.status_code == 200:
                        raise RangeNotSupportedError("range_status_200")
                    if response.status_code == 429 or 500 <= response.status_code < 600:
                        raise _RetryableRangeError("range_status_" + str(response.status_code))
                    raise ValueError("range_status_" + str(response.status_code))
                if response.headers.get("Content-Range") != f"bytes {start}-{end}/{total}":
                    raise ValueError("range_response_extent_mismatch")
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise ValueError("range_response_encoding_mismatch")
                blocks, received = [], 0
                for block in response.iter_content(64 * 1024):
                    received += len(block)
                    if received > end - start + 1:
                        raise ValueError("range_response_too_large")
                    blocks.append(block)
                if received != end - start + 1:
                    raise _RetryableRangeError("range_response_truncated")
                return b"".join(blocks)
        except (requests.RequestException, _RetryableRangeError) as error:
            last_error = str(error) if isinstance(error, _RetryableRangeError) else type(error).__name__
            if attempt + 1 < retries:
                time.sleep(min(attempt + 1, 10))
    raise ValueError("bounded_range_retries_exhausted:" + str(last_error))


def download_ranges(url: str, destination: Path, total: int, expected: str, *,
                    connections: int = 8, chunk_bytes: int = 4 * 1024 * 1024,
                    seed_prefix: Path | None = None, minimum_free_bytes: int | None = None,
                    maximum_new_bytes: int | None = None,
                    minimum_available_bytes: int | None = None) -> dict:
    from filelock import FileLock
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    lock = destination.with_name(destination.name + ".download.lock")
    if lock.is_symlink():
        raise ValueError("range_lock_symlink_refused")
    with FileLock(str(lock), timeout=60):
        return _download_ranges_unlocked(url, destination, total, expected,
                                         connections=connections, chunk_bytes=chunk_bytes,
                                         seed_prefix=seed_prefix, minimum_free_bytes=minimum_free_bytes,
                                         maximum_new_bytes=maximum_new_bytes,
                                         minimum_available_bytes=minimum_available_bytes)


def _transfer_contract(url: str, total: int, expected: str,
                       connections: int, chunk_bytes: int) -> dict:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise ValueError("verified_public_https_required")
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", expected) or total <= 0:
        raise ValueError("exact_size_and_content_hash_required")
    if not 1 <= connections <= 16 or not 64 * 1024 <= chunk_bytes <= 16 * 1024 * 1024:
        raise ValueError("invalid_range_parallelism_or_chunk_size")
    return {"size": total, "expected_hash": expected, "chunk_bytes": chunk_bytes,
            "source_url_sha256": hashlib.sha256(url.encode()).hexdigest()}


def _range_state(destination: Path, contract: dict, seed_prefix: Path | None) -> tuple[Path, dict, bool]:
    """Read the same resume contract for both transfer methods."""
    if destination.is_symlink():
        raise ValueError("range_destination_symlink_refused")
    journal = destination.with_name(destination.name + ".ranges.json")
    total, chunk_bytes = contract["size"], contract["chunk_bytes"]
    new_transfer = not journal.exists()
    if journal.is_symlink():
        raise ValueError("range_journal_symlink_refused")
    if not new_transfer:
        state = json.loads(journal.read_text())
        if not isinstance(state, dict) or not isinstance(state.get("completed"), dict):
            raise ValueError("range_journal_schema_invalid")
        if any(state.get(k) != v for k, v in contract.items()):
            raise ValueError("range_resume_contract_mismatch")
        if not destination.is_file():
            raise ValueError("range_resume_payload_missing")
    else:
        if destination.exists():
            raise ValueError("unjournalled_range_partial_preserved")
        state = {**contract, "completed": {}}
        if seed_prefix is not None:
            seed_size = Path(seed_prefix).stat().st_size
            if seed_size > total:
                raise ValueError("seed_prefix_exceeds_contract")
            state["seed_prefix_bytes"] = seed_size
    count = (total + chunk_bytes - 1) // chunk_bytes
    for key, expected_chunk_hash in state["completed"].items():
        if not re.fullmatch(r"0|[1-9][0-9]*", key) or not 0 <= int(key) < count:
            raise ValueError("range_journal_index_invalid")
        if not isinstance(expected_chunk_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_chunk_hash):
            raise ValueError("range_journal_chunk_hash_invalid")
    return journal, state, new_transfer


def _download_ranges_unlocked(url: str, destination: Path, total: int, expected: str, *,
                             connections: int, chunk_bytes: int,
                             seed_prefix: Path | None, minimum_free_bytes: int | None,
                             maximum_new_bytes: int | None,
                             minimum_available_bytes: int | None,
                             disk: DiskBudget | None = None) -> dict:
    contract = _transfer_contract(url, total, expected, connections, chunk_bytes)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    journal, state, new_transfer = _range_state(destination, contract, seed_prefix)
    count = (total + chunk_bytes - 1) // chunk_bytes
    policy = read_policy()
    if disk is None:
        disk = DiskBudget(minimum_free_bytes=(policy["minimum_free_bytes"] if minimum_free_bytes is None else minimum_free_bytes),
                          maximum_new_bytes=(policy["maximum_new_bytes"] if maximum_new_bytes is None else maximum_new_bytes),
                          baselines=policy["disk_baselines"])
    memory_reserve = policy["minimum_available_bytes"] if minimum_available_bytes is None else minimum_available_bytes
    filesystem = os.statvfs(existing_parent(destination))
    allocation_unit = filesystem.f_frsize or filesystem.f_bsize
    def rounded(size):
        return ((size + allocation_unit - 1) // allocation_unit) * allocation_unit
    # Include one full temporary journal, which coexists with the old journal
    # until atomic replacement. The payload may already have a sparse size.
    journal_bytes = len(json.dumps({**state, "completed": {}}, sort_keys=True).encode()) + 1
    digit_bytes, lower, digits = 1, 1, 1
    while lower < count:
        digit_bytes += (min(count, lower * 10) - lower) * digits
        lower, digits = lower * 10, digits + 1
    journal_bytes += digit_bytes + count * 70 + max(0, count - 1) * 2
    def check_resources():
        allocated = allocated_bytes(destination)
        journal_allocated = allocated_bytes(journal)
        required = (None if allocated is None or journal_allocated is None else
                    max(0, rounded(total) - allocated) +
                    max(rounded(journal_bytes), 2 * rounded(journal_bytes) - journal_allocated))
        disk.check([{"path": destination, "required_bytes": required}])
        require_memory(max(1024 * 1024, 2 * connections * chunk_bytes),
                       minimum_available_bytes=memory_reserve)
    check_resources()
    if new_transfer:
        if seed_prefix is not None:
            shutil.copyfile(seed_prefix, destination)
            with destination.open("rb") as stream:
                for index in range(state["seed_prefix_bytes"] // chunk_bytes):
                    state["completed"][str(index)] = hashlib.sha256(stream.read(chunk_bytes)).hexdigest()
        else:
            destination.touch(exist_ok=False)
        save_journal(journal, state)
    with destination.open("r+b") as output:
        for key, expected_chunk_hash in state["completed"].items():
            index = int(key)
            output.seek(index * chunk_bytes)
            data = output.read(min(chunk_bytes, total - index * chunk_bytes))
            if hashlib.sha256(data).hexdigest() != expected_chunk_hash:
                raise ValueError("range_resume_chunk_hash_mismatch")
        output.truncate(total)
        pending = (index for index in range(count) if str(index) not in state["completed"])
        resumed = len(state["completed"])
        completed_bytes = sum(min(chunk_bytes, total - int(key) * chunk_bytes) for key in state["completed"])
        previous_progress = 0.0
        with ThreadPoolExecutor(max_workers=connections) as pool:
            futures = {}
            def submit_next():
                index = next(pending, None)
                if index is not None:
                    futures[pool.submit(fetch_chunk, url, index * chunk_bytes,
                                        min(total, (index + 1) * chunk_bytes) - 1, total)] = index
            for _ in range(connections):
                submit_next()
            while futures:
                check_resources()
                done, _ = wait(futures, return_when=FIRST_COMPLETED)
                check_resources()
                for future in done:
                    index, data = futures.pop(future), future.result()
                    if len(data) != min(chunk_bytes, total - index * chunk_bytes):
                        raise ValueError("range_chunk_size_mismatch")
                    output.seek(index * chunk_bytes)
                    output.write(data)
                    output.flush()
                    os.fsync(output.fileno())
                    state["completed"][str(index)] = hashlib.sha256(data).hexdigest()
                    completed_bytes += len(data)
                    save_journal(journal, state)
                    if time.monotonic() - previous_progress >= 10:
                        print(json.dumps({"state": "range_download_progress", "verified_chunks": len(state["completed"]),
                                          "total_chunks": count, "completed_bytes": completed_bytes}), flush=True)
                        previous_progress = time.monotonic()
                    submit_next()
    actual = content_hash(destination, expected)
    if destination.stat().st_size != total or actual != expected:
        raise ValueError("complete_range_payload_hash_mismatch")
    return {"state": "bounded_download_verified", "bytes": total, "hash": actual,
            "chunks": count, "resumed_chunks": resumed, "connections": connections,
            "tls_verification_disabled": False, "resource_budget": disk.to_dict()}


def download_verified(url: str, destination: Path, total: int, expected: str, *,
                      transfer_mode: str = "auto", connections: int = 8,
                      chunk_bytes: int = 4 * 1024 * 1024,
                      seed_prefix: Path | None = None, minimum_free_bytes: int | None = None,
                      maximum_new_bytes: int | None = None,
                      minimum_available_bytes: int | None = None) -> dict:
    """Use ranges when supported; HTTP 200 alone permits automatic full transfer.

    Full transfers restart from byte zero into a separate temporary file. The
    existing payload and resume journal remain available if verification fails.
    """
    from filelock import FileLock
    validate_transfer_mode(transfer_mode)
    _transfer_contract(url, total, expected, connections, chunk_bytes)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    lock = destination.with_name(destination.name + ".download.lock")
    if lock.is_symlink():
        raise ValueError("range_lock_symlink_refused")
    options = dict(connections=connections, chunk_bytes=chunk_bytes, seed_prefix=seed_prefix,
                   minimum_free_bytes=minimum_free_bytes, maximum_new_bytes=maximum_new_bytes,
                   minimum_available_bytes=minimum_available_bytes)
    with FileLock(str(lock), timeout=60):
        policy = read_policy()
        disk = DiskBudget(minimum_free_bytes=(policy["minimum_free_bytes"] if minimum_free_bytes is None else minimum_free_bytes),
                          maximum_new_bytes=(policy["maximum_new_bytes"] if maximum_new_bytes is None else maximum_new_bytes),
                          baselines=policy["disk_baselines"])
        # Auto fallback is one operation: allocations from the range attempt
        # continue to count while its payload and the full temporary file coexist.
        disk.check([{"path": destination, "required_bytes": 0}])
        options["disk"] = disk
        if transfer_mode != "full":
            try:
                result = _download_ranges_unlocked(url, destination, total, expected, **options)
                return {**result, "transfer_mode": "range"}
            except RangeNotSupportedError:
                if transfer_mode == "range":
                    raise
        result = _download_full_unlocked(url, destination, total, expected, **options)
        return {**result, "transfer_mode": "full"}


def _download_full_unlocked(url: str, destination: Path, total: int, expected: str, *,
                            connections: int, chunk_bytes: int,
                            seed_prefix: Path | None, minimum_free_bytes: int | None,
                            maximum_new_bytes: int | None,
                            minimum_available_bytes: int | None,
                            disk: DiskBudget | None = None) -> dict:
    import requests
    contract = _transfer_contract(url, total, expected, connections, chunk_bytes)
    journal, state, new_transfer = _range_state(destination, contract, seed_prefix)
    policy = read_policy()
    if disk is None:
        disk = DiskBudget(minimum_free_bytes=(policy["minimum_free_bytes"] if minimum_free_bytes is None else minimum_free_bytes),
                          maximum_new_bytes=(policy["maximum_new_bytes"] if maximum_new_bytes is None else maximum_new_bytes),
                          baselines=policy["disk_baselines"])
    memory_reserve = policy["minimum_available_bytes"] if minimum_available_bytes is None else minimum_available_bytes
    filesystem = os.statvfs(existing_parent(destination))
    allocation_unit = filesystem.f_frsize or filesystem.f_bsize
    def rounded(size):
        return ((size + allocation_unit - 1) // allocation_unit) * allocation_unit
    def check_resources(temporary=None):
        allocated = allocated_bytes(temporary) if temporary is not None else 0
        # The old range payload remains intact until replacement. Only the
        # allocation of this separate full-response file reduces its own need.
        required = None if allocated is None else max(0, rounded(total) - allocated)
        if new_transfer and not journal.exists():
            required = None if required is None else required + rounded(len(json.dumps(state).encode()) + 1)
        disk.check([{"path": destination, "required_bytes": required}])
        require_memory(2 * 1024 * 1024, minimum_available_bytes=memory_reserve)
    def verified_result(actual):
        return {"state": "bounded_download_verified", "bytes": total, "hash": actual,
                "chunks": 1, "resumed_chunks": 0, "connections": 1,
                "tls_verification_disabled": False, "resource_budget": disk.to_dict()}

    # Recover a completed full response if the caller stopped before publishing
    # its final wheel name. The same whole-file contract still applies.
    if not new_transfer and destination.stat().st_size == total:
        require_memory(2 * 1024 * 1024, minimum_available_bytes=memory_reserve)
        actual = content_hash(destination, expected, changed_error="full_content_changed_during_hash")
        if actual == expected:
            return verified_result(actual)
    check_resources()
    if new_transfer:
        # Keep a valid empty range checkpoint across a crash during publication.
        # A failed full transfer can then be restarted with either method.
        destination.touch(exist_ok=False)
        try:
            save_journal(journal, state)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
    previous_progress = 0.0
    last_error = None
    for attempt in range(3):
        temporary = None
        try:
            check_resources()
            with tempfile.NamedTemporaryFile(mode="wb", dir=destination.parent, delete=False) as output:
                temporary = Path(output.name)
                os.fchmod(output.fileno(), 0o600)
                with requests.get(url, headers={"Accept-Encoding": "identity"},
                                  timeout=(15, 30), stream=True) as response:
                    if response.status_code != 200:
                        if response.status_code == 429 or 500 <= response.status_code < 600:
                            raise _RetryableFullError("full_status_" + str(response.status_code))
                        raise ValueError("full_status_" + str(response.status_code))
                    if response.headers.get("Content-Encoding", "identity") != "identity":
                        raise ValueError("full_response_encoding_mismatch")
                    length = response.headers.get("Content-Length")
                    if length is not None and (not re.fullmatch(r"[0-9]+", length) or int(length) != total):
                        raise ValueError("full_response_size_mismatch")
                    received = 0
                    for block in response.iter_content(1024 * 1024):
                        if not block:
                            continue
                        if received + len(block) > total:
                            raise ValueError("full_response_too_large")
                        check_resources(temporary)
                        output.write(block)
                        output.flush()
                        received += len(block)
                        if time.monotonic() - previous_progress >= 10:
                            print(json.dumps({"state": "full_download_progress", "received_bytes": received,
                                              "total_bytes": total}), flush=True)
                            previous_progress = time.monotonic()
                    if received != total:
                        raise _RetryableFullError("full_response_truncated")
                output.flush()
                os.fsync(output.fileno())
            check_resources(temporary)
            actual = content_hash(temporary, expected, changed_error="full_content_changed_during_hash")
            if temporary.stat().st_size != total or actual != expected:
                raise ValueError("complete_full_payload_hash_mismatch")
            os.replace(temporary, destination)
            return verified_result(actual)
        except (requests.RequestException, _RetryableFullError) as error:
            last_error = str(error) if isinstance(error, _RetryableFullError) else type(error).__name__
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        if attempt + 1 < 3:
            time.sleep(attempt + 1)
    raise ValueError("bounded_full_retries_exhausted:" + str(last_error))
