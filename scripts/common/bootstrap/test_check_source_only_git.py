#!/usr/bin/env python3
"""Exercise source-only Git boundaries with disposable synthetic repositories."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import check_source_only_git as guard
import prepare_internal_release as release


class SourceOnlyGitTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("-c", "init.templateDir=", "init", "--quiet")
        self.put(".gitignore", release.generated_files({"files": []})[".gitignore"])

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True,
                              capture_output=True).stdout

    def put(self, relative, content="synthetic fixture\n"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def stage(self, relative):
        self.git("add", "-f", "--", relative)

    def baseline(self, relative, raw):
        self.put(relative, raw)
        manifest = {"files": [{"path": relative,
                    "sha256": hashlib.sha256(raw.encode()).hexdigest()}], "generated_files": []}
        self.put(guard.MANIFEST, json.dumps(manifest))
        self.git("add", "-f", "--", relative, guard.MANIFEST, ".gitignore")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.com",
                 "commit", "--quiet", "-m", "Synthetic distribution baseline")

    def agent_pair(self):
        generated = release.generated_files({"files": []})
        for name in ("AGENTS.md", "CLAUDE.md"):
            self.put(name, generated[name]); self.stage(name)

    def test_claude_imports_the_single_canonical_rule_body(self):
        self.agent_pair()
        self.assertEqual((self.root / "CLAUDE.md").read_text().splitlines()[-1], "@AGENTS.md")
        self.assertNotEqual((self.root / "AGENTS.md").read_bytes(),
                            (self.root / "CLAUDE.md").read_bytes())
        self.assertEqual(guard.check(self.root, "tracked")["issues"], [])

    def test_copying_the_rule_body_into_claude_is_rejected(self):
        self.agent_pair()
        self.put("CLAUDE.md", (self.root / "AGENTS.md").read_text())
        self.stage("CLAUDE.md")
        self.assertIn({"path": "CLAUDE.md", "kind": "agent_entrypoint_differs_from_template"},
                      guard.check(self.root, "staged")["issues"])

    def test_each_agent_entrypoint_cannot_drift_independently(self):
        self.agent_pair()
        self.put("CLAUDE.md", "independent fixture instructions\n"); self.stage("CLAUDE.md")
        issues = guard.check(self.root, "staged")["issues"]
        self.assertIn({"path": "CLAUDE.md", "kind": "agent_entrypoint_differs_from_template"}, issues)

    def test_identically_edited_pair_still_requires_template_update(self):
        self.agent_pair()
        for name in ("AGENTS.md", "CLAUDE.md"):
            self.put(name, "identical manual fixture edit\n"); self.stage(name)
        issues = guard.check(self.root, "tracked")["issues"]
        self.assertEqual(sum(i["kind"] == "agent_entrypoint_differs_from_template" for i in issues), 2)

    def test_missing_companion_agent_entrypoint_is_rejected(self):
        self.agent_pair()
        self.git("rm", "-f", "CLAUDE.md")
        self.assertIn({"path": "CLAUDE.md", "kind": "missing_generated_agent_entrypoint"},
                      guard.check(self.root, "tracked")["issues"])

    def test_ignore_protects_generated_cases_reviews_weights_and_keeps_authored_sources(self):
        private = [
            "docs/capability/answer/cases/team_question/answer.md",
            "docs/capability/answer/cases/sr_standards_board/private/answer.md",
            "docs/capability/feature-planning/cases/own_feature/synthesis.json",
            "docs/capability/feature-planning/flywheel/cycles/fp-cycle-local/local-feedback.json",
            "docs/capability/feature-planning/flywheel/local-cycle-commits/000001.json",
            "ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json",
            "ontology/config/domain_synonyms_merged.json", "personal/model.safetensors",
            "private-source.docx", ".claude/settings.local.json",
            *release.LOCAL_REVIEW_OUTPUTS,
        ]
        public = ["scripts/common/ontology/my_extension.py", "ontology/schema/my_extension.ttl",
                  "ontology/config/domain_synonyms_base.json", *guard.PUBLIC_CASE_FILES,
                  "docs/capability/feature-planning/flywheel/cycles/fp-cycle-00/historical-provenance.json",
                  *guard.REVIEW_EXAMPLES]
        for relative, expected in [(p, 0) for p in private] + [(p, 1) for p in public]:
            result = subprocess.run(["git", "-C", str(self.root), "check-ignore", "--no-index", relative],
                                    capture_output=True)
            self.assertEqual(result.returncode, expected, relative)

    def test_force_added_private_paths_still_fail(self):
        private = ["docs/capability/answer/cases/private/answer.md",
                   "ontology/config/feature_grounding_assertions.json",
                   "ontology/config/tsg/RAN/formal/RAN2/domain_synonyms.json",
                   "data/own-document.txt", "docs/common/baselines/local_host_baseline.json",
                   *(f"docs/common/{name}/private.md" for name in ("paper", "papers", "patent", "patents")),
                   "personal.db", ".env"]
        for relative in private:
            self.put(relative)
            self.stage(relative)
        result = guard.check(self.root, "staged")
        self.assertEqual(result["status"], "fail")
        self.assertEqual({r["path"] for r in result["issues"]}, set(private))

    def test_locale_tree_requires_complete_index_and_canonical_sources(self):
        rows = {
            "docs/common/process/guide.md": "# 원문\n",
            "docs/en/common/process/guide.md": "# English guide\n",
            "scripts/common/bootstrap/README.md": "# 설치기\n",
            "docs/en/reference/scripts/common/bootstrap/README.md": "# Installer\n",
        }
        for path, content in rows.items():
            self.put(path, content)
            self.stage(path)
        self.assertEqual(guard.check(self.root, "tracked")["issues"], [])
        orphan = "docs/en/capability/answer/cases/example/private.md"
        self.put(orphan, "# Private case\n")
        self.stage(orphan)
        self.git("rm", "-f", "docs/en/reference/scripts/common/bootstrap/README.md")
        self.assertEqual(guard.check(self.root, "staged")["issues"], [
            {"path": orphan, "kind": "english_document_without_source"},
            {"path": "docs/en/reference/scripts/common/bootstrap/README.md",
             "kind": "missing_english_document"},
        ])

    def test_new_authored_extension_is_accepted(self):
        relative = "ontology/schema/personal_extension.ttl"
        self.put(relative, "@prefix ex: <https://example.com/> .\n")
        self.stage(relative)
        self.assertEqual(guard.check(self.root, "staged")["status"], "pass")

    def test_reviewed_svg_sources_are_checked_from_the_index(self):
        relative = "docs/common/process/assets/distribution-guide/first-use.svg"
        valid = '<svg xmlns="http://www.w3.org/2000/svg"><text>Local figure</text></svg>'
        self.put(relative, valid)
        self.stage(relative)
        self.assertEqual(guard.check(self.root, "staged")["status"], "pass")
        self.put(relative, '<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>')
        self.stage(relative)
        self.put(relative, valid)
        self.assertIn({"path": relative, "kind": "invalid_document_asset_source"},
                      guard.check(self.root, "staged")["issues"])

    def test_distribution_root_policy_and_input_readme_are_accepted(self):
        for relative in (".gitattributes", "ontology/input/README.md"):
            self.put(relative)
            self.stage(relative)
        self.assertEqual(guard.check(self.root, "tracked")["status"], "pass")

    def test_index_contents_are_checked_even_after_working_copy_is_cleaned(self):
        relative = "scripts/common/extension.py"
        marker = "hf_" + "x" * 28
        self.put(relative, "value = " + repr(marker))
        self.stage(relative)
        self.put(relative, "value = 'ordinary synthetic value'\n")
        result = guard.check(self.root, "staged")
        self.assertTrue(any(r["kind"] == "credential_token" for r in result["issues"]))
        self.assertNotIn(marker, json.dumps(result))

    def test_empty_review_example_is_accepted_and_filled_example_is_rejected(self):
        relative, value = next(iter(guard.REVIEW_EXAMPLES.items()))
        self.put(relative, json.dumps(value))
        self.stage(relative)
        self.assertEqual(guard.check(self.root, "staged")["status"], "pass")
        self.put(relative, json.dumps({**value, "sourceQuote": "synthetic private review"}))
        self.stage(relative)
        result = guard.check(self.root, "staged")
        self.assertTrue(any(r["kind"] == "review_example_contains_local_content" for r in result["issues"]))

    def test_reviewed_excerpt_reintroduction_is_rejected_from_index(self):
        relative = "docs/common/process/synthetic_fixture.md"
        old = "Synthetic local-only example\n"
        clean = "<synthetic replacement>\n"
        sha = lambda value: hashlib.sha256(value.encode()).hexdigest()
        policy = {"schema": 1, "files": [{"path": relative,
            "input_sha256": sha(old), "output_sha256": sha(clean), "rules": [{
                "start_line": 1, "line_count": 1, "sha256": sha(old), "replacement": clean}]}]}
        self.put(release.REVIEWED_CONTENT_POLICY, json.dumps(policy))
        self.stage(release.REVIEWED_CONTENT_POLICY)
        self.put(relative, "Header\n" + old)
        self.stage(relative)
        self.put(relative, clean)
        result = guard.check(self.root, "staged")
        self.assertIn({"path": relative, "line": 2, "kind": "unprojected_reviewed_content"}, result["issues"])
        self.assertNotIn(old.strip(), json.dumps(result))
        self.stage(relative)
        self.assertEqual(guard.check(self.root, "tracked")["status"], "pass")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.com",
                 "commit", "--quiet", "-m", "Synthetic reviewed-content baseline")
        self.put(relative, "Header\n" + old)
        self.stage(relative)
        self.put(release.REVIEWED_CONTENT_POLICY, json.dumps({"schema": 1, "files": []}))
        self.stage(release.REVIEWED_CONTENT_POLICY)
        self.assertEqual(guard.check(self.root, "staged")["status"], "fail")
        self.git("rm", "-f", "--", release.REVIEWED_CONTENT_POLICY)
        result = guard.check(self.root, "staged")
        self.assertTrue(any(row["kind"] == "removed_reviewed_content_policy" for row in result["issues"]))

    def test_sanitized_runtime_metadata_keeps_baseline_but_local_modification_fails(self):
        relative = "docs/capability/feature-planning/flywheel/lessons/stats.yaml"
        self.baseline(relative, "cycles: []\n")
        self.assertEqual(guard.check(self.root, "tracked")["status"], "pass")
        updated = "cycles: [synthetic-local-feedback]\n"
        self.put(relative, updated)
        self.stage(relative)
        # Replacing the staged manifest alongside feedback cannot replace HEAD's baseline.
        self.put(guard.MANIFEST, json.dumps({"files": [{"path": relative,
                 "sha256": hashlib.sha256(updated.encode()).hexdigest()}]}))
        self.stage(guard.MANIFEST)
        result = guard.check(self.root, "staged")
        self.assertTrue(any(r["kind"] == "changed_runtime_metadata_requires_curated_export"
                            for r in result["issues"]))

    def test_initial_historical_metadata_requires_matching_distribution_manifest(self):
        relative = "docs/capability/feature-planning/flywheel/cycles/fp-cycle-00/historical-provenance.json"
        self.put(relative, "{}")
        self.stage(relative)
        self.assertEqual(guard.check(self.root, "tracked")["status"], "fail")
        self.put(guard.MANIFEST, json.dumps({"generated_files": [{"path": relative,
                 "sha256": hashlib.sha256(b"{}").hexdigest()}]}))
        self.stage(guard.MANIFEST)
        self.assertEqual(guard.check(self.root, "tracked")["status"], "pass")

    def test_symlink_and_unexpected_binary_are_rejected(self):
        relative = "scripts/common/binary.txt"
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\xff\xfe\x00")
        self.stage(relative)
        link = self.root / "scripts/common/link.py"
        link.symlink_to("binary.txt")
        self.stage("scripts/common/link.py")
        result = guard.check(self.root, "staged")
        self.assertEqual({r["kind"] for r in result["issues"]},
                         {"unexpected_binary", "symlink_or_submodule"})

    def test_removal_of_previously_tracked_private_content_is_allowed(self):
        self.baseline("data/accidental.txt", "synthetic accidental content")
        self.git("rm", "--quiet", "data/accidental.txt")
        result = guard.check(self.root, "staged")
        self.assertEqual(result["status"], "empty")
        self.assertEqual(result["checked_files"], 0)

    def test_staged_rename_into_private_data_path_is_rejected(self):
        self.baseline("scripts/common/synthetic.py", "value = 'synthetic'\n")
        (self.root / "data").mkdir()
        self.git("mv", "scripts/common/synthetic.py", "data/moved.py")
        result = guard.check(self.root, "staged")
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["issues"], [{"path": "data/moved.py", "kind": "outside_source_roots"}])

    def test_empty_index_reports_no_checked_content(self):
        result = guard.check(self.root, "staged")
        self.assertEqual(result["status"], "empty")
        self.assertEqual(result["checked_files"], 0)


if __name__ == "__main__":
    unittest.main()
