#!/usr/bin/env python3
"""Regenerate the RDF bindings of existing formal JSON-LD instance payloads.

Spec: docs/common/process/internal_ontology_guide.md
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: current JSON-LD → schema-derived context/reference normalization → receipts
Usage: python3 scripts/common/ontology/canonicalize_formal_instances.py [--write]
LLM 호출 / DB 연결: 없음. Literal source content and the node population are preserved.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common'))
from ontology.jsonld_context import canonical_document  # noqa: E402
from ontology.jsonld_context import canonical_context  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
from common import axis, review_artifacts  # noqa: E402

BASE = axis.tree_path('ontology_instances', tsg='RAN', root=ROOT)
RECEIPT = review_artifacts.review_root(ROOT) / 'jsonld_canonicalization.json'


def transform(document: dict, wg: str, phase: str, *, contexts_only: bool = False) -> dict:
    if contexts_only:
        # Updating the expansion contract must preserve all source literals,
        # identifiers and raw field names, including their original spelling.
        return {**document, '@context': canonical_context(document.get('@context', {}))}
    result = canonical_document(document, wg=wg)
    # RAN3 moderator summaries are Tdoc artifacts. Resolution relation domains
    # otherwise infer that these artifacts are decision-making activities.
    if wg == 'RAN3' and phase == 'phase-2':
        for node in result['@graph']:
            types = node.get('@type', [])
            types = [types] if isinstance(types, str) else types
            if 'Summary' in types or 'tdoc:Summary' in types:
                for old, new in [('madeAt', 'presentedAt'), ('resolutionBelongsTo', 'belongsTo')]:
                    if old in node:
                        if new in node and node[new] != node[old]:
                            raise ValueError(f'Conflicting summary relation: {node["@id"]} {new}')
                        node[new] = node.pop(old)
    return result


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def replace_checked(path: Path, expected: str, updated: bytes):
    # The caller must freeze other writers. This check detects stale reviewed
    # inputs; a filesystem hash check and rename are separate operations.
    if sha256(path.read_bytes()) != expected:
        raise ValueError(f'Concurrent instance change: {path}')
    write_text_atomic(path, updated.decode('utf-8'))
    if sha256(path.read_bytes()) != sha256(updated):
        raise ValueError(f'Instance readback differs: {path}')


def verify_generation(records, paths, *, write, whole_directory):
    if whole_directory and sorted(BASE.rglob('*.jsonld')) != paths:
        raise ValueError('Formal JSON-LD population changed during canonicalization')
    for row in records:
        expected = row['afterSha256'] if write else row['beforeSha256']
        if sha256((ROOT / row['file']).read_bytes()) != expected:
            raise ValueError('Final instance generation changed: ' + row['file'])


def rollback_applied(applied):
    conflicts = []
    for row in reversed(applied):
        path = ROOT / row['path']
        current = sha256(path.read_bytes())
        if current == row['beforeSha256']:
            continue
        if current != row['afterSha256']:
            conflicts.append(row['path'])
            continue
        replace_checked(path, current, gzip.decompress((ROOT / row['preimage']).read_bytes()))
    return conflicts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    parser.add_argument('--contexts-only', action='store_true',
                        help='Refresh RDF term bindings and preserve the complete raw @graph')
    parser.add_argument('--file', action='append', type=Path,
                        help='Select a JSON-LD file below the formal instance directory (repeatable)')
    args = parser.parse_args()
    paths = sorted(BASE.rglob('*.jsonld')) if not args.file else sorted(set(p.resolve() for p in args.file))
    for path in paths:
        if not path.is_relative_to(BASE.resolve()) or path.suffix != '.jsonld':
            raise ValueError(f'File is outside the formal JSON-LD directory: {path}')
    dependencies = [Path(__file__), Path(review_artifacts.__file__), ROOT / 'scripts/common/ontology/jsonld_context.py',
                    ROOT / 'ontology/schema/tdoc-ontology.ttl']
    if not args.contexts_only:
        dependencies.extend(sorted(axis.tree_path('ontology_intermediate', tsg='RAN', root=ROOT).glob(
            '*/phase-1/company_aliases_significant.json')))
    dependency_hashes = {str(p.relative_to(ROOT)): sha256(p.read_bytes()) for p in dependencies}
    def check_dependencies():
        if any(sha256((ROOT / p).read_bytes()) != digest for p, digest in dependency_hashes.items()):
            raise ValueError('Canonicalization schema or implementation changed during the run')
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup_root = RECEIPT.parent / 'jsonld-context-preimages' / run_id
    receipts = []
    applied = []
    report = {'mode': 'write' if args.write else 'dry-run',
              'scope': 'contexts-only' if args.contexts_only else 'canonical-document',
              'dependencySha256': dependency_hashes, 'runId': run_id,
              'status': 'running', 'records': receipts}
    try:
        for path in paths:
            check_dependencies()
            original = path.read_bytes()
            document = json.loads(original)
            phase, wg = path.relative_to(BASE).parts[:2]
            transformed = transform(document, wg, phase, contexts_only=args.contexts_only)
            changes = Counter()
            examples = []
            if len(document['@graph']) != len(transformed['@graph']):
                raise ValueError(f'Node population changed: {path}')
            for before, after in zip(document['@graph'], transformed['@graph']):
                for key in set(before) | set(after):
                    if before.get(key) != after.get(key):
                        changes[key] += 1
                        if len(examples) < 30:
                            examples.append({'subject': before['@id'], 'field': key,
                                             'before': before.get(key), 'after': after.get(key)})
            updated = (json.dumps(transformed, ensure_ascii=False, indent=2) + '\n').encode()
            changed = original != updated
            preimage = None
            if args.write and changed:
                check_dependencies()
                preimage = backup_root / (str(path.relative_to(BASE)) + '.gz')
                preimage.parent.mkdir(parents=True, exist_ok=True)
                with preimage.open('wb') as output:
                    with gzip.GzipFile(filename='', mode='wb', fileobj=output, mtime=0) as compressed:
                        compressed.write(original)
                if sha256(gzip.decompress(preimage.read_bytes())) != sha256(original):
                    raise ValueError(f'Canonicalization preimage differs: {path}')
                # Persist the rollback inventory before replacing any bytes.
                applied.append({'path': str(path.relative_to(ROOT)),
                                'beforeSha256': sha256(original), 'afterSha256': sha256(updated),
                                'preimage': str(preimage.relative_to(ROOT))})
                write_text_atomic(backup_root / 'journal.json', json.dumps(applied, indent=2) + '\n')
                replace_checked(path, sha256(original), updated)
            aliases = axis.tree_path('ontology_intermediate', wg=wg, root=ROOT) / 'phase-1/company_aliases_significant.json'
            receipts.append({'file': str(path.relative_to(ROOT)), 'nodes': len(document['@graph']),
                             'changed': changed, 'graphFieldChanges': dict(changes), 'examples': examples,
                             'beforeSha256': sha256(original),
                             'afterSha256': sha256(updated),
                             'preimage': str(preimage.relative_to(ROOT)) if preimage else None,
                             'rawGraphPreserved': document['@graph'] == transformed['@graph'],
                             'companyAliasSource': str(aliases.relative_to(ROOT)) if aliases.exists() else None,
                             'companyAliasSha256': hashlib.sha256(aliases.read_bytes()).hexdigest() if aliases.exists() else None})
        check_dependencies()
        verify_generation(receipts, paths, write=args.write, whole_directory=not args.file)
        report.update(status='complete', files=len(receipts),
                      nodes=sum(r['nodes'] for r in receipts), changed=sum(r['changed'] for r in receipts))
    except Exception as error:
        conflicts = rollback_applied(applied)
        report.update(status='rollback-conflict' if conflicts else 'rolled-back',
                      error=str(error), rollbackConflicts=conflicts)
        if args.write:
            RECEIPT.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(RECEIPT, json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        raise
    if args.write:
        RECEIPT.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(RECEIPT, json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k:v for k,v in report.items() if k!='records'}, ensure_ascii=False))


if __name__ == '__main__':
    main()
