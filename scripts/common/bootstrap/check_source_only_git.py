#!/usr/bin/env python3
"""Check Git's indexed source distribution without reading local data or contacting servers.

Spec: docs/common/process/internal_components.md.
Checks path boundaries, published runtime metadata hashes and high-signal credentials.
Source quotation meaning, ownership and deployment approval require separate review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys

import prepare_internal_release as release

MANIFEST = "internal_release_manifest.json"
ANSWER_CASES = "docs/capability/answer/cases/"
PUBLIC_CASE_FILES = {
    ANSWER_CASES + "README.md",
    ANSWER_CASES + "sr_standards_board/PROMPT_TEMPLATE_fresh_session.md",
}
ROOT_FILES = {
    *release.REPOSITORY_READMES, "AGENTS.md", "CLAUDE.md", "LICENSE", ".gitignore", ".gitattributes", ".env.example",
    ".python-version", MANIFEST, "internal_release_diagnostics.json",
    "ontology/input/README.md",
}
SOURCE_ROOTS = (*release.SOURCE_ROOTS, "docs")
LOCAL_CONFIG_NAMES = {
    "domain_synonyms.json", "domain_synonyms_merged.json", "cr_domain_index.json",
    "section_domain_mapping.json", "tr_new_domains.json", "feature_catalog_auto.yaml",
}
SENSITIVE_RUNTIME_METADATA = {
    "docs/capability/answer/flywheel/lessons/stats.yaml",
    "docs/capability/feature-planning/flywheel/lessons/stats.yaml",
    "docs/capability/feature-planning/flywheel/distribution.json",
}
REVIEW_EXAMPLES = {
    PurePosixPath(path).with_suffix(".example.json").as_posix(): value
    for path, value in release.LOCAL_REVIEW_TEMPLATES.items()
}


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    if result.returncode:
        raise ValueError("git_query_failed:" + args[0])
    return result.stdout


def indexed_files(root: Path) -> dict[str, tuple[str, str]]:
    records = {}
    for record in git(root, "ls-files", "--stage", "-z").split(b"\0"):
        if not record:
            continue
        header, name = record.split(b"\t", 1)
        mode, blob, stage = header.decode("ascii").split()
        if stage != "0":
            raise ValueError("unmerged_index")
        records[name.decode("utf-8")] = (mode, blob)
    return records


def baseline_hashes(root: Path, indexed: dict) -> dict[str, str]:
    # Established repositories compare to the committed distribution, so staging a
    # replacement manifest cannot silently bless local feedback in the same commit.
    previous = subprocess.run(["git", "-C", str(root), "show", "HEAD:" + MANIFEST],
                              capture_output=True)
    if previous.returncode == 0:
        raw = previous.stdout
    elif MANIFEST in indexed:
        raw = git(root, "cat-file", "blob", indexed[MANIFEST][1])
    else:
        return {}
    value = json.loads(raw)
    return {row["path"]: row["sha256"]
            for key in ("files", "generated_files") for row in value.get(key, [])}


def path_issue(name: str) -> str | None:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        return "unsafe_path"
    if name == release.GENERATED_SOURCE_CONTEXT_PLAN:
        return None
    if name in release.LOCAL_REVIEW_OUTPUTS:
        return "local_source_review"
    if name.startswith(release.ENGLISH_DOCS):
        # The index check separately requires a canonical, allowed companion.
        return None if path.suffix == ".md" else "unreviewed_localization_file_type"
    if name in PUBLIC_CASE_FILES:
        return None
    if "cases" in path.parts:
        return "personal_case_output"
    if "local-cycle-commits" in path.parts or path.name == ".distribution.lock":
        return "local_feedback_journal"
    if "cycles" in path.parts:
        return None if path.name == "historical-provenance.json" else "local_feedback_cycle"
    if name.startswith("ontology/config/") and path.name in LOCAL_CONFIG_NAMES:
        return "generated_vocabulary"
    if name in ROOT_FILES:
        return None
    for directory in (".claude/skills/", ".agents/skills/"):
        if name.startswith(directory):
            return None if name in {directory + skill + "/SKILL.md"
                                     for skill in release.AGENT_SKILLS} else "personal_agent_configuration"
    if not any(name.startswith(root + "/") for root in SOURCE_ROOTS):
        return "outside_source_roots"
    return release.exclusion(path)


def check(root: Path, mode: str) -> dict:
    indexed = indexed_files(root)
    names = set(indexed)
    if mode == "staged":
        names &= {name.decode("utf-8") for name in git(
            root, "diff", "--cached", "--name-only", "--diff-filter=ACMRT", "-z").split(b"\0") if name}
    expected = baseline_hashes(root, indexed)
    issues = []
    localized = {name for name in indexed if name.startswith(release.ENGLISH_DOCS)}
    if localized:
        allowable = localized | {name for name in indexed if path_issue(name) is None}
        missing, orphaned = release.bilingual_document_coverage(allowable)
        issues.extend({"path": path, "kind": "english_document_without_source"}
                      for path in sorted(orphaned))
        # The complete index, rather than the paths changed in this commit,
        # determines whether distributed docs can switch to English.
        issues.extend({"path": path, "kind": "missing_english_document"}
                      for path in sorted(missing))
    # AGENTS is the canonical rule body; CLAUDE imports it. Reject independent
    # rule copies and imports that drift from the generated entrypoints.
    entrypoints = ("AGENTS.md", "CLAUDE.md")
    if any(name in indexed for name in entrypoints):
        generated = release.generated_files({"files": []})
        for name in entrypoints:
            if name not in indexed:
                issues.append({"path": name, "kind": "missing_generated_agent_entrypoint"})
            elif git(root, "cat-file", "blob", indexed[name][1]) != generated[name].encode():
                issues.append({"path": name, "kind": "agent_entrypoint_differs_from_template"})
    policies = []
    previous_policy = subprocess.run(["git", "-C", str(root), "show", "HEAD:" + release.REVIEWED_CONTENT_POLICY],
                                    capture_output=True)
    if previous_policy.returncode == 0:
        try:
            policies.append(release.validate_reviewed_content_policy(json.loads(previous_policy.stdout)))
        except (ValueError, UnicodeDecodeError):
            issues.append({"path": release.REVIEWED_CONTENT_POLICY, "kind": "invalid_committed_content_policy"})
        if release.REVIEWED_CONTENT_POLICY not in indexed:
            issues.append({"path": release.REVIEWED_CONTENT_POLICY, "kind": "removed_reviewed_content_policy"})
    if release.REVIEWED_CONTENT_POLICY in indexed:
        try:
            policy = release.validate_reviewed_content_policy(json.loads(
                git(root, "cat-file", "blob", indexed[release.REVIEWED_CONTENT_POLICY][1])))
            if policy not in policies:
                policies.append(policy)
        except (ValueError, UnicodeDecodeError):
            issues.append({"path": release.REVIEWED_CONTENT_POLICY, "kind": "invalid_reviewed_content_policy"})
    for name in sorted(names):
        file_mode, blob = indexed[name]
        reason = path_issue(name)
        if file_mode not in {"100644", "100755"}:
            reason = "symlink_or_submodule"
        if reason:
            issues.append({"path": name, "kind": reason})
            continue
        raw = git(root, "cat-file", "blob", blob)
        reviewed = { (finding["kind"], finding["line"])
                    for policy in policies for finding in release.reviewed_content_findings(name, raw, policy) }
        issues.extend({"path": name, "kind": kind, "line": line} for kind, line in sorted(reviewed))
        if name == release.GENERATED_SOURCE_CONTEXT_PLAN:
            if raw != release.empty_source_context_plan_bytes():
                issues.append({"path": name, "kind": "source_context_plan_contains_local_content"})
            continue
        if (name in SENSITIVE_RUNTIME_METADATA or name.endswith("/historical-provenance.json")):
            if expected.get(name) != hashlib.sha256(raw).hexdigest():
                issues.append({"path": name, "kind": "changed_runtime_metadata_requires_curated_export"})
        if name in REVIEW_EXAMPLES:
            try:
                if json.loads(raw) != REVIEW_EXAMPLES[name]:
                    raise ValueError("filled_review_example")
            except (ValueError, UnicodeDecodeError):
                issues.append({"path": name, "kind": "review_example_contains_local_content"})
        if name in release.DOCUMENT_ASSETS:
            continue
        if name in release.DOCUMENT_ASSET_SOURCES:
            try:
                release.validate_document_asset_source(raw)
            except ValueError:
                issues.append({"path": name, "kind": "invalid_document_asset_source"})
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            issues.append({"path": name, "kind": "unexpected_binary"})
            continue
        for finding in release.sensitive_findings(Path(name), text):
            issues.append({"path": name, "kind": finding["kind"], "line": finding["line"]})
    return {"status": "fail" if issues else ("pass" if names else "empty"),
            "mode": mode, "checked_files": len(names), "issues": issues,
            "scope": "indexed paths, fixed runtime metadata and high-signal credentials; semantic source review remains required"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="check staged additions/modifications (default)")
    mode.add_argument("--tracked", action="store_true", help="check every file currently in the index")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[3])
    args = parser.parse_args()
    try:
        result = check(args.root.resolve(), "tracked" if args.tracked else "staged")
    except (ValueError, OSError, KeyError) as error:
        # Git stderr, JSON source contents and credential values stay out of output.
        print(json.dumps({"status": "error", "kind": type(error).__name__}))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["issues"] else 0


if __name__ == "__main__":
    sys.exit(main())
