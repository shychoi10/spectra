#!/usr/bin/env python3
"""Dependency inventory disclosure and exact-pin tests without installed changes.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: metadata fixture → disclosure/pin mutation → report validation.
LLM calls: 0. Network access: 0.
"""
from email.message import Message
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("collect_python_inventory", Path(__file__).with_name("collect_python_inventory.py"))
collect = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(collect)


class PythonInventoryTests(unittest.TestCase):
    def distribution(self):
        message = Message()
        private_email = "private" + chr(64) + "example.invalid"
        private_license_path = "/".join(("", "private", "home", "licenses", "LICENSE"))
        for key, value in (("Name", "sample_package"), ("Version", "1.0"), ("Author-email", private_email),
                           ("License", "free-form author " + private_email), ("License-Expression", "MIT"),
                           ("Classifier", "License :: OSI Approved :: MIT License"),
                           ("Classifier", "Programming Language :: Python :: 3"),
                           ("License-File", private_license_path)):
            message[key] = value
        return SimpleNamespace(metadata=message, version="1.0")

    def test_only_declared_license_fields_and_basenames_are_emitted(self):
        record = collect.distribution_record(self.distribution())
        encoded = json.dumps(record)
        self.assertNotIn("private", encoded)
        self.assertNotIn("@", encoded)
        self.assertEqual(record["license_file_names"], ["LICENSE"])
        self.assertEqual(len(record["license_classifiers"]), 1)

    def test_cpu_inventory_verifies_the_profile_pin_and_keeps_common_requirements(self):
        with tempfile.TemporaryDirectory() as temporary:
            requirement = Path(temporary) / "requirements.txt"
            requirement.write_text("torch==2.11.0\nsample-package==1.0\n")
            torch = self.distribution()
            torch.metadata.replace_header("Name", "torch")
            torch.metadata.replace_header("Version", "2.11.0+cpu")
            torch.version = "2.11.0+cpu"
            with patch.object(collect.metadata, "distributions", return_value=[torch, self.distribution()]), \
                 patch.object(collect.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
                report = collect.inventory(requirement, profile="cpu")
            self.assertEqual(report["state"], "python_inventory_verified")
            self.assertEqual(report["profile"], "cpu")
            self.assertEqual(report["required_pins"][0]["expected"], "2.11.0+cpu")
            self.assertEqual(requirement.read_text(), "torch==2.11.0\nsample-package==1.0\n")

    def test_missing_pin_and_pip_failure_remain_visible(self):
        with tempfile.TemporaryDirectory() as temporary:
            requirement = Path(temporary) / "requirements.txt"
            requirement.write_text("sample-package==1.0\nmissing==2.0\n")
            with patch.object(collect.metadata, "distributions", return_value=[self.distribution()]), patch.object(collect.subprocess, "run", return_value=SimpleNamespace(returncode=1)):
                report = collect.inventory(requirement, profile="gpu")
            self.assertEqual(report["state"], "python_inventory_mismatch")
            self.assertEqual(report["profile"], "gpu")
            self.assertTrue(report["required_pins"][0]["match"])
            self.assertFalse(report["required_pins"][1]["match"])
            self.assertEqual(report["pip_check_exit_code"], 1)

    def test_cpu_inventory_requires_the_common_torch_pin_before_collection(self):
        with tempfile.TemporaryDirectory() as temporary:
            requirement = Path(temporary) / "requirements.txt"
            requirement.write_text("sample-package==1.0\nmissing==2.0\n")
            with patch.object(collect.metadata, "distributions") as distributions, \
                    patch.object(collect.subprocess, "run") as command, \
                    self.assertRaisesRegex(ValueError, "cpu_profile_and_common_torch_pin_disagree"):
                collect.inventory(requirement, profile="cpu")
            distributions.assert_not_called()
            command.assert_not_called()

    def test_unpinned_requirement_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            requirement = Path(temporary) / "requirements.txt"
            requirement.write_text("sample>=1.0\n")
            with patch.object(collect.metadata, "distributions", return_value=[]), self.assertRaisesRegex(ValueError, "exact_package_pins"):
                collect.inventory(requirement)

    def test_empty_and_duplicate_requirements_cannot_report_success(self):
        for contents, reason in (("# no pins\n", "nonempty_exact_package_pins"),
                                 ("sample_package==1.0\nsample-package==1.0\n", "duplicate_requirement_pin")):
            with self.subTest(contents=contents), tempfile.TemporaryDirectory() as temporary:
                requirement = Path(temporary) / "requirements.txt"
                requirement.write_text(contents)
                with patch.object(collect.metadata, "distributions") as distributions, \
                        patch.object(collect.subprocess, "run") as command, \
                        self.assertRaisesRegex(ValueError, reason):
                    collect.inventory(requirement)
                distributions.assert_not_called()
                command.assert_not_called()

    def test_output_failure_preserves_previous_inventory(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "inventory.json"
            output.write_bytes(b"previous\n")
            with patch.object(sys, "argv", ["inventory", "--output", str(output)]), \
                    patch.object(collect, "inventory", return_value={"state": "python_inventory_verified"}), \
                    patch("common.atomic_io.os.replace", side_effect=OSError("interrupted")), \
                    self.assertRaises(OSError):
                collect.main()
            self.assertEqual(output.read_bytes(), b"previous\n")
            self.assertEqual(list(output.parent.iterdir()), [output])


if __name__ == "__main__":
    unittest.main()
