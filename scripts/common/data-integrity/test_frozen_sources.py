"""Synthetic preservation contracts: exact originals, corruption and new code.

All source, ledger and archive fixtures live in automatically removed temporary
directories. No research record, model, database or network is accessed.
"""
from __future__ import annotations

import contextlib
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from frozen_sources import _authenticated_records, _matches, historical_artifact_bindings, verify_frozen_sources


HERE = Path(__file__).parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FrozenSourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.relative = "scripts/study/producer_v1.py"
        self.source = self.root / self.relative
        self.source.parent.mkdir(parents=True)
        self.source.write_text("def dormant():\n    return 1\n", encoding="utf-8")
        self.row = {"path": self.relative, "bytes": self.source.stat().st_size,
                    "sha256": hashlib.sha256(self.source.read_bytes()).hexdigest()}
        self.ledger = self.root / "contract.json"
        self.payload = {"preserved_files": [self.row]}
        self.write_ledger()

    def write_ledger(self):
        self.ledger.write_text(json.dumps(self.payload), encoding="utf-8")

    def verify(self):
        return verify_frozen_sources(self.root, [("scripts/study", self.ledger.name)])

    def test_exact_original_is_preserved(self):
        preserved, errors = self.verify()
        self.assertEqual(preserved, {self.relative})
        self.assertEqual(errors, [])

    def test_size_and_digest_describe_the_same_read_during_replacement(self):
        replacement = b'longer replacement source'
        row = dict(self.row, sha256=hashlib.sha256(replacement).hexdigest())
        with patch.object(Path, 'read_bytes', return_value=replacement):
            self.assertFalse(_matches(self.source, row))

    def test_review_member_map_is_preserved(self):
        self.payload = {"members": {self.relative: {k: v for k, v in self.row.items() if k != "path"}}}
        self.write_ledger()
        self.assertEqual(self.verify(), ({self.relative}, []))

    def test_named_noncode_artifact_requires_its_original_bytes(self):
        relative = "scripts/study/results_v1.json"
        artifact = self.root / relative
        artifact.write_text('{"saved":true}\n', encoding="utf-8")
        self.payload["preserved_files"].append({"path": relative, "bytes": artifact.stat().st_size,
                                               "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()})
        self.write_ledger()
        args = (self.root, [("scripts/study", self.ledger.name)])
        self.assertEqual(verify_frozen_sources(*args, additional_paths={relative}),
                         ({self.relative, relative}, []))
        artifact.write_text('{"saved":false}\n', encoding="utf-8")
        preserved, errors = verify_frozen_sources(*args, additional_paths={relative})
        self.assertNotIn(relative, preserved)
        self.assertTrue(errors)

    def test_same_size_changed_source_is_rejected(self):
        self.source.write_text("def dormant():\n    return 2\n", encoding="utf-8")
        preserved, errors = self.verify()
        self.assertFalse(preserved)
        self.assertTrue(errors)

    def test_missing_original_is_rejected(self):
        self.source.unlink()
        preserved, errors = self.verify()
        self.assertFalse(preserved)
        self.assertTrue(errors)

    def test_missing_ledger_is_rejected(self):
        self.ledger.unlink()
        self.assertTrue(self.verify()[1])

    def test_release_without_research_scope_needs_no_research_ledger(self):
        self.ledger.unlink()
        self.source.unlink()
        self.source.parent.rmdir()
        self.assertEqual(self.verify(), (set(), []))

    def test_missing_entire_source_scope_keeps_existing_ledger_obligations(self):
        self.source.unlink()
        self.source.parent.rmdir()
        self.assertTrue(self.verify()[1])

    def test_new_neighbor_is_not_preserved(self):
        other = self.source.with_name("neighbor_v2.py")
        other.write_text("def newly_unused():\n    return 1\n", encoding="utf-8")
        self.assertNotIn(other.relative_to(self.root).as_posix(), self.verify()[0])

    def test_duplicate_binding_is_rejected(self):
        self.payload["preserved_files"].append(dict(self.row))
        self.write_ledger()
        self.assertTrue(self.verify()[1])

    def test_invalid_sizes_and_ambiguous_json_never_preserve_a_source(self):
        self.source.write_bytes(b'x')
        valid = dict(self.row, bytes=1, sha256=hashlib.sha256(b'x').hexdigest())
        for size in (True, 1.0, -1, '1', None):
            with self.subTest(size=size):
                self.payload = {'preserved_files': [dict(valid, bytes=size)]}
                self.write_ledger()
                preserved, errors = self.verify()
                self.assertFalse(preserved)
                self.assertTrue(errors)
                self.assertFalse(_matches(self.source, dict(valid, bytes=size)))
        raw_row = json.dumps(valid)
        payloads = (
            '{"preserved_files":[],"preserved_files":[' + raw_row + ']}',
            '{"preserved_files":[' + raw_row[:-1] + ',"bytes":1}]}',
            '{"preserved_files":[' + raw_row + '],"value":NaN}',
            '{"preserved_files":[' + raw_row + '],"value":Infinity}',
        )
        for raw in payloads:
            with self.subTest(raw=raw):
                self.ledger.write_text(raw)
                preserved, errors = self.verify()
                self.assertFalse(preserved)
                self.assertTrue(errors)
        self.payload = {'preserved_files': [valid]}
        self.write_ledger()
        self.assertEqual(self.verify(), ({self.relative}, []))

    def test_escaping_path_is_rejected(self):
        self.row["path"] = "scripts/../../outside.py"
        self.write_ledger()
        self.assertTrue(self.verify()[1])

    def test_recorded_archive_move_is_verified(self):
        bundle = self.root / "history.tar.gz"
        with tarfile.open(bundle, "w:gz") as archive:
            archive.add(self.source, arcname=self.relative)
        self.source.unlink()
        self.payload.update(bundle=bundle.name,
                            bundle_sha256=hashlib.sha256(bundle.read_bytes()).hexdigest(),
                            archived_preserved_files={self.relative: {"member": self.relative,
                                                                     "sha256": self.row["sha256"]}})
        self.write_ledger()
        self.assertEqual(self.verify(), (set(), []))
        bundle.write_bytes(b"broken archive")
        self.assertTrue(self.verify()[1])

    def test_duplicate_archive_member_cannot_choose_a_preserved_last_entry(self):
        body = self.source.read_bytes()
        bundle = self.root / 'history.tar.gz'
        with tarfile.open(bundle, 'w:gz') as archive:
            for raw in (b'wrong original', body):
                member = tarfile.TarInfo(self.relative)
                member.size = len(raw)
                archive.addfile(member, io.BytesIO(raw))
        self.source.unlink()
        self.payload.update(bundle=bundle.name,
                            bundle_sha256=hashlib.sha256(bundle.read_bytes()).hexdigest(),
                            archived_preserved_files={self.relative: {'member': self.relative,
                                                                     'sha256': self.row['sha256']}})
        self.write_ledger()
        self.assertEqual(self.verify()[0], set())
        self.assertTrue(self.verify()[1])

    def test_preserved_source_and_ledger_cannot_cross_symlinks(self):
        body = self.source.read_bytes()
        target = self.source.with_name('actual.py')
        target.write_bytes(body)
        self.source.unlink()
        self.source.symlink_to(target)
        self.assertTrue(self.verify()[1])
        self.source.unlink()
        self.source.write_bytes(body)
        ledger_body = self.ledger.read_bytes()
        real_ledger = self.root / 'real-contract.json'
        real_ledger.write_bytes(ledger_body)
        self.ledger.unlink()
        self.ledger.symlink_to(real_ledger)
        self.assertTrue(self.verify()[1])
        self.ledger.unlink()
        self.ledger.write_bytes(ledger_body)
        folder = self.source.parent / 'linked'
        folder.symlink_to(self.source.parent, target_is_directory=True)
        self.row['path'] = (folder / self.source.name).relative_to(self.root).as_posix()
        self.write_ledger()
        self.assertTrue(self.verify()[1])

    def test_maintenance_update_is_verified_but_mutable(self):
        self.source.write_text("def active():\n    return 2\n", encoding="utf-8")
        self.payload["maintenance_tool_updates"] = {
            self.relative: {"original_sha256": self.row["sha256"],
                            "current_sha256": hashlib.sha256(self.source.read_bytes()).hexdigest()}}
        self.write_ledger()
        self.assertEqual(self.verify(), (set(), []))
        self.source.unlink()
        self.assertTrue(self.verify()[1])

    def test_filename_gate_blocks_unbound_neighbor_and_corruption(self):
        gate = _load("audit_filename_versioning")
        with patch.object(gate, "PROJECT_ROOT", self.root), patch.object(gate, "SCRIPTS_DIR", self.root / "scripts"), \
                patch.object(gate, "verify_frozen_sources", side_effect=lambda root: self.verify()), \
                patch.object(sys, "argv", ["audit_filename_versioning.py", "--strict"]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(), 0)
            other = self.source.with_name("neighbor_v2.py")
            other.write_text("pass\n", encoding="utf-8")
            self.assertEqual(gate.main(), 1)
            other.unlink()
            self.source.write_text("pass\n", encoding="utf-8")
            self.assertEqual(gate.main(), 1)

    def test_dead_gate_blocks_unbound_function_and_corruption(self):
        gate = _load("check_dead_code")
        with patch.object(gate, "PROJECT_ROOT", self.root), \
                patch.object(gate, "source_python_files", side_effect=lambda: sorted((self.root / "scripts").rglob("*.py"))), \
                patch.object(gate, "_load_baseline", return_value=(set(), None)), \
                patch.object(gate, "verify_frozen_sources", side_effect=lambda root: self.verify()), \
                patch.object(sys, "argv", ["check_dead_code.py", "--strict"]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(), 0)
            other = self.source.with_name("neighbor.py")
            other.write_text("def newly_unused():\n    return 1\n", encoding="utf-8")
            self.assertEqual(gate.main(), 1)
            other.unlink()
            self.source.write_text("def changed():\n    return 1\n", encoding="utf-8")
            self.assertEqual(gate.main(), 1)

    def test_directory_gate_checks_bound_artifact_and_unbound_neighbor(self):
        gate = _load("check_directory_policy")
        relative = "scripts/study/measurement_v1.json"
        artifact = self.root / relative
        artifact.write_text('{"result":1}\n', encoding="utf-8")
        self.payload["preserved_files"].append({"path": relative, "bytes": artifact.stat().st_size,
                                               "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()})
        self.write_ledger()
        def verify(root, additional_paths):
            return verify_frozen_sources(root, [("scripts/study", self.ledger.name)],
                                         additional_paths=additional_paths)
        # These unrelated checks have separate ownership/name fixtures. Keep the
        # real version scan and preservation verifier at this gate boundary.
        unrelated = ("check_archive_directories", "check_empty_directories", "check_directory_naming",
                     "check_spec_naming_consistency", "check_broken_links", "check_functional_axis",
                     "check_repo_root_entries")
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(gate, "PROJECT_ROOT", self.root))
            stack.enter_context(patch.object(gate, "verify_frozen_sources", side_effect=verify))
            stack.enter_context(patch.object(sys, "argv", ["check_directory_policy.py", "--strict"]))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            for name in unrelated:
                stack.enter_context(patch.object(gate, name, return_value=[]))
            self.assertEqual(gate.main(), 0)
            neighbor = artifact.with_name("measurement_v2.json")
            neighbor.write_text('{"result":2}\n', encoding="utf-8")
            self.assertEqual(gate.main(), 1)
            neighbor.unlink()
            artifact.write_text('{"result":2}\n', encoding="utf-8")
            self.assertEqual(gate.main(), 1)
            self.ledger.unlink()
            self.assertEqual(gate.main(), 1)


class SnapshotArchiveTests(unittest.TestCase):
    """Old snapshot retention never grants mutable successors the old role."""

    def setUp(self):
        FrozenSourceTests.setUp(self)
        self.original = self.source.read_bytes()
        self.bundle = self.root / "snapshot.tar.gz"
        self.payload = {"members": {self.relative: {k: v for k, v in self.row.items() if k != "path"}}}
        self.snapshot([(self.relative, self.original)])

    write_ledger = FrozenSourceTests.write_ledger
    verify = FrozenSourceTests.verify

    def snapshot(self, members):
        with tarfile.open(self.bundle, "w:gz") as archive:
            for name, body in members:
                member = tarfile.TarInfo(name)
                member.size = len(body)
                archive.addfile(member, io.BytesIO(body))
        self.payload["archive"] = {"path": self.bundle.name, "bytes": self.bundle.stat().st_size,
                                   "sha256": hashlib.sha256(self.bundle.read_bytes()).hexdigest()}
        self.write_ledger()

    # Original no-archive contracts remain covered in FrozenSourceTests.
    # Authenticated snapshots retain the earlier identity separately.
    def test_changed_current_does_not_borrow_retained_original_role(self):
        self.source.write_text("def dormant():\n    return 2\n", encoding="utf-8")
        self.assertEqual(self.verify(), (set(), []))

    def test_original_retained_only_in_authenticated_archive(self):
        self.source.unlink()
        self.assertEqual(self.verify(), (set(), []))

    def test_missing_entire_source_scope_keeps_existing_ledger_obligations(self):
        self.source.unlink()
        self.source.parent.rmdir()
        self.assertEqual(self.verify(), (set(), []))
        self.bundle.unlink()
        self.assertTrue(self.verify()[1])

    def test_archive_envelope_and_member_are_required_even_when_live_original_matches(self):
        self.bundle.write_bytes(b"broken")
        self.assertTrue(self.verify()[1])

    def test_rehashed_wrong_member_bytes_fail(self):
        self.source.write_bytes(b"new current implementation")
        self.snapshot([(self.relative, b"wrong historical bytes")])
        preserved, errors = self.verify()
        self.assertFalse(preserved)
        self.assertTrue(errors)

    def test_correct_bytes_under_wrong_member_name_fail(self):
        self.snapshot([("elsewhere/producer_v1.py", self.original)])
        self.assertTrue(self.verify()[1])

    def test_duplicate_snapshot_members_fail(self):
        self.snapshot([(self.relative, self.original), (self.relative, self.original)])
        self.assertTrue(self.verify()[1])

    def test_nonregular_snapshot_member_fails(self):
        with tarfile.open(self.bundle, "w:gz") as archive:
            member = tarfile.TarInfo(self.relative)
            member.type = tarfile.SYMTYPE
            member.linkname = "some-other-copy"
            archive.addfile(member)
        self.payload["archive"]["bytes"] = self.bundle.stat().st_size
        self.payload["archive"]["sha256"] = hashlib.sha256(self.bundle.read_bytes()).hexdigest()
        self.write_ledger()
        self.assertTrue(self.verify()[1])

    def test_wrong_envelope_size_fails(self):
        self.payload["archive"]["bytes"] += 1
        self.write_ledger()
        self.assertTrue(self.verify()[1])

    def test_snapshot_archive_cannot_cross_symlink(self):
        real = self.bundle.with_name("actual.tar.gz")
        self.bundle.rename(real)
        self.bundle.symlink_to(real)
        self.assertTrue(self.verify()[1])

    def test_snapshot_archive_cannot_escape_repository(self):
        self.payload["archive"]["path"] = "../snapshot.tar.gz"
        self.write_ledger()
        self.assertTrue(self.verify()[1])

    def test_named_document_uses_exact_archived_identity_but_current_is_mutable(self):
        relative = "docs/study/README.md"
        body = b"Historical entrypoint.\n"
        path = self.root / relative
        path.parent.mkdir(parents=True)
        path.write_bytes(b"Current entrypoint.\n")
        self.payload["members"][relative] = {"bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}
        self.snapshot([(self.relative, self.original), (relative, body)])
        self.assertEqual(verify_frozen_sources(self.root, [("scripts/study", self.ledger.name)],
                                             additional_paths={relative}), ({self.relative}, []))

    def test_changed_current_never_borrows_filename_preservation_role(self):
        self.source.write_bytes(b"def newly_unused():\n    return 2\n")
        gate = _load("audit_filename_versioning")
        with patch.object(gate, "PROJECT_ROOT", self.root), patch.object(gate, "SCRIPTS_DIR", self.root / "scripts"), \
                patch.object(gate, "verify_frozen_sources", side_effect=lambda root: self.verify()), \
                patch.object(sys, "argv", ["audit_filename_versioning.py", "--strict"]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gate.main(), 1)


class HistoricalArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.scope = self.root / "logs/publication/paper/ongoing/study"
        self.scope.mkdir(parents=True)
        self.artifact = self.scope / "producer_v1.py"
        self.artifact.write_text("print('first result')\n", encoding="utf-8")
        self.relative = self.artifact.relative_to(self.root).as_posix()
        self.authority = self.scope / 'authority.json'
        self.authority.write_text('{}')
        self.evidence_roots = (self.authority.relative_to(self.root).as_posix(),)

    def check(self, *others):
        return historical_artifact_bindings(self.root, {self.relative, *others}, evidence_roots=self.evidence_roots)

    def authorize(self, path):
        payload = json.loads(self.authority.read_text())
        payload[path.relative_to(self.root).as_posix()] = {
            'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        self.authority.write_text(json.dumps(payload))

    def receipt(self, value, name="manifest.json"):
        path = self.scope / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
        self.authorize(path)
        return path

    def test_unregistered_neighbor_and_mutual_pins_do_not_create_authority(self):
        first, second = self.scope / 'untrusted.json', self.scope / 'also-untrusted.json'
        first.write_text(json.dumps({'path': self.relative,
                                    'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}))
        second.write_text(json.dumps({'path': first.relative_to(self.root).as_posix(),
                                     'sha256': hashlib.sha256(first.read_bytes()).hexdigest()}))
        self.assertEqual(self.check(), ({}, {}, []))
        first.write_text(json.dumps({'files': {self.relative: {'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}},
                                     'peer': {'path': second.relative_to(self.root).as_posix(),
                                              'sha256': hashlib.sha256(second.read_bytes()).hexdigest()}}))
        self.assertEqual(self.check(), ({}, {}, []))

    def test_writer_contract_and_identity_use_one_source_read(self):
        producer = self.root / 'scripts/publication/paper/ongoing/study/producer.py'
        producer.parent.mkdir(parents=True)
        original = ("from pathlib import Path\nimport hashlib,json\n"
                    "value={'producer_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}\n"
                    "Path('producer_v1.py').write_text(json.dumps(value))\n").encode()
        producer.write_bytes(original)
        self.artifact.write_text(json.dumps({'producer_sha256': hashlib.sha256(original).hexdigest()}))
        native_read = Path.read_bytes
        reads = []
        def read(path):
            raw = native_read(path)
            if path == producer:
                reads.append(path)
                producer.write_bytes(original + b'# newer generation\n')
            return raw
        def text(path, encoding=None, errors=None):
            return read(path).decode(encoding or 'utf-8', errors or 'strict')
        with patch.object(Path, 'read_bytes', read), patch.object(Path, 'read_text', text):
            verified, roles, errors = historical_artifact_bindings(
                self.root, {self.relative}, {producer.relative_to(self.root).as_posix()})
        self.assertEqual(reads, [producer])
        self.assertFalse(verified or errors)
        self.assertIn(self.relative, roles)

    def test_malformed_authenticated_child_never_adds_evidence_edges(self):
        child = self.scope / 'child.json'
        binding = json.dumps({'path': self.relative,
                              'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()})
        for raw in (binding[:-1] + ',"path":' + json.dumps(self.relative) + '}',
                    binding[:-1] + ',"measurement":NaN}', binding + 'invalid'):
            with self.subTest(raw=raw):
                child.write_text(raw)
                self.authority.write_text(json.dumps({child.name: {
                    'bytes': child.stat().st_size, 'sha256': hashlib.sha256(child.read_bytes()).hexdigest()}}))
                verified, roles, errors = self.check()
                self.assertFalse(verified or roles)
                self.assertTrue(errors)

    def test_cross_track_absolute_and_symlink_evidence_cannot_gain_authority(self):
        foreign = self.scope.parent / 'other' / 'foreign.json'
        foreign.parent.mkdir()
        foreign.write_text(json.dumps({'path': self.relative,
                                      'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}))
        linked = self.scope / 'linked'
        linked.symlink_to(foreign.parent, target_is_directory=True)
        for name in (str(foreign), foreign.relative_to(self.root).as_posix(),
                     (linked / foreign.name).relative_to(self.root).as_posix()):
            with self.subTest(name=name):
                self.authority.write_text(json.dumps({name: {
                    'sha256': hashlib.sha256(foreign.read_bytes()).hexdigest()}}))
                self.assertEqual(self.check(), ({}, {}, []))

    def test_evidence_root_itself_must_obey_track_and_symlink_boundaries(self):
        foreign = self.scope.parent / 'other' / 'authority.json'
        foreign.parent.mkdir()
        foreign.write_text(json.dumps({'path': self.relative,
                                      'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}))
        linked = self.scope / 'linked'
        linked.symlink_to(foreign.parent, target_is_directory=True)
        leaf = self.scope / 'linked-root.json'
        leaf.symlink_to(foreign)
        for path in (linked / foreign.name, leaf):
            with self.subTest(path=str(path)):
                verified, roles, errors = historical_artifact_bindings(
                    self.root, {self.relative}, evidence_roots=(path.relative_to(self.root).as_posix(),))
                self.assertFalse(verified or roles)
                self.assertTrue(errors)

    def test_authenticated_code_digest_proves_source_content_only(self):
        code = self.scope / 'old' / 'code_snapshot.py'
        code.parent.mkdir()
        code.write_text("from pathlib import Path\nPath('result_v1.json').write_text('first')\n")
        digest = hashlib.sha256(code.read_bytes()).hexdigest()
        self.authority.write_text(json.dumps({'previous_code_sha256': digest}))
        scopes = {self.scope.relative_to(self.root)}
        records, tracks, sources, errors = _authenticated_records(self.root, scopes, {}, self.evidence_roots)
        self.assertIn((code, digest), sources)
        self.assertEqual(errors, [])
        # Digest-only source authentication grants neither an artifact's path
        # nor arbitrary adjacent code, even when the filenames suggest history.
        self.assertEqual(self.check(), ({}, {}, []))
        code.write_text(code.read_text() + '# changed\n')
        self.assertNotIn((code, hashlib.sha256(code.read_bytes()).hexdigest()),
                         _authenticated_records(self.root, scopes, {}, self.evidence_roots)[2])
        self.authority.write_text('{}')
        (self.scope / 'neighbor.json').write_text(json.dumps({'previous_code_sha256': hashlib.sha256(code.read_bytes()).hexdigest()}))
        self.assertNotIn((code, hashlib.sha256(code.read_bytes()).hexdigest()),
                         _authenticated_records(self.root, scopes, {}, self.evidence_roots)[2])

    def status_snapshot(self, raw, original=None):
        return {
            'original_path': original or (self.scope / 'status.json').relative_to(self.root).as_posix(),
            'sha256': hashlib.sha256(raw).hexdigest(), 'encoding': 'base64',
            'content': base64.b64encode(raw).decode('ascii'),
            'restore': 'Decode content to recover the exact original status; historical state, not current work.'}

    def test_root_status_snapshot_binds_original_and_keeps_both_logical_versions(self):
        self.authority = self.scope / 'maintenance' / 'consolidation.json'
        self.authority.parent.mkdir()
        self.evidence_roots = (self.authority.relative_to(self.root).as_posix(),)
        current = self.scope / 'status.json'
        current_raw = b'{"current_status":true}\n'
        current.write_bytes(current_raw)
        original_prefix = self.scope / 'previous'
        old_relative = (original_prefix / self.artifact.name).relative_to(self.root).as_posix()
        historical_raw = json.dumps({'development_release': {'archive': {
            'path': old_relative, 'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()},
            'bytes': self.artifact.stat().st_size}}).encode()
        mappings = {original_prefix.relative_to(self.root).as_posix():
                    self.scope.relative_to(self.root).as_posix()}
        payload = {'previous_status_snapshot': self.status_snapshot(
            historical_raw, (original_prefix / 'status.json').relative_to(self.root).as_posix()),
            'path_prefix_map': mappings,
            'current': {'path': current.relative_to(self.root).as_posix(), 'bytes': len(current_raw),
                        'sha256': hashlib.sha256(current_raw).hexdigest()}}
        self.authority.write_text(json.dumps(payload))
        documents, _, _, errors = _authenticated_records(
            self.root, {self.scope.relative_to(self.root)}, mappings, self.evidence_roots)
        self.assertEqual({raw for (path, _), raw in documents.items() if path == current},
                         {current_raw, historical_raw})
        self.assertEqual(errors, [])
        self.assertEqual(current.read_bytes(), current_raw)
        verified, roles, errors = self.check()
        self.assertIn(self.relative, verified)
        self.assertEqual(roles, {})
        self.assertEqual(errors, [])
        self.assertEqual(current.read_bytes(), current_raw)

    def test_declared_root_status_snapshot_rejects_malformed_frames_and_inner_json(self):
        binding = {'path': self.relative, 'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}
        raw = json.dumps(binding).encode()
        frame = self.status_snapshot(raw)
        invalid = [
            ('frame-list', []), ('frame-null', None),
            ('missing-key', {k: v for k, v in frame.items() if k != 'restore'}),
            ('extra-key', dict(frame, unknown='extra')),
            ('extra-bytes', dict(frame, bytes=len(raw))), ('extra-size', dict(frame, size=len(raw) + 1)),
            ('encoding', dict(frame, encoding='utf-8')),
            ('invalid-base64', dict(frame, content=frame['content'] + '$')),
            ('non-ascii-base64', dict(frame, content='한글')),
            ('wrong-hash', dict(frame, sha256='0' * 64)),
            ('hash-type', dict(frame, sha256=1)), ('content-type', dict(frame, content=[])),
            ('restore-type', dict(frame, restore=True)),
        ]
        duplicate = raw[:-1] + b',"path":' + json.dumps(self.relative).encode() + b'}'
        bad_json = {'duplicate-key': duplicate, 'nan': raw[:-1] + b',"value":NaN}',
                    'infinity': raw[:-1] + b',"value":Infinity}',
                    'negative-infinity': raw[:-1] + b',"value":-Infinity}',
                    'trailing-json': raw + b'{}', 'not-json': b'invalid',
                    'list': b'[]', 'scalar': b'1', 'string': b'"status"', 'null': b'null'}
        invalid.extend((name, self.status_snapshot(value)) for name, value in bad_json.items())
        for name, bad_frame in invalid:
            with self.subTest(name=name):
                self.authority.write_text(json.dumps({'previous_status_snapshot': bad_frame}))
                verified, roles, errors = self.check()
                self.assertFalse(verified or roles)
                self.assertTrue(errors)

    def test_root_status_snapshot_requires_exact_original_status_track(self):
        raw = json.dumps({'path': self.relative,
                          'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}).encode()
        valid = (self.scope / 'status.json').relative_to(self.root).as_posix()
        paths = {
            'other-json': (self.scope / 'other.json').relative_to(self.root).as_posix(),
            'other-track': 'logs/publication/paper/ongoing/other/status.json',
            'other-axis': 'scripts/publication/paper/ongoing/study/status.json',
            'absolute': str(self.scope / 'status.json'), 'escape': valid.replace('/study/', '/study/../'),
            'double-slash': valid.replace('/study/', '//study/'),
            'dot-segment': valid.replace('/study/', '/study/./'), 'nul': valid + '\x00',
        }
        for name, original in paths.items():
            with self.subTest(name=name):
                self.authority.write_text(json.dumps({'previous_status_snapshot': self.status_snapshot(raw, original)}))
                verified, roles, errors = self.check()
                self.assertFalse(verified or roles)
                self.assertTrue(errors)
        for destination in (valid.replace('status.json', 'other.json'),
                            valid.replace('logs/', 'scripts/', 1)):
            with self.subTest(restored=destination):
                self.authority.write_text(json.dumps({'previous_status_snapshot': self.status_snapshot(raw)}))
                documents, _, _, errors = _authenticated_records(
                    self.root, {self.scope.relative_to(self.root)}, {valid: destination}, self.evidence_roots)
                self.assertEqual({path for path, _ in documents}, set())
                self.assertTrue(errors)

    def test_root_status_snapshot_cannot_cross_original_or_restored_symlinks(self):
        raw = json.dumps({'path': self.relative,
                          'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}).encode()
        real = self.scope / 'real'
        real.mkdir()
        (real / 'status.json').write_bytes(b'{"current":true}')
        leaf = self.scope / 'status.json'
        leaf.symlink_to(real / 'status.json')
        parent = self.scope / 'linked'
        parent.symlink_to(real, target_is_directory=True)
        for path in (leaf, parent / 'status.json'):
            with self.subTest(path=path):
                frame = self.status_snapshot(raw, path.relative_to(self.root).as_posix())
                self.authority.write_text(json.dumps({'previous_status_snapshot': frame}))
                verified, roles, errors = self.check()
                self.assertFalse(verified or roles)
                self.assertTrue(errors)
        # A safe original coordinate cannot borrow a symlink after restoration.
        original = self.scope / 'previous' / 'status.json'
        self.authority.write_text(json.dumps({'previous_status_snapshot': self.status_snapshot(
            raw, original.relative_to(self.root).as_posix())}))
        mappings = {(self.scope / 'previous').relative_to(self.root).as_posix():
                    self.scope.relative_to(self.root).as_posix()}
        documents, _, _, errors = _authenticated_records(
            self.root, {self.scope.relative_to(self.root)}, mappings, self.evidence_roots)
        self.assertNotIn((leaf, hashlib.sha256(raw).hexdigest()), documents)
        self.assertTrue(errors)

    def test_encoded_neighbors_general_payloads_and_nested_snapshots_grant_no_authority(self):
        raw = json.dumps({'path': self.relative,
                          'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}).encode()
        frame = self.status_snapshot(raw)
        untrusted = self.scope / 'unregistered.json'
        untrusted.write_text(json.dumps({'previous_status_snapshot': frame}))
        self.assertEqual(self.check(), ({}, {}, []))
        for payload in (frame, {'encoded_record': frame},
                        {'wrapper': {'previous_status_snapshot': frame}}):
            with self.subTest(payload=payload):
                self.authority.write_text(json.dumps(payload))
                self.assertEqual(self.check(), ({}, {}, []))
        # Even an authenticated child is not a declared evidence root.
        self.authority.write_text('{}')
        self.receipt({'previous_status_snapshot': frame}, 'child.json')
        self.assertEqual(self.check(), ({}, {}, []))

    def test_archive_authenticated_public_record_does_not_trust_its_neighbors(self):
        with tempfile.TemporaryDirectory(dir=self.root) as external_dir:
            public = Path(external_dir)
            (public / '.git').mkdir()
            producer = public / 'registered.py'
            producer.write_text('pass\n')
            bound = public / 'bound.json'
            bound.write_text(json.dumps({'path': self.relative,
                                        'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}))
            neighbor = public / 'unregistered.json'
            neighbor.write_text(bound.read_text())
            unregistered_source = public / 'unregistered.py'
            unregistered_source.write_text('pass\n')
            private_member = self.scope / 'archived' / 'provenance.json'
            metadata = {'protected_469': {'sha256_by_public_relative_path': {
                'bound.json': hashlib.sha256(bound.read_bytes()).hexdigest(),
                '../unregistered.json': hashlib.sha256(neighbor.read_bytes()).hexdigest()}}}
            raw = json.dumps(metadata).encode()
            archive = self.scope / 'history.tar'

            def write_archive(duplicate=False):
                with tarfile.open(archive, 'w') as stream:
                    for _ in range(2 if duplicate else 1):
                        member = tarfile.TarInfo(private_member.relative_to(self.root).as_posix())
                        member.size = len(raw)
                        stream.addfile(member, io.BytesIO(raw))

            write_archive()
            payload = {'external_scientific_sources': [{
                'canonical_path': str(producer), 'sha256': hashlib.sha256(producer.read_bytes()).hexdigest()}],
                'bundle': archive.relative_to(self.root).as_posix(),
                'bundle_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                'members': [{'path': private_member.relative_to(self.root).as_posix(),
                             'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}]}
            self.authority.write_text(json.dumps(payload))

            def graph():
                return _authenticated_records(self.root, {self.scope.relative_to(self.root)}, {}, self.evidence_roots)

            documents, tracks, sources, errors = graph()
            self.assertEqual({path for path, _ in documents}, {self.authority, private_member, bound})
            self.assertEqual({path for path, _ in sources}, {producer, self.artifact})
            self.assertEqual(errors, [])
            archive.write_bytes(archive.read_bytes() + b'changed')
            self.assertNotIn(bound, {path for path, _ in graph()[0]})
            write_archive(duplicate=True)
            payload['bundle_sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.authority.write_text(json.dumps(payload))
            self.assertNotIn(bound, {path for path, _ in graph()[0]})
            # A neighboring declaration of the same schema cannot replace the
            # authenticated archive member that supplied the protected map.
            self.authority.write_text('{}')
            (self.scope / 'self-claimed.json').write_bytes(raw)
            self.assertEqual({path for path, _ in graph()[0]}, {self.authority})

    def test_distinct_authenticated_versions_at_one_coordinate_are_retained(self):
        metadata = self.scope / 'earlier' / 'manifest.json'
        source = self.scope / 'earlier' / 'producer.py'
        metadata.parent.mkdir()
        current = json.dumps({'path': self.relative, 'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}).encode()
        previous = b'{"previous_code_sha256":"' + hashlib.sha256(b'pass\n').hexdigest().encode() + b'"}'
        source_current, source_previous = b'print("current")\n', b'pass\n'
        metadata.write_bytes(current)
        source.write_bytes(source_current)
        archive = self.scope / 'previous.tar'
        rows = []
        with tarfile.open(archive, 'w') as stream:
            for path, raw in ((metadata, previous), (source, source_previous)):
                member = tarfile.TarInfo(path.relative_to(self.root).as_posix())
                member.size = len(raw)
                stream.addfile(member, io.BytesIO(raw))
                rows.append({'path': member.name, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
        self.authority.write_text(json.dumps({
            'current': {path.relative_to(self.root).as_posix(): {
                'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
                for path, raw in ((metadata, current), (source, source_current))},
            'bundle': archive.relative_to(self.root).as_posix(),
            'bundle_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'members': rows}))
        documents, tracks, sources, errors = _authenticated_records(
            self.root, {self.scope.relative_to(self.root)}, {}, self.evidence_roots)
        self.assertEqual({raw for (path, _), raw in documents.items() if path == metadata}, {current, previous})
        self.assertEqual({raw for (path, _), (raw, _) in sources.items() if path == source},
                         {source_current, source_previous})
        self.assertFalse(errors)
        # An authenticated old document can still bind today's unchanged
        # artifact; no assertion selects one historical version as current.
        self.assertIn(self.relative, self.check()[0])

    def test_zip_evidence_requires_whole_archive_and_unique_regular_member(self):
        metadata = self.scope / 'previous' / 'manifest.json'
        raw = json.dumps({'path': self.relative, 'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}).encode()
        archive = self.scope / 'previous.zip'
        for mode in ('regular', 'duplicate', 'symlink', 'wrong-size', 'wrong-hash', 'changed-archive'):
            with self.subTest(mode=mode):
                with zipfile.ZipFile(archive, 'w') as stream:
                    item = zipfile.ZipInfo(metadata.relative_to(self.root).as_posix())
                    if mode == 'symlink':
                        item.create_system = 3
                        item.external_attr = 0o120777 << 16
                    stream.writestr(item, raw)
                    if mode == 'duplicate':
                        with self.assertWarns(UserWarning):
                            stream.writestr(item.filename, raw)
                payload = {'archive': {'path': archive.relative_to(self.root).as_posix(),
                                       'bytes': archive.stat().st_size,
                                       'sha256': hashlib.sha256(archive.read_bytes()).hexdigest()},
                           'members': [{'path': metadata.relative_to(self.root).as_posix(),
                                        'bytes': len(raw) + (mode == 'wrong-size'),
                                        'sha256': '0' * 64 if mode == 'wrong-hash' else hashlib.sha256(raw).hexdigest()}]}
                self.authority.write_text(json.dumps(payload))
                if mode == 'changed-archive':
                    archive.write_bytes(archive.read_bytes() + b'changed')
                verified, roles, errors = self.check()
                self.assertEqual(self.relative in verified, mode == 'regular')
                self.assertFalse(roles)
                self.assertEqual(bool(errors), mode != 'regular')

    def test_nested_catalog_queries_keep_verified_members_without_neighbor_authority(self):
        selected = self.scope / 'old' / 'selected.json'
        unrelated = self.scope / 'old' / 'unrelated.json'
        producer = self.scope / 'old' / 'producer.py'
        binding = json.dumps({'path': self.relative,
                              'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}).encode()
        rows = []
        archive = self.scope / 'restoration.tar'
        with tarfile.open(archive, 'w') as stream:
            for path, raw in ((selected, binding), (unrelated, b'{"unrelated":true}'),
                              (producer, b'print("producer")\n')):
                member = tarfile.TarInfo(path.relative_to(self.root).as_posix())
                member.size = len(raw)
                stream.addfile(member, io.BytesIO(raw))
                rows.append({'path': member.name, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()})
        payload = {'restoration': {'path': archive.relative_to(self.root).as_posix(),
                                   'bytes': archive.stat().st_size,
                                   'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'members': rows}}
        self.authority.write_text(json.dumps(payload))
        query = lambda raw: self.artifact.name.encode() in raw
        documents, tracks, sources, errors = _authenticated_records(
            self.root, {self.scope.relative_to(self.root)}, {}, self.evidence_roots, archive_query=query)
        self.assertIn(selected, {path for path, _ in documents})
        self.assertNotIn(unrelated, {path for path, _ in documents})
        self.assertIn(producer, {path for path, _ in sources})
        self.assertFalse(errors)
        self.assertIn(self.relative, self.check()[0])
        # Neither a correct member digest in an unregistered neighboring
        # catalog nor an altered whole archive authenticates its children.
        neighbor = self.scope / 'self-claimed.json'
        neighbor.write_text(json.dumps(payload))
        self.authority.write_text('{}')
        self.assertFalse(self.check()[0])
        self.authority.write_text(json.dumps(payload))
        archive.write_bytes(archive.read_bytes() + b'changed')
        self.assertFalse(self.check()[0])

    def test_catalog_binding_requires_whole_archive_and_exact_regular_member(self):
        artifact = self.artifact.with_name('execution_v1.log')
        artifact.write_bytes(b'first attempt\n')
        relative = artifact.relative_to(self.root).as_posix()
        raw = artifact.read_bytes()
        archive = self.scope / 'restoration.zip'
        for mode in ('regular', 'changed-archive', 'wrong-member', 'duplicate', 'symlink'):
            with self.subTest(mode=mode):
                with zipfile.ZipFile(archive, 'w') as stream:
                    item = zipfile.ZipInfo(relative)
                    if mode == 'symlink':
                        item.create_system = 3
                        item.external_attr = 0o120777 << 16
                    stream.writestr(item, b'other attempt\n' if mode == 'wrong-member' else raw)
                    if mode == 'duplicate':
                        with self.assertWarns(UserWarning):
                            stream.writestr(relative, raw)
                self.authority.write_text(json.dumps({'restoration': {
                    'path': archive.relative_to(self.root).as_posix(),
                    'bytes': archive.stat().st_size,
                    'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                    'members': [{'path': relative, 'bytes': len(raw),
                                 'sha256': hashlib.sha256(raw).hexdigest()}]}}))
                if mode == 'changed-archive':
                    archive.write_bytes(archive.read_bytes() + b'changed')
                verified, roles, errors = self.check(relative)
                self.assertEqual(relative in verified, mode == 'regular')
                self.assertFalse(roles)
                self.assertEqual(bool(errors), mode != 'regular')

    def test_ordinary_archive_member_observations_are_not_catalog_authorities(self):
        observations = (
            {'archive': {'exists': False}, 'members': ['word/document.xml']},
            {'path': 'data/corpus/source.docx', 'bytes': 42, 'sha256': '3' * 64,
             'members': [{'name': 'word/document.xml', 'bytes': 20}]},
            {'archive': {}, 'members': {'word/document.xml': 20}},
            {'path': 'data/corpus/source.docx', 'bytes': 42, 'sha256': '3' * 64,
             'members': [{'path': 'word/document.xml', 'bytes': 20, 'sha256': '4' * 64}]},
        )
        for observation in observations:
            with self.subTest(observation=observation):
                self.authority.write_text(json.dumps(observation))
                self.assertEqual(self.check(), ({}, {}, []))

    def test_original_path_members_and_declared_symlinks_keep_distinct_roles(self):
        archive = self.scope / 'restoration.tar'
        alias = self.artifact.with_name('alias_v1.py')
        alias.write_bytes(self.artifact.read_bytes())
        alias_relative = alias.relative_to(self.root).as_posix()
        raw = self.artifact.read_bytes()
        for mode in ('symlink', 'wrong-target', 'duplicate', 'regular', 'hardlink'):
            with self.subTest(mode=mode):
                with tarfile.open(archive, 'w') as stream:
                    member = tarfile.TarInfo(self.relative)
                    member.size = len(raw)
                    stream.addfile(member, io.BytesIO(raw))
                    link = tarfile.TarInfo(alias_relative)
                    link.type = tarfile.REGTYPE if mode == 'regular' else (tarfile.LNKTYPE if mode == 'hardlink' else tarfile.SYMTYPE)
                    link.linkname = 'different.py' if mode == 'wrong-target' else self.artifact.name
                    stream.addfile(link)
                    if mode == 'duplicate':
                        stream.addfile(link)
                self.authority.write_text(json.dumps({
                    'bundle': archive.relative_to(self.root).as_posix(),
                    'bundle_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                    'members': [
                        {'original_path': self.relative, 'member': self.relative,
                         'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()},
                        {'path': alias_relative, 'symlink': self.artifact.name}]}))
                verified, roles, errors = self.check(alias_relative)
                self.assertIn(self.relative, verified)
                self.assertNotIn(alias_relative, verified)
                self.assertFalse(roles)
                self.assertEqual(bool(errors), mode != 'symlink')

    def test_malformed_catalog_cannot_borrow_member_path_hash_authority(self):
        archive = self.scope / 'restoration.zip'
        raw = self.artifact.read_bytes()
        with zipfile.ZipFile(archive, 'w') as stream:
            stream.writestr(self.relative, raw)
        archive_raw = archive.read_bytes()
        original = {'path': archive.relative_to(self.root).as_posix(),
                    'bytes': archive.stat().st_size,
                    'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                    'members': [{'path': self.relative, 'bytes': len(raw),
                                 'sha256': hashlib.sha256(raw).hexdigest()}]}
        self.authority.write_text(json.dumps({'restoration': original}))
        self.assertIn(self.relative, self.check()[0])
        for change in ('missing-bytes', 'extra-untyped-row', 'untyped-members',
                       'invalid-sha', 'noninteger-bytes', 'invalid-member-size',
                       'invalid-member-sha', 'invalid-member-path'):
            for changed_archive in (False, True):
                with self.subTest(change=change, changed_archive=changed_archive):
                    payload = json.loads(json.dumps(original))
                    if change == 'missing-bytes':
                        del payload['bytes']
                    elif change == 'extra-untyped-row':
                        payload['members'].append({'name': 'metadata'})
                    elif change == 'untyped-members':
                        payload['members'] = {'metadata': 'untyped', self.relative: original['members'][0]}
                    elif change == 'invalid-sha':
                        payload['sha256'] = None
                    elif change == 'noninteger-bytes':
                        payload['bytes'] = True
                    elif change == 'invalid-member-size':
                        payload['members'][0]['bytes'] = True
                    elif change == 'invalid-member-sha':
                        payload['members'][0]['sha256'] = None
                    else:
                        payload['members'][0]['path'] = []
                    archive.write_bytes(archive_raw + (b'changed' if changed_archive else b''))
                    self.authority.write_text(json.dumps({'restoration': payload}))
                    verified, roles, errors = self.check()
                    self.assertFalse(verified or roles)
                    self.assertTrue(errors)

    def test_exact_member_map_and_new_neighbor(self):
        self.receipt({"files": {self.artifact.name: {
            "bytes": self.artifact.stat().st_size,
            "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()}}})
        neighbor = self.artifact.with_name("stray_v99.py")
        neighbor.write_text("pass\n", encoding="utf-8")
        verified, observed, errors = self.check(neighbor.relative_to(self.root).as_posix())
        self.assertEqual(set(verified), {self.relative})
        self.assertEqual((observed, errors), ({}, []))
        self.artifact.write_text("print('other result')\n", encoding="utf-8")
        self.assertFalse(self.check()[0])
        self.assertTrue(self.check()[2])

    def test_named_hash_cannot_borrow_an_unrelated_digest(self):
        self.receipt({"render_snapshot": self.artifact.name,
                      "source_values_sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()})
        self.assertEqual(self.check(), ({}, {}, []))

    def test_named_snapshot_hash_is_verified(self):
        self.receipt({"render_snapshot": self.artifact.name,
                      "render_sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()})
        self.assertEqual(set(self.check()[0]), {self.relative})

    def test_manifest_name_is_relative_to_its_own_record_directory(self):
        self.receipt({'files': [{'name': self.artifact.name,
                                'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}]})
        self.assertEqual(set(self.check()[0]), {self.relative})
        (self.scope / 'manifest.json').unlink()
        self.receipt({'files': [{'name': self.artifact.name,
                                'sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest()}]},
                     'unrelated/manifest.json')
        self.assertEqual(self.check(), ({}, {}, []))

    def test_byte_binding_does_not_depend_on_ledger_filename(self):
        self.receipt({"path": self.relative, "bytes": self.artifact.stat().st_size,
                      "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()}, "frozen-before-review.json")
        self.assertEqual(set(self.check()[0]), {self.relative})

    def test_absolute_legacy_axis_path_keeps_its_exact_binding(self):
        legacy = self.root / self.relative.replace("logs/publication/paper/", "logs/paper/")
        self.receipt({"path": str(legacy), "bytes": self.artifact.stat().st_size,
                      "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()})
        self.assertEqual(set(self.check()[0]), {self.relative})

    def test_same_track_independent_review_can_bind_a_logged_artifact(self):
        review = self.root / "scripts/publication/paper/ongoing/study/results/independent.json"
        review.parent.mkdir(parents=True)
        review.write_text(json.dumps({"path": self.relative,
                                      "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()}))
        self.authorize(review)
        self.assertEqual(set(self.check()[0]), {self.relative})
        review.unlink()
        other = self.root / "scripts/publication/paper/ongoing/other/results/independent.json"  # provenance: synthetic temporary-file fixture
        other.parent.mkdir(parents=True)
        other.write_text(json.dumps({"path": self.relative,
                                     "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()}))
        self.assertEqual(self.check(), ({}, {}, []))

    def test_external_basename_hash_needs_a_verified_unique_output_writer(self):
        producer = self.root / "scripts/publication/paper/ongoing/study/producer.py"
        producer.parent.mkdir(parents=True)
        producer.write_text("from pathlib import Path\nPath('output') / 'unused_v1.json'\n"
                            "(Path('output') / 'producer_v1.py').write_text('result')\n")
        producer_relative = producer.relative_to(self.root).as_posix()
        review = producer.parent / "independent.json"
        checksum = hashlib.sha256(self.artifact.read_bytes()).hexdigest()
        review.write_text(json.dumps({"input_artifact_hashes": {self.artifact.name: checksum}}))
        self.authorize(review)
        def check():
            return historical_artifact_bindings(self.root, {self.relative}, {producer_relative}, evidence_roots=self.evidence_roots)
        verified, observed, errors = check()
        self.assertEqual((verified, errors), ({}, []))
        self.assertEqual(set(observed), {self.relative})
        self.assertEqual(historical_artifact_bindings(self.root, {self.relative}), ({}, {}, []))
        duplicate = self.artifact.parent / "snapshot" / self.artifact.name
        duplicate.parent.mkdir()
        duplicate.write_bytes(self.artifact.read_bytes())
        self.assertEqual(check(), ({}, {}, []))
        duplicate.unlink()
        producer.write_text("from pathlib import Path\nname = 'producer_v1.py'\n")
        self.assertEqual(check(), ({}, {}, []))
        producer.write_text("from pathlib import Path\n(Path('output') / 'producer_v1.py').write_text('result')\n")
        self.artifact.write_text("modified result")
        self.assertEqual(check(), ({}, {}, []))

    def test_producer_compatible_output_is_role_only_and_requires_exact_identity(self):
        producer = self.root / "scripts/publication/paper/ongoing/study/producer.py"
        producer.parent.mkdir(parents=True)
        source = '''from pathlib import Path
import hashlib
import json
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
value = {'producer_sha256': sha(__file__)}
Path('producer_v1.py').write_text(json.dumps(value))
'''
        producer.write_text(source)
        producer_relative = producer.relative_to(self.root).as_posix()
        checksum = hashlib.sha256(producer.read_bytes()).hexdigest()
        self.artifact.write_text(json.dumps({'producer_sha256': checksum}))
        def check(*extra):
            return historical_artifact_bindings(self.root, {self.relative, *extra}, {producer_relative})
        verified, observed, errors = check()
        self.assertEqual((verified, errors), ({}, []))
        self.assertEqual(set(observed), {self.relative})
        self.assertTrue(observed[self.relative][0].startswith('producer-compatible-output:'))
        self.assertEqual(historical_artifact_bindings(self.root, {self.relative}), ({}, {}, []))
        for payload in ({'producer_sha256': '0' * 64}, {'another_sha256': checksum}):
            self.artifact.write_text(json.dumps(payload))
            self.assertFalse(check()[1])
        self.artifact.write_text(json.dumps({'producer_sha256': checksum}))
        neighbor = self.artifact.with_name('stray_v99.py')
        neighbor.write_bytes(self.artifact.read_bytes())
        self.assertNotIn(neighbor.relative_to(self.root).as_posix(), check(neighbor.relative_to(self.root).as_posix())[1])
        duplicate = self.artifact.parent / 'other' / self.artifact.name
        duplicate.parent.mkdir()
        duplicate.write_bytes(self.artifact.read_bytes())
        self.assertFalse(check()[1])
        duplicate.unlink()
        producer.write_text(source.replace("Path('producer_v1.py')", "Path(dynamic)"))
        self.artifact.write_text(json.dumps({'producer_sha256': hashlib.sha256(producer.read_bytes()).hexdigest()}))
        self.assertFalse(check()[1])

    def test_same_basename_generations_partition_identity_and_validate_emitted_structure(self):
        source_dir = self.root / 'scripts/publication/paper/ongoing/study'
        source_dir.mkdir(parents=True)
        verified_sources = set()
        outputs = []
        for generation, labels in enumerate((['one', 'two'], ['one', 'two', 'three'])):
            producer = source_dir / ('producer_' + str(generation) + '.py')
            producer.write_text('from pathlib import Path\nimport json, hashlib\n'
                                + 'checks = ' + repr(labels) + '\n'
                                + "value = {'producer_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), "
                                + "'status': 'PASS', 'tests': checks, 'tests_n': len(checks)}\n"
                                + "Path('producer_v1.py').write_text(json.dumps(value))\n")
            verified_sources.add(producer.relative_to(self.root).as_posix())
            target = self.artifact if generation == 0 else self.scope / 'other' / self.artifact.name
            target.parent.mkdir(exist_ok=True)
            target.write_text(json.dumps({'producer_sha256': hashlib.sha256(producer.read_bytes()).hexdigest(),
                                          'status': 'PASS', 'tests': labels, 'tests_n': len(labels)}))
            outputs.append(target)

        def check():
            return historical_artifact_bindings(self.root, {p.relative_to(self.root).as_posix() for p in outputs}, verified_sources)

        self.assertEqual(set(check()[1]), {p.relative_to(self.root).as_posix() for p in outputs})
        original = self.artifact.read_text()
        for field, value in [('tests_n', True), ('tests_n', 9), ('tests', ['two', 'one']),
                             ('tests', 'one,two'), ('status', 'FAIL'), ('extra', 1)]:
            payload = json.loads(original)
            payload[field] = value
            self.artifact.write_text(json.dumps(payload))
            self.assertNotIn(self.relative, check()[1])
        self.artifact.write_text(original)
        duplicate = self.scope / 'copy' / self.artifact.name
        duplicate.parent.mkdir()
        duplicate.write_text(original)
        self.assertNotIn(self.relative, check()[1])

    def test_recorded_copy_requires_pinned_producer_wrapper_and_matching_copy(self):
        from test_written_artifact_contracts import COPY_CORE, COPY_PRODUCER
        directory = self.artifact.parent / "run" / "code"
        directory.mkdir(parents=True)
        producer = directory / "producer.py"
        core = directory / "core.py"
        copied = directory / "protocol_v2.md"
        producer.write_text(COPY_PRODUCER)
        core.write_text(COPY_CORE)
        copied.write_text("original protocol\n")
        def binding(path):
            return {"path": "original/" + path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "bytes": path.stat().st_size}
        receipt = directory.parent / "manifest.json"
        receipt.write_text(json.dumps({"source_artifacts": [binding(producer), binding(core), binding(copied)]}))
        self.authorize(receipt)
        relative = copied.relative_to(self.root).as_posix()
        def check():
            return historical_artifact_bindings(self.root, {relative}, evidence_roots=self.evidence_roots)
        verified, observed, errors = check()
        self.assertEqual((verified, errors), ({}, []))
        self.assertEqual(set(observed), {relative})
        neighbor = copied.with_name("stray_v99.md")
        neighbor.write_text(copied.read_text())
        self.assertNotIn(neighbor.relative_to(self.root).as_posix(), historical_artifact_bindings(
            self.root, {relative, neighbor.relative_to(self.root).as_posix()})[1])
        for path in (producer, core, copied):
            body = path.read_bytes()
            path.write_bytes(body + b"changed")
            self.assertEqual(check(), ({}, {}, []))
            path.write_bytes(body)

    def test_terminal_run_proves_role_without_claiming_byte_integrity(self):
        row = {"started_utc": "2026-01-01T01:00:00Z", "finished_utc": "2026-01-01T01:00:01Z",
               "child_dispatched": True, "state": "CHILD_EXITED", "child_exit_code": 1,
               "command": ["python3", str(self.artifact)]}
        self.receipt(row, "failed-guard/result.json")
        verified, observed, errors = self.check()
        self.assertEqual(verified, {})
        self.assertEqual(set(observed), {self.relative})
        self.assertEqual(errors, [])
        row["child_dispatched"] = False
        self.receipt(row, "failed-guard/result.json")
        self.assertEqual(self.check(), ({}, {}, []))

    def retained_tar_receipt(self, *, duplicate=False, member_body=None):
        member = 'packet/evidence/' + self.artifact.name
        body = self.artifact.read_bytes()
        archive = self.scope / 'history/snapshot.tar.gz'
        archive.parent.mkdir(exist_ok=True)
        with tarfile.open(archive, 'w:gz') as bundle:
            data = body if member_body is None else member_body
            for _ in range(2 if duplicate else 1):
                row = tarfile.TarInfo(member)
                row.size = len(data)
                bundle.addfile(row, io.BytesIO(data))
        record = self.receipt({'schema': 'KDD_VERIFIED_ARCHIVED_PATHS', 'entries': {
            (self.scope / 'old-review' / member).relative_to(self.root).as_posix(): {
                'container': archive.relative_to(self.root).as_posix(), 'member': member,
                'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()}}},
            'maintenance/removed_paths.json')
        target = self.scope / 'failed-review' / member
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        return target, archive, record

    def test_retained_archive_copy_role_requires_complete_member_and_bytes(self):
        target, archive, record = self.retained_tar_receipt()
        relative = target.relative_to(self.root).as_posix()
        verified, observed, errors = self.check(relative)
        self.assertEqual((verified, errors), ({}, []))
        self.assertEqual(set(observed), {relative})
        self.assertIn(':retained-archive-member:', observed[relative][0])
        for other in [target.with_name('stray_v99.py'), self.scope / 'wrong' / target.name]:
            other.parent.mkdir(exist_ok=True)
            other.write_bytes(target.read_bytes())
            self.assertNotIn(other.relative_to(self.root).as_posix(), self.check(
                relative, other.relative_to(self.root).as_posix())[1])
        target.write_bytes(b'changed original')
        self.assertFalse(self.check(relative)[1])
        record.unlink()
        self.assertEqual(self.check(relative), ({}, {}, []))

    def test_retained_archive_corruption_or_ambiguity_grants_no_role(self):
        for mode in ['archive-digest', 'duplicate-member', 'member-digest', 'missing-archive']:
            with self.subTest(mode=mode):
                target, archive, record = self.retained_tar_receipt(
                    duplicate=mode == 'duplicate-member',
                    member_body=b'different member' if mode == 'member-digest' else None)
                if mode == 'archive-digest':
                    archive.write_bytes(archive.read_bytes() + b'changed')
                elif mode == 'missing-archive':
                    archive.unlink()
                verified, observed, errors = self.check(target.relative_to(self.root).as_posix())
                self.assertFalse(verified or observed)
                if mode != 'missing-archive':
                    self.assertTrue(errors)

    def archived_producer_receipt(self, *, source_change=None, duplicate=False):
        source = """from pathlib import Path
import hashlib, json, tarfile
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    artifact = Path('producer_v1.py')
    with tarfile.open(artifact, 'w:gz') as stream:
        pass
    payload = {'artifact_sha256': sha(artifact), 'artifact_bytes': artifact.stat().st_size,
               'producer_sha256': sha(Path(__file__))}
    Path('release_replay.json').write_text(json.dumps(payload))
if __name__ == '__main__':
    main()
"""
        if source_change:
            source = source_change(source)
        body = source.encode()
        source_path = 'scripts/publication/paper/ongoing/study/package.py'  # provenance: synthetic archive member
        archive = self.scope / 'retained-sources.tar'
        with tarfile.open(archive, 'w') as stream:
            for _ in range(2 if duplicate else 1):
                member = tarfile.TarInfo(source_path)
                member.size = len(body)
                stream.addfile(member, io.BytesIO(body))
        catalog = {'path': archive.relative_to(self.root).as_posix(),
                   'bytes': archive.stat().st_size,
                   'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                   'members': [{'path': source_path, 'bytes': len(body),
                                'sha256': hashlib.sha256(body).hexdigest()}]}
        record = self.receipt({'source_archive': catalog}, 'maintenance/consolidation.json')
        receipt = self.receipt({'producer_sha256': hashlib.sha256(body).hexdigest(),
                                'artifact_sha256': hashlib.sha256(self.artifact.read_bytes()).hexdigest(),
                                'artifact_bytes': self.artifact.stat().st_size}, 'release_replay.json')
        return archive, record, receipt

    def test_archived_producer_and_external_digest_receipt_prove_only_output_role(self):
        archive, record, receipt = self.archived_producer_receipt()
        verified, roles, errors = self.check()
        self.assertEqual((verified, errors), ({}, []))
        self.assertEqual(set(roles), {self.relative})
        self.assertIn(':retained-producer-output:', roles[self.relative][0])
        neighbor = self.artifact.with_name('stray_v99.py')
        neighbor.write_bytes(self.artifact.read_bytes())
        self.assertNotIn(neighbor.relative_to(self.root).as_posix(), self.check(
            neighbor.relative_to(self.root).as_posix())[1])

    def test_archived_producer_contract_rejects_missing_corrupt_and_unrelated_evidence(self):
        for mode in ['archive-changed', 'duplicate-member', 'missing-catalog', 'wrong-producer',
                     'changed-artifact', 'wrong-size', 'literal-digest', 'different-file', 'mutated-payload']:
            with self.subTest(mode=mode):
                self.artifact.write_text("print('first result')\n", encoding='utf-8')
                change = {
                    'literal-digest': lambda s: s.replace('sha(artifact)', "'0' * 64"),
                    'different-file': lambda s: s.replace('sha(artifact)', "sha(Path('unrelated.py'))"),
                    'mutated-payload': lambda s: s.replace("    Path('release_replay.json')", "    payload.clear()\n    Path('release_replay.json')"),
                }.get(mode)
                archive, record, receipt = self.archived_producer_receipt(
                    source_change=change, duplicate=mode == 'duplicate-member')
                if mode == 'archive-changed':
                    archive.write_bytes(archive.read_bytes() + b'changed')
                elif mode == 'missing-catalog':
                    record.unlink()
                elif mode == 'changed-artifact':
                    self.artifact.write_bytes(b'changed')
                elif mode in {'wrong-producer', 'wrong-size'}:
                    payload = json.loads(receipt.read_text())
                    payload['producer_sha256' if mode == 'wrong-producer' else 'artifact_bytes'] = '0' * 64 if mode == 'wrong-producer' else 0
                    receipt.write_text(json.dumps(payload), encoding='utf-8')
                verified, roles, errors = self.check()
                self.assertFalse(verified or roles)
                if mode == 'archive-changed':
                    self.assertTrue(errors)

    def test_terminal_label_without_valid_execution_times_proves_nothing(self):
        row = {"started_utc": "not-a-time", "finished_utc": "2026-01-01T01:00:01Z",
               "child_dispatched": True, "state": "CHILD_EXITED",
               "command": ["python3", str(self.artifact)]}
        self.receipt(row, "failed-guard/result.json")
        self.assertEqual(self.check(), ({}, {}, []))

    def test_malformed_checksum_cannot_borrow_a_terminal_role(self):
        self.receipt({"path": self.relative, "sha256": "invalid",
                      "started_utc": "2026-01-01T01:00:00Z", "finished_utc": "2026-01-01T01:00:01Z",
                      "child_dispatched": True, "state": "CHILD_EXITED",
                      "command": ["python3", str(self.artifact)]})
        verified, observed, errors = self.check()
        self.assertFalse(verified or observed)
        self.assertTrue(errors)

    def test_planned_command_and_self_frozen_declaration_prove_nothing(self):
        self.receipt({"frozen": True, "command": ["python3", str(self.artifact)]})
        self.assertEqual(self.check(), ({}, {}, []))
        self.artifact.write_text(json.dumps({"frozen": True, "path": self.relative,
                                            "sha256": "0" * 64}), encoding="utf-8")
        self.assertEqual(self.check(), ({}, {}, []))

    def test_deleted_evidence_restores_naming_failure(self):
        record = self.receipt({"path": self.relative, "bytes": self.artifact.stat().st_size,
                               "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()})
        self.assertIn(self.relative, self.check()[0])
        record.unlink()
        self.assertEqual(self.check(), ({}, {}, []))

    def test_corrupt_bound_bytes_cannot_borrow_terminal_role(self):
        self.receipt({"path": self.relative, "sha256": "0" * 64,
                      "started_utc": "2026-01-01", "finished_utc": "2026-01-02",
                      "child_dispatched": True, "state": "CHILD_EXITED",
                      "command": ["python3", str(self.artifact)]})
        verified, observed, errors = self.check()
        self.assertFalse(verified or observed)
        self.assertTrue(errors)

    def test_same_basename_in_another_directory_is_not_bound(self):
        self.receipt({"path": "elsewhere/" + self.artifact.name,
                      "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()})
        self.assertEqual(self.check(), ({}, {}, []))

    def archived_receipt(self, checksum=None, member_body=None):
        original = self.scope / "figures/manifest.json"
        body = json.dumps({"renderer": {"path": self.relative,
                                       "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()}}).encode()
        checksum = checksum or hashlib.sha256(body).hexdigest()
        history = self.scope / "history"
        history.mkdir(exist_ok=True)
        with zipfile.ZipFile(history / "closed.zip", "w") as archive:
            archive.writestr("blobs/" + checksum, body if member_body is None else member_body)
        self.receipt({"schema": "www-history-content-store-v1", "files": [{
            "path": original.relative_to(self.root).as_posix(), "storage": "closed.zip",
            "member": "blobs/" + checksum, "sha256": checksum, "bytes": len(body)}]}, "history/index.json")

    def test_archived_metadata_requires_its_member_hash_before_binding(self):
        self.archived_receipt()
        verified, observed, errors = self.check()
        self.assertEqual(set(verified), {self.relative})
        self.assertEqual((observed, errors), ({}, []))
        neighbor = self.artifact.with_name("stray_v99.py")
        neighbor.write_text("pass\n", encoding="utf-8")
        self.assertNotIn(neighbor.relative_to(self.root).as_posix(), self.check(neighbor.relative_to(self.root).as_posix())[0])
        self.artifact.write_text("print('changed')\n", encoding="utf-8")
        self.assertFalse(self.check()[0])
        self.assertTrue(self.check()[2])

    def test_corrupt_archived_metadata_cannot_grant_a_binding(self):
        self.archived_receipt(checksum="0" * 64)
        verified, observed, errors = self.check()
        self.assertFalse(verified or observed)
        self.assertTrue(errors)

    def test_archive_index_cannot_escape_to_an_external_store(self):
        self.archived_receipt()
        index = self.scope / "history/index.json"
        payload = json.loads(index.read_text())
        payload["files"][0]["storage"] = "../../../closed.zip"
        index.write_text(json.dumps(payload), encoding="utf-8")
        self.assertEqual(self.check(), ({}, {}, []))

    def test_directory_gate_keeps_historical_bytes_and_blocks_new_versions(self):
        gate = _load("check_directory_policy")
        self.receipt({"path": self.relative, "bytes": self.artifact.stat().st_size,
                      "sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest()})
        unrelated = ("check_archive_directories", "check_empty_directories", "check_directory_naming",
                     "check_spec_naming_consistency", "check_broken_links", "check_functional_axis",
                     "check_repo_root_entries")
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(gate, "PROJECT_ROOT", self.root))
            stack.enter_context(patch.object(gate, "verify_frozen_sources", side_effect=lambda *a, **kw: (set(), [])))
            stack.enter_context(patch.object(gate, "historical_artifact_bindings", side_effect=lambda root, paths, **kw:
                historical_artifact_bindings(root, paths, evidence_roots=self.evidence_roots)))
            stack.enter_context(patch.object(sys, "argv", ["check_directory_policy.py", "--strict"]))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            for name in unrelated:
                stack.enter_context(patch.object(gate, name, return_value=[]))
            self.assertEqual(gate.main(), 0)
            neighbor = self.artifact.with_name("stray_v99.py")
            neighbor.write_text("pass\n", encoding="utf-8")
            self.assertEqual(gate.main(), 1)
            neighbor.unlink()
            self.artifact.write_text("print('other result')\n", encoding="utf-8")
            self.assertEqual(gate.main(), 1)


class DeadCodeInputTests(unittest.TestCase):
    def test_unreadable_population_never_passes_or_rewrites_baseline(self):
        gate = _load("check_dead_code")
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            scripts = root / 'scripts'
            scripts.mkdir()
            source = scripts / 'entry.py'
            baseline = root / 'baseline.json'
            old = b'{"frozen":[]}\n'
            with patch.multiple(gate, PROJECT_ROOT=root, DEAD_CODE_BASELINE=baseline), \
                    patch.object(gate, 'source_python_files', return_value=[source]), \
                    patch.object(gate, 'verify_frozen_sources', return_value=(set(), [])), \
                    contextlib.redirect_stdout(io.StringIO()):
                for raw in (b'def broken(', b'\xff'):
                    source.write_bytes(raw)
                    for flags in ([], ['--strict'], ['--freeze']):
                        baseline.write_bytes(old)
                        with patch.object(sys, 'argv', ['gate', *flags]):
                            self.assertEqual(gate.main(), 1)
                        self.assertEqual(baseline.read_bytes(), old)
                source.write_text('def live():\n    return 1\nlive()\n')
                for error in (PermissionError, KeyboardInterrupt):
                    with patch.object(Path, 'read_text', side_effect=error('synthetic read')), \
                            patch.object(sys, 'argv', ['gate', '--strict']):
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                gate.main()
                        else:
                            self.assertEqual(gate.main(), 1)
                    self.assertEqual(baseline.read_bytes(), old)
                with patch.object(sys, 'argv', ['gate', '--strict']):
                    self.assertEqual(gate.main(), 0)
                with patch.object(gate, 'source_python_files', return_value=[]), \
                        patch.object(sys, 'argv', ['gate', '--freeze']):
                    self.assertEqual(gate.main(), 1)
                for directory in ('../', 'scripts/entry.py', 'absent'):
                    with patch.object(sys, 'argv', ['gate', '--dir', directory, '--strict']):
                        self.assertEqual(gate.main(), 1)
                for raw in (b'[]', b'{}', b'{"frozen":"bad"}', b'{"frozen":[1]}', b'\xff'):
                    baseline.write_bytes(raw)
                    with patch.object(sys, 'argv', ['gate', '--strict']):
                        self.assertEqual(gate.main(), 1)
                    self.assertEqual(baseline.read_bytes(), raw)
                baseline.write_bytes(old)
                with patch.object(sys, 'argv', ['gate', '--strict']):
                    self.assertEqual(gate.main(), 0)

    def test_freeze_partial_fsync_replace_preserves_bytes_and_retries(self):
        gate = _load("check_dead_code")
        from common import atomic_io
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            scripts = root / 'scripts'
            scripts.mkdir()
            source = scripts / 'entry.py'
            source.write_text('def dormant():\n    return 1\n')
            baseline = root / 'baseline.json'
            old = b'{"frozen":[]}\n'
            with patch.multiple(gate, PROJECT_ROOT=root, DEAD_CODE_BASELINE=baseline), \
                    patch.object(gate, 'source_python_files', return_value=[source]), \
                    patch.object(gate, 'verify_frozen_sources', return_value=(set(), [])), \
                    patch.object(sys, 'argv', ['gate', '--freeze']), \
                    contextlib.redirect_stdout(io.StringIO()):
                for exists in (False, True):
                    for stage in ('write', 'fsync', 'replace'):
                        for error in (OSError, KeyboardInterrupt):
                            baseline.unlink(missing_ok=True)
                            if exists:
                                baseline.write_bytes(old)
                            original = atomic_io.tempfile.NamedTemporaryFile
                            def partial(*args, **kwargs):
                                stream = original(*args, **kwargs)
                                def fail(text):
                                    stream.file.write(text[:3])
                                    stream.file.flush()
                                    raise error('synthetic partial write')
                                stream.write = fail
                                return stream
                            failing = (patch.object(atomic_io.tempfile, 'NamedTemporaryFile', side_effect=partial)
                                       if stage == 'write' else patch.object(atomic_io.os, stage, side_effect=error('synthetic')))
                            with self.subTest(exists=exists, stage=stage, error=error.__name__), failing:
                                if error is KeyboardInterrupt:
                                    with self.assertRaises(KeyboardInterrupt):
                                        gate.main()
                                else:
                                    self.assertEqual(gate.main(), 1)
                            self.assertEqual(baseline.read_bytes() if baseline.exists() else None,
                                             old if exists else None)
                            self.assertFalse(list(root.glob('.*.tmp')))
                            self.assertEqual(gate.main(), 0)
                            self.assertEqual(json.loads(baseline.read_text())['frozen'],
                                             ['scripts/entry.py::dormant'])


if __name__ == "__main__":
    unittest.main()
