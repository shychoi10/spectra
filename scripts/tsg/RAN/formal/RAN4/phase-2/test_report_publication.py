"""Parser resources and saved reports survive interrupted local operations."""
import ast
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
from typing import Optional
import unittest
from unittest.mock import Mock, patch
from datetime import datetime
from copy import deepcopy
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn
from lxml import etree

SOURCE = Path(__file__).parent / "report-parser/report_parser.py"
ROOT = Path(__file__).resolve().parents[6]


def functions():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    parser = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ReportParser")
    # Resource cleanup belongs to the extraction implementation; publication
    # is exercised through the complete WG parser below.
    parse = deepcopy(next(n for n in parser.body if isinstance(n, ast.FunctionDef) and n.name == "_parse"))
    parse.name = "parse"
    save = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "save_report")
    return ast.Module([parse, save], [])


def atomic_writer():
    """Load only the shared text writer and its standard-library dependencies."""
    path = ROOT / "scripts/common/common/atomic_io.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)
             and n.name in {"_atomic_writer", "write_text_atomic"}]
    env = dict(contextmanager=contextlib.contextmanager, Path=Path, os=os, tempfile=tempfile)
    exec(compile(ast.Module(nodes, []), str(path), "exec"), env)
    return env["write_text_atomic"]


@contextlib.contextmanager
def phase_modules(wg):
    """Import one WG's real parser without reusing another WG's local aliases."""
    directory = ROOT / f"scripts/tsg/RAN/formal/RAN{wg}/phase-2/report-parser"
    names = {"models", "toc_parser", "agenda_matcher", "decision_extractor",
             "role_extractor", "equation_converter", "table_extractor",
             "figure_extractor", "chart_extractor", "annex", "report_parser"}
    old = {name: sys.modules.get(name) for name in names}
    with patch.object(sys, "path", [str(directory), *sys.path]):
        for name in names:
            sys.modules.pop(name, None)
        def load(relative, name):
            path = directory.parent / relative
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            return module
        try:
            parser = load("report-parser/report_parser.py", "report_parser")
            yield parser, load
        finally:
            for name, value in old.items():
                if value is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = value


def report_fixture(path):
    """A captioned two-part group, a repeated image occurrence and a table."""
    # This existing synthetic PNG helper produces eight-pixel images only.
    common = ROOT / "scripts/tsg/RAN/formal/common"
    with patch.object(sys, "path", [str(common), *sys.path]):
        from test_docx_figures_caption_pairing import BLOBS
    doc = Document()
    doc.styles.add_style("toc 1", WD_STYLE_TYPE.PARAGRAPH)
    doc.add_paragraph("6\tMaintenance\t1", style="toc 1")
    doc.add_paragraph("6 Maintenance", style="Heading 2")
    paragraph = doc.add_paragraph()
    paragraph.add_run().add_picture(io.BytesIO(BLOBS["A"]))
    paragraph.add_run().add_picture(io.BytesIO(BLOBS["B"]))
    drawings = list(paragraph._p.iter(qn("w:drawing")))
    graphic_tag = "{http://schemas.openxmlformats.org/drawingml/2006/main}graphicData"
    first = next(drawings[0].iter(graphic_tag))
    second = next(drawings[1].iter(graphic_tag))
    first.set("uri", "http://schemas.microsoft.com/office/word/2010/wordprocessingGroup")
    group = etree.Element("{http://schemas.microsoft.com/office/word/2010/wordprocessingGroup}wgp")
    for child in list(first):
        group.append(child)
    for child in list(second):
        group.append(child)
        group.append(deepcopy(child))  # Same part is referenced twice in the group.
    first.append(group)
    drawings[1].getparent().remove(drawings[1])
    doc.add_paragraph("Figure 1: Two source image parts")
    doc.add_paragraph().add_run().add_picture(io.BytesIO(BLOBS["A"]))
    doc.add_paragraph("Table 1: Values")
    doc.add_table(rows=2, cols=2).cell(0, 0).text = "source cell"
    doc.save(path)
    return BLOBS


def parser_outputs(root, wg):
    base = root / "artifacts"
    if wg in {3, 5}:
        kwargs = {"output_base": base / f"tables/RAN{wg}",
                  "figure_base": base / f"figures/RAN{wg}"}
        work_base = kwargs["output_base"]
    else:
        kwargs = {"output_base": base}
        work_base = base
    kinds = ("figures", "charts", "tables") if wg in {1, 4} else ("figures", "tables")
    slots = [base / f"{kind}/RAN{wg}/RAN{wg}_999" for kind in kinds]
    return kwargs, work_base, slots


def native_converter_guard(parser):
    """Only process discovery is replaced; fixtures contain no equations."""
    stack = contextlib.ExitStack()
    if hasattr(parser, "EquationConverter"):
        shared = sys.modules[parser.EquationConverter.__module__]
        stack.enter_context(patch.object(shared.shutil, "which", return_value="/synthetic/pandoc"))
        stack.enter_context(patch.object(shared.subprocess, "run",
                                        side_effect=AssertionError("native converter denied")))
    return stack


class ReportPublication(unittest.TestCase):
    def test_staged_path_rewrite_retains_chart_field_and_extra_parts(self):
        with phase_modules(1) as (parser, _):
            models = sys.modules["models"]
            chart = models.ChartInfo("CHT-999-001", "RAN1#999", "Chart", "/stage/chart.xml",
                                     "barChart", 1)
            figure = models.FigureInfo("FIG-999-001", "RAN1#999", 2,
                                       file_path="/stage/image.png", more_file_paths=["/stage/extra.png"])
            parser.meeting_slot.rewrite_artifact_paths([chart, figure], "/stage/", "/published/")
            self.assertEqual(chart.chart_path, "/published/chart.xml")
            self.assertEqual(figure.file_path, "/published/image.png")
            self.assertEqual(figure.more_file_paths, ["/published/extra.png"])
            with self.assertRaisesRegex(ValueError, "outside staged"):
                parser.meeting_slot.rewrite_artifact_paths([figure], "/stage/", "/published/")

    def test_extra_part_names_are_unique_across_units_and_deduplicate_one_part(self):
        with tempfile.TemporaryDirectory() as temp, phase_modules(1) as (parser, _):
            shared = sys.modules["docx_figures"]
            parts = {name: SimpleNamespace(blob=blob) for name, blob in
                     {"/word/media/primary.png": b"primary", "/word/media/a.png": b"A",
                      "/word/media/b.png": b"B"}.items()}
            target = Path(temp)
            first = shared.ReportUnit(1, "group", (),
                                      ("/word/media/primary.png", "/word/media/a.png", "/word/media/a.png"),
                                      b"", False)
            second = shared.ReportUnit(1, "group", (),
                                       ("/word/media/primary.png", "/word/media/b.png"), b"", False)
            files_a = shared.save_report_parts(first, parts, target, "FIG-999-001",
                                                primary_part="/word/media/primary.png",
                                                write_bytes=parser.meeting_slot.save_bytes_atomic)
            files_b = shared.save_report_parts(second, parts, target, "FIG-999-001",
                                                primary_part="/word/media/primary.png",
                                                write_bytes=parser.meeting_slot.save_bytes_atomic)
            self.assertEqual(len(files_a), 1)
            self.assertEqual(len(files_b), 1)
            self.assertNotEqual(files_a[0], files_b[0])
            self.assertEqual(files_a[0].read_bytes(), b"A")
            self.assertEqual(files_b[0].read_bytes(), b"B")
            self.assertEqual(shared.save_report_parts(first, parts, None, "FIG-999-001",
                                                     primary_part="/word/media/primary.png",
                                                     write_bytes=Mock()), [])
            for identity in ("../escape", "nested/name", "nested\\name", ".", ""):
                with self.assertRaisesRegex(ValueError, "figure ID"):
                    shared.save_report_parts(first, parts, target, identity,
                                             primary_part="/word/media/primary.png", write_bytes=Mock())

    def test_all_wgs_preserve_captioned_parts_through_jsonld_and_graph_parameters(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp, phase_modules(wg) as (parser, load):
                root = Path(temp)
                path = root / f"Final_Report_RAN{wg}-999.docx"
                blobs = report_fixture(path)
                output = root / "parsed" / f"RAN{wg}_999.json"
                kwargs, work_base, slots = parser_outputs(root, wg)
                with native_converter_guard(parser):
                    report = parser.parse_report(path, meeting_id=f"RAN{wg}#999",
                                                  output_path=output, **kwargs)
                self.assertEqual(len(report.figures), 2)
                figure = report.figures[0]
                self.assertEqual(figure.figure_id, "FIG-999-001")
                self.assertEqual(Path(figure.file_path).name, "FIG-999-001.png")
                self.assertEqual(Path(figure.file_path).read_bytes(), blobs["A"])
                self.assertEqual(len(figure.more_file_paths), 1)
                self.assertEqual(Path(figure.more_file_paths[0]).read_bytes(), blobs["B"])
                self.assertEqual(report.figures[1].figure_id, "FIG-999-002")
                self.assertEqual(Path(report.figures[1].file_path).read_bytes(), blobs["A"])
                parsed = json.loads(output.read_text())
                self.assertEqual(parsed["figures"][0]["more_file_paths"], figure.more_file_paths)
                self.assertNotIn(".report-generation-", output.read_text())
                self.assertEqual(list(work_base.glob(".report-generation-*")), [])

                if wg == 1:
                    generator = load("ontology/01_generate_jsonld.py", f"p2_figures_ran{wg}")
                    graph = generator.generate_figures_jsonld([parsed])["@graph"]
                else:
                    generator = load("report-parser/01_parse_all.py", f"p2_figures_ran{wg}")
                    if wg == 4:
                        graph = generator._meeting_entries(parsed)["figures.jsonld"]
                    else:
                        generator.OUTPUT_DIR = output.parent
                        generator.INSTANCES_DIR = root / "instances"
                        saved = {}
                        with patch.object(generator, "generate_for_wg"), \
                             patch.object(generator, "_save_jsonld",
                                          side_effect=lambda p, c, g: saved.setdefault(p.name, g)), \
                             contextlib.redirect_stdout(io.StringIO()):
                            generator.generate_jsonld()
                        graph = saved["figures.jsonld"]
                self.assertEqual(len(graph), 2)
                self.assertEqual(graph[0]["moreFilePaths"], figure.more_file_paths)
                self.assertNotIn("moreFilePaths", graph[1])

                # Execute the production consumer and its validator with only
                # the transaction I/O boundary substituted.
                filename = "03_load_embedded.py" if wg == 1 else "01_load_decisions.py"
                source = ROOT / f"scripts/tsg/RAN/formal/RAN{wg}/phase-2/neo4j/{filename}"
                tree = ast.parse(source.read_text())
                nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                         and n.name in {"_figure_more_paths", "create_figure_nodes"}]
                env = {}
                exec(compile(ast.Module(nodes, []), str(source), "exec"), env)
                tx = Mock()
                env["create_figure_nodes"](tx, graph)
                self.assertIn("fig.moreFilePaths = f.moreFilePaths", tx.run.call_args.args[0])
                rows = tx.run.call_args.kwargs["figures"]
                self.assertEqual(rows[0]["moreFilePaths"], figure.more_file_paths)
                self.assertEqual(rows[1]["moreFilePaths"], [])
                for bad in (None, "not a list", [1], [["nested"]]):
                    tx.reset_mock()
                    with self.assertRaisesRegex(ValueError, "moreFilePaths"):
                        env["create_figure_nodes"](tx, [{**graph[0], "moreFilePaths": bad}])
                    tx.run.assert_not_called()

    def test_all_wgs_keep_previous_json_and_assets_on_generation_failure(self):
        for wg in range(1, 6):
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as temp, phase_modules(wg) as (parser, load):
                root = Path(temp)
                path = root / f"Final_Report_RAN{wg}-999.docx"
                report_fixture(path)
                source_bytes = path.read_bytes()
                output = root / "parsed" / f"RAN{wg}_999.json"
                output.parent.mkdir()
                previous = json.dumps({"meeting_id": f"RAN{wg}#999", "docx_path": str(path)}).encode()
                kwargs, work_base, slots = parser_outputs(root, wg)
                def seed():
                    for slot in slots:
                        if slot.exists():
                            shutil.rmtree(slot)
                        slot.mkdir(parents=True)
                        (slot / "previous").write_bytes(slot.parts[-3].encode())
                    output.write_bytes(previous)
                    output.chmod(0o640)
                def intact():
                    self.assertEqual(output.read_bytes(), previous)
                    self.assertEqual(output.stat().st_mode & 0o777, 0o640)
                    for slot in slots:
                        self.assertEqual(list(slot.iterdir()), [slot / "previous"])
                        self.assertEqual((slot / "previous").read_bytes(), slot.parts[-3].encode())
                    self.assertEqual(list(work_base.glob(".report-generation-*")), [])
                    self.assertEqual(path.read_bytes(), source_bytes)
                with native_converter_guard(parser):
                    # Extraction fails after the real table writer completed.
                    seed()
                    boundary = "_extract_figures_and_charts" if wg == 1 else "extract_figures_from_docx"
                    target = parser.ReportParser if wg == 1 else parser
                    with patch.object(target, boundary, side_effect=OSError("synthetic extraction")):
                        with self.assertRaises(OSError):
                            parser.parse_report(path, output_path=output, **kwargs)
                    intact()
                    replace = os.replace
                    # The extra part has already been installed when the
                    # writer raises; the unpublished generation is discarded.
                    for error in (OSError, KeyboardInterrupt):
                        seed()
                        def fail_part(src, dst):
                            result = replace(src, dst)
                            if "__part_" in Path(dst).name:
                                raise error("synthetic multipart write")
                            return result
                        with patch.object(os, "replace", side_effect=fail_part), self.assertRaises(error):
                            parser.parse_report(path, output_path=output, **kwargs)
                        intact()
                    moves = 2 * (len(slots) + 1)
                    for error in (OSError, KeyboardInterrupt):
                        for after in (False, True):
                            for move in (0, moves - 1):
                                seed()
                                seen = [0]
                                def fail_move(src, dst):
                                    publication = Path(dst) in [*slots, output] or Path(dst).parent.name == ".previous"
                                    if publication:
                                        index = seen[0]
                                        seen[0] += 1
                                        if index == move:
                                            if after:
                                                replace(src, dst)
                                            raise error("synthetic generation rename")
                                    return replace(src, dst)
                                with self.subTest(error=error.__name__, after=after, move=move), \
                                     patch.object(os, "replace", side_effect=fail_move):
                                    with self.assertRaises(error):
                                        parser.parse_report(path, output_path=output, **kwargs)
                                intact()
                    parser.parse_report(path, output_path=output, **kwargs)
                    self.assertEqual(len(json.loads(output.read_text())["figures"]), 2)
                    self.assertEqual(output.stat().st_mode & 0o777, 0o640)
                    self.assertEqual(list(work_base.glob(".report-generation-*")), [])
                    if wg in {4, 5}:
                        cli = load("report-parser/01_parse_all.py", f"p2_batch_ran{wg}")
                        cli.OUTPUT_DIR = output.parent
                        if wg == 4:
                            cli.EMBEDDED_DIR = kwargs["output_base"]
                        else:
                            cli.TABLE_DIR, cli.FIGURE_DIR = kwargs["output_base"], kwargs["figure_base"]
                        seed()
                        with patch.object(parser, "extract_figures_from_docx", side_effect=OSError("CLI extract")):
                            self.assertEqual(cli.parse_single_report(path)["status"], "error")
                        intact()
                        self.assertEqual(cli.parse_single_report(path)["status"], "success")
                        self.assertEqual(len(json.loads(output.read_text())["figures"]), 2)
                        self.assertEqual(list(work_base.glob(".report-generation-*")), [])

    def test_ran5_saved_report_preserves_old_bytes_and_permissions_on_failure(self):
        source = ROOT / "scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/report_parser.py"
        with patch.dict(globals(), SOURCE=source):
            self.test_saved_report_preserves_old_bytes_and_permissions_on_failure()

    def test_equation_converter_closes_after_success_or_failure(self):
        for failure in (None, "preprocess", "decisions", "interrupt", "tables"):
            with self.subTest(failure=failure):
                converter = SimpleNamespace(preprocess_paragraphs=Mock(return_value={}), cleanup=Mock())
                decisions = Mock(return_value=([], [], []))
                tables = Mock(return_value=[])
                if failure == "preprocess":
                    converter.preprocess_paragraphs.side_effect = RuntimeError("synthetic preprocess")
                if failure in {"decisions", "interrupt"}:
                    decisions.side_effect = (KeyboardInterrupt("synthetic interrupt") if failure == "interrupt"
                                             else RuntimeError("synthetic decisions"))
                if failure == "tables":
                    tables.side_effect = RuntimeError("synthetic tables")
                env = dict(Path=Path, Optional=Optional, ParsedReport=SimpleNamespace, datetime=datetime,
                           json=json, write_text_atomic=atomic_writer(),
                           parse_toc_from_docx=lambda path: ["synthetic TOC"],
                           AgendaMatcher=lambda toc: toc,
                           docx_text=SimpleNamespace(open_document=lambda path: object(),
                                                     body_paragraphs=lambda doc: []),
                           EquationConverter=lambda **kw: converter,
                           DecisionExtractor=lambda *a, **kw: SimpleNamespace(extract_decisions=decisions),
                           meeting_slot=SimpleNamespace(reset=lambda path: None),
                           extract_tables_from_docx=tables,
                           extract_figures_from_docx=lambda *a: ([], []),
                           extract_charts_from_docx=lambda *a: [], repo_relative=str)
                exec(compile(functions(), str(SOURCE), "exec"), env)
                instance = SimpleNamespace(meeting_id="RAN4#999", docx_path=Path("synthetic.docx"),
                                           _build_sections=lambda matcher: ["synthetic section"])
                if failure:
                    error = KeyboardInterrupt if failure == "interrupt" else RuntimeError
                    with self.assertRaises(error):
                        env["parse"](instance)
                else:
                    result = env["parse"](instance)
                    self.assertEqual(result.meeting_id, instance.meeting_id)
                    self.assertEqual(result.sections, ["synthetic section"])
                    self.assertEqual(result.agreements, [])
                    self.assertEqual(result.tables, [])
                converter.cleanup.assert_called_once_with()

    def test_saved_report_preserves_old_bytes_and_permissions_on_failure(self):
        env = dict(Path=Path, Optional=Optional, ParsedReport=SimpleNamespace,
                   json=json, write_text_atomic=atomic_writer())
        exec(compile(functions(), str(SOURCE), "exec"), env)
        for boundary in ("serialize", "fsync", "replace"):
            errors = (TypeError,) if boundary == "serialize" else (OSError, KeyboardInterrupt)
            for error in errors:
                with self.subTest(boundary=boundary, error=error.__name__), tempfile.TemporaryDirectory() as temp:
                    target = Path(temp) / "report.json"
                    old = '{"설명": "기존 결과"}'.encode()
                    target.write_bytes(old)
                    target.chmod(0o640)
                    data = {"meeting_id": "RAN4#999", "title": "새 결과"}
                    report = SimpleNamespace(to_dict=lambda: data)
                    if boundary == "serialize":
                        report = SimpleNamespace(to_dict=lambda: {"bad": object()})
                        guard = contextlib.nullcontext()
                    else:
                        guard = patch.object(os, boundary, side_effect=error("synthetic publication"))
                    with guard, self.assertRaises(error):
                        env["save_report"](report, target)
                    self.assertEqual(target.read_bytes(), old)
                    self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                    self.assertEqual(list(Path(temp).iterdir()), [target])
                    for _ in range(2):
                        env["save_report"](SimpleNamespace(to_dict=lambda: data), target)
                        self.assertEqual(target.read_bytes(), json.dumps(data, ensure_ascii=False, indent=2).encode())
                        self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                        self.assertEqual(list(Path(temp).iterdir()), [target])


if __name__ == "__main__":
    unittest.main()
