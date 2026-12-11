#!/usr/bin/env python3
"""Version synchronization check between TTL and documentation."""
import re
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional
import rdflib


@dataclass
class VersionSyncResult:
    """Result of version sync check."""
    passed: bool
    message: str
    ttl_version: Optional[str] = None
    doc_versions: dict = field(default_factory=dict)
    mismatches: list = field(default_factory=list)


def extract_ttl_version(ttl_path: Path) -> Optional[str]:
    """Extract owl:versionInfo from TTL file."""
    try:
        g = rdflib.Graph()
        g.parse(ttl_path, format='turtle')

        # Find owl:versionInfo
        for s, p, o in g.triples((None, rdflib.OWL.versionInfo, None)):
            return str(o)
        return None
    except Exception:
        return None


def extract_doc_versions(project_root: Path, ttl_name: str) -> dict:
    """Extract version references from documentation files.

    ontology/README.md 는 스키마 파일마다 `| `schema/<파일>` | <버전> | ... |` 한 줄을 두므로,
    검사하는 TTL 의 파일 이름으로 그 줄을 찾는다. 표에 그 줄이 없거나 버전 칸이 비면
    progress.md 를 읽었더라도 check_version_sync 가 실패로 판정한다.
    """
    versions = {}

    # Files to check
    files_to_check = [
        ('ontology/README.md', r'^\|\s*`schema/' + re.escape(ttl_name) + r'`\s*\|\s*v?([\d.]+)\s*\|'),
        ('progress.md', r'\*\*현재 버전\*\*: v?([\d.]+)'),
    ]

    for rel_path, pattern in files_to_check:
        file_path = project_root / rel_path
        if file_path.exists():
            content = file_path.read_text(encoding='utf-8')
            match = re.search(pattern, content, re.MULTILINE)
            if match:
                key = f"{rel_path}:{pattern[:30]}..."
                versions[key] = match.group(1)

    return versions


def check_version_sync(ttl_path: Path, project_root: Path) -> VersionSyncResult:
    """
    Check if TTL version matches documentation versions.

    Args:
        ttl_path: Path to the TTL file
        project_root: Root directory of the project

    Returns:
        VersionSyncResult with validation results
    """
    ttl_version = extract_ttl_version(ttl_path)

    if not ttl_version:
        return VersionSyncResult(
            passed=False,
            message="Could not extract owl:versionInfo from TTL"
        )

    doc_versions = extract_doc_versions(project_root, Path(ttl_path).name)

    if not doc_versions:
        return VersionSyncResult(
            passed=False,
            message="Could not extract versions from documentation",
            ttl_version=ttl_version
        )

    # progress.md 의 "현재 버전" 은 어느 TTL 의 것인지 적지 않는다. 그래서 그 값만 맞아도
    # 대상 TTL 의 버전이 문서에 있다는 근거가 되지 못한다. 표의 대상 행은 늘 있어야 한다.
    if not any(ref.startswith('ontology/README.md:') for ref in doc_versions):
        return VersionSyncResult(
            passed=False,
            message=f"No version for schema/{Path(ttl_path).name} in ontology/README.md",
            ttl_version=ttl_version,
            doc_versions=doc_versions
        )

    # Check for mismatches
    mismatches = []
    for doc_ref, doc_ver in doc_versions.items():
        if doc_ver != ttl_version:
            mismatches.append(f"{doc_ref}: {doc_ver} (expected {ttl_version})")

    if mismatches:
        return VersionSyncResult(
            passed=False,
            message=f"Version mismatch in {len(mismatches)} location(s)",
            ttl_version=ttl_version,
            doc_versions=doc_versions,
            mismatches=mismatches
        )

    return VersionSyncResult(
        passed=True,
        message=f"All versions synchronized (v{ttl_version})",
        ttl_version=ttl_version,
        doc_versions=doc_versions
    )
