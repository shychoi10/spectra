#!/usr/bin/env python3
"""frozen_sources.py — verify existing research preservation evidence read-only.

Spec: docs/common/standards/record_keeping_standard.md §2 and naming_conventions.md §7.4.
Cycle: directory cleanup verifies retained originals before active-file checks.
LLM 호출: 0건. Existing ledgers, archives and target files are only read.
Current path/size/SHA256 bindings and authenticated snapshot archive members
verify retained bytes. Archived originals never grant mutable current sources
their filename-classification role. Missing ledgers, unretained originals and
broken archive bindings remain errors.
No new baseline is written and no directory name grants preservation by itself.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from collections import deque
from datetime import datetime
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tarfile
import zipfile

from written_artifact_contracts import copy_selectors, payload_compatible, written_names


# Existing provenance ledgers bind retained source bytes; these are evidence
# locations, not dependencies on either paper's scientific implementation.
SOURCE_LEDGERS = ()

# Architectural provenance entry points, not target-file exceptions. Their
# child records acquire authority only through checked byte bindings.
HISTORY_ROOTS = ()

# Submitted tracks live under history/. Their unchanged ledgers and records
# keep the coordinates recorded at submission; reads translate those here.
TRACK_RELOCATIONS = (('publication/paper/under-review/fixture-track-30580d70', 'publication/paper/history/fixture-track-30580d70'), ('publication/paper/ongoing/fixture-track-c8c143b4', 'publication/paper/history/fixture-track-c8c143b4'), ('publication/paper/ongoing/fixture-track-8775d976', 'publication/paper/history/fixture-track-8775d976'), ('publication/paper/ongoing/fixture-track-6d1f69f2', 'publication/paper/history/fixture-track-6d1f69f2'))


def current_location(value: str) -> str:
    """Translate a recorded repository-relative path to its present track folder."""
    axis, separator, rest = value.partition("/")
    if separator and axis in {"docs", "scripts", "logs"}:
        for before, after in TRACK_RELOCATIONS:
            if rest == before or rest.startswith(before + "/"):
                return axis + "/" + after + rest[len(before):]
    return value


@contextmanager
def _archive_members(path, *, symlink_targets=None):
    """Expose only unique regular members; never extract files to disk."""
    with ExitStack() as stack:
        members = {}
        if zipfile.is_zipfile(path):
            archive = stack.enter_context(zipfile.ZipFile(path))
            for item in archive.infolist():
                mode = item.external_attr >> 16
                regular = not item.is_dir() and stat.S_IFMT(mode) in {0, stat.S_IFREG}
                row = (item.file_size, lambda item=item: archive.read(item)) if regular else None
                if symlink_targets is not None:
                    symlink_targets[item.filename] = (
                        archive.read(item).decode('utf-8')
                        if stat.S_IFMT(mode) == stat.S_IFLNK and item.filename not in members else None)
                members[item.filename] = None if item.filename in members else row
        else:
            archive = stack.enter_context(tarfile.open(path, "r:*"))
            for item in archive.getmembers():
                def read(item=item):
                    with archive.extractfile(item) as stream:
                        return stream.read()
                row = (item.size, read) if item.isfile() else None
                if symlink_targets is not None:
                    symlink_targets[item.name] = item.linkname if item.issym() and item.name not in members else None
                members[item.name] = None if item.name in members else row
        yield members


def _relative_path(root: Path, value: str) -> Path:
    relative = Path(value)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"repository-relative source path required: {value}")
    path = root / relative
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"source escapes repository: {value}")
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ValueError(f"source crosses symlink boundary: {value}")
    return path


def _matches(path: Path, row: dict) -> bool:
    if (not isinstance(row, dict) or type(row.get("bytes")) is not int
            or row["bytes"] < 0 or not isinstance(row.get("sha256"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", row["sha256"])):
        return False
    if not path.is_file() or path.stat().st_size != row["bytes"]:
        return False
    raw = path.read_bytes()
    return len(raw) == row["bytes"] and hashlib.sha256(raw).hexdigest() == row["sha256"]


def _strict_json(raw):
    """근거의 중복 키와 비유한 수는 해석 전에 거절한다."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate evidence key")
            result[key] = value
        return result

    def nonfinite(value):
        raise ValueError("nonfinite evidence value: " + value)

    return json.loads(raw, object_pairs_hook=unique, parse_constant=nonfinite)


def verify_frozen_sources(root: Path, ledgers=SOURCE_LEDGERS,
                          additional_paths=frozenset()) -> tuple[set[str], list[str]]:
    """Verify current exact originals and separately authenticated old snapshots.

    A snapshot's archive envelope and exact member path/size/SHA prove retention
    of that historical identity. A changed or missing current file never gains
    the archived original's filename/dead-code preservation role. Other ledgers
    still require their recorded current file, explicit archive move or update.
    """
    root = Path(root)
    preserved: set[str] = set()
    issues: list[str] = []
    for source_scope, ledger_name in ledgers:
        try:
            # Source-only releases may omit the research track and its ledger
            # together. An existing ledger keeps its retention obligations.
            scope = _relative_path(root, source_scope)
            ledger = _relative_path(root, ledger_name)
            if not scope.exists() and not ledger.exists():
                continue
            if scope.exists() and not scope.is_dir():
                raise ValueError(f"source scope is not a directory: {source_scope}")
            payload = _strict_json(ledger.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("source ledger must be an object")
            if "preserved_files" in payload:
                rows = payload["preserved_files"]
            else:
                rows = [dict(row, path=path) for path, row in payload["members"].items()]
            if not isinstance(rows, list) or not rows:
                raise ValueError("nonempty source bindings required")
            archived = payload.get("archived_preserved_files", {})
            updates = payload.get("maintenance_tool_updates", {})
            with ExitStack() as retained:
                snapshot_members = None
                if "members" in payload and "archive" in payload:
                    snapshot = payload["archive"]
                    if (not isinstance(snapshot, dict)
                            or set(snapshot) != {"path", "bytes", "sha256"}
                            or type(snapshot["bytes"]) is not int or snapshot["bytes"] < 0
                            or not isinstance(snapshot["sha256"], str)
                            or not re.fullmatch(r"[a-f0-9]{64}", snapshot["sha256"])):
                        raise ValueError("invalid historical snapshot archive envelope")
                    bundle = _relative_path(root, current_location(snapshot["path"]))
                    if not _matches(bundle, snapshot):
                        raise ValueError("historical snapshot archive size/hash mismatch")
                    snapshot_members = retained.enter_context(_archive_members(bundle))
                archive = None
                archive_members = {}
                seen: set[str] = set()
                for row in rows:
                    if (not isinstance(row, dict) or not isinstance(row.get("path"), str)
                            or type(row.get("bytes")) is not int or row["bytes"] < 0
                            or not isinstance(row.get("sha256"), str)
                            or not re.fullmatch(r"[a-f0-9]{64}", row["sha256"])):
                        raise ValueError("invalid source binding path/size/hash")
                    recorded = row["path"]
                    relative = current_location(recorded)
                    path = _relative_path(root, relative)
                    if (relative not in additional_paths
                            and not (relative.startswith(source_scope.rstrip("/") + "/")
                                     and relative.endswith(".py"))):
                        continue
                    if relative in seen:
                        raise ValueError(f"duplicate source binding: {relative}")
                    seen.add(relative)
                    if snapshot_members is not None:
                        member = snapshot_members.get(recorded)
                        if (member is None or member[0] != row["bytes"]
                                or hashlib.sha256(member[1]()).hexdigest() != row["sha256"]):
                            raise ValueError(f"historical snapshot member missing/changed: {relative}")
                    if recorded in archived:
                        record = archived[recorded]
                        if record["sha256"] != row["sha256"]:
                            raise ValueError(f"archive/source hash conflict: {relative}")
                        if archive is None:
                            bundle = _relative_path(root, current_location(payload["bundle"]))
                            if hashlib.sha256(bundle.read_bytes()).hexdigest() != payload["bundle_sha256"]:
                                raise ValueError("history bundle hash mismatch")
                            archive = retained.enter_context(tarfile.open(bundle, "r:gz"))
                            for item in archive.getmembers():
                                archive_members[item.name] = None if item.name in archive_members else item
                        member = archive_members.get(record["member"])
                        if member is None or not member.isfile():
                            raise ValueError("archive member missing/ambiguous: " + relative)
                        body = archive.extractfile(member)
                        if member.size != row["bytes"] or body is None:
                            raise ValueError(f"archived source mismatch: {relative}")
                        with body:
                            if hashlib.sha256(body.read()).hexdigest() != row["sha256"]:
                                raise ValueError(f"archived source mismatch: {relative}")
                    elif recorded in updates:
                        update = updates[recorded]
                        if (update["original_sha256"] != row["sha256"] or not path.is_file()
                                or hashlib.sha256(path.read_bytes()).hexdigest() != update["current_sha256"]):
                            raise ValueError(f"maintenance source mismatch: {relative}")
                    elif not _matches(path, row):
                        if snapshot_members is None:
                            issues.append(f"frozen source missing/changed: {relative} ({ledger_name})")
                    else:
                        preserved.add(relative)
        except (OSError, ValueError, KeyError, TypeError, AttributeError,
                tarfile.TarError, zipfile.BadZipFile) as exc:
            issues.append(f"frozen source ledger invalid: {ledger_name}: {exc}")
    return preserved, issues


def _archive_catalog(value):
    """Identify the archive envelope separately from validating its contents.

    A malformed member row must not turn an archive's rows into independent
    path/hash evidence. Scope and schema validation happen before consumption.
    """
    if not isinstance(value, dict) or "members" not in value:
        return None
    catalog = value.get("archive")
    if isinstance(catalog, dict):
        return catalog.get("path"), catalog.get("sha256"), catalog.get("bytes"), False
    if "bundle" in value or "bundle_sha256" in value:
        return value.get("bundle"), value.get("bundle_sha256"), None, False
    if "path" in value and ("sha256" in value or "bytes" in value):
        return value.get("path"), value.get("sha256"), value.get("bytes"), True
    return None


def _authenticated_records(root, scopes, mappings, evidence_roots, *, archive_query=None,
                           catalog_targets=frozenset(), catalog_bindings=None):
    """Follow existing authority roots through exact JSON/source/archive pins.

    Neighboring records, mutually pinned untrusted records and Git existence
    never bootstrap authority. Public paths are resolved only in an external
    repository already identified by a root's checked canonical source.
    """
    root = Path(root).resolve()
    documents, tracks, sources, errors = {}, {}, {}, []
    queue = deque()
    public_roots = {}
    seen = set()
    source_digests = {}
    sha = re.compile(r"[a-fA-F0-9]{64}")
    prefixes = sorted(mappings.items(), key=lambda pair: -len(pair[0]))

    def read_bound(path, checksum, size=None):
        if (not isinstance(checksum, str) or not sha.fullmatch(checksum)
                or size is not None and (type(size) is not int or size < 0)
                or path.is_symlink() or any(parent.is_symlink() for parent in path.parents)
                or not path.is_file()):
            return None
        raw = path.read_bytes()
        return raw if (hashlib.sha256(raw).hexdigest() == checksum.lower()
                       and (size is None or len(raw) == size)) else None

    def archive_bound(path, checksum, size=None):
        if (not isinstance(checksum, str) or not sha.fullmatch(checksum)
                or size is not None and (type(size) is not int or size < 0)
                or any(parent.is_symlink() for parent in (path, *path.parents)) or not path.is_file()
                or size is not None and path.stat().st_size != size):
            return False
        actual = hashlib.sha256()
        count = 0
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                actual.update(chunk)
                count += len(chunk)
        return actual.hexdigest() == checksum.lower() and (size is None or count == size)

    def add(path, raw, track):
        identity = (path, hashlib.sha256(raw).hexdigest())
        if identity in seen:
            return
        seen.add(identity)
        if path.suffix == ".json":
            # A historical coordinate may have several authenticated versions.
            # Keep each immutable identity, rather than overwriting a version
            # or treating a valid earlier archive as corruption of today's file.
            documents[identity], tracks[path] = raw, track
            # Queue immutable bytes, not every decoded child tree at once.
            # JSON must still pass strict validation before it can add edges.
            queue.append((identity, raw, track))
        elif path.suffix == ".py":
            sources[identity] = (raw, track)

    def private_path(path, track):
        """Require the literal and resolved coordinates to share the track."""
        if not path.is_relative_to(root):
            return None
        resolved = path.resolve()
        return path if (resolved.is_relative_to(root)
                        and path.relative_to(root).parts[1:5] == track
                        and resolved.relative_to(root).parts[1:5] == track
                        and not any(parent.is_symlink() for parent in (path, *path.parents))) else None

    def locate(value, record, track, public=False):
        if not isinstance(value, str) or not value or "\x00" in value or ".." in Path(value).parts:
            return None
        if value.startswith("public:"):
            public, value = True, value[len("public:"):]
        if public:
            base = public_roots.get(track)
            if base is None or Path(value).is_absolute():
                return None
            path = base / value
            return path if path.resolve().is_relative_to(base) else None
        path = Path(value)
        if path.is_absolute():
            return private_path(path, track)
        if value.startswith("logs/paper/"):
            value = "logs/publication/paper/" + value[len("logs/paper/"):]
        if value.startswith(("logs/", "scripts/", "docs/", "data/", "vectordb/")):
            for before, after in prefixes:
                if value == before or value.startswith(before + "/"):
                    value = after + value[len(before):]
                    break
            value = current_location(value)
            path = root / value
            return private_path(path, track)
        path = record.parent / value
        if path.is_relative_to(root):
            return private_path(path, track)
        return path if (track in public_roots
                        and path.resolve().is_relative_to(public_roots[track])) else None

    def follow(value, checksum, size, record, track, public=False):
        path = locate(value, record, track, public)
        if path is None or path.suffix not in {".json", ".py"}:
            return
        raw = read_bound(path, checksum, size)
        if raw is not None:
            add(path, raw, track)

    def previous_status_snapshot(payload, record, track):
        # An authority root can retain the exact original status inline. Read
        # that closed restoration frame as another immutable status version;
        # encoded neighbors and nested declarations supply no authority.
        if not isinstance(payload, dict) or "previous_status_snapshot" not in payload:
            return None
        frame = payload["previous_status_snapshot"]
        fields = {"original_path", "sha256", "encoding", "content", "restore"}
        if (not isinstance(frame, dict) or frame.keys() != fields
                or not all(isinstance(frame[field], str) for field in fields)
                or frame["encoding"] != "base64" or not sha.fullmatch(frame["sha256"])):
            raise ValueError("invalid previous status snapshot frame")
        original = Path(frame["original_path"])
        if (original.is_absolute() or "\x00" in frame["original_path"]
                or ".." in original.parts or original.as_posix() != frame["original_path"]
                or original.name != "status.json" or original.parts[:1] != ("logs",)
                or original.parts[1:5] != track
                or private_path(root / original, track) is None):
            raise ValueError("previous status snapshot crosses its status/track boundary")
        logical = locate(frame["original_path"], record, track)
        if (logical is None or logical.name != "status.json"
                or logical.relative_to(root).parts[:1] != ("logs",)):
            raise ValueError("previous status snapshot has an invalid restored coordinate")
        raw = base64.b64decode(frame["content"], validate=True)
        if hashlib.sha256(raw).hexdigest() != frame["sha256"].lower():
            raise ValueError("previous status snapshot content hash mismatch")
        if not isinstance(_strict_json(raw), dict):
            raise ValueError("previous status snapshot must contain a JSON object")
        return logical, raw

    for name in evidence_roots:
        track = Path(name).parts[1:5]
        if Path(*Path(name).parts[:5]) not in scopes:
            continue
        try:
            path = _relative_path(root, name)
            if not path.exists():
                continue
            if private_path(path, track) is None:
                raise ValueError("evidence root crosses a track or symlink boundary")
            raw = path.read_bytes()
            payload = _strict_json(raw)
            snapshot = previous_status_snapshot(payload, path, track)
            # Canonical source rows are already explicit root-ledger bindings.
            for row in payload.get("external_scientific_sources", []):
                external = Path(row.get("canonical_path", ""))
                body = read_bound(external, row.get("sha256")) if external.is_absolute() else None
                if body is None:
                    continue
                repositories = [parent for parent in external.parents if (parent / ".git").exists()]
                if repositories:
                    base = repositories[0].resolve()
                    if track in public_roots and public_roots[track] != base:
                        raise ValueError("ambiguous public evidence repository")
                    public_roots[track] = base
                    add(external, body, track)
            add(path, raw, track)
            if snapshot is not None:
                add(snapshot[0], snapshot[1], track)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            errors.append("evidence root invalid: " + name + ": " + str(exc))

    while queue:
        (record, version), raw, track = queue.popleft()
        try:
            payload = _strict_json(raw)
            if not isinstance(payload, (dict, list)):
                documents.pop((record, version), None)
                continue
        except (ValueError, TypeError) as exc:
            documents.pop((record, version), None)
            errors.append("authenticated evidence invalid: " + str(record) + ": " + str(exc))
            continue
        try:
            def consume_archive(value):
                catalog = _archive_catalog(value)
                if catalog is None:
                    return
                archive_name, checksum, size, nested = catalog
                archive_path = locate(archive_name, record, track)
                # A corpus/document ZIP inventory can use the same structural
                # fields. Evidence outside this research scope supplies no
                # authority edge; it is not a broken preservation archive.
                if archive_path is None:
                    return
                rows = value["members"]
                def valid_row(row, path=None):
                    if not isinstance(row, dict):
                        return False
                    logical = path if path is not None else row.get("original_path", row.get("path", row.get("member")))
                    if (not isinstance(logical, str)
                            or not all(field not in row or isinstance(row[field], str)
                                       for field in ("path", "member", "original_path"))):
                        return False
                    if "symlink" in row:
                        return isinstance(row["symlink"], str) and not {"bytes", "sha256"} & row.keys()
                    return (type(row.get("bytes")) is int and row["bytes"] >= 0
                            and isinstance(row.get("sha256"), str) and sha.fullmatch(row["sha256"]))
                if isinstance(rows, dict):
                    valid_rows = all(valid_row(row, name) for name, row in rows.items())
                elif isinstance(rows, list):
                    valid_rows = all(valid_row(row) for row in rows)
                else:
                    valid_rows = False
                if (not valid_rows or nested and (type(size) is not int or size < 0)
                        or not isinstance(checksum, str) or not sha.fullmatch(checksum)):
                    errors.append("authenticated archive catalog invalid: " + str(archive_name)
                                  + " (" + str(record) + ")")
                    return
                if not archive_bound(archive_path, checksum, size):
                    errors.append("authenticated archive missing/changed: " + str(archive_name)
                                  + " (" + str(record) + ")")
                    return
                rows = [dict(row, path=name, member=name) for name, row in rows.items()] if isinstance(rows, dict) else rows
                symlink_targets = {}
                with _archive_members(archive_path, symlink_targets=symlink_targets) as members:
                    for row in rows:
                        name = row.get("member", row.get("path"))
                        if "symlink" in row:
                            if symlink_targets.get(name) != row["symlink"]:
                                errors.append("authenticated archive symlink missing/ambiguous/changed: " + str(name)
                                              + " (" + str(record) + ")")
                            # A recorded link's spelling is preserved, but it
                            # never authenticates file content or a producer.
                            continue
                        path = locate(row.get("original_path", row.get("path", name)), record, track)
                        member = members.get(name)
                        if path is None:
                            continue
                        target = path.is_relative_to(root) and path.relative_to(root).as_posix() in catalog_targets
                        if not target and path.suffix not in {".json", ".py"}:
                            continue
                        if (member is None or type(row.get("bytes")) is not int
                                or member[0] != row["bytes"]):
                            errors.append("authenticated archive member missing/ambiguous: " + str(name)
                                          + " (" + str(record) + ")")
                            continue
                        body = member[1]()
                        if hashlib.sha256(body).hexdigest() != row.get("sha256"):
                            errors.append("authenticated archive member changed: " + str(name)
                                          + " (" + str(record) + ")")
                            continue
                        if target and catalog_bindings is not None:
                            catalog_bindings.setdefault((record, version), set()).add(
                                (path.relative_to(root).as_posix(), row["sha256"], row["bytes"]))
                        # The catalog already pins every member. Querying its
                        # raw bytes selects related metadata to decode; it does
                        # not grant authority or replace the byte verification.
                        # Producer code remains available for output contracts.
                        if (nested and path.suffix == '.json' and archive_query is not None
                                and not archive_query(body)):
                            continue
                        add(path, body, track)

            def visit(value, key=None, public=False):
                if isinstance(value, dict):
                    consume_archive(value)
                    if "sha256" in value:
                        follow(value.get("path", value.get("original_path", value.get("name", key))),
                               value["sha256"], value.get("bytes", value.get("size")), record, track, public)
                    for field, child in value.items():
                        if isinstance(child, str) and isinstance(field, str):
                            if (field in {"code_sha256", "previous_code_sha256", "producer_sha256",
                                          "runner_sha256", "dispatcher_sha256"} and sha.fullmatch(child)):
                                source_digests.setdefault(track, set()).add(child.lower())
                            if sha.fullmatch(child):
                                follow(field, child, None, record, track, public)
                            for suffix in ("_path", "_file", "_snapshot"):
                                if field.endswith(suffix) and field[:-len(suffix)] + "_sha256" in value:
                                    stem = field[:-len(suffix)]
                                    follow(child, value[stem + "_sha256"], value.get(stem + "_bytes"), record, track)
                        # Catalog members acquire authority through their
                        # checked archive bytes, never by borrowing an ordinary
                        # adjacent path/SHA row when the archive is invalid.
                        if field != "members" or _archive_catalog(value) is None:
                            visit(child, field, public or field == "sha256_by_public_relative_path")
                elif isinstance(value, list):
                    for child in value:
                        visit(child, public=public)
            visit(payload)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, tarfile.TarError, zipfile.BadZipFile) as exc:
            errors.append("authenticated evidence invalid: " + str(record) + ": " + str(exc))
    # An authenticated protocol can retain an earlier code digest without an
    # original coordinate. Matching source bytes authenticate that code's
    # content for writer interpretation, never its current path or any output.
    # Search only Python files in this research track, not unrelated JSON/raw data.
    for scope in scopes:
        track = scope.parts[1:5]
        wanted = source_digests.get(track, set())
        if not wanted:
            continue
        for axis in ("logs", "scripts", "docs"):
            base = root / axis / Path(*track)
            for directory, children, filenames in os.walk(base):
                if ".git" in (*children, *filenames):
                    children[:] = []
                    continue
                children[:] = [name for name in children
                               if name not in {"node_modules", ".venv", "__pycache__"}
                               and not (Path(directory) / name).is_symlink()]
                for name in filenames:
                    if not name.endswith(".py"):
                        continue
                    path = Path(directory) / name
                    if private_path(path, track) is None:
                        continue
                    try:
                        raw = path.read_bytes()
                        if hashlib.sha256(raw).hexdigest() in wanted:
                            add(path, raw, track)
                    except OSError:
                        continue
    return documents, tracks, sources, errors


def historical_artifact_bindings(root: Path, paths: set[str], verified_producers=frozenset(), *, evidence_roots=None):
    """Read historical path bindings without making a new preservation baseline.

    A matching byte ledger and a terminal execution receipt answer different
    questions. The first verifies the original bytes; the second establishes an
    explicitly recorded historical input/producer/output role for the naming
    check only. Directory names and a candidate's own declarations prove neither.
    Unbound new neighbors keep their ordinary naming verdict.
    """
    root = Path(root).resolve()
    candidates = {p for p in paths if p.startswith("logs/publication/paper/")}
    if not candidates:
        return {}, {}, []
    scopes = {Path(*Path(p).parts[:5]) for p in candidates}
    evidence_roots = tuple(evidence_roots) if evidence_roots is not None else (
        *(name for _, name in SOURCE_LEDGERS), *HISTORY_ROOTS)
    mappings = {}
    source_catalogs = []
    basenames = {Path(p).name for p in candidates}
    populations = {}
    record_name = re.compile(
        r"manifest|plan|protocol|result|completion|closure|checkpoint|preservation|"
        r"readback|diagnostic|audit|checks|failure|self[-_]test|inputs|binding|receipt|status|index|contract", re.I)
    for scope in scopes:
        scope_path = _relative_path(root, scope.as_posix())
        consolidation = scope_path / "maintenance" / "consolidation.json"
        if consolidation.is_file() and consolidation.relative_to(root).as_posix() in evidence_roots:
            payload = _strict_json(consolidation.read_text(encoding="utf-8"))
            mappings.update(payload.get("path_prefix_map", {}))
            if isinstance(payload.get("source_archive"), dict):
                source_catalogs.append((consolidation, payload["source_archive"]))
        # An independent review may be retained with the paper's code or
        # documentation while binding an output in logs. Follow that same
        # track across the three asset axes, never across research tracks.
        evidence_scopes = [Path(axis, *scope.parts[1:]) for axis in ("logs", "scripts", "docs")]
        for evidence_scope in evidence_scopes:
            for directory, children, filenames in os.walk(_relative_path(root, evidence_scope.as_posix())):
                if ".git" in (*children, *filenames):
                    children[:] = []
                    continue
                children[:] = [n for n in children if n not in {"node_modules", ".venv", "__pycache__"}]
                for name in filenames:
                    if name in basenames:
                        populations.setdefault((scope.parts[1:], name), set()).add(
                            (Path(directory) / name).relative_to(root).as_posix())
    queries = {name.encode('utf-8') for name in basenames}
    for relative in candidates:
        path = _relative_path(root, relative)
        if path.is_file():
            checksum = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                    checksum.update(chunk)
                    if path.suffix == '.json':
                        queries.update(re.findall(rb'[a-fA-F0-9]{64}', chunk))
            queries.add(checksum.hexdigest().encode())
    queries = {query.lower() for query in queries}
    query_tokens = re.compile(rb'[^\s/\\"\[\]{}():,;]+')
    def archive_query(raw):
        # Token lookup is linear in the archive bytes and independent of the
        # number of candidate fingerprints; no giant alternation is needed.
        return any(match.group().lower() in queries for match in query_tokens.finditer(raw))
    catalog_bindings = {}
    authenticated, record_tracks, authenticated_sources, authentication_errors = _authenticated_records(
        root, scopes, mappings, evidence_roots, archive_query=archive_query,
        catalog_targets=candidates, catalog_bindings=catalog_bindings)
    records = set(authenticated)
    for (record, _), raw in authenticated.items():
        payload = _strict_json(raw)
        if isinstance(payload, dict) and isinstance(payload.get("source_archive"), dict):
            if not any(previous == record for previous, _ in source_catalogs):
                source_catalogs.append((record, payload["source_archive"]))

    def record_track(record):
        return record_tracks.get(record, record.relative_to(root).parts[1:5]
                                 if record.is_relative_to(root) else ())

    def record_label(record):
        return record.relative_to(root).as_posix() if record.is_relative_to(root) else str(record)
    needles = re.compile("|".join(re.escape(Path(p).name) for p in candidates))
    # Raw parsed documents can be much larger than their preservation records.
    # Every full filename contains its own suffix, so a factored suffix search
    # can reject unrelated text before the more expensive full-name search.
    # Unusual names retain their full spelling as the necessary substring.
    endings = set()
    for name in basenames:
        ending = re.search(r"(?:_v\d+|_final|_old|_bak|\.bak|~)(?:\.[^/]*)?$", name, re.I)
        endings.add(ending.group() if ending else name)
    suffix_needles = re.compile("|".join(re.escape(ending) for ending in endings))

    def mentions_candidate(text):
        return bool(suffix_needles.search(text) and needles.search(text))

    mapped_prefixes = sorted(mappings.items(), key=lambda pair: -len(pair[0]))
    bound = {p: [] for p in candidates}
    roles = {p: [] for p in candidates}
    named_bindings = {p: [] for p in candidates}
    digest = re.compile(r"[0-9a-fA-F]{64}")

    def locate(value, record):
        if (not isinstance(value, str) or not value or "\x00" in value
                or value.rsplit("/", 1)[-1] not in basenames):
            return None
        path = Path(value)
        if path.is_absolute():
            try:
                value = path.relative_to(root).as_posix()
            except ValueError:
                return None
        if value.startswith("logs/paper/"):
            # Earlier publication-axis spelling in unchanged provenance records.
            value = "logs/publication/paper/" + value[len("logs/paper/"):]
        elif not value.startswith(("logs/", "scripts/", "docs/")):
            if not record.is_relative_to(root):
                return None
            value = (record.parent.relative_to(root) / value).as_posix()
        if ".." in Path(value).parts:
            return None
        for before, after in mapped_prefixes:
            if value == before or value.startswith(before + "/"):
                value = after + value[len(before):]
                break
        value = current_location(value)
        return value if value in candidates and value != record_label(record) else None

    def remember(value, checksum, size, record):
        target = locate(value, record)
        valid = (isinstance(checksum, str) and digest.fullmatch(checksum)
                 and (size is None or (type(size) is int and size >= 0)))
        record_relative = record_label(record)
        if target is not None:
            bound[target].append((checksum.lower() if valid else None, size, record_relative))
        elif (valid and isinstance(value, str) and value in basenames
              and Path(value).name == value):
            # A basename-only digest does not declare an original path. It can
            # establish a naming role only with a separately verified producer
            # write contract and a unique physical candidate in this track.
            population = populations.get((record_track(record), value), set())
            if len(population) == 1:
                candidate = next(iter(population))
                if candidate in named_bindings and candidate != record_relative:
                    named_bindings[candidate].append((checksum.lower(), size, record_relative))

    def visit(value, record, key=None):
        if isinstance(value, dict):
            if "sha256" in value:
                remember(value.get("path", value.get("name", key)), value["sha256"],
                         value.get("bytes", value.get("size")), record)
            for field, child in value.items():
                if isinstance(child, str):
                    # Named field pairs carry their own roles; unrelated hashes
                    # in the same object cannot stand in for a missing binding.
                    for suffix in ("_path", "_file", "_snapshot"):
                        if field.endswith(suffix):
                            prefix = field[:-len(suffix)]
                            if prefix + "_sha256" in value:
                                remember(child, value[prefix + "_sha256"], value.get(prefix + "_bytes"), record)
                    if isinstance(field, str) and digest.fullmatch(child):
                        remember(field, child, None, record)
                if field != "members" or _archive_catalog(value) is None:
                    visit(child, record, field)
            # A dispatched, finished guard records what actually ran, including
            # failed first attempts. This does not claim a checksum verification.
            terminal = value.get("state") in {"CHILD_EXITED", "CHILD_FAILED", "TIMEOUT", "CANCELLED"}
            if (terminal and value.get("child_dispatched") is True
                    and isinstance(value.get("started_utc"), str)
                    and isinstance(value.get("finished_utc"), str)
                    and isinstance(value.get("command"), list)):
                try:
                    started = datetime.fromisoformat(value["started_utc"].replace("Z", "+00:00"))
                    finished = datetime.fromisoformat(value["finished_utc"].replace("Z", "+00:00"))
                    if started.tzinfo is None or finished.tzinfo is None or finished < started:
                        return
                except ValueError:
                    return
                for argument in value["command"]:
                    target = locate(argument, record)
                    if target:
                        roles[target].append(record_label(record) + ":command")
        elif isinstance(value, list):
            for child in value:
                visit(child, record)

    copy_parents = {(_relative_path(root, relative).parent.parent) for relative in candidates}

    def copy_record_roles(payload, record):
        if not isinstance(payload, dict) or record.parent not in copy_parents:
            return
        pinned = []
        def collect(value):
            if isinstance(value, dict):
                if (isinstance(value.get("path"), str) and value["path"].endswith(".py")
                        and isinstance(value.get("sha256"), str) and digest.fullmatch(value["sha256"])
                        and type(value.get("bytes")) is int and value["bytes"] >= 0):
                    pinned.append(value)
                for child in value.values():
                    collect(child)
            elif isinstance(value, list):
                for child in value:
                    collect(child)
        collect(payload)
        for directory in {Path(relative).parent for relative in candidates
                          if _relative_path(root, relative).parent.parent == record.parent}:
            producer_sources = {}
            for row in pinned:
                path = _relative_path(root, (directory / Path(row["path"]).name).as_posix())
                if path.is_symlink() or not _matches(path, row):
                    continue
                try:
                    producer_sources[path.stem] = (path, path.read_text(encoding="utf-8"))
                except (OSError, UnicodeError):
                    continue
            modules = {name: text for name, (_, text) in producer_sources.items()}
            for producer, text in producer_sources.values():
                for subdirectory, selectors in copy_selectors(text, record.name, modules):
                    for field, index in selectors:
                        try:
                            row = payload[field] if index is None else payload[field][index]
                            name = Path(row["path"]).name
                            if (not isinstance(row, dict) or not isinstance(row.get("sha256"), str)
                                    or not digest.fullmatch(row["sha256"])
                                    or type(row.get("bytes")) is not int or row["bytes"] < 0):
                                continue
                            target = record.parent / subdirectory / name
                            relative = target.relative_to(root).as_posix()
                            if (relative in candidates and not target.is_symlink() and _matches(target, row)):
                                roles[relative].append(record.relative_to(root).as_posix()
                                                       + ":recorded-copy:" + producer.relative_to(root).as_posix())
                        except (KeyError, IndexError, TypeError, ValueError, OSError):
                            continue

    archive_issues = list(authentication_errors)
    retained_member_archives = {}
    archived_writer_contracts = {}

    def archived_output_contracts():
        # A retained producer can bind an output through a separate receipt:
        # the producer actually writes the fixed artifact, hashes that Path,
        # and serializes the digest plus its own source identity. Verify the
        # archive and each source before interpreting this limited grammar.
        for record, catalog in source_catalogs:
            if (not isinstance(catalog.get("path"), str)
                    or not isinstance(catalog.get("sha256"), str)
                    or not digest.fullmatch(catalog["sha256"])
                    or type(catalog.get("bytes")) is not int
                    or not isinstance(catalog.get("members"), list)):
                continue
            try:
                path = _relative_path(root, catalog["path"])
                track = record.relative_to(root).parts[1:5]
                if (path.is_symlink() or not path.is_file()
                        or path.relative_to(root).parts[1:5] != track):
                    continue
                if not _matches(path, catalog):
                    archive_issues.append("retained producer archive missing/changed: " + catalog["path"])
                    continue
                with tarfile.open(path, "r:*") as archive:
                    members = {}
                    for member in archive.getmembers():
                        members[member.name] = None if member.name in members else member
                    for row in catalog["members"]:
                        if (not isinstance(row, dict) or not isinstance(row.get("path"), str)
                                or not row["path"].endswith(".py")
                                or Path(row["path"]).parts[1:5] != track
                                or not isinstance(row.get("sha256"), str)
                                or not digest.fullmatch(row["sha256"])
                                or type(row.get("bytes")) is not int):
                            continue
                        member = members.get(row["path"])
                        if member is None or not member.isfile() or member.size != row["bytes"]:
                            continue
                        body = archive.extractfile(member).read()
                        if (hashlib.sha256(body).hexdigest() != row["sha256"].lower()
                                or not any(name.encode() in body for name in basenames)):
                            continue
                        identities, references = {}, {}
                        names = written_names(body.decode("utf-8"), identities=identities,
                                              references=references)
                        for receipt, fields in references.items():
                            fields = {field for field in fields if field[2] in names and field[2] in basenames}
                            if receipt in names and identities.get(receipt) and fields:
                                archived_writer_contracts.setdefault((track, receipt), []).append(
                                    (row["path"], row["sha256"].lower(), identities[receipt], fields))
            except (OSError, ValueError, UnicodeError, KeyError, tarfile.TarError):
                archive_issues.append("retained producer archive unreadable: " + catalog["path"])

    def archive_receipt_roles(payload, record):
        def select(field):
            value = payload
            for key in field:
                if not isinstance(value, dict) or key not in value:
                    return None
                value = value[key]
            return value
        contracts = archived_writer_contracts.get((record_track(record), record.name), [])
        for producer, checksum, identities, references in contracts:
            if not any(select(field) == checksum for field in identities):
                continue
            for name in {field[2] for field in references}:
                path = record.parent / name
                relative = path.relative_to(root).as_posix()
                if relative not in candidates or path.is_symlink() or not path.is_file():
                    continue
                fields = [(field, kind) for field, kind, target in references if target == name]
                if not any(kind == "artifact_digest" for _, kind in fields):
                    continue
                actual_sha = hashlib.sha256(path.read_bytes()).hexdigest()
                size = path.stat().st_size
                if all((select(field) == actual_sha if kind == "artifact_digest"
                        else type(select(field)) is int and select(field) == size)
                       for field, kind in fields):
                    roles[relative].append(record.relative_to(root).as_posix()
                                           + ":retained-producer-output:" + producer)

    def retained_member_roles(payload, record):
        # An existing archived-path ledger can also identify an unchanged loose
        # copy of its complete member path. This proves the retained-member
        # role and matching bytes, never a binding of that copy's new location.
        if (not isinstance(payload, dict) or payload.get("schema") != "KDD_VERIFIED_ARCHIVED_PATHS"
                or not isinstance(payload.get("entries"), dict)):
            return
        for original, row in payload["entries"].items():
            if (not isinstance(original, str) or not isinstance(row, dict)
                    or not all(isinstance(row.get(k), str) for k in ("container", "member", "sha256", "archive_sha256"))
                    or not digest.fullmatch(row["sha256"]) or not digest.fullmatch(row["archive_sha256"])
                    or type(row.get("bytes")) is not int or row["bytes"] < 0):
                continue
            member_name = row["member"]
            member_path = Path(member_name)
            if (member_path.is_absolute() or ".." in member_path.parts
                    or member_path.as_posix() != member_name or member_name == "."):
                continue
            matching = [relative for relative in candidates
                        if Path(relative).parts[1:5] == record.relative_to(root).parts[1:5]
                        and relative.endswith("/" + member_name)
                        and not any(":retained-archive-member:" in role for role in roles[relative])]
            if not matching:
                continue
            try:
                archive_path = _relative_path(root, row["container"])
                if (archive_path.is_symlink() or not archive_path.is_file()
                        or archive_path.relative_to(root).parts[1:5] != record.relative_to(root).parts[1:5]):
                    continue
                key = (archive_path, row["archive_sha256"].lower())
                if key not in retained_member_archives:
                    checksum = hashlib.sha256()
                    with archive_path.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
                            checksum.update(chunk)
                    retained_member_archives[key] = checksum.hexdigest() == key[1]
                if not retained_member_archives[key]:
                    archive_issues.append("retained member archive missing/changed: " + row["container"])
                    continue
                with tarfile.open(archive_path, "r:*") as archive:
                    matches = [member for member in archive.getmembers() if member.name == member_name]
                    if len(matches) != 1 or not matches[0].isfile() or matches[0].size != row["bytes"]:
                        archive_issues.append("retained archive member missing/ambiguous: " + member_name)
                        continue
                    body = archive.extractfile(matches[0]).read()
                if len(body) != row["bytes"] or hashlib.sha256(body).hexdigest() != row["sha256"].lower():
                    archive_issues.append("retained archive member missing/changed: " + member_name)
                    continue
                for relative in matching:
                    target = _relative_path(root, relative)
                    if not target.is_symlink() and _matches(target, row):
                        roles[relative].append(record.relative_to(root).as_posix()
                                               + ":retained-archive-member:" + original)
            except (OSError, ValueError, KeyError, tarfile.TarError):
                archive_issues.append("retained member evidence unreadable: " + original)

    def archived_records(payload, index):
        # Existing content-store indexes retain original metadata paths while
        # binding each ZIP member by its own size and SHA256. Read in memory;
        # never restore files or treat an unchecked archive as evidence.
        if not isinstance(payload, dict) or payload.get("schema") != "www-history-content-store-v1":
            return
        with ExitStack() as stack:
            archives = {}
            for row in payload.get("files", []):
                if not isinstance(row, dict) or not all(k in row for k in ("path", "storage", "member", "sha256", "bytes")):
                    continue
                if not all(isinstance(row[key], str) for key in ("path", "storage", "member")):
                    continue
                logical = _relative_path(root, row["path"])
                if (logical.relative_to(root).as_posix() in candidates or logical.suffix != ".json"
                        or not record_name.search(logical.name)):
                    continue
                if (not isinstance(row["sha256"], str) or not digest.fullmatch(row["sha256"])
                        or type(row["bytes"]) is not int or row["bytes"] < 0):
                    continue
                storage = Path(row["storage"])
                if storage.is_absolute() or ".." in storage.parts:
                    continue
                bundle = index.parent / storage
                if bundle.is_symlink() or not bundle.resolve().is_relative_to(root):
                    continue
                try:
                    if bundle not in archives:
                        archive = stack.enter_context(zipfile.ZipFile(bundle))
                        members = {}
                        for member in archive.infolist():
                            # A duplicate member has ambiguous bytes and cannot
                            # act as a content-addressed preservation record.
                            members[member.filename] = None if member.filename in members else member
                        archives[bundle] = (archive, members)
                    archive, members = archives[bundle]
                    member = members.get(row["member"])
                    if member is None or member.is_dir():
                        continue
                    body = archive.read(member)
                    text = body.decode("utf-8")
                    if not mentions_candidate(text):
                        continue
                    if len(body) != row["bytes"] or hashlib.sha256(body).hexdigest() != row["sha256"].lower():
                        archive_issues.append("historical metadata member missing/changed: " + row["path"])
                        continue
                    visit(_strict_json(text), logical)
                except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                    # The archived metadata grants no role or byte binding when
                    # unreadable; its candidate stays an ordinary failure.
                    continue

    archived_output_contracts()
    archived_producer_hashes = {contract[1] for contracts in archived_writer_contracts.values()
                               for contract in contracts}
    for record, version in sorted(records):
        if record_label(record) in candidates or record.is_symlink():
            continue
        try:
            for relative, checksum, size in catalog_bindings.get((record, version), ()):
                remember(relative, checksum, size, record)
            if record.suffix == ".jsonl":
                with record.open(encoding="utf-8") as stream:
                    for line in stream:
                        if line.strip() and mentions_candidate(line):
                            visit(_strict_json(line), record)
            else:
                text = authenticated[record, version].decode("utf-8")
                # An index need not spell out the producer named inside an
                # archived manifest, so inspect its declared schema as well.
                if (mentions_candidate(text) or record.name == "index.json"
                        or any(checksum in text for checksum in archived_producer_hashes)):
                    payload = _strict_json(text)
                    visit(payload, record)
                    copy_record_roles(payload, record)
                    archived_records(payload, record)
                    if record.is_relative_to(root):
                        retained_member_roles(payload, record)
                        archive_receipt_roles(payload, record)
        except (OSError, ValueError, RecursionError):
            # No parseable evidence means no preservation grant. The original
            # candidate remains a naming failure rather than becoming exempt.
            continue
    verified, observed, issues = {}, {}, archive_issues
    for relative, rows in bound.items():
        if not rows:
            continue
        path = _relative_path(root, relative)
        if path.is_file() and not path.is_symlink():
            size = path.stat().st_size
            checksum = hashlib.sha256(path.read_bytes()).hexdigest()
            matches = [record for expected, count, record in rows
                       if checksum == expected and (count is None or count == size)]
            if matches:
                verified[relative] = sorted(set(matches))
                continue
        issues.append("historical artifact missing/changed: " + relative)
    writer_contracts = {}
    producer_identities = {}
    needed_tracks = {Path(relative).parts[1:5] for relative in candidates}
    producer_modules = {}
    producer_bytes = {}
    for producer in sorted(verified_producers):
        source = _relative_path(root, producer)
        if (producer.endswith(".py") and Path(producer).parts[1:5] in needed_tracks
                and not source.is_symlink()):
            try:
                raw = source.read_bytes()
                producer_modules.setdefault(source.parent, {})[source.stem] = raw.decode("utf-8")
                producer_bytes[producer] = raw
            except (OSError, UnicodeError):
                continue
    for producer in sorted(verified_producers):
        track = Path(producer).parts[1:5]
        if not producer.endswith(".py") or track not in needed_tracks:
            continue
        try:
            source = _relative_path(root, producer)
            if source.is_symlink():
                continue
            identities, templates = {}, {}
            raw = producer_bytes.get(producer)
            if raw is None:
                continue
            for name in written_names(raw.decode("utf-8"), identities=identities,
                                      modules=producer_modules.get(source.parent, {}), templates=templates):
                writer_contracts.setdefault((track, name), set()).add(producer)
            if identities:
                checksum = hashlib.sha256(raw).hexdigest()
                for name, fields in identities.items():
                    producer_identities.setdefault((track, name), []).append((producer, checksum, fields, templates.get(name, [])))
        except (OSError, ValueError, RecursionError):
            continue
    for (source, version), (raw, track) in authenticated_sources.items():
        if source.is_relative_to(root) and source.relative_to(root).as_posix() in verified_producers:
            continue
        try:
            text = raw.decode("utf-8")
            identities, templates = {}, {}
            label = record_label(source)
            for name in written_names(text, identities=identities, templates=templates):
                writer_contracts.setdefault((track, name), set()).add(label)
            checksum = hashlib.sha256(raw).hexdigest()
            for name, fields in identities.items():
                producer_identities.setdefault((track, name), []).append((label, checksum, fields, templates.get(name, [])))
        except (UnicodeError, ValueError, RecursionError):
            continue
    for relative, rows in named_bindings.items():
        if not rows or (bound[relative] and relative not in verified):
            continue
        path = _relative_path(root, relative)
        writers = writer_contracts.get((path.relative_to(root).parts[1:5], path.name), set())
        if not writers or not path.is_file() or path.is_symlink():
            continue
        size = path.stat().st_size
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        for expected, count, record in rows:
            if checksum == expected and (count is None or count == size):
                roles[relative].extend(record + ":fixed-output:" + producer for producer in sorted(writers))
    for relative in candidates:
        path = _relative_path(root, relative)
        track = Path(relative).parts[1:5]
        contracts = producer_identities.get((track, path.name), [])
        # This is a producer-compatible output role, not an execution receipt
        # or an artifact-byte binding. The actual writer must serialize its own
        # SHA256 into this field; arbitrary co-located hashes prove nothing.
        if (not contracts
                or (bound[relative] and relative not in verified)
                or path.is_symlink() or not path.is_file()):
            continue
        try:
            payload = _strict_json(path.read_text(encoding="utf-8"))
            for producer, checksum, fields, templates in contracts:
                for field in fields:
                    value = payload
                    for key in field:
                        value = value[key] if isinstance(value, dict) else None
                    if value == checksum and any(payload_compatible(payload, template, checksum) for template in templates):
                        # Different preserved producer generations can emit the
                        # same basename. Partition by the actual serialized
                        # producer identity before requiring a unique file.
                        matching = []
                        for other in populations.get((track, path.name), set()):
                            try:
                                other_path = _relative_path(root, other)
                                if other_path.is_symlink():
                                    continue
                                other_value = _strict_json(other_path.read_text(encoding="utf-8"))
                                for key in field:
                                    other_value = other_value[key] if isinstance(other_value, dict) else None
                                if other_value == checksum:
                                    matching.append(other)
                            except (OSError, UnicodeError, ValueError, KeyError, TypeError):
                                continue
                        if matching != [relative]:
                            continue
                        roles[relative].append("producer-compatible-output:" + producer + ":" + "/".join(field))
        except (OSError, UnicodeError, ValueError, TypeError, KeyError):
            continue
    for relative, receipts in roles.items():
        path = _relative_path(root, relative)
        if (receipts and path.is_file() and not path.is_symlink()
                and (not bound[relative] or relative in verified)):
            observed[relative] = sorted(set(receipts))
    return verified, observed, issues
