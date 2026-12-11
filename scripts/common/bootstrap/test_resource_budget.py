#!/usr/bin/env python3
"""Resource-budget regressions using small synthetic files and local counters.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: available capacity → constrained allocation → preserved refusal.
LLM calls: 0. Network access: 0.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("resource_budget", Path(__file__).with_name("resource_budget.py"))
resource = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(resource)


class ResourceBudgetTests(unittest.TestCase):
    def test_policy_accepts_explicit_byte_budgets_and_baselines(self):
        with tempfile.TemporaryDirectory() as temporary:
            device = str(Path(temporary).stat().st_dev)
            baseline = {device: {"free_bytes": 900, "path": temporary}}
            policy = resource.read_policy({"SPECTRA_MIN_FREE_BYTES": "23", "SPECTRA_MAX_NEW_BYTES": "500",
                "SPECTRA_MIN_AVAILABLE_MEMORY_BYTES": "45", "SPECTRA_DISK_BUDGET_BASELINE": json.dumps(baseline)})
            self.assertEqual(policy, {"minimum_free_bytes": 23, "maximum_new_bytes": 500,
                                    "minimum_available_bytes": 45, "disk_baselines": baseline})
        for key, value in (("SPECTRA_MIN_FREE_BYTES", "-1"), ("SPECTRA_MAX_NEW_BYTES", "1GB"),
                           ("SPECTRA_MIN_AVAILABLE_MEMORY_BYTES", ""), ("SPECTRA_DISK_BUDGET_BASELINE", "[]")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "invalid_resource_policy"):
                resource.read_policy({key: value})

    def test_same_filesystem_is_summed_and_unknown_is_retained(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(resource.shutil, "disk_usage", return_value=SimpleNamespace(free=100)):
            root = Path(temporary)
            report = resource.disk_budget([{"path": root / "first", "required_bytes": 50},
                                           {"path": root / "second", "required_bytes": 40}], minimum_free_bytes=11)
            self.assertEqual(report["state"], "blocked")
            self.assertEqual(len(report["filesystems"]), 1)
            self.assertEqual(report["filesystems"][0]["required_bytes"], 90)
            report = resource.disk_budget([{"path": root, "required_bytes": 50},
                                           {"path": root / "unmeasured", "required_bytes": None}])
            self.assertEqual(report["state"], "unknown")
            self.assertIsNone(report["filesystems"][0]["required_bytes"])
            self.assertEqual(report["filesystems"][0]["known_required_bytes"], 50)
            self.assertEqual(report["filesystems"][0]["unknown_requests"], 1)

    def test_failed_disk_probe_is_unknown_rather_than_zero(self):
        with patch.object(resource, "existing_parent", side_effect=PermissionError):
            report = resource.disk_budget([{"path": Path("unavailable"), "required_bytes": 5}])
        self.assertEqual(report["state"], "unknown")
        self.assertIsNone(report["filesystems"][0]["free_bytes"])

    def test_sparse_files_use_allocated_blocks(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "sparse"
            with path.open("wb") as stream:
                stream.truncate(16 * 1024 * 1024)
            self.assertEqual(resource.allocated_bytes(path), path.stat().st_blocks * 512)
            self.assertLess(resource.allocated_bytes(path), path.stat().st_size)

    def test_disk_growth_budget_survives_a_child_checkpoint(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(resource.shutil, "disk_usage", return_value=SimpleNamespace(free=1000)) as usage:
            request = [{"path": Path(temporary), "required_bytes": 600}]
            budget = resource.DiskBudget(maximum_new_bytes=700)
            budget.check(request)
            child = resource.DiskBudget(**json.loads(json.dumps(budget.to_dict())))
            usage.return_value = SimpleNamespace(free=899)
            with self.assertRaisesRegex(resource.ResourceBudgetError, "disk_budget_blocked") as raised:
                child.check(request)
            self.assertEqual(raised.exception.report["known_projected_new_bytes"], 701)
            self.assertEqual(raised.exception.report["filesystems"][0]["baseline_free_bytes"], 1000)

    def test_unavailable_baseline_filesystem_stops_the_operation(self):
        with tempfile.TemporaryDirectory() as temporary:
            device = Path(temporary).stat().st_dev
            budget = resource.DiskBudget(maximum_new_bytes=100, baselines={str(device + 1):
                {"free_bytes": 1000, "path": str(Path(temporary) / "missing")}})
            with self.assertRaisesRegex(resource.ResourceBudgetError, "disk_budget_unknown"):
                budget.check([{"path": Path(temporary), "required_bytes": 0}])

    def test_child_counts_other_registered_filesystems_and_their_reserve(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            device = root.stat().st_dev
            other = root / "other-filesystem"
            other.mkdir()
            baselines = {str(device): {"free_bytes": 1000, "path": str(root)},
                         str(device + 1): {"free_bytes": 1000, "path": str(other)}}
            original_stat = Path.stat
            def stat(path, **kwargs):
                return SimpleNamespace(st_dev=device + 1) if path == other else original_stat(path, **kwargs)
            with patch.object(Path, "stat", new=stat), \
                 patch.object(resource.shutil, "disk_usage", return_value=SimpleNamespace(free=800)) as usage:
                budget = resource.DiskBudget(maximum_new_bytes=700, baselines=baselines)
                report = budget.check([{"path": root, "required_bytes": 100}])
                self.assertEqual(report["known_projected_new_bytes"], 500)
                self.assertEqual(len(report["filesystems"]), 2)
                usage.side_effect = [SimpleNamespace(free=800), SimpleNamespace(free=599)]
                with self.assertRaisesRegex(resource.ResourceBudgetError, "disk_budget_blocked") as raised:
                    budget.check([{"path": root, "required_bytes": 100}])
                self.assertEqual(raised.exception.report["known_projected_new_bytes"], 701)
                usage.side_effect = [SimpleNamespace(free=800), SimpleNamespace(free=5)]
                reserve = resource.DiskBudget(minimum_free_bytes=6, baselines=baselines)
                with self.assertRaisesRegex(resource.ResourceBudgetError, "disk_budget_blocked"):
                    reserve.check([{"path": root, "required_bytes": 0}])

    def snapshot(self, root: Path, *, version="v2", missing_usage=False) -> dict:
        proc, cgroup = root / "proc", root / "cgroup"
        def put(path, content):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        put(proc / "meminfo", "MemAvailable: 1000 kB\nSwapTotal: 20 kB\nSwapFree: 19 kB\n")
        put(proc / "pressure/memory", "some avg10=1.00 avg60=0.50 avg300=0.25 total=10\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")
        if version == "v2":
            put(proc / "self/cgroup", "0::/group/leaf\n")
            put(proc / "self/mountinfo", "1 0 0:1 / /sys/fs/cgroup rw - cgroup2 cgroup rw\n")
            put(cgroup / "group/leaf/memory.max", "1000\n")
            if not missing_usage:
                put(cgroup / "group/leaf/memory.current", "650\n")
            put(cgroup / "group/memory.max", "500\n")
            put(cgroup / "group/memory.current", "250\n")
            put(cgroup / "memory.max", "max\n")
        else:
            put(proc / "self/cgroup", "3:memory:/group\n")
            put(proc / "self/mountinfo", "1 0 0:1 / /sys/fs/cgroup/memory rw - cgroup memory rw,memory\n")
            put(cgroup / "memory/group/memory.limit_in_bytes", "500\n")
            put(cgroup / "memory/group/memory.usage_in_bytes", "275\n")
            put(cgroup / "memory/memory.limit_in_bytes", str(2**63 - 4096) + "\n")
            put(cgroup / "memory/memory.usage_in_bytes", "0\n")
        return resource.memory_snapshot(proc_root=proc, cgroup_root=cgroup)

    def test_nested_v2_limits_use_the_smallest_observed_headroom(self):
        with tempfile.TemporaryDirectory() as temporary:
            report = self.snapshot(Path(temporary))
        self.assertEqual(report["available_bytes"], 250)
        self.assertEqual(report["host_available_bytes"], 1000 * 1024)
        self.assertEqual(report["swap_free_bytes"], 19 * 1024)
        self.assertEqual(report["state"], "observed")

    def test_readable_child_with_unreadable_ancestor_retains_partial_observation(self):
        for version, ancestor, counters, expected in (
                ("v2", "group", ("memory.max", "memory.current"), 350),
                ("v1", "memory", ("memory.limit_in_bytes", "memory.usage_in_bytes"), 225)):
            for counter in counters:
                with self.subTest(version=version, counter=counter), tempfile.TemporaryDirectory() as temporary:
                    root = Path(temporary)
                    self.snapshot(root, version=version)
                    (root / "cgroup" / ancestor / counter).unlink()
                    report = resource.memory_snapshot(proc_root=root / "proc", cgroup_root=root / "cgroup")
                    self.assertEqual(report["available_bytes"], expected)
                    self.assertEqual(report["state"], "partial")
                    self.assertEqual(report["cgroup_state"], "unavailable")
                    self.assertEqual(resource.require_memory(100, snapshot=report)["state"], "partial")

    def test_v1_limit_and_explicit_memory_reserve_are_enforced(self):
        with tempfile.TemporaryDirectory() as temporary:
            report = self.snapshot(Path(temporary), version="v1")
        self.assertEqual(report["available_bytes"], 225)
        with self.assertRaisesRegex(resource.ResourceBudgetError, "memory_budget_exceeded"):
            resource.require_memory(200, minimum_available_bytes=26, snapshot=report)
        resource.require_memory(200, minimum_available_bytes=25, snapshot=report)

    def test_missing_cgroup_counter_is_explicitly_partial(self):
        with tempfile.TemporaryDirectory() as temporary:
            report = self.snapshot(Path(temporary), missing_usage=True)
        self.assertEqual(report["state"], "partial")
        self.assertEqual(report["cgroup_state"], "unavailable")
        self.assertIsNone(report["cgroup_limits"][0]["current_bytes"])
        self.assertEqual(report["available_bytes"], 250)

    def test_absent_memory_and_pressure_data_remain_unknown(self):
        with tempfile.TemporaryDirectory() as temporary:
            report = resource.memory_snapshot(proc_root=Path(temporary), cgroup_root=Path(temporary))
        self.assertIsNone(report["available_bytes"])
        self.assertIsNone(report["pressure"])
        with self.assertRaisesRegex(resource.ResourceBudgetError, "memory_budget_unknown"):
            resource.require_memory(1, snapshot=report)
        report["available_bytes"] = 10
        with self.assertRaisesRegex(resource.ResourceBudgetError, "memory_pressure_unknown"):
            resource.require_memory(1, max_pressure_avg10=0, snapshot=report)

    def test_measured_zero_and_explicit_pressure_limit_stop_work(self):
        with self.assertRaisesRegex(resource.ResourceBudgetError, "memory_budget_exceeded"):
            resource.require_memory(1, snapshot={"available_bytes": 0})
        with self.assertRaisesRegex(resource.ResourceBudgetError, "memory_pressure_exceeded"):
            resource.require_memory(1, max_pressure_avg10=0,
                                    snapshot={"available_bytes": 10, "pressure": {"some": {"avg10": 1}}})


if __name__ == "__main__":
    unittest.main()
