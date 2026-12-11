#!/usr/bin/env python3
"""Exercise the backup guide's actual stopped-container here-doc offline.

Spec: docs/common/process/internal_backup_guide.md §3.
Cycle: synthetic Docker inspect/log output → stop validation → storage identity.
LLM calls: 0. Network, Docker daemon and model access: 0.
"""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch


GUIDE = Path(__file__).resolve().parents[3] / "docs/common/process/internal_backup_guide.md"
STARTED = "2026-01-02T03:04:05.000000000Z"
CURRENT = "2026-01-02T03:05:00.000000000Z"
PREVIOUS = "2026-01-01T03:05:00.000000000Z"
SIGTERM = "SIGTERM received; starting graceful shutdown"


class BackupGuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        section = GUIDE.read_text(encoding="utf-8").split(
            "## 3. 정상 중단과 식별정보 기록\n", 1)[1].split("\n## 4.", 1)[0]
        blocks = re.findall(
            r"^PYTHONDONTWRITEBYTECODE=1 python3 -B - <<'PY'\n(.*?)^PY$",
            section, re.MULTILINE | re.DOTALL)
        if len(blocks) != 1:
            raise AssertionError("expected the guide's single storage-identity here-doc")
        cls.code = compile(blocks[0], str(GUIDE) + ":section-3", "exec")

    def run_backup(self, *, changes=None, logs=(), log_error=False, mount_type="volume", active=""):
        names = ("fixture-neo", "fixture-vector")
        containers = {}
        for name, target in zip(names, ("/data", "/qdrant/storage")):
            containers[name] = {
                "State": {"Running": False, "Paused": False, "Restarting": False,
                          "OOMKilled": False, "ExitCode": 0, "StartedAt": STARTED},
                "Mounts": [{"Destination": target, "Type": mount_type, "Name": name + "-volume"}],
                "Image": "sha256:" + name,
                "Config": {"Image": name + ":pinned", "User": "1000:1000"},
            }
        for name, values in (changes or {}).items():
            containers[name]["State"].update(values)
        calls = []

        def docker(argv, **kwargs):
            calls.append((list(argv), dict(kwargs)))
            self.assertEqual(argv[0], "docker")
            self.assertIs(kwargs.get("text"), True)
            if argv[1] == "inspect":
                return json.dumps([containers[argv[2]]])
            if argv[1:3] == ["image", "inspect"]:
                return json.dumps([{"RepoDigests": [argv[3] + "@sha256:fixture"]}])
            if argv[1] == "ps":
                return active
            if argv[1] == "info":
                return "fixture-daemon\n"
            if argv[1] == "logs":
                self.assertEqual(argv[2:6], ["--since", containers[argv[6]]["State"]["StartedAt"],
                                            "--tail", "40"])
                self.assertEqual(argv[6], "fixture-vector")
                if log_error:
                    raise subprocess.CalledProcessError(1, argv)
                recent = [line for timestamp, stream, line in logs if timestamp >= argv[3] and
                          (stream == "stdout" or kwargs.get("stderr") == subprocess.STDOUT)]
                return "\n".join(recent[-int(argv[5]):])
            self.fail("unexpected Docker command: " + repr(argv))

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            identity = root / "storage-identity.json"
            environment = {"NEO_CONTAINER": names[0], "QDRANT_CONTAINER": names[1],
                           "BACKUP_DIR": str(root)}
            with patch.dict(os.environ, environment, clear=True), \
                    patch.object(subprocess, "check_output", side_effect=docker), \
                    redirect_stdout(io.StringIO()):
                try:
                    exec(self.code, {"__name__": "__main__"})
                except BaseException:
                    self.assertFalse(identity.exists())
                    raise
            self.assertEqual(sorted(p.name for p in root.iterdir()), [identity.name])
            self.assertEqual(stat.S_IMODE(identity.stat().st_mode), 0o600)
            return json.loads(identity.read_text()), calls

    def test_zero_exits_preserve_storage_identity_without_reading_logs(self):
        identity, calls = self.run_backup()
        self.assertEqual(identity["daemon_id"], "fixture-daemon")
        self.assertEqual([r["target"] for r in identity["volumes"]], ["/data", "/qdrant/storage"])
        for record, name in zip(identity["volumes"], ("fixture-neo", "fixture-vector")):
            self.assertEqual(record, {"container": name, "volume": name + "-volume",
                                     "target": "/data" if name == "fixture-neo" else "/qdrant/storage",
                                     "image_reference": name + ":pinned", "image_id": "sha256:" + name,
                                     "repo_digests": ["sha256:" + name + "@sha256:fixture"],
                                     "configured_user": "1000:1000", "stopped_exit_code": 0})
        self.assertFalse(any(argv[1] == "logs" for argv, _ in calls))

    def test_current_qdrant_sigterm_from_either_stream_preserves_actual_143(self):
        for stream in ("stdout", "stderr"):
            with self.subTest(stream=stream):
                identity, calls = self.run_backup(
                    changes={"fixture-vector": {"ExitCode": 143}},
                    logs=[(CURRENT, stream, "\x1b[32mINFO\x1b[0m actix_server::server: " + SIGTERM)])
                self.assertEqual([r["stopped_exit_code"] for r in identity["volumes"]], [0, 143])
                log_calls = [(argv, kwargs) for argv, kwargs in calls if argv[1] == "logs"]
                self.assertEqual(len(log_calls), 1)
                self.assertEqual(log_calls[0][1].get("stderr"), subprocess.STDOUT)

    def test_unsafe_exit_or_running_state_is_rejected_even_with_sigterm_marker(self):
        cases = [("fixture-neo", {"ExitCode": 143}),
                 ("fixture-vector", {"ExitCode": 137}),
                 ("fixture-vector", {"ExitCode": 143, "OOMKilled": True}),
                 ("fixture-vector", {"ExitCode": 0, "OOMKilled": True})]
        cases += [("fixture-vector", {"ExitCode": 143, key: True})
                  for key in ("Running", "Paused", "Restarting")]
        for name, state in cases:
            with self.subTest(container=name, state=state), self.assertRaises(SystemExit):
                self.run_backup(changes={name: state}, logs=[(CURRENT, "stderr", SIGTERM)])

    def test_missing_old_or_inexact_sigterm_messages_are_rejected(self):
        cases = [[], [(PREVIOUS, "stderr", SIGTERM)],
                 [(CURRENT, "stderr", "SIGTERM received")],
                 [(CURRENT, "stderr", SIGTERM + " cancelled")],
                 [(CURRENT, "stderr", "not " + SIGTERM)]]
        for logs in cases:
            with self.subTest(logs=logs), self.assertRaises(SystemExit):
                self.run_backup(changes={"fixture-vector": {"ExitCode": 143}}, logs=logs)

    def test_bounded_log_window_requires_marker_in_recent_lines(self):
        for following_lines in (39, 40):
            with self.subTest(following_lines=following_lines):
                logs = [(CURRENT, "stderr", SIGTERM)] + [
                    (CURRENT, "stderr", "stopping worker " + str(index))
                    for index in range(following_lines)]
                if following_lines == 40:
                    with self.assertRaises(SystemExit):
                        self.run_backup(changes={"fixture-vector": {"ExitCode": 143}}, logs=logs)
                else:
                    identity, _ = self.run_backup(
                        changes={"fixture-vector": {"ExitCode": 143}}, logs=logs)
                    self.assertEqual(identity["volumes"][1]["stopped_exit_code"], 143)

    def test_missing_start_time_and_log_command_failure_are_rejected(self):
        for started in (None, "0001-01-01T00:00:00Z"):
            with self.subTest(started=started), self.assertRaises(SystemExit):
                self.run_backup(changes={"fixture-vector": {"ExitCode": 143, "StartedAt": started}},
                                logs=[(CURRENT, "stderr", SIGTERM)])
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_backup(changes={"fixture-vector": {"ExitCode": 143}}, log_error=True)

    def test_named_volume_and_exclusive_access_guards_remain(self):
        with self.assertRaisesRegex(SystemExit, "named volume"):
            self.run_backup(mount_type="bind")
        with self.assertRaisesRegex(SystemExit, "다른 실행 컨테이너"):
            self.run_backup(active="fixture-other-writer")


if __name__ == "__main__":
    unittest.main()
