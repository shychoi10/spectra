#!/usr/bin/env python3
"""reference_integrity.py — Source-grounded RAN1 reference integrity.

Spec: docs/tsg/build/process/orphan_detection_guide.md.
Ontology: existing AgendaItem composite identities and abstract Spec identities.
Cycle: accepted sources -> native producer -> canonical projection -> live nodes.
범위: RAN/RAN1 source-contract pilot; other working groups are rejected explicitly.
The module reads sources and MATCH results; it never writes files or the graph.
배경: Keep valid source references distinct from incomplete or ungrounded nodes.
사용: evaluate(root, wg, question, execute_dict). LLM 호출: 없음.
"""
from __future__ import annotations

import ast
from collections import Counter, defaultdict
from contextlib import contextmanager, redirect_stdout
from dataclasses import dataclass, field
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
from typing import Callable
from xml.etree import ElementTree as ET
import zipfile


KIND = "source_grounded_reference_integrity"
COVERED_TSGS = ("RAN",)
OBSERVATIONS = frozenset({"all_orphans", "backfill_orphans"})
LIVE_QUERY = """MATCH (n)
WHERE n:AgendaItem OR n:Spec OR n.id STARTS WITH 'tdoc:agenda/'
 OR n.id STARTS WITH 'tdoc:spec/' OR NOT (n)--()
RETURN collect({element_id: elementId(n), labels: labels(n),
 properties: properties(n), orphan: NOT EXISTS { MATCH (n)--() }}) AS nodes"""
_CACHE: dict[str, "ReferenceContract"] = {}
QUESTION_SCOPES = {
    "all_orphans": ("CQ-RAN1-P1-DQ-01", "data_quality_orphan",
                    "MATCH (n) WHERE NOT (n)--() RETURN count(n) AS raw_orphan_count"),
    "backfill_orphans": ("CQ-RAN1-P1-DQ-T4-04", "data_quality_no_orphan_backfill",
                         "MATCH (n) WHERE n._createdBy IS NOT NULL AND n._createdBy CONTAINS 'backfill' AND NOT n._createdBy CONTAINS 'recovery' AND NOT (n)--() RETURN count(n) AS raw_backfill_orphan_count"),
}


def evaluation_spec(observation: str = "all_orphans") -> dict:
    if observation not in OBSERVATIONS:
        raise ValueError("unsupported reference observation")
    return {"kind": KIND, "version": 1, "wg": "RAN1",
            "observation": observation, "max_defects": 0}


@dataclass
class ReferenceContract:
    """Producer-owned properties only; operational provenance remains observable."""
    nodes: dict[str, dict]
    expected_incident_edges: dict[str, list] = field(default_factory=dict)
    source_generation_errors: list[dict] = field(default_factory=list)
    input_sha256: dict[str, str] = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)


def _unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON member: {key}")
        out[key] = value
    return out


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)


def _path(root: Path, relative: str) -> Path:
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("source path escapes project")
    path = root / rel
    if any(p.is_symlink() for p in (path, *path.parents) if p.is_relative_to(root)):
        raise ValueError(f"source symlink is unsupported: {relative}")
    return path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dependency_sources(root: Path, entries: set[Path], search: tuple[Path, ...]) -> set[Path]:
    """Follow local imports afresh; unrelated neighboring tools are not inputs."""
    pending, found = list(entries), set()
    declared_external = set()
    for name in ("pyproject.toml", "scripts/common/bootstrap/requirements.txt"):
        path = root / name
        if path.is_file():
            declared_external.update(value.lower().replace("-", "_") for value in re.findall(
                r'^\s*["\']?([A-Za-z][A-Za-z0-9_.-]*)(?:\[[^\]]*\])?\s*[<=>]',
                path.read_text(encoding="utf-8"), re.MULTILINE))

    def resolve(name, origin, *, required=True):
        parts = name.split(".") if name else []
        for base in (origin.parent, *search):
            candidate = base.joinpath(*parts)
            module, package = candidate.with_suffix(".py"), candidate / "__init__.py"
            if module.is_file():
                return {module, *(p / "__init__.py" for p in module.parents
                                  if p.is_relative_to(root) and (p / "__init__.py").is_file())}
            if candidate.is_dir():
                return {package} if package.is_file() else set()
        if required:
            top = name.split(".")[0]
            local = any((base / top).is_dir() or (base / (top + ".py")).is_file()
                        for base in (origin.parent, *search))
            if not top or local or (top not in declared_external and importlib.util.find_spec(top) is None):
                raise ValueError(f"unresolved source import {name!r} in {origin.relative_to(root)}")
        return set()

    def package_exports(name, origin):
        for base in (origin.parent, *search):
            package = base.joinpath(*name.split(".")) if name else base
            if package.is_dir():
                init = package / "__init__.py"
                if not init.is_file():
                    return set()
                exports = set()
                for statement in ast.parse(init.read_text(encoding="utf-8")).body:
                    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        exports.add(statement.name)
                    elif isinstance(statement, (ast.Import, ast.ImportFrom)):
                        exports.update(alias.asname or alias.name.split(".")[0] for alias in statement.names)
                    elif isinstance(statement, (ast.Assign, ast.AnnAssign)):
                        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                        exports.update(item.id for target in targets for item in ast.walk(target) if isinstance(item, ast.Name))
                return exports
        return None

    def source_literals(tree):
        """Follow source readers, not path strings stored as historical data."""
        owners, scopes, bindings, functions, aliases = {}, [tree], {}, {}, {}

        def visit(node, scope):
            owners[node] = scope
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.setdefault(node.name, []).append(node)
                scopes.append(node)
                scope = node
            for child in ast.iter_child_nodes(node):
                visit(child, scope)

        visit(tree, tree)
        parameters = {scope: [a.arg for a in (*scope.args.posonlyargs, *scope.args.args,
                                              *scope.args.kwonlyargs)]
                      for scope in scopes if scope is not tree}
        for node, scope in owners.items():
            values = []
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                values = [(target, node.value) for target in targets if node.value is not None]
            elif isinstance(node, (ast.For, ast.comprehension)):
                values = [(node.target, node.iter)]
            for target, value in values:
                for item in ast.walk(target):
                    if isinstance(item, ast.Name):
                        bindings.setdefault((scope, item.id), []).append(value)
            if isinstance(node, ast.Import):
                for alias in node.names:
                    aliases[alias.asname or alias.name.split('.')[0]] = (
                        alias.name if alias.asname else alias.name.split('.')[0])
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    aliases[alias.asname or alias.name] = '.'.join(filter(None, (node.module, alias.name)))

        parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}

        def called(node, scope=tree, seen=frozenset()):
            if isinstance(node, ast.Name):
                key = (scope, node.id)
                if key in seen:
                    return ''
                owner = scope if key in bindings else tree
                bound = bindings.get((owner, node.id), ())
                names = {called(value, owner, seen | {key}) for value in bound
                         if isinstance(value, (ast.Name, ast.Attribute))}
                if len(names) == 1:
                    return names.pop()
                return aliases.get(node.id, node.id)
            if isinstance(node, ast.Attribute):
                return called(node.value, scope, seen) + '.' + node.attr
            return ''

        def local_calls(node, scope):
            if isinstance(node.func, ast.Name):
                return [(function, 0) for function in functions.get(called(node.func, scope), ())]
            if isinstance(node.func, ast.Attribute):
                receiver = node.func.value
                if isinstance(receiver, ast.Name):
                    owner = scope if (scope, receiver.id) in bindings else tree
                    constructors = bindings.get((owner, receiver.id), ())
                else:
                    constructors = (receiver,)
                classes = {called(value.func, scope) for value in constructors if isinstance(value, ast.Call)}
                return [(function, 0 if any(called(d, scope) == 'staticmethod' for d in function.decorator_list) else 1)
                        for function in functions.get(node.func.attr, ())
                        if isinstance(parents[function], ast.ClassDef) and parents[function].name in classes]
            return []

        value_cache, active_values = {}, set()

        def values(node, scope, seen=frozenset()):
            key = (scope, id(node))
            if node is None or key in active_values:
                return set()
            if key not in value_cache:
                active_values.add(key)
                value_cache[key] = uncached_values(node, scope)
                active_values.remove(key)
            return value_cache[key]

        def uncached_values(node, scope, seen=frozenset()):
            if isinstance(node, ast.Constant):
                return {node.value} if isinstance(node.value, str) and node.value.endswith('.py') else set()
            if isinstance(node, ast.Name):
                if node.id in parameters.get(scope, ()):
                    return {(scope, node.id)}
                owner = scope if (scope, node.id) in bindings else tree
                bound = bindings.get((owner, node.id), ())
                return set().union(*(values(value, owner, seen) for value in bound))
            if isinstance(node, ast.Dict):
                return set().union(*(values(value, scope, seen) for value in node.values))
            if isinstance(node, ast.Subscript):
                def selected(mapping, owner, visited=frozenset()):
                    if id(mapping) in visited:
                        return set()
                    visited = visited | {id(mapping)}
                    if isinstance(mapping, ast.Name):
                        bound_owner = owner if (owner, mapping.id) in bindings else tree
                        return set().union(*(selected(value, bound_owner, visited)
                            for value in bindings.get((bound_owner, mapping.id), ())))
                    if isinstance(mapping, ast.Call) and called(mapping.func, owner) == 'types.MappingProxyType' and mapping.args:
                        return selected(mapping.args[0], owner, visited)
                    if isinstance(mapping, ast.Dict) and isinstance(node.slice, ast.Constant):
                        return set().union(*(values(value, owner) for key, value in zip(mapping.keys, mapping.values)
                            if key is not None and ast.dump(key) == ast.dump(node.slice)))
                    return values(mapping, owner)
                return selected(node.value, scope)
            if isinstance(node, ast.Call):
                name = called(node.func, scope)
                if name in {'compile', 'builtins.compile', 'exec', 'builtins.exec', 'ast.parse'}:
                    return values(node.args[0], scope, seen) if node.args else set()
                local = local_calls(node, scope)
                if local:
                    result = set()
                    for function, offset in local:
                        returned = set().union(*(values(item.value, function, seen)
                            for item in ast.walk(function) if isinstance(item, ast.Return)
                            and owners[item] is function))
                        for value in returned:
                            if isinstance(value, tuple) and value[0] is function:
                                index = parameters[function].index(value[1]) - offset
                                argument = node.args[index] if 0 <= index < len(node.args) else next(
                                    (kw.value for kw in node.keywords if kw.arg == value[1]), None)
                                result.update(values(argument, scope, seen))
                            else:
                                result.add(value)
                    return result
            return set().union(*(values(child, scope, seen) for child in ast.iter_child_nodes(node)))

        readers = {'importlib.util.spec_from_file_location': (1, 'location'),
                   'importlib.machinery.SourceFileLoader': (1, 'path'),
                   'runpy.run_path': (0, 'path_name'),
                   'compile': (0, 'source'), 'builtins.compile': (0, 'source'),
                   'exec': (0, 'source'), 'builtins.exec': (0, 'source'),
                   'ast.parse': (0, 'source'), 'open': (0, 'file'), 'builtins.open': (0, 'file')}
        wrapper_args, literals = {}, set()
        changed = True
        while changed:
            changed = False
            for node, scope in owners.items():
                if not isinstance(node, ast.Call):
                    continue
                name = called(node.func, scope)
                consumed = set()
                if name in readers:
                    index, keyword = readers[name]
                    argument = node.args[index] if index < len(node.args) else next(
                        (kw.value for kw in node.keywords if kw.arg == keyword), None)
                    consumed.update(values(argument, scope))
                if isinstance(node.func, ast.Attribute) and node.func.attr in {'read_text', 'read_bytes'}:
                    consumed.update(values(node.func.value, scope))
                for function, offset in local_calls(node, scope):
                    for parameter in wrapper_args.get(function, ()):
                        index = parameters[function].index(parameter) - offset
                        argument = node.args[index] if 0 <= index < len(node.args) else next(
                            (kw.value for kw in node.keywords if kw.arg == parameter), None)
                        consumed.update(values(argument, scope))
                literals.update(value for value in consumed if isinstance(value, str))
                for value in consumed:
                    if isinstance(value, tuple) and value[0] is scope:
                        selected = wrapper_args.setdefault(scope, set())
                        if value[1] not in selected:
                            selected.add(value[1]); changed = True
        return literals

    while pending:
        path = pending.pop()
        if path in found:
            continue
        path = _path(root, path.relative_to(root).as_posix())
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        found.add(path)
        dependencies = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    dependencies.update(resolve(alias.name, path))
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    base = path.parent
                    for _ in range(node.level - 1):
                        base = base.parent
                    origin = base / "__init__.py"
                else:
                    origin = path
                name = node.module or ""
                dependencies.update(resolve(name, origin))
                exports = package_exports(name, origin)
                for alias in node.names:
                    if alias.name != "*":
                        child = resolve(".".join(filter(None, (name, alias.name))), origin, required=False)
                        if exports is not None and not child and alias.name not in exports:
                            raise ValueError(f"unresolved local package import {name}.{alias.name} in {path.relative_to(root)}")
                        dependencies.update(child)
            elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant):
                function = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", None)
                if function in {"import_module", "__import__"} and isinstance(node.args[0].value, str):
                    dependencies.update(resolve(node.args[0].value, path))
        for value in source_literals(tree):
            literal = Path(value)
            if not literal.is_absolute() and ".." not in literal.parts and not any(c in value for c in "*?["):
                candidates = {base / literal for base in (*path.parents, *search) if base.is_relative_to(root)}
                matches = {p for p in candidates if p.is_file()}
                if not matches:
                    raise ValueError(f"unresolved source file {value!r} in {path.relative_to(root)}")
                dependencies.update(matches)
        pending.extend(dependencies - found)
    return found


def _source_dependencies(root: Path) -> set[Path]:
    formal = root / "scripts/tsg/RAN/formal"
    p1 = formal / "RAN1/phase-1/jsonld"
    parser = formal / "RAN1/phase-2/report-parser"
    p2 = formal / "RAN1/phase-2/ontology"
    loaders = tuple(formal / f"RAN1/phase-{phase}/neo4j" for phase in (1, 2, 3, 4, 5))
    entries = {p1 / "02_reference_classes.py", p1 / "03_tdoc_instances.py",
               parser / "report_parser.py", parser / "reconcile_agendas.py", p2 / "01_generate_jsonld.py"}
    entries.update(p for directory in loaders for p in directory.glob("*.py") if not p.name.startswith("test_"))
    search = (p1, parser, p2, *loaders, formal / "common", root / "scripts/common",
              root / "scripts/common/common")
    return _dependency_sources(root, entries, search)


def _inventory(root: Path) -> dict[str, str]:
    """Discover again on every use, detecting added/removed inputs as well as edits."""
    formal = root / "scripts/tsg/RAN/formal"
    paths = {Path(__file__), root / "ontology/input/spec_titles.json",
             root / "ontology/input/spec_titles.provenance.json",
             root / "ontology/input/tsg/RAN/formal/meetings/RAN1/agenda_source_supplements.json",
             root / "ontology/schema/tdoc-ontology.ttl",
             root / "ontology/schema/tdoc-ontology-shapes.ttl",
             root / "pyproject.toml", root / "scripts/common/bootstrap/requirements.txt"}
    paths.update(_source_dependencies(root))
    for directory, pattern in (
        (root / "ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List", "*"),
        (root / "ontology/input/tsg/RAN/formal/meetings/RAN1/Final_Report", "*.docx"),
        (root / "ontology/output/tsg/RAN/formal/parsed_reports/RAN1", "RAN1_*.json"),
    ):
        paths.update(p for p in directory.glob(pattern) if p.is_file())
    paths.update((root / "ontology/output/tsg/RAN/formal/instances").glob("phase-*/RAN1/**/*.jsonld"))
    paths.add(root / "data/corpus/tsg/RAN/formal/TR/RAN1/source/metadata/release_download_metadata.csv")
    provenance = _read_json(root / "ontology/input/spec_titles.provenance.json")
    for entry in provenance["entries"].values():
        paths.add(_path(root, entry["file"]))
    return {p.relative_to(root).as_posix(): _sha(_path(root, p.relative_to(root).as_posix()))
            for p in sorted(paths)}


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@contextmanager
def _fresh_source_modules(root: Path):
    """A changed source hash must execute fresh code, rather than cached imports."""
    prefixes = (root / "scripts/tsg/RAN/formal", root / "scripts/common/common",
                root / "scripts/common/ontology")
    def owned(module):
        filename = getattr(module, "__file__", None)
        return isinstance(filename, str) and any(Path(filename).is_relative_to(p) for p in prefixes)
    previous = {name: module for name, module in list(sys.modules.items()) if owned(module)}
    old_path = sys.path[:]
    for name in previous:
        sys.modules.pop(name, None)
    try:
        yield
    finally:
        for name, module in list(sys.modules.items()):
            if owned(module):
                sys.modules.pop(name, None)
        sys.modules.update(previous)
        sys.path[:] = old_path


def _normal_text(value: str) -> str:
    return " ".join(value.split())


def _mapped_title(raw: str) -> str:
    """The accepted map drops a cover's terminal separator, retaining its words."""
    return _normal_text(raw).removesuffix(";").rstrip()


def _verify_title_identity(entry: dict, number: str) -> None:
    header = re.match(r"^3GPP (TS|TR) ([0-9.-]+) V(\d+)\.(\d+)\.(\d+)(?:\s|$)", entry["header"])
    if header is None or header.group(2) != number or header.group(1) != entry["doc_type"]:
        raise ValueError("cover identity differs from map key/type")
    components = tuple(int(x) for x in header.groups()[2:])
    if ".".join(map(str, components)) != entry["version"]:
        raise ValueError("cover version differs from provenance")
    release = re.fullmatch(r"Rel-(\d+)", entry["release"])
    if release is None or (components[0] >= 8 and components[0] != int(release.group(1))):
        raise ValueError("published version major differs from declared release")
    # Draft major versions (<8) carry their release in the actual cover. The
    # cover reader verifies that declaration; no hard-coded spec exception.
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if any(component >= len(digits) for component in components):
        raise ValueError("unsupported archive version code")
    code = "".join(digits[x] for x in components)
    member = Path(entry["member"]).stem.lower()
    member_pattern = re.escape(number.replace(".", "")) + r"[-.]" + code + r"(?:_.*)?"
    if re.fullmatch(member_pattern, member) is None:
        raise ValueError("member filename differs from cover number/version")


def _cover_title(entry: dict, root: Path) -> tuple[str, str]:
    """Verify a cover's identity/title in the actual immutable archive member."""
    path = _path(root, entry["file"])
    archive_bytes = path.read_bytes()
    if hashlib.sha256(archive_bytes).hexdigest() != entry["file_sha256"]:
        raise ValueError("title source archive SHA changed")
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        body = archive.read(entry["member"])
    method = entry["method"]
    if method == "docx-cover":
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            xml = ET.fromstring(archive.read("word/document.xml"))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        paragraphs = []
        for paragraph in list(xml.iter(ns + "p"))[:100]:
            text = "".join((n.text or "") if n.tag == ns + "t" else
                           " " if n.tag in {ns + "br", ns + "cr", ns + "tab"} else ""
                           for n in paragraph.iter())
            paragraphs.append(_normal_text(text))
        header = _normal_text(entry["header"])
        if header not in paragraphs:
            raise ValueError("actual title cover header differs")
        start = next((i for i, t in enumerate(paragraphs)
                      if t.startswith("Technical Specification Group")), None)
        if start is None:
            raise ValueError("actual cover has no technical group boundary")
        tail = _normal_text(" ".join(paragraphs[start + 1:]))
        release = re.search(r"\(Release\s+\d+\)", tail)
        if release is None or release.group() != f"({entry['release'].replace('Rel-', 'Release ')})":
            raise ValueError("actual cover release differs")
        actual_title = _normal_text(tail[:release.start()])
        if actual_title != _normal_text(entry["title_raw"]):
            raise ValueError("actual cover title differs from provenance")
    elif method == "doc-binary-text-scan":
        # Both encodings are actual Word character streams. The title must lie
        # between the exact identity header and its release, in cover order.
        actual_title = _normal_text(entry["title_raw"])
        header = _normal_text(entry["header"])
        release = f"({entry['release'].replace('Rel-', 'Release ')})"
        found = False
        for encoding in ("cp1252", "utf-16le"):
            text = _normal_text(body.decode(encoding, errors="ignore"))
            at = text.find(header)
            if at >= 0:
                cover = text[at:at + 4000]
                title_at = cover.find(actual_title)
                if title_at >= 0 and cover.find(release, title_at + len(actual_title)) >= 0:
                    found = True
        if not found:
            raise ValueError("actual binary cover identity/title/release differs")
    else:
        raise ValueError("unsupported title provenance method")
    return actual_title, hashlib.sha256(body).hexdigest()


def _project(row: dict) -> dict:
    label = row["@type"].removeprefix("tdoc:")
    props = {"id": row["@id"]}
    fields = ("agendaNumber", "meetingNumber", "agendaDescription") if label == "AgendaItem" else ("specNumber", "specVersion", "specTitle")
    for key in fields:
        if "tdoc:" + key in row:
            props[key] = row["tdoc:" + key]
    return {"label": label, "properties": props,
            "owned_properties": ("id", *fields)}


def _index_graph(rows: list[dict]) -> dict[str, dict]:
    result = {}
    composites = set()
    for row in rows:
        identity = row.get("@id")
        if not isinstance(identity, str) or not identity or identity in result:
            raise ValueError("missing/duplicate canonical identity")
        if row.get("@type") not in {"tdoc:AgendaItem", "tdoc:Spec"}:
            raise ValueError("unsupported reference canonical class")
        node = _project(row)
        prefix = "tdoc:agenda/" if node["label"] == "AgendaItem" else "tdoc:spec/"
        if not identity.startswith(prefix):
            raise ValueError("reference identity is outside the observable source namespace")
        props = node["properties"]
        required = ("id", "meetingNumber", "agendaNumber", "agendaDescription") if node["label"] == "AgendaItem" else ("id", "specNumber")
        if any(not isinstance(props.get(k), str) or not props[k].strip() for k in required):
            raise ValueError("invalid reference required property")
        if node["label"] == "AgendaItem":
            key = (props["meetingNumber"], props["agendaNumber"])
            if key in composites:
                raise ValueError("duplicate canonical agenda composite")
            composites.add(key)
        result[identity] = node
    return result


def _reference_values(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key != "@context":
                yield from _reference_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from _reference_values(item)
    elif isinstance(value, str):
        yield value


def _raw_counts(nodes: list[dict]) -> tuple[int, int]:
    if not isinstance(nodes, list) or any(not isinstance(n, dict)
            or type(n.get("orphan")) is not bool or not isinstance(n.get("properties"), dict)
            for n in nodes):
        raise ValueError("malformed live raw observation")
    orphans = [row for row in nodes if row["orphan"]]
    backfills = [row for row in orphans
                 if isinstance(row["properties"].get("_createdBy"), str)
                 and "backfill" in row["properties"]["_createdBy"]
                 and "recovery" not in row["properties"]["_createdBy"]]
    return len(orphans), len(backfills)


def build_contract(root: Path, wg: str = "RAN1") -> ReferenceContract:
    """Reproduce reference projections with the real producer, without its main/save."""
    root = Path(root).resolve()
    if wg != "RAN1":
        raise ValueError("source-grounded reference pilot is RAN1 only")
    before = _inventory(root)
    p1 = root / "ontology/output/tsg/RAN/formal/instances/phase-1/RAN1"
    directory = root / "scripts/tsg/RAN/formal/RAN1/phase-1/jsonld"
    with _fresh_source_modules(root):
        producer = _load_module(directory / "02_reference_classes.py", "_dq_reference_source_producer")
        source_files = sorted(p for p in producer.INPUT_DIR.iterdir() if p.suffix.lower() in {".xlsx", ".xlsm"})
        if not source_files:
            raise ValueError("reference source workbook scope is empty")
        frames = [(p, producer.load_excel_file(p)) for p in source_files]
        frames = [(p, df) for p, df in frames if not df.empty]
        with redirect_stdout(io.StringIO()):
            agendas = producer.merge_by_identity(producer.drop_placeholder_nodes(producer.generate_agenda_items(frames), "AgendaItem"), "AgendaItem")
            specs = producer.merge_by_identity(producer.drop_placeholder_nodes(producer.generate_specs([df for _, df in frames]), "Spec"), "Spec")
        prefixes = (root / "scripts/tsg/RAN/formal", root / "scripts/common/common",
                    root / "scripts/common/ontology")
        for module in tuple(sys.modules.values()):
            filename = getattr(module, "__file__", None)
            if isinstance(filename, str) and any(Path(filename).is_relative_to(p) for p in prefixes):
                relative = Path(filename).relative_to(root).as_posix()
                if relative not in before:
                    raise ValueError(f"executed local source was not pinned before validation: {relative}")
    fresh = _index_graph([*agendas, *specs])
    canonical = _index_graph([*_read_json(p1 / "agenda_items.jsonld")["@graph"],
                              *_read_json(p1 / "specs.jsonld")["@graph"]])
    errors = []
    for identity in sorted(fresh.keys() | canonical.keys()):
        if fresh.get(identity) != canonical.get(identity):
            errors.append({"kind": "canonical_producer_generation_mismatch", "id": identity,
                           "producer": fresh.get(identity), "canonical": canonical.get(identity)})
    title_map = _read_json(root / "ontology/input/spec_titles.json")["specs"]
    provenance = _read_json(root / "ontology/input/spec_titles.provenance.json")
    titles_checked = 0
    for row in specs:
        number = row["tdoc:specNumber"]
        if number not in title_map:
            continue
        try:
            entry = provenance["entries"][number]
            if entry["title"] != title_map[number]:
                raise ValueError("title map differs from accepted cover provenance")
            _verify_title_identity(entry, number)
            actual, _ = _cover_title(entry, root)
            if _mapped_title(actual) != _normal_text(title_map[number]):
                raise ValueError("title map differs from actual cover")
            titles_checked += 1
        except (KeyError, OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
            errors.append({"kind": "title_source_unverified", "spec": number, "reason": str(exc)})

    # Incident-edge declarations are a union: canonical references, raw XLSX
    # registration/CR references, and release-loader metadata. Removing the
    # last live edge cannot turn an expected relationship into an explanation.
    incident = {identity: [] for identity in fresh}
    for relative in before:
        if "/instances/" not in relative or not relative.endswith(".jsonld"):
            continue
        for row in _read_json(root / relative)["@graph"]:
            subject = row.get("@id")
            for prop, value in row.items():
                if prop in {"@id", "@type", "@context"}:
                    continue
                for reference in _reference_values(value):
                    if reference in incident:
                        incident[reference].append((subject, prop, reference))
            # Release variants derive IN_RELEASE_OF from their own URI.
            if isinstance(subject, str) and "/Rel-" in subject:
                hub = subject.rsplit("/", 1)[0]
                if hub in incident:
                    incident[hub].append((subject, "IN_RELEASE_OF", hub))
    for path, frame in frames:
        meeting, _ = producer.extract_meeting_from_filename(path.name)
        meeting = producer._agenda_meeting_part(meeting)
        for _, row in frame.iterrows():
            # The native Tdoc producer requires a nonempty TDoc cell. All
            # relevant raw rows are retained here, conservatively including
            # repeated editions rather than erasing a declared incident edge.
            tdoc = row.get("TDoc")
            if producer.pd.isna(tdoc) or not str(tdoc).strip():
                continue
            agenda = row.get("Agenda item")
            if not producer.pd.isna(agenda) and str(agenda).strip():
                reference = f"tdoc:agenda/{meeting}-" + producer.identifier_component(str(agenda).strip())
                if reference in incident:
                    incident[reference].append((str(tdoc), "source_BELONGS_TO", reference))
            if str(row.get("Type", "")).strip() in {"CR", "draftCR", "pCR"}:
                numbers = producer.normalize_spec_list(row.get("Spec"))
                if not numbers and producer.is_shifted_release_value(row.get("Spec")):
                    numbers = producer.normalize_spec_list(row.get("Version"))
                for number in numbers:
                    reference = "tdoc:spec/" + number.replace(".", "_")
                    if reference in incident:
                        incident[reference].append((str(tdoc), "source_MODIFIES", reference))
    metadata = root / "data/corpus/tsg/RAN/formal/TR/RAN1/source/metadata/release_download_metadata.csv"
    with metadata.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("status") in {"Downloaded", "Exists"}:
                identity = "tdoc:spec/" + row["spec"].replace(".", "_")
                if identity in incident:
                    incident[identity].append((identity + "/" + row["release"], "IN_RELEASE_OF", identity))
    after = _inventory(root)
    if before != after:
        changed = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
        raise ValueError("source/producer/canonical inputs changed during validation: " + ", ".join(changed))
    return ReferenceContract(fresh, incident, errors, before,
                             {"source_workbooks": len(source_files), "source_rows": sum(len(df) for _, df in frames),
                              "producer_reference_count": len(fresh), "cover_titles_verified": titles_checked,
                              "input_count": len(before),
                              "core_input_sha256": {name: digest for name, digest in before.items()
                                  if name.endswith(("02_reference_classes.py", "agenda_source_supplements.json",
                                                    "spec_titles.json", "spec_titles.provenance.json",
                                                    "/RAN1/agenda_items.jsonld", "/RAN1/specs.jsonld"))},
                              "input_manifest_sha256": hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest()})


def evaluate_nodes(contract: ReferenceContract, live_nodes: list[dict], observation: str = "all_orphans") -> dict:
    """Pure classification: unknown/missing/ambiguous values always produce defects."""
    evaluation_spec(observation)
    if not isinstance(live_nodes, list):
        raise ValueError("live nodes must be a list")
    identities = Counter()
    reference_rows = defaultdict(list)
    composites = Counter()
    elements = set()
    for row in live_nodes:
        if not isinstance(row, dict) or not isinstance(row.get("labels"), list) or not isinstance(row.get("properties"), dict) or type(row.get("orphan")) is not bool:
            raise ValueError("malformed live reference observation")
        element = row.get("element_id")
        if not isinstance(element, str) or not element or element in elements:
            raise ValueError("missing/duplicate live element identity")
        elements.add(element)
        props = row["properties"]
        identity = props.get("id")
        if identity is not None:
            if not isinstance(identity, str):
                raise ValueError("live id must be a string")
            identities[identity] += 1
            reference_rows[identity].append(row)
        if "AgendaItem" in row["labels"]:
            key = (props.get("meetingNumber"), props.get("agendaNumber"))
            if all(isinstance(x, str) for x in key):
                composites[key] += 1
    orphans = [row for row in live_nodes if row["orphan"]]
    backfills = [row for row in orphans
                 if isinstance(row["properties"].get("_createdBy"), str)
                 and "backfill" in row["properties"]["_createdBy"]
                 and "recovery" not in row["properties"]["_createdBy"]]
    selected = orphans if observation == "all_orphans" else backfills
    identity_defects = []
    for identity, expected in contract.nodes.items():
        rows = reference_rows.get(identity, ())
        if not rows:
            identity_defects.append({"kind": "missing_required_reference", "id": identity})
        elif len(rows) != 1:
            identity_defects.append({"kind": "duplicate_reference_identity", "id": identity,
                                     "observed_count": len(rows)})
        elif set(rows[0]["labels"]) != {expected["label"]}:
            identity_defects.append({"kind": "required_reference_label_mismatch", "id": identity,
                                     "labels": rows[0]["labels"], "expected_label": expected["label"]})
    by_key = { (n["properties"].get("meetingNumber"), n["properties"].get("agendaNumber")): identity
              for identity, n in contract.nodes.items() if n["label"] == "AgendaItem" }
    defects = []
    explained = 0
    for row in selected:
        props, labels = row["properties"], row["labels"]
        identity = props.get("id")
        expected = contract.nodes.get(identity)
        if expected is None and labels == ["AgendaItem"]:
            identity = by_key.get((props.get("meetingNumber"), props.get("agendaNumber")))
            expected = contract.nodes.get(identity)
        reasons = []
        if expected is None:
            reasons.append("unknown_reference_identity_or_producer")
        else:
            if set(labels) != {expected["label"]}:
                reasons.append("unexpected_reference_labels")
            expected_props = expected["properties"]
            if identities.get(identity, 0) != 1:
                reasons.append("missing_or_duplicate_identity")
            if expected["label"] == "AgendaItem" and composites[(expected_props.get("meetingNumber"), expected_props.get("agendaNumber"))] != 1:
                reasons.append("duplicate_agenda_composite")
            for key in expected["owned_properties"]:
                if props.get(key) != expected_props.get(key) or type(props.get(key)) is not type(expected_props.get(key)):
                    reasons.append("owned_property_mismatch:" + key)
            if identity not in contract.expected_incident_edges:
                reasons.append("incident_edge_coverage_missing")
            elif contract.expected_incident_edges[identity]:
                reasons.append("source_declares_missing_incident_edges")
        if reasons:
            defects.append({"element_id": row["element_id"], "id": identity,
                            "reasons": reasons})
        else:
            explained += 1
    errors = list(contract.source_generation_errors)
    count = len(defects) + len(identity_defects) + len(errors)
    return {"status": "FAIL" if count else "PASS",
            "reason": f"{len(defects)} unexplained reference nodes; {len(identity_defects)} reference-identity errors; {len(errors)} source-generation errors",
            "raw_orphan_count": len(orphans), "raw_backfill_orphan_count": len(backfills),
            "explained_count": explained, "defect_count": count, "defects": defects,
            "identity_defects": identity_defects,
            "source_generation_errors": errors, "evidence": dict(contract.evidence)}


def evaluate(root: Path, wg: str, question: dict,
             execute_dict: Callable[[int, str], tuple[dict | None, str | None]]) -> dict:
    """Shared runner entrypoint. Source cache contains no live DB observations."""
    raw_orphans = raw_backfills = None
    raw_phase = None
    try:
        spec = question.get("evaluation")
        if (not isinstance(spec, dict) or wg != "RAN1"
                or json.dumps(spec, sort_keys=True) != json.dumps(evaluation_spec(spec.get("observation")), sort_keys=True)):
            raise ValueError("unknown/altered typed reference evaluation contract")
        identity, category, query = QUESTION_SCOPES[spec["observation"]]
        if (question.get("id") != identity or question.get("category") != category
                or question.get("cypher") != query):
            raise ValueError("typed reference question ID/category/raw query differs from declared scope")
        root = Path(root).resolve()
        sys.path.insert(0, str(root / "scripts/common"))
        from common import axis
        port = axis.http_ports(("RAN",))[wg]
        def observe():
            row, error = execute_dict(port, LIVE_QUERY)
            if error or not isinstance(row, dict) or set(row) != {"nodes"}:
                raise ValueError("reference observation failed: " + str(error or "missing nodes column"))
            _raw_counts(row["nodes"])
            return row["nodes"]
        live_nodes = observe()
        raw_orphans, raw_backfills = _raw_counts(live_nodes)
        raw_phase = "before_source_validation"
        key = str(root)
        current = _inventory(root)
        contract = _CACHE.get(key)
        if contract is None or contract.input_sha256 != current:
            contract = build_contract(root, wg)
            _CACHE[key] = contract
            live_nodes = observe()
            raw_orphans, raw_backfills = _raw_counts(live_nodes)
            raw_phase = "after_source_validation"
        result = evaluate_nodes(contract, live_nodes, spec["observation"])
        result["evidence"]["raw_observation_phase"] = raw_phase
        if _inventory(root) != contract.input_sha256:
            raise ValueError("source/producer/canonical inputs changed during live observation")
        return result
    except (Exception, SystemExit) as exc:
        return {"status": "FAIL", "reason": str(exc), "raw_orphan_count": raw_orphans,
                "raw_backfill_orphan_count": raw_backfills, "explained_count": 0, "defect_count": 1,
                "defects": [{"kind": "unverifiable_reference_contract", "reason": str(exc)}],
                "identity_defects": [],
                "source_generation_errors": [{"kind": "unverifiable_reference_contract", "reason": str(exc)}],
                "evidence": {"raw_observation_phase": raw_phase}}
