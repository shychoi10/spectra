#!/usr/bin/env python3
"""Check install resources and persist one run's filesystem budget baselines.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: explicit run identity → local resource checks → inherited fixed baseline.
LLM calls: 0. Docker inspection reads daemon metadata and starts no service.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

from resource_budget import DiskBudget, ResourceBudgetError, existing_parent, read_policy, require_memory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.atomic_io import write_json_atomic

SCHEMA = 1


def inspect_docker_root(*, environ=None) -> tuple[Path | None, str | None]:
    """Return a readable local daemon root, keeping unavailable locations unknown."""
    environ = os.environ if environ is None else environ
    if not shutil.which("docker"):
        return None, "docker_command_unavailable"
    host = environ.get("DOCKER_HOST")
    try:
        if not host:
            result = subprocess.run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
                                    capture_output=True, text=True, timeout=10, env=environ)
            if result.returncode != 0:
                return None, "docker_context_unavailable"
            host = result.stdout.strip()
        if not host.startswith("unix://"):
            return None, "docker_storage_is_remote_or_unresolved"
        result = subprocess.run(["docker", "info", "--format", "{{.DockerRootDir}}"],
                                capture_output=True, text=True, timeout=10, env=environ)
        if result.returncode != 0 or not result.stdout.strip():
            return None, "docker_root_unavailable"
        root = Path(result.stdout.strip())
        if not root.is_absolute() or not root.is_dir():
            return None, "docker_root_not_readable"
        root.stat()
        return root, None
    except (OSError, subprocess.TimeoutExpired):
        return None, "docker_root_unavailable"


def collect_storage_paths(repo: Path, venv: Path, *, environ=None, extra_paths=(),
                          docker_root: Path | None = None, inspect_docker=True) -> dict:
    """Resolve installation storage without creating directories or scanning data."""
    environ = os.environ if environ is None else environ
    home = Path.home()
    cache = Path(environ.get("XDG_CACHE_HOME", str(home / ".cache"))).expanduser()
    hf_home = Path(environ.get("HF_HOME", str(cache / "huggingface"))).expanduser()
    hub = environ.get("HF_HUB_CACHE") or environ.get("HUGGINGFACE_HUB_CACHE") or str(hf_home / "hub")
    # On the supported Linux/WSL hosts the default is /tmp. tempfile.gettempdir
    # probes writability by creating a file, so path discovery uses no probe.
    temporary = next((environ[key] for key in ("TMPDIR", "TEMP", "TMP") if environ.get(key)), "/tmp")
    locations = {"repository": Path(repo), "virtual_environment": Path(venv),
                 "pip_cache": Path(environ.get("PIP_CACHE_DIR", str(cache / "pip"))).expanduser(),
                 "huggingface_home": hf_home, "huggingface_hub": Path(hub).expanduser(),
                 "temporary_files": Path(temporary).expanduser()}
    for index, path in enumerate(extra_paths):
        locations[f"additional_{index}"] = Path(path).expanduser()
    unknown = []
    if docker_root is not None:
        root = Path(docker_root).expanduser()
        try:
            if not root.is_dir():
                raise OSError("docker_root_not_readable")
            root.stat()
        except OSError:
            unknown.append("docker_root_not_readable")
        else:
            locations["docker_root"] = root
    elif inspect_docker:
        root, reason = inspect_docker_root(environ=environ)
        if root is None:
            unknown.append(reason)
        else:
            locations["docker_root"] = root
    else:
        unknown.append("docker_root_not_inspected")
    return {"paths": {key: str(path.resolve()) for key, path in locations.items()},
            "unknown_locations": unknown}


def _safe_state_path(path: Path) -> Path:
    path = Path(path).absolute()
    for current in (path, *path.parents):
        if current.is_symlink():
            raise ValueError("resource_checkpoint_symlink_refused")
    return path


def _read_checkpoint(path: Path, contract: dict) -> dict | None:
    if not path.exists():
        return None
    state = json.loads(path.read_text())
    if not isinstance(state, dict) or set(state) != {"schema", "contract", "baselines"}:
        raise ValueError("resource_checkpoint_schema_invalid")
    if state["schema"] != SCHEMA or state["contract"] != contract:
        raise ValueError("resource_checkpoint_contract_changed")
    if not state["baselines"]:
        raise ValueError("resource_checkpoint_baseline_missing")
    # The constructor validates every filesystem identity, probe path and byte count.
    DiskBudget(baselines=state["baselines"])
    return state


def preflight(*, repo: Path, venv: Path, state_path: Path, run_key: str,
              environ=None, extra_paths=(), observed_paths=(), docker_root: Path | None = None,
              inspect_docker=True) -> dict:
    """Check observed reserves and preserve baselines across calls and resumes.

    The run key distinguishes smoke/work and the installation profile. Scope
    selection retains its own immutable runner contract. Future model, package
    and database peaks remain unmeasured here.
    """
    if not isinstance(run_key, str) or not run_key.strip():
        raise ValueError("resource_run_key_required")
    environ = os.environ if environ is None else environ
    policy = read_policy(environ)
    repo, venv = Path(repo).resolve(), Path(venv).resolve()
    state_path = _safe_state_path(state_path)
    storage = collect_storage_paths(repo, venv, environ=environ,
                                    extra_paths=(*extra_paths, state_path.parent),
                                    docker_root=docker_root, inspect_docker=inspect_docker)
    contract = {"repository": str(repo), "virtual_environment": str(venv), "run_key": run_key,
                "policy": {key: policy[key] for key in (
                    "minimum_free_bytes", "maximum_new_bytes", "minimum_available_bytes")},
                "storage_paths": storage["paths"]}
    # Docker can become readable after package setup. Keep its discovery out of
    # the fixed requested-path contract and add its filesystem to the baseline.
    contract["storage_paths"] = {key: value for key, value in storage["paths"].items() if key != "docker_root"}
    # A later smoke output location also extends the measured filesystems;
    # its execution identity is checked by the smoke runner itself.
    for index, path in enumerate(observed_paths):
        storage["paths"][f"observed_{index}"] = str(Path(path).expanduser().resolve())
    previous = _read_checkpoint(state_path, contract)
    inherited = policy["disk_baselines"]
    # A child may discover another filesystem while its parent shell still
    # exports the earlier baseline. Accept that unchanged subset and retain
    # every saved filesystem; inherited values cannot replace or add entries.
    if previous is not None and any(previous["baselines"].get(key) != value
                                    for key, value in inherited.items()):
        raise ValueError("resource_checkpoint_inherited_baseline_changed")
    budget = DiskBudget(minimum_free_bytes=policy["minimum_free_bytes"],
                        maximum_new_bytes=policy["maximum_new_bytes"],
                        baselines=previous["baselines"] if previous is not None else inherited)
    requests = [{"path": Path(value), "required_bytes": 0} for value in storage["paths"].values()]
    memory = require_memory(0, minimum_available_bytes=policy["minimum_available_bytes"])
    disk = budget.check(requests)
    proposed = {"schema": SCHEMA, "contract": contract, "baselines": budget.to_dict()["baselines"]}
    if previous != proposed:
        state_bytes = len((json.dumps(proposed, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode())
        stat = os.statvfs(existing_parent(state_path))
        unit = stat.f_frsize or stat.f_bsize
        requests.append({"path": state_path, "required_bytes": ((state_bytes + unit - 1) // unit) * unit})
        disk = budget.check(requests)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = _safe_state_path(state_path.with_name(state_path.name + ".lock"))
        descriptor = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, "a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            current = _read_checkpoint(state_path, contract)
            if current != previous:
                raise ValueError("resource_checkpoint_changed_during_preflight")
            write_json_atomic(state_path, proposed, mode=0o600, overwrite=previous is not None)
    exported = {"SPECTRA_DISK_BUDGET_BASELINE": json.dumps(proposed["baselines"], sort_keys=True, separators=(",", ":"))}
    return {"state": "resource_reserves_checked", "run_key": run_key, "checkpoint": str(state_path),
            "disk": disk, "memory": memory, "storage": storage,
            "expected_peak_bytes": None, "expected_peak_state": "unknown",
            "model_memory_required_bytes": None, "environment": exported}


def runtime_monitor(repo: Path, venv: Path, env: dict, *, extra_paths=()):
    """Return a cheap callback for a child sharing the fixed install budget.

    Daemon discovery belongs to preflight. Each callback checks the inherited
    filesystem baselines and local paths without repeated daemon requests.
    """
    policy = read_policy(env)
    storage = collect_storage_paths(repo, venv, environ=env, extra_paths=extra_paths, inspect_docker=False)
    budget = DiskBudget(minimum_free_bytes=policy['minimum_free_bytes'],
                        maximum_new_bytes=policy['maximum_new_bytes'],
                        baselines=policy['disk_baselines'])
    requests = [{'path': Path(path), 'required_bytes': 0}
                for path in storage['paths'].values()]

    def check():
        require_memory(0, minimum_available_bytes=policy['minimum_available_bytes'])
        return budget.check(requests)

    check()
    env['SPECTRA_DISK_BUDGET_BASELINE'] = json.dumps(budget.to_dict()['baselines'], sort_keys=True)
    return check


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--venv", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--run-key", required=True)
    parser.add_argument("--path", type=Path, action="append", default=[])
    parser.add_argument("--docker-root", type=Path)
    parser.add_argument("--no-docker-inspection", action="store_true")
    parser.add_argument("--export-shell", action="store_true", help="print shell-quoted baseline exports; diagnostics use stderr")
    parser.add_argument('--monitor-command', nargs=argparse.REMAINDER,
                        help='run one child with inherited disk and memory monitoring')
    args = parser.parse_args()
    if args.monitor_command == [] or args.monitor_command is not None and args.export_shell:
        parser.error('--monitor-command에는 실행 명령을 지정하고 --export-shell과 구분한다')
    try:
        report = preflight(repo=args.repo, venv=args.venv, state_path=args.state, run_key=args.run_key,
                           extra_paths=args.path, docker_root=args.docker_root,
                           inspect_docker=not args.no_docker_inspection)
    except (OSError, ValueError) as error:
        report = {"state": "resource_preflight_failed", "reason": str(error) if isinstance(error, ValueError) else type(error).__name__}
        if isinstance(error, ResourceBudgetError):
            report["resources"] = error.report
        print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
        return 1
    if args.monitor_command is not None:
        from bootstrap_runtime import Refused, lock_fds
        from process_stream import stream_command
        env = dict(os.environ, **report['environment'])
        try:
            monitor = runtime_monitor(args.repo, args.venv, env, extra_paths=args.path)
            def record(line):
                print(line, end='', flush=True)
            return stream_command(args.monitor_command, record, env=env, pass_fds=lock_fds(args.repo),
                                  resource_check=monitor)
        except (ResourceBudgetError, OSError, ValueError, Refused) as error:
            detail = str(error) if isinstance(error, (ValueError, Refused)) else type(error).__name__
            print('자원 감시 실행 중단: ' + detail, file=sys.stderr)
            return 1
    if args.export_shell:
        for key, value in report["environment"].items():
            print("export " + key + "=" + shlex.quote(value))
        summary = {"state": report["state"], "expected_peak_state": report["expected_peak_state"],
                   "unknown_locations": report["storage"]["unknown_locations"],
                   "memory_observation": report["memory"]["state"]}
        print(json.dumps(summary, ensure_ascii=False), file=sys.stderr)
    else:
        print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
