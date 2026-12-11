#!/usr/bin/env python3
"""Measure available resources and enforce explicit allocation budgets.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: observed capacity → declared allocation → preserved stop on exhaustion.
LLM calls: 0. This module reads local resource counters only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil


class ResourceBudgetError(ValueError):
    """A resource check stopped work before the next allocation."""

    def __init__(self, reason: str, report: dict):
        super().__init__(reason)
        self.report = report


def read_policy(environ: dict | None = None) -> dict:
    """Read byte budgets; omitted settings retain measured-capacity checks."""
    source = os.environ if environ is None else environ
    result = {}
    for key, setting, default in (
        ("minimum_free_bytes", "SPECTRA_MIN_FREE_BYTES", 0),
        ("maximum_new_bytes", "SPECTRA_MAX_NEW_BYTES", None),
        ("minimum_available_bytes", "SPECTRA_MIN_AVAILABLE_MEMORY_BYTES", 0),
    ):
        raw = source.get(setting)
        if raw is None:
            result[key] = default
        elif not re.fullmatch(r"0|[1-9][0-9]*", raw):
            raise ValueError("invalid_resource_policy:" + setting)
        else:
            result[key] = int(raw)
    raw = source.get("SPECTRA_DISK_BUDGET_BASELINE")
    try:
        result["disk_baselines"] = _validate_baselines(json.loads(raw) if raw is not None else {})
    except (TypeError, ValueError):
        raise ValueError("invalid_resource_policy:SPECTRA_DISK_BUDGET_BASELINE") from None
    return result


def _nonnegative(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError("invalid_resource_budget:" + name)


def existing_parent(path: Path) -> Path:
    """Find the filesystem of an existing path or its nearest existing parent."""
    path = Path(path)
    while not path.exists():
        if path.parent == path:
            raise FileNotFoundError(str(path))
        path = path.parent
    return path


def allocated_bytes(path: Path) -> int | None:
    """Use allocated blocks, including sparse files, rather than logical size."""
    try:
        stat = Path(path).stat()
    except FileNotFoundError:
        return 0
    blocks = getattr(stat, "st_blocks", None)
    return blocks * 512 if blocks is not None else None


def disk_budget(requests: list[dict], *, minimum_free_bytes: int = 0) -> dict:
    """Sum requested new bytes once per filesystem; retain unknown estimates."""
    _nonnegative(minimum_free_bytes, "minimum_free_bytes")
    slots = {}
    unavailable = []
    for request in requests:
        path, required = Path(request["path"]), request["required_bytes"]
        if required is not None:
            _nonnegative(required, "required_bytes")
        try:
            parent = existing_parent(path)
            device = parent.stat().st_dev
            free = shutil.disk_usage(parent).free
        except OSError as error:
            unavailable.append({"paths": [str(path)], "device": None, "free_bytes": None,
                                "required_bytes": required, "known_required_bytes": required or 0,
                                "unknown_requests": int(required is None), "state": "unknown",
                                "reason": type(error).__name__})
            continue
        slot = slots.setdefault(device, {"device": device, "paths": [], "free_bytes": free,
                                         "known_required_bytes": 0, "unknown_requests": 0})
        slot["paths"].append(str(path))
        slot["free_bytes"] = min(slot["free_bytes"], free)
        slot["known_required_bytes"] += required or 0
        slot["unknown_requests"] += int(required is None)
    rows = list(slots.values()) + unavailable
    for slot in slots.values():
        known = slot["known_required_bytes"]
        slot["required_bytes"] = None if slot["unknown_requests"] else known
        slot["minimum_free_bytes"] = minimum_free_bytes
        slot["state"] = ("blocked" if slot["free_bytes"] < known + minimum_free_bytes
                         else "unknown" if slot["unknown_requests"] else "ready")
    state = ("blocked" if any(row["state"] == "blocked" for row in rows)
             else "unknown" if any(row["state"] == "unknown" for row in rows) else "ready")
    return {"state": state, "filesystems": rows, "minimum_free_bytes": minimum_free_bytes}


def require_disk(requests: list[dict], *, minimum_free_bytes: int = 0) -> dict:
    report = disk_budget(requests, minimum_free_bytes=minimum_free_bytes)
    if report["state"] != "ready":
        raise ResourceBudgetError("disk_budget_" + report["state"], report)
    return report


class DiskBudget:
    """Track one operation against fixed free-space observations per filesystem.

    Other writers count toward growth, so concurrent allocations stop this
    operation conservatively. A new process needs its own operation contract.
    """

    def __init__(self, *, minimum_free_bytes: int = 0, maximum_new_bytes: int | None = None,
                 baselines: dict | None = None):
        _nonnegative(minimum_free_bytes, "minimum_free_bytes")
        if maximum_new_bytes is not None:
            _nonnegative(maximum_new_bytes, "maximum_new_bytes")
        self.minimum_free_bytes = minimum_free_bytes
        self.maximum_new_bytes = maximum_new_bytes
        self._baseline = _validate_baselines({} if baselines is None else baselines)

    def to_dict(self) -> dict:
        """Export observations for a checkpoint or child-process environment."""
        return {"minimum_free_bytes": self.minimum_free_bytes,
                "maximum_new_bytes": self.maximum_new_bytes,
                "baselines": {key: dict(value) for key, value in self._baseline.items()}}

    def check(self, requests: list[dict]) -> dict:
        report = disk_budget(requests, minimum_free_bytes=self.minimum_free_bytes)
        known_growth = 0
        current_devices = set()
        for row in report["filesystems"]:
            if row["free_bytes"] is None:
                continue
            key = str(row["device"])
            current_devices.add(key)
            baseline = self._baseline.setdefault(key, {"free_bytes": row["free_bytes"],
                "path": str(existing_parent(Path(row["paths"][0])).resolve())})
            row["baseline_free_bytes"] = baseline["free_bytes"]
            row["observed_new_bytes"] = max(0, baseline["free_bytes"] - row["free_bytes"])
            known_growth += row["observed_new_bytes"] + row["known_required_bytes"]
        for key, baseline in self._baseline.items():
            if key in current_devices:
                continue
            try:
                path = Path(baseline["path"])
                if str(path.stat().st_dev) != key:
                    raise OSError("budget_filesystem_changed")
                free = shutil.disk_usage(path).free
            except OSError:
                report["state"] = "unknown" if report["state"] != "blocked" else "blocked"
                report["reason"] = "budget_baseline_filesystem_unavailable"
                continue
            growth = max(0, baseline["free_bytes"] - free)
            known_growth += growth
            row = {"device": int(key), "paths": [str(path)], "free_bytes": free,
                   "known_required_bytes": 0, "required_bytes": 0, "unknown_requests": 0,
                   "minimum_free_bytes": self.minimum_free_bytes, "baseline_free_bytes": baseline["free_bytes"],
                   "observed_new_bytes": growth, "state": "blocked" if free < self.minimum_free_bytes else "ready"}
            report["filesystems"].append(row)
            if row["state"] == "blocked":
                report["state"] = "blocked"
                report["reason"] = "minimum_free_bytes_exceeded_on_baseline_filesystem"
        report["maximum_new_bytes"] = self.maximum_new_bytes
        report["known_projected_new_bytes"] = known_growth
        if self.maximum_new_bytes is not None and known_growth > self.maximum_new_bytes:
            report["state"] = "blocked"
            report["reason"] = "maximum_new_bytes_exceeded"
        if report["state"] != "ready":
            raise ResourceBudgetError("disk_budget_" + report["state"], report)
        return report


def _validate_baselines(baselines: dict) -> dict:
    if not isinstance(baselines, dict):
        raise ValueError("invalid_disk_budget_baselines")
    result = {}
    for key, row in baselines.items():
        if not re.fullmatch(r"0|[1-9][0-9]*", str(key)) or not isinstance(row, dict):
            raise ValueError("invalid_disk_budget_baseline")
        if type(row.get("free_bytes")) is not int or row["free_bytes"] < 0:
            raise ValueError("invalid_disk_budget_baseline_free_bytes")
        if not isinstance(row.get("path"), str) or not Path(row["path"]).is_absolute():
            raise ValueError("invalid_disk_budget_baseline_path")
        result[str(key)] = {"free_bytes": row["free_bytes"], "path": row["path"]}
    return result


def _read(path: Path) -> str | None:
    try:
        return path.read_text()
    except (OSError, UnicodeError):
        return None


def _counter(path: Path) -> int | None:
    value = _read(path)
    return int(value.strip()) if value is not None and re.fullmatch(r"[0-9]+\s*", value) else None


def _pressure(text: str | None) -> dict | None:
    if text is None:
        return None
    result = {}
    try:
        for line in text.splitlines():
            name, *values = line.split()
            result[name] = {key: (int(value) if key == "total" else float(value))
                            for key, value in (item.split("=", 1) for item in values)}
    except (ValueError, IndexError):
        return None
    return result if result else None


def _cgroup_directories(proc_root: Path, cgroup_root: Path) -> list[tuple[str, Path]]:
    """Map this process to visible v1/v2 memory hierarchies and ancestors."""
    memberships = _read(proc_root / "self/cgroup")
    mounts = _read(proc_root / "self/mountinfo")
    if memberships is None or mounts is None:
        return []
    rows = []
    for member in memberships.splitlines():
        fields = member.split(":", 2)
        if len(fields) != 3:
            continue
        _, controllers, group = fields
        version = "v2" if not controllers else "v1" if "memory" in controllers.split(",") else None
        if version is None:
            continue
        for line in mounts.splitlines():
            left, sep, right = line.partition(" - ")
            before, after = left.split(), right.split()
            if not sep or len(before) < 5 or len(after) < 3:
                continue
            if after[0] != ("cgroup2" if version == "v2" else "cgroup"):
                continue
            if version == "v1" and "memory" not in after[2].split(","):
                continue
            mount_root = Path(before[3].replace("\\040", " ").replace("\\134", "\\"))
            mountpoint = Path(before[4].replace("\\040", " ").replace("\\134", "\\"))
            try:
                relative = Path(group).relative_to(mount_root)
                mounted_relative = mountpoint.relative_to(Path("/sys/fs/cgroup"))
            except ValueError:
                continue
            root = cgroup_root / mounted_relative
            path = root / relative
            while True:
                rows.append((version, path))
                if path == root:
                    break
                path = path.parent
    return list(dict.fromkeys(rows))


def memory_snapshot(*, proc_root: Path = Path("/proc"),
                    cgroup_root: Path = Path("/sys/fs/cgroup")) -> dict:
    """Measure host availability, visible cgroup headroom, swap and PSI."""
    text = _read(proc_root / "meminfo")
    values = {}
    for line in (text or "").splitlines():
        match = re.fullmatch(r"([A-Za-z_()]+):\s+([0-9]+) kB", line)
        if match:
            values[match[1]] = int(match[2]) * 1024
    host = values.get("MemAvailable")
    limits, observed, unreadable_limit = [], False, False
    for version, directory in _cgroup_directories(proc_root, cgroup_root):
        limit_name, usage_name = (("memory.max", "memory.current") if version == "v2"
                                  else ("memory.limit_in_bytes", "memory.usage_in_bytes"))
        raw = _read(directory / limit_name)
        if raw is None:
            unreadable_limit = True
            continue
        observed = True
        if raw.strip() == "max":
            continue
        limit = _counter(directory / limit_name)
        usage = _counter(directory / usage_name)
        if limit is None or usage is None:
            limits.append({"version": version, "limit_bytes": limit, "current_bytes": usage,
                           "available_bytes": None})
            continue
        limits.append({"version": version, "limit_bytes": limit, "current_bytes": usage,
                       "available_bytes": max(0, limit - usage)})
    headrooms = [row["available_bytes"] for row in limits if row["available_bytes"] is not None]
    cgroup = min(headrooms) if headrooms else None
    available = [value for value in (host, cgroup) if value is not None]
    complete = observed and not unreadable_limit and all(row["available_bytes"] is not None for row in limits)
    return {"state": "observed" if host is not None and complete else "partial" if available else "unknown",
            "available_bytes": min(available) if available else None, "host_available_bytes": host,
            "cgroup_available_bytes": cgroup, "cgroup_limits": limits,
            "cgroup_state": "observed" if complete else "unavailable",
            "swap_total_bytes": values.get("SwapTotal"), "swap_free_bytes": values.get("SwapFree"),
            "pressure": _pressure(_read(proc_root / "pressure/memory"))}


def require_memory(required_bytes: int, *, minimum_available_bytes: int = 0,
                   max_pressure_avg10: float | None = None, snapshot: dict | None = None) -> dict:
    """Check known buffers plus the user's reserve against observed headroom."""
    _nonnegative(required_bytes, "required_bytes")
    _nonnegative(minimum_available_bytes, "minimum_available_bytes")
    if max_pressure_avg10 is not None and not 0 <= max_pressure_avg10 <= 100:
        raise ValueError("invalid_resource_budget:max_pressure_avg10")
    report = dict(memory_snapshot() if snapshot is None else snapshot)
    report.update(required_bytes=required_bytes, minimum_available_bytes=minimum_available_bytes)
    available = report["available_bytes"]
    if available is None:
        raise ResourceBudgetError("memory_budget_unknown", report)
    if available < required_bytes + minimum_available_bytes:
        raise ResourceBudgetError("memory_budget_exceeded", report)
    if max_pressure_avg10 is not None:
        pressure = report.get("pressure")
        averages = [row["avg10"] for row in (pressure or {}).values() if "avg10" in row]
        if not averages:
            raise ResourceBudgetError("memory_pressure_unknown", report)
        if max(averages) > max_pressure_avg10:
            raise ResourceBudgetError("memory_pressure_exceeded", report)
    return report
