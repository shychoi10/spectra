#!/usr/bin/env python3
"""Source identity, partial-query and item-release regressions.

Spec: feature-planning source/release contracts.
Ontology: collection and source-node identity remain part of the evidence key.
Cycle: synthetic source receipts -> actual helpers -> independent assertions.
No DB, model or pipeline call is made.
"""
import sys
import ast
import json
import re
import tempfile
from contextlib import redirect_stderr, redirect_stdout
import io
import types
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import planning_common as common
import bounds_probe
import feature_resolve
import wi_activity
import plan_doc
import check_feature_reader_contract as reader
import check_feature_corpus_boundary as boundary
import check_feature_wi_binding as wi_gate
import check_feature_layer_coverage as coverage
import check_feature_decidability as decidability


class SourceIntegrity(unittest.TestCase):
    def test_case_gate_workspace_is_cleaned_after_success_failure_and_interrupt(self):
        source = Path(__file__).with_name("test_case_gates.py")
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
        namespace = {"Path": Path, "tempfile": tempfile}
        exec(compile(ast.Module(body=[main], type_ignores=[]), str(source), "exec"), namespace)
        for outcome in (0, 1, RuntimeError("synthetic failure"), KeyboardInterrupt()):
            with self.subTest(outcome=outcome):
                created = []
                def run_cases():
                    work = namespace["WORK"]
                    created.append(work)
                    (work / "fixture.json").write_text("{}", encoding="utf-8")
                    if isinstance(outcome, BaseException):
                        raise outcome
                    return outcome
                namespace["_run_cases"] = run_cases
                if isinstance(outcome, BaseException):
                    with self.assertRaises(type(outcome)):
                        namespace["main"]()
                else:
                    self.assertEqual(namespace["main"](), outcome)
                self.assertEqual(len(created), 1)
                self.assertFalse(created[0].exists())

    def test_corpus_gate_rejects_invalid_and_unreadable_logs(self):
        with tempfile.TemporaryDirectory(prefix="spectra-corpus-log-") as tmp:
            case = Path(tmp)
            path = case / boundary.LOG_NAME
            for value in ([], None, 1, "text", True):
                with self.subTest(value=value):
                    path.write_text(json.dumps(value), encoding="utf-8")
                    row, = boundary.check_case(case)
                    self.assertEqual(row[:3], ("artifact.retrieval_log", "blocking", "FAIL"))
            path.write_bytes(b"\xff")
            self.assertEqual(boundary.check_case(case)[0][2], "FAIL")
            path.write_text('{"schema_version":4}', encoding="utf-8")
            read = Path.read_text
            def denied(p, *args, **kwargs):
                if p == path:
                    raise PermissionError("synthetic denied")
                return read(p, *args, **kwargs)
            with patch.object(Path, "read_text", denied):
                row, = boundary.check_case(case)
                self.assertEqual(row[:3], ("artifact.retrieval_log", "blocking", "FAIL"))
            self.assertEqual(boundary.check_case(case)[0][2], "PASS")

    def test_corpus_gate_requires_readable_utf8_body_and_recovers(self):
        with tempfile.TemporaryDirectory(prefix="spectra-corpus-body-") as tmp:
            case = Path(tmp)
            (case / boundary.LOG_NAME).write_text('{"schema_version":4}', encoding="utf-8")
            body = case / boundary.BODY_NAMES[0]
            body.write_text("ordinary body", encoding="utf-8")
            baseline = boundary.check_case(case)
            self.assertFalse(any(row[2] == "FAIL" for row in baseline))
            body.write_bytes(b"ordinary body\xff")
            self.assertIn(("artifact.body_readable", "blocking", "FAIL"),
                          [row[:3] for row in boundary.check_case(case)])
            body.write_text("ordinary body", encoding="utf-8")
            read = Path.read_text
            def denied(p, *args, **kwargs):
                if p == body:
                    raise PermissionError("synthetic denied")
                return read(p, *args, **kwargs)
            with patch.object(Path, "read_text", denied):
                self.assertIn(("artifact.body_readable", "blocking", "FAIL"),
                              [row[:3] for row in boundary.check_case(case)])
            self.assertEqual(boundary.check_case(case), baseline)

    def test_retained_case_absence_skips_but_invalid_logs_and_resolution_fail(self):
        source = Path(__file__).with_name("test_case_gates.py")
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_run_cases")
        def assigns(node, name):
            return isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets)
        start = next(i for i, n in enumerate(main.body) if assigns(n, "name_bad"))
        end = next(i for i, n in enumerate(main.body) if assigns(n, "fold_root"))
        code = compile(ast.Module(body=main.body[start:end], type_ignores=[]), str(source), "exec")
        with tempfile.TemporaryDirectory(prefix="retained-case-boundary-") as tmp:
            root = Path(tmp)
            fake_common = types.SimpleNamespace(CASES_ROOT=root,
                case_dir_for=lambda cid: root / cid,
                case_label=lambda path: path.name)
            def inspect():
                namespace = dict(planning_common=fake_common, json=json)
                output = io.StringIO()
                with redirect_stdout(output):
                    exec(code, namespace)
                return namespace["name_bad"], output.getvalue()
            failures, output = inspect()
            self.assertEqual(failures, [])
            self.assertIn("[SKIP] retained case logs absent", output)
            case = root / "case"
            case.mkdir()
            log = case / "retrieval_log.json"
            for raw in ("{broken", "[]", "{}", '{"case_id":0}'):
                log.write_text(raw, encoding="utf-8")
                failures, output = inspect()
                self.assertTrue(failures)
                self.assertNotIn("[SKIP] retained case logs absent", output)
            log.write_text('{"case_id":"case"}', encoding="utf-8")
            self.assertEqual(inspect()[0], [])
            fake_common.case_dir_for = lambda cid: root / "wrong"
            self.assertIn("해소:case", inspect()[0])

    def test_span_fixture_runs_own_unique_log_directories(self):
        source = Path(__file__).with_name("test_span_provenance_gate.py")
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        function = next(node for node in ast.walk(tree)
                        if isinstance(node, ast.FunctionDef) and node.name == "m_body_cache_cut")
        with tempfile.TemporaryDirectory(prefix="span-fixture-isolation-") as tmp:
            root = Path(tmp)
            logs = root / "logs"
            origin = logs / "origin"
            origin.mkdir(parents=True)
            body = "Source heading\n1> if configured:\n2> perform action"
            cache = {"chunk": [{"collection": "selected", "body": body}]}
            (origin / "bodies.json").write_text(json.dumps(cache), encoding="utf-8")
            (origin / "step0.json").write_text("{}", encoding="utf-8")
            existing = logs / "fp-span-gate-fixture-shared"
            existing.mkdir()
            sentinel = existing / "keep.txt"
            sentinel.write_text("other run", encoding="utf-8")
            case = root / "shared"
            case.mkdir()
            (case / "ledger.md").write_text("synthetic ledger", encoding="utf-8")
            fixture_gate = types.SimpleNamespace(
                LOG_NAME="retrieval_log.json", LEDGER_NAME="ledger.md",
                _receipts=lambda log: {"chunk": {"selected"}},
                _ledger_rows=lambda text: ([("source", {"id_column": "id"}, {"id": "chunk"}, 1)], True, {}),
                _cell=lambda row, key: row[key])
            fixture_common = types.SimpleNamespace(
                BODIES_NAME="bodies.json", log_dir_ro=lambda cid: logs / cid,
                body_text=common.body_text, body_entries=common.body_entries,
                body_collection=common.body_collection)
            planted = []
            namespace = dict(Path=Path, json=json, re=re, tempfile=tempfile,
                             planning_common=fixture_common, gate=fixture_gate,
                             plan_doc=types.SimpleNamespace(tree_depths=lambda text: [None, 1, 2]),
                             PLANTED=planted, FIXTURE_LOG_PREFIX="fp-span-gate-fixture-")
            exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), "exec"), namespace)
            for _ in range(2):
                (case / "retrieval_log.json").write_text(json.dumps({"case_id": "origin"}), encoding="utf-8")
                self.assertTrue(namespace["m_body_cache_cut"](case))
            self.assertEqual(len(set(planted)), 2)
            self.assertTrue(all(p.is_dir() for p in planted))
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "other run")
            self.assertEqual(json.loads((origin / "bodies.json").read_text()), cache)
            for path in planted:
                cut = json.loads((path / "bodies.json").read_text())
                self.assertEqual(cut["chunk"][0]["body"], "Source heading")
                self.assertTrue((path / "step0.json").is_symlink())

    def test_value_novelty_counts_route_and_undecided_verdict_separately(self):
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        function = next(node for node in tree.body
                        if isinstance(node, ast.FunctionDef) and node.name == "_value_novelty_rows")
        config = {
            "value_novelty": {"routes": {},
                              "route_cell": {"authored": "authored rule"}, "name_form": ".+"},
            "novelty": {"verdicts": {"undecided": "unresolved"},
                        "registry_surface": {}, "rule_cell": {}, "span_surface": {}},
        }
        namespace = {"re": re, "judgment_kind": config.__getitem__,
                     "plan_doc": types.SimpleNamespace(judgment_verdicts=lambda kid: {"undecided": "unresolved"}),
                     "_feature_release_span": lambda synth: (19, 19),
                     "_synth_rows": lambda *args: [{"item": "parameter", "novelty": {
                         "verdict": "undecided", "a": "source", "b": "comparison"}}],
                     "_para": lambda value: str(value or ""),
                     "_route_owner": lambda *args: ("owner", "actor"),
                     "_bound_site": lambda row: "0..7", "_ev_cell": lambda value: "evidence"}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), "exec"), namespace)
        result = namespace["_value_novelty_rows"]({
            "log": {"axes": [{"axis_id": "example"}]}, "synth": {}, "groups": {}, "actors": {}})
        self.assertEqual(result["stats"], {"total": 1, "undecided": 1,
                                         "authored": 1, "registry": 0, "out_of_scope": 0})

    def test_name_release_observation_does_not_infer_unsuffixed_introduction(self):
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == "_novelty_rows")
        records = {"bare": {"verdict": "bare_seen"},
                   "missing": {"verdict": "not_in_registry"}}
        for release in (18, 19, 20):
            records[str(release)] = {"verdict": "suffix_min_release", "min_release": release}
        namespace = {"judgment_kind": plan_doc.judgment_kind,
                     "release_registry": types.SimpleNamespace(verdict=records.__getitem__),
                     "_feature_release_span": lambda synth: (19, 19),
                     "_span_surface": lambda *args: "Rel-19",
                     "_owner_label": lambda ctx, owner: owner}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), "exec"), namespace)
        anchors = [{"anchor": key, "kind": "asn1_ie", "owners": ["owner"]}
                   for key in records]
        result = namespace["_novelty_rows"]({"synth": {}, "fallback": "owner"}, anchors)
        verdicts = {row[0].strip("`"): verdict
                    for verdict, row in result["per_owner"]["owner"]}
        self.assertEqual(verdicts, {"bare": "undecided", "missing": "undecided",
                                   "18": "pre_existing", "19": "feature_new",
                                   "20": "later_release"})
        text = " ".join(str(row) for _, row in result["per_owner"]["owner"])
        self.assertNotIn("신설", text)
        self.assertNotIn("이전부터 존재", text)
        self.assertEqual(result["stats"]["undecided"], 2)

    def test_value_introduction_requires_value_comparison_not_name_suffix(self):
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == "_value_novelty_rows")
        records = {"bare": {"verdict": "bare_seen"},
                   "missing": {"verdict": "not_in_registry"}}
        for release in (18, 19, 20):
            records[str(release)] = {"verdict": "suffix_min_release", "min_release": release}
        rows = [{"item": f"`{name}`", "evidence": ["source"]} for name in records]
        namespace = {"re": re, "plan_doc": plan_doc, "judgment_kind": plan_doc.judgment_kind,
                     "release_registry": types.SimpleNamespace(verdict=records.__getitem__),
                     "_synth_rows": lambda *args: rows, "_para": lambda v: str(v or ""),
                     "_route_owner": lambda *args: ("owner", "actor"),
                     "_bound_site": lambda row: "0..7", "_ev_cell": lambda ev: str(ev)}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), "exec"), namespace)
        ctx = {"log": {"axes": [{"axis_id": "example"}]}, "synth": {},
               "groups": {}, "actors": {}}
        result = namespace["_value_novelty_rows"](ctx)
        self.assertTrue(all(v == "undecided" for v, row in result["per_owner"]["owner"]))
        self.assertEqual(result["stats"]["registry"], 5)
        self.assertEqual(result["stats"]["undecided"], 5)
        authored = {"verdict": "feature_new", "a": "earlier clause", "b": "later clause",
                    "rule": "compare the two recorded value definitions",
                    "comparison": {"before": {"version": "Rel-17 V17.1.0", "evidence": ["before"]},
                                   "after": {"version": "Rel-18 V18.1.0", "evidence": ["after"]}}}
        rows[:] = [{"item": "parameter", "novelty": authored, "evidence": ["before", "after"]}]
        result = namespace["_value_novelty_rows"](ctx)
        self.assertEqual(result["per_owner"]["owner"][0][0], "feature_new")
        self.assertEqual(result["per_owner"]["owner"][0][1][1], "feature 범위에서 도입 확인")
        for key in ("a", "b", "rule"):
            with self.subTest(key=key):
                rows[0]["novelty"] = {k: v for k, v in authored.items() if k != key}
                with self.assertRaisesRegex(ValueError, "비교 근거"):
                    namespace["_value_novelty_rows"](ctx)
        rows[0]["novelty"] = authored
        self.assertEqual(namespace["_value_novelty_rows"](ctx)["stats"]["undecided"], 0)
        invalid_comparisons = [None, {}, {"before": authored["comparison"]["before"]},
            {**authored["comparison"], "extra": {}},
            {**authored["comparison"], "before": {"version": "", "evidence": ["before"]}},
            {**authored["comparison"], "before": {"version": "Rel-17", "evidence": []}},
            {**authored["comparison"], "before": {"version": "Rel-17", "evidence": ["uncited"]}},
            {**authored["comparison"], "before": authored["comparison"]["after"]}]
        for comparison in invalid_comparisons:
            with self.subTest(comparison=comparison):
                rows[0]["novelty"] = {**authored, "comparison": comparison}
                with self.assertRaisesRegex(ValueError, "비교 근거"):
                    namespace["_value_novelty_rows"](ctx)
        # Constant width or a configured-presence condition alone is not a dated comparison.
        rows[0]["novelty"] = {k: v for k, v in authored.items() if k != "comparison"}
        with self.assertRaisesRegex(ValueError, "비교 근거"):
            namespace["_value_novelty_rows"](ctx)
        rows[0]["novelty"] = {"verdict": "undecided", "a": "6 bits", "b": "Rel-18 only",
                              "rule": "prior version not checked"}
        self.assertEqual(namespace["_value_novelty_rows"](ctx)["stats"]["undecided"], 1)

    def test_synthesis_markdown_write_failure_preserves_target_and_cleans_temporary(self):
        from common import atomic_io
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "write_case")
        names = ["scope.md", "plan.md", "ledger.md"]
        namespace = {"Path": Path, "planning_common": common,
                     "SCOPE_NAME": names[0], "PLAN_NAME": names[1], "LEDGER_NAME": names[2],
                     "LOG_NAME": "log.json", "write_json": common.write_json,
                     "render_binding": lambda *args: {"synthetic": True},
                     "plan_split": types.SimpleNamespace(write_split=lambda case: None)}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), "exec"), namespace)
        with tempfile.TemporaryDirectory(prefix="synthesis-atomic-") as tmp:
            case = Path(tmp)
            for target in names:
                for error in (OSError("synthetic write failure"), KeyboardInterrupt()):
                    for operation in ("fsync", "replace"):
                        with self.subTest(target=target, error=type(error).__name__, operation=operation):
                            for name in names + ["log.json"]:
                                (case / name).write_text("previous", encoding="utf-8")
                            real = getattr(atomic_io.os, operation)
                            if operation == "replace":
                                def fail(*args):
                                    if Path(args[1]) == case / target:
                                        raise error
                                    return real(*args)
                            else:
                                count = 0
                                def fail(*args):
                                    nonlocal count
                                    count += 1
                                    if count == names.index(target) + 1:
                                        raise error
                                    return real(*args)
                            with patch.object(atomic_io.os, operation, fail):
                                with self.assertRaises(type(error)):
                                    namespace["write_case"](case, {}, "scope", "plan", "ledger")
                            self.assertEqual((case / target).read_text(), "previous")
                            self.assertEqual((case / "log.json").read_text(), "previous")
                            self.assertEqual(sorted(p.name for p in case.iterdir()),
                                             sorted(names + ["log.json"]))
                            namespace["write_case"](case, {}, "scope", "plan", "ledger")
                            self.assertEqual((case / target).read_text(), target.removesuffix(".md"))
                            self.assertEqual(json.loads((case / "log.json").read_text()),
                                             {"render_binding": {"synthetic": True}})

    def test_control_artifact_preserves_explicit_release_surface(self):
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        function = next(node for node in tree.body
                        if isinstance(node, ast.FunctionDef) and node.name == "_ctrl_hits")
        namespace = {"re": re, "plan_doc": plan_doc, "_ctrl_spans": plan_doc.artifact_spans,
                     "_ctrl_suffix": plan_doc.artifact_suffix_re,
                     "_ctrl_name_re": plan_doc.artifact_name_re,
                     "control_map": plan_doc.control_artifact_map}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), "exec"), namespace)
        registry = {"rrc_ie": {"fixture-Content": ("fixture-Content-v1900", ["definition"], "resolution")}}
        rows = [
            ("fixture-Content-r18", "fixture-Content-r18 fixture-Content-v1900", ["fixture-Content-r18"], []),
            ("fixture-Content-r18", "fixture-Content-v1900", [], ["fixture-Content-r18"]),
            ("fixture-Content-r18", "other-Value-v1900", [], ["fixture-Content-r18"]),
            ("fixture-Content-r18 fixture-Content-v1900", "fixture-Content-r18 fixture-Content-v1900",
             ["fixture-Content-r18", "fixture-Content-v1900"], []),
            ("fixture-Content-r18 fixture-Content-v1900", "fixture-Content-r18",
             ["fixture-Content-r18"], ["fixture-Content-v1900"]),
            ("fixture-Content", "fixture-Content-r18 fixture-Content-v1900", ["fixture-Content-v1900"], []),
            ("fixture-Content-r18 other-Value-v1900", "fixture-Content-r18 fixture-Content-v1900",
             ["fixture-Content-r18"], []),
        ]
        for text, body, expected, missing in rows:
            with self.subTest(text=text, body=body):
                per_kind, unresolved, sites = namespace["_ctrl_hits"](
                    {"text": text, "evidence": ["body"]}, ["rrc_ie"], registry, {"body": body})
                self.assertEqual(per_kind["rrc_ie"], expected)
                self.assertEqual(unresolved["rrc_ie"], missing)
                self.assertEqual(sites, ["definition"] if expected else [])

    def test_artifact_mentions_exclude_only_explicit_nonuse_occurrences(self):
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_ctrl_hits")
        namespace = {"re": re, "plan_doc": plan_doc, "_ctrl_spans": plan_doc.artifact_spans,
                     "_ctrl_suffix": plan_doc.artifact_suffix_re,
                     "_ctrl_name_re": plan_doc.artifact_name_re,
                     "control_map": plan_doc.control_artifact_map}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), "exec"), namespace)
        reg = {"rrc_ie": {name: (name, ["source"], "resolution") for name in ("fixture-A", "fixture-B")}}
        cases = [
            ("fixture-A 수신이 없으므로 fixture-B 사용", "fixture-A 수신이 없으므로", "not_used", ["fixture-B"]),
            ("구 방식 fixture-A 대신 fixture-B 사용", "구 방식 fixture-A 대신", "background", ["fixture-B"]),
            ("fixture-A가 없으면 fixture-A를 전송", None, None, ["fixture-A"]),
            ("fixture-A 미사용; 이후 fixture-A 전송", "fixture-A 미사용", "not_used", ["fixture-A"]),
        ]
        for text, quote, role, expected in cases:
            step = {"text": text, "evidence": ["body"]}
            if quote:
                step["artifact_mentions"] = [{"kind": "rrc_ie", "name": "fixture-A", "role": role, "verbatim": quote}]
            with self.subTest(text=text):
                got, missing, _ = namespace["_ctrl_hits"](step, ["rrc_ie"], reg,
                                                              {"body": "fixture-A fixture-B"})
                self.assertEqual(got["rrc_ie"], expected)
                self.assertEqual(missing["rrc_ie"], [])
        got, missing, _ = namespace["_ctrl_hits"](
            {"text": "fixture-A 미사용; fixture-B 전송", "evidence": ["body"],
             "artifact_mentions": [{"kind": "rrc_ie", "name": "fixture-A", "role": "not_used", "verbatim": "fixture-A 미사용"}]},
            ["rrc_ie"], reg, {"body": "fixture-A"})
        self.assertEqual(got["rrc_ie"], [])
        self.assertEqual(missing["rrc_ie"], ["fixture-B"])

    def test_artifact_mentions_reject_ambiguous_or_invalid_annotations(self):
        mention = {"kind": "rrc_ie", "name": "fixture-A", "role": "not_used", "verbatim": "fixture-A 없음"}
        invalid = [
            ("fixture-A 없음", {**mention, "unknown": "x"}),
            ("fixture-A 없음", {**mention, "kind": "unknown"}),
            ("fixture-A 없음", {**mention, "role": "condition"}),
            ("fixture-A 없음", {**mention, "name": "fixture-B"}),
            ("fixture-A 없음", {**mention, "verbatim": "missing"}),
            ("fixture-A 없음; fixture-A 없음", mention),
            ("fixture-A 없음", {**mention, "name": 1}),
        ]
        for text, bad in invalid:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                plan_doc.artifact_nonuse_spans({"text": text, "artifact_mentions": [bad]})
        for bad in ([mention, mention], [mention, {**mention, "verbatim": "fixture-A"}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                plan_doc.artifact_nonuse_spans({"text": "fixture-A 없음", "artifact_mentions": bad})
        for bad in (None, {}, "fixture-A"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                plan_doc.artifact_nonuse_spans({"text": "fixture-A 없음", "artifact_mentions": bad})

    def test_control_artifact_displays_grounded_and_unresolved_names_together(self):
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name in {"_ctrl_hits", "_ctrl_block"}]
        captured, captured_columns = [], []
        def table(columns, alignment, rows):
            captured_columns.extend(columns)
            captured.extend(rows)
            return []
        namespace = {"re": re, "plan_doc": plan_doc,
                     "_ctrl_spans": plan_doc.artifact_spans,
                     "_ctrl_suffix": plan_doc.artifact_suffix_re,
                     "_ctrl_name_re": plan_doc.artifact_name_re,
                     "control_map": plan_doc.control_artifact_map,
                     "_table": table, "_note": lambda text: [],
                     "_para": str, "_first_sentence": str,
                     "_ev_cell": lambda ids: ", ".join(f"`{item}`" for item in ids)}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), namespace)
        registry = {"rrc_ie": {
            "fixture-Found": ("fixture-Found-r18", ["definition-found"], "resolution"),
            "fixture-Missing": ("fixture-Missing-r18", ["definition-missing"], "resolution")}}
        namespace["_ctrl_block"]({"steps": [{
            "text": "fixture-Found-r18 fixture-Missing-r18", "evidence": ["body"]}]},
            "ue", registry, {"body": "fixture-Found-r18"})
        self.assertEqual(len(captured), 1)
        cell = captured[0][2]
        self.assertIn("`fixture-Found-r18`", cell)
        self.assertIn("`fixture-Missing-r18`", cell)
        self.assertIn(plan_doc.artifact_unmapped_state(
            "named_but_unresolved", column="RRC IE", names="`fixture-Missing-r18`"), cell)
        self.assertEqual(captured[0][-1], "`definition-found`")
        self.assertEqual(plan_doc.artifact_grounded_names("RRC IE", cell), ["fixture-Found-r18"])
        declaration = plan_doc.control_artifact_map()
        entry = {"table": {"line": 1, "columns": captured_columns, "rows": captured}, "steps": {}}
        self.assertEqual([item["name"] for item in plan_doc.artifact_cells(entry)],
                         ["fixture-Found-r18"])
        with patch.object(plan_doc, "artifact_tables", return_value=[entry]), \
                patch.object(reader, "_definition_registry", return_value=(registry, "")):
            self.assertEqual(reader.check_artifact_unmapped_axis(Path("."), None)[2], "PASS")
            captured[0][2] = cell.replace("fixture-Missing-r18", "fixture-Unknown-r18")
            self.assertEqual(reader.check_artifact_unmapped_axis(Path("."), None)[2], "FAIL")
        captured[0][2] = cell
        render = declaration["render"]
        note = str(render["coverage_form"]).format(label=render["coverage_label"], steps=1, covered=1)
        entry["lane"] = {"head": {"body": ["", note], "line": 0}, "name": "fixture"}
        with patch.object(plan_doc, "artifact_tables", return_value=[entry]):
            self.assertEqual(reader.check_artifact_coverage(types.SimpleNamespace(code=[False] * 3))[2],
                             "PASS")
        for role in ("background", "not_used"):
            captured.clear(); captured_columns.clear()
            namespace["_ctrl_block"]({"steps": [{
                "text": "fixture-Found-r18 없음", "evidence": ["body"],
                "artifact_mentions": [{"kind": "rrc_ie", "name": "fixture-Found-r18",
                                       "role": role, "verbatim": "fixture-Found-r18 없음"}]}]},
                "ue", registry, {"body": "fixture-Found-r18"})
            nonuse_cell = captured[0][2]
            self.assertEqual(plan_doc.artifact_unmapped_read("RRC IE", nonuse_cell),
                             (role, ["fixture-Found-r18"]))
            self.assertEqual(plan_doc.artifact_grounded_names("RRC IE", nonuse_cell), [])
            self.assertEqual(plan_doc.artifact_cells(entry), [])
            entry["lane"]["head"]["body"] = ["", str(render["coverage_form"]).format(
                label=render["coverage_label"], steps=1, covered=0)]
            with patch.object(plan_doc, "artifact_tables", return_value=[entry]), \
                    patch.object(reader, "_definition_registry", return_value=(registry, "")):
                self.assertEqual(reader.check_artifact_unmapped_axis(Path("."), None)[2], "PASS")
                self.assertEqual(reader.check_artifact_coverage(types.SimpleNamespace(code=[False] * 3))[2], "PASS")
                captured[0][2] = nonuse_cell.replace("fixture-Found-r18", "fixture-Unknown-r18")
                self.assertEqual(reader.check_artifact_unmapped_axis(Path("."), None)[2], "FAIL")
                captured[0][2] = nonuse_cell
            import feature_ui_model
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)
                lines = ["| " + " | ".join(map(str, captured_columns)) + " |",
                         "| " + " | ".join("---" for _ in captured_columns) + " |",
                         "| " + " | ".join(map(str, captured[0])) + " |"]
                (path / plan_doc.PLAN_NAME).write_text("\n".join(lines), encoding="utf-8")
                self.assertEqual(feature_ui_model.anchor_rows(path), [])
            captured.clear(); captured_columns.clear()
            namespace["_ctrl_block"]({"steps": [{
                "text": "fixture-Found-r18 없음; 이후 fixture-Found-r18 사용", "evidence": ["body"],
                "artifact_mentions": [{"kind": "rrc_ie", "name": "fixture-Found-r18",
                                       "role": role, "verbatim": "fixture-Found-r18 없음"}]}]},
                "ue", registry, {"body": "fixture-Found-r18"})
            self.assertEqual(plan_doc.artifact_grounded_names("RRC IE", captured[0][2]), ["fixture-Found-r18"])
            self.assertEqual([r["name"] for r in plan_doc.artifact_cells(entry)], ["fixture-Found-r18"])

    def test_bounds_receipts_keep_collection_identity_and_remove_true_duplicates(self):
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        function = next(node for node in tree.body
                        if isinstance(node, ast.FunctionDef) and node.name == "_bounds_receipts")
        namespace = {}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), "exec"), namespace)
        first = {"collection": "alpha", "chunkId": "shared", "raw": "0..7"}
        second = dict(first, collection="beta")
        third = dict(first, collection="gamma")
        rows = namespace["_bounds_receipts"]({
            "identifier": "parameter", "range_receipts": [first, first, second],
            "symbols": [{"symbol": "upperBound", "receipts": [second, third, third]}]})
        self.assertEqual([(row["collection"], row["of"]) for row in rows],
                         [("alpha", "parameter"), ("beta", "parameter"),
                          ("gamma", "upperBound")])

    def test_unrecovered_parameter_requires_its_own_query_identifier(self):
        table = {"line": 0, "columns": ["item", "min", "max"],
                 "rows": [["`foo`", "not_recovered", "not_recovered"]]}
        with patch.object(decidability, "_bounds_cfg", return_value=(
                table["columns"], ["min", "max"], {"not_recovered": "not_recovered"})), \
                patch.object(plan_doc, "bounds_identifier_re", return_value=re.compile(r"foo")), \
                patch.object(plan_doc, "bounds_item_column", return_value="item"), \
                patch.object(decidability, "item_blocks", return_value=[(
                    {"axis_id": "example", "title": "Example"}, {"line": 0})]), \
                patch.object(decidability, "block_tables", return_value=[table]), \
                patch.object(plan_doc, "bounds_identifiers", return_value=["foo"]):
            for query, status in [("otherfoo", "FAIL"), ("foo-r19", "FAIL"),
                                  ("other-foo", "FAIL"), ("foo", "PASS"),
                                  ("parameter FOO bounds", "PASS")]:
                with self.subTest(query=query):
                    log = {"bounds_probes": [{"query": query}]}
                    self.assertEqual(decidability.check_bounds_probe(None, [], log)[2], status)

    def test_semantic_evidence_requires_a_finite_positive_score(self):
        scores = [None, "NaN", "Infinity", "-Infinity", -1, 0, True, False, 1 << 10000, "0.25"]
        hits = [{"score": score, "chunkId": str(index)} for index, score in enumerate(scores)]
        self.assertEqual(coverage._semantic_scored({"probes": [{"kind": "semantic", "hits": hits}]}),
                         [hits[-1]])
        for score in ("NaN", "Infinity", "-Infinity"):
            self.assertIsNone(coverage._float_or_none(score))

    def test_empty_overview_table_cannot_pass_zero_count_comparisons(self):
        with tempfile.TemporaryDirectory(prefix="spectra-overview-counts-") as temporary:
            case = Path(temporary)
            plan = case / coverage.PLAN_NAME
            with patch.object(coverage.plan_doc, "overview_table", return_value={
                    "columns": ["Axis", "Count"], "axis_column": "Axis"}), \
                    patch.object(coverage.plan_doc, "overview_count_paths", return_value={"Count": "count"}):
                plan.write_text("| Axis | Count |\n|---|---|\n", encoding="utf-8")
                self.assertEqual(coverage._overview_counts(case, [])[0][2], "FAIL")
                plan.write_text("| Axis | Count |\n|---|---|\n| `example_axis` | 3 |\n", encoding="utf-8")
                with patch.object(coverage, "AXIS_CELL_RE", re.compile(r"`([^`]+)`")):
                    self.assertEqual(coverage._overview_counts(case, [("example_axis", {"count": 3})])[0][2], "PASS")
                    for count in (True, 3.8, -1, "3.8", "9" * 5000, None, {}, []):
                        with self.subTest(count=count):
                            self.assertEqual(coverage._overview_counts(
                                case, [("example_axis", {"count": count})])[0][2], "FAIL")
                    self.assertEqual(coverage._overview_counts(
                        case, [("example_axis", {"count": "3"})])[0][2], "PASS")

    def test_coverage_rejects_malformed_logs_and_recovers_input_precondition(self):
        variants = [[], None, True, 4, "text", {}, {"schema_version": 4.0, "axes": []},
                    {"schema_version": 4}, {"schema_version": 4, "axes": {}},
                    {"schema_version": 4, "axes": [None]},
                    {"schema_version": 4, "axes": [{"axis_id": []}]},
                    {"schema_version": 4, "axes": [{"axis_id": "  "}]}]
        for field, values in {"specs": [None, {}, [None]], "probes": [None, {}, [None]],
                              "census": [None, {}, [None]]}.items():
            variants.extend({"schema_version": 4, "axes": [{"axis_id": "example", field: value}]}
                            for value in values)
        for probe in ({"hits": None}, {"hits": {}}, {"hits": [None]},
                      {"collection": []}, {"hits": [{"spec": []}]}):
            variants.append({"schema_version": 4, "axes": [{"axis_id": "example", "probes": [probe]}]})
        for counters in ({}, {"matched": 0, "total": True}, {"matched": False, "total": 3},
                         {"matched": -1, "total": 3}, {"matched": 4, "total": 3},
                         {"matched": 0.8, "total": 3}, {"matched": 0, "total": "3.0"},
                         {"matched": 0, "total": 3, "identity": "false"}):
            variants.append({"schema_version": 4, "axes": [{"axis_id": "example", "census": [counters]}]})
        # 이 최소 로그는 입력 전제만 충족한다. 축 universe·본문 검사는 별도 실패로 남는다.
        valid = '{"schema_version":4,"axes":[]}'
        with tempfile.TemporaryDirectory(prefix="spectra-coverage-input-") as tmp:
            case = Path(tmp)
            path = case / coverage.LOG_NAME
            path.write_text(valid, encoding="utf-8")
            baseline = coverage.check_case(case)
            self.assertEqual(baseline[0][2], "PASS")
            for raw in [b"{", b"\xff", *(json.dumps(value).encode() for value in variants)]:
                with self.subTest(raw=raw):
                    path.write_bytes(raw)
                    row, = coverage.check_case(case)
                    self.assertEqual(row[:3], ("artifact.retrieval_log", "blocking", "FAIL"))
                    with patch.object(sys, "argv", ["coverage", "--case-dir", str(case)]), \
                            redirect_stdout(io.StringIO()):
                        self.assertEqual(coverage.main(), 1)
                    path.write_text(valid, encoding="utf-8")
                    self.assertEqual(coverage.check_case(case), baseline)
            read = Path.read_text
            def denied(p, *args, **kwargs):
                if p == path:
                    raise PermissionError("synthetic read error")
                return read(p, *args, **kwargs)
            with patch.object(Path, "read_text", denied):
                self.assertEqual(coverage.check_case(case)[0][2], "FAIL")
            self.assertEqual(coverage.check_case(case), baseline)

    def test_coverage_full_synthetic_contract_rejects_coerced_values_and_recovers(self):
        # 기존 합성 fixture를 재사용한다. 실서비스의 파티션 조회는 빈 응답 stub으로 고정한다.
        with patch.object(common, "spec_partitions", return_value=[]):
            import test_case_gates as fixtures
            with tempfile.TemporaryDirectory(prefix="spectra-coverage-contract-") as tmp:
                case = Path(tmp)
                original = fixtures.build_log()
                def write(log):
                    fixtures.write_case(case, log, fixtures.build_scope(original),
                                        fixtures.build_plan(original), fixtures.build_ledger())
                def cli():
                    with patch.object(sys, "argv", ["coverage", "--case-dir", str(case)]), \
                            redirect_stdout(io.StringIO()):
                        return coverage.main()
                write(original)
                baseline = coverage.check_case(case)
                self.assertTrue(baseline)
                self.assertTrue(all(row[2] == "PASS" for row in baseline), baseline)
                self.assertEqual(cli(), 0)
                for field, value, check in (
                    ("count", True, "overview.count_column_matches_log"),
                    ("count", original["axes"][0]["serialized"]["used_hits"] + 0.8,
                     "overview.count_column_matches_log"),
                    ("score", True, "axis.semantic_evidence"),
                ):
                    with self.subTest(field=field, value=value):
                        damaged = json.loads(json.dumps(original))
                        entry = damaged["axes"][0]
                        if field == "count":
                            entry["serialized"]["used_hits"] = value
                        else:
                            # dropped hit도 의미검색 실행의 증거다. 유효 점수가 남지 않게 모두 바꾼다.
                            for hit in entry["probes"][0]["hits"]:
                                hit["score"] = value
                        write(damaged)
                        self.assertEqual(next(row[2] for row in coverage.check_case(case)
                                              if row[0] == check), "FAIL")
                        self.assertEqual(cli(), 1)
                        write(original)
                        self.assertEqual(coverage.check_case(case), baseline)
                        self.assertEqual(cli(), 0)

    def test_coverage_requires_disclosures_and_census_claims_outside_code_fences(self):
        with patch.object(common, "spec_partitions", return_value=[]):
            import test_case_gates as fixtures
            log = fixtures.build_log()
            plan = fixtures.build_plan(log)
            present = [(axis["axis_id"], axis) for axis in log["axes"]]
            with tempfile.TemporaryDirectory(prefix="spectra-coverage-fence-") as tmp:
                case = Path(tmp)
                path = case / coverage.PLAN_NAME
                checks = ((coverage._zero_recovery_disclosed, common.zero_recovery_policy),
                          (coverage._cross_axis_only_disclosed, common.cross_axis_only_policy))
                for check, policy in checks:
                    with self.subTest(check=check.__name__):
                        marker = policy()["marker"]
                        self.assertTrue(any(marker in line for line in plan.splitlines()))
                        for fence in ("```", "~~~", "````"):
                            path.write_text("\n".join(
                                f"{fence}text\n{line}\n{fence}" if marker in line else line
                                for line in plan.splitlines()), encoding="utf-8")
                            self.assertEqual(check(case, present)[0][2], "FAIL")
                            path.write_text(plan, encoding="utf-8")
                            self.assertEqual(check(case, present)[0][2], "PASS")
                axis = log["axes"][0]
                marker = common.axis_title_correspondence()["absence_marker"]
                heading = f"### Example `{axis['axis_id']}`\n근거 상태: 표준 근거 있음\n"
                census = {"verdict": common.VERDICT_ABSENT, "census": [{
                    "identity": True, "spec": "1.001", "collection": "synthetic",
                    "matched": 0, "total": 2}]}
                claim = common.census_claims(census["census"])
                for fence in ("```", "~~~", "````"):
                    with self.subTest(fence=fence):
                        for wrapped, status in ((True, "FAIL"), (False, "PASS")):
                            text = f"{fence}text\n{marker}\n{fence}" if wrapped else marker
                            path.write_text(heading + text, encoding="utf-8")
                            self.assertEqual(coverage._declared_spec_cited(
                                case, [(axis["axis_id"], axis)])[1][2], status)
                            text = f"{fence}text\n{claim}\n{fence}" if wrapped else claim
                            path.write_text(text, encoding="utf-8")
                            self.assertEqual(coverage._census_body_claim(
                                case, [("example", census)])[0][2], status)

    def test_decidability_rejects_malformed_inputs_and_recovers_with_one_body_read(self):
        import test_reader_contract_gates as fixtures
        valid_log = fixtures.build_log()
        valid_bodies = fixtures.build_bodies()
        variants = [[], None, True, 4, "text", {"case_id": []}, {"axes": None},
                    {"axes": [None]}, {"axes": [{"axis_id": []}]},
                    {"axes": [{"specs": {}}]}, {"axes": [{"specs": [None]}]},
                    {"axes": [{"probes": None}]}, {"axes": [{"probes": [None]}]},
                    {"axes": [{"probes": [{"query": []}]}]},
                    {"axes": [{"probes": [{"hits": [None]}]}]},
                    {"bounds_probes": [None]}, {"bounds_probes": [{"query": {}}]}]
        bad_bodies = [[], None, 3, {"bodies": None}, {"bodies": []},
                      {"bodies": {"chunk": None}}, {"bodies": {"chunk": [None]}},
                      {"bodies": {"chunk": {"body": "text", "axis_id": []}}}]
        with tempfile.TemporaryDirectory(prefix="spectra-decidability-input-") as tmp:
            case = Path(tmp)
            logs = case / "logs"
            logs.mkdir()
            log = case / plan_doc.LOG_NAME
            body = logs / decidability.BODIES_NAME
            page = case / plan_doc.PLAN_NAME
            page.write_text(fixtures.build_plan(), encoding="utf-8")
            def restore():
                log.write_text(json.dumps(valid_log), encoding="utf-8")
                body.write_text(json.dumps(valid_bodies), encoding="utf-8")
            def cli():
                with patch.object(sys, "argv", ["decidability", "--case-dir", str(case)]), \
                        redirect_stdout(io.StringIO()):
                    return decidability.main()
            with patch.object(common, "log_dir_ro", return_value=logs):
                restore()
                read = Path.read_text
                reads = []
                def counted(path, *args, **kwargs):
                    if path == body:
                        reads.append(path)
                    return read(path, *args, **kwargs)
                with patch.object(Path, "read_text", counted), \
                        patch.object(decidability, "_attribution_walk",
                                     wraps=decidability._attribution_walk) as walk:
                    baseline = decidability.check_case(case)
                self.assertFalse(any(row[2] == "FAIL" for row in baseline), baseline)
                self.assertEqual(len(reads), 1)
                walk.assert_called_once()
                self.assertEqual(cli(), 0)
                for path, values in ((log, variants), (body, bad_bodies)):
                    for raw in [b"{", b"\xff", *(json.dumps(value).encode() for value in values)]:
                        with self.subTest(path=path.name, raw=raw):
                            path.write_bytes(raw)
                            row, = decidability.check_case(case)
                            self.assertEqual(row[:3], ("artifact.case_inputs", "blocking", "FAIL"))
                            self.assertEqual(cli(), 1)
                            restore()
                            self.assertEqual(decidability.check_case(case), baseline)
                            self.assertEqual(cli(), 0)
                for target in (page, log, body):
                    for error in (PermissionError("synthetic read failure"), KeyboardInterrupt()):
                        def denied(path, *args, **kwargs):
                            if path == target:
                                raise error
                            return read(path, *args, **kwargs)
                        with self.subTest(target=target.name, error=type(error).__name__):
                            with patch.object(Path, "read_text", denied):
                                if isinstance(error, KeyboardInterrupt):
                                    with self.assertRaises(KeyboardInterrupt):
                                        decidability.check_case(case)
                                else:
                                    self.assertEqual(decidability.check_case(case)[0][2], "FAIL")
                                    self.assertEqual(cli(), 1)
                            self.assertEqual(decidability.check_case(case), baseline)
                page.write_bytes(fixtures.build_plan().encode() + b"\xff")
                self.assertEqual(decidability.check_case(case)[0][:3],
                                 ("artifact.plan_doc", "blocking", "FAIL"))
                page.write_text(fixtures.build_plan(), encoding="utf-8")
                # 두 실행 사이에 바뀐 캐시를 읽는다. 실행 간 전역 캐시를 남기지 않는다.
                body.write_text("{}", encoding="utf-8")
                self.assertEqual(next(row[2] for row in decidability.check_case(case)
                                      if row[0] == "actor.cue_in_evidence_body"), "SKIP")
                restore()
                self.assertEqual(decidability.check_case(case), baseline)
                self.assertEqual(cli(), 0)

    def test_decidability_optional_input_slots_distinguish_absence_from_invalid_paths(self):
        import test_reader_contract_gates as fixtures
        with tempfile.TemporaryDirectory(prefix="spectra-decidability-slots-") as tmp:
            case = Path(tmp)
            logs = case / "logs"
            logs.mkdir()
            log = case / plan_doc.LOG_NAME
            body = logs / decidability.BODIES_NAME
            (case / plan_doc.PLAN_NAME).write_text(fixtures.build_plan(), encoding="utf-8")

            def restore():
                log.write_text(json.dumps(fixtures.build_log()), encoding="utf-8")
                body.write_text(json.dumps(fixtures.build_bodies()), encoding="utf-8")

            def cli():
                with patch.object(sys, "argv", ["decidability", "--case-dir", str(case)]), \
                        redirect_stdout(io.StringIO()):
                    return decidability.main()

            with patch.object(common, "log_dir_ro", return_value=logs):
                restore()
                baseline = decidability.check_case(case)
                self.assertFalse(any(row[2] == "FAIL" for row in baseline), baseline)
                self.assertEqual(cli(), 0)
                for path in (log, body):
                    for kind in ("directory", "dangling_symlink", "directory_symlink"):
                        with self.subTest(path=path.name, kind=kind):
                            path.unlink()
                            target = case / "slot-target"
                            if kind == "directory":
                                path.mkdir()
                            else:
                                if kind == "directory_symlink":
                                    target.mkdir()
                                path.symlink_to(target)
                            try:
                                rows = decidability.check_case(case)
                                self.assertEqual([row[:3] for row in rows],
                                                 [("artifact.case_inputs", "blocking", "FAIL")])
                                self.assertEqual(cli(), 1)
                                self.assertTrue(path.is_dir() or path.is_symlink())
                            finally:
                                if path.is_symlink():
                                    path.unlink()
                                else:
                                    path.rmdir()
                                if target.is_dir():
                                    target.rmdir()
                                restore()
                            self.assertEqual(decidability.check_case(case), baseline)
                            self.assertEqual(cli(), 0)
                    # 실제 부재는 선택 입력의 기존 PASS/SKIP 규약을 유지한다.
                    path.unlink()
                    rows = decidability.check_case(case)
                    self.assertEqual(next(row[2] for row in rows
                                          if row[0] == "artifact.case_inputs"), "PASS")
                    self.assertEqual(cli(), 0)
                    restore()
                    # 유효한 파일을 가리키는 링크는 기존 파일 입력과 동일하게 읽는다.
                    target = case / "valid-slot-target.json"
                    path.rename(target)
                    path.symlink_to(target)
                    try:
                        self.assertEqual(decidability.check_case(case), baseline)
                        self.assertEqual(cli(), 0)
                    finally:
                        path.unlink()
                        target.rename(path)
                    self.assertEqual(decidability.check_case(case), baseline)
                    stat_path = Path.stat
                    for error in (PermissionError("synthetic stat failure"), KeyboardInterrupt()):
                        def denied(candidate, *args, **kwargs):
                            if candidate == path:
                                raise error
                            return stat_path(candidate, *args, **kwargs)
                        with self.subTest(path=path.name, error=type(error).__name__):
                            with patch.object(Path, "stat", denied):
                                if isinstance(error, KeyboardInterrupt):
                                    with self.assertRaises(KeyboardInterrupt):
                                        decidability.check_case(case)
                                else:
                                    self.assertEqual(decidability.check_case(case)[0][:3],
                                                     ("artifact.case_inputs", "blocking", "FAIL"))
                                    self.assertEqual(cli(), 1)
                            self.assertEqual(decidability.check_case(case), baseline)
                            self.assertEqual(cli(), 0)

    def test_decidability_completion_header_without_rows_fails_and_recovers(self):
        import test_reader_contract_gates as fixtures
        document = plan_doc.Doc(fixtures.build_plan())
        heads = decidability.axis_heads(document)
        tables = decidability._completion_tables(document, heads)
        self.assertTrue(tables)
        self.assertEqual(decidability.check_completion_entry(document, heads)[2], "PASS")
        empty = [(section, dict(table, rows=[])) for section, table in tables]
        with patch.object(decidability, "_completion_tables", return_value=empty):
            self.assertEqual(decidability.check_completion_entry(document, heads)[2], "FAIL")
        self.assertEqual(decidability.check_completion_entry(document, heads)[2], "PASS")

    def test_decidability_invalid_step_numbers_fail_without_conversion_crashes(self):
        import test_reader_contract_gates as fixtures
        document = plan_doc.Doc(fixtures.build_plan())
        heads = decidability.axis_heads(document)
        lanes = decidability._lane_steps(document)
        self.assertTrue(lanes)
        tables = decidability._completion_tables(document, heads)
        self.assertEqual(decidability.check_completion_anchor(document, heads)[2], "PASS")
        lane = next(iter(lanes))
        anchor_column = plan_doc.completion_column("anchor")
        separator = plan_doc.completion_criteria()["table"]["anchor_separator"]
        for value in ("²", "9" * 5000):
            with self.subTest(value=value):
                damaged = []
                for section, table in tables:
                    rows = [list(row) for row in table["rows"]]
                    for row in rows:
                        row[table["columns"].index(anchor_column)] = f"{lane}{separator}{value}"
                    damaged.append((section, dict(table, rows=rows)))
                with patch.object(decidability, "_completion_tables", return_value=damaged):
                    self.assertEqual(decidability.check_completion_anchor(document, heads)[2], "FAIL")
                # 실제 단계 표를 읽는 쪽도 같은 숫자 변환을 적용한다.
                with patch.object(plan_doc, "procedure_order", return_value={
                        "step_table": {"columns": ["number"]}}), \
                        patch.object(plan_doc, "step_column", return_value="number"), \
                        patch.object(plan_doc, "lane_sections", return_value=[{
                            "head": {"line": 0, "end": 1}, "name": "lane"}]), \
                        patch.object(plan_doc, "tables", return_value=[{
                            "columns": ["number"], "rows": [[value], ["1"]]}]):
                    self.assertEqual(decidability._lane_steps(document), {"lane": {1}})
                self.assertEqual(decidability.check_completion_anchor(document, heads)[2], "PASS")

    def test_long_code_fence_preserves_inner_examples_and_actual_heading(self):
        lines = ["````python", "```", "## example", "````", "## actual"]
        self.assertEqual(plan_doc.fence_mask(lines), [True, True, True, True, False])
        self.assertEqual([head["title"] for head in plan_doc.Doc("\n".join(lines)).heads], ["actual"])
        for lines, expected in [
                (["~~~", "~~~~", "plain"], [True, True, False]),
                (["```", "``` not a closing fence", "## inside", "```", "plain"],
                 [True, True, True, True, False]),
                (["```", "~~~", "## inside", "```", "plain"], [True, True, True, True, False]),
                (["    ```", "plain"], [False, False])]:
            with self.subTest(lines=lines):
                self.assertEqual(plan_doc.fence_mask(lines), expected)

    def test_parameter_bounds_require_whole_identifier_before_range(self):
        for other in ("otherfoo", "fooOther", "other-foo", "foo-r19", "_foo"):
            with self.subTest(other=other):
                self.assertIsNone(plan_doc.attached_range("foo", f"{other} INTEGER (0..7)"))
                self.assertEqual(plan_doc.grounding_ranges("foo", f"{other}: N={{0..7}}"),
                                 {"attached": [], "prose": []})
        self.assertEqual(plan_doc.attached_range("foo", "foo INTEGER (0..7)")["raw"], "0..7")
        self.assertEqual(plan_doc.grounding_ranges("foo", "`foo`: N={0..7}")["prose"], ["0..7"])

    def test_wi_evidence_counts_are_unique_integer_subset_counts(self):
        with tempfile.TemporaryDirectory(prefix="spectra-wi-counts-") as temporary:
            case = Path(temporary)
            (case / "00_feature_scope.md").write_text("example Rel-19", encoding="utf-8")
            valid = {"wg": "RAN2", "tdoc_count": 3, "cr_count": 1}
            variants = [([valid], "PASS"),
                        ([dict(valid, tdoc_count="3", cr_count="1")], "PASS"),
                        ([dict(valid, tdoc_count=3.8)], "FAIL"),
                        ([dict(valid, tdoc_count=True)], "FAIL"),
                        ([dict(valid, tdoc_count=0, cr_count=1)], "FAIL"),
                        ([dict(valid, cr_count=4)], "FAIL"),
                        ([valid, valid], "FAIL")]
            for evidence, expected in variants:
                with self.subTest(evidence=evidence):
                    log = {"schema_version": 4, "wi_binding": {"bound": True,
                           "codes": ["example"], "release": "Rel-19", "evidence": evidence}}
                    (case / "retrieval_log.json").write_text(json.dumps(log), encoding="utf-8")
                    with patch.object(wi_gate.planning_common, "wg_labels", return_value=["RAN2"]), \
                            patch.object(wi_gate, "catalog_seed_wids", return_value=[]):
                        rows = wi_gate.check_case(case)
                    count_row = next(row for row in rows if row[0] == "wi.evidence_counts")
                    self.assertEqual(count_row[2], expected, count_row)
                    if expected == "PASS":
                        self.assertIn("합계 3건", count_row[3])

    def test_external_spec_receipt_uses_exact_numeric_identity(self):
        rows = [("body.md", 0, "TS 99.999 and TS 99.998-1 provide the requirements.")]
        with patch.object(boundary.spec_registry, "is_in_corpus", return_value=False):
            prefix_only = {"web_reinforcement": [{"verbatim": "TS 99.9990 and TS 99.998-10"}]}
            self.assertEqual(set(boundary.foreign_spec_offenders(prefix_only, rows)),
                             {"99.999", "99.998-1"})
            exact = {"web_reinforcement": [{"verbatim": "TS 99.999 and TS 99.998-1"}]}
            self.assertEqual(boundary.foreign_spec_offenders(exact, rows), {})

    def test_multispec_catalog_preserves_section_ownership_and_all_status_keys(self):
        def catalog_row(tdoc, spec, sections, status):
            return {"tdoc": tdoc, "spec": spec, "sections": sections, "status": status,
                    "cr_number": "42", "category": "F", "release_raw": "Rel_19",
                    "wi_code": "example", "meeting": "RAN2#1", "meeting_int": 1,
                    "title": "Example"}
        source = [catalog_row("R2-1", "38.321", ["5.4"], "revised"),
                  catalog_row("R2-1", "38.331", ["6.2"], "revised"),
                  catalog_row("R2-2", "38.331", [], "agreed")]
        def query(wg, query, errors, **params):
            return source if query == wi_activity._Q_CR_CATALOG else [{"crs_total": 2}]
        with patch.object(wi_activity, "wg_labels", return_value=["RAN2"]), \
                patch.object(wi_activity, "_q", side_effect=query):
            result = wi_activity.cr_catalog(["example"], {"abbreviation": ["Example", "example"]}, {})
        self.assertEqual(result["selection"]["identifier_matched_crs"], 2)
        self.assertEqual(result["rows"][0]["sections_by_spec"],
                         {"38.321": ["5.4"], "38.331": ["6.2"]})
        self.assertEqual(result["rows"][0]["sections"], ["5.4", "6.2"])
        self.assertEqual(result["by_release_spec"]["Rel-19"], {"38.331": 2, "38.321": 1})
        self.assertEqual(result["supersession_check"]["revised_keys"], 2)
        self.assertEqual(result["supersession_check"]["with_agreed_sibling"], 1)

    def test_zero_wg_label_failure_is_unknown_and_retry_recovers(self):
        for response in (None, {}, [], [{}], [{"labels": "Tdoc"}], [{"labels": [None]}]):
            errors = {}
            with self.subTest(response=response), patch.object(
                    wi_activity, "run_cypher", return_value=response):
                result = wi_activity.zero_wg_check({"RAN2": 0}, errors)
            self.assertIsNone(result["RAN2"]["labels_present"])
            self.assertIsNone(result["RAN2"]["missing_labels"])
            self.assertIn("RAN2", errors)
        errors = {}
        with patch.object(wi_activity, "run_cypher", side_effect=OSError("synthetic outage")):
            result = wi_activity.zero_wg_check({"RAN2": 0}, errors)
        self.assertIsNone(result["RAN2"]["labels_present"])
        self.assertIn("synthetic outage", errors["RAN2"][0])
        for labels in ([], list(wi_activity._REQUIRED_LABELS)):
            with self.subTest(labels=labels), patch.object(
                    wi_activity, "run_cypher", return_value=[{"labels": labels}]):
                errors = {}
                result = wi_activity.zero_wg_check({"RAN2": 0}, errors)
            self.assertIs(result["RAN2"]["labels_present"], bool(labels))
            self.assertEqual(errors, {})

    def test_activity_cli_reports_query_failure_and_recovers_on_retry(self):
        with tempfile.TemporaryDirectory(prefix="spectra-activity-cli-") as tmp:
            directory = Path(tmp)
            step0 = {"wi_binding": {"bound": True, "bound_bases": ["synthetic"],
                                    "evidence": [{"wg": "RAN2", "tdoc_count": 0,
                                                  "cr_count": 0}]}}
            (directory / "step0_feature_resolve.json").write_text(
                json.dumps(step0), encoding="utf-8")
            destination = directory / "activity.json"
            def query(wg, statement, **params):
                if statement == wi_activity._Q_COUNTS:
                    return [{"tdocs": 0, "crs": 0, "codes": []}]
                if statement == wi_activity._Q_CR_COVERAGE:
                    return [{"crs_total": 0, "with_spec": 0, "with_section": 0,
                             "clauses_text": 0}]
                if statement == wi_activity._Q_LABELS:
                    if failing:
                        raise OSError("synthetic label query failure")
                    return [{"labels": list(wi_activity._REQUIRED_LABELS)}]
                return []
            with patch.object(wi_activity, "log_dir", return_value=directory), \
                 patch.object(wi_activity, "wg_labels", return_value=["RAN2"]), \
                 patch.object(wi_activity, "bolt_uri", return_value="synthetic://RAN2"), \
                 patch.object(wi_activity, "run_cypher", side_effect=query), \
                 patch.object(sys, "argv", ["wi_activity", "--case-id", "synthetic",
                                            "--out", str(destination)]), \
                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                for failing, expected_exit in ((True, 1), (False, 0)):
                    with self.subTest(failing=failing):
                        self.assertEqual(wi_activity.main(), expected_exit)
                        result = json.loads(destination.read_text(encoding="utf-8"))
                        self.assertEqual(bool(result["errors"]), failing)
                        self.assertIs(result["zero_wg_check"]["RAN2"]["labels_present"],
                                      None if failing else True)
                        self.assertIsNone(result["cr_section_coverage"]["ratio_section"])
                        self.assertTrue(result["crosscheck"]["match"])

    def test_multispec_document_shows_scoped_sections_and_marks_legacy_union(self):
        source = Path(__file__).with_name("synthesize.py")
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        function = next(node for node in tree.body
                        if isinstance(node, ast.FunctionDef) and node.name == "_blk_cr_list")
        tables = []
        namespace = {"planning_common": types.SimpleNamespace(
            wi_matching=lambda: {"cr_catalog": {"row_filter": {"status": "agreed"}}},
            VERDICT_RECOVERED="recovered"),
            "_table": lambda headers, align, rows: tables.append((headers, rows)) or [],
            "_note": lambda *args: [], "_para": lambda value: value,
            "_spec_label": lambda spec: spec, "_pct": lambda value: str(value)}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(source), "exec"), namespace)
        row = {"tdoc": "R2-1", "status": "agreed", "spec": "38.321",
               "spec_extra": ["38.331"], "sections": ["5.4", "6.2"],
               "sections_by_spec": {"38.321": ["5.4"], "38.331": ["6.2"]}}
        ctx = {"log": {"activity": {"cr_catalog": {"rows": [row]}},
                       "axes": [{"verdict": "recovered", "specs": ["38.331"]}]}}
        namespace["_blk_cr_list"](ctx, {}, 1, 0)
        displayed = tables[-1][1][0]
        self.assertEqual(displayed[2:4],
                         ["38.321, 38.331", "38.321: 5.4; 38.331: 6.2"])
        del row["sections_by_spec"]
        namespace["_blk_cr_list"](ctx, {}, 1, 0)
        self.assertEqual(tables[-1][1][0][3], "5.4, 6.2 (규격별 소속 미기록)")

    def test_empty_feature_refuses_before_catalog_or_database_access(self):
        for keyword in ("", " ", "\t", None, []):
            with self.subTest(keyword=keyword), \
                    patch.object(feature_resolve, "load_catalog") as catalog, \
                    patch.object(feature_resolve, "run_cypher") as query:
                with self.assertRaisesRegex(ValueError, "feature 키워드"):
                    feature_resolve.resolve(keyword)
                with self.assertRaisesRegex(ValueError, "feature 키워드"):
                    feature_resolve.match_features(keyword, {"features": [{"name": "all features"}]})
                catalog.assert_not_called()
                query.assert_not_called()

    def test_seed_validation_requires_every_declared_wid_and_discloses_unresolved(self):
        cases = (([], {}, False, []),
                 (["WID-A"], {"WID-A": ["WI-A"]}, True, []),
                 (["WID-A", "WID-B"], {"WID-A": ["WI-A"], "WID-B": []}, False, ["WID-B"]),
                 (["WID-A", "WID-B"], {"WID-A": [], "WID-B": []}, False, ["WID-A", "WID-B"]),
                 (["WID-A", "WID-B", "WID-A"],
                  {"WID-A": ["WI-A"], "WID-B": ["WI-B"]}, True, []))
        for wids, resolved, expected, missing in cases:
            with self.subTest(wids=wids, resolved=resolved):
                def query(wg, statement, **params):
                    return [{"code": code} for code in resolved[params["wid"]]]
                with patch.object(feature_resolve, "wg_labels", return_value=["RAN1"]), \
                        patch.object(feature_resolve, "run_cypher", side_effect=query):
                    result = feature_resolve.validate_seed_wids([{"related_wids": wids}])
                self.assertEqual(result["validated"], expected)
                self.assertEqual(result["unresolved_wids"], missing)
                self.assertEqual(result["resolved"], resolved)
                for wid in missing:
                    self.assertIn(wid, result["note"])
                if missing:
                    self.assertTrue(result["note"].startswith(
                        "미확인 WID (" + ", ".join(missing) + "): "))
                    self.assertTrue(any(marker in result["note"] for marker in
                                    common.wi_matching()["catalog_seed"]["unvalidated_disclosure_markers"]))

    def test_wi_gate_rejects_non_object_logs_without_crashing(self):
        with tempfile.TemporaryDirectory(prefix="spectra-wi-log-shape-") as temporary:
            case = Path(temporary)
            for value in ([], None, 1, "text", True):
                with self.subTest(value=value):
                    (case / wi_gate.LOG_NAME).write_text(json.dumps(value), encoding="utf-8")
                    self.assertEqual(wi_gate.check_case(case), [(
                        "artifact.retrieval_log", "blocking", "FAIL",
                        f"{wi_gate.LOG_NAME} 최상위 값은 JSON 객체여야 함")])

    def test_wi_gate_checks_seed_receipts_instead_of_trusting_validation_flag(self):
        good = {"WID-A": ["WI-A"], "WID-B": ["WI-B"]}
        variants = [
            ({"resolved": good}, "PASS"),
            ({"resolved": good, "unresolved_wids": []}, "PASS"),
            ({}, "FAIL"),
            ({"resolved": {"WID-A": ["WI-A"], "WID-B": []}}, "FAIL"),
            ({"resolved": {"WID-A": ["WI-A"]}}, "FAIL"),
            ({"resolved": {"WID-A": ["WI-A"], "WID-B": "WI-B"}}, "FAIL"),
            ({"resolved": {"WID-A": ["WI-A"], "WID-B": [" "]}}, "FAIL"),
            ({"resolved": {"WID-A": ["WI-A"], "WID-B": [4]}}, "FAIL"),
            ({"resolved": good, "unresolved_wids": ["WID-B"]}, "FAIL"),
            ({"resolved": {}, "wids": []}, "FAIL"),
            ({"resolved": good, "wids": "WID-A"}, "FAIL"),
        ]
        with tempfile.TemporaryDirectory(prefix="spectra-wi-seed-receipts-") as temporary:
            case = Path(temporary)
            seed_file = case / "catalog.yaml"
            seed_file.write_text("features: []\n", encoding="utf-8")
            (case / wi_gate.SCOPE_NAME).write_text("Rel-19", encoding="utf-8")
            for delta, expected in variants:
                with self.subTest(delta=delta):
                    seed = {"file": str(seed_file), "wids": ["WID-A", "WID-B"],
                            "validated": True, **delta}
                    log = {"schema_version": 4, "wi_binding": {
                        "bound": False, "codes": [], "release": "Rel-19", "catalog_seed": seed}}
                    (case / wi_gate.LOG_NAME).write_text(json.dumps(log), encoding="utf-8")
                    with patch.object(wi_gate, "catalog_seed_wids", return_value=[]):
                        rows = wi_gate.check_case(case)
                    seed_row = next(row for row in rows if row[0] == "wi.catalog_seed_validated")
                    self.assertEqual(seed_row[2], expected, seed_row)

    def test_invalid_standalone_case_id_refuses_before_feature_resolution(self):
        for case_id in ("../outside", "/absolute", "..", "bad\\name", "\n"):
            argv = ["feature_resolve.py", "--feature", "synthetic", "--case-id", case_id]
            with self.subTest(case_id=case_id), patch.object(sys, "argv", argv), \
                    patch.object(feature_resolve, "resolve") as resolve, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    feature_resolve.main()
                self.assertEqual(error.exception.code, 2)
                resolve.assert_not_called()

    def test_body_field_mixed_types_are_scanned_until_string(self):
        common.text_fields.cache_clear()
        def post(url, request):
            field = request["with_payload"][0]
            if field == "content":
                return {"result": {"points": [], "next_page_offset": None}}
            if "offset" not in request:
                return {"result": {"points": [{"payload": {"text": {"structure": "x"}}}], "next_page_offset": 2}}
            return {"result": {"points": [{"payload": {"text": "actual prose"}}], "next_page_offset": None}}
        with patch.object(common, "_declared_body_fields", return_value=["text"]), patch.object(common, "qpost", side_effect=post):
            self.assertEqual(common.text_fields("synthetic", "sections"), ("text",))
        common.text_fields.cache_clear()

    def test_partial_probe_error_cannot_be_absence_or_completed_hit(self):
        record = {"errors": ["one partition offline"], "hits_total": 3, "ranges": [{"symbolic": False}]}
        self.assertEqual(bounds_probe.verdict_for(record, []), "probe_error")
        record["errors"] = []
        self.assertEqual(bounds_probe.verdict_for(record, []), "range_found")

    def test_symbol_lookup_failure_is_not_out_of_corpus_and_retry_recovers(self):
        rows = [{'axis_id': 'example', 'item': name, 'cells': {}, 'unit': '', 'evidence': []}
                for name in ('foo', 'bar')]
        failed = True
        def probe(ident, collections):
            error = {'query': ident, 'collection': 'selected', 'error': 'synthetic unavailable'}
            symbolic = ident != 'upperBound'
            errors = [error] if failed and not symbolic else []
            ranges = [] if errors else [{'form': 'constant' if not symbolic else 'range',
                       'raw': '7' if not symbolic else '0..upperBound',
                       'symbolic': ['upperBound'] if symbolic else []}]
            return {'hits_total': 0 if errors else 1, 'scanned': 0 if errors else 1,
                    'ranges': ranges, 'errors': errors, 'range_receipts': [],
                    'chunk_ids': [], 'probes': [error] if errors else []}
        with patch.object(bounds_probe, 'sweep_collections', return_value=['selected']), \
                patch.object(bounds_probe, 'bounds_rows', return_value=rows), \
                patch.object(plan_doc, 'bounds_identifiers', side_effect=lambda name: [name]), \
                patch.object(plan_doc, 'constant_definition_forms', return_value=['constant']), \
                patch.object(bounds_probe, 'probe_identifier', side_effect=probe) as query:
            result = bounds_probe.run('synthetic', Path('/synthetic'))
            self.assertEqual([r['verdict'] for r in result['identifiers']], ['probe_error'] * 2)
            self.assertTrue(all(r['errors'] for r in result['identifiers']))
            self.assertEqual(result['totals']['probe_errors'], 1)
            self.assertEqual([call.args[0] for call in query.call_args_list].count('upperBound'), 1)
            failed = False
            result = bounds_probe.run('synthetic', Path('/synthetic'))
            self.assertEqual([r['verdict'] for r in result['identifiers']], ['range_found'] * 2)
            self.assertEqual(result['totals']['probe_errors'], 0)
            self.assertTrue(all(not r['errors'] for r in result['identifiers']))

    def test_unqueryable_bounds_partition_cannot_be_reported_as_absent(self):
        for kind in (None, 'sections'):
            with self.subTest(kind=kind), \
                    patch.object(common, 'contract_kind_for_collection', return_value=kind), \
                    patch.object(common, 'body_text_filter', return_value=[]), \
                    patch.object(common, 'qcount') as query:
                result = bounds_probe.probe_identifier('foo', ['selected'])
                self.assertEqual(bounds_probe.verdict_for(result, []), 'probe_error')
                self.assertEqual(len(result['errors']), 1)
                self.assertEqual(result['errors'][0]['collection'], 'selected')
                query.assert_not_called()
        with self.assertRaisesRegex(ValueError, '컬렉션 범위'):
            bounds_probe.probe_identifier('foo', [])

    def test_discovery_union_counts_source_nodes_once(self):
        def query(wg, query, **kwargs):
            return [{"code": "A", "ids": ["same"]}, {"code": "B", "ids": ["b1", "b2"]}]
        with patch.object(feature_resolve, "wg_labels", return_value=["RAN1"]), patch.object(feature_resolve, "run_cypher", side_effect=query):
            result = feature_resolve.discover_candidates({"abbreviation": ["foo", "bar"], "descriptive": ["baz"]})
        self.assertEqual(result["ranked"], [("B", 2), ("A", 1)])

    def test_binding_reuses_primary_release_counts_and_keeps_union_counts_separate(self):
        def query(wg, statement, **params):
            if statement == feature_resolve._Q_COUNTS_MULTI:
                self.assertEqual(params, {"bases": ["A", "B"]})
                return [{"tdocs": 5, "crs": 2, "codes": ["A", "B"]}]
            if statement == feature_resolve._Q_COUNTS:
                self.assertEqual(params, {"base": "A"})
                return [{"tdocs": 3, "crs": 1, "codes": ["A"]}]
            if statement == feature_resolve._Q_RELEASE:
                self.assertEqual(params, {"base": "A"})
                return [{"release": "Rel-19", "n": 2}, {"release": "Rel-18", "n": 1}]
            self.fail(f"Unexpected query: {statement}")
        with patch.object(feature_resolve, "wg_labels", return_value=["RAN1", "RAN2"]), \
                patch.object(feature_resolve, "discover_candidates", return_value={
                    "ranked": [("A", 4), ("B", 1)]}), \
                patch.object(feature_resolve, "bind_release_span", return_value={
                    "bindings": [{"base_code": "B"}]}), \
                patch.object(feature_resolve, "run_cypher", side_effect=query) as calls:
            result = feature_resolve.bind_work_item({}, {})
        self.assertEqual(result["release"], "Rel-19")
        self.assertEqual(result["binding_rule"]["release_distribution"],
                         [("Rel-19", 4), ("Rel-18", 2)])
        self.assertEqual(result["binding_rule"]["primary_base_only"], {"tdocs": 6, "crs": 2})
        self.assertEqual(result["binding_rule"]["tdocs"], 10)
        self.assertEqual(result["codes"], ["A", "B"])
        self.assertEqual(sum(call.args[1] == feature_resolve._Q_RELEASE
                             for call in calls.call_args_list), 2)

    def test_inline_release_labels_are_judged_per_item(self):
        import re
        doc = types.SimpleNamespace(lines=["`Foo-r19` (R18), `Bar-r19` (R19)"], code=[False])
        with patch.object(reader.plan_doc, "inline_release_label_re", return_value=re.compile(r"R(\d+)")), patch.object(reader.release_registry, "index", return_value={"x": 1}), patch.object(reader.release_registry, "min_release", return_value=19):
            self.assertEqual(reader.check_release_inline_label(doc)[2], "FAIL")
            doc.lines = ["`Foo-r19` (R19), `Bar-r19` (R19)"]
            self.assertEqual(reader.check_release_inline_label(doc)[2], "PASS")


if __name__ == "__main__":
    unittest.main()
