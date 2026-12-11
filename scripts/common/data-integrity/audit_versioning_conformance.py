#!/usr/bin/env python3
"""audit_versioning_conformance.py — versioning_standard 게이트 강제 (filename 외 클래스).

Spec: docs/common/standards/versioning_standard.md
Cycle: 2026-06-04 — 통일 버전 기준의 비-filename 클래스를 prose → 게이트(enforcement) 로 격상.
배경: versioning_standard 의 filename 규칙만 audit_filename_versioning.py 로 게이트화돼 있고,
  __version__ bare / ontology owl:version 정합 / config·lessons version 필드는 문서로만 존재해
  신규 위반이 자동 차단되지 않았음. 본 audit 가 그 3 클래스를 run_all 게이트로 강제한다.

검사 (구조 속성만 — 임의 임계값 없음):
  V-01  scripts/*.py 의 `__version__` 라인은 inline 주석 없는 bare (옆 설명 prose 금지)
  V-02  active ontology TTL: owl:versionInfo == versionIRI 숫자 + owl:priorVersion 존재
  V-03  표준이 명시한 config/lessons 의 version 필드 존재 (domain_synonyms version /
        lessons·feature_catalog schema_version)

사용:
  python3 scripts/common/data-integrity/audit_versioning_conformance.py [--strict]

LLM 호출: 0건
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import ast
import io
import json
import re
import sys
import tokenize
from pathlib import Path

import yaml
from rdflib import Graph, Literal, RDF, OWL, URIRef

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

#: V-03 이 WG 동의어 사전 자리를 찾는 TSG. **사유**: WG 별 domain_synonyms 가 아직 RAN 에만 놓여 있다.
#: 다른 TSG 의 사전이 놓이면 여기에 이름을 더한다 — 경로를 다시 적지 않는다.
COVERED_TSGS = ("RAN",)

def check_version_bare() -> tuple[str, list[str]]:
    """V-01 — scripts/*.py 의 __version__ 라인은 bare (inline 주석 금지)."""
    violations = []
    for p in (PROJECT_ROOT / "scripts").rglob("*.py"):
        if "__pycache__" in str(p):
            continue
        try:
            text = p.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError) as exc:
            violations.append(f"{p.relative_to(PROJECT_ROOT)} — Python 읽기 실패: {exc}")
            continue
        if "__version__" not in text:
            continue
        try:
            tree = ast.parse(text)
            comments = {token.start[0]: token.start[1]
                        for token in tokenize.generate_tokens(io.StringIO(text).readline)
                        if token.type == tokenize.COMMENT}
        except (SyntaxError, tokenize.TokenError) as exc:
            violations.append(f"{p.relative_to(PROJECT_ROOT)} — Python 파싱 실패: {exc}")
            continue
        lines = text.splitlines()
        for node in tree.body:
            if not isinstance(node, (ast.Assign, ast.AnnAssign)):
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if (any(isinstance(target, ast.Name) and target.id == "__version__" for target in targets)
                    and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
                    and node.end_lineno in comments
                    and len(lines[node.end_lineno - 1][:comments[node.end_lineno]].encode("utf-8"))
                    >= node.end_col_offset):
                violations.append(f"{p.relative_to(PROJECT_ROOT)}:{node.end_lineno} — inline 주석 (bare 필요): {lines[node.end_lineno - 1].strip()}")
    return ("V-01 __version__ bare", violations)


def check_owl_version() -> tuple[str, list[str]]:
    """V-02 — active ontology TTL: versionInfo == versionIRI 숫자 + priorVersion 존재.

    추가: versioning_standard.md "ontology ↔ shapes 동일 버전 정렬" 강제 —
    shapes 버전 숫자는 판단 여지 없이 core 버전을 그대로 미러해야 한다.
    """
    violations = []
    seen: dict[str, str] = {}
    # schema 디렉토리의 모든 온톨로지·shapes TTL — 목록을 손으로 두면 새 TBox 가 게이트 밖에 남는다.
    for p in sorted((PROJECT_ROOT / "ontology/schema").glob("*.ttl")):
        rel = str(p.relative_to(PROJECT_ROOT))
        try:
            t = p.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            violations.append(f"{rel} — TTL 읽기 실패: {exc}")
            continue
        graph = Graph()
        try:
            graph.parse(data=t, format="turtle")
        except Exception as exc:
            violations.append(f"{rel} — TTL 파싱 실패: {exc}")
            continue
        subjects = set(graph.subjects(RDF.type, OWL.Ontology))
        if len(subjects) != 1:
            violations.append(f"{rel} — owl:Ontology 선언이 정확히 하나여야 함")
            continue
        subject = next(iter(subjects))
        info = list(graph.objects(subject, OWL.versionInfo))
        iris = list(graph.objects(subject, OWL.versionIRI))
        prior = list(graph.objects(subject, OWL.priorVersion))
        if len(info) != 1 or not isinstance(info[0], Literal):
            violations.append(f"{rel} — owl:versionInfo 단일 리터럴 필요")
            continue
        version = str(info[0])
        seen[rel] = version
        match = (re.search(r'/([0-9][^>/]*)$', str(iris[0]))
                 if len(iris) == 1 and isinstance(iris[0], URIRef) else None)
        if not match or version != match.group(1):
            violations.append(f"{rel} — versionInfo({version}) != versionIRI 숫자({[str(v) for v in iris]})")
        if not any(isinstance(value, URIRef) for value in prior):
            violations.append(f"{rel} — owl:priorVersion 없음")
    for rel, shapes in seen.items():
        if not rel.endswith("-shapes.ttl"):
            continue
        core_rel = rel[: -len("-shapes.ttl")] + ".ttl"
        core = seen.get(core_rel)
        if core is None:
            violations.append(f"{rel} — 짝 온톨로지 {core_rel} 의 versionInfo 없음")
        elif core != shapes:
            violations.append(
                f"{core_rel}({core}) != {rel}({shapes}) — versioning_standard.md "
                f"'ontology ↔ shapes 동일 버전 정렬' 위반"
            )
    return ("V-02 ontology owl:version 정합", violations)


def _has_schema_version(path: Path) -> bool:
    """주석·예시 문자열이 아닌 YAML 최상위 필드를 대조한다."""
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    return isinstance(value, dict) and "schema_version" in value


def check_config_version() -> tuple[str, list[str], list[str]]:
    """V-03 — 표준 명시 config/lessons 의 version 필드 존재."""
    violations = []
    # domain_synonyms: version (root 또는 metadata). WG 자리는 레지스트리에서 짓는다.
    # 없는 자리는 위반으로 세지 않되 세어서 보인다 — 세지 않으면 TSG 를 더했을 때
    # 사전이 하나도 없어도 "0 violation" 으로 읽힌다.
    seats = [axis.tree_path("ontology_config", wg=wg, root=PROJECT_ROOT) / "domain_synonyms.json"
             for wg in axis.wgs_in(COVERED_TSGS)]
    absent = [p for p in seats if not p.exists()]
    ds = seats + [PROJECT_ROOT / "ontology/config/domain_synonyms_base.json"]
    for p in ds:
        if not p.exists():
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            violations.append(f"{p.relative_to(PROJECT_ROOT)} — JSON 파싱 실패")
            continue
        if not isinstance(d, dict):
            violations.append(f"{p.relative_to(PROJECT_ROOT)} — JSON 최상위 객체 필요")
            continue
        metadata = d.get("metadata")
        if not (d.get("version") or (isinstance(metadata, dict) and metadata.get("version"))):
            violations.append(f"{p.relative_to(PROJECT_ROOT)} — version 필드 없음")
    # lessons/*.yaml 과 feature_catalog.yaml: schema_version
    schemas = list((PROJECT_ROOT / "docs/capability/answer/flywheel/lessons").glob("*.yaml"))
    fc = PROJECT_ROOT / "ontology/config/feature_catalog.yaml"
    if fc.exists():
        schemas.append(fc)
    for p in schemas:
        try:
            if not _has_schema_version(p):
                violations.append(f"{p.relative_to(PROJECT_ROOT)} — schema_version 없음")
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            violations.append(f"{p.relative_to(PROJECT_ROOT)} — YAML 파싱 실패: {exc}")
    census = [f"domain_synonyms 자리 {len(seats) - len(absent)}/{len(seats)}"
              f" (판정 TSG: {', '.join(COVERED_TSGS)}) · 자리 부재로 빠짐 {len(absent)}"]
    census += [f"부재: {p.relative_to(PROJECT_ROOT)}" for p in absent]
    return ("V-03 config/lessons version 필드", violations, census)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="violation 시 exit 1")
    args = ap.parse_args()

    checks = [check_version_bare(), check_owl_version(), check_config_version()]
    print("=" * 70)
    print("versioning_standard 준수 게이트 (filename 외 클래스)")
    print("=" * 70)
    total = 0
    for name, viol, *notes in checks:
        mark = "✅" if not viol else "🔴"
        print(f"{mark} {name}: {len(viol)} violation")
        for note in (notes[0] if notes else ()):
            print(f"   · {note}")
        for v in viol[:10]:
            print(f"   ↳ {v}")
        total += len(viol)
    print(f"\n총 violation: {total}건")
    if args.strict and total:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
