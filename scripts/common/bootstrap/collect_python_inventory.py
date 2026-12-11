#!/usr/bin/env python3
"""Report installed package pins and declared license metadata without user paths.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: installed distributions → pin/pip consistency → dependency notice inventory.
LLM calls: 0. Network access: 0. License metadata records declarations, not legal review.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
from importlib import metadata
import json
from pathlib import Path, PurePosixPath
import platform
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.atomic_io import write_json_atomic
from install_python_packages import exact_pins, input_bytes
from python_profiles import PROFILES, profile_contract_sha256, profile_pins, select_profile


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def distribution_record(dist) -> dict:
    info = dist.metadata
    # Author, email, local locations, direct_url.json and unrestricted free-form
    # License fields are intentionally outside the inventory schema.
    return {"name": info["Name"], "version": dist.version,
            "requires_python": info.get("Requires-Python"),
            "license_expression": info.get("License-Expression"),
            "license_classifiers": [value for value in info.get_all("Classifier", []) if value.startswith("License ::")],
            "license_file_names": sorted({PurePosixPath(value.replace("\\", "/")).name for value in info.get_all("License-File", [])})}


def inventory(requirements: Path, profile: str | None = None) -> dict:
    contents = input_bytes(requirements)
    required = exact_pins(contents)
    if not required:
        raise ValueError("inventory_requires_nonempty_exact_package_pins")
    profile = select_profile(profile)
    required = profile_pins(contents, profile)
    packages = sorted((distribution_record(dist) for dist in metadata.distributions()), key=lambda row: canonical(row["name"]))
    actual = {canonical(row["name"]): row["version"] for row in packages}
    pins = []
    for name, expected in required.items():
        observed = actual.get(name)
        pins.append({"name": name, "expected": expected, "installed": observed, "match": observed == expected})
    check = subprocess.run([sys.executable, "-m", "pip", "check"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    passed = all(row["match"] for row in pins) and check.returncode == 0
    return {"state": "python_inventory_verified" if passed else "python_inventory_mismatch",
            "measured_at": datetime.now(timezone.utc).isoformat(),
            "python": platform.python_version(), "implementation": platform.python_implementation(),
            "machine": platform.machine(), "requirements_sha256": hashlib.sha256(contents).hexdigest(),
            "profile": profile, "profile_contract_sha256": profile_contract_sha256(profile),
            "required_pins": pins, "pip_check_exit_code": check.returncode,
            "packages": packages, "package_count": len(packages),
            "license_metadata_scope": "installed distribution declarations; review missing or nonstandard declarations separately"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requirements", type=Path, default=Path(__file__).with_name("requirements.txt"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--profile", choices=PROFILES)
    args = parser.parse_args()
    report = inventory(args.requirements, profile=args.profile)
    encoded = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(args.output, report)
    else:
        print(encoded, end="")
    return 0 if report["state"] == "python_inventory_verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())
