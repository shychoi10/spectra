#!/usr/bin/env python3
"""manage_embeddings.py — probe local encoders and build verified shadow collections.

Spec: docs/common/process/internal_embedding_guide.md
Ontology: point identity, source payload and chunk references are preserved.
Cycle: explicit local profile → bounded plan → new collection → readback verification.
Background: evaluate a new vector space alongside the existing local encoder.
Usage: python3 scripts/common/bootstrap/manage_embeddings.py --help
LLM calls: none. Models load from the local cache. Only the selected Qdrant is used.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import asdict
import hashlib
import json
import math
import os
import sqlite3
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def model_manifest(encoder) -> dict:
    """Measure cached snapshot bytes, so a recorded probe identifies actual files."""
    from common.embedding_registry import local_snapshot_path
    snapshot = Path(local_snapshot_path(encoder))
    files = []
    for path in sorted(snapshot.rglob("*")):
        if not path.is_file():
            continue
        before = path.stat()
        content = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                content.update(block)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            raise ValueError("model file changed while hashing")
        files.append({"path": path.relative_to(snapshot).as_posix(),
                      "bytes": after.st_size, "sha256": content.hexdigest()})
    if not files:
        raise ValueError("cached model snapshot has no files")
    return {"repo": encoder.model, "revision": encoder.revision, "files": files,
            "files_sha256": digest(files), "total_bytes": sum(row["bytes"] for row in files)}


def population(client, collection: str, maximum: int) -> list[dict]:
    """Read a complete, explicitly bounded collection; reject a partial population."""
    count = client.count(collection, exact=True).count
    if count <= 0 or count > maximum:
        raise ValueError(f"source count {count} must be within explicit bound 1..{maximum}")
    points, offset = [], None
    while True:
        batch, offset = client.scroll(collection, offset=offset, limit=min(maximum, 256),
                                      with_payload=True, with_vectors=True)
        if not batch and offset is not None:
            raise ValueError("empty scroll page has a continuation offset")
        for point in batch:
            points.append({"id": point.id, "payload": point.payload or {}, "vector": point.vector})
        if len(points) > maximum:
            raise ValueError("source grew beyond explicit bound")
        if offset is None:
            break
    points.sort(key=lambda point: str(point["id"]))
    if len(points) != count or client.count(collection, exact=True).count != count:
        raise ValueError("source population changed during read")
    return points


def input_texts(points: list[dict], *, text_field: str | None = None,
                inputs: Path | None = None) -> list[str]:
    """Require an explicit input recipe, preserving the original point identifiers."""
    if bool(text_field) == bool(inputs):
        raise ValueError("choose exactly one of --text-field or --inputs")
    if text_field:
        texts = [point["payload"].get(text_field) for point in points]
    else:
        by_id = {}
        for line in inputs.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if not isinstance(row, dict) or set(row) != {"id", "text"}:
                raise ValueError("each input row requires exactly id and text")
            key = str(row["id"])
            if key in by_id:
                raise ValueError("duplicate input point id")
            by_id[key] = row["text"]
        if set(by_id) != {str(point["id"]) for point in points}:
            raise ValueError("input ids must exactly match the bounded source population")
        texts = [by_id[str(point["id"])] for point in points]
    if any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("every point requires nonempty embedding input text")
    return texts


def _encoded(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _rows_digest(rows) -> str:
    """Hash a sorted JSON array incrementally without retaining its rows."""
    result = hashlib.sha256(b"[")
    first = True
    for (value,) in rows:
        if not first:
            result.update(b",")
        result.update(value.encode())
        first = False
    result.update(b"]")
    return result.hexdigest()


def _snapshot(client, collection, maximum, db, table, batch_size):
    """Spool complete points to temporary disk; bound each remote read by the batch."""
    if table not in {"source", "current", "actual"}:
        raise ValueError("invalid internal snapshot table")
    count = client.count(collection, exact=True).count
    if count <= 0 or count > maximum:
        raise ValueError(f"source count {count} must be within explicit bound 1..{maximum}")
    db.execute(f"DROP TABLE IF EXISTS {table}")
    db.execute(f"CREATE TABLE {table} (key TEXT PRIMARY KEY, point TEXT NOT NULL, text TEXT)")
    received, offset = 0, None
    while True:
        batch, offset = client.scroll(collection, offset=offset, limit=batch_size,
                                      with_payload=True, with_vectors=True)
        if not batch and offset is not None:
            raise ValueError("empty scroll page has a continuation offset")
        for point in batch:
            received += 1
            if received > maximum:
                raise ValueError("source grew beyond explicit bound")
            record = {"id": point.id, "payload": point.payload or {}, "vector": point.vector}
            try:
                db.execute(f"INSERT INTO {table} (key, point) VALUES (?, ?)",
                           (str(point.id), _encoded(record)))
            except sqlite3.IntegrityError as exc:
                raise ValueError("duplicate point id during snapshot read") from exc
        if offset is None:
            break
    if received != count or client.count(collection, exact=True).count != count:
        raise ValueError("source population changed during read")
    db.commit()
    return count, _rows_digest(db.execute(f"SELECT point FROM {table} ORDER BY key"))


def _bind_inputs(db, *, text_field, inputs):
    if bool(text_field) == bool(inputs):
        raise ValueError("choose exactly one of --text-field or --inputs")
    if inputs:
        db.execute("CREATE TABLE inputs (key TEXT PRIMARY KEY, text TEXT NOT NULL)")
        with inputs.open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if not isinstance(row, dict) or set(row) != {"id", "text"}:
                    raise ValueError("each input row requires exactly id and text")
                if not isinstance(row["text"], str) or not row["text"].strip():
                    raise ValueError("every point requires nonempty embedding input text")
                try:
                    db.execute("INSERT INTO inputs VALUES (?, ?)", (str(row["id"]), row["text"]))
                except sqlite3.IntegrityError as exc:
                    raise ValueError("duplicate input point id") from exc
        missing = db.execute("SELECT key FROM source EXCEPT SELECT key FROM inputs").fetchone()
        extra = db.execute("SELECT key FROM inputs EXCEPT SELECT key FROM source").fetchone()
        if missing or extra:
            raise ValueError("input ids must exactly match the bounded source population")
    for key, raw in db.execute("SELECT key, point FROM source ORDER BY key"):
        text = (json.loads(raw)["payload"].get(text_field) if text_field else
                db.execute("SELECT text FROM inputs WHERE key=?", (key,)).fetchone()[0])
        if not isinstance(text, str) or not text.strip():
            raise ValueError("every point requires nonempty embedding input text")
        db.execute("UPDATE source SET text=? WHERE key=?", (text, key))
    db.commit()
    return _rows_digest((_encoded(text),) for (text,) in
                        db.execute("SELECT text FROM source ORDER BY key"))


def migrate(client, source: str, target: str, *, maximum: int, execute: bool,
            text_field: str | None = None, inputs: Path | None = None,
            batch_size: int = 4, embed=None) -> dict:
    """Validate on temporary disk, encode in batches, then verify a separate collection."""
    from common.embedding_registry import embed_local, require_local, truncate_to_encoder_budget
    from qdrant_client import models
    import numpy as np

    if source == target:
        raise ValueError("source and shadow target must differ")
    if maximum <= 0 or batch_size <= 0:
        raise ValueError("point bound and batch size must be positive")
    if client.collection_exists(target):
        raise ValueError("shadow target already exists; choose a new collection name")
    encoder = require_local(target)
    info = client.get_collection(source)
    vectors_config = info.config.params.vectors
    if not isinstance(vectors_config, models.VectorParams) or vectors_config.distance != models.Distance.COSINE:
        raise ValueError("migration supports a single dense cosine vector per point")
    if info.config.params.sparse_vectors:
        raise ValueError("sparse/hybrid collections require their own migration adapter")
    # A disposable SQLite spool provides ordered hashes and exact ID joins without
    # retaining the complete source, new vectors and readback in Python memory.
    with tempfile.TemporaryDirectory(prefix="spectra-embedding-") as folder, closing(
            sqlite3.connect(str(Path(folder) / "points.sqlite"))) as db:
        count, source_sha = _snapshot(client, source, maximum, db, "source", batch_size)
        inputs_sha = _bind_inputs(db, text_field=text_field, inputs=inputs)
        report = {"state": "planned", "source": source, "target": target,
                  "points": count, "encoder": asdict(encoder), "encoder_sha256": digest(asdict(encoder)),
                  "source_sha256": source_sha, "inputs_sha256": inputs_sha,
                  "input_recipe": {"text_field": text_field, "inputs": str(inputs) if inputs else None},
                  "batch_size": batch_size, "temporary_storage": "disk",
                  "source_mutated": False, "routing_changed": False}
        if not execute:
            return report
        manifest = model_manifest(encoder) if embed is None else None
        db.execute("CREATE TABLE prepared (key TEXT PRIMARY KEY, point TEXT NOT NULL)")
        reader = db.execute("SELECT key, point, text FROM source ORDER BY key")
        while rows := reader.fetchmany(batch_size):
            texts = [row[2] for row in rows]
            if embed is None:
                _, truncated = truncate_to_encoder_budget(encoder, texts)
                if truncated:
                    raise ValueError("new model budget would truncate points; re-chunk canonical inputs first")
            produced = (embed or embed_local)(encoder, texts, batch_size=batch_size)
            if len(produced) != len(rows):
                raise ValueError("encoder output count differs from source")
            for (key, raw, _), vector in zip(rows, produced):
                if (len(vector) != encoder.dim or not all(math.isfinite(value) for value in vector)
                        or not any(vector)):
                    raise ValueError("encoder produced invalid vector")
                point = json.loads(raw)
                point["vector"] = list(vector)
                db.execute("INSERT INTO prepared VALUES (?, ?)", (key, _encoded(point)))
        db.commit()
        if manifest is not None:
            if model_manifest(encoder) != manifest:
                raise ValueError("model snapshot changed during embedding")
            report["model_manifest"] = manifest
        if _snapshot(client, source, maximum, db, "current", batch_size)[1] != source_sha:
            raise ValueError("source changed before target creation")
        # A failed copy keeps its explicitly named shadow for inspection. Source and
        # query routing remain unchanged; retry with another new target name.
        client.create_collection(target, vectors_config=models.VectorParams(
            size=encoder.dim, distance=models.Distance.COSINE))
        for field, schema in (info.payload_schema or {}).items():
            client.create_payload_index(target, field_name=field, field_schema=schema.data_type, wait=True)
        reader = db.execute("SELECT point FROM prepared ORDER BY key")
        while rows := reader.fetchmany(batch_size):
            client.upsert(target, points=[models.PointStruct(**json.loads(raw)) for (raw,) in rows], wait=True)
        _, target_sha = _snapshot(client, target, maximum, db, "actual", batch_size)
        if db.execute("SELECT key FROM prepared EXCEPT SELECT key FROM actual").fetchone() or db.execute(
                "SELECT key FROM actual EXCEPT SELECT key FROM prepared").fetchone():
            raise ValueError("shadow identity/payload readback differs")
        for raw_expected, raw_actual in db.execute(
                "SELECT p.point, a.point FROM prepared p JOIN actual a USING(key) ORDER BY p.key"):
            expected, found = json.loads(raw_expected), json.loads(raw_actual)
            if (expected["id"], expected["payload"]) != (found["id"], found["payload"]):
                raise ValueError("shadow identity/payload readback differs")
            vector = np.asarray(expected["vector"], dtype=np.float32)
            vector /= np.linalg.norm(vector)
            np.testing.assert_allclose(np.asarray(found["vector"]), vector,
                                       atol=np.finfo(np.float32).eps * 8,
                                       rtol=np.finfo(np.float32).eps * 8)
        if _snapshot(client, source, maximum, db, "current", batch_size)[1] != source_sha:
            raise ValueError("source changed during migration; routing remains unchanged")
        report.update(state="verified", target_sha256=target_sha,
                      identity_payload_equal=True, vectors_readback_verified=True)
        return report


def probe(collection: str) -> dict:
    from common.embedding_registry import embed_local, embed_query_local, require_local, load_local_encoder
    encoder = require_local(collection)
    manifest = model_manifest(encoder)
    model = load_local_encoder(encoder, device="cpu")
    result = embed_local(encoder, ["Local encoder readiness check."], batch_size=1)
    query_vector = embed_query_local(collection, "Local encoder readiness check.")
    if model_manifest(encoder) != manifest:
        raise ValueError("model snapshot changed during probe")
    return {"state": "local_encoder_verified", "collection": collection,
            "encoder": asdict(encoder), "vectors": len(result), "dimension": len(result[0]),
            "encoder_sha256": digest(asdict(encoder)), "query_dimension": len(query_vector),
            "device": str(model.device), "network_required": False, "model_manifest": manifest}


def query(client, collection: str, text: str, top: int) -> dict:
    from common.embedding_registry import embed_query_local, require_local
    encoder = require_local(collection)
    config = client.get_collection(collection).config.params.vectors
    if (config is None or isinstance(config, dict) or config.size != encoder.dim
            or str(config.distance).lower() not in ("cosine", "distance.cosine")):
        raise ValueError("query collection geometry differs from local encoder declaration")
    results = client.query_points(collection, query=embed_query_local(collection, text),
                                 limit=top, with_payload=True)
    return {"collection": collection, "encoder": asdict(encoder),
            "encoder_sha256": digest(asdict(encoder)),
            "points": [{"id": point.id, "score": point.score, "payload": point.payload}
                       for point in results.points]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="opt-in additive local embedding profile JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("inspect", help="print local collection encoder declaration")
    inspect.add_argument("--collection", required=True)
    check = sub.add_parser("probe", help="encode one sentence on CPU using cached weights")
    check.add_argument("--collection", required=True)
    move = sub.add_parser("migrate", help="plan or build a new shadow collection; source preserved")
    move.add_argument("--url", required=True, help="explicit Qdrant endpoint")
    move.add_argument("--source", required=True)
    move.add_argument("--target", required=True)
    move.add_argument("--max-points", required=True, type=int)
    recipe = move.add_mutually_exclusive_group(required=True)
    recipe.add_argument("--text-field")
    recipe.add_argument("--inputs", type=Path)
    move.add_argument("--batch-size", type=int, default=4)
    move.add_argument("--execute", action="store_true")
    search = sub.add_parser("query", help="query the collection using its declared local model")
    search.add_argument("--url", required=True)
    search.add_argument("--collection", required=True)
    search.add_argument("--text", required=True)
    search.add_argument("--top", type=int, default=5)
    args = parser.parse_args(argv)
    if args.config:
        os.environ["SPECTRA_EMBEDDING_CONFIG"] = str(args.config.resolve())
    try:
        if args.command == "inspect":
            from common.embedding_registry import require_local
            result = asdict(require_local(args.collection))
        elif args.command == "probe":
            result = probe(args.collection)
        else:
            from qdrant_client import QdrantClient
            client = QdrantClient(url=args.url, timeout=120)
            try:
                if args.command == "query":
                    if args.top <= 0:
                        raise ValueError("--top must be positive")
                    result = query(client, args.collection, args.text, args.top)
                else:
                    result = migrate(client, args.source, args.target, maximum=args.max_points,
                                     execute=args.execute, text_field=args.text_field, inputs=args.inputs,
                                     batch_size=args.batch_size)
            finally:
                client.close()
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    except (OSError, ValueError, AssertionError, sqlite3.Error) as exc:
        parser.exit(1, f"embedding operation refused: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
