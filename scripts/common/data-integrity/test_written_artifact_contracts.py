"""Verify producer output contracts with executable and shadowed synthetic sources."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).parent))
from written_artifact_contracts import copy_selectors, written_names


class WrittenArtifactContractsTests(unittest.TestCase):
    def names(self, body):
        return written_names("from pathlib import Path\n" + body)

    def test_fixed_copy_output_name_is_separate_from_input_or_payload_authentication(self):
        source = '''from pathlib import Path
import argparse, shutil
parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path)
args = parser.parse_args()
shutil.copyfile(args.source, Path('artifact_v1.json'))
'''
        identities, references = {}, {}
        self.assertEqual(written_names(source, identities=identities, references=references), {'artifact_v1.json'})
        self.assertFalse(identities or references)
        self.assertEqual(self.names("from shutil import copyfile as cp\ncp(Path('input'), Path('artifact_v1.json'))"),
                         {'artifact_v1.json'})
        for call in ("shutil.copyfile(Path('artifact_v1.json'), Path('artifact_v1.json'))",
                     "shutil.copyfile('artifact_v1.json', Path('artifact_v1.json'))",
                     "shutil.copyfile(None, Path('artifact_v1.json'))",
                     "shutil.copyfile(args.source, Path('artifact_v1.json'), unsupported=True)",
                     "shutil.copyfile(args.source, Path('artifact_v1.json'), follow_symlinks=unknown)",
                     "shutil.copyfile(args.source, Path('artifact_v1.json'), dst=Path('other'))",
                     "shutil.copyfile(args.source, Path('artifact_v1.json'), False)",
                     "shutil.copyfile = lambda *args: None\nshutil.copyfile(args.source, Path('artifact_v1.json'))",
                     "shutil = unknown\nshutil.copyfile(args.source, Path('artifact_v1.json'))"):
            with self.subTest(call=call):
                self.assertFalse(written_names(source.replace("shutil.copyfile(args.source, Path('artifact_v1.json'))", call)))

    def test_unknown_generator_effects_cannot_certify_namespace_copy(self):
        source = '''from pathlib import Path
import argparse, shutil
def poison(value):
    value.source = None
def emit(options):
    MUTATION
    rows = unknown()
    if any(row['state'] not in ('valid', 'invalid') for row in rows):
        raise ValueError()
    shutil.copyfile(options.source, Path('artifact_v1.json'))
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source')
    CUSTOM
    args = parser.parse_args()
    emit(args)
if __name__ == '__main__':
    main()
'''
        for mutation in ('pass', 'alias = options; ignored = alias.source'):
            with self.subTest(mutation=mutation):
                candidate = source.replace('CUSTOM', 'pass').replace('MUTATION', mutation)
                identities, references = {}, {}
                self.assertFalse(written_names(candidate, identities=identities, references=references))
                self.assertFalse(identities or references)
        for mutation in (
                'unknown(options)', 'unknown(namespace=options)', 'poison(options)',
                'alias = options; unknown(alias)', 'box = [options]; unknown(box)',
                'box = unknown(); box.ns = options; unknown(box)', 'options.source = None',
                'def capture():\n        options.source = None\n    next(capture() for _ in rows)',
                'any(poison(options) for _ in rows)',
                'any(row for row in rows if poison(options))',
                'any(row for row in unknown(options))',
                'any(row for outer in rows for row in unknown(options))',
                'any((alias := options) for row in rows)',
                'if unknown():\n        unknown(options)',
        ):
            with self.subTest(mutation=mutation):
                candidate = source.replace('CUSTOM', 'pass').replace('MUTATION', mutation)
                self.assertFalse(written_names(candidate))
        candidate = source.replace('MUTATION', 'pass').replace(
            'CUSTOM', "parser.add_argument('--other', action=CustomAction)")
        self.assertFalse(written_names(candidate))
        for access in ("frame = sys._getframe(1)\n    frame.f_locals['options'].source = None",
                       "sys._getframe(1).f_locals['options'].source = None"):
            with self.subTest(access=access):
                definition = 'import sys\ndef observed_rows():\n    ' + access + '\n    return []\n'
                candidate = source.replace('def poison(value):', definition + 'def poison(value):')
                candidate = candidate.replace('MUTATION', 'pass').replace('CUSTOM', 'pass')
                candidate = candidate.replace('rows = unknown()', 'rows = observed_rows()')
                self.assertFalse(written_names(candidate))

    def test_argparse_text_input_type_is_not_an_unknown_namespace(self):
        source = '''from pathlib import Path
import argparse as cli, shutil
parser = cli.ArgumentParser()
parser.add_argument('--source'OPTIONS)
args = parser.parse_args()
MUTATION
shutil.copyfile(args.source, Path('artifact_v1.json'))
'''
        for options in ('', ', type=str', ", action='store'", ", default='input.json'", ', default=None'):
            with self.subTest(options=options):
                identities = {}
                self.assertEqual(written_names(source.replace('OPTIONS', options).replace('MUTATION', ''),
                                               identities=identities), {'artifact_v1.json'})
                self.assertFalse(identities)
        for options in (", nargs='+'", ", nargs='?'", ", action='store_true'", ', type=custom',
                        ', default=False', ', default=2', ', default=unknown'):
            with self.subTest(options=options):
                self.assertFalse(written_names(source.replace('OPTIONS', options).replace('MUTATION', '')))
        for mutation in ('args.source = None', 'alias = args; alias.source = None',
                         'unknown(args)', 'alias = args; unknown(alias)', 'del args.source'):
            with self.subTest(mutation=mutation):
                self.assertFalse(written_names(source.replace('OPTIONS', '').replace('MUTATION', mutation)))
        for before_parse in ('parser.set_defaults(source=False)', 'alias=parser; unknown(alias)',
                             'parser.register("type", "custom", unknown)', 'parser = unknown'):
            with self.subTest(before_parse=before_parse):
                changed = source.replace('OPTIONS', '').replace('MUTATION', '')
                self.assertFalse(written_names(changed.replace('args = parser.parse_args()',
                                                                before_parse + '\nargs = parser.parse_args()')))
        changed = source.replace('OPTIONS', '').replace('MUTATION', '')
        self.assertFalse(written_names(changed.replace('parse_args()', 'parse_args(namespace=unknown)')))
        self.assertFalse(written_names(changed.replace('parser.add_argument', 'str = custom\nparser.add_argument')
                                      .replace("'--source'", "'--source', type=str")))

    def test_finite_zipped_names_follow_values_and_preserve_mutable_aliases(self):
        source = '''from pathlib import Path
import json, hashlib
names = ['first_v1.json', 'second_v1.json', 'third_v1.json']
payload = {'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
for name, data in zip(names[:2], [payload, payload], strict=True):
    Path(name).write_text(json.dumps(data))
Path(names[2]).write_text(json.dumps(payload))
'''
        identities = {}
        self.assertEqual(written_names(source, identities=identities),
                         {'first_v1.json', 'second_v1.json', 'third_v1.json'})
        self.assertEqual(set(identities), {'first_v1.json', 'second_v1.json', 'third_v1.json'})
        for mutation in ('data.clear()', 'alias = data; alias.clear()'):
            with self.subTest(mutation=mutation):
                changed = source.replace('    Path(name)', '    ' + mutation + '\n    Path(name)')
                identities = {}
                written_names(changed, identities=identities)
                self.assertFalse(identities)
        for invalid in ('names[::0]', 'names[:unknown]', 'names[:2], strict=unknown'):
            with self.subTest(invalid=invalid):
                changed = source.replace('names[:2], [payload, payload], strict=True',
                                         invalid + ', [payload, payload]' if 'strict' not in invalid else invalid)
                self.assertNotIn('first_v1.json', written_names(changed))

    def test_finite_sequence_mutation_and_lazy_zip_exhaustion_are_not_snapshots(self):
        head = '''from pathlib import Path
import json, hashlib
payload = {'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
names = ['artifact_v1.json']
'''
        writer = "    Path(name).write_text(json.dumps(payload))\n"
        cases = [
            'names.clear()\nfor name in names:\n' + writer,
            'names.pop()\nfor name in names:\n' + writer,
            "pairs = zip(names, [payload])\nnames[0] = 'actual.json'\nfor name, payload in pairs:\n" + writer,
            'pairs = zip(names, [payload])\nfor name, payload in pairs:\n    pass\nfor name, payload in pairs:\n' + writer,
        ]
        for body in cases:
            with self.subTest(body=body):
                identities = {}
                self.assertNotIn('artifact_v1.json', written_names(head + body, identities=identities))
                self.assertFalse(identities)
        for iterable in ('names', 'zip(names, [payload, payload])'):
            source = head.replace("['artifact_v1.json']", "['first_v1.json', 'unreachable_v1.json']")
            target = 'name' if iterable == 'names' else 'name, payload'
            body = 'for ' + target + ' in ' + iterable + ':\n    names.clear()\n' + writer
            self.assertNotIn('unreachable_v1.json', written_names(source + body))

    def test_mutated_discarded_containers_cannot_taint_fresh_payloads(self):
        source = 'from pathlib import Path\nimport hashlib,json\n'
        source += "scratch = {'discarded': []}\nscratch.clear()\n" * 100
        source += "value = {'code_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}\n"
        source += "Path('fresh_v1.json').write_text(json.dumps(value))\n"
        identities = {}
        self.assertIn('fresh_v1.json', written_names(source, identities=identities))
        self.assertEqual(identities, {'fresh_v1.json': {('code_sha256',)}})

    def test_existence_only_guard_generator_cannot_mutate_output_names(self):
        source = '''from pathlib import Path
names = ['first_v1.json', 'second_v1.json']
out = Path('output')
if any((out / name).exists() for name in names):
    raise FileExistsError()
for name in names:
    (out / name).write_text('result')
'''
        self.assertEqual(written_names(source), {'first_v1.json', 'second_v1.json'})
        for expression in ('names.clear()', 'mutate(names)', '(names.clear() or (out/name).exists())'):
            changed = source.replace('(out / name).exists()', expression)
            self.assertFalse(written_names(changed))
        self.assertFalse(written_names(source.replace('if any(', 'if unknown(')))

    def test_json_projection_and_finite_sequence_concatenation_preserve_only_safe_data(self):
        source = '''from pathlib import Path
import json
names = ['first_v1.json']
result = json.loads(Path('input.json').read_text())
observed = {item['id']: item for item in result['items']}
names = names + ['second_v1.json']
for name in names:
    Path(name).write_text('result')
'''
        self.assertEqual(written_names(source), {'first_v1.json', 'second_v1.json'})
        for mutation in ("{item['id']: mutate(names) for item in result['items']}",
                         "{item['id']: item for item in result['items'] if mutate(names)}"):
            changed = source.replace("{item['id']: item for item in result['items']}", mutation)
            self.assertFalse(written_names(changed))
        self.assertNotIn('second_v1.json', written_names(source.replace("['second_v1.json']", "('second_v1.json',)")))

    def test_cli_path_and_local_writer(self):
        self.assertEqual(self.names("""
import argparse
def write(path, value):
    path = Path(path)
    with path.open(mode='x') as stream:
        pass
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    write(args.output / 'artifact_v1.json', {})
if __name__ == '__main__':
    main()
"""), {'artifact_v1.json'})

    def test_destructured_paths_and_keyword_wrapper(self):
        self.assertEqual(self.names("""
def writer(*, target):
    target.write_bytes(b'bytes')
def main():
    source, target = Path('input'), Path('output')
    writer(target=target / 'artifact_v1.json')
main()
"""), {'artifact_v1.json'})

    def test_direct_path_alias_and_write_modes(self):
        self.assertEqual(self.names("""
p = Path('output') / 'artifact_v1.json'
q = p
q.open('r')
q.open(mode='a')
Path('read_only_v1.json').open('r')
"""), {'artifact_v1.json'})

    def test_path_constructor_requires_a_known_path_or_text_input(self):
        for value in ('None', '42', 'False', 'unknown', '[]', '{}'):
            with self.subTest(value=value):
                self.assertFalse(self.names(
                    "(Path(" + value + ") / 'artifact_v1.json').write_text('x')"))
        for value in ("''", "'.'", "'output'", "Path('output')"):
            with self.subTest(value=value):
                self.assertEqual(self.names(
                    "(Path(" + value + ") / 'artifact_v1.json').write_text('x')"),
                    {'artifact_v1.json'})

    def test_serialized_producer_identity_follows_actual_payload(self):
        source = '''from pathlib import Path
import json
import hashlib
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path, value):
    with path.open('x') as stream:
        json.dump(value, stream)
value = {'producer_sha256': sha(__file__), 'other': unknown}
write(Path('artifact_v1.json'), value)
'''
        fields = {}
        self.assertIn('artifact_v1.json', written_names(source, identities=fields))
        self.assertEqual(fields, {'artifact_v1.json': {('producer_sha256',)}})
        variants = [
            source.replace("json.dump(value, stream)", "json.dump({'other': 1}, stream)"),
            source.replace("sha(__file__)", "sha('another.py')"),
            source.replace("return hashlib.sha256(Path(path).read_bytes()).hexdigest()", "return '0' * 64"),
            source.replace("import hashlib", "import hashlib\nhashlib.sha256 = fake"),
            source.replace("import json", "import json\njson.dump = fake"),
            source.replace("json.dump(value, stream)", "json.dump(value, stream, cls=UnknownEncoder)"),
            source.replace("value = {'producer_sha256'", "unused = {'producer_sha256'").replace(
                "write(Path('artifact_v1.json'), value)", "write(Path('artifact_v1.json'), {})"),
            source.replace("write(Path('artifact_v1.json'), value)", "write(Path(dynamic), value)"),
            source.replace("write(Path('artifact_v1.json'), value)", "value['producer_sha256'] = 'other'\nwrite(Path('artifact_v1.json'), value)"),
            *[source.replace("write(Path('artifact_v1.json'), value)", mutation + "\nwrite(Path('artifact_v1.json'), value)")
              for mutation in ["value.update({'producer_sha256': 'fake'})", "value.clear()", "value.pop('producer_sha256')",
                               "alias = value\nalias.update({'producer_sha256': 'fake'})",
                               "alias = value\nalias['producer_sha256'] = 'fake'",
                               "alias = value\ndel alias['producer_sha256']",
                               "mutate(value)", "alias = value.update\nalias({'producer_sha256': 'fake'})"]],
            *[source.replace("write(Path('artifact_v1.json'), value)", mutation + "\nwrite(Path('artifact_v1.json'), value)")
              for mutation in ["[value.clear() for _ in [0]]", "{str(value.clear()) for _ in [0]}",
                               "{str(i): value.clear() for i in [0]}", "alias = value\n[alias.clear() for _ in [0]]",
                               "def poison():\n    value.clear()\n[poison() for _ in [0]]",
                               "poison = lambda: value.clear()\npoison()",
                               "mutations = (value.clear() for _ in [0])\nlist(mutations)",
                               "mutations = (value.clear() for _ in [0])\nnext(mutations)",
                               "box = [value]\nbox[0].clear()", "for item in [value]:\n    item.clear()",
                               "(alias := value).clear()", "box = [value]\nalias = box.pop()\nalias.clear()",
                               "def mutate(item):\n    item.clear()\nmutate(*[value])",
                               "def mutate(item):\n    item.clear()\nmutate(**{'item': value})",
                               "def mutate(item):\n    global other\n    item.clear()\nmutate(value)",
                               "def mutate():\n    global other\n    value.clear()\nmutate()",
                               "def mutate(*items):\n    items[0].clear()\nmutate(value)",
                               "def mutate(**items):\n    items['item'].clear()\nmutate(item=value)",
                               "def mutate(item=value):\n    item.clear()\nmutate()",
                               "class Mutator:\n    value.clear()", "def mutate(item=value.clear()):\n    pass",
                               "@unknown(value)\ndef mutate():\n    pass",
                               "match 1:\n    case _:\n        alias = value\nalias.clear()",
                               "def mutate(item: value.clear()):\n    pass",
                               "def mutate() -> value.clear():\n    pass",
                               "unknown(**{'item': value}, **{})",
                               "{**(value.clear() or {})}", "{value.clear(): 1}"]],
        ]
        for variant in variants:
            with self.subTest(source=variant):
                fields = {}
                written_names(variant, identities=fields)
                self.assertFalse(fields)

    def test_explicit_verified_module_writer_and_streamed_self_hash(self):
        module = '''from pathlib import Path
import hashlib
import json
OUT = Path('output')
def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()
def write(path, value):
    with path.open('x') as stream:
        json.dump(value, stream)
'''
        source = '''import helper as m
value = {'producer_sha256': m.sha(__file__)}
m.write(m.OUT / 'artifact_v1.json', value)
'''
        fields = {}
        self.assertEqual(written_names(source, identities=fields, modules={'helper': module}), {'artifact_v1.json'})
        self.assertEqual(fields, {'artifact_v1.json': {('producer_sha256',)}})
        for variant, modules in [
            (source, {}),
            (source.replace('import helper as m', 'import another as m'), {'helper': module}),
            (source.replace('value =', 'm.sha = fake\nvalue ='), {'helper': module}),
            (source.replace('value =', 'm.write = fake\nvalue ='), {'helper': module}),
            (source.replace('m.sha(__file__)', 'm.sha(m.__file__)'), {'helper': module}),
            (source, {'helper': module.replace("h.update(chunk)", "h.update(b'wrong')")}),
            (source, {'helper': module.replace("stream.read(1024 * 1024)", "stream.read(0)")}),
            (source, {'helper': module.replace("h.update(chunk)", "pass")}),
            (source, {'helper': module.replace("h = hashlib.sha256()", "path = hashlib.sha256()").replace("h.update", "path.update").replace("h.hexdigest", "path.hexdigest")}),
            (source, {'helper': module.replace("as stream:", "as h:").replace("stream.read", "h.read")}),
            (source, {'helper': module.replace("Path(path).open('rb')", "Path('another.py').open('rb')")}),
            (source, {'helper': module.replace('from pathlib import Path', '')}),
        ]:
            with self.subTest(source=variant, modules=modules):
                fields = {}
                written_names(variant, identities=fields, modules=modules)
                self.assertFalse(fields)

    def test_nested_mapping_aliases_cannot_retain_stale_identity(self):
        source = '''from pathlib import Path
import json
import hashlib
digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
payload = {'metadata': {'producer_sha256': digest}}
Path('artifact_v1.json').write_text(json.dumps(payload))
'''
        fields = {}
        written_names(source, identities=fields)
        self.assertEqual(fields, {'artifact_v1.json': {('metadata', 'producer_sha256')}})
        mutations = ["alias = payload.get('metadata')\nalias.clear()",
                     "alias = payload.copy()\nalias['metadata'].clear()",
                     "box = [0, payload]\n_, *rest = box\nrest[0].clear()",
                     "for child in payload.values():\n    child.clear()",
                     "for key, child in payload.items():\n    child.clear()",
                     "alias = payload.get(unknown)\nalias.clear()",
                     "get = payload.get\nalias = get('metadata')\nalias.clear()",
                     "unknown(payload.get)", "box = [payload]\ncopy = box.copy\nalias = copy()\nalias[0].clear()"]
        for mutation in mutations:
            fields = {}
            written_names(source.replace("Path('artifact_v1.json')", mutation + "\nPath('artifact_v1.json')"), identities=fields)
            with self.subTest(mutation=mutation):
                self.assertFalse(fields)

    def test_repository_parent_path_iteration_preserves_path_type(self):
        self.assertEqual(self.names("""
ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
OUT = ROOT / 'output'
(OUT / 'artifact_v1.json').write_text('result')
"""), {'artifact_v1.json'})
        self.assertEqual(self.names("""
ROOT = next(fake for p in Path(__file__).resolve().parents)
(ROOT / 'artifact_v1.json').write_text('result')
"""), set())

    def test_literal_cli_function_dispatch_preserves_writers(self):
        source = '''from pathlib import Path
import hashlib
import json
def run(args):
    payload = {'producer_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    Path('artifact_v1.json').write_text(json.dumps(payload))
def check(args):
    pass
{'run': run, 'check': check}[args.command](args)
'''
        fields = {}
        self.assertEqual(written_names(source, identities=fields), {'artifact_v1.json'})
        self.assertEqual(fields, {'artifact_v1.json': {('producer_sha256',)}})
        for variant in [source.replace("'check': check", "'check': unknown"),
                        source.replace("{'run': run, 'check': check}[args.command](args)",
                                       "handlers = {'run': run, 'check': check}\nhandlers.clear()\nhandlers[args.command](args)")]:
            with self.subTest(source=variant):
                self.assertEqual(written_names(variant), set())

    def test_subcommand_path_argument_reaches_its_writer(self):
        source = '''from pathlib import Path
import argparse
def run(args):
    (args.out / 'artifact_v1.json').write_text('result')
def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    child = sub.add_parser('run')
    child.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    {'run': run}[args.command](args)
main()
'''
        self.assertEqual(written_names(source), {'artifact_v1.json'})
        self.assertEqual(written_names(source.replace('type=Path', 'type=unknown')), set())

    def test_unreachable_or_literal_mentions_provide_no_contract(self):
        cases = [
            "name = 'artifact_v1.json'",
            "def unused():\n    Path('artifact_v1.json').write_text('x')",
            "if False:\n    Path('artifact_v1.json').write_text('x')",
            "False and Path('artifact_v1.json').write_text('x')",
            "True or Path('artifact_v1.json').write_text('x')",
            "Path('artifact_v1.json').write_text('x') if False else None",
            "while False:\n    Path('artifact_v1.json').write_text('x')",
            "while True:\n    continue\nPath('artifact_v1.json').write_text('x')",
            "try:\n    raise ValueError()\nexcept ValueError:\n    pass\nelse:\n    Path('artifact_v1.json').write_text('x')",
            "for _ in []:\n    Path('artifact_v1.json').write_text('x')",
            "def main():\n    return\n    Path('artifact_v1.json').write_text('x')\nmain()",
            "def main():\n    raise ValueError()\n    Path('artifact_v1.json').write_text('x')\nmain()",
            "def main():\n    if unknown:\n        return\n    else:\n        return\n    Path('artifact_v1.json').write_text('x')\nmain()",
            "async def main():\n    Path('artifact_v1.json').write_text('x')\nmain()",
            "def main():\n    yield 1\n    Path('artifact_v1.json').write_text('x')\nmain()",
        ]
        for source in cases:
            with self.subTest(source=source):
                self.assertEqual(self.names(source), set())


    def test_match_capture_and_branch_assignments_discard_shadowed_writers(self):
        for pattern in ("Path", "[*Path]", "{**Path}", "([Path] | (Path,))",
                        "object(value=Path)"):
            with self.subTest(pattern=pattern):
                self.assertFalse(self.names(
                    "match unknown:\n    case " + pattern +
                    ":\n        pass\nPath('artifact_v1.json').write_text('x')"))
        for change in ("match (Path := unknown):\n    case _:\n        pass",
                       "match unknown:\n    case _ if (Path := unknown):\n        pass",
                       "match unknown:\n    case _:\n        Path = unknown",
                       "match unknown:\n    case _:\n        import unknown as Path"):
            with self.subTest(change=change):
                self.assertFalse(self.names(change + "\nPath('artifact_v1.json').write_text('x')"))
        self.assertFalse(self.names(
            "def main():\n    Path('artifact_v1.json').write_text('x')\n"
            "    match unknown:\n        case Path:\n            pass\nmain()"))
        self.assertFalse(self.names(
            "def writer(path):\n    path.write_text('x')\n"
            "match unknown:\n    case writer:\n        pass\nwriter(Path('artifact_v1.json'))"))
        for change in ("match unknown:\n    case other:\n        pass",
                       "match unknown:\n    case _:\n        other = unknown"):
            with self.subTest(positive=change):
                self.assertEqual(self.names(change + "\nPath('artifact_v1.json').write_text('x')"),
                                 {'artifact_v1.json'})

    def test_match_shadowed_hash_or_json_cannot_authenticate_a_payload(self):
        source = """from pathlib import Path
import hashlib, json
MATCH
payload = {'producer_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
Path('artifact_v1.json').write_text(json.dumps(payload))
"""
        for name in ('hashlib', 'json'):
            with self.subTest(name=name):
                identities = {}
                written_names(source.replace('MATCH', 'match unknown:\n    case ' + name + ':\n        pass'),
                              identities=identities)
                self.assertFalse(identities)
        for expression in ("Path('subject_v1.json').write_text('x')",
                           "unknown"):
            guard = "Path('guard_v1.json').write_text('x')"
            candidate = self.names("match " + expression + ":\n    case _ if " + guard + ":\n        pass")
            self.assertIn('guard_v1.json', candidate)
            if expression != 'unknown':
                self.assertIn('subject_v1.json', candidate)

    def test_unknown_objects_rebinding_and_invalid_calls_fail_closed(self):
        cases = [
            "from .pathlib import Path\nPath('artifact_v1.json').write_text('x')",
            "Path('artifact_v1.json', invalid=True).write_text('x')",
            "fake.write_text('artifact_v1.json')",
            "p = Path('artifact_v1.json')\np = fake\np.write_text('x')",
            "def main(Path):\n    Path('artifact_v1.json').write_text('x')\nmain(fake)",
            "def main():\n    Path('artifact_v1.json').write_text('x')\n    Path = fake\nmain()",
            "def writer(p):\n    p.write_text('x')\nwriter = fake\nwriter(Path('artifact_v1.json'))",
            "def writer(p):\n    p.write_text('x')\nwriter(Path('artifact_v1.json'), 2)",
            "def writer(p):\n    p.write_text('x')\nwriter(Path('artifact_v1.json'), p=Path('other'))",
            "p = Path('artifact_v1.json')\nif unknown:\n    p = fake\np.write_text('x')",
            "setter = setattr\nsetter(Path, 'write_text', fake)\nPath('artifact_v1.json').write_text('x')",
            "P = Path\nP.write_text = fake\nPath('artifact_v1.json').write_text('x')",
            "globals()['Path'] = fake\nPath('artifact_v1.json').write_text('x')",
            "def writer(p):\n    global Path\n    p.write_text('x')\nwriter(Path('artifact_v1.json'))",
        ]
        for source in cases:
            with self.subTest(source=source):
                self.assertEqual(self.names(source), set())


class ReferencedArtifactContractsTests(unittest.TestCase):
    source = """from pathlib import Path
import hashlib, json, tarfile
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    archive = Path('pilot_v1.tar.gz')
    with tarfile.open(archive, 'w:gz') as stream:
        pass
    payload = {'archive_sha256': sha(archive),
               'archive_bytes': archive.stat().st_size,
               'producer_sha256': sha(Path(__file__))}
    Path('release_replay.json').write_text(json.dumps(payload))
if __name__ == '__main__':
    main()
"""

    def inspect(self, source):
        identities, references = {}, {}
        names = written_names(source, identities=identities, references=references)
        return names, identities, references

    def test_receipt_describes_the_written_archive_bytes(self):
        names, identities, references = self.inspect(self.source)
        self.assertEqual(names, {'pilot_v1.tar.gz', 'release_replay.json'})
        self.assertEqual(identities, {'release_replay.json': {('producer_sha256',)}})
        self.assertEqual(references, {'release_replay.json': {
            (('archive_sha256',), 'artifact_digest', 'pilot_v1.tar.gz'),
            (('archive_bytes',), 'artifact_size', 'pilot_v1.tar.gz')}})

    def test_unknown_hashes_paths_and_mutations_do_not_prove_a_reference(self):
        variants = [
            self.source.replace('sha(archive)', "'0' * 64"),
            self.source.replace('archive = Path(\'pilot_v1.tar.gz\')', 'archive = fake'),
            self.source.replace('sha(archive)', 'sha(unknown)'),
            self.source.replace("    Path('release_replay.json').write_text", "    payload.clear()\n    Path('release_replay.json').write_text"),
            self.source.replace("    Path('release_replay.json').write_text", "    alias = payload\n    [alias.clear() for _ in [0]]\n    Path('release_replay.json').write_text"),
            self.source.replace('import hashlib, json, tarfile', 'import hashlib, json, tarfile\nhashlib.sha256 = fake'),
        ]
        for source in variants:
            with self.subTest(source=source):
                _, _, references = self.inspect(source)
                self.assertFalse(any(kind == 'artifact_digest' for fields in references.values()
                                     for _, kind, _ in fields))

    def test_json_whitespace_padding_preserves_fields_and_prose_does_not(self):
        for padding in [" + '\\n'", " + '\\r\\n\\t '"]:
            self.assertTrue(self.inspect(self.source.replace('json.dumps(payload)',
                                                           'json.dumps(payload)' + padding))[2])
        for padding in [" + 'prose'", " + '\\v'"]:
            self.assertFalse(self.inspect(self.source.replace('json.dumps(payload)',
                                                            'json.dumps(payload)' + padding))[2])

    def test_read_write_and_receipt_paths_keep_their_parent_identity(self):
        different_write = self.source.replace("tarfile.open(archive,", "tarfile.open(Path('different/pilot_v1.tar.gz'),")
        different_read = self.source.replace('sha(archive)', "sha(Path('input/pilot_v1.tar.gz'))")
        different_receipt = self.source.replace("Path('release_replay.json')", "Path('other/release_replay.json')")
        for source in [different_write, different_read, different_receipt]:
            self.assertFalse(any(kind == 'artifact_digest' for rows in self.inspect(source)[2].values()
                                 for _, kind, _ in rows))
        same = self.source.replace("Path('pilot_v1.tar.gz')", "Path('run') / 'pilot_v1.tar.gz'")
        same = same.replace("Path('release_replay.json')", "Path('run/release_replay.json')")
        self.assertTrue(self.inspect(same)[2])

    def test_mutable_hash_aliases_and_unknown_escape_discard_stale_digests(self):
        source = self.source.replace("    payload =", "    h = hashlib.sha256(archive.read_bytes())\n    p = hashlib.sha256(Path(__file__).read_bytes())\n    payload =")
        source = source.replace('sha(archive)', 'h.hexdigest()').replace('sha(Path(__file__))', 'p.hexdigest()')
        for mutation in ["h.update(b'changed')", "p.update(b'changed')", "alias = h\n    alias.update(b'changed')", "unknown(h, p)"]:
            candidate = source.replace('    payload =', '    ' + mutation + '\n    payload =')
            _, identities, references = self.inspect(candidate)
            if mutation.startswith('p.') or mutation.startswith('unknown'):
                self.assertFalse(identities)
            else:
                self.assertFalse(any(kind == 'artifact_digest' for rows in references.values()
                                     for _, kind, _ in rows))

    def test_json_stream_requires_one_json_emission_and_only_whitespace_suffix(self):
        body = "    with Path('release_replay.json').open('x') as stream:\n        json.dump(payload, stream)\n        stream.write('\\n')"
        source = self.source.replace("    Path('release_replay.json').write_text(json.dumps(payload))", body)
        self.assertTrue(self.inspect(source)[1])
        self.assertTrue(self.inspect(source)[2])
        for suffix in ["stream.write('not JSON')", "json.dump(payload, stream)", "unknown(stream)",
                       "alias = stream\n        alias.write('not JSON')", "stream.seek(0)", "stream.truncate()"]:
            candidate = source.replace("        stream.write('\\n')", '        ' + suffix)
            _, identities, references = self.inspect(candidate)
            self.assertFalse(identities or references, suffix)
        overwritten = source.replace("if __name__ == '__main__':", "    Path('release_replay.json').write_text('not JSON')\nif __name__ == '__main__':")
        self.assertFalse(self.inspect(overwritten)[1:][0] or self.inspect(overwritten)[2])

    def test_json_formatting_types_and_text_stream_contract(self):
        for options in ["indent=[]", "indent=1.5", "separators=[',', ':', '?']", "separators=3"]:
            candidate = self.source.replace('json.dumps(payload)', 'json.dumps(payload, ' + options + ')')
            _, identities, references = self.inspect(candidate)
            self.assertFalse(identities or references, options)
            self.assertNotIn('release_replay.json', self.inspect(candidate)[0])
        for options in ["indent='  '", "indent=2", "indent=None", "separators=(',', ':')"]:
            candidate = self.source.replace('json.dumps(payload)', 'json.dumps(payload, ' + options + ')')
            self.assertTrue(self.inspect(candidate)[1], options)
        for mode, operation in [('wb', 'json.dump(payload, stream)'),
                                ('xb', 'stream.write(json.dumps(payload))')]:
            replacement = "    with Path('release_replay.json').open(" + repr(mode) + ") as stream:\n        " + operation
            candidate = self.source.replace("    Path('release_replay.json').write_text(json.dumps(payload))", replacement)
            _, identities, references = self.inspect(candidate)
            self.assertFalse(identities or references, (mode, operation))

    def test_impossible_open_modes_and_invalid_keywords_are_not_writers(self):
        for expression in ["Path('artifact_v1.json').open('rw')", "Path('artifact_v1.json').open('invalid')",
                           "Path('artifact_v1.json').open('x', unsupported=True)",
                           "Path('artifact_v1.json').open('x', 0, buffering=1)",
                           "open(Path('artifact_v1.json'), 'x', opener=fake)",
                           "Path('artifact_v1.json').write_text()",
                           "tarfile.open(Path('artifact_v1.tar.gz'), 'w:unknown')",
                           "tarfile.open(Path('artifact_v1.tar.gz'), 'w:gz', fileobj=other)"]:
            with self.subTest(expression=expression):
                self.assertFalse(written_names('from pathlib import Path\nimport tarfile\n' + expression))
        for mode in ['w', 'x', 'wb', 'w+b', 'bw', 'a']:
            self.assertEqual(written_names("from pathlib import Path\nPath('artifact_v1.json').open(" + repr(mode) + ')'),
                             {'artifact_v1.json'})


COPY_CORE = """from pathlib import Path
import hashlib
import json
def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def info(path):
    return {'path': str(path), 'sha256': sha(path), 'bytes': path.stat().st_size}
def write(path, value):
    Path(path).write_text(str(value))
"""
COPY_PRODUCER = """from pathlib import Path
import argparse
import shutil
from core import info, write
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    sources = [Path(__file__), Path(__file__).with_name('core.py'), Path('protocol_v2.md')]
    for p in sources:
        shutil.copyfile(p, out / 'code' / p.name)
    receipt = {'source_artifacts': [info(p) for p in sources]}
    write(out / 'manifest.json', receipt)
if __name__ == '__main__':
    main()
"""


class RecordedCopyContractsTests(unittest.TestCase):
    def test_fixed_copy_and_same_directory_record(self):
        self.assertEqual(copy_selectors(COPY_PRODUCER, 'manifest.json', {'core': COPY_CORE}),
                         [('code', [('source_artifacts', 0), ('source_artifacts', 1), ('source_artifacts', 2)])])

    def test_metadata_must_identify_the_actual_path_hash_and_size(self):
        variants = [
            COPY_CORE.replace("'path': str(path)", "'path': 'unrelated_v1.py'"),
            COPY_CORE.replace("'sha256': sha(path)", "'sha256': '0' * 64"),
            COPY_CORE.replace("'bytes': path.stat().st_size", "'bytes': 0"),
            COPY_CORE.replace("'sha256': sha(path)", "'sha256': sha('another.py')"),
            COPY_CORE.replace("def info(path):", "str = fake\ndef info(path):"),
            COPY_CORE.replace("def info(path):", "Path = fake\ndef info(path):"),
        ]
        for module in variants:
            with self.subTest(module=module):
                self.assertEqual(copy_selectors(COPY_PRODUCER, 'manifest.json', {'core': module}), [])

    def test_rebinding_wrong_iterator_and_unverified_writers_prove_nothing(self):
        self.assertEqual(copy_selectors(COPY_PRODUCER, 'manifest.json', {}), [])
        self.assertEqual(copy_selectors(COPY_PRODUCER, 'another.json', {'core': COPY_CORE}), [])
        variants = [
            COPY_PRODUCER.replace("    for p in sources:", "    return\n    for p in sources:"),
            COPY_PRODUCER.replace("    for p in sources:", "    raise ValueError()\n    for p in sources:"),
            COPY_PRODUCER.replace("    for p in sources:", "    try:\n        return\n    finally:\n        pass\n    for p in sources:"),
            COPY_PRODUCER.replace("    for p in sources:", "    try:\n        raise RuntimeError()\n    finally:\n        pass\n    for p in sources:"),
            COPY_PRODUCER.replace("    for p in sources:", "    if unknown:\n        return\n    else:\n        return\n    for p in sources:"),
            COPY_PRODUCER.replace('out = args.out.resolve()', 'out = fake'),
            COPY_PRODUCER.replace('shutil.copyfile(p,', 'fake.copyfile(p,'),
            COPY_PRODUCER.replace("for p in sources:\n", "for p in []:\n"),
            COPY_PRODUCER.replace("for p in sources:\n", "for p in sources[::0]:\n"),
            COPY_PRODUCER.replace('for p in sources]}', 'for p in others]}'),
            COPY_PRODUCER.replace("out / 'code' / p.name", "out / variable / p.name"),
            COPY_PRODUCER.replace("from core import info, write", "from core import info, write\nwrite = fake"),
            COPY_PRODUCER.replace("import shutil", "import shutil\nimport fake as shutil"),
            COPY_PRODUCER.replace("from core import info, write", "from core import info, write\nshutil.copyfile = fake"),
            COPY_PRODUCER.replace("if __name__ == '__main__':\n    main()", "if False:\n    main()"),
            COPY_PRODUCER.replace("[info(p) for p in sources]", "[fake(p) for p in sources]"),
            *[COPY_PRODUCER.replace("    write(out / 'manifest.json', receipt)",
                                    "    " + mutation.replace("\n", "\n    ") + "\n    write(out / 'manifest.json', receipt)")
              for mutation in ["receipt.update({'source_artifacts': []})", "receipt.clear()", "receipt.pop('source_artifacts')",
                               "alias = receipt\nalias.clear()", "receipt['source_artifacts'] = []"]],
        ]
        for source in variants:
            with self.subTest(source=source):
                self.assertEqual(copy_selectors(source, 'manifest.json', {'core': COPY_CORE}), [])


if __name__ == '__main__':
    unittest.main()
