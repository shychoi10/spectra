#!/usr/bin/env python3
"""Gate completion and timeout reclaim synthetic descendants.

Spec: scripts/common/README.md integrity runner execution contract.
Ontology: one gate's process lifetime and inconclusive timeout status.
Cycle: offline integrity runner regression; no real gate or service is run.
"""
from contextlib import redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).with_name("run_all_integrity_checks.py")
spec = importlib.util.spec_from_file_location("integrity_process_fixture", SOURCE)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


@unittest.skipUnless(os.name == "posix", "WSL/Linux process group contract")
class GateProcessTests(unittest.TestCase):
    def stopped(self, pid):
        try:
            return Path(f"/proc/{pid}/stat").read_text().split(") ", 1)[1].split()[0] == "Z"
        except (FileNotFoundError, ProcessLookupError):
            return True

    def check_lifetime(self, finish):
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "child.pid"
            child = ("import os,time;"
                     f"open({str(marker)!r},'w').write(str(os.getpid()));"
                     "time.sleep(30)")
            parent = ("import subprocess,sys,time;from pathlib import Path;"
                      f"subprocess.Popen([sys.executable,'-B','-c',{child!r}],"
                      "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);"
                      f"p=Path({str(marker)!r});"
                      "exec('while not p.exists(): time.sleep(0.01)');"
                      + ("print('synthetic complete')" if finish else "time.sleep(30)"))
            try:
                with patch.dict(runner.TOOL_TIMEOUT_S, {"synthetic": 0.5}), \
                        patch.dict(os.environ, {"_SPECTRA_AGENT_CLEANUP_GRACE": "0.1"}), \
                        redirect_stdout(io.StringIO()):
                    result = runner.run_tool("synthetic", [sys.executable, "-B", "-c", parent], True)
                self.assertEqual(result[1], 0 if finish else 124)
                self.assertTrue(marker.is_file(), "child fixture must actually have started")
                pid = int(marker.read_text())
                deadline = time.monotonic() + 1
                while not self.stopped(pid) and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(self.stopped(pid), "gate descendant survived its returned result")
            finally:
                if marker.is_file():
                    try:
                        os.kill(int(marker.read_text()), signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def test_timeout_reclaims_descendants_and_stays_inconclusive(self):
        self.check_lifetime(False)

    def test_completed_gate_reclaims_detached_stdio_descendant(self):
        self.check_lifetime(True)


if __name__ == "__main__":
    unittest.main()
