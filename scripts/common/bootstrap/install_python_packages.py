#!/usr/bin/env python3
"""Install exact bootstrap packages, with a verified resumable wheel fallback.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: pinned pip install → bounded wheel fallback → offline install → pip check.
LLM calls: 0. Package installation requires --execute; default is a read-only plan.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

from bootstrap_runtime import bootstrap_lock, lock_fds
from bounded_download import validate_transfer_mode
from process_stream import stream_command
from resource_budget import DiskBudget, read_policy, require_memory
from python_profiles import (CPU_TORCH, PROFILE_MARKER, PROFILES, check_cpu_compatibility,
                             check_environment_profile, exact_pins as _exact_pins, profile_contract_sha256,
                             profile_identity, profile_requirements, select_profile)


def input_bytes(path: Path) -> bytes:
    before = path.stat()
    contents = path.read_bytes()
    after = path.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError("package_input_changed_while_reading")
    return contents


def atomic_private_write(path: Path, contents: bytes) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("package_receipt_or_input_symlink_refused")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".package-", delete=False) as stream:
            temporary = Path(stream.name)
            os.fchmod(stream.fileno(), 0o600)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        if path.is_symlink():
            raise ValueError("package_receipt_or_input_symlink_refused")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def exact_pins(requirements: Path | bytes) -> dict[str, str]:
    return _exact_pins(requirements if isinstance(requirements, bytes) else input_bytes(requirements))


def redacted_line(value: str) -> str:
    return re.sub(r"https?://[^\s\x1b]+", "<package-url>", value)


def wheel_transfer_mode(value: str | None = None) -> str:
    """Validate the wheel transfer policy before any installer side effects."""
    mode = value if value is not None else os.environ.get("SPECTRA_WHEEL_DOWNLOAD_MODE", "auto")
    return validate_transfer_mode(mode)


def command(argv: list[str], log: Path, root: Path, *, resource_check=None, resource_baselines=None) -> int:
    log.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as output:
        def record(line):
            safe = redacted_line(line)
            output.write(safe)
            output.flush()
            print(safe, end="", flush=True)
        child_env = None
        if resource_baselines is not None:
            child_env = os.environ.copy()
            child_env["SPECTRA_DISK_BUDGET_BASELINE"] = json.dumps(resource_baselines, sort_keys=True)
        return stream_command(argv, record, pass_fds=lock_fds(root), env=child_env,
                              resource_check=resource_check)


def package_resource_budget(paths: list[Path]):
    """Track package/temp/cache filesystems under the inherited operation budget."""
    policy = read_policy()
    disk = DiskBudget(minimum_free_bytes=policy["minimum_free_bytes"],
                      maximum_new_bytes=policy["maximum_new_bytes"], baselines=policy["disk_baselines"])
    targets = list(dict.fromkeys(paths))
    def check():
        report = disk.check([{"path": path, "required_bytes": 0} for path in targets])
        require_memory(0, minimum_available_bytes=policy["minimum_available_bytes"])
        return report
    return disk, check


def wheel_unpacked_payload_bytes(report: Path, wheelhouse: Path, profile: str) -> int | None:
    """Read known wheel payload sizes; pip's generated metadata is checked live."""
    if not report.is_file():
        return None
    from prefetch_python_wheels import wheel_rows
    rows = wheel_rows(json.loads(input_bytes(report)), wheelhouse, profile)
    total = 0
    for row in rows:
        path = wheelhouse / row["filename"]
        if path.is_symlink():
            raise ValueError("package_wheelhouse_symlink_refused")
        with zipfile.ZipFile(path) as wheel:
            total += sum(member.file_size for member in wheel.infolist())
    return total


def install_packages(requirements: Path, cache_root: Path, *, mode: str = "auto",
                     constraints: Path | None = None, wheelhouse: Path | None = None,
                     root: Path | None = None, runner=None, profile: str = "gpu",
                     environment: Path | None = None, transfer_mode: str | None = None) -> dict:
    if mode not in {"auto", "bounded", "pip"}:
        raise ValueError("unsupported_package_download_mode")
    transfer_mode = wheel_transfer_mode(transfer_mode)
    requirements_contents = input_bytes(requirements)
    constraints_contents = input_bytes(constraints) if constraints else None
    pins = exact_pins(requirements_contents)
    if not {"requests", "filelock"} <= pins.keys():
        raise ValueError("thin_bootstrap_dependencies_must_be_exact_requirement_pins")
    online_requirements = profile_requirements(requirements_contents, profile, online=True)
    offline_requirements = profile_requirements(requirements_contents, profile, online=False)
    if profile == "cpu":
        check_cpu_compatibility()
    if environment is not None:
        check_environment_profile(profile, environment, require_venv=True)
    root = root or Path(__file__).resolve().parents[3]
    runner = runner or command
    req_sha = hashlib.sha256(requirements_contents).hexdigest()
    constraint_sha = hashlib.sha256(constraints_contents).hexdigest() if constraints else None
    profile_sha = profile_contract_sha256(profile)
    key = hashlib.sha256((req_sha + (constraint_sha or "") +
                          (":cpu:" + profile_sha if profile == "cpu" else "")).encode()).hexdigest()
    work = cache_root / key
    if work.is_symlink() or cache_root.is_symlink():
        raise ValueError("package_download_cache_symlink_refused")
    wheelhouse = wheelhouse or cache_root / ("wheels-cpu" if profile == "cpu" else "wheels")
    if wheelhouse.is_symlink():
        raise ValueError("package_wheelhouse_symlink_refused")
    pip_cache = Path(os.environ.get("PIP_CACHE_DIR") or
                     str(Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "pip")).expanduser()
    temporary_root = Path(next((os.environ[key] for key in ("TMPDIR", "TEMP", "TMP") if os.environ.get(key)),
                               tempfile.gettempdir())).expanduser()
    resource_paths = [cache_root, wheelhouse, environment or Path(sys.prefix), pip_cache, temporary_root]
    disk, check_resources = package_resource_budget(resource_paths)
    check_resources()
    work.mkdir(parents=True, exist_ok=True)
    report = work / "pip-resolution.json"
    if report.is_symlink():
        raise ValueError("package_resolution_report_symlink_refused")
    py, here = sys.executable, Path(__file__).parent
    frozen_requirements, frozen_constraints = work / "requirements.txt", work / "constraints.txt"
    frozen_offline = work / "requirements-offline.txt" if profile == "cpu" else frozen_requirements
    atomic_private_write(frozen_requirements, online_requirements)
    if profile == "cpu":
        atomic_private_write(frozen_offline, offline_requirements)
    if constraints_contents is not None:
        atomic_private_write(frozen_constraints, constraints_contents)
    constrain = ["-c", str(frozen_constraints)] if constraints else []
    steps = []
    def check_inputs():
        if input_bytes(requirements) != requirements_contents or (constraints is not None and input_bytes(constraints) != constraints_contents):
            raise ValueError("package_input_changed_during_install")
    def run(label, argv, *, allow_failure=False):
        check_inputs()
        check_resources()
        print(json.dumps({"step": label, "state": "running"}), flush=True)
        if runner is command:
            code = runner(argv, work / (label + ".log"), root, resource_check=check_resources,
                          resource_baselines=disk.to_dict()["baselines"])
        else:
            code = runner(argv, work / (label + ".log"), root)
        steps.append({"step": label, "exit_code": code})
        check_inputs()
        check_resources()
        if code and not allow_failure:
            raise ValueError("package_install_step_failed:" + label)
        return code
    direct_code = None
    if mode != "bounded" and not (profile == "cpu" and mode == "auto"):
        if profile == "cpu":
            disk.check([*({"path": path, "required_bytes": 0} for path in resource_paths),
                        {"path": temporary_root, "required_bytes": CPU_TORCH["bytes"]}])
        direct_code = run("pip-direct", [py, "-m", "pip", "install", "--quiet", *constrain,
                                         "-r", str(frozen_requirements)], allow_failure=mode == "auto")
    fallback = mode == "bounded" or direct_code != 0
    unpacked_payload_bytes = None
    if fallback:
        run("thin-bootstrap", [py, "-m", "pip", "install", "--quiet", *constrain,
                               "requests==" + pins["requests"], "filelock==" + pins["filelock"]])
        # Cache the pinned CPU wheel before pip resolves dependencies. The resolver
        # can then inspect its local metadata without another torch transfer.
        if profile == "cpu":
            run("cpu-wheel-prefetch", [py, str(here / "prefetch_python_wheels.py"), "--execute",
                                      "--profile", "cpu", "--cpu-torch-only", "--wheelhouse", str(wheelhouse),
                                      "--transfer-mode", transfer_mode,
                                      "--receipt", str(work / "cpu-torch-receipt.json")])
        resolve_source = ["--find-links", str(wheelhouse)] if profile == "cpu" else []
        run("pip-resolve", [py, "-m", "pip", "install", "--dry-run", "--ignore-installed",
                            "--report", str(report), *constrain, *resolve_source, "-r", str(frozen_offline)])
        run("wheel-prefetch", [py, str(here / "prefetch_python_wheels.py"), "--execute",
                               "--report", str(report), "--wheelhouse", str(wheelhouse),
                               "--transfer-mode", transfer_mode,
                               "--receipt", str(work / "wheelhouse-receipt.json"),
                               *(["--profile", "cpu"] if profile == "cpu" else [])])
        unpacked_payload_bytes = wheel_unpacked_payload_bytes(report, wheelhouse, profile)
        if unpacked_payload_bytes is not None:
            disk.check([*({"path": path, "required_bytes": 0} for path in resource_paths),
                        {"path": environment or Path(sys.prefix), "required_bytes": unpacked_payload_bytes}])
        run("pip-offline", [py, "-m", "pip", "install", "--no-index", "--find-links", str(wheelhouse),
                            *constrain, "-r", str(frozen_offline)])
    run("pip-check", [py, "-m", "pip", "check"])
    result = {"state": "python_packages_installed_pip_check_pass", "measured_at": datetime.now(timezone.utc).isoformat(),
              "requirements_sha256": req_sha, "constraints_sha256": constraint_sha, "mode": mode,
              "wheel_transfer_mode": transfer_mode,
              "profile": profile, "profile_contract_sha256": profile_sha,
              "effective_requirements_sha256": hashlib.sha256(online_requirements).hexdigest(),
              "bounded_wheel_path_used": fallback, "steps": steps, "tls_verification_disabled": False,
              "wheel_unpacked_payload_bytes": unpacked_payload_bytes,
              "resource_budget": disk.to_dict()}
    check_inputs()
    if environment is not None:
        check_environment_profile(profile, environment, require_venv=True)
        atomic_private_write(environment / PROFILE_MARKER, (json.dumps(profile_identity(profile)) + "\n").encode())
    atomic_private_write(work / "install-receipt.json", (json.dumps(result, indent=2) + "\n").encode())
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--requirements", type=Path, default=Path(__file__).with_name("requirements.txt"))
    parser.add_argument("--constraints", type=Path)
    parser.add_argument("--cache-root", type=Path)
    parser.add_argument("--wheelhouse", type=Path, help="explicit already-downloaded wheel directory; every file is rehashed")
    parser.add_argument("--profile", choices=PROFILES, help="CPU uses the pinned CPython 3.10 Linux x86_64 wheel in a separate venv")
    parser.add_argument("--mode", choices=("auto", "bounded", "pip"), default=os.environ.get("SPECTRA_PYTHON_DOWNLOAD_MODE", "auto"))
    parser.add_argument("--transfer-mode", choices=("auto", "range", "full"),
                        help="wheel prefetch policy (default: SPECTRA_WHEEL_DOWNLOAD_MODE or auto)")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    cache = args.cache_root or root / "logs/common/bootstrap/python-download"
    try:
        transfer_mode = wheel_transfer_mode(args.transfer_mode)
        profile = select_profile(args.profile)
        if not args.execute:
            requirements_contents = input_bytes(args.requirements)
            profile_requirements(requirements_contents, profile, online=True)
            print(json.dumps({"state": "dry_run", "mode": args.mode, "profile": profile,
                              "wheel_transfer_mode": transfer_mode,
                              "exact_pins": len(exact_pins(requirements_contents)),
                              "cpu_torch_bytes": CPU_TORCH["bytes"] if profile == "cpu" else None,
                              "phases": ["pip install or bounded fallback", "pip check"], "tls_verification_disabled": False}))
            return 0
        os.umask(0o077)
        with bootstrap_lock(root):
            result = install_packages(args.requirements, cache, mode=args.mode, constraints=args.constraints,
                                      wheelhouse=args.wheelhouse, root=root, profile=profile, environment=Path(sys.prefix),
                                      transfer_mode=transfer_mode)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        failure = {"state": "failed", "reason": redacted_line(str(error))}
        if hasattr(error, "report"):
            failure["resource_budget"] = error.report
        print(json.dumps(failure))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
