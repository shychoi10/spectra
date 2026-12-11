"""Locate existing document assets from one retrieved payload, without extraction.

TDoc indexes describe the whole document; they do not identify which assets
belong to a retrieved chunk. Other document types require explicit local source
provenance. Results contain file hashes and JSON locators, never document bodies.
Network, database, archive extraction and model calls: none.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import unicodedata

from .axis import WG_REGISTRY, tree_path
from .tdoc_number import parent_tdoc_number, tdoc_number_of

MAX_INDEX_BYTES = 2 * 1024 * 1024
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_ENTRIES = 4096
_COLLECTION_KINDS = {"tdoc_chunks": "tdoc", "ts_sections": "TS", "ts_sections_p12": "TS",
                     "tr_sections": "TR", "cr_chunks": "CR", "email_chunks": "email"}
_FIGURE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff",
                    ".svg", ".emf", ".wmf", ".xml"}
_SOURCE_SUFFIXES = {".doc", ".docx", ".pdf", ".zip", ".json", ".jsonl", ".eml",
                    ".html", ".htm", ".txt", ".xml", ".xls", ".xlsx", ".ppt", ".pptx"}
_OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_MATHML_NS = "http://www.w3.org/1998/Math/MathML"


class _Unresolved(ValueError):
    """A bounded, local lookup could not verify this reference."""


def _is_tdoc_number(wg: str, value) -> bool:
    if (not isinstance(value, str) or not value or len(value) > 255 or value.startswith(".")
            or "/" in value or "\\" in value
            or any(unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in value)
            or tdoc_number_of(value) != value):
        return False
    # Native parsing preserves attachment/title suffixes in document identity.
    # Only metadata lookup uses their parent number; assets keep the exact name.
    parent = parent_tdoc_number(value) or value
    return re.fullmatch(re.escape(WG_REGISTRY[wg]["tdoc_prefix"]) + r"[0-9]+", parent) is not None


def _path(root: Path, base: Path, value: str, *, within: Path | None = None) -> Path:
    if (not isinstance(value, str) or not value or len(value) > 4096
            or "\\" in value or "://" in value
            or any(unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in value)):
        raise _Unresolved("invalid_local_path")
    named = Path(value)
    if ".." in named.parts:
        raise _Unresolved("unsafe_local_path")
    candidate = named if named.is_absolute() else base / named
    if not candidate.is_relative_to(root):
        raise _Unresolved("path_outside_root")
    if any(part.startswith(".") for part in candidate.relative_to(root).parts):
        raise _Unresolved("unsafe_local_path")
    if within is not None and not candidate.is_relative_to(within):
        raise _Unresolved("path_outside_asset_directory")
    return candidate


def _read(root: Path, path: Path, limit: int, *, capture=False) -> tuple[dict, bytes | None]:
    """Open each component below root without following symlinks; hash bounded bytes."""
    descriptor = None
    try:
        relative = path.relative_to(root)
        descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        for part in relative.parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        child = os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
        with os.fdopen(child, "rb") as stream:
            observed = os.fstat(stream.fileno())
            if not stat.S_ISREG(observed.st_mode):
                raise _Unresolved("not_a_regular_file")
            if observed.st_size > limit:
                raise _Unresolved("file_too_large")
            digest, size, parts = hashlib.sha256(), 0, []
            while block := stream.read(min(65536, limit + 1 - size)):
                size += len(block)
                if size > limit:
                    raise _Unresolved("file_too_large")
                digest.update(block)
                if capture:
                    parts.append(block)
            after = os.fstat(stream.fileno())
            if (observed.st_size, observed.st_mtime_ns, observed.st_ctime_ns) != (
                    after.st_size, after.st_mtime_ns, after.st_ctime_ns) or size != after.st_size:
                raise _Unresolved("file_changed_during_read")
            return {"path": relative.as_posix(), "sha256": digest.hexdigest(), "bytes": size}, (
                b"".join(parts) if capture else None)
    except FileNotFoundError:
        raise _Unresolved("file_missing") from None
    except OSError:
        raise _Unresolved("file_unreadable_or_symlink") from None
    finally:
        if descriptor is not None:
            os.close(descriptor)


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise _Unresolved("invalid_index_json")
        value[key] = item
    return value


def _invalid_constant(value):
    raise _Unresolved("invalid_index_json")


def _index(root: Path, path: Path, kind: str, tdoc: str) -> tuple[dict, list]:
    metadata, raw = _read(root, path, MAX_INDEX_BYTES, capture=True)
    try:
        document = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    except (ValueError, UnicodeError, RecursionError):
        raise _Unresolved("invalid_index_json") from None
    if not isinstance(document, dict) or document.get("tdocNumber") != tdoc:
        raise _Unresolved("index_document_mismatch")
    rows = document.get(kind)
    if not isinstance(rows, list) or len(rows) > MAX_ENTRIES:
        raise _Unresolved("invalid_index_entries")
    id_field, prefix = {"figures": ("figureId", "FIG"), "tables": ("tableId", "TBL"),
                        "equations": ("equationId", "EQ")}[kind]
    seen = set()
    for row in rows:
        identity = row.get(id_field) if isinstance(row, dict) else None
        if (not isinstance(identity, str) or not re.fullmatch(re.escape(prefix + "-" + tdoc) + r"-[0-9]+", identity)
                or identity in seen):
            raise _Unresolved("invalid_index_entry_identity")
        seen.add(identity)
        if kind != "equations":
            more = row.get("moreFilePaths", [])
            if (not isinstance(row.get("filePath"), str) or not isinstance(more, list)
                    or len(more) > 128 or not all(isinstance(item, str) for item in more)):
                raise _Unresolved("invalid_index_file_paths")
        elif (row.get("source", "omml") not in ("omml", "ole")
              or any(key in row and not isinstance(row[key], str) for key in ("latex", "mathml", "text"))):
            raise _Unresolved("invalid_equation_metadata")
    return metadata, rows


def _equation(row: dict, index_path: str, position: int) -> dict:
    xml = row.get("mathml", "")
    storage = ("omml_wrapped" if _OMML_NS in xml and _MATHML_NS in xml
               else "omml" if _OMML_NS in xml else "mathml_declared" if _MATHML_NS in xml
               else "unclassified_xml" if xml else "absent")
    return {"equationId": row["equationId"], "index": index_path,
            "jsonPointer": f"/equations/{position}", "source": row.get("source", "omml"),
            "hasLatex": bool(row.get("latex")), "hasLinearText": bool(row.get("text")),
            "mathmlStorage": storage}


def _source_references(payload: dict) -> list[tuple[str, str, str | None]]:
    references = []
    for label, record in (("payload", payload), ("provenance", payload.get("provenance")),
                          ("sourceProvenance", payload.get("sourceProvenance"))):
        if not isinstance(record, dict):
            continue
        files = record.get("sourceFiles", [])
        if not isinstance(files, list) or len(files) > 256:
            raise _Unresolved("invalid_source_provenance")
        for index, item in enumerate(files):
            if isinstance(item, str):
                references.append((f"{label}.sourceFiles/{index}", item, None))
            elif isinstance(item, dict):
                references.append((f"{label}.sourceFiles/{index}", item.get("path", item.get("sourcePath", item.get("localPath"))),
                                   item.get("sha256", item.get("sourceSha256", item.get("localSha256")))))
            else:
                raise _Unresolved("invalid_source_provenance")
        for key in ("sourceFile", "sourcePath", "source_path", "localPath"):
            if record.get(key):
                value = record[key]
                # Bounded TR payloads carry both the main basename and exact sourceFiles.
                if key == "sourceFile" and isinstance(value, str) and "/" not in value and any(
                        isinstance(item[1], str) and Path(item[1]).name == value for item in references):
                    continue
                references.append((f"{label}.{key}", value, record.get("sourceSha256", record.get("localSha256"))))
        if label != "payload" and record.get("path"):
            references.append((f"{label}.path", record["path"], record.get("sha256")))
    return references


def resolve_document_assets(root: Path, logical_collection: str, payload: dict) -> dict:
    """Return local file metadata and document-level locators for one full payload.

    Unsupported/missing/unsafe references are explicit unresolved reason codes.
    A matching hash verifies current local bytes, not the document's claims or
    a chunk-to-figure relationship. Lookups never scan a corpus or extract files.
    """
    result = {"state": "unresolved", "scope": "document", "source": {}, "indexes": [],
              "files": [], "equations": [], "unresolved": []}

    def unresolved(kind, reason, **locator):
        result["unresolved"].append({"kind": kind, "reason": reason, **locator})

    try:
        root = Path(root).resolve(strict=True)
        if not root.is_dir() or not isinstance(payload, dict):
            raise _Unresolved("invalid_lookup_input")
        selected = [(wg, kind) for wg, record in WG_REGISTRY.items()
                    for suffix, kind in _COLLECTION_KINDS.items()
                    if logical_collection == record["qdrant_prefix"] + "_" + suffix]
        if len(selected) != 1:
            raise _Unresolved("unsupported_logical_collection")
        wg, kind = selected[0]
        if payload.get("wg", wg) != wg:
            raise _Unresolved("payload_wg_mismatch")
        result["source"] = {"wg": wg, "kind": kind}
        remaining, seen_files = MAX_TOTAL_BYTES, {}

        def add_file(path, file_kind, locator, expected=None):
            nonlocal remaining
            if expected is not None and (not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected)):
                raise _Unresolved("invalid_source_sha256")
            metadata = seen_files.get(path)
            if metadata is None:
                metadata, _ = _read(root, path, min(MAX_FILE_BYTES, remaining))
                remaining -= metadata["bytes"]
                seen_files[path] = metadata
            if expected is not None and metadata["sha256"] != expected:
                raise _Unresolved("source_sha256_mismatch")
            result["files"].append({"kind": file_kind, **metadata, **locator})

        if kind == "tdoc":
            meeting, tdoc = payload.get("meetingId"), payload.get("tdocNumber")
            if (not isinstance(meeting, str) or not re.fullmatch(re.escape(wg) + r"#[0-9][A-Za-z0-9_.-]{0,63}", meeting)
                    or not _is_tdoc_number(wg, tdoc)):
                raise _Unresolved("tdoc_identity_missing_or_invalid")
            result["source"].update(meetingId=meeting, tdocNumber=tdoc)
            directory = tree_path("vectordb_parsed", wg=wg, doc_type="tdocs", root=root) / meeting / tdoc
            for asset_kind, relative in (("figures", "figures/index.json"), ("tables", "tables/index.json"),
                                         ("equations", "equations.json")):
                index_path = directory / relative
                try:
                    metadata, rows = _index(root, index_path, asset_kind, tdoc)
                except _Unresolved as error:
                    unresolved(asset_kind, str(error))
                    continue
                result["indexes"].append({"kind": asset_kind, **metadata})
                for position, row in enumerate(rows):
                    if asset_kind == "equations":
                        result["equations"].append(_equation(row, metadata["path"], position))
                        continue
                    references = [("filePath", row["filePath"]), *(
                        (f"moreFilePaths/{index}", item) for index, item in enumerate(row.get("moreFilePaths", [])))]
                    for field, value in references:
                        locator = {"index": metadata["path"], "jsonPointer": f"/{asset_kind}/{position}/{field}"}
                        try:
                            path = _path(root, index_path.parent, value, within=index_path.parent)
                            allowed = _FIGURE_SUFFIXES if asset_kind == "figures" else {".html", ".htm"}
                            if path.suffix.lower() not in allowed:
                                raise _Unresolved("unsupported_asset_file_type")
                            add_file(path, asset_kind, locator)
                        except _Unresolved as error:
                            unresolved(asset_kind, str(error), **locator)
        else:
            doc_type = "change-requests" if kind == "CR" else kind
            source_roots = ([tree_path("corpus", wg=wg, track="email", slot=slot, root=root)
                             for slot in ("source", "derived")] if kind == "email" else [
                *(tree_path("corpus", wg=wg, doc_type=doc_type, slot=slot, root=root) for slot in ("source", "derived")),
                tree_path("ontology_input", wg=wg, doc_type=kind, root=root)])
            references = _source_references(payload)
            if not references:
                unresolved("source", "source_provenance_missing")
            for field, value, expected in references:
                try:
                    base = root
                    if kind == "TR" and isinstance(value, str) and "/" not in value:
                        spec = payload.get("trNumber")
                        if not isinstance(spec, str) or not re.fullmatch(r"[0-9]{2}\.[0-9]{3}", spec):
                            raise _Unresolved("source_filename_requires_document_identity")
                        base = tree_path("ontology_input", wg=wg, doc_type="TR", root=root) / spec
                    path = _path(root, base, value)
                    if not any(path.is_relative_to(base) for base in source_roots):
                        raise _Unresolved("path_outside_document_storage")
                    if path.suffix.lower() not in _SOURCE_SUFFIXES:
                        raise _Unresolved("unsupported_source_file_type")
                    add_file(path, "source", {"payloadField": field}, expected)
                except _Unresolved as error:
                    unresolved("source", str(error), payloadField=field)
    except (_Unresolved, OSError, RuntimeError) as error:
        unresolved("document", str(error) if isinstance(error, _Unresolved) else "local_lookup_unavailable")
    found = bool(result["indexes"] or result["files"] or result["equations"])
    result["state"] = "partial" if found and result["unresolved"] else "resolved" if found else "unresolved"
    return result
