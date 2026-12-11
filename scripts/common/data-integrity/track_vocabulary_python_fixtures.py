#!/usr/bin/env python3
"""track_vocabulary_python_fixtures.py — interpret Python fixture data.

Spec: docs/common/standards/directory_structure_guide.md and CLAUDE.md §5.4.
Ontology: 해당 없음 (Python source-role analysis).
Cycle: separate AST fixture proofs from file scanning and finding rules.
LLM 호출: 0건. Inspected source is parsed, never imported or executed.

Only proven unittest data flows are projected; active uses and unknown bindings
remain ordinary source. The checker supplies path and proof callbacks at each
call so its existing monkeypatch and import interfaces keep their behavior.
The optional ast/re parameters preserve replacement of those checker bindings.
"""
from __future__ import annotations

import ast
import re


def _capture_name(node, *, ast=ast):
    """Pattern captures bind names without producing ast.Name(Store)."""
    if isinstance(node, (ast.MatchAs, ast.MatchStar)):
        return node.name
    if isinstance(node, ast.MatchMapping):
        return node.rest
    return None


def _scope_captures(scope, *, ast=ast):
    """Captures in nested function/class bodies bind in a separate scope."""
    pending, names = [scope], set()
    while pending:
        node = pending.pop()
        capture = _capture_name(node, ast=ast)
        if capture is not None:
            names.add(capture)
        pending.extend(child for child in ast.iter_child_nodes(node)
                       if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)))
    return names


def _rejected_snapshot_arguments(tree, *, ast=ast):
    """Identify only a closed unittest loop's deliberately rejected path data.

    This proves a counterexample's use, not the filesystem safety of a test.
    The original strings remain in the test and its exact rejection assertions.
    Extra uses, rebinding, changed assertions and unknown helper calls fail
    closed; no temporary-directory or filename declaration grants this role.
    """
    selected = set()
    protected = {"json", "hashlib", "base64", "unittest", "Path", "tempfile",
                 "historical_artifact_bindings", "_authenticated_records"}
    parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    imports = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports[alias.asname or alias.name] = alias.name
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imports[alias.asname or alias.name] = (node.module or "") + "." + alias.name
    required = {"json": "json", "hashlib": "hashlib", "base64": "base64", "unittest": "unittest",
                "Path": "pathlib.Path", "tempfile": "tempfile",
                "historical_artifact_bindings": "frozen_sources.historical_artifact_bindings",
                "_authenticated_records": "frozen_sources._authenticated_records"}
    if any(imports.get(key) != value for key, value in required.items()):
        return selected
    def literal_defaults(function):
        if function.decorator_list:
            return False
        try:
            for value in function.args.defaults + [v for v in function.args.kw_defaults if v is not None]:
                ast.literal_eval(value)
            return True
        except (ValueError, TypeError):
            return False
    previous_methods = {}
    def inert_test_class(node):
        if (node.decorator_list or node.keywords or len(node.bases) != 1
                or ast.dump(node.bases[0]) != ast.dump(ast.parse("unittest.TestCase", mode="eval").body)):
            return False
        names = set()
        for index, member in enumerate(node.body):
            if (index == 0 and isinstance(member, ast.Expr) and isinstance(member.value, ast.Constant)
                    and isinstance(member.value.value, str)):
                continue
            if isinstance(member, ast.FunctionDef) and literal_defaults(member):
                name = member.name
            elif (isinstance(member, ast.Assign) and len(member.targets) == 1
                    and isinstance(member.targets[0], ast.Name) and isinstance(member.value, ast.Attribute)
                    and isinstance(member.value.value, ast.Name)
                    and member.targets[0].id == member.value.attr
                    and member.value.attr in previous_methods.get(member.value.value.id, set())
                    and not member.value.attr.startswith(("__", "assert"))
                    and member.value.attr not in {"check", "subTest", "run", "setUp", "tearDown", "setUpClass", "tearDownClass"}):
                name = member.targets[0].id
            else:
                return False
            if name in names:
                return False
            names.add(name)
        if node.name in previous_methods:
            return False
        previous_methods[node.name] = names
        return True
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)) or isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.FunctionDef) and literal_defaults(node):
            continue
        if isinstance(node, ast.ClassDef) and inert_test_class(node):
            continue
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and ast.dump(node.value) == ast.dump(ast.parse("Path(__file__).parent", mode="eval").body)):
            continue
        if (isinstance(node, ast.If) and ast.dump(node, include_attributes=False) == ast.dump(
                ast.parse("if __name__ == '__main__':\n    unittest.main()").body[0], include_attributes=False)):
            continue
        return selected
    for node in ast.walk(tree):
        if (isinstance(node, ast.Import) and node not in tree.body
                and any(alias.name.split(".")[0] in protected for alias in node.names)):
            return selected
        if (_capture_name(node, ast=ast) in protected | {"self", "str", "set"}
                or (isinstance(node, ast.Name) and node.id in protected and isinstance(node.ctx, (ast.Store, ast.Del)))
                or (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in protected)
                or (isinstance(node, ast.arg) and node.arg in protected)
                or (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in {"exec", "eval", "globals", "locals", "vars", "setattr", "delattr"})):
            return selected
        if isinstance(node, ast.Name) and node.id in protected and isinstance(node.ctx, ast.Load):
            parent = parents.get(id(node))
            if isinstance(parent, ast.Call) and parent.func is node:
                continue
            if isinstance(parent, ast.Attribute) and parent.value is node and isinstance(parent.ctx, ast.Load):
                owner = parents.get(id(parent))
                if (isinstance(owner, ast.Call) and owner.func is parent
                        or isinstance(owner, ast.ClassDef) and parent in owner.bases):
                    continue
            return selected
    def same(node, source):
        return ast.dump(node, include_attributes=False) == ast.dump(ast.parse(source).body[0], include_attributes=False)
    def simple_arguments(function, names):
        args = function.args
        return bool([arg.arg for arg in args.args] == names and not args.posonlyargs
                    and not args.kwonlyargs and args.kwarg is None and not function.decorator_list
                    and not function.returns)
    def self_method(node, name=None):
        return bool(isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id == "self" and (name is None or node.attr == name))
    for cls in (node for node in tree.body if isinstance(node, ast.ClassDef)):
        if (cls.decorator_list or cls.keywords or len(cls.bases) != 1
                or ast.dump(cls.bases[0]) != ast.dump(ast.parse("unittest.TestCase", mode="eval").body)
                or any(not isinstance(node, ast.FunctionDef) for node in cls.body)):
            continue
        methods = {node.name: node for node in cls.body}
        if (len(methods) != len(cls.body) or any(name.startswith("__") or name.startswith("assert")
                or name in {"subTest", "run"} for name in methods)):
            continue
        checker, setup = methods.get("check"), methods.get("setUp")
        if (checker is None or setup is None or setup.decorator_list or len(checker.body) != 1
                or not simple_arguments(checker, ["self"]) or checker.args.vararg is None
                or not same(checker.body[0], "return historical_artifact_bindings(self.root, "
                            "{self.relative, *" + checker.args.vararg.arg + "}, evidence_roots=self.evidence_roots)")):
            continue
        bindings = {name: [node for node in setup.body if isinstance(node, ast.Assign) and len(node.targets) == 1
                           and self_method(node.targets[0], name)] for name in ("authority", "evidence_roots")}
        if (any(len(rows) != 1 for rows in bindings.values())
                or not isinstance(bindings["authority"][0].value, ast.BinOp)
                or not isinstance(bindings["authority"][0].value.op, ast.Div)
                or not self_method(bindings["authority"][0].value.left, "scope")
                or not isinstance(bindings["authority"][0].value.right, ast.Constant)
                or not isinstance(bindings["authority"][0].value.right.value, str)
                or not same(ast.Expr(bindings["evidence_roots"][0].value),
                            "(self.authority.relative_to(self.root).as_posix(),)")):
            continue
        for method in methods.values():
            if not method.name.startswith("test_") or method.decorator_list:
                continue
            for assignment in method.body:
                if (not isinstance(assignment, ast.Assign) or len(assignment.targets) != 1
                        or not isinstance(assignment.targets[0], ast.Name)
                        or not isinstance(assignment.value, ast.Dict)):
                    continue
                data = assignment.targets[0].id
                if data in _scope_captures(method, ast=ast):
                    continue
                if sum(isinstance(node, ast.Name) and node.id == data for node in ast.walk(method)) != 2:
                    continue
                for loop in method.body:
                    if (not isinstance(loop, ast.For) or loop.orelse or not isinstance(loop.target, ast.Tuple)
                            or len(loop.target.elts) != 2 or not all(isinstance(node, ast.Name) for node in loop.target.elts)
                            or not same(ast.Expr(loop.iter), data + ".items()") or len(loop.body) != 1
                            or not isinstance(loop.body[0], ast.With) or len(loop.body[0].items) != 1):
                        continue
                    label, argument = [node.id for node in loop.target.elts]
                    body = loop.body[0].body
                    if len(body) != 4 or not isinstance(body[1], ast.Assign) or len(body[1].targets) != 1:
                        continue
                    result = body[1].targets[0]
                    if not isinstance(result, ast.Tuple) or len(result.elts) != 3 or not all(isinstance(n, ast.Name) for n in result.elts):
                        continue
                    good, roles, errors = [node.id for node in result.elts]
                    calls = [node for node in ast.walk(body[0]) if isinstance(node, ast.Call)
                             and self_method(node.func) and len(node.args) == 2
                             and isinstance(node.args[0], ast.Name) and isinstance(node.args[1], ast.Name)
                             and node.args[1].id == argument]
                    if len(calls) != 1:
                        continue
                    call = calls[0]; helper = methods.get(call.func.attr)
                    if helper is None or len(helper.body) != 1 or not isinstance(helper.body[0], ast.Return):
                        continue
                    protected_methods = {helper.name, "check", "assertFalse", "assertTrue", "subTest"}
                    # unittest lifecycle methods execute between test cases.
                    # Inspect every member, rather than just this test's four
                    # functions: an earlier tearDown must not replace the
                    # checker or assertion used by the next case. Passing the
                    # instance/class to an unknown owner also loses this proof.
                    if (any(isinstance(node, ast.Name) and node.id == cls.name and isinstance(node.ctx, ast.Load)
                            for node in ast.walk(tree)) or any(
                            isinstance(node, ast.Attribute)
                            and (node.attr.startswith("__")
                                 or node.attr in protected_methods and isinstance(node.ctx, (ast.Store, ast.Del)))
                            or isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                            and (node.id == cls.name or node.id == "self"
                                 and not isinstance(parents.get(id(node)), ast.Attribute))
                            for node in ast.walk(cls))):
                        continue
                    args = [arg.arg for arg in helper.args.args]
                    if len(args) != 3 or not simple_arguments(helper, args) or helper.args.vararg is not None:
                        continue
                    if (len(helper.args.defaults) != 1 or not isinstance(helper.args.defaults[0], ast.Constant)
                            or helper.args.defaults[0].value is not None):
                        continue
                    returned = helper.body[0].value
                    if (not isinstance(returned, ast.Dict) or not all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in returned.keys)
                            or {k.value for k in returned.keys} != {"original_path", "sha256", "encoding", "content", "restore"}):
                        continue
                    original = next(v for k, v in zip(returned.keys, returned.values) if k.value == "original_path")
                    if (not isinstance(original, ast.BoolOp) or not isinstance(original.op, ast.Or)
                            or len(original.values) != 2 or not isinstance(original.values[0], ast.Name)
                            or original.values[0].id != args[2]
                            or sum(isinstance(n, ast.Name) and n.id == args[2] for n in ast.walk(helper)) != 1):
                        continue
                    values = {key.value: value for key, value in zip(returned.keys, returned.values)}
                    if (not same(ast.Expr(values["sha256"]), f"hashlib.sha256({args[1]}).hexdigest()")
                            or not same(ast.Expr(values["encoding"]), "'base64'")
                            or not same(ast.Expr(values["content"]), f"base64.b64encode({args[1]}).decode('ascii')")
                            or not isinstance(values["restore"], ast.Constant) or not isinstance(values["restore"].value, str)):
                        continue
                    raw = call.args[0].id
                    expected = f'''with self.subTest(name={label}):
    self.authority.write_text(json.dumps({{'previous_status_snapshot': self.{helper.name}({raw}, {argument})}}))
    {good}, {roles}, {errors} = self.check()
    self.assertFalse({good} or {roles})
    self.assertTrue({errors})'''
                    if not same(loop.body[0], expected):
                        continue
                    if any(sum(isinstance(n, ast.Name) and n.id == name for n in ast.walk(method)) != count
                           for name, count in ((argument, 2), (label, 2))):
                        continue
                    safe = True
                    allowed = {"TemporaryDirectory", "addCleanup", "Path", "mkdir", "write_text", "relative_to", "as_posix",
                               "dumps", "sha256", "hexdigest", "b64encode", "decode", "encode", "read_bytes", "str", "replace",
                               "items", "subTest", helper.name, "check", "assertFalse", "assertTrue", "assertEqual",
                               "_authenticated_records", "set"}
                    for scope in (setup, method, helper, checker):
                        for node in ast.walk(scope):
                            if isinstance(node, (ast.NamedExpr, ast.AnnAssign, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda,
                                                 ast.Import, ast.ImportFrom)):
                                safe = False
                            if (scope is method and isinstance(node, ast.Attribute)
                                    and self_method(node) and isinstance(node.ctx, (ast.Store, ast.Del))
                                    and node.attr in {"root", "scope", "authority", "evidence_roots"}):
                                safe = False
                            if isinstance(node, ast.Attribute) and (node.attr.startswith("__") or
                                    self_method(node) and node.attr in {helper.name, "check", "assertFalse", "assertTrue", "subTest"}
                                    and (not isinstance(node.ctx, ast.Load) or not isinstance(parents.get(id(node)), ast.Call))):
                                safe = False
                            if (isinstance(node, ast.Name) and node.id == "self" and isinstance(node.ctx, ast.Load)
                                    and not isinstance(parents.get(id(node)), ast.Attribute)):
                                safe = False
                            if isinstance(node, ast.Call):
                                name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
                                if name not in allowed and name != "historical_artifact_bindings":
                                    safe = False
                                if scope is helper and name not in {"sha256", "hexdigest", "b64encode", "decode", "relative_to", "as_posix"}:
                                    safe = False
                    if safe:
                        selected.update(node for node in assignment.value.values
                                        if isinstance(node, ast.Constant) and isinstance(node.value, str))
    return selected


def _python_fixture_bindings_intact(tree, *, ast=ast):
    """A data-method name cannot borrow a rebound builtin/stdlib identity."""
    namespaces = {"json", "hashlib", "tempfile", "unittest", "zipfile", "tarfile", "io"}
    builtins = {"str", "repr", "len", "set", "list", "tuple", "any", "all", "isinstance", "bytes"}
    parser = "historical_artifact_bindings"
    protected = namespaces | builtins | {"Path", parser}
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if (_capture_name(node, ast=ast) in protected | {"self"}
                or isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)) and node.id in protected
                or isinstance(node, ast.arg) and node.arg in protected
                or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in protected
                or isinstance(node, (ast.Global, ast.Nonlocal)) and set(node.names) & protected):
            return False
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for name in node.names:
                bound = name.asname or name.name.split(".")[0]
                if bound not in protected:
                    continue
                if isinstance(node, ast.Import) and bound in namespaces and name.name == bound and name.asname is None:
                    continue
                if (isinstance(node, ast.ImportFrom) and node.module == "pathlib" and node.level == 0
                        and bound == "Path" and name.name == "Path" and name.asname is None):
                    continue
                if (isinstance(node, ast.ImportFrom) and node.module == "frozen_sources" and node.level == 0
                        and bound == parser and name.name == parser and name.asname is None):
                    continue
                return False
        if isinstance(node, (ast.Attribute, ast.Subscript)) and isinstance(node.ctx, (ast.Store, ast.Del)):
            base = node
            while isinstance(base, (ast.Attribute, ast.Subscript)):
                base = base.value
            if isinstance(base, ast.Name) and base.id in protected:
                return False
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            parent = parents.get(id(node))
            if node.id in namespaces and not isinstance(parent, ast.Attribute):
                return False  # Aliasing a module would hide later member writes.
            path_context_patch = (isinstance(parent, ast.Call) and ast.unparse(parent.func) == "patch.object"
                                  and parent.args and parent.args[0] is node)
            if path_context_patch:
                ancestor = parents.get(id(parent))
                while ancestor is not None and not isinstance(ancestor, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    ancestor = parents.get(id(ancestor))
                path_context_patch = ancestor is not None
            if node.id == "Path" and not (isinstance(parent, ast.Call) and parent.func is node
                                            or isinstance(parent, ast.Attribute) or path_context_patch
                                            or isinstance(parent, ast.arg) and parent.annotation is node
                                            or isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)) and parent.returns is node):
                return False
            if node.id == parser and not (isinstance(parent, ast.Call) and parent.func is node):
                return False
            if node.id in builtins and isinstance(parent, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
                return False
    return True


def _rejected_scan_arguments(tree, *, _python_fixture_bindings_intact, ast=ast):
    """Literal input passed only to this checker and its rejection assertion.

    The quoted input remains an active command when scanned by that test.
    This selects its outer counterexample role, with no execution/writer role.
    """
    if not _python_fixture_bindings_intact(tree):
        return set()
    names = [alias.asname or alias.name for node in tree.body if isinstance(node, ast.Import)
             for alias in node.names if alias.name == "check_track_vocabulary_leak"]
    if len(names) != 1:
        return set()
    scanner = names[0]
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    for node in ast.walk(tree):
        if (_capture_name(node, ast=ast) == scanner
                or (isinstance(node, ast.Name) and node.id == scanner and isinstance(node.ctx, (ast.Store, ast.Del)))
                or isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and node.name == scanner
                or isinstance(node, ast.arg) and node.arg == scanner
                or isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                and node.func.id in {"exec", "eval", "globals", "locals", "vars", "setattr", "delattr"}
                or isinstance(node, ast.Attribute) and node.attr == "assertTrue" and isinstance(node.ctx, (ast.Store, ast.Del))):
            return set()
        if isinstance(node, ast.Name) and node.id == scanner and isinstance(node.ctx, ast.Load):
            parent = parents.get(id(node))
            if (not isinstance(parent, ast.Attribute) or parent.attr != "scan_lines"
                    or not isinstance(parent.ctx, ast.Load) or not isinstance(parents.get(id(parent)), ast.Call)
                    or parents[id(parent)].func is not parent):
                return set()
        if isinstance(node, ast.Name) and node.id == "unittest" and isinstance(node.ctx, ast.Load):
            parent = parents.get(id(node))
            owner = parents.get(id(parent))
            if not (isinstance(parent, ast.Attribute) and isinstance(parent.ctx, ast.Load)
                    and (parent.attr == "TestCase" and isinstance(owner, ast.ClassDef) and parent in owner.bases
                         or parent.attr == "main" and isinstance(owner, ast.Call) and owner.func is parent)):
                return set()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if (alias.asname or alias.name.split(".")[0]) == scanner and not (
                        isinstance(node, ast.Import) and node in tree.body and alias.name == "check_track_vocabulary_leak"):
                    return set()
    selected = set()
    for cls in (node for node in tree.body if isinstance(node, ast.ClassDef)):
        if (cls.decorator_list or cls.keywords or len(cls.bases) != 1
                or ast.unparse(cls.bases[0]) != "unittest.TestCase"
                or any(not isinstance(member, ast.FunctionDef) or member.decorator_list
                       or member.name.startswith(("__", "assert")) or member.name in {"run", "subTest"}
                       for member in cls.body)
                or any(isinstance(node, ast.Name) and node.id == cls.name and isinstance(node.ctx, ast.Load)
                       for node in ast.walk(tree))
                or any(isinstance(node, ast.Name) and node.id == "self" and isinstance(node.ctx, ast.Load)
                       and not isinstance(parents.get(id(node)), ast.Attribute) for node in ast.walk(cls))):
            continue
        for method in cls.body:
            if len(method.body) != 3 or method.decorator_list or ast.unparse(method.args) != "self":
                continue
            data, result, assertion = method.body
            if (not isinstance(data, ast.Assign) or len(data.targets) != 1 or not isinstance(data.targets[0], ast.Name)
                    or not isinstance(result, ast.Assign) or len(result.targets) != 1 or not isinstance(result.targets[0], ast.Name)):
                continue
            try:
                ast.literal_eval(data.value)
            except (ValueError, TypeError):
                continue
            call = result.value
            if (not isinstance(call, ast.Call) or len(call.args) != 2 or call.keywords
                    or not isinstance(call.args[0], ast.Constant) or not isinstance(call.args[0].value, str)):
                continue
            payload, violations = data.targets[0].id, result.targets[0].id
            expected = ast.parse(f'''{violations} = {scanner}.scan_lines({call.args[0].value!r}, json.dumps({payload}).splitlines())
self.assertTrue(any(row[1] == 'V-02' for row in {violations}), {violations})''').body
            if (ast.dump(result, include_attributes=False) != ast.dump(expected[0], include_attributes=False)
                    or ast.dump(assertion, include_attributes=False) != ast.dump(expected[1], include_attributes=False)
                    or payload in {violations, scanner, "json", "any", "self", "row"}):
                continue
            selected.update(node for node in ast.walk(data.value) if isinstance(node, ast.Constant) and isinstance(node.value, str))
    return selected


def _repository_parser_fixture_arguments(
        tree, *, _python_fixture_bindings_intact, _git_observed_path, ast=ast, re=re):
    """Find coordinates serialized as inputs to a temporary repository parser.

    This is a data-role proof, not certification of the test's filesystem
    safety. A closed bytes/JSON writer and a patched checker root establish
    the fixture interface. Only arguments reachable from that interface are
    selected; an additional executable call, binding change, or unknown
    helper makes the candidate remain ordinary source.
    """
    if not _python_fixture_bindings_intact(tree):
        return set()
    def same(node, source):
        other = ast.parse(source).body[0]
        return ast.dump(node, include_attributes=False) == ast.dump(other, include_attributes=False)
    def body_same(method, source):
        other = ast.parse(source).body[0]
        return (ast.dump(method.args, include_attributes=False) == ast.dump(other.args, include_attributes=False)
                and ast.dump(ast.Module(body=method.body, type_ignores=[]), include_attributes=False)
                == ast.dump(ast.Module(body=other.body, type_ignores=[]), include_attributes=False))
    def own(node, name=None):
        return (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == "self" and (name is None or node.attr == name))
    imports = {"import importlib.util", "import hashlib", "import io", "import json", "from pathlib import Path",
               "import tempfile", "import tarfile", "import unittest", "from unittest.mock import patch", "import zipfile",
               "from __future__ import annotations"}
    protected = {"importlib", "hashlib", "io", "json", "Path", "tempfile", "tarfile", "unittest", "patch", "zipfile", "SPEC", "gate"}
    builtins = {"set", "list", "tuple", "len", "str", "repr", "isinstance", "bytes"}
    classes, module_ok, imported = [], True, set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            spelling = ast.unparse(node)
            if spelling not in imports or spelling in imported:
                module_ok = False
            imported.add(spelling)
        elif isinstance(node, ast.ClassDef):
            classes.append(node)
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            pass
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id == "SPEC":
                call = node.value
                module_ok &= (isinstance(call, ast.Call) and ast.unparse(call.func) == "importlib.util.spec_from_file_location"
                              and len(call.args) == 2 and not call.keywords
                              and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)
                              and isinstance(call.args[1], ast.Call) and ast.unparse(call.args[1].func) == "Path(__file__).with_name"
                              and len(call.args[1].args) == 1 and not call.args[1].keywords
                              and isinstance(call.args[1].args[0], ast.Constant)
                              and isinstance(call.args[1].args[0].value, str)
                              and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*\.py", call.args[1].args[0].value) is not None)
            else:
                module_ok &= same(node, "gate = importlib.util.module_from_spec(SPEC)")
        elif same(node, "SPEC.loader.exec_module(gate)"):
            pass
        elif same(node, "if __name__ == '__main__':\n unittest.main()"):
            pass
        else:
            module_ok = False
    required = {"import importlib.util", "import hashlib", "import json", "from pathlib import Path", "import tempfile",
                "import unittest", "from unittest.mock import patch"}
    if not module_ok or not required <= imported:
        return set()
    selected = set()
    for cls in classes:
        if (cls.decorator_list or cls.keywords or len(cls.bases) != 1
                or ast.unparse(cls.bases[0]) != "unittest.TestCase"
                or any(not isinstance(n, ast.FunctionDef) for n in cls.body)):
            continue
        methods = {n.name: n for n in cls.body}
        if (len(methods) != len(cls.body) or not {"setUp", "write", "pin"} <= methods.keys()
                or any(n.name.startswith("__") or n.name in {"run", "tearDown", "setUpClass", "tearDownClass"}
                       or n.name.startswith("assert") or n.decorator_list for n in cls.body)):
            continue
        if not body_same(methods["setUp"], '''def setUp(self):
 self.temp = tempfile.TemporaryDirectory()
 self.addCleanup(self.temp.cleanup)
 self.root = Path(self.temp.name)
 self.root_patch = patch.object(gate, "PROJECT_ROOT", self.root)
 self.root_patch.start()
 self.addCleanup(self.root_patch.stop)
'''):
            continue
        if not body_same(methods["write"], '''def write(self, name, value):
 path = self.root / name
 path.parent.mkdir(parents=True, exist_ok=True)
 path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
 return path
''') or not body_same(methods["pin"], '''def pin(self, path):
 raw = path.read_bytes()
 return {"path": path.relative_to(self.root).as_posix(), "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
'''):
            continue
        # Class-wide lifecycle changes can invalidate a later test's writer or
        # parser even when the candidate method itself contains no assignment.
        class_safe = True
        for method in cls.body:
            parents = {id(child): parent for parent in ast.walk(method) for child in ast.iter_child_nodes(parent)}
            for node in ast.walk(method):
                parent = parents.get(id(node))
                if (_capture_name(node, ast=ast) in protected | builtins | {"self"}
                        or isinstance(node, (ast.Global, ast.Nonlocal))
                        or isinstance(node, ast.Attribute) and node.attr.startswith("__")
                        or isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)) and node.id in protected | builtins
                        or isinstance(node, ast.arg) and node.arg in protected | builtins
                        or isinstance(node, ast.FunctionDef) and node.name in protected | builtins):
                    class_safe = False
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    bound = {a.asname or a.name.split(".")[0] for a in node.names}
                    if bound & (protected | builtins):
                        class_safe = False
                if isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    base = node
                    while isinstance(base, (ast.Attribute, ast.Subscript)):
                        base = base.value
                    if isinstance(base, ast.Name) and (base.id in protected or base.id == "self" and method.name != "setUp"):
                        class_safe = False
                if (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load)
                        and isinstance(node.value, ast.Name) and node.value.id in protected
                        and not (isinstance(parent, ast.Call) and parent.func is node)):
                    class_safe = False
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    if node.id == "self" and not isinstance(parent, ast.Attribute):
                        class_safe = False
                    if node.id in protected - {"Path", "gate"} and not isinstance(parent, ast.Attribute):
                        class_safe = False
                    if node.id == "Path" and not (isinstance(parent, ast.Call) and parent.func is node):
                        class_safe = False
                    if node.id == "gate" and not (isinstance(parent, ast.Attribute)
                                                  or isinstance(parent, ast.Call) and ast.unparse(parent.func) == "patch.object"):
                        class_safe = False
                if own(node) and node.attr in methods and not (isinstance(parent, ast.Call) and parent.func is node):
                    class_safe = False
                if own(node, "root") and isinstance(parent, (ast.Assign, ast.AnnAssign, ast.NamedExpr, ast.Tuple, ast.List, ast.Dict)):
                    # No alias of the patched root can acquire extra operations.
                    if not (method.name == "setUp" and isinstance(node.ctx, ast.Store)):
                        class_safe = False
        if not class_safe:
            continue
        library_calls = {"json.dumps", "hashlib.sha256", "zipfile.ZipFile", "tarfile.open", "tarfile.TarInfo", "io.BytesIO"}
        data_methods = {"encode", "decode", "replace", "items", "relative_to", "as_posix", "read_bytes", "read_text",
                        "write_bytes", "write_text", "mkdir", "unlink", "symlink_to", "stat", "open", "writestr",
                        "addfile", "rsplit", "removeprefix", "split", "hexdigest"}
        assertions = {"assertEqual", "assertTrue", "assertFalse", "subTest"}
        def closed(scope, trail=(), outer=frozenset()):
            if scope.name in trail:
                return False
            nested = {n.name: n for n in ast.walk(scope) if isinstance(n, ast.FunctionDef) and n is not scope}
            local = {n.id for n in ast.walk(scope) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            local.update(a.arg for n in ast.walk(scope) if isinstance(n, ast.arguments) for a in n.args)
            local.update(nested)
            local.update(outer)
            if _scope_captures(scope, ast=ast) & nested.keys():
                return False
            for node in ast.walk(scope):
                if isinstance(node, (ast.NamedExpr, ast.AnnAssign, ast.AsyncFunctionDef, ast.Await, ast.Yield, ast.YieldFrom,
                                     ast.Lambda, ast.Global, ast.Nonlocal, ast.Import, ast.ImportFrom, ast.ClassDef, ast.Delete)):
                    return False
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id in nested:
                    return False
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in local | builtins | protected | {"self"}:
                    return False
                if not isinstance(node, ast.Call):
                    continue
                spelling = ast.unparse(node.func)
                if isinstance(node.func, ast.Name):
                    if node.func.id in builtins:
                        continue
                    if node.func.id in nested and closed(nested[node.func.id], trail + (scope.name,), local):
                        continue
                    return False
                if not isinstance(node.func, ast.Attribute):
                    return False
                if own(node.func):
                    if node.func.attr in assertions:
                        continue
                    helper = methods.get(node.func.attr)
                    if helper and helper.name in {"write", "pin"}:
                        continue
                    if helper and closed(helper, trail + (scope.name,)):
                        continue
                    return False
                if spelling in library_calls:
                    continue
                if spelling == "patch.object":
                    if (len(node.args) == 3 and not node.keywords and isinstance(node.args[0], ast.Name)
                            and node.args[0].id == "gate" and isinstance(node.args[1], ast.Constant)
                            and node.args[1].value == "HISTORY_ROOTS"):
                        continue
                    return False
                if isinstance(node.func.value, ast.Name) and node.func.value.id == "gate":
                    if ((node.func.attr.endswith("_filename_roles") or node.func.attr == "_retained_package_roles")
                            and node.args and own(node.args[0], "root") and not node.keywords):
                        continue
                    return False
                if node.func.attr not in data_methods:
                    return False
                receiver = node.func.value
                while isinstance(receiver, (ast.Attribute, ast.Subscript)):
                    receiver = receiver.value
                if isinstance(receiver, ast.Name) and receiver.id in protected | builtins | {"self"}:
                    # Library/checker namespaces have only the exact interfaces
                    # above; a current runtime object's similarly named open/
                    # write method is not a fixture writer.
                    return False
                if own(node.func.value, "root") or own(node.func.value, "temp") or own(node.func.value, "root_patch"):
                    return False
            return True
        for method in cls.body:
            if not method.name.startswith("test_") or not closed(method):
                continue
            calls = [n for n in ast.walk(method) if isinstance(n, ast.Call)]
            if not any(isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                       and n.func.value.id == "gate" and (n.func.attr.endswith("_filename_roles")
                                                          or n.func.attr == "_retained_package_roles") for n in calls):
                continue
            assignments = {}
            for node in ast.walk(method):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        for name in ast.walk(target):
                            if isinstance(name, ast.Name):
                                assignments.setdefault(name.id, []).append(node.value)
            for name in _scope_captures(method, ast=ast):
                assignments.pop(name, None)
            seeds = []
            for call in calls:
                if (isinstance(call.func, ast.Attribute) and
                        (own(call.func) and call.func.attr in methods and call.func.attr not in assertions
                         or isinstance(call.func.value, ast.Name) and call.func.value.id == "gate"
                         or call.func.attr in {"writestr", "addfile"})):
                    seeds.extend(call.args)
            pending, seen = list(seeds), set()
            while pending:
                node = pending.pop()
                if id(node) in seen:
                    continue
                seen.add(id(node))
                if (isinstance(node, ast.Constant) and isinstance(node.value, str) and _git_observed_path(node.value)
                        and re.fullmatch(r"[A-Za-z0-9_.@+-]+(?:/[A-Za-z0-9_.@+-]+)+", node.value)):
                    selected.add(node)
                if isinstance(node, ast.Name):
                    pending.extend(assignments.get(node.id, []))
                pending.extend(ast.iter_child_nodes(node))
    return selected


def _python_fixture_view(
        lines: list[str], *, _rejected_snapshot_arguments, _rejected_scan_arguments,
        _repository_parser_fixture_arguments, _python_fixture_bindings_intact,
        _git_observed_path, ast=ast) -> list[str]:
    """Separate literal files written inside a temporary unittest repository.

    Only constants flowing to the verified local writer, and assertions naming
    those same fixture paths, are observation data. Other calls and executable
    configuration inside the test retain the ordinary scan.
    """
    text = "\n".join(lines)
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return lines
    selected = (_rejected_snapshot_arguments(tree) | _rejected_scan_arguments(tree)
                | _repository_parser_fixture_arguments(tree))
    legacy_bindings_intact = _python_fixture_bindings_intact(tree)
    def self_call(node, name=None):
        return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "self"
                and (name is None or node.func.attr == name))
    def relative(value):
        return isinstance(value, str) and _git_observed_path(value)
    for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
        if not legacy_bindings_intact:
            continue
        if not any(isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name)
                   and b.value.id == "unittest" and b.attr == "TestCase" for b in cls.bases):
            continue
        methods = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
        if (any(name.startswith("__") or name in {"tearDown", "setUpClass", "tearDownClass", "run"}
                or name.startswith("assert") for name in methods)
                or any(isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del)) and n.attr in methods
                       or isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in {"setattr", "delattr"}
                       for n in ast.walk(tree))):
            continue
        setup, writer = methods.get("setUp"), methods.get("put")
        if setup is None:
            continue
        def own_store(node, name):
            return (isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del))
                    and isinstance(node.value, ast.Name) and node.value.id == "self"
                    and node.attr == name)
        def dynamic_self_mutation(node):
            # A visible dynamic write invalidates the verified writer/root
            # identity just as an ordinary attribute assignment does.
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"setattr", "delattr"}:
                return bool(node.args and isinstance(node.args[0], ast.Name) and node.args[0].id == "self")
            if isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)):
                return bool(isinstance(node.value, ast.Attribute) and node.value.attr == "__dict__"
                            and isinstance(node.value.value, ast.Name) and node.value.value.id == "self")
            return False
        def temporary_root(node):
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
                return (temporary_root(node.left) and isinstance(node.right, ast.Constant)
                        and relative(node.right.value))
            return ast.dump(node, include_attributes=False) == ast.dump(
                ast.parse("Path(self.tmp.name)", mode="eval").body, include_attributes=False)
        def changes_data_binding(method):
            return any(isinstance(n, ast.Call) and ast.unparse(n.func) == "patch.object"
                       and n.args and isinstance(n.args[0], ast.Name)
                       and n.args[0].id in {"Path", "json", "hashlib", "tempfile", "unittest"}
                       for n in ast.walk(method))
        # A literal destination under a proven TemporaryDirectory is itself a
        # fixture identity. This does not mask the file's contents, subprocess
        # calls, or a path constructed from a runtime/unknown root.
        temp_assignments = [(n.targets[0].attr, n) for n in ast.walk(setup)
                            if isinstance(n, ast.Assign) and len(n.targets) == 1
                            and isinstance(n.targets[0], ast.Attribute)
                            and isinstance(n.targets[0].value, ast.Name) and n.targets[0].value.id == "self"
                            and ast.dump(n.value, include_attributes=False) == ast.dump(
                                ast.parse("tempfile.TemporaryDirectory()", mode="eval").body, include_attributes=False)]
        direct_roots = [n for n in ast.walk(setup) if isinstance(n, ast.Assign)
                        and len(n.targets) == 1 and own_store(n.targets[0], "root")]
        if len(temp_assignments) == 1 and len(direct_roots) == 1:
            temp_name = temp_assignments[0][0]
            expected_root = ast.parse("Path(self." + temp_name + ".name)", mode="eval").body
            valid_root = (ast.dump(direct_roots[0].value, include_attributes=False)
                          == ast.dump(expected_root, include_attributes=False)
                          and sum(own_store(n, "root") or own_store(n, temp_name) for n in ast.walk(setup)) == 2
                          and not any(dynamic_self_mutation(n) for n in ast.walk(setup)))
            def fixture_destination(node):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self" and node.attr == "root":
                    return []
                if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
                        and isinstance(node.right, ast.Constant) and relative(node.right.value)):
                    prefix = fixture_destination(node.left)
                    return None if prefix is None else prefix + [node.right]
                return None
            if valid_root:
                for method in methods.values():
                    if (not method.name.startswith("test_") or changes_data_binding(method)
                            or any(own_store(n, "root") or own_store(n, temp_name) or dynamic_self_mutation(n)
                                   for n in ast.walk(method))):
                        continue
                    # A destination later passed to an executor is an active
                    # program coordinate. Do not borrow its earlier write as a
                    # fixture role, including through str()/local aliases.
                    data_names = {"str", "repr", "len", "set", "list", "tuple", "any", "all", "isinstance", "bytes"}
                    data_attrs = {"write_text", "write_bytes", "read_text", "read_bytes", "mkdir", "relative_to",
                                  "as_posix", "encode", "decode", "items", "replace", "startswith", "endswith", "stat", "hexdigest", "unlink", "with_name"}
                    local_values = {}
                    for assignment in (n for n in ast.walk(method) if isinstance(n, ast.Assign)):
                        for target in assignment.targets:
                            if isinstance(target, ast.Name):
                                local_values[target.id] = assignment.value
                            elif isinstance(target, (ast.Tuple, ast.List)):
                                for member in target.elts:
                                    if isinstance(member, ast.Name):
                                        local_values[member.id] = assignment.value
                    captured = _scope_captures(method, ast=ast)
                    for name in captured:
                        local_values.pop(name, None)
                    root_values = {n.targets[0].attr: n.value for n in ast.walk(setup) if isinstance(n, ast.Assign)
                                   and len(n.targets) == 1 and isinstance(n.targets[0], ast.Attribute)
                                   and isinstance(n.targets[0].value, ast.Name) and n.targets[0].value.id == "self"}
                    parser_imported = any(isinstance(n, ast.ImportFrom) and n.module == "frozen_sources" and n.level == 0
                                          and any(a.name == "historical_artifact_bindings" and a.asname is None for a in n.names)
                                          for n in tree.body)
                    local_functions = {n.name: n for n in ast.walk(method) if isinstance(n, ast.FunctionDef)
                                       and n is not method and n.name not in captured}
                    def parser_wrapper(candidate):
                        if candidate is None or candidate.decorator_list or len(candidate.body) != 1:
                            return False
                        returned = candidate.body[0]
                        return (isinstance(returned, ast.Return) and isinstance(returned.value, ast.Call)
                                and isinstance(returned.value.func, ast.Name)
                                and returned.value.func.id == "historical_artifact_bindings" and parser_imported
                                and returned.value.args and isinstance(returned.value.args[0], ast.Attribute)
                                and isinstance(returned.value.args[0].value, ast.Name)
                                and returned.value.args[0].value.id == "self" and returned.value.args[0].attr == "root"
                                and not any(isinstance(n, ast.Call) and n is not returned.value for n in ast.walk(returned)))
                    def data_helper(name):
                        candidate = methods.get(name)
                        if parser_wrapper(candidate):
                            return True
                        if candidate is None:
                            return False
                        expected = ast.parse('''def authorize(self, path):
 payload = json.loads(self.authority.read_text())
 payload[path.relative_to(self.root).as_posix()] = {
  'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
 self.authority.write_text(json.dumps(payload))
''').body[0]
                        return (not candidate.decorator_list and ast.dump(candidate.args, include_attributes=False)
                                == ast.dump(expected.args, include_attributes=False)
                                and ast.dump(ast.Module(body=candidate.body, type_ignores=[]), include_attributes=False)
                                == ast.dump(ast.Module(body=expected.body, type_ignores=[]), include_attributes=False))
                    def data_receiver(node, seen=()):
                        if fixture_destination(node) is not None:
                            return True
                        if isinstance(node, (ast.Constant, ast.Dict, ast.List, ast.Tuple, ast.Set)):
                            return True
                        if isinstance(node, ast.Name) and node.id in local_values and node.id not in seen:
                            return data_receiver(local_values[node.id], seen + (node.id,))
                        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self"
                                and node.attr in root_values and "self." + node.attr not in seen):
                            return data_receiver(root_values[node.attr], seen + ("self." + node.attr,))
                        if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
                                and (isinstance(node.right, ast.Constant) and relative(node.right.value)
                                     or isinstance(node.right, ast.Attribute) and node.right.attr == "name"
                                     and data_receiver(node.right.value, seen))):
                            return data_receiver(node.left, seen)
                        if isinstance(node, ast.Attribute) and node.attr in {"parent", "name", "suffix", "stem"}:
                            return data_receiver(node.value, seen)
                        if isinstance(node, ast.Subscript):
                            return data_receiver(node.value, seen)
                        if isinstance(node, ast.Call):
                            if (isinstance(node.func, ast.Attribute) and node.func.attr in data_attrs
                                    and data_receiver(node.func.value, seen)):
                                return True
                            return (ast.unparse(node.func) in {"json.dumps", "hashlib.sha256"}
                                    or isinstance(node.func, ast.Name) and parser_wrapper(local_functions.get(node.func.id)))
                        return False
                    def data_call(node):
                        if isinstance(node.func, ast.Name):
                            return (node.func.id in data_names or parser_wrapper(local_functions.get(node.func.id))
                                    or node.func.id == "historical_artifact_bindings" and parser_imported)
                        if not isinstance(node.func, ast.Attribute):
                            return False
                        if self_call(node) and (node.func.attr in {"assertEqual", "assertTrue", "assertFalse", "assertIn", "assertNotIn", "subTest"}
                                                or data_helper(node.func.attr)):
                            return True
                        return (ast.unparse(node.func) in {"json.dumps", "hashlib.sha256"}
                                or node.func.attr in data_attrs and data_receiver(node.func.value))
                    if (any(isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)) and n.id in data_names
                            for n in ast.walk(method))
                            or any(isinstance(n, ast.Call) and not data_call(n) for n in ast.walk(method))):
                        continue
                    assigned = {}
                    for node in ast.walk(method):
                        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                            assigned[node.id] = assigned.get(node.id, 0) + 1
                    for capture in captured:
                        assigned[capture] = assigned.get(capture, 0) + 1
                    for node in ast.walk(method):
                        if (not isinstance(node, ast.Assign) or len(node.targets) != 1
                                or not isinstance(node.targets[0], ast.Name)
                                or assigned.get(node.targets[0].id) != 1):
                            continue
                        destination = fixture_destination(node.value)
                        if destination and any(isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                                and isinstance(call.func.value, ast.Name) and call.func.value.id == node.targets[0].id
                                and call.func.attr in {"write_text", "write_bytes"} for call in ast.walk(method)):
                            selected.update(destination)
        if writer is None:
            continue
        tmp_sets = [n for n in ast.walk(setup) if isinstance(n, ast.Assign)
                    and len(n.targets) == 1 and own_store(n.targets[0], "tmp")]
        root_sets = [n for n in ast.walk(setup) if isinstance(n, ast.Assign)
                     and len(n.targets) == 1 and own_store(n.targets[0], "root")]
        if (len(tmp_sets) != 1 or len(root_sets) != 1
                or ast.dump(tmp_sets[0].value, include_attributes=False) != ast.dump(
                    ast.parse("tempfile.TemporaryDirectory()", mode="eval").body,
                    include_attributes=False)
                or not temporary_root(root_sets[0].value)
                or any(own_store(n, "put") or dynamic_self_mutation(n) for n in ast.walk(setup))
                or sum(own_store(n, "root") or own_store(n, "tmp")
                       for n in ast.walk(setup)) != 2):
            continue
        expected_writer = ast.parse(
            "def put(self, path, value):\n"
            " p = self.root / path\n p.parent.mkdir(parents=True, exist_ok=True)\n"
            " p.write_text(value)\n return p\n").body[0]
        # Parameter annotations/defaults do not change this writer's data flow.
        if (len(writer.args.args) != 3
                or [a.arg for a in writer.args.args] != ["self", "path", "value"]
                or ast.dump(ast.Module(body=writer.body, type_ignores=[]), include_attributes=False)
                != ast.dump(ast.Module(body=expected_writer.body, type_ignores=[]), include_attributes=False)):
            continue
        for method in methods.values():
            if not method.name.startswith("test_"):
                continue
            if changes_data_binding(method):
                continue
            if any(own_store(n, "root") or own_store(n, "tmp") or own_store(n, "put") or dynamic_self_mutation(n)
                   for n in ast.walk(method)):
                continue
            assignments = {}
            repeated = set()
            for node in ast.walk(method):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            if target.id in assignments:
                                repeated.add(target.id)
                            assignments[target.id] = node.value
            repeated.update(_scope_captures(method, ast=ast))
            loops = {n.target.id: n.iter for n in ast.walk(method)
                     if isinstance(n, ast.For) and isinstance(n.target, ast.Name)}
            parents = {id(child): node for node in ast.walk(method) for child in ast.iter_child_nodes(node)}
            def comprehension_scope(node, name):
                ancestor = parents.get(id(node))
                while ancestor is not None and ancestor is not method:
                    if isinstance(ancestor, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                        targets = {target.id for gen in ancestor.generators
                                   for target in ast.walk(gen.target) if isinstance(target, ast.Name)}
                        if (name in targets and not any(n is node for n in ast.walk(ancestor.generators[0].iter))):
                            return id(ancestor)
                    ancestor = parents.get(id(ancestor))
                return None
            def literals(node, seen=()):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    return [node]
                if isinstance(node, (ast.List, ast.Tuple)):
                    return [c for e in node.elts for c in literals(e, seen)]
                if isinstance(node, ast.Name) and node.id not in seen:
                    if node.id in repeated:
                        return []
                    # A named literal used as an actual command/input elsewhere
                    # cannot borrow the temporary writer's fixture role.
                    for use in ast.walk(method):
                        if not isinstance(use, ast.Name) or not isinstance(use.ctx, ast.Load) or use.id != node.id:
                            continue
                        if comprehension_scope(use, node.id) != comprehension_scope(node, node.id):
                            continue  # Comprehension targets have their own Python binding.
                        parent = parents.get(id(use))
                        if isinstance(parent, ast.For) and parent.iter is use and isinstance(parent.target, ast.Name):
                            continue  # Its target is independently checked by this same traversal.
                        permitted = False
                        while parent is not None and parent is not method:
                            if isinstance(parent, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Return)):
                                break  # Alias and string dispatch are not proven fixture-only flows.
                            if isinstance(parent, ast.Call):
                                if self_call(parent, "put") or (self_call(parent) and parent.func.attr.startswith("assert")):
                                    permitted = True
                                    break
                                if not (isinstance(parent.func, ast.Name) and parent.func.id in {"set", "list", "tuple"}):
                                    break
                            parent = parents.get(id(parent))
                        if not permitted:
                            return []
                    value = assignments.get(node.id, loops.get(node.id))
                    return literals(value, seen + (node.id,)) if value is not None else []
                return []
            def destination_literals(node, seen=()):
                """Resolve a writer destination without masking its other uses.

                A fixture's text remains data even when its destination name is
                also used by a test's inventory/read assertions. Such other uses
                must independently pass the regular scan.
                """
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    return [node]
                if isinstance(node, (ast.List, ast.Tuple)):
                    return [c for e in node.elts for c in destination_literals(e, seen)]
                if isinstance(node, ast.Name) and node.id not in seen and node.id not in repeated:
                    value = assignments.get(node.id, loops.get(node.id))
                    return destination_literals(value, seen + (node.id,)) if value is not None else []
                return []
            targets = set()
            for call in (n for n in ast.walk(method) if self_call(n, "put") and n.args):
                paths = literals(call.args[0])
                destinations = destination_literals(call.args[0])
                if not destinations or not all(relative(p.value) for p in destinations):
                    continue
                targets.update(p.value for p in destinations)
                selected.update(paths)
                if len(call.args) > 1:
                    selected.update(literals(call.args[1]))
            for call in (n for n in ast.walk(method) if self_call(n) and n.func.attr.startswith("assert")):
                for literal in (n for n in ast.walk(call) if isinstance(n, ast.Constant)
                                and isinstance(n.value, str) and n.value in targets):
                    parent = parents.get(id(literal))
                    while parent is not None and parent is not call:
                        if isinstance(parent, ast.Call) and not (
                                isinstance(parent.func, ast.Name) and parent.func.id in {"set", "list", "tuple"}):
                            break
                        parent = parents.get(id(parent))
                    if parent is call:
                        selected.add(literal)
    if not selected:
        return lines
    raw_lines = text.splitlines(keepends=True)
    offsets, cursor = [], 0
    for line in raw_lines:
        offsets.append(cursor);cursor += len(line)
    def location(line, column):
        return offsets[line - 1] + len(raw_lines[line - 1].encode("utf-8")[:column].decode("utf-8"))
    for node in sorted(selected, key=lambda n: (n.lineno, n.col_offset), reverse=True):
        start = location(node.lineno, node.col_offset)
        stop = location(node.end_lineno, node.end_col_offset)
        text = text[:start] + "".join("\n" if c == "\n" else " " for c in text[start:stop]) + text[stop:]
    return text.split("\n")
