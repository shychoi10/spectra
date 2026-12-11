"""Exercise directory ownership and forbidden filename suffixes in temporary trees."""
from __future__ import annotations

import importlib.util
import ast
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import sys
import tarfile
import unittest
from unittest.mock import patch
import zipfile


SPEC = importlib.util.spec_from_file_location(
    "directory_policy_gate", Path(__file__).with_name("check_directory_policy.py"))
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)


class DirectoryPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root_patch = patch.object(gate, "PROJECT_ROOT", self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def agent_entrypoints(self):
        """Use the actual source-only templates without executing the exporter."""
        bootstrap = Path(__file__).resolve().parents[1] / "bootstrap"
        exporter = ast.parse((bootstrap / "prepare_internal_release.py").read_text(encoding="utf-8"))
        generator = next(node for node in exporter.body
                         if isinstance(node, ast.FunctionDef) and node.name == "generated_files")
        agent = next(node.value for node in generator.body if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == "agent" for target in node.targets))
        result = next(node.value for node in generator.body if isinstance(node, ast.Return))
        templates = {key.value: value for key, value in zip(result.keys, result.values)
                     if isinstance(key, ast.Constant) and key.value in {"AGENTS.md", "CLAUDE.md"}}
        self.assertEqual(set(templates), {"AGENTS.md", "CLAUDE.md"})
        self.assertIsInstance(templates["AGENTS.md"], ast.Name)
        self.assertEqual(templates["AGENTS.md"].id, "agent")
        rules = ast.parse((bootstrap / "check_source_only_git.py").read_text(encoding="utf-8"))
        root_files = next(node.value for node in rules.body if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "ROOT_FILES" for target in node.targets))
        self.assertIsInstance(root_files, ast.Set)
        constant_names = {target.id: node.value for node in rules.body
                          if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                          for target in node.targets if isinstance(target, ast.Name)}
        allowed_root_files = {ast.literal_eval(constant_names[item.id] if isinstance(item, ast.Name) else item)
                              for item in root_files.elts}
        self.assertLessEqual(set(templates), allowed_root_files)
        for name, content in (("AGENTS.md", ast.literal_eval(agent)),
                              ("CLAUDE.md", ast.literal_eval(templates["CLAUDE.md"]))):
            (self.root / name).write_text(content, encoding="utf-8")
        self.assertIn("@AGENTS.md", (self.root / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_tracked_distribution_agent_is_allowed_at_root_and_in_root_only_cli(self):
        self.agent_entrypoints()
        result = gate.subprocess.CompletedProcess([], 0, stdout=b"AGENTS.md\0CLAUDE.md\0")
        with patch.object(gate.subprocess, "run", return_value=result) as query:
            self.assertEqual(gate.check_repo_root_entries(), [])
            with patch.object(sys, "argv", ["gate", "--root-only"]), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(), 0)
        self.assertEqual(query.call_args.args[0], ["git", "-C", str(self.root), "ls-files", "-z"])
        self.assertTrue(query.call_args.kwargs["check"])

    def test_untracked_development_agent_is_allowed_as_an_instruction_file(self):
        self.agent_entrypoints()
        result = gate.subprocess.CompletedProcess([], 0, stdout=b"CLAUDE.md\0")
        with patch.object(gate.subprocess, "run", return_value=result):
            self.assertEqual(gate.check_repo_root_entries(), [])

    def test_agent_allowance_preserves_local_only_and_unknown_root_guards(self):
        self.agent_entrypoints()
        (self.root / ".env").write_text("synthetic local setting", encoding="utf-8")
        accidental = self.root / "AGENTS-copy.md"
        accidental.write_text("synthetic extra instructions", encoding="utf-8")
        result = gate.subprocess.CompletedProcess([], 0, stdout=b"AGENTS.md\0CLAUDE.md\0.env\0")
        with patch.object(gate.subprocess, "run", return_value=result):
            issues = gate.check_repo_root_entries()
            self.assertEqual(len(issues), 2)
            self.assertTrue(any("선언이 낡음" in issue and "'.env'" in issue for issue in issues))
            self.assertTrue(any("선언 밖" in issue and "AGENTS-copy.md" in issue for issue in issues))
        accidental.unlink()
        result = gate.subprocess.CompletedProcess([], 0, stdout=b"AGENTS.md\0CLAUDE.md\0")
        with patch.object(gate.subprocess, "run", return_value=result):
            self.assertEqual(gate.check_repo_root_entries(), [])

    def test_empty_readonly_runtime_placeholders_preserve_unknown_root_guard(self):
        for name in (".agents", ".codex", ".aws", ".unexpected"):
            entry = self.root / name
            entry.mkdir()
            entry.chmod(0o555)
            self.addCleanup(entry.chmod, 0o755)
        result = gate.subprocess.CompletedProcess([], 0, stdout=b"")
        with patch.object(gate.subprocess, "run", return_value=result):
            issues = gate.check_repo_root_entries()
        self.assertEqual(len(issues), 1)
        self.assertIn(".unexpected", issues[0])
        self.assertEqual(gate.check_empty_directories(), ["빈 디렉토리: .unexpected"])

    def test_runtime_names_do_not_allow_writable_or_populated_directories(self):
        for name in (".agents", ".codex", ".aws"):
            entry = self.root / name
            entry.mkdir()
        result = gate.subprocess.CompletedProcess([], 0, stdout=b"")
        with patch.object(gate.subprocess, "run", return_value=result):
            self.assertEqual(len(gate.check_repo_root_entries()), 3)
            for entry in self.root.iterdir():
                (entry / "unexpected.txt").write_text("synthetic", encoding="utf-8")
                entry.chmod(0o555)
                self.addCleanup(entry.chmod, 0o755)
            issues = gate.check_repo_root_entries()
        self.assertEqual(len(issues), 3)
        self.assertTrue(all("선언 밖" in issue for issue in issues))

    def test_runtime_names_do_not_allow_files_or_symlinks(self):
        (self.root / ".agents").write_text("synthetic", encoding="utf-8")
        (self.root / ".codex").symlink_to(self.root / ".agents")
        result = gate.subprocess.CompletedProcess([], 0, stdout=b"")
        with tempfile.TemporaryDirectory() as target_dir:
            target = Path(target_dir)
            target.chmod(0o555)
            try:
                (self.root / ".aws").symlink_to(target, target_is_directory=True)
                with patch.object(gate.subprocess, "run", return_value=result):
                    issues = gate.check_repo_root_entries()
            finally:
                target.chmod(0o755)
        self.assertEqual(len(issues), 3)
        self.assertTrue(all("선언 밖" in issue for issue in issues))

    def test_root_only_git_failure_is_not_success(self):
        self.agent_entrypoints()
        error = gate.subprocess.CalledProcessError(1, ["git", "ls-files"])
        with patch.object(gate.subprocess, "run", side_effect=error), \
                patch.object(sys, "argv", ["gate", "--root-only"]), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(gate.main(), 1)

    def test_invalid_naming_baseline_is_an_issue_instead_of_crashing_or_freezing_characters(self):
        baseline = self.root / "baseline.json"
        with patch.object(gate, "NAMING_BASELINE", baseline):
            for raw in (b'[]', b'{"frozen":[[]]}', b'{"frozen":"docs/not_snake"}',
                        b'{"frozen":[null]}', b'{}', b'\xff'):
                baseline.write_bytes(raw)
                with self.subTest(raw=raw):
                    names, error = gate._load_naming_baseline()
                    self.assertEqual(names, set())
                    self.assertTrue(error)
            baseline.write_text('{"frozen":["docs/not_snake"]}')
            self.assertEqual(gate._load_naming_baseline(), ({"docs/not_snake"}, None))

    def test_discovery_errors_do_not_shrink_freeze_population_and_retry(self):
        blocked = self.root / "docs" / "blocked"
        (blocked / "bad_name").mkdir(parents=True)
        baseline = self.root / "baseline.json"
        baseline.write_bytes(b"old baseline")
        original = gate.os.scandir
        for error in (PermissionError, KeyboardInterrupt):
            attempts = []
            def fail(path):
                if Path(path) == blocked:
                    attempts.append(path)
                    raise error("synthetic directory denial")
                return original(path)
            with self.subTest(error=error.__name__), patch.object(gate, "NAMING_BASELINE", baseline), \
                    patch.object(gate.os, "scandir", side_effect=fail), \
                    patch.object(sys, "argv", ["gate", "--freeze"]), \
                    contextlib.redirect_stderr(io.StringIO()):
                if error is KeyboardInterrupt:
                    with self.assertRaises(KeyboardInterrupt):
                        gate.main()
                else:
                    self.assertEqual(gate.main(), 1)
                self.assertTrue(attempts)
                self.assertEqual(baseline.read_bytes(), b"old baseline")
        with patch.object(gate, "NAMING_BASELINE", baseline), \
                patch.object(sys, "argv", ["gate", "--freeze"]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(), 0)
        self.assertEqual(json.loads(baseline.read_text())["frozen"], ["docs/blocked/bad_name"])

    def test_markdown_read_failures_and_anchor_links_are_observed(self):
        path = self.root / "docs" / "page.md"
        path.parent.mkdir()
        path.write_text("[missing](absent.md#section)\n[web](https://example.test/page.md#section)")
        self.assertEqual(gate.check_broken_links(["docs"]), ["깨진 link: docs/page.md -> absent.md"])
        target = path.parent / "absent.md"
        target.touch()
        self.assertEqual(gate.check_broken_links(["docs"]), [])
        path.write_bytes(b"\xff")
        with self.assertRaises(UnicodeError):
            gate.check_broken_links(["docs"])
        path.write_text("[valid](absent.md#section)")
        original = Path.read_text
        for error in (PermissionError, KeyboardInterrupt):
            def fail(file, *args, **kwargs):
                if file == path:
                    raise error("synthetic markdown read")
                return original(file, *args, **kwargs)
            with patch.object(Path, "read_text", fail), self.assertRaises(error):
                gate.check_broken_links(["docs"])
        self.assertEqual(gate.check_broken_links(["docs"]), [])

        # Execute the actual CLI error boundary with unrelated observations
        # replaced by empty synthetic results, never production research logs.
        with contextlib.ExitStack() as stack:
            for name in ("check_versioned_files", "check_archive_directories", "check_empty_directories",
                         "check_directory_naming", "check_spec_naming_consistency", "check_functional_axis",
                         "check_repo_root_entries"):
                stack.enter_context(patch.object(gate, name, return_value=[]))
            for name in ("completed_command_filename_roles", "archived_original_filename_roles",
                         "case_record_filename_roles", "python_reader_filename_roles", "retained_event_filename_roles",
                         "retained_producer_filename_roles", "reconstructed_coordinate_filename_roles", "current_producer_output_filename_roles",
                         "fixed_python_input_filename_roles", "completed_verifier_input_filename_roles"):
                stack.enter_context(patch.object(gate, name, return_value={}))
            stack.enter_context(patch.object(gate, "verify_frozen_sources", return_value=(set(), [])))
            stack.enter_context(patch.object(gate, "historical_artifact_bindings", return_value=({}, {}, [])))
            stack.enter_context(patch.object(sys, "argv", ["gate"]))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            self.assertEqual(gate.main(), 0)
            path.write_bytes(b"\xff")
            self.assertEqual(gate.main(), 1)
            path.write_text("[valid](absent.md#section)")
            self.assertEqual(gate.main(), 0)

    def test_repository_asset_exclusion_does_not_hide_same_named_docs_child(self):
        (self.root / "data" / "ignored_name").mkdir(parents=True)
        (self.root / "docs" / "data" / "checked_name").mkdir(parents=True)
        self.assertEqual(gate.scan_directory_naming(), ["docs/data/checked_name"])

    def test_atomic_freeze_preserves_bytes_cleans_temps_and_retries(self):
        import atomic_io
        baseline = self.root / "baseline.json"
        factory = atomic_io.tempfile.NamedTemporaryFile
        for existing in (False, True):
            for stage in ("partial_write", "fsync", "replace"):
                for error in (OSError, KeyboardInterrupt):
                    baseline.unlink(missing_ok=True)
                    if existing:
                        baseline.write_bytes(b"old baseline")
                    def partial(*args, **kwargs):
                        stream = factory(*args, **kwargs)
                        write = stream.write
                        def fail(text):
                            write(text[:3])
                            stream.flush()
                            raise error("synthetic partial write")
                        stream.write = fail
                        return stream
                    with self.subTest(existing=existing, stage=stage, error=error.__name__), \
                            patch.object(gate, "NAMING_BASELINE", baseline), \
                            patch.object(gate, "scan_directory_naming", return_value=["docs/bad_name"]), \
                            patch.object(sys, "argv", ["gate", "--freeze"]), \
                            contextlib.redirect_stderr(io.StringIO()), \
                            contextlib.ExitStack() as stack:
                        if stage == "partial_write":
                            stack.enter_context(patch.object(atomic_io.tempfile, "NamedTemporaryFile", partial))
                        else:
                            stack.enter_context(patch.object(atomic_io.os, stage, side_effect=error("synthetic atomic failure")))
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                gate.main()
                        else:
                            self.assertEqual(gate.main(), 1)
                        self.assertEqual(baseline.read_bytes() if baseline.exists() else None,
                                         b"old baseline" if existing else None)
                    self.assertEqual(list(self.root.glob(".baseline.json.*.tmp")), [])
                    with patch.object(gate, "NAMING_BASELINE", baseline), \
                            patch.object(gate, "scan_directory_naming", return_value=["docs/bad_name"]), \
                            patch.object(sys, "argv", ["gate", "--freeze"]), \
                            contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(gate.main(), 0)
                    self.assertEqual(json.loads(baseline.read_text())["frozen"], ["docs/bad_name"])

    def standard_pdf(self, name, title=None):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
        path = self.root / "docs" / name
        path.parent.mkdir(exist_ok=True)
        writer = PdfWriter()
        page = writer.add_blank_page(width=600, height=800)
        if title is not None:
            font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                     NameObject("/Subtype"): NameObject("/Type1"),
                                     NameObject("/BaseFont"): NameObject("/Helvetica")})
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
            stream = DecodedStreamObject()
            escaped = title.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            stream.set_data(f"BT /F1 10 Tf 20 750 Td ({escaped}) Tj ET".encode("ascii"))
            page.replace_contents(stream)
        with path.open("wb") as handle:
            writer.write(handle)
        return path

    def write(self, name, value):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
        return path

    def pin(self, path):
        raw = path.read_bytes()
        return {"path": path.relative_to(self.root).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}

    def guard(self, command, code=1):
        directory = "logs/publication/paper/ongoing/study/jobs/native"
        child = {"command": command, "child_dispatched": True, "state": "CHILD_EXITED", "child_exit_code": code,
                 "started_utc": "2020-01-01T00:00:01+00:00", "finished_utc": "2020-01-01T00:00:02+00:00"}
        source = self.write(directory + "/job/result.json", child)
        launch = {"command": command, "unit": "native-observer", "started_utc": "2020-01-01T00:00:00+00:00"}
        bridge = {**launch, "guard_parent_dispatched": True, "returncode": code,
                  "guard_result": self.pin(source), "finished_utc": "2020-01-01T00:00:03+00:00"}
        self.write(directory + "/launch.json", launch)
        self.write(directory + "/bridge-result.json", bridge)
        return directory, launch, bridge, child

    def test_completed_entrypoint_is_named_independently_of_success(self):
        target = self.write("logs/publication/paper/ongoing/study/producer_v2.py", b"# retained original\n")
        name = target.relative_to(self.root).as_posix()
        for code in (0, 1):
            with self.subTest(exit_code=code):
                self.guard(["/usr/bin/env", "EXAMPLE=1", "python3", "-B", name], code)
                self.assertEqual(set(gate.completed_command_filename_roles(self.root, {name})), {name})
        # This role authenticates the program coordinate, not its source bytes.
        target.write_bytes(b"# changed current bytes\n")
        self.assertEqual(set(gate.completed_command_filename_roles(self.root, {name})), {name})

    def test_guard_disagreement_and_nonprogram_arguments_remain_violations(self):
        target = self.write("logs/publication/paper/ongoing/study/producer_v2.py", b"original")
        other = self.write("logs/publication/paper/ongoing/study/other.py", b"other")
        name = target.relative_to(self.root).as_posix()
        commands = [["echo", "python3", name], ["python3", "-c", name], ["python3", "-m", name],
                    ["python3", str(other), "python3", name], ["sh", "-c", "python3 " + name]]
        for command in commands:
            with self.subTest(command=command):
                self.guard(command)
                self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})
        changes = {"command": ["python3", str(other)], "unit": "other", "returncode": True,
                   "guard_parent_dispatched": False, "finished_utc": "2020-02-30T00:00:00+00:00"}
        for key, changed in changes.items():
            directory, launch, bridge, child = self.guard(["python3", name])
            bridge[key] = changed
            self.write(directory + "/bridge-result.json", bridge)
            with self.subTest(changed=key):
                self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})
        directory, launch, bridge, child = self.guard(["python3", name])
        self.write(directory + "/job/result.json", {**child, "child_exit_code": 0})
        self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})
        directory, launch, bridge, child = self.guard(["python3", name])
        source = self.root / directory / "job/result.json"
        source.unlink()
        source.symlink_to(target)
        bridge["guard_result"] = self.pin(target)
        self.write(directory + "/bridge-result.json", bridge)
        self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})

    def test_native_terminal_result_has_closed_completed_observation_schema(self):
        target = self.write("logs/publication/paper/ongoing/study/producer_v2.py", b"original")
        name = target.relative_to(self.root).as_posix()
        record = {"started_utc": "2020-01-01T00:00:00+00:00", "finished_utc": "2020-01-01T00:00:02+00:00",
                  "command": ["python3", name], "child_dispatched": True, "state": "CHILD_EXITED", "child_exit_code": 1,
                  "child_pid": 15, "semantic_evaluation": "not_performed_by_resource_guard", "elapsed_seconds": 2.0,
                  "last_sample": {"observed_utc": "2020-01-01T00:00:01+00:00"}}
        source = "logs/publication/paper/ongoing/study/native/result.json"
        self.write(source, record)
        self.assertEqual(set(gate.completed_command_filename_roles(self.root, {name})), {name})
        for patch_value in ({"state": "PLANNED"}, {"child_pid": True}, {"elapsed_seconds": -1},
                            {"child_dispatched": False}, {"current_command": record["command"]},
                            {"last_sample": {"observed_utc": "2019-01-01T00:00:00+00:00"}},
                            {"finished_utc": "2999-01-01T00:00:02+00:00"}):
            self.write(source, {**record, **patch_value})
            with self.subTest(patch=patch_value):
                self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})

    def test_archive_role_requires_current_owner_citation_full_coordinate_and_bytes(self):
        member = "scripts/publication/paper/ongoing/study/producer_v2.py"
        name = "logs/publication/paper/ongoing/study/checkpoint/files/" + member
        target = self.write(name, b"original")
        archive = self.root / "logs/publication/paper/ongoing/study/history/source.zip"
        archive.parent.mkdir(parents=True)
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr(member, b"original")
        readme = self.write("docs/publication/paper/ongoing/study/README.md", b"Original code: `history/source.zip`.\n")
        self.assertEqual(set(gate.archived_original_filename_roles(self.root, {name})), {name})
        sibling = self.write("logs/publication/paper/ongoing/study/checkpoint/producer_v2.py", b"original")
        backup = self.write(name + ".bak", b"original")
        self.assertEqual(gate.archived_original_filename_roles(self.root, {sibling.relative_to(self.root).as_posix(),
                                                                              backup.relative_to(self.root).as_posix()}), {})
        target.write_bytes(b"changed")
        self.assertEqual(gate.archived_original_filename_roles(self.root, {name}), {})
        target.write_bytes(b"original")
        readme.write_bytes(b"No archive citation.\n")
        self.assertEqual(gate.archived_original_filename_roles(self.root, {name}), {})
        readme.write_bytes(b"`history/source.zip`\n")
        with zipfile.ZipFile(archive, "w") as handle:
            handle.writestr(member, b"original")
            handle.writestr(member, b"original")
        self.assertEqual(gate.archived_original_filename_roles(self.root, {name}), {})

    def test_current_case_citations_do_not_grant_roles_to_metadata_neighbors(self):
        target = self.write("logs/capability/answer/worker/candidate_v2.md", b"candidate")
        name = target.relative_to(self.root).as_posix()
        source = "docs/capability/answer/cases/team/case/retrieval_log.json"
        answer = self.write("docs/capability/answer/cases/team/case/01_spectra_answer.md", b"installed")
        pin = self.pin(target)
        self.write(source, {"case": "example", "exact_candidate_binding": pin})
        self.assertEqual(set(gate.case_record_filename_roles(self.root, {name})), {name})
        for section, value in (("metadata", pin), ("independent_reviews", {"unknown": pin}),
                               ("independent_reviews", {"current_command": {"bindings": [pin]}}),
                               ("independent_reviews", {"planned": {"bindings": [pin]}}),
                               ("exact_candidate_binding", {**pin, "sha256": "0" * 64})):
            self.write(source, {"case": "example", section: value})
            with self.subTest(section=section, value=value):
                self.assertEqual(gate.case_record_filename_roles(self.root, {name}), {})
        receipt = self.write("logs/capability/answer/worker/review.json", {"inputs": [pin]})
        self.write(source, {"case": "example", "independent_reviews": {"reviewer": {"receipts": [
            {"binding": self.pin(receipt), "record": {"inputs": [pin]}}]}}})
        self.assertEqual(set(gate.case_record_filename_roles(self.root, {name})), {name})
        receipt.write_bytes(b"{}")
        self.assertEqual(gate.case_record_filename_roles(self.root, {name}), {})
        self.write(source, {"case": "example", "exact_candidate_binding": pin})
        answer.unlink()
        self.assertEqual(gate.case_record_filename_roles(self.root, {name}), {})

    def test_candidate_identity_sidecar_uses_cited_current_candidate(self):
        target = self.write("logs/capability/answer/worker/candidate_v2.md", b"candidate")
        name = target.relative_to(self.root).as_posix()
        pin = self.pin(target)
        self.write("docs/capability/answer/cases/team/case/01_spectra_answer.md", b"installed")
        self.write("docs/capability/answer/cases/team/case/retrieval_log.json", {"case": "example", "exact_candidate_binding": pin})
        sidecar = self.write("logs/capability/answer/worker/candidate_binding_v2.json", {**pin, "read_status": "pending semantic read"})
        side = sidecar.relative_to(self.root).as_posix()
        self.assertEqual(set(gate.case_record_filename_roles(self.root, {name, side})), {name, side})
        self.assertEqual(gate.case_record_filename_roles(self.root, {side}), {})
        sidecar.write_text(json.dumps({**pin, "current_command": "run producer"}))
        self.assertEqual(set(gate.case_record_filename_roles(self.root, {name, side})), {name})

    def test_completed_retrieval_input_requires_current_case_citation_and_byte_join(self):
        question = self.write("logs/capability/answer/worker/question.txt", b"question")
        probes = self.write("logs/capability/answer/worker/probes_intake_v2.json", {"queries": ["example"]})
        name = probes.relative_to(self.root).as_posix()
        fields = {"completed_at": "2020-01-01T00:00:00+00:00", "question_sha256": self.pin(question)["sha256"],
                  "probes_sha256": self.pin(probes)["sha256"], "probes": name, "question_file": str(question),
                  "service": "http://127.0.0.1", "driver_hashes": {}, "probe_count": 1, "fetched_count": 1,
                  "missing_count": 0, "gpu_receipt_count": 0, "neo4j_preflight": "preflight.json",
                  "toc_sweep": "toc.json", "toc_scope": [], "note": "record"}
        manifest = self.write("logs/capability/answer/worker/intake/run_manifest.json", fields)
        source = "docs/capability/answer/cases/team/case/retrieval_log.json"
        self.write("docs/capability/answer/cases/team/case/01_spectra_answer.md", b"installed")
        def link():
            self.write(source, {"case": "example", "raw_corpus_manifest": {"raw_metadata_refs": [self.pin(manifest)]}})
        link()
        self.assertEqual(set(gate.case_record_filename_roles(self.root, {name})), {name})
        for mutation in ({"probes_sha256": "0" * 64}, {"probe_count": True}, {"current_command": "run"},
                         {"completed_at": "2020-02-30T00:00:00+00:00"}, {"completed_at": "2999-01-01T00:00:00+00:00"}):
            self.write(str(manifest.relative_to(self.root)), {**fields, **mutation})
            link()
            with self.subTest(mutation=mutation):
                self.assertEqual(gate.case_record_filename_roles(self.root, {name}), {})

    def test_preserved_failure_snapshot_does_not_borrow_advanced_source_bytes(self):
        original = self.write("logs/capability/answer/worker/trail_final.md", b"new current")
        saved = self.write("logs/capability/answer/worker/first-failure/trail_final.md", b"first failure")
        old = saved.relative_to(self.root).as_posix()
        current = original.relative_to(self.root).as_posix()
        receipt = self.write("logs/capability/answer/worker/first-failure/preservation_receipt.json", {
            "at": "2020-01-01T00:00:00+00:00", "reason": "actual failure preserved", "moves": [],
            "scratch_snapshots": [{"source": current, "preserved": old, "sha256": self.pin(saved)["sha256"]}]})
        self.write("docs/capability/answer/cases/team/case/01_spectra_answer.md", b"installed")
        self.write("docs/capability/answer/cases/team/case/retrieval_log.json", {
            "case": "example", "regenerations": [{"previous_142_body_artifacts": self.pin(receipt)}]})
        self.assertEqual(set(gate.case_record_filename_roles(self.root, {old, current})), {old})
        saved.write_bytes(b"changed")
        self.assertEqual(gate.case_record_filename_roles(self.root, {old, current}), {})

    def test_first_failure_event_is_closed_and_does_not_authorize_neighbors(self):
        before = self.write("logs/publication/paper/ongoing/study/summary_final.py", b"first failing source")
        after = self.write("logs/publication/paper/ongoing/study/summary02.py", b"corrected")
        name = before.relative_to(self.root).as_posix()
        fields = {"schema": "saved_only_report_finite_bookkeeping_fix_v1", "failed_original": self.pin(before),
                  "original_exit_code": 1, "original_exception": "KeyError", "successor": self.pin(after),
                  "diff": "source diff", "semantic_labels_or_original_inputs_changed": False, "model_calls": 0}
        source = "logs/publication/paper/ongoing/study/first-failure.json"
        self.write(source, fields)
        self.assertEqual(set(gate.retained_event_filename_roles(self.root, {name})), {name})
        for mutation in ({"original_exit_code": True}, {"original_exit_code": 0}, {"model_calls": True},
                         {"planned": True}, {"failed_original": {**self.pin(before), "sha256": "0" * 64}}):
            self.write(source, {**fields, **mutation})
            with self.subTest(mutation=mutation):
                self.assertEqual(gate.retained_event_filename_roles(self.root, {name}), {})
        self.write(source, {"unknown": fields})
        self.assertEqual(gate.retained_event_filename_roles(self.root, {name}), {})

    def test_record_prefilter_preserves_cross_buffer_names_and_large_negative_records(self):
        needle = "retained_판본_v2.py".encode()
        source = self.root / "record.json"
        for start in (0, 64 * 1024 - 1, 64 * 1024 - len(needle) + 1, 128 * 1024 - 1):
            with self.subTest(start=start):
                raw = b"x" * start + needle + b"x" * (128 * 1024)
                source.write_bytes(raw)
                for needles in ({needle}, {b"neighbor.py", needle}):
                    self.assertEqual(gate._record_mentions(source, needles), any(n in raw for n in needles))
        source.write_bytes(b"x" * (256 * 1024))
        self.assertFalse(gate._record_mentions(source, {needle}))
        self.assertFalse(gate._record_mentions(source, set()))
        source.write_bytes(b"")
        self.assertFalse(gate._record_mentions(source, {needle}))

    def test_preserved_unexecuted_candidate_is_a_role_and_never_an_execution_claim(self):
        target = self.write("logs/publication/paper/ongoing/study/construction/producer_v2.py", b"unexecuted")
        name = target.relative_to(self.root).as_posix()
        review = self.write("logs/publication/paper/ongoing/study/root-review.json", {"finding": "unused candidate"})
        row = {"original": {**self.pin(target), "path": "scripts/publication/paper/ongoing/study/producer_v2.py"},
               "copy": self.pin(target)}
        fields = {"schema": "downstream_unused_source_join_candidate_preservation_v1", "state": "PRESERVED_UNEXECUTED_CANDIDATES",
                  "created_utc": "2020-01-01T00:00:00+00:00", "reason": "unused after blocker", "root_review": self.pin(review),
                  "files": [row], "model_calls": 0, "guard_calls": 0, "preparation_reservations": 0}
        source = "logs/publication/paper/ongoing/study/construction/preservation.json"
        self.write(source, fields)
        self.assertEqual(set(gate.retained_event_filename_roles(self.root, {name})), {name})
        for mutation in ({"state": "PLANNED"}, {"guard_calls": 1}, {"future": True},
                         {"files": [{**row, "original": {**row["original"], "bytes": 999}}]}):
            self.write(source, {**fields, **mutation})
            with self.subTest(mutation=mutation):
                self.assertEqual(gate.retained_event_filename_roles(self.root, {name}), {})
        self.write(source, fields)
        review.write_bytes(b"changed root review")
        self.assertEqual(gate.retained_event_filename_roles(self.root, {name}), {})

    def test_revision_snapshot_names_require_exact_current_bytes_not_retired_archive(self):
        base = "logs/publication/paper/ongoing/study"
        target = self.write(base + "/review/verify_final.py", b"retained source")
        name = target.relative_to(self.root).as_posix()
        archive = {"path": base + "/review/snapshot.tar.gz", "bytes": 123, "sha256": "1" * 64}
        pin = self.pin(target)
        record = {"schema": "KDD_INTERNAL_FIRST_REVIEW_REVISION_SNAPSHOT", "series_id": "study",
                  "created_utc": "2020-01-01T00:00:00+00:00", "verdict": {"label": "Weak accept"},
                  "review": {**archive, "path": base + "/review/review.json"},
                  "paper": {**archive, "path": base + "/review/main.pdf"},
                  "contract": {**archive, "path": base + "/criteria/contract.json"}, "archive": archive,
                  "files": {name: {key: pin[key] for key in ("sha256", "bytes")}}, "excluded_files": {},
                  "historical_dependencies": {"earlier": {"archive": archive}},
                  "legacy_registry_unchanged": True, "legacy_rubric_unchanged": True,
                  "milestone_registration": "Separate action", "review_type": "First internal review",
                  "scope": "Named current science and review sources"}
        source = base + "/review/snapshot-manifest.json"
        self.write(source, record)
        self.assertFalse((self.root / archive["path"]).exists())
        self.assertEqual(set(gate.retained_event_filename_roles(self.root, {name})), {name})
        mutations = [
            {"schema": "UNKNOWN_SNAPSHOT"}, {"created_utc": "2999-01-01T00:00:00+00:00"},
            {"current_command": ["python3", name]}, {"legacy_registry_unchanged": 1},
            {"files": {name: {"sha256": "0" * 64, "bytes": pin["bytes"]}}},
            {"files": {name: {"sha256": pin["sha256"], "bytes": True}}},
            {"files": {name: {"sha256": pin["sha256"], "bytes": pin["bytes"] + 1}}},
            {"files": {name: {**pin, "current_command": "run"}}},
            {"files": {"../" + name: {"sha256": pin["sha256"], "bytes": pin["bytes"]}}},
            {"files": {}, "excluded_files": record["files"]},
            {"archive": {**archive, "path": "logs/publication/paper/ongoing/other/snapshot.tar.gz"}},
            {"archive": {**archive, "sha256": "not-a-digest"}},
        ]
        for mutation in mutations:
            self.write(source, {**record, **mutation})
            with self.subTest(mutation=mutation):
                self.assertEqual(gate.retained_event_filename_roles(self.root, {name}), {})
        self.write(source, {"unknown": record})
        self.assertEqual(gate.retained_event_filename_roles(self.root, {name}), {})
        self.write(source, record)
        other = self.write(base + "/review/neighbor_final.py", target.read_bytes())
        backup = self.write(name + ".bak", target.read_bytes())
        self.assertEqual(gate.retained_event_filename_roles(self.root, {
            other.relative_to(self.root).as_posix(), backup.relative_to(self.root).as_posix()}), {})
        target.write_bytes(b"changed source")
        self.assertEqual(gate.retained_event_filename_roles(self.root, {name}), {})

    def test_retained_executed_copy_requires_matching_source_and_guard(self):
        base = "logs/publication/paper/ongoing/study"
        original = self.write(base + "/original/render_final.py", b"retained renderer")
        copied = self.write(base + "/packet/render_final.py", original.read_bytes())
        name = copied.relative_to(self.root).as_posix()
        record = {"started_utc": "2020-01-01T00:00:00+00:00", "finished_utc": "2020-01-01T00:00:02+00:00",
                  "command": ["python3", str(original)], "child_dispatched": True, "state": "CHILD_EXITED", "child_exit_code": 0,
                  "child_pid": 15, "semantic_evaluation": "not_performed_by_resource_guard", "elapsed_seconds": 2.0,
                  "last_sample": {"observed_utc": "2020-01-01T00:00:01+00:00"}}
        guard = self.write(base + "/original/render_final_guard/result.json", record)
        copy_guard = self.write(base + "/packet/render_final_guard/result.json", record)
        self.assertEqual(set(gate.completed_command_filename_roles(self.root, {name})), {name})
        copied.write_bytes(b"changed packet renderer")
        self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})
        copied.write_bytes(original.read_bytes())
        copy_guard.write_text(json.dumps({**record, "elapsed_seconds": 1}))
        self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})
        for changed in ({"current_command": ["python3", str(original)]}, {"config": {}},
                        {"command": record["command"] + ["--unobserved"]}):
            copy_guard.write_text(json.dumps({**record, **changed}))
            with self.subTest(changed=changed):
                self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})
        copy_guard.write_bytes(guard.read_bytes())
        alias = self.write(base + "/packet/other_final.py", original.read_bytes())
        self.assertEqual(gate.completed_command_filename_roles(self.root, {alias.relative_to(self.root).as_posix()}), {})
        guard.unlink()
        self.assertEqual(gate.completed_command_filename_roles(self.root, {name}), {})

    def test_named_manifest_copy_requires_both_full_coordinates_and_bytes(self):
        base = "logs/publication/paper/ongoing/study"
        original = self.write(base + "/observation/diagnostic_final.json", b"original")
        copied = self.write(base + "/packet/comparison/diagnostic_final.json", original.read_bytes())
        names = {p.relative_to(self.root).as_posix() for p in (original, copied)}
        row = self.pin(original)
        record = {"kind": "codex_fixed_relation_development_replay", "created_utc": "2020-01-01T00:00:00+00:00",
                  "native_source_bindings": {}, "selected_source_ids": [], "human_labels": 0, "independent_semantic_gold": 0,
                  "excluded": [], "files": {"comparison/diagnostic_final.json": {"sha256": row["sha256"], "bytes": row["bytes"]}},
                  "source_path_objects": {row["path"]: "comparison/diagnostic_final.json"}}
        source = base + "/packet/manifest.json"
        self.write(source, record)
        self.assertEqual(set(gate.retained_event_filename_roles(self.root, names)), names)
        for changed in ({"current_command": ["python3", "other.py"]}, {"kind": "planned_copy"},
                        {"created_utc": "2999-01-01T00:00:00+00:00"},
                        {"source_path_objects": {row["path"]: "../diagnostic_final.json"}},
                        {"source_path_objects": {"diagnostic_final.json": "comparison/diagnostic_final.json"}},
                        {"files": {"comparison/diagnostic_final.json": {"sha256": row["sha256"], "bytes": True}}}):
            self.write(source, {**record, **changed})
            with self.subTest(changed=changed):
                self.assertEqual(gate.retained_event_filename_roles(self.root, names), {})
        self.write(source, record)
        copied.write_bytes(b"changed")
        self.assertEqual(gate.retained_event_filename_roles(self.root, names), {})

    def test_reconstructed_names_require_existing_safe_event_coordinates(self):
        base = "logs/publication/paper/ongoing/study/recovered"
        name = base + "/tools/write_final.py"
        self.write(name, b"original")
        source = base + "/_recovery_manifest.json"
        row = {"bytes": 8, "edit_miss": 0, "events": 1, "last_kind": "heredoc",
               "last_ln": 0, "last_src": "agent-original.jsonl",
               "last_ts": "2026-01-01T00:00:00Z", "later_bash_mentions": 0}
        record = {"tools/write_final.py": row}
        self.write(source, record)
        classify = lambda names={name}: gate.reconstructed_coordinate_filename_roles(self.root, names)
        self.assertEqual(set(classify()), {name})
        for changed in ({"bytes": 9}, {"bytes": True}, {"edit_miss": 1}, {"events": 0},
                        {"last_ln": -1}, {"last_kind": "bash"}, {"last_src": "../other.jsonl"},
                        {"last_ts": "2999-01-01T00:00:00Z"}, {"last_ts": "2026-01-01"},
                        {"later_bash_mentions": -1}, {"extra": "unrecognized"}):
            self.write(source, {"tools/write_final.py": {**row, **changed}})
            with self.subTest(changed=changed):
                self.assertEqual(classify(), {})
        for coordinate in ("../tools/write_final.py", "/tools/write_final.py", "tools/./write_final.py"):
            self.write(source, {coordinate: row})
            self.assertEqual(classify(), {})
        self.write(source, record)
        for suffix in ("write_final.bak", "write_final.py~", "write_old.py", "unrecorded_final.py"):
            extra = base + "/tools/" + suffix
            self.write(extra, b"original")
            self.assertEqual(classify({extra}), {})
        target = self.root / name
        target.unlink()
        target.symlink_to(self.write(base + "/elsewhere.py", b"original"))
        self.assertEqual(classify(), {})

    def test_current_writer_requires_actual_hash_return_flow(self):
        producer = "scripts/publication/paper/ongoing/study/write.py"
        target = "logs/publication/paper/ongoing/study/output_v1.json"
        code = ("from pathlib import Path\nimport hashlib,json\n"
                "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
                "record={'producer_sha256':sha(__file__)}\n"
                "(Path('outputs')/'output_v1.json').write_text(json.dumps(record))\n")
        path = self.write(producer, code.encode())
        self.write(target, {"producer_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        self.assertEqual(set(gate.current_producer_output_filename_roles(self.root, {target}, {producer})), {target})
        mutations = [code.replace("return hashlib.sha256(Path(path).read_bytes()).hexdigest()", "note='hashlib.sha256(path.read_bytes())';return 'not-a-digest'"),
                     code.replace("sha(__file__)", "sha(Path('different-input'))"),
                     code.replace("sha(__file__)", "sha((__file__,Path('different-input')))"),
                     code.replace("json.dumps(record)", "'unrelated text'"),
                     code.replace("record=", "sha=lambda path:'not-a-digest'\nrecord="),
                     code.replace("from pathlib import Path", "from pathlib import Path\nfrom other import Path")]
        for changed in mutations:
            path.write_text(changed)
            self.write(target, {"producer_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
            with self.subTest(changed=changed):
                self.assertEqual(gate.current_producer_output_filename_roles(self.root, {target}, {producer}), {})
        path.write_text(code)
        self.assertEqual(gate.current_producer_output_filename_roles(self.root, {target}, set()), {})

    def test_current_writer_uses_only_verified_imported_helpers(self):
        parent = "scripts/publication/paper/ongoing/study/"
        helper = parent + "writer.py"
        self.write(helper, ("import hashlib,json\nfrom pathlib import Path\n"
            "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
            "def exclusive_json(path,value):\n Path(path).write_text(json.dumps(value))\n").encode())
        producer = parent + "main.py"
        path = self.write(producer, ("import writer as w\nfrom pathlib import Path\n"
            "w.exclusive_json(Path('outputs')/'output_v1.json',{'producer_sha256':w.sha(__file__)})\n").encode())
        target = "logs/publication/paper/ongoing/study/output_v1.json"
        self.write(target, {"producer_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        self.assertEqual(set(gate.current_producer_output_filename_roles(self.root, {target}, {producer, helper})), {target})
        self.assertEqual(gate.current_producer_output_filename_roles(self.root, {target}, {producer}), {})

    def test_current_writer_traces_verified_helper_file_root_without_confusing_source_hashes(self):
        parent = "scripts/publication/paper/ongoing/study/"
        helper = parent + "writer.py"
        helper_source = ("import hashlib,json\nfrom pathlib import Path\n"
            "BASE=Path(__file__).resolve().parent\n"
            "ROOT=next(p for p in BASE.parents if (p/'.git').exists())\n"
            "OUT=ROOT/'logs'/'study'\n"
            "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
            "def own_sha():\n return sha(__file__)\n"
            "def exclusive_json(path,value):\n"
            " path=Path(path)\n"
            " with path.open('x',encoding='utf-8') as stream:\n"
            "  json.dump(value,stream)\n")
        helper_path = self.write(helper, helper_source.encode())
        producer = parent + "main.py"
        code = ("import writer as w\n"
                "record={'producer_sha256':w.sha(__file__)}\n"
                "w.exclusive_json(w.OUT/'output_v1.json',record)\n")
        producer_path = self.write(producer, code.encode())
        target = "logs/publication/paper/ongoing/study/output_v1.json"
        def classify(checksum):
            self.write(target, {"producer_sha256": checksum})
            return gate.current_producer_output_filename_roles(self.root, {target}, {producer, helper})
        self.assertEqual(set(classify(hashlib.sha256(producer_path.read_bytes()).hexdigest())), {target})
        self.assertEqual(classify("0" * 64), {})
        self.assertEqual(classify(hashlib.sha256(helper_path.read_bytes()).hexdigest()), {})
        for changed in (code.replace("w.sha(__file__)", "w.own_sha()"),
                        code.replace("w.sha(__file__)", "w.sha(w.__file__)"),
                        code.replace("w.OUT/'output_v1.json'", "unknown/'output_v1.json'"),
                        code.replace("w.exclusive_json(w.OUT/'output_v1.json',record)",
                                     "w.exclusive_json=unknown\nw.exclusive_json(w.OUT/'output_v1.json',record)")):
            producer_path.write_text(changed)
            with self.subTest(changed=changed):
                self.assertEqual(classify(hashlib.sha256(producer_path.read_bytes()).hexdigest()), {})
        producer_path.write_text(code)
        self.write(target, {"producer_sha256": hashlib.sha256(producer_path.read_bytes()).hexdigest()})
        self.assertEqual(gate.current_producer_output_filename_roles(self.root, {target}, {producer}), {})

    def test_match_captures_cannot_authenticate_literal_python_reads(self):
        target = self.write("logs/publication/paper/ongoing/study/input_v1.json", b"input")
        name = target.relative_to(self.root).as_posix()
        source = "scripts/publication/paper/ongoing/study/read.py"
        read = "Path(" + repr(str(target)) + ").read_text()\n"
        for pattern in ("Path", "[*Path]", "{**Path}", "object(value=Path)", "([Path] | (Path,))"):
            code = "from pathlib import Path\nmatch None:\n case " + pattern + ":\n  pass\n" + read
            self.write(source, code.encode())
            with self.subTest(pattern=pattern):
                self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})
        for change in ("match (Path := unknown):\n case _:\n  pass\n",
                       "match None:\n case _ if (Path := unknown):\n  pass\n",
                       "INPUT=Path(" + repr(str(target)) + ")\nmatch None:\n case INPUT:\n  pass\n"):
            call = "INPUT.read_bytes()\n" if "case INPUT:" in change else read
            self.write(source, ("from pathlib import Path\n" + change + call).encode())
            with self.subTest(change=change):
                self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})
        self.write(source, ("from pathlib import Path\nmatch None:\n case unrelated:\n  pass\n" + read).encode())
        self.assertEqual(set(gate.python_reader_filename_roles(self.root, {name})), {name})

    def test_match_captures_cannot_authenticate_canonical_install_inputs(self):
        base = "logs/capability/answer/install"
        worker = self.write(base + "/trail_final.md", b"canonical text")
        canonical = self.write("docs/capability/answer/cases/team/case/01_spectra_answer_audit_trail.md", b"canonical text")
        script = ("from pathlib import Path\nB=Path(__file__).resolve().parent\nC=Path("
                  + repr(str(canonical.parent)) + ")\n"
                  "for src,dst in [('trail_final.md','01_spectra_answer_audit_trail.md')]:\n"
                  " p=C/dst\n p.write_bytes((B/src).read_bytes())\n")
        installer = self.write(base + "/install.py", script.encode())
        name = worker.relative_to(self.root).as_posix()
        self.assertEqual(set(gate.python_reader_filename_roles(self.root, {name})), {name})
        for captured in ("src", "dst", "p"):
            changed = script.replace(" p.write_bytes", " match None:\n  case " + captured + ":\n   pass\n p.write_bytes")
            installer.write_text(changed)
            with self.subTest(captured=captured):
                self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})
        installer.write_text(script.replace(" p.write_bytes", " match None:\n  case unrelated:\n   pass\n p.write_bytes"))
        self.assertEqual(set(gate.python_reader_filename_roles(self.root, {name})), {name})

    def test_match_captures_discard_fixed_input_parser_and_hash_bindings(self):
        target = "/".join(("logs", "publication", "paper", "ongoing", "study", "input_v1.json"))
        file = self.write(target, b"fixed input")
        producer = "/".join(("scripts", "publication", "paper", "ongoing", "study", "read.py"))
        code = self.fixed_reader_source(hashlib.sha256(file.read_bytes()).hexdigest())
        mutations = []
        for name in ("Path", "hashlib", "argparse", "pinned", "sha", "compile_closed", "PIN"):
            mutations.append(code.replace("if __name__=='__main__':main()",
                "match None:\n case " + name + ":\n  pass\nif __name__=='__main__':main()"))
        for name in ("ap", "args"):
            mutations.append(code.replace(" compile_closed(args)\n",
                " match None:\n  case " + name + ":\n   pass\n compile_closed(args)\n"))
        for name in ("path", "expected"):
            mutations.append(code.replace("def pinned(path,expected):\n ",
                "def pinned(path,expected):\n match None:\n  case " + name + ":\n   pass\n "))
        mutations.append(code.replace("def compile_closed(args):\n ",
            "def compile_closed(args):\n match None:\n  case args:\n   pass\n "))
        for changed in mutations:
            self.write(producer, changed.encode())
            with self.subTest(source=changed):
                self.assertEqual(gate.fixed_python_input_filename_roles(self.root, {target}, {producer}), {})
        positive = code.replace(" compile_closed(args)\n",
            " match None:\n  case unrelated:\n   pass\n compile_closed(args)\n")
        self.write(producer, positive.encode())
        self.assertEqual(set(gate.fixed_python_input_filename_roles(self.root, {target}, {producer})), {target})

    def test_match_captures_discard_completed_verifier_dependencies(self):
        producer = "scripts/publication/paper/ongoing/study/verify.py"
        target = "logs/publication/paper/ongoing/study/export/input_v1.json"
        file = self.write(target, b"input")
        code = ("from pathlib import Path\nimport hashlib\n"
                "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
                "def verify(root):\n root=Path(root)\n return {'input_sha256':sha(root/'input_v1.json')}\n")
        for captured in ("Path", "hashlib", "sha", "root", "unrelated"):
            if captured == "root":
                changed = code.replace(" return {'input_sha256'", " match None:\n  case root:\n   pass\n return {'input_sha256'")
            else:
                changed = code + "match None:\n case " + captured + ":\n  pass\n"
            path = self.write(producer, changed.encode())
            record = {"version": 1, "kind": "Actual completed portable-verifier execution", "verified_unix": 1000000000,
                      "verifier_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "actual_tool_chunk_id": "native-tool-id",
                      "actual_exit_code": 0, "verification": {"status": "PASS", "input_sha256": hashlib.sha256(file.read_bytes()).hexdigest()}}
            self.write("logs/publication/paper/ongoing/study/actual_verification.json", record)
            with self.subTest(captured=captured):
                roles = gate.completed_verifier_input_filename_roles(self.root, {target}, {producer})
                self.assertEqual(set(roles), {target} if captured == "unrelated" else set())

    def fixed_reader_source(self, checksum):
        return ("from pathlib import Path\nimport argparse,hashlib\n"
                "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
                "def pinned(path,expected):\n assert sha(path)==expected\n"
                "def compile_closed(args):\n pinned(args.source_dir/'input_v1.json',PIN)\n"
                "def main():\n ap=argparse.ArgumentParser()\n ap.add_argument('--source-dir',type=Path)\n"
                " args=ap.parse_args()\n compile_closed(args)\n"
                "PIN=" + repr(checksum) + "\nif __name__=='__main__':main()\n")

    def test_declared_fixed_input_requires_real_hash_check_and_path_parser(self):
        target = "logs/publication/paper/ongoing/study/input_v1.json"
        file = self.write(target, b"original fixed input")
        producer = "scripts/publication/paper/ongoing/study/read.py"
        code = self.fixed_reader_source(hashlib.sha256(file.read_bytes()).hexdigest())
        path = self.write(producer, code.encode())
        self.assertEqual(set(gate.fixed_python_input_filename_roles(self.root, {target}, {producer})), {target})
        mutations = [code.replace("assert sha(path)==expected", "assert True"),
                     code.replace("assert sha(path)==expected", "note=sha(path)==expected"),
                     code.replace("assert sha(path)==expected", "path=Path('other');assert sha(path)==expected"),
                     code.replace("return hashlib.sha256(Path(path).read_bytes()).hexdigest()", "return 'not-a-digest'"),
                     code.replace("type=Path", "type=str"), code.replace("argparse.ArgumentParser()", "object()"),
                     code.replace("args=ap.parse_args()", "args=ap.parse_args()\n args=other"),
                     code.replace("compile_closed(args)", "compile_closed(other)"),
                     code.replace("from pathlib import Path", "from pathlib import Path\nfrom other import Path"),
                     code.replace("'input_v1.json'", "'neighbor_v1.json'"),
                     code.replace("def pinned(path,expected):", "@unknown\ndef pinned(path,expected):")]
        for changed in mutations:
            path.write_text(changed)
            with self.subTest(changed=changed):
                self.assertEqual(gate.fixed_python_input_filename_roles(self.root, {target}, {producer}), {})
        path.write_text(code)
        file.write_bytes(b"changed input")
        self.assertEqual(gate.fixed_python_input_filename_roles(self.root, {target}, {producer}), {})

    def test_literal_python_reader_rejects_import_rebinding_and_prose(self):
        target = self.write("logs/publication/paper/ongoing/study/input_v1.json", b"input")
        name = target.relative_to(self.root).as_posix()
        source = "scripts/publication/paper/ongoing/study/read.py"
        code = "from pathlib import Path\nPath(" + repr(str(target)) + ").read_text()\n"
        self.write(source, code.encode())
        self.assertEqual(set(gate.python_reader_filename_roles(self.root, {name})), {name})
        for changed in (code.replace("from pathlib import Path", "from pathlib import Path\nfrom other import Path"),
                        code.replace("from pathlib import Path", "from pathlib import Path\nPath=object"),
                        code.replace("from pathlib import Path", "from pathlib import Path\ndef Path(value):return other"),
                        "from pathlib import Path\ntext=" + repr(code) + "\n",
                        code + "\nPath.read_text=other\n", code + "\nsetattr(Path,'read_text',other)\n"):
            self.write(source, changed.encode())
            with self.subTest(changed=changed):
                self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})

    def test_completed_verifier_requires_bound_source_selector_and_current_bytes(self):
        producer = "scripts/publication/paper/ongoing/study/verify.py"
        target = "logs/publication/paper/ongoing/study/export/input_v1.json"
        file = self.write(target, b"original input")
        code = ("from pathlib import Path\nimport hashlib\n"
                "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
                "def verify(root):\n root=Path(root)\n return {'input_sha256':sha(root/'input_v1.json')}\n")
        path = self.write(producer, code.encode())
        record = {"version": 1, "kind": "Actual completed portable-verifier execution", "verified_unix": 1000000000,
                  "verifier_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "actual_tool_chunk_id": "native-tool-id",
                  "actual_exit_code": 0, "verification": {"status": "PASS", "input_sha256": hashlib.sha256(file.read_bytes()).hexdigest()}}
        receipt = "logs/publication/paper/ongoing/study/actual_verification.json"
        self.write(receipt, record)
        self.assertEqual(set(gate.completed_verifier_input_filename_roles(self.root, {target}, {producer})), {target})
        changes = [{"actual_exit_code": True}, {"actual_exit_code": 1}, {"verified_unix": 1e12},
                   {"verifier_sha256": "a" * 64}, {"current_command": ["python3", producer]},
                   {"verification": {"status": "PASS", "unrelated_sha256": record["verification"]["input_sha256"]}}]
        for changed in changes:
            self.write(receipt, {**record, **changed})
            with self.subTest(changed=changed):
                self.assertEqual(gate.completed_verifier_input_filename_roles(self.root, {target}, {producer}), {})
        for changed in (code.replace("return hashlib.sha256(Path(path).read_bytes()).hexdigest()", "return 'not-a-digest'"),
                        code + "\nsha=lambda path: 'not-a-digest'\n",
                        code.replace("from pathlib import Path", "from pathlib import Path\nfrom other import Path")):
            path.write_text(changed)
            self.write(receipt, {**record, "verifier_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
            with self.subTest(changed=changed):
                self.assertEqual(gate.completed_verifier_input_filename_roles(self.root, {target}, {producer}), {})
        path.write_text(code)
        self.write(receipt, record)
        file.write_bytes(b"changed current input")
        self.assertEqual(gate.completed_verifier_input_filename_roles(self.root, {target}, {producer}), {})

    def archive_catalog(self, coordinate, code, mappings=None):
        base = "logs/publication/paper/ongoing/study"
        archive = self.root / base / "sources.zip"
        archive.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr(coordinate, code)
        catalog = {**self.pin(archive), "members": [{"path": coordinate, "bytes": len(code), "sha256": hashlib.sha256(code).hexdigest()}]}
        name = base + "/maintenance/consolidation.json"
        record = {"source_archive": catalog, "path_prefix_map": mappings or {}}
        self.write(name, record)
        return name, record

    def test_archived_fixed_reader_requires_whole_member_and_declared_map(self):
        base = "logs/publication/paper/ongoing/study"
        target = base + "/inputs/input_v1.json"
        file = self.write(target, b"fixed original")
        checksum = hashlib.sha256(file.read_bytes()).hexdigest()
        code = ("from pathlib import Path\nimport hashlib\n"
                "ROOT=next(p for p in Path(__file__).resolve().parents if (p/'.git').exists())\n"
                "A=ROOT/'" + base + "/old-inputs'\n"
                "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
                "def bound(path,expected):\n value=sha(path)\n assert value==expected\n return path\n"
                "bound(A/'input_v1.json'," + repr(checksum) + ").read_text()\n").encode()
        coordinate = "scripts/publication/paper/ongoing/study/original/read.py"
        manifest, record = self.archive_catalog(coordinate, code, {base + "/old-inputs": base + "/inputs"})
        with patch.object(gate, "HISTORY_ROOTS", (manifest,)):
            self.assertEqual(set(gate.fixed_python_input_filename_roles(self.root, {target}, set())), {target})
            for changed in ({"path_prefix_map": {}}, {"source_archive": {**record["source_archive"], "sha256": "a" * 64}},
                            {"source_archive": {**record["source_archive"], "members": [{"path": "read.py", "bytes": len(code), "sha256": hashlib.sha256(code).hexdigest()}]}}):
                self.write(manifest, {**record, **changed})
                with self.subTest(changed=changed):
                    self.assertEqual(gate.fixed_python_input_filename_roles(self.root, {target}, set()), {})
            self.write(manifest, record)
            file.write_bytes(b"changed original")
            self.assertEqual(gate.fixed_python_input_filename_roles(self.root, {target}, set()), {})

    def test_archived_writer_requires_source_identity_and_output_digest(self):
        base = "logs/publication/paper/ongoing/study"
        code = ("from pathlib import Path\nimport hashlib,json\nOUT=Path('output')\n"
                "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
                "target=OUT/'bundle_v1.tar.gz'\ntarget.write_bytes(b'package')\n"
                "report={'producer_sha256':sha(__file__),'archive_sha256':sha(target),'archive_bytes':target.stat().st_size}\n"
                "(OUT/'release.json').write_text(json.dumps(report))\n").encode()
        manifest, record = self.archive_catalog("scripts/publication/paper/ongoing/study/package.py", code)
        target = base + "/release/bundle_v1.tar.gz"
        file = self.write(target, b"package")
        receipt = {"producer_sha256": hashlib.sha256(code).hexdigest(), "archive_sha256": hashlib.sha256(file.read_bytes()).hexdigest(), "archive_bytes": len(file.read_bytes())}
        source = base + "/release/release.json"
        self.write(source, receipt)
        with patch.object(gate, "HISTORY_ROOTS", (manifest,)):
            self.assertEqual(set(gate.retained_producer_filename_roles(self.root, {target})), {target})
            for changed in ({"producer_sha256": "a" * 64}, {"archive_sha256": "a" * 64}, {"archive_bytes": True}):
                self.write(source, {**receipt, **changed})
                with self.subTest(changed=changed):
                    self.assertEqual(gate.retained_producer_filename_roles(self.root, {target}), {})
            self.write(source, receipt)
            file.write_bytes(b"changed archive")
            self.assertEqual(gate.retained_producer_filename_roles(self.root, {target}), {})

    def test_malformed_archived_writer_is_not_an_optional_filename_role(self):
        code = b'# bundle_v1.tar.gz\nbroken(\n'
        manifest, record = self.archive_catalog('scripts/publication/paper/ongoing/study/package.py', code)
        target = 'logs/publication/paper/ongoing/study/release/bundle_v1.tar.gz'
        self.write(target, b'package')
        with patch.object(gate, 'HISTORY_ROOTS', (manifest,)):
            self.assertEqual(gate.retained_producer_filename_roles(self.root, {target}), {})

    def test_install_input_binds_closed_past_canonical_bytes_after_canonical_advances(self):
        base = "logs/capability/answer/workers"
        worker = self.write(base + "/trail_final.md", b"past canonical text")
        name = worker.relative_to(self.root).as_posix()
        canonical = self.write("docs/capability/answer/cases/team/case/01_spectra_answer_audit_trail.md", b"new canonical text")
        script = "from pathlib import Path\nB=Path(__file__).resolve().parent\nC=Path(" + repr(str(canonical.parent)) + ")\nfor src,dst in [('trail_final.md','01_spectra_answer_audit_trail.md')]:\n p=C/dst\n p.write_bytes((B/src).read_bytes())\n"
        self.write(base + "/install.py", script.encode())
        observed = {**self.pin(worker), "path": str(canonical)}
        immutable = {str(canonical): observed}
        stdout = self.write(base + "/finalization/first.stdout.txt", b"PASS")
        stderr = self.write(base + "/finalization/first.stderr.txt", b"")
        stage = {"name": "first", "phase": "preseal", "argv": ["python3", "check.py"], "started_at": "2020-01-01T00:00:01+00:00",
                 "cwd": str(self.root), "timeout_seconds": 10, "timed_out": False, "actual_process_exit_code": 0, "exception": None,
                 "completed_at": "2020-01-01T00:00:02+00:00", "elapsed_seconds": 1, "stdout": self.pin(stdout), "stderr": self.pin(stderr),
                 "exit_code": 0, "advisory_and_unknown_lines": [], "log_before": {}, "log_after": {}, "immutable_inputs_after": immutable}
        record = {"schema": "closed-finalization", "started_at": "2020-01-01T00:00:00+00:00", "runner": {}, "python": "python3",
                  "case_dir": str(canonical.parent), "status": "all_commands_exit0_and_answer_bytes_sealed", "immutable_inputs": immutable,
                  "initial_log": {}, "planned_commands": [], "stages": [stage], "first_failure": None, "integrity_failures": [],
                  "seal_attempted": True, "review_receipts": [], "semantic_review_status": "separate", "hash_scope": {}, "final_log": {},
                  "final_answer_binding_matches_bytes": True, "completed_at": "2020-01-01T00:00:03+00:00"}
        receipt = base + "/finalization/finalization_receipt.json"
        self.write(receipt, record)
        self.assertEqual(set(gate.python_reader_filename_roles(self.root, {name})), {name})
        for changed in ({"status": "pending"}, {"completed_at": "2999-01-01T00:00:03+00:00"},
                        {"current_command": ["python3", "other.py"]}, {"case_dir": str(self.root)},
                        {"stages": [{**stage, "actual_process_exit_code": True}]},
                        {"stages": [{**stage, "immutable_inputs_after": {}}]},
                        {"stages": [{**stage, "started_at": "2019-01-01T00:00:00+00:00"}]}):
            self.write(receipt, {**record, **changed})
            with self.subTest(changed=changed):
                self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})
        self.write(receipt, record)
        stdout.write_bytes(b"changed actual observation")
        self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})

    def test_declared_past_install_input_keeps_identity_separate_from_removed_outputs(self):
        base = "logs/capability/answer/workers"
        worker = self.write(base + "/trail_final.md", b"retained old canonical text")
        name = worker.relative_to(self.root).as_posix()
        canonical = self.write("docs/capability/answer/cases/team/case/01_spectra_answer_audit_trail.md", b"later canonical text")
        code = ("from pathlib import Path\nB=Path(__file__).resolve().parent\nC=Path(" + repr(str(canonical.parent))
                + ")\nfor src,dst in [('trail_final.md','01_spectra_answer_audit_trail.md')]:\n"
                  " p=C/dst\n p.write_bytes((B/src).read_bytes())\n")
        installer = self.write(base + "/install.py", code.encode())
        runner = self.write(base + "/runner.py", b"# retained orchestration source\n")
        observed = {**self.pin(worker), "path": str(canonical)}
        immutable = {str(canonical): observed}
        stdout = self.write(base + "/finalization/check.stdout.txt", b"PASS")
        stderr = self.write(base + "/finalization/check.stderr.txt", b"")
        log = self.write(canonical.parent.relative_to(self.root).as_posix() + "/retrieval_log.json", b"{}")
        plan = {"name": "check", "phase": "preseal", "argv": ["python3", "check.py"]}
        stage = {**plan, "started_at": "2020-01-01T00:00:01+00:00", "cwd": str(self.root), "timeout_seconds": 10,
                 "timed_out": False, "actual_process_exit_code": 0, "exception": None,
                 "completed_at": "2020-01-01T00:00:02+00:00", "elapsed_seconds": 1,
                 "stdout": self.pin(stdout), "stderr": self.pin(stderr), "exit_code": 0,
                 "advisory_and_unknown_lines": [], "log_before": self.pin(log), "log_after": self.pin(log),
                 "immutable_inputs_after": immutable}
        record = {"schema": "spectra_unchanged_cli_finalization_v1", "started_at": "2020-01-01T00:00:00+00:00",
                  "runner": self.pin(runner), "python": "python3", "case_dir": str(canonical.parent),
                  "status": "all_commands_exit0_and_answer_bytes_sealed", "immutable_inputs": immutable,
                  "initial_log": self.pin(log), "planned_commands": [plan], "stages": [stage], "first_failure": None,
                  "integrity_failures": [], "seal_attempted": True, "review_receipts": [], "semantic_review_status": "separate",
                  "hash_scope": "raw bytes", "final_log": self.pin(log), "final_answer_binding_matches_bytes": True,
                  "completed_at": "2020-01-01T00:00:03+00:00"}
        receipt = base + "/finalization/finalization_receipt.json"
        self.write(receipt, record)
        full = gate.python_reader_filename_roles(self.root, {name})
        self.assertTrue(full[name][0].endswith(":canonical-case-install-input"))
        stdout.unlink()
        stderr.unlink()
        declared = gate.python_reader_filename_roles(self.root, {name})
        self.assertTrue(declared[name][0].endswith(":declared-past-canonical-install-input-name"))
        changes = [
            {"schema": "arbitrary-finalization"}, {"status": "pending"}, {"seal_attempted": False},
            {"completed_at": "2999-01-01T00:00:03+00:00"}, {"started_at": "2020-02-30T00:00:00+00:00"},
            {"case_dir": str(self.root)}, {"current_command": ["python3", "new_run.py"]},
            {"runner": {**self.pin(runner), "sha256": "a" * 64}}, {"planned_commands": []},
            {"planned_commands": [{**plan, "argv": ["python3", "new_run.py"]}]},
            {"immutable_inputs": {str(canonical): {**observed, "sha256": "a" * 64}}},
            {"stages": [{**stage, "actual_process_exit_code": True}]},
            {"stages": [{**stage, "timed_out": True}]},
            {"stages": [{**stage, "current_command": ["python3", "new_run.py"]}]},
            {"stages": [{**stage, "immutable_inputs_after": {}}]},
            {"stages": [{**stage, "started_at": "2019-01-01T00:00:00+00:00"}]},
            {"stages": [{**stage, "completed_at": "2020-01-01T00:00:04+00:00"}]},
            {"stages": [{**stage, "stdout": {**stage["stdout"], "bytes": True}}]},
            {"stages": [{**stage, "stdout": {**stage["stdout"], "path": "../outside.stdout"}}]},
            {"stages": [{**stage, "log_after": {**stage["log_after"], "current_command": []}}]},
        ]
        for changed in changes:
            self.write(receipt, {**record, **changed})
            with self.subTest(changed=changed):
                self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})
        self.write(receipt, record)
        stdout.write_bytes(b"changed retained observation")
        self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})
        stdout.unlink()
        for changed in (code.replace("'trail_final.md'", "'unrelated.md'"),
                        code.replace("'01_spectra_answer_audit_trail.md'", "'other.md'"),
                        code.replace("B=Path", "Path=unknown\nB=Path"),
                        code.replace("from pathlib import Path", "from pathlib import Path\nfrom other import Path"),
                        code.replace(".read_bytes()", ".read_bytes(current_command='new run')"),
                        code.replace(".read_bytes())", ".read_bytes(),current_command='new run')")):
            installer.write_bytes(changed.encode())
            with self.subTest(source=changed):
                self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})
        installer.write_bytes(code.encode())
        worker.write_bytes(b"different source bytes")
        self.assertEqual(gate.python_reader_filename_roles(self.root, {name}), {})

    def test_source_bound_package_checks_every_member_and_outer_observation(self):
        target_name = "logs/publication/paper/ongoing/study/release/bundle_v1.tar.gz"
        target = self.root / target_name
        producer = "scripts/publication/paper/ongoing/study/package.py"
        code = b"from pathlib import Path\nimport json\nOUT=Path('release')\nmanifest={'kind':'local_development_release_candidate'}\ntarget=OUT/'bundle_v1.tar.gz'\nwith target.open('wb') as stream:pass\n(OUT/'release.json').write_text(json.dumps({}))\n"
        checksum = hashlib.sha256(code).hexdigest()
        manifest = {"kind": "local_development_release_candidate", "public_upload": False,
                    "producer": {"path": producer, "sha256": checksum}, "files": {"data.json": hashlib.sha256(b"original").hexdigest()}}
        def bundle(value, files):
            target.parent.mkdir(parents=True, exist_ok=True)
            with tarfile.open(target, "w:gz") as archive:
                for name, raw in {"manifest.json": json.dumps(value).encode(), **files}.items():
                    row = tarfile.TarInfo("bundle_v1/" + name)
                    row.size = len(raw)
                    archive.addfile(row, io.BytesIO(raw))
            record = {"archive": {k: v for k, v in self.pin(target).items() if k != "bytes"}, "bytes": target.stat().st_size,
                      "outside_repository_replay": {"status": "PASS"}, "public_upload": False, "external_download_tested": False}
            self.write(target_name.rsplit("/", 1)[0] + "/release.json", record)
            return record
        record = bundle(manifest, {"data.json": b"original"})
        def roles(raw=code):
            return gate._retained_package_roles(self.root, {target_name}, producer, hashlib.sha256(raw).hexdigest(), raw, {})
        self.assertEqual(set(roles()), {target_name})
        for value, files in ((manifest, {"data.json": b"changed"}), (manifest, {"data.json": b"original", "unexpected": b"extra"}),
                             ({**manifest, "producer": {}}, {"data.json": b"original"}),
                             ({**manifest, "files": {"../data.json": manifest["files"]["data.json"]}}, {"data.json": b"original"})):
            bundle(value, files)
            with self.subTest(manifest=value, files=files):
                self.assertEqual(roles(), {})
        wrong = code.replace(b"target=OUT/'bundle_v1.tar.gz'", b"target=OUT/'other_v1.tar.gz'")
        bundle({**manifest, "producer": {"path": producer, "sha256": hashlib.sha256(wrong).hexdigest()}}, {"data.json": b"original"})
        self.assertEqual(roles(wrong), {})
        record = bundle(manifest, {"data.json": b"original"})
        receipt = target_name.rsplit("/", 1)[0] + "/release.json"
        for changed in ({"archive": {**record["archive"], "path": "../bundle_v1.tar.gz"}},
                        {"bytes": True}, {"current_command": ["python3", producer]}):
            self.write(receipt, {**record, **changed})
            with self.subTest(changed=changed):
                self.assertEqual(roles(), {})

    def test_argparse_output_slot_is_closed_to_namespace_and_helper_changes(self):
        producer = "scripts/publication/paper/ongoing/study/producer.py"
        target = "logs/publication/paper/ongoing/study/freeze_v1.json"
        code = ("from pathlib import Path\nimport argparse,hashlib,json\n"
                "def sha(path):\n return hashlib.sha256(Path(path).read_bytes()).hexdigest()\n"
                "def write_new(path,value):\n path=Path(path)\n with path.open('x') as stream:json.dump(value,stream)\n"
                "write_new(Path('known.json'),{'producer_sha256':sha(__file__)})\n"
                "def main():\n ap=argparse.ArgumentParser()\n ap.add_argument('--output-dir',type=Path)\n args=ap.parse_args()\n"
                " frozen=args.output_dir/'freeze_v1.json'\n write_new(frozen,{'producer_sha256':sha(__file__)})\n"
                "if __name__=='__main__':main()\n")
        path = self.write(producer, code.encode())
        def roles(raw):
            path.write_text(raw)
            self.write(target, {"producer_sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
            return gate.current_producer_output_filename_roles(self.root, {target}, {producer})
        self.assertEqual(set(roles(code)), {target})
        changes = [code.replace("type=Path", "type=str"), code.replace("argparse.ArgumentParser()", "object()"),
                   code.replace("args=ap.parse_args()", "args=ap.parse_args()\n args.output_dir=other"),
                   code.replace("args=ap.parse_args()", "args=ap.parse_args()\n args=other"),
                   code.replace("frozen=args.output_dir", "frozen=other.output_dir"),
                   code.replace("write_new(frozen,", "other(frozen,"),
                   code.replace("frozen=args.output_dir", "write_new=other\n frozen=args.output_dir"),
                   code.replace(" args=ap.parse_args()", " match None:\n  case ap:\n   pass\n args=ap.parse_args()"),
                   code.replace(" frozen=args.output_dir", " match None:\n  case args:\n   pass\n frozen=args.output_dir"),
                   code.replace(" write_new(frozen,", " match None:\n  case frozen:\n   pass\n write_new(frozen,"),
                   code.replace(" write_new(frozen,", " match None:\n  case write_new:\n   pass\n write_new(frozen,")]
        positive = code.replace(" write_new(frozen,", " match None:\n  case unrelated:\n   pass\n write_new(frozen,")
        self.assertEqual(set(roles(positive)), {target})
        for changed in changes:
            with self.subTest(changed=changed):
                self.assertEqual(roles(changed), {})

    def test_nested_project_and_worktree_are_separate_ownership(self):
        (self.root / "docs" / "empty").mkdir(parents=True)
        for name, git_file in (("source", False), ("worktree", True)):
            child = self.root / name
            (child / "docs" / "_archive_old" / "empty").mkdir(parents=True)
            if git_file:
                (child / ".git").write_text("gitdir: ../git-metadata\n", encoding="utf-8")
            else:
                (child / ".git").mkdir()
        self.assertEqual(gate.check_empty_directories(), ["빈 디렉토리: docs/empty"])
        self.assertEqual(gate.check_archive_directories(), [])

    def test_own_repository_and_ordinary_child_remain_checked(self):
        (self.root / ".git").mkdir()
        (self.root / "ordinary" / "_archive_old" / "empty").mkdir(parents=True)
        self.assertEqual(gate.check_empty_directories(), ["빈 디렉토리: ordinary/_archive_old/empty"])
        self.assertEqual(gate.check_archive_directories(), ["archive 디렉토리 발견: ordinary/_archive_old"])

    def test_excluded_child_does_not_make_its_physical_parent_empty(self):
        excluded = self.root / "checkpoint" / "node_modules"
        excluded.mkdir(parents=True)
        (excluded / "external.js").write_text("fixture\n", encoding="utf-8")
        (self.root / "ordinary" / "empty").mkdir(parents=True)
        self.assertEqual(gate.check_empty_directories(), ["빈 디렉토리: ordinary/empty"])

    def test_final_function_names_are_not_file_versions(self):
        docs = self.root / "docs"
        docs.mkdir()
        for name in ("finalize.py", "p30_finalize_evidence.py", "prepare_final_transfer.py",
                     "final_report.md", "prepare_final_manuscript_pass.py"):
            (docs / name).write_text("fixture\n", encoding="utf-8")
        self.assertEqual(gate.check_versioned_files(), [])

    def test_version_and_backup_suffixes_still_fail(self):
        docs = self.root / "docs"
        docs.mkdir()
        names = {"producer_v2.py", "report_FINAL.md", "report_FINAL_FINAL.md",
                 "V8_FINAL_2026-04-27.md", "tool_old.py", "tool_bak.py", "tool.py.bak", "tool.py~"}
        for name in names:
            (docs / name).write_text("fixture\n", encoding="utf-8")
        issues = gate.check_versioned_files()
        self.assertEqual({Path(issue.removeprefix("다버전 파일: ")).name for issue in issues}, names)

    def test_comparison_versions_do_not_authorize_backups_or_sibling_paths(self):
        comparison = self.root / "docs/capability/answer/cases/study"
        sibling = self.root / "docs/capability/answer/cases-extra/study"
        for directory in (comparison, sibling):
            directory.mkdir(parents=True)
        (comparison / "answer_v2.md").write_text("fixture\n", encoding="utf-8")
        for name in ("answer.md.bak", "answer.md~"):
            (comparison / name).write_text("fixture\n", encoding="utf-8")
        (sibling / "answer_v2.md").write_text("fixture\n", encoding="utf-8")
        self.assertEqual({issue.removeprefix("다버전 파일: ") for issue in gate.check_versioned_files()}, {
            "docs/capability/answer/cases/study/answer.md.bak",
            "docs/capability/answer/cases/study/answer.md~",
            "docs/capability/answer/cases-extra/study/answer_v2.md"})

    def test_standard_pdf_edition_is_content_bound_and_not_an_output_iteration(self):
        for edition, compact in (("15.5.0", "1550"), ("18.10.0", "18100")):
            path = self.standard_pdf(f"etsi_mac_v{compact}.pdf",
                f"ETSI TS 138 321 V{edition} (3GPP TS 38.321 version {edition} Release {edition.split('.')[0]})")
            with self.subTest(edition=edition):
                self.assertTrue(gate.is_standard_pdf_edition(path))
        self.assertEqual(gate.check_versioned_files(), [])

    def test_standard_label_alone_cannot_hide_wrong_spec_version_or_current_output(self):
        for title in (
            "ETSI TS 138 321 V15.5.0",
            "ETSI TS 138 321 V15.5.0 (3GPP TS 38.213 version 15.5.0 Release 15)",
            "ETSI TS 138 321 V15.5.0 (3GPP TS 38.321 version 15.5.1 Release 15)",
            "ETSI TS 138 321 V15.5.1 (3GPP TS 38.321 version 15.5.1 Release 15)",
            "ETSI TR 138 321 V15.5.0 (3GPP TS 38.321 version 15.5.0 Release 15)",
            "ETSI TS 138 321 V15.5.0 (3GPP TS 38.321 version 15.5.0 Release 18)",
            "current output version 15.5.0",
            None,
        ):
            path = self.standard_pdf("etsi_mac_v1550.pdf", title)
            with self.subTest(title=title):
                self.assertFalse(gate.is_standard_pdf_edition(path))
                self.assertEqual(gate.check_versioned_files(), ["다버전 파일: docs/etsi_mac_v1550.pdf"])

    def test_pdf_metadata_and_fake_hashes_cannot_claim_standard_edition(self):
        path = self.root / "docs" / "etsi_mac_v1550.pdf"
        path.parent.mkdir()
        for content in (b"%PDF-broken", b'{"edition":"15.5.0","sha256":"' + b'a' * 64 + b'"}',
                        b"ETSI TS 138 321 V15.5.0 (3GPP TS 38.321 version 15.5.0 Release 15)"):
            path.write_bytes(content)
            with self.subTest(content=content):
                self.assertFalse(gate.is_standard_pdf_edition(path))
                self.assertEqual(gate.check_versioned_files(), ["다버전 파일: docs/etsi_mac_v1550.pdf"])

    def test_standard_pdf_does_not_authorize_neighbor_backups_or_other_file_kinds(self):
        title = "ETSI TS 138 321 V15.5.0 (3GPP TS 38.321 version 15.5.0 Release 15)"
        path = self.standard_pdf("etsi_mac_v1550.pdf", title)
        for name in ("etsi_mac_v1550.py", "etsi_mac_v1550.json", "etsi_mac_v1550.pdf.bak", "etsi_mac_v1550.pdf~"):
            (path.parent / name).write_bytes(path.read_bytes())
        link = path.parent / "etsi_alias_v1550.pdf"
        link.symlink_to(path)
        self.assertFalse(gate.is_standard_pdf_edition(link))
        self.assertEqual({issue.removeprefix("다버전 파일: ") for issue in gate.check_versioned_files()}, {
            "docs/etsi_mac_v1550.py", "docs/etsi_mac_v1550.json", "docs/etsi_mac_v1550.pdf.bak",
            "docs/etsi_mac_v1550.pdf~", "docs/etsi_alias_v1550.pdf"})


if __name__ == "__main__":
    unittest.main()
