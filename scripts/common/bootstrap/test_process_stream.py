#!/usr/bin/env python3
"""Resource-stop process cleanup fixtures without package, model or DB execution.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: quiet/partial child output → resource exception → process-group cleanup.
Network, paid APIs and persistent services: 0.
"""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
import process_stream as stream


class ResourceStop(RuntimeError):
    pass


class MonitoredStreamTests(unittest.TestCase):
    def test_preflight_failure_prevents_child_creation(self):
        failure = ResourceStop("synthetic resource limit")
        with patch.object(stream.subprocess, "Popen", side_effect=AssertionError("must not spawn")):
            with self.assertRaises(ResourceStop) as caught:
                stream.stream_command([sys.executable, "-c", "pass"], lambda line: None,
                                      resource_check=lambda: (_ for _ in ()).throw(failure))
        self.assertIs(caught.exception, failure)

    def test_monitor_keeps_text_lines_and_final_partial_output(self):
        lines, checks = [], []
        result = stream.stream_command([sys.executable, "-c", "import sys; sys.stdout.buffer.write('첫째\\r\\nlast'.encode())"],
                                       lines.append, resource_check=lambda: checks.append(1))
        self.assertEqual(result, 0)
        self.assertEqual(lines, ["첫째\n", "last"])
        self.assertGreaterEqual(len(checks), 3)

    @unittest.skipUnless(os.name == "posix", "WSL/Linux process-group contract")
    def test_quiet_and_partial_output_children_stop_on_resource_failure(self):
        for partial in (False, True):
            with self.subTest(partial=partial), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                pid_file = root / "child.pid"
                script = root / "spawn.py"
                script.write_text(
                    "import pathlib, subprocess, sys, time\n"
                    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
                    "pathlib.Path(sys.argv[1]).write_text(str(child.pid))\n" +
                    ("sys.stdout.write('partial'); sys.stdout.flush()\n" if partial else "") +
                    "time.sleep(120)\n")
                failure = ResourceStop("synthetic capacity exhausted")
                original, processes = subprocess.Popen, []
                def launch(*args, **kwargs):
                    process = original(*args, **kwargs)
                    processes.append(process)
                    return process
                def check():
                    if pid_file.exists():
                        raise failure
                previous = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
                with patch.object(stream.subprocess, "Popen", side_effect=launch), self.assertRaises(ResourceStop) as caught:
                    stream.stream_command([sys.executable, str(script), str(pid_file)], lambda line: None,
                                          resource_check=check)
                self.assertIs(caught.exception, failure)
                self.assertIsNotNone(processes[0].returncode)
                state = Path("/proc") / pid_file.read_text() / "stat"
                if state.exists():
                    self.assertEqual(state.read_text().split(")", 1)[1].split()[0], "Z")
                self.assertEqual({sig: signal.getsignal(sig) for sig in previous}, previous)


if __name__ == "__main__":
    unittest.main()
