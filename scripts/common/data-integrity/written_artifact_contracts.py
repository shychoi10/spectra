#!/usr/bin/env python3
"""written_artifact_contracts.py — read fixed output names from verified producers.

Spec: docs/common/standards/record_keeping_standard.md §2.
Cycle: preservation checks distinguish a producer contract from a string mention.
LLM 호출: 0건. AST interpretation does not import or execute inspected source.

This limited interpreter follows reachable local functions, pathlib
paths and argparse Path arguments. Unknown objects, imports and dynamic filenames
provide no output contract. Callers must independently verify producer bytes and
distinguish external byte bindings from compatible-output roles before historical
classification.
"""
from __future__ import annotations

import ast
from pathlib import PurePosixPath


UNKNOWN = ("unknown", None)


def written_names(source: str, *, identities: dict | None = None,
                  modules: dict[str, str] | None = None,
                  references: dict | None = None,
                  templates: dict | None = None) -> set[str]:
    """Return fixed basenames used by reachable, statically proven file writes."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return set()
    # Reflection can replace Path methods or local writers without a normal
    # binding assignment. This limited interpreter makes no claim in that case.
    if any(isinstance(n, ast.Name) and n.id in
           {"setattr", "delattr", "globals", "locals", "vars", "exec", "eval", "__import__", "__builtins__"}
           for n in ast.walk(tree)):
        return set()
    interpreted_attributes = {"Path", "ArgumentParser", "parse_args", "add_argument",
                              "write_text", "write_bytes", "open", "parent", "parents", "name",
                              "resolve", "absolute", "expanduser", "with_name", "__truediv__",
                              "sha256", "hexdigest", "read_bytes", "stat", "dump", "dumps", "loads", "copyfile"}
    if any(isinstance(n, ast.Attribute)
           and (n.attr in {"__dict__", "__setattr__", "__getattribute__", "__code__", "__defaults__", "__kwdefaults__"}
                or isinstance(n.ctx, (ast.Store, ast.Del)) and n.attr in interpreted_attributes)
           for n in ast.walk(tree)):
        return set()
    found: set[str] = set()
    active: set[int] = set()
    global_env = {"__name__": ("string", "__main__"), "__file__": ("producer_file", None),
                  "open": ("builtin_open", None), "next": ("builtin_next", None),
                  "iter": ("builtin_iter", None), "zip": ("builtin_zip", None), "len": ("builtin_len", None),
                  "any": ("builtin_any", None), "str": ("builtin_str", None)}
    imported_modules = {}
    invalid_mappings = set()
    invalid_sequences = set()
    invalidated_containers = []
    written_paths = set()
    payload_events = []
    target_versions = {}

    def path_identity(value):
        return value[2] if value[0] == "path" and len(value) > 2 else None

    def parent_identity(key):
        return (key[0], key[1][:-1]) if key and key[1] else (("parent", key), ()) if key else None

    def invalidate_mapping(value):
        if value[0] == "mapping":
            if id(value) not in invalid_mappings:
                invalidated_containers.append(value)
            invalid_mappings.add(id(value))
            for _, child in value[1]:
                invalidate_mapping(child)
        elif value[0] == "sequence":
            if id(value) not in invalid_sequences:
                invalidated_containers.append(value)
            invalid_sequences.add(id(value))
            for child in value[1]:
                invalidate_mapping(child)
        elif value[0] == "zip_iterator":
            value[1]["valid"] = False
            for sequence in value[1]["sources"]:
                invalidate_mapping(sequence)
        elif value[0] == "readonly_generator":
            invalidate_mapping(value[1])
        elif value[0] == "container_method":
            invalidate_mapping(value[1][0])
        elif value[0] in {"digest_state", "write_stream"}:
            value[1]["valid"] = False
        elif value[0] in {"arguments", "parser"}:
            value[1]["valid"] = False

    def import_module(name):
        if not modules or name not in modules:
            return UNKNOWN
        if name not in imported_modules:
            imported_modules[name] = UNKNOWN
            try:
                module_tree = ast.parse(modules[name])
            except (SyntaxError, ValueError):
                return UNKNOWN
            if any(isinstance(n, ast.Name) and n.id in
                   {"setattr", "delattr", "globals", "locals", "vars", "exec", "eval", "__import__", "__builtins__"}
                   or isinstance(n, ast.Attribute) and
                   (n.attr in {"__dict__", "__setattr__", "__getattribute__", "__code__", "__defaults__", "__kwdefaults__"}
                    or isinstance(n.ctx, (ast.Store, ast.Del)) and n.attr in interpreted_attributes)
                   for n in ast.walk(module_tree)):
                return UNKNOWN
            # A verified helper can derive its output root from its own file.
            # Keep that path distinct from the caller's producer_file: hashing
            # the helper must never authenticate the caller's source bytes.
            env = {"__name__": ("string", name), "__file__": ("path", None, (("module", name), ())),
                   "open": ("builtin_open", None), "next": ("builtin_next", None),
                   "iter": ("builtin_iter", None), "zip": ("builtin_zip", None), "len": ("builtin_len", None),
                   "any": ("builtin_any", None), "str": ("builtin_str", None)}
            statements(module_tree.body, env)
            imported_modules[name] = ("module", env)
        return imported_modules[name]

    def streaming_digest(fun, local):
        # Exact standard SHA256 streaming loop. No aliases, extra branches or
        # calls are accepted; the supplied file must be this producer's file.
        if len(fun.body) != 3:
            return UNKNOWN
        seed, context, result = fun.body
        if not (isinstance(seed, ast.Assign) and len(seed.targets) == 1
                and isinstance(seed.targets[0], ast.Name) and isinstance(seed.value, ast.Call)
                and evaluate(seed.value.func, local)[0] == "sha256_constructor"
                and not seed.value.args and not seed.value.keywords
                and isinstance(context, ast.With) and len(context.items) == 1
                and len(context.body) == 1 and isinstance(context.body[0], ast.For)):
            return UNKNOWN
        item, loop = context.items[0], context.body[0]
        call = item.context_expr
        if not (isinstance(item.optional_vars, ast.Name) and isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute) and call.func.attr == "open"
                and evaluate(call.func.value, local)[0] == "producer_path"
                and len(call.args) == 1 and isinstance(call.args[0], ast.Constant)
                and call.args[0].value == "rb" and not call.keywords
                and isinstance(loop.target, ast.Name) and not loop.orelse
                and isinstance(loop.iter, ast.Call) and evaluate(loop.iter.func, local)[0] == "builtin_iter"
                and len(loop.iter.args) == 2 and not loop.iter.keywords
                and isinstance(loop.iter.args[0], ast.Lambda)
                and isinstance(loop.iter.args[1], ast.Constant) and loop.iter.args[1].value == b""
                and len(loop.body) == 1 and isinstance(loop.body[0], ast.Expr)):
            return UNKNOWN
        reader = loop.iter.args[0]
        temporary_names = {seed.targets[0].id, item.optional_vars.id, loop.target.id}
        parameters = {arg.arg for arg in [*fun.args.posonlyargs, *fun.args.args, *fun.args.kwonlyargs]}
        if len(temporary_names) != 3 or temporary_names & parameters:
            return UNKNOWN
        if (reader.args.args or reader.args.posonlyargs or reader.args.kwonlyargs
                or reader.args.vararg or reader.args.kwarg or not isinstance(reader.body, ast.Call)):
            return UNKNOWN
        read = reader.body
        update = loop.body[0].value
        if not (isinstance(read.func, ast.Attribute) and read.func.attr == "read"
                and isinstance(read.func.value, ast.Name) and read.func.value.id == item.optional_vars.id
                and len(read.args) == 1 and not read.keywords
                and all(isinstance(n, (ast.Constant, ast.BinOp, ast.Mult, ast.LShift, ast.Load)) for n in ast.walk(read.args[0]))
                and isinstance(update, ast.Call) and not update.keywords
                and isinstance(update.func, ast.Attribute) and update.func.attr == "update"
                and isinstance(update.func.value, ast.Name) and update.func.value.id == seed.targets[0].id
                and len(update.args) == 1 and isinstance(update.args[0], ast.Name)
                and update.args[0].id == loop.target.id and isinstance(result, ast.Return)
                and isinstance(result.value, ast.Call) and not result.value.args and not result.value.keywords
                and isinstance(result.value.func, ast.Attribute) and result.value.func.attr == "hexdigest"
                and isinstance(result.value.func.value, ast.Name)
                and result.value.func.value.id == seed.targets[0].id):
            return UNKNOWN
        try:
            # Only positive literal products are accepted as chunk lengths.
            def chunk_size(node):
                if isinstance(node, ast.Constant) and type(node.value) is int:
                    return node.value
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
                    return chunk_size(node.left) * chunk_size(node.right)
                if isinstance(node, ast.BinOp) and isinstance(node.op, ast.LShift):
                    shift = chunk_size(node.right)
                    if 0 <= shift <= 63:
                        return chunk_size(node.left) << shift
                raise ValueError
            if chunk_size(read.args[0]) <= 0:
                return UNKNOWN
        except ValueError:
            return UNKNOWN
        return "producer_digest", None

    def identity_fields(value, prefix=()):
        if value[0] == "producer_digest":
            return {prefix}
        if value[0] == "mapping":
            if id(value) in invalid_mappings:
                return set()
            return set().union(*(identity_fields(child, (*prefix, key))
                                 for key, child in value[1])) if value[1] else set()
        return set()

    def reference_fields(value, prefix=()):
        if value[0] in {"artifact_digest", "artifact_size"}:
            name, key = value[1]
            return {(prefix, value[0], name, key)} if (name, key) in written_paths else set()
        if value[0] == "mapping" and id(value) not in invalid_mappings:
            return set().union(*(reference_fields(child, (*prefix, key))
                                 for key, child in value[1])) if value[1] else set()
        return set()

    def record_payload(target, value, stream=None):
        name, key = target
        if isinstance(name, str) and name:
            if value[0] == "serialized":
                value = value[1]
            fields = identity_fields(value)
            refs = {(field, kind, artifact) for field, kind, artifact, artifact_key in reference_fields(value)
                    if key and parent_identity(key) == parent_identity(artifact_key)}
            def describe(item):
                kind = item[0]
                if kind == "mapping" and id(item) not in invalid_mappings:
                    return "mapping", {key: describe(child) for key, child in item[1]}
                if kind == "sequence":
                    return "sequence", (id(item), None if id(item) in invalid_sequences
                                        else tuple(describe(child) for child in item[1]))
                if kind in {"string", "integer", "boolean", "none", "producer_digest", "sequence_length"}:
                    return item
                return UNKNOWN
            payload_events.append((target, target_versions.get(target), fields, refs, stream, describe(value)))

    def emit_json(stream, value):
        stream["emissions"] += 1
        if stream["emissions"] != 1 or stream.get("closed"):
            stream["valid"] = False
        record_payload(stream["target"], value, stream)

    def merge(env, alternatives):
        for name in set(env).union(*(set(branch) for branch in alternatives)):
            values = [branch.get(name, UNKNOWN) for branch in alternatives]
            env[name] = values[0] if all(value == values[0] for value in values) else UNKNOWN

    def valid_mode(mode, archive=False):
        if mode[0] != "string" or not isinstance(mode[1], str):
            return False
        text = mode[1]
        if archive:
            return text in {"w", "w:", "w:gz", "w:bz2", "w:xz", "w|", "w|gz", "w|bz2", "w|xz",
                            "x", "x:", "x:gz", "x:bz2", "x:xz", "a", "a:"}
        return (bool(text) and not set(text) - set("rwxa+bt")
                and sum(text.count(c) for c in "rwxa") == 1
                and all(text.count(c) <= 1 for c in "+bt")
                and not ("b" in text and "t" in text))

    def write(path, mode, *, archive=False):
        if (path[0] == "path" and isinstance(path[1], str) and path[1]
                and valid_mode(mode, archive)
                and any(letter in mode[1] for letter in "wxa+")):
            found.add(path[1])
            key = path_identity(path)
            if key:
                target = (path[1], key)
                written_paths.add(target)
                target_versions[target] = target_versions.get(target, 0) + 1
            return True
        return False

    def local_bindings(nodes):
        names = set()
        for node in nodes:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
                continue
            if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                names.add(node.id)
            if isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
                names.add(node.name)
            if isinstance(node, ast.MatchMapping) and node.rest:
                names.add(node.rest)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(a.asname or a.name.split(".")[0] for a in node.names)
            names.update(local_bindings(list(ast.iter_child_nodes(node))))
        return names

    def assign(target, value, env):
        if isinstance(target, ast.Name):
            env[target.id] = value
        elif isinstance(target, ast.Attribute):
            receiver = evaluate(target.value, env)
            if receiver[0] == "module":
                receiver[1][target.attr] = UNKNOWN
            elif receiver[0] == "arguments":
                receiver[1]["destinations"].pop(target.attr, None)
        elif isinstance(target, ast.Subscript):
            invalidate_mapping(evaluate(target.value, env))
            invalidate_mapping(value)
        elif isinstance(target, (ast.Tuple, ast.List)):
            if any(isinstance(part, ast.Starred) for part in target.elts):
                invalidate_mapping(value)
            values = value[1] if (value[0] == "sequence" and id(value) not in invalid_sequences
                                  and len(value[1]) == len(target.elts)) else [UNKNOWN] * len(target.elts)
            for part, item in zip(target.elts, values):
                assign(part, item, env)

    def evaluate(node, env):
        if node is None:
            return UNKNOWN
        if isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                return "string", node.value
            if type(node.value) is bool:
                return "boolean", node.value
            if node.value is None:
                return "none", None
            if type(node.value) is int:
                return "integer", node.value
            return UNKNOWN
        if isinstance(node, (ast.Tuple, ast.List)):
            return "sequence", tuple(evaluate(item, env) for item in node.elts), "tuple" if isinstance(node, ast.Tuple) else "list"
        if isinstance(node, ast.Dict):
            # Unknown/computed keys or unpacking cannot establish a serialized
            # identity field. Duplicate keys follow Python's last-write rule.
            fields = {}
            for key, value in zip(node.keys, node.values):
                if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                    for item in env.values():
                        invalidate_mapping(item)
                    return UNKNOWN
                fields[key.value] = evaluate(value, env)
            return "mapping", tuple(fields.items())
        if isinstance(node, ast.Name):
            return env.get(node.id, UNKNOWN)
        if isinstance(node, ast.Starred):
            return evaluate(node.value, env)
        if isinstance(node, ast.NamedExpr):
            value = evaluate(node.value, env)
            assign(node.target, value, env)
            return value
        if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp)):
            if (isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp)) and len(node.generators) == 1
                    and isinstance(node.generators[0].target, ast.Name)
                    and not node.generators[0].ifs and not node.generators[0].is_async
                    and evaluate(node.generators[0].iter, env)[0] == "json_data"):
                local = dict(env)
                local[node.generators[0].target.id] = ("json_data", None)
                def json_projection(expression):
                    if isinstance(expression, ast.Name):
                        return local.get(expression.id, UNKNOWN)[0] == "json_data"
                    if isinstance(expression, ast.Subscript):
                        return (json_projection(expression.value) and isinstance(expression.slice, ast.Constant)
                                and type(expression.slice.value) in {str, int})
                    return False
                projected = (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,)
                if all(json_projection(expression) for expression in projected):
                    return "json_data", None
            # These unmodeled bodies can call a closure that mutates an aliased
            # payload without spelling its name in the comprehension. Eager
            # comprehensions execute immediately; lambdas may escape and run
            # later. No reachable mapping keeps a proven identity in that case.
            for value in env.values():
                invalidate_mapping(value)
            return UNKNOWN
        if isinstance(node, ast.Attribute):
            parent = evaluate(node.value, env)
            if parent[0] in {"mapping", "sequence"} and node.attr not in {"get", "keys", "values", "items", "copy", "count", "index", "__len__", "__contains__"}:
                invalidate_mapping(parent)
            if parent[0] in {"mapping", "sequence"}:
                return "container_method", (parent, node.attr)
            if parent[0] == "digest_state" and node.attr != "hexdigest":
                invalidate_mapping(parent)
            if parent[0] == "write_stream" and node.attr not in {"write", "flush", "close"}:
                invalidate_mapping(parent)
            if parent[0] == "module":
                return parent[1].get(node.attr, UNKNOWN)
            if parent[0] == "pathlib" and node.attr == "Path":
                return "path_constructor", None
            if parent[0] == "argparse" and node.attr == "ArgumentParser":
                return "parser_constructor", None
            if parent[0] == "hashlib" and node.attr == "sha256":
                return "sha256_constructor", None
            if parent[0] == "tarfile" and node.attr == "open":
                return "tarfile_open", None
            if parent[0] == "shutil" and node.attr == "copyfile":
                return "copyfile", None
            if parent[0] == "artifact_stat" and node.attr == "st_size":
                return "artifact_size", parent[1]
            if parent[0] == "arguments":
                kind = parent[1]["destinations"].get(node.attr) if parent[1]["valid"] else None
                if kind == "path":
                    return "path", None, (("argument", node.attr), ())
                if kind == "text":
                    return "argument_text", node.attr
            if parent[0] in {"path", "producer_path"}:
                if node.attr == "parent":
                    key = path_identity(parent) if parent[0] == "path" else (("producer",), ())
                    return "path", None, parent_identity(key)
                if node.attr == "parents":
                    return "path_parents", None
                if node.attr == "name":
                    return "string", parent[1]
            return UNKNOWN
        if isinstance(node, ast.Subscript):
            receiver = evaluate(node.value, env)
            evaluate(node.slice, env)
            if receiver[0] == "json_data":
                return "json_data", None
            if receiver[0] == "sequence" and id(receiver) not in invalid_sequences:
                if isinstance(node.slice, ast.Constant) and type(node.slice.value) is int:
                    try:
                        return receiver[1][node.slice.value]
                    except IndexError:
                        return UNKNOWN
                if isinstance(node.slice, ast.Slice):
                    bounds = [evaluate(bound, env) if bound is not None else ("none", None)
                              for bound in (node.slice.lower, node.slice.upper, node.slice.step)]
                    if all(bound[0] in {"none", "integer"} for bound in bounds) and bounds[2] != ("integer", 0):
                        return ("sequence", receiver[1][slice(*(bound[1] for bound in bounds))],
                                receiver[2] if len(receiver) > 2 else "tuple")
                invalidate_mapping(receiver)
            if (receiver[0] == "mapping" and isinstance(node.slice, ast.Constant)
                    and isinstance(node.slice.value, str) and id(receiver) not in invalid_mappings):
                return dict(receiver[1]).get(node.slice.value, UNKNOWN)
            if (receiver[0] == "mapping" and id(receiver) not in invalid_mappings
                    and receiver[1] and all(value[0] == "function" for _, value in receiver[1])):
                # A literal function dispatch can reach any of its stored
                # functions for a matching CLI choice. This establishes possible
                # writers, without claiming which branch actually executed.
                return "dispatch", tuple(value for _, value in receiver[1])
            if (receiver[0] == "path_parents" and isinstance(node.slice, ast.Constant)
                    and type(node.slice.value) is int and node.slice.value >= 0):
                return "path", None
            return UNKNOWN
        if isinstance(node, ast.GeneratorExp):
            if (len(node.generators) == 1 and not node.generators[0].is_async
                    and isinstance(node.generators[0].target, ast.Name) and not node.generators[0].ifs
                    and isinstance(node.elt, ast.Call) and not node.elt.args and not node.elt.keywords
                    and isinstance(node.elt.func, ast.Attribute) and node.elt.func.attr in {"exists", "is_file", "is_dir"}
                    and not any(isinstance(child, (ast.Call, ast.NamedExpr, ast.Lambda, ast.GeneratorExp))
                                for child in ast.walk(node.elt.func.value))):
                sequence = evaluate(node.generators[0].iter, env)
                if sequence[0] == "sequence" and id(sequence) not in invalid_sequences and len(sequence[1]) <= 128:
                    for value in sequence[1]:
                        local = dict(env)
                        local[node.generators[0].target.id] = value
                        if evaluate(node.elt.func.value, local)[0] != "path":
                            break
                    else:
                        return "readonly_generator", sequence
            for value in env.values():
                invalidate_mapping(value)
        if (isinstance(node, ast.GeneratorExp) and len(node.generators) == 1
                and isinstance(node.elt, ast.Name) and isinstance(node.generators[0].target, ast.Name)
                and node.elt.id == node.generators[0].target.id and not node.generators[0].is_async
                and evaluate(node.generators[0].iter, env)[0] == "path_parents"):
            return "path_generator", None
        if isinstance(node, ast.GeneratorExp):
            for value in env.values():
                invalidate_mapping(value)
            return UNKNOWN
        if isinstance(node, ast.BinOp):
            left, right = evaluate(node.left, env), evaluate(node.right, env)
            if (isinstance(node.op, ast.Add) and left[0] == right[0] == "sequence"
                    and id(left) not in invalid_sequences and id(right) not in invalid_sequences
                    and (left[2] if len(left) > 2 else "tuple") == (right[2] if len(right) > 2 else "tuple")):
                return "sequence", (*left[1], *right[1]), left[2] if len(left) > 2 else "tuple"
            if (isinstance(node.op, ast.Div) and left[0] == "path"
                    and right[0] == "string" and isinstance(right[1], str)):
                child = PurePosixPath(right[1])
                base = path_identity(left) or (("unknown-base", id(node.left)), ())
                key = (("literal",), child.parts) if child.is_absolute() else (base[0], (*base[1], *child.parts))
                return "path", child.name, key
            if (isinstance(node.op, ast.Add) and left[0] == right[0] == "string"
                    and isinstance(left[1], str) and isinstance(right[1], str)):
                return "string", left[1] + right[1]
            if isinstance(node.op, ast.Add):
                for serialized, padding in [(left, right), (right, left)]:
                    if (serialized[0] == "serialized" and padding[0] == "string"
                            and isinstance(padding[1], str)
                            and all(char in " \t\r\n" for char in padding[1])):
                        return serialized
            return UNKNOWN
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            value = evaluate(node.operand, env)
            return ("boolean", not value[1]) if value[0] == "boolean" else UNKNOWN
        if isinstance(node, ast.BoolOp):
            for child in node.values:
                value = evaluate(child, env)
                if value[0] == "boolean" and ((isinstance(node.op, ast.And) and not value[1])
                                             or (isinstance(node.op, ast.Or) and value[1])):
                    return value
            return UNKNOWN
        if isinstance(node, ast.IfExp):
            condition = evaluate(node.test, env)
            if condition[0] == "boolean":
                return evaluate(node.body if condition[1] else node.orelse, env)
            left, right = evaluate(node.body, dict(env)), evaluate(node.orelse, dict(env))
            return left if left == right else UNKNOWN
        if isinstance(node, ast.Compare) and len(node.ops) == len(node.comparators) == 1:
            left, right = evaluate(node.left, env), evaluate(node.comparators[0], env)
            if left[0] == right[0] == "string" and None not in (left[1], right[1]):
                if isinstance(node.ops[0], ast.Eq):
                    return "boolean", left == right
                if isinstance(node.ops[0], ast.NotEq):
                    return "boolean", left != right
            return UNKNOWN
        if isinstance(node, ast.Call):
            function = evaluate(node.func, env)
            args = [evaluate(arg, env) for arg in node.args]
            keyword_values = [(kw.arg, evaluate(kw.value, env)) for kw in node.keywords]
            keywords = dict(keyword_values)
            if None in keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
                for value in (*args, *(v for _, v in keyword_values)):
                    invalidate_mapping(value)
                return UNKNOWN
            if (isinstance(node.func, ast.Attribute) and evaluate(node.func.value, env)[0] == "json"
                    and node.func.attr == "loads" and len(args) == 1 and not keywords):
                return "json_data", None
            if function[0] == "builtin_zip":
                if (all(arg[0] == "sequence" and id(arg) not in invalid_sequences for arg in args)
                        and set(keywords) <= {"strict"}
                        and keywords.get("strict", ("boolean", False))[0] == "boolean"):
                    if keywords.get("strict") == ("boolean", True) and len({len(arg[1]) for arg in args}) > 1:
                        return UNKNOWN
                    return "zip_iterator", {"sources": tuple(args), "valid": True, "consumed": False,
                                             "object": object()}
                for value in (*args, *keywords.values()):
                    invalidate_mapping(value)
                return UNKNOWN
            if function[0] == "builtin_len" and len(args) == 1 and not keywords and args[0][0] == "sequence":
                return "sequence_length", id(args[0])
            if function[0] == "builtin_any" and len(args) == 1 and not keywords and args[0][0] == "readonly_generator":
                return UNKNOWN
            if function[0] == "dispatch":
                results = []
                for selected in function[1]:
                    local = dict(env)
                    local["__selected_writer__"] = selected
                    positional = []
                    named = []
                    for i, value in enumerate(args):
                        key = "__writer_argument_" + str(i)
                        local[key] = value
                        positional.append(ast.Name(id=key, ctx=ast.Load()))
                    for i, (name, value) in enumerate(keywords.items()):
                        key = "__writer_keyword_" + str(i)
                        local[key] = value
                        named.append(ast.keyword(arg=name, value=ast.Name(id=key, ctx=ast.Load())))
                    results.append(evaluate(ast.Call(func=ast.Name(id="__selected_writer__", ctx=ast.Load()),
                                                     args=positional, keywords=named), local))
                return results[0] if results and all(v == results[0] for v in results) else UNKNOWN
            if function[0] == "path_constructor" and len(args) == 1 and not keywords:
                arg = args[0]
                if arg[0] in {"path", "producer_path"}:
                    return arg
                if arg[0] == "producer_file":
                    return "producer_path", None
                if arg[0] == "argument_text":
                    return "path", None, (("argument", arg[1]), ())
                if arg[0] == "string" and isinstance(arg[1], str):
                    path = PurePosixPath(arg[1])
                    return "path", path.name, (("literal",), path.parts)
                return UNKNOWN
            if function[0] == "sha256_constructor" and args == [("producer_bytes", None)] and not keywords:
                return "digest_state", {"valid": True, "kind": "producer_digest", "path": None, "object": object()}
            if (function[0] == "sha256_constructor" and len(args) == 1
                    and args[0][0] == "artifact_bytes" and not keywords):
                return "digest_state", {"valid": True, "kind": "artifact_digest", "path": args[0][1], "object": object()}
            if function[0] == "tarfile_open":
                allowed = {"name", "mode", "format", "tarinfo", "dereference", "ignore_zeros", "encoding", "errors",
                           "pax_headers", "debug", "copybufsize", "errorlevel", "compresslevel", "preset"}
                if (len(args) <= 2 and set(keywords) <= allowed
                        and not (args and "name" in keywords) and not (len(args) > 1 and "mode" in keywords)):
                    write(args[0] if args else keywords.get("name", UNKNOWN),
                          keywords.get("mode", args[1] if len(args) > 1 else UNKNOWN), archive=True)
                return UNKNOWN
            if function[0] == "copyfile":
                allowed = {"src", "dst", "follow_symlinks"}
                if (len(args) > 2 or set(keywords) - allowed
                        or set(("src", "dst")[:len(args)]) & keywords.keys()
                        or keywords.get("follow_symlinks", ("boolean", True))[0] != "boolean"):
                    return UNKNOWN
                source_path = args[0] if args else keywords.get("src", UNKNOWN)
                destination = args[1] if len(args) > 1 else keywords.get("dst", UNKNOWN)
                source_key = ((("argument", source_path[1]), ()) if source_path[0] == "argument_text"
                              else path_identity(source_path) if source_path[0] != "string"
                              else (("literal",), PurePosixPath(source_path[1]).parts) if source_path[1] else None)
                if (source_path[0] not in {"path", "string", "producer_file", "producer_path", "argument_text"}
                        or source_path[0] == "string" and not source_path[1]
                        or source_key is not None and source_key == path_identity(destination)):
                    return UNKNOWN
                # This records only a possible fixed copy-output name. It
                # authenticates neither the source input nor a completed copy,
                # and never invents a serialized producer identity for it.
                write(destination, ("string", "w"))
                return destination
            if function[0] == "builtin_next" and args and args[0][0] == "path_generator" and not keywords:
                return "path", None, (("root", id(node)), ())
            if function[0] == "parser_constructor":
                return "parser", {"destinations": {}, "valid": True}
            if function[0] == "builtin_open":
                allowed = {"file", "mode", "buffering", "encoding", "errors", "newline"}
                if (len(args) <= 6 and set(keywords) <= allowed
                        and not set(("file", "mode", "buffering", "encoding", "errors", "newline")[:len(args)]) & keywords.keys()):
                    write(args[0] if args else keywords.get("file", UNKNOWN),
                          keywords.get("mode", args[1] if len(args) > 1 else UNKNOWN))
                return UNKNOWN
            if function[0] == "function":
                fun, function_globals = function[1]
                def reject_function():
                    # Unsupported bodies can mutate both passed containers and
                    # captured globals. Returning unknown must discard their
                    # shared aliases before a later write is inspected.
                    for value in (*args, *keywords.values(), *env.values(), *function_globals.values()):
                        invalidate_mapping(value)
                    return UNKNOWN
                if (id(fun) in active or fun.args.vararg or fun.args.kwarg
                        or any(isinstance(n, (ast.Global, ast.Nonlocal, ast.Yield, ast.YieldFrom)) for n in ast.walk(fun))):
                    return reject_function()
                local = dict(function_globals)
                local.update(dict.fromkeys(local_bindings(fun.body), UNKNOWN))
                positional = [*fun.args.posonlyargs, *fun.args.args]
                allowed = {arg.arg for arg in fun.args.args + fun.args.kwonlyargs}
                if (len(args) > len(positional) or any(key not in allowed for key in keywords)
                        or any(arg.arg in keywords for arg in positional[:len(args)])):
                    return reject_function()
                required = positional[:len(positional) - len(fun.args.defaults)]
                if any(arg.arg not in keywords for arg in required[len(args):]):
                    return reject_function()
                if any(default is None and arg.arg not in keywords
                       for arg, default in zip(fun.args.kwonlyargs, fun.args.kw_defaults)):
                    return reject_function()
                for arg in (*positional, *fun.args.kwonlyargs):
                    local[arg.arg] = UNKNOWN
                for arg, value in zip(positional, args):
                    local[arg.arg] = value
                for key, value in keywords.items():
                    if key in {arg.arg for arg in fun.args.args + fun.args.kwonlyargs}:
                        local[key] = value
                streamed = streaming_digest(fun, local)
                if streamed[0] == "producer_digest":
                    return streamed
                active.add(id(fun))
                try:
                    result, flow = statements(fun.body, local)
                    # A single expression-return is an exact local forwarding
                    # contract. Conditional/multi-statement returns remain
                    # unknown; this is enough for direct SHA256 wrappers.
                    if (fun.body and isinstance(fun.body[-1], ast.Return) and flow == "return"
                            and all(isinstance(n, (ast.Assign, ast.AnnAssign)) for n in fun.body[:-1])):
                        return result
                    # A conditional return is not a proof that every execution
                    # returns the last literal seen. Only write effects matter.
                    return UNKNOWN
                finally:
                    active.remove(id(fun))
            if isinstance(node.func, ast.Attribute) or function[0] == "container_method":
                if function[0] == "container_method":
                    receiver, method = function[1]
                else:
                    receiver = evaluate(node.func.value, env)
                    method = node.func.attr
                if receiver[0] == "sequence" and method not in {"count", "index", "__len__", "__contains__"}:
                    invalidate_mapping(receiver)
                if receiver[0] == "mapping":
                    if id(receiver) in invalid_mappings:
                        return UNKNOWN
                    if not keywords:
                        if method == "get" and len(args) in {1, 2} and args[0][0] == "string":
                            return dict(receiver[1]).get(args[0][1], args[1] if len(args) == 2 else UNKNOWN)
                        if method == "copy" and not args:
                            return "mapping", tuple(list(receiver[1]))
                        if method == "values" and not args:
                            return "sequence", tuple(value for _, value in receiver[1])
                        if method == "items" and not args:
                            return "sequence", tuple(("sequence", (("string", key), value)) for key, value in receiver[1])
                        if method == "keys" and not args:
                            return "sequence", tuple(("string", key) for key, _ in receiver[1])
                    if method not in {"get", "keys", "values", "items", "copy", "__len__", "__contains__"}:
                        invalidate_mapping(receiver)
                    elif method not in {"__len__", "__contains__"}:
                        invalidate_mapping(receiver)
                if (receiver[0] == "digest_state" and method == "hexdigest" and not args and not keywords
                        and receiver[1]["valid"]):
                    return receiver[1]["kind"], receiver[1]["path"]
                if receiver[0] == "json":
                    safe_keywords = {"ensure_ascii", "indent", "sort_keys", "separators", "allow_nan", "skipkeys", "check_circular"}
                    if not set(keywords).issubset(safe_keywords):
                        return UNKNOWN
                    for option, value in keywords.items():
                        if option == "indent":
                            valid = value[0] in {"none", "string", "integer", "boolean"}
                        elif option == "separators":
                            valid = (value[0] == "none" or (value[0] == "sequence" and len(value[1]) == 2
                                     and all(item[0] == "string" for item in value[1])))
                        else:
                            valid = value[0] == "boolean"
                        if not valid:
                            return "invalid_serialization", None
                    if method == "dumps" and len(args) == 1:
                        return "serialized", args[0]
                    if method == "dump" and len(args) == 2 and args[1][0] == "write_stream":
                        emit_json(args[1][1], args[0])
                        return UNKNOWN
                if receiver[0] == "write_stream":
                    stream = receiver[1]
                    if method == "write" and len(args) == 1 and not keywords:
                        if args[0][0] == "serialized":
                            emit_json(stream, args[0])
                        elif not (args[0][0] == "string" and isinstance(args[0][1], str)
                                  and all(char in " \t\r\n" for char in args[0][1]) and not stream.get("closed")):
                            stream["valid"] = False
                        return UNKNOWN
                    if method in {"flush", "close"} and not args and not keywords:
                        if method == "close":
                            stream["closed"] = True
                        return UNKNOWN
                    stream["valid"] = False
                if receiver[0] == "parser":
                    if method in {"add_subparsers", "add_parser"}:
                        # Child parsers contribute Path destinations to their
                        # parent's returned namespace. Share only that registry.
                        return "parser", receiver[1]
                    if method == "add_argument":
                        flags = [value[1] for value in args if value[0] == "string" and value[1].startswith("--")]
                        positional = [value[1] for value in args if value[0] == "string" and value[1] and not value[1].startswith("-")]
                        default_dest = flags[0][2:].replace("-", "_") if flags else positional[0] if positional else None
                        dest = keywords.get("dest", ("string", default_dest))
                        kind = ("path" if keywords.get("type", UNKNOWN)[0] == "path_constructor"
                                else "text" if "type" not in keywords or keywords["type"][0] == "builtin_str"
                                else None)
                        if ("nargs" in keywords or keywords.get("action", ("string", "store")) != ("string", "store")
                                or keywords.get("default", ("none", None))[0] not in {"none", "string", "path"}):
                            kind = None
                        action = keywords.get("action", ("string", "store"))
                        if action[0] != "string" or action[1] not in {
                                "store", "store_const", "store_true", "store_false", "append", "append_const",
                                "count", "help", "version", "extend"}:
                            receiver[1]["valid"] = False
                        if dest[0] == "string" and dest[1]:
                            receiver[1]["destinations"][dest[1]] = kind
                        return UNKNOWN
                    if method == "parse_args":
                        if receiver[1]["valid"] and len(args) <= 1 and not set(keywords) - {"args"}:
                            return "arguments", {"destinations": dict(receiver[1]["destinations"]), "valid": True}
                        return UNKNOWN
                    # Methods such as set_defaults/register can change the
                    # returned namespace type. Their effects are not inferred.
                    receiver[1]["valid"] = False
                if receiver[0] in {"path", "producer_path"}:
                    if method in {"resolve", "absolute", "expanduser"}:
                        return receiver
                    if receiver[0] == "producer_path" and method == "read_bytes" and not args and not keywords:
                        return "producer_bytes", None
                    if receiver[0] == "path" and receiver[1] and not args and not keywords:
                        if method == "read_bytes":
                            return "artifact_bytes", (receiver[1], path_identity(receiver))
                        if method == "stat":
                            return "artifact_stat", (receiver[1], path_identity(receiver))
                    if method == "with_name" and len(args) == 1 and args[0][0] == "string" and not keywords:
                        parent = parent_identity(path_identity(receiver))
                        key = (parent[0], (*parent[1], args[0][1])) if parent else None
                        return "path", args[0][1], key
                    if method in {"write_text", "write_bytes"}:
                        allowed = {"encoding", "errors", "newline"} if method == "write_text" else set()
                        if (len(args) != 1 or not set(keywords) <= allowed
                                or args[0][0] == "invalid_serialization"):
                            return UNKNOWN
                        write(receiver, ("string", "w"))
                        if method == "write_text" and args and args[0][0] == "serialized":
                            record_payload((receiver[1], path_identity(receiver)), args[0])
                    elif method == "open":
                        if (len(args) > 5 or not set(keywords) <= {"mode", "buffering", "encoding", "errors", "newline"}
                                or set(("mode", "buffering", "encoding", "errors", "newline")[:len(args)]) & keywords.keys()):
                            return UNKNOWN
                        mode = keywords.get("mode", args[0] if args else UNKNOWN)
                        opened = write(receiver, mode)
                        if (receiver[0] == "path" and mode[0] == "string" and isinstance(mode[1], str)
                                and opened):
                            return "write_stream", {"target": (receiver[1], path_identity(receiver)),
                                                     "valid": bool(path_identity(receiver)) and not any(char in mode[1] for char in 'a+b'),
                                                     "emissions": 0, "closed": False, "object": object()}
            # Unmodeled callees may mutate mappings passed by reference. Their
            # aliases share the same identity, so none can retain stale fields.
            for value in (*args, *keywords.values()):
                invalidate_mapping(value)
            return UNKNOWN
        # Evaluate calls in ordinary expressions, without treating generator or
        # lambda bodies as executed merely because their objects are created.
        if not isinstance(node, (ast.Lambda, ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp)):
            for child in ast.iter_child_nodes(node):
                evaluate(child, env)
        return UNKNOWN

    def statements(nodes, env):
        for node in nodes:
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    value = (("path_constructor", None) if node.level == 0 and node.module == "pathlib" and alias.name == "Path"
                             else ("copyfile", None) if node.level == 0 and node.module == "shutil" and alias.name == "copyfile"
                             else UNKNOWN)
                    env[alias.asname or alias.name] = value
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    env[alias.asname or alias.name] = ((alias.name, None) if alias.name in {"pathlib", "argparse", "json", "hashlib", "tarfile", "shutil"}
                                                      else import_module(alias.name))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for expression in [*node.decorator_list, *node.args.defaults,
                                   *(n for n in node.args.kw_defaults if n is not None),
                                   *(a.annotation for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
                                     if a.annotation is not None),
                                   *(a.annotation for a in [node.args.vararg, node.args.kwarg]
                                     if a is not None and a.annotation is not None),
                                   *([node.returns] if node.returns is not None else [])]:
                    # Defaults and annotations execute when the definition is
                    # created and may retain an alias used by a later call.
                    # Their mutable return values are outside this interpreter.
                    invalidate_mapping(evaluate(expression, env))
                env[node.name] = ("function", (node, env)) if isinstance(node, ast.FunctionDef) and not node.decorator_list else UNKNOWN
            elif isinstance(node, ast.ClassDef):
                for value in env.values():
                    invalidate_mapping(value)
                env[node.name] = UNKNOWN
            elif isinstance(node, ast.Match):
                evaluate(node.subject, env)
                # Pattern selection is unmodeled. Captures and branch-local
                # assignments can replace constructors, imported modules or
                # writers; none retains its previous symbolic binding. The
                # same captures are function locals even before this match.
                bound = local_bindings(node.cases)
                for name in bound:
                    invalidate_mapping(env.get(name, UNKNOWN))
                    env[name] = UNKNOWN
                for case in node.cases:
                    evaluate(case.guard, env)
                for name in bound:
                    env[name] = UNKNOWN
                for value in env.values():
                    invalidate_mapping(value)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                value = evaluate(node.value, env)
                for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                    assign(target, value, env)
                    if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                        # A later mapping mutation invalidates its symbolic
                        # payload rather than retaining a stale identity field.
                        invalidate_mapping(env.get(target.value.id, UNKNOWN))
                        env[target.value.id] = UNKNOWN
            elif isinstance(node, (ast.AugAssign, ast.Delete)):
                for part in ast.walk(node):
                    if isinstance(part, ast.Name):
                        invalidate_mapping(env.get(part.id, UNKNOWN))
                        env[part.id] = UNKNOWN
            elif isinstance(node, ast.Return):
                return evaluate(node.value, env), "return"
            elif isinstance(node, ast.Raise):
                evaluate(node.exc, env)
                return UNKNOWN, "raise"
            elif isinstance(node, (ast.Break, ast.Continue)):
                return UNKNOWN, "loop"
            elif isinstance(node, ast.If):
                test = evaluate(node.test, env)
                branches = [node.body if test[1] else node.orelse] if test[0] == "boolean" else [node.body, node.orelse]
                alternatives = []
                for branch in branches:
                    branch_env = dict(env)
                    _, flow = statements(branch, branch_env)
                    if flow is None:
                        alternatives.append(branch_env)
                if not alternatives:
                    return UNKNOWN, "terminated"
                merge(env, alternatives)
            elif isinstance(node, ast.Try):
                alternatives = []
                body_env = dict(env)
                _, body_flow = statements(node.body, body_env)
                if body_flow is None:
                    _, else_flow = statements(node.orelse, body_env)
                    if else_flow is None:
                        alternatives.append(body_env)
                for handler in node.handlers:
                    branch_env = dict(env)
                    if handler.name:
                        branch_env[handler.name] = UNKNOWN
                    _, flow = statements(handler.body, branch_env)
                    if flow is None:
                        alternatives.append(branch_env)
                if alternatives:
                    merge(env, alternatives)
                value, final_flow = statements(node.finalbody, env)
                if final_flow is not None:
                    return value, final_flow
                if not alternatives:
                    return UNKNOWN, "terminated"
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
                # Unknown loop counts cannot export a newly assigned alias as
                # though every execution iterated. Constant empty loops skip it.
                alternatives = [dict(env)]
                blocks = [node.body, node.orelse]
                condition = evaluate(node.test, env) if isinstance(node, ast.While) else UNKNOWN
                if condition == ("boolean", False):
                    blocks = [node.orelse]
                if isinstance(node, (ast.For, ast.AsyncFor)):
                    iterable = evaluate(node.iter, env)
                    iteration_sources = (iterable,) if iterable[0] == "sequence" else ()
                    zip_state = None
                    if iterable[0] == "zip_iterator":
                        state = iterable[1]
                        if (state["valid"] and not state["consumed"]
                                and all(id(arg) not in invalid_sequences for arg in state["sources"])):
                            state["consumed"] = True
                            iteration_sources, zip_state = state["sources"], state
                            iterable = "sequence", tuple(("sequence", tuple(row))
                                                         for row in zip(*(arg[1] for arg in state["sources"])))
                        else:
                            iterable = UNKNOWN
                    if (isinstance(node, ast.For) and iterable[0] == "sequence"
                            and id(iterable) not in invalid_sequences and len(iterable[1]) <= 128):
                        for item in iterable[1]:
                            assign(node.target, item, env)
                            value, flow = statements(node.body, env)
                            if flow is not None:
                                # Break/continue and uncertain termination are
                                # outside this finite-loop proof; later writes
                                # acquire no contract on that path.
                                return value, flow
                            if (any(id(sequence) in invalid_sequences for sequence in iteration_sources)
                                    or zip_state is not None and not zip_state["valid"]):
                                return UNKNOWN, "terminated"
                        value, flow = statements(node.orelse, env)
                        if flow is not None:
                            return value, flow
                        continue
                    invalidate_mapping(iterable)
                    if iterable == ("sequence", ()):
                        blocks = [node.orelse]
                for block in blocks:
                    branch_env = dict(env)
                    if isinstance(node, (ast.For, ast.AsyncFor)):
                        assign(node.target, UNKNOWN, branch_env)
                    statements(block, branch_env)
                    alternatives.append(branch_env)
                merge(env, alternatives)
                # A true loop may not terminate; this interpreter does not use
                # an unproven break to establish a later writer's reachability.
                if condition == ("boolean", True):
                    return UNKNOWN, "terminated"
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                streams = []
                for item in node.items:
                    value = evaluate(item.context_expr, env)
                    if value[0] == "write_stream":
                        streams.append(value[1])
                    if isinstance(item.optional_vars, ast.Name):
                        env[item.optional_vars.id] = value
                value, flow = statements(node.body, env)
                for stream in streams:
                    stream["closed"] = True
                if flow is not None:
                    return value, flow
            else:
                evaluate(node, env)
        return UNKNOWN, None

    statements(tree.body, global_env)
    for target, version, fields, refs, stream, template in payload_events:
        if version != target_versions.get(target) or stream is not None and (not stream["valid"] or stream["emissions"] != 1):
            continue
        name, _ = target
        if identities is not None and fields:
            identities.setdefault(name, set()).update(fields)
        if references is not None and refs:
            references.setdefault(name, set()).update(refs)
        if templates is not None and fields:
            templates.setdefault(name, []).append(template)
    return found


def payload_compatible(payload, template, producer_checksum):
    """Check only producer-proven literal/type/length structure, not execution."""
    lengths, pending = {}, []

    def matches(value, description):
        kind, expected = description
        if kind == "unknown":
            return True
        if kind == "producer_digest":
            return type(value) is str and value == producer_checksum
        if kind == "mapping":
            return (type(value) is dict and set(value) == set(expected)
                    and all(matches(value[key], child) for key, child in expected.items()))
        if kind == "sequence":
            identity, children = expected
            if type(value) is not list:
                return False
            if identity in lengths and lengths[identity] != len(value):
                return False
            lengths[identity] = len(value)
            return children is None or (len(value) == len(children)
                                        and all(matches(item, child) for item, child in zip(value, children)))
        if kind == "sequence_length":
            if type(value) is not int or value < 0:
                return False
            pending.append((expected, value))
            return True
        expected_type = {"string": str, "integer": int, "boolean": bool, "none": type(None)}.get(kind)
        return expected_type is not None and type(value) is expected_type and value == expected

    return matches(payload, template) and all(lengths.get(identity) == count for identity, count in pending)


def copy_selectors(source: str, record_name: str, writer_modules: dict[str, str]):
    """Read same-output-directory copies tied to fields of an emitted record.

    Returned selectors address existing record fields, never guessed filenames.
    The caller verifies each imported writer module and producer against that
    record, then compares the selected source's size/hash with the actual copy.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    unsafe = {"setattr", "delattr", "globals", "locals", "vars", "exec", "eval", "__import__", "__builtins__"}
    if any(isinstance(n, ast.Name) and n.id in unsafe for n in ast.walk(tree)):
        return []
    mains = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main" and not n.decorator_list]
    if len(mains) != 1:
        return []
    main = mains[0]
    entries = [n for n in tree.body if isinstance(n, ast.If)
               and ast.dump(n.test) == ast.dump(ast.parse("__name__ == '__main__'", mode="eval").body)]
    if not any(any(isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                   and isinstance(n.value.func, ast.Name) and n.value.func.id == "main"
                   and not n.value.args and not n.value.keywords for n in entry.body) for entry in entries):
        return []
    if any(isinstance(n, (ast.Global, ast.Nonlocal)) for n in ast.walk(main)):
        return []
    def falls_through(statement):
        if isinstance(statement, (ast.Return, ast.Raise)):
            return False
        if isinstance(statement, ast.If):
            if isinstance(statement.test, ast.Constant) and type(statement.test.value) is bool:
                branches = [statement.body if statement.test.value else statement.orelse]
            else:
                branches = [statement.body, statement.orelse]
            return any(all(falls_through(n) for n in branch) for branch in branches)
        if isinstance(statement, (ast.With, ast.AsyncWith)):
            return all(falls_through(n) for n in statement.body)
        if isinstance(statement, ast.While) and isinstance(statement.test, ast.Constant) and statement.test.value is True:
            return False
        if isinstance(statement, ast.Try):
            if any(not falls_through(n) for n in statement.finalbody):
                return False
            normal = all(falls_through(n) for n in [*statement.body, *statement.orelse])
            handlers = any(all(falls_through(n) for n in handler.body) for handler in statement.handlers)
            return normal or handlers
        return True

    body = []
    for statement in main.body:
        body.append(statement)
        if not falls_through(statement):
            break
    assignments = {}
    stores = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            stores[n.id] = stores.get(n.id, 0) + 1
    for n in body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            assignments[n.targets[0].id] = n.value
    imported = {}
    metadata_functions = set()
    shutil_aliases = set()
    path_aliases, argparse_aliases = set(), set()
    import_counts = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                key = alias.asname or alias.name.split(".")[0]
                import_counts[key] = import_counts.get(key, 0) + 1
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module == "pathlib":
            path_aliases.update(a.asname or a.name for a in node.names if a.name == "Path")
        if isinstance(node, ast.Import):
            argparse_aliases.update(a.asname or a.name for a in node.names if a.name == "argparse")
    for n in tree.body:
        if isinstance(n, ast.Import):
            shutil_aliases.update(a.asname or a.name for a in n.names if a.name == "shutil")
        if isinstance(n, ast.ImportFrom) and n.level == 0 and n.module in writer_modules:
            for alias in n.names:
                local = alias.asname or alias.name
                if stores.get(local, 0):
                    continue
                # Test the actual byte-verified writer with a synthetic Path;
                # only its AST is interpreted, and no imported code is run.
                probe = writer_modules[n.module] + "\n" + alias.name + "(Path(" + repr(record_name) + "), None)\n"
                if record_name in written_names(probe):
                    imported[local] = n.module
                try:
                    module_tree = ast.parse(writer_modules[n.module])
                    functions = [f for f in module_tree.body if isinstance(f, ast.FunctionDef)
                                 and f.name == alias.name and not f.decorator_list]
                    if len(functions) == 1:
                        fun = functions[0]
                        returns = [r for r in ast.walk(functions[0]) if isinstance(r, ast.Return)]
                        if (len(returns) == 1 and isinstance(returns[0].value, ast.Dict)
                                and {k.value for k in returns[0].value.keys if isinstance(k, ast.Constant)}
                                == {"path", "sha256", "bytes"}):
                            args = [*fun.args.posonlyargs, *fun.args.args]
                            if len(args) != 1 or fun.args.kwonlyargs or fun.args.vararg or fun.args.kwarg:
                                continue
                            argument = args[0].arg
                            path_name = argument
                            if len(fun.body) == 2 and isinstance(fun.body[0], ast.Assign):
                                statement = fun.body[0]
                                value = statement.value
                                if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                                        and value.func.attr in {"resolve", "absolute"}
                                        and not value.args and not value.keywords):
                                    value = value.func.value
                                if not (len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name)
                                        and isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
                                        and value.func.id == "Path" and len(value.args) == 1 and not value.keywords
                                        and isinstance(value.args[0], ast.Name) and value.args[0].id == argument):
                                    continue
                                path_name = statement.targets[0].id
                            elif len(fun.body) != 1:
                                continue
                            fields = {k.value: v for k, v in zip(returns[0].value.keys, returns[0].value.values)}
                            path_expression = fields["path"]
                            size_expression = fields["bytes"]
                            if not (isinstance(path_expression, ast.Call) and isinstance(path_expression.func, ast.Name)
                                    and path_expression.func.id == "str" and len(path_expression.args) == 1
                                    and not path_expression.keywords):
                                continue
                            path_expression = path_expression.args[0]
                            if (isinstance(path_expression, ast.Call) and isinstance(path_expression.func, ast.Attribute)
                                    and path_expression.func.attr == "relative_to" and len(path_expression.args) == 1
                                    and not path_expression.keywords):
                                path_expression = path_expression.func.value
                            if not (isinstance(path_expression, ast.Name) and path_expression.id == path_name
                                    and isinstance(size_expression, ast.Attribute) and size_expression.attr == "st_size"
                                    and isinstance(size_expression.value, ast.Call) and not size_expression.value.args
                                    and not size_expression.value.keywords and isinstance(size_expression.value.func, ast.Attribute)
                                    and size_expression.value.func.attr == "stat" and isinstance(size_expression.value.func.value, ast.Name)
                                    and size_expression.value.func.value.id == path_name):
                                continue
                            if any(isinstance(n, ast.Name) and n.id == "str" and isinstance(n.ctx, (ast.Store, ast.Del))
                                   or isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name == "str"
                                   or isinstance(n, (ast.Import, ast.ImportFrom)) and any(
                                       (a.asname or a.name.split('.')[0]) == "str" for a in n.names)
                                   for n in ast.walk(module_tree)):
                                continue
                            identities = {}
                            probe_name = "__metadata_contract__.json"
                            while probe_name in writer_modules[n.module]:
                                probe_name = "_" + probe_name
                            probe = (writer_modules[n.module] + "\nPath(" + repr(probe_name)
                                     + ").write_text(json.dumps(" + alias.name + "(__file__)))\n")
                            written_names(probe, identities=identities)
                            if ("sha256",) in identities.get(probe_name, set()):
                                metadata_functions.add(local)
                except (SyntaxError, ValueError):
                    continue
    shutil_aliases = {a for a in shutil_aliases if not stores.get(a, 0)}
    if (stores.get("main", 0) or main.args.args or main.args.posonlyargs
            or main.args.kwonlyargs or not imported or not shutil_aliases):
        return []
    protected = set(imported) | metadata_functions | shutil_aliases | path_aliases | argparse_aliases
    if any(import_counts.get(name) != 1 or stores.get(name, 0) for name in protected):
        return []
    if any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
           and n.name in protected for n in ast.walk(tree)):
        return []
    if any(isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
           and any(isinstance(v, ast.Name) and v.id in protected for v in ast.walk(n.value))
           for n in ast.walk(tree)):
        return []

    def elements(expression, seen=frozenset()):
        if isinstance(expression, ast.Name) and expression.id not in seen and stores.get(expression.id) == 1:
            return elements(assignments.get(expression.id), seen | {expression.id})
        if isinstance(expression, (ast.Tuple, ast.List)):
            return expression.elts
        if isinstance(expression, ast.BinOp) and isinstance(expression.op, ast.Add):
            left, right = elements(expression.left, seen), elements(expression.right, seen)
            return None if left is None or right is None else left + right
        if isinstance(expression, ast.Subscript) and isinstance(expression.slice, ast.Slice):
            base = elements(expression.value, seen)
            bounds = [n.value if isinstance(n, ast.Constant) and type(n.value) is int else None
                      for n in (expression.slice.lower, expression.slice.upper, expression.slice.step)]
            if base is not None and bounds[2] != 0 and all(n is None or isinstance(n, ast.Constant)
                                        and type(n.value) is int for n in
                                        (expression.slice.lower, expression.slice.upper, expression.slice.step)):
                return base[slice(*bounds)]
        return None

    def output_path(expression):
        if (isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name)
                and expression.func.id in path_aliases and len(expression.args) == 1 and not expression.keywords):
            return True
        if (isinstance(expression, ast.Call) and isinstance(expression.func, ast.Attribute)
                and expression.func.attr in {"resolve", "absolute", "expanduser"}
                and not expression.args and not expression.keywords):
            return output_path(expression.func.value)
        if not (isinstance(expression, ast.Attribute) and isinstance(expression.value, ast.Name)):
            return False
        arguments = expression.value.id
        parsed = assignments.get(arguments)
        if not (stores.get(arguments) == 1 and isinstance(parsed, ast.Call)
                and isinstance(parsed.func, ast.Attribute) and parsed.func.attr == "parse_args"
                and isinstance(parsed.func.value, ast.Name)):
            return False
        parser = parsed.func.value.id
        constructor = assignments.get(parser)
        if not (stores.get(parser) == 1 and isinstance(constructor, ast.Call)
                and isinstance(constructor.func, ast.Attribute) and constructor.func.attr == "ArgumentParser"
                and isinstance(constructor.func.value, ast.Name) and constructor.func.value.id in argparse_aliases):
            return False
        for statement in body:
            if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
                continue
            call = statement.value
            if not (isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name)
                    and call.func.value.id == parser and call.func.attr == "add_argument"):
                continue
            keywords = {kw.arg: kw.value for kw in call.keywords}
            if ("nargs" in keywords or "action" in keywords or not isinstance(keywords.get("type"), ast.Name)
                    or keywords["type"].id not in path_aliases):
                continue
            destinations = [arg.value[2:].replace("-", "_") for arg in call.args
                            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("--")]
            if expression.attr in destinations:
                return not any(isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del))
                               and isinstance(n.value, ast.Name) and n.value.id in {parser, arguments}
                               for n in ast.walk(main))
        return False

    results = []
    for call in [n.value for n in body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)]:
        if not isinstance(call.func, ast.Name) or call.func.id not in imported or len(call.args) < 2:
            continue
        destination, payload = call.args[:2]
        if not (isinstance(destination, ast.BinOp) and isinstance(destination.op, ast.Div)
                and isinstance(destination.left, ast.Name) and isinstance(destination.right, ast.Constant)
                and destination.right.value == record_name and isinstance(payload, ast.Name)):
            continue
        base = destination.left.id
        if stores.get(base) != 1 or stores.get(payload.id) != 1:
            continue
        # Before emission the record may only flow directly into this writer.
        # Aliases, update/clear/pop and subscript writes add another load and
        # cannot preserve a stale literal-field selector. Later readback does
        # not change the record already emitted.
        preceding = []
        for statement in body:
            preceding.append(statement)
            if isinstance(statement, ast.Expr) and statement.value is call:
                break
        if sum(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id == payload.id
               for statement in preceding for n in ast.walk(statement)) != 1:
            continue
        if not output_path(assignments.get(base)):
            continue
        data = assignments.get(payload.id)
        if not isinstance(data, ast.Dict):
            continue
        selectors = {}
        for key, value in zip(data.keys, data.values):
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                continue
            if (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
                    and value.func.id in metadata_functions and len(value.args) == 1 and not value.keywords):
                selectors[ast.dump(value.args[0])] = (key.value, None)
            if (isinstance(value, ast.ListComp) and len(value.generators) == 1
                    and isinstance(value.generators[0].target, ast.Name)
                    and not value.generators[0].ifs and not value.generators[0].is_async
                    and isinstance(value.elt, ast.Call) and isinstance(value.elt.func, ast.Name)
                    and value.elt.func.id in metadata_functions and len(value.elt.args) == 1
                    and not value.elt.keywords and isinstance(value.elt.args[0], ast.Name)
                    and value.elt.args[0].id == value.generators[0].target.id):
                items = elements(value.generators[0].iter)
                if items is not None:
                    selectors.update((ast.dump(item), (key.value, i)) for i, item in enumerate(items))
        for loop in [n for n in body if isinstance(n, ast.For) and isinstance(n.target, ast.Name)]:
            if len(loop.body) != 1 or not isinstance(loop.body[0], ast.Expr):
                continue
            copy = loop.body[0].value
            if not (isinstance(copy, ast.Call) and isinstance(copy.func, ast.Attribute)
                    and isinstance(copy.func.value, ast.Name) and copy.func.value.id in shutil_aliases
                    and copy.func.attr == "copyfile" and len(copy.args) == 2 and not copy.keywords
                    and isinstance(copy.args[0], ast.Name) and copy.args[0].id == loop.target.id):
                continue
            target = copy.args[1]
            if not (isinstance(target, ast.BinOp) and isinstance(target.op, ast.Div)
                    and isinstance(target.right, ast.Attribute) and target.right.attr == "name"
                    and isinstance(target.right.value, ast.Name) and target.right.value.id == loop.target.id
                    and isinstance(target.left, ast.BinOp) and isinstance(target.left.op, ast.Div)
                    and isinstance(target.left.left, ast.Name) and target.left.left.id == base
                    and isinstance(target.left.right, ast.Constant) and isinstance(target.left.right.value, str)):
                continue
            directory = target.left.right.value
            if not directory or PurePosixPath(directory).name != directory or directory in {".", ".."}:
                continue
            selected = elements(loop.iter)
            if selected is not None:
                rows = [selectors[ast.dump(item)] for item in selected if ast.dump(item) in selectors]
                if rows:
                    results.append((directory, rows))
    return results
