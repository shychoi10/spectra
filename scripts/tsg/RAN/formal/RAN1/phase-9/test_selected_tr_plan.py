"""Offline admission and exit-status checks for a small TR build."""
import ast
from collections import defaultdict
import contextlib
from datetime import datetime
import functools
import hashlib
import importlib.util
import io
import json
import logging
import math
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import MagicMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "scripts/common"))
from common.atomic_io import write_json_atomic, write_text_atomic

ROOT = Path(__file__).resolve().parents[6]
WG = os.environ.get("SPECTRA_TEST_WG", "RAN1")
if WG not in {f"RAN{i}" for i in range(1, 6)}:
    raise ValueError("unsupported WG")
HERE = ROOT / "scripts/tsg/RAN/formal" / WG / "phase-9"


def extract(path, names, env):
    nodes = [node for node in ast.parse(path.read_text()).body
             if getattr(node, "name", "") in names]
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), env)
    return env


class SelectedTrPlan(unittest.TestCase):
    @contextlib.contextmanager
    def actual_stage(self, wg, relative):
        """실제 WG 모듈을 읽고 테스트용 등록과 검색 경로를 복원한다."""
        path = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-9" / relative
        name = "_tr_plan_actual_" + wg + "_" + Path(relative).stem
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        previous = sys.modules.get(name)
        with patch.object(sys, "path", list(sys.path)):
            sys.modules[name] = module
            try:
                spec.loader.exec_module(module)
                yield module
            finally:
                if previous is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = previous

    def chunk(self, identity="38.901-1-001"):
        return dict(chunkId=identity, chunkIndex=1, level=1, sectionNumber="1",
                    sectionTitle="Overview", text="Synthetic source.", totalChunks=1,
                    trNumber="38.901", trSectionId="38.901-1")

    def test_plan_and_duplicate_identity_admission(self):
        accept_chunks = extract(HERE / "qdrant/01_load_qdrant.py",
                                {"generate_point_id", "_accept_chunks"},
                                dict(hashlib=hashlib))["_accept_chunks"]
        accept = extract(HERE / "qdrant/02_load_release_points.py", {"_accept_release_plan"},
                         dict(WG=WG, p9=types.SimpleNamespace(_accept_chunks=accept_chunks)))["_accept_release_plan"]
        group = dict(tr="38.901", sectionNumber="1", releases=["Rel-19"])
        plan = dict(wg=WG, trs={"38.901": {"newest": "Rel-19"}}, latest_groups=[group], embed_groups=[])
        accept(plan)
        accept({**plan, "latest_groups": [], "embed_groups": [{**group, "chunks": [self.chunk()]}]})
        for rows in ([self.chunk("")], [self.chunk(" ")], [self.chunk(), self.chunk()]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                accept_chunks(rows)
        for bad in ({**plan, "trs": {}}, {**plan, "latest_groups": []}, {**plan, "wg": "wrong-WG"},
                    {**plan, "embed_groups": [{**group, "chunks": [{**self.chunk(), "trNumber": "other"}]}]}):
            with self.subTest(plan=bad), self.assertRaises(ValueError):
                accept(bad)

    def test_empty_selected_document_preserves_previous_chunks(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            previous = root / "chunks.json"
            previous.write_text("previous generation")
            env = dict(INPUT_DIR=root, configure_logging=lambda: None,
                       logger=logging.getLogger("synthetic-tr"),
                       load_tr_metadata=lambda: {"38.901": {"release": "", "status": ""}},
                       discover_tr_files=lambda: {"38.901": {"annexes": []}},
                       parse_tr_with_annexes=lambda *args: [], generate_chunks=lambda *args: ([], {}),
                       save_chunks=lambda *args: self.fail("empty generation must not be written"))
            if WG not in {"RAN1", "RAN4"}:
                env.update(discover_tr_files=lambda: {"38.901": root / "synthetic.docx"},
                           parse_tr_for_vectordb=lambda *args: [])
            main = extract(HERE / "tr-parser/01_parse_tr_chunks.py", {"main"}, env)["main"]
            with self.assertLogs("synthetic-tr", level="ERROR"):
                self.assertEqual(main(), 1)
            self.assertEqual(previous.read_text(), "previous generation")

    def test_split_annex_discovery_includes_mixed_case_files_and_excludes_directories(self):
        """실제 RAN1/4 발견 함수가 혼합 확장자 본문·부속서를 빠뜨리지 않는다."""
        for wg in ("RAN1", "RAN4"):
            with self.actual_stage(wg, "tr-parser/01_parse_tr_chunks.py") as module:
                for case in ("uppercase_annex", "uppercase_body", "docx_directory"):
                    with self.subTest(wg=wg, case=case), tempfile.TemporaryDirectory() as temp:
                        source = Path(temp)
                        folder = source / "38.901"
                        folder.mkdir()
                        main = folder / ("38901-j00.DoCx" if case == "uppercase_body" else "38901-j00.docx")
                        main.write_bytes(b"synthetic body boundary")
                        expected_annexes = []
                        if case == "uppercase_annex":
                            annex = folder / "38901-j00_AnnexA.DOCX"
                            annex.write_bytes(b"synthetic annex boundary")
                            expected_annexes.append(annex)
                        elif case == "uppercase_body":
                            (folder / "38901-j00 Cover page.docx").write_bytes(b"synthetic cover boundary")
                        else:
                            (folder / "00000.docx").mkdir()
                        with patch.object(module, "INPUT_DIR", source), \
                                patch("socket.socket.connect", side_effect=AssertionError("network blocked")), \
                                patch("socket.create_connection", side_effect=AssertionError("network blocked")):
                            discovered = module.discover_tr_files()
                        self.assertEqual(set(discovered), {"38.901"})
                        selected = discovered["38.901"]
                        self.assertEqual(selected["main"], main)
                        self.assertEqual(selected["annexes"], expected_annexes)
                        self.assertTrue(all(path.is_file() for path in
                                            [selected["main"], *selected["annexes"], *selected["excluded"]]))

    def test_single_document_discovery_excludes_docx_directories(self):
        """RAN2의 단일 본문 선택에서 DOCX 이름의 디렉터리를 제외한다."""
        with self.actual_stage("RAN2", "tr-parser/01_parse_tr_chunks.py") as module:
            for has_body in (True, False):
                with self.subTest(has_body=has_body), tempfile.TemporaryDirectory() as temp:
                    source = Path(temp)
                    folder = source / "38.901"
                    folder.mkdir()
                    (folder / "00000.docx").mkdir()
                    main = folder / "38901-j00.DoCx"
                    if has_body:
                        main.write_bytes(b"synthetic body boundary")
                    with patch.object(module, "INPUT_DIR", source), \
                            patch("socket.socket.connect", side_effect=AssertionError("network blocked")), \
                            patch("socket.create_connection", side_effect=AssertionError("network blocked")):
                        discovered = module.discover_tr_files()
                    self.assertEqual(discovered, {"38.901": main} if has_body else {})

    def test_actual_six_wg_main_requires_metadata_for_all_selected_inputs(self):
        """선택 TR의 메타데이터가 빠지면 첫 파싱·저장 전에 기존 산출물을 보존한다."""
        for wg in (*[f"RAN{i}" for i in range(1, 6)], "TSG_RAN"):
            filename = "01_parse_tr_sections.py" if wg == "RAN5" else "01_parse_tr_chunks.py"
            path = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-9/tr-parser" / filename
            name = f"tr_metadata_admission_{wg.lower()}"
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            with patch.dict(sys.modules, {name: module}), patch.object(sys, "path", list(sys.path)), \
                    patch("socket.socket.connect", side_effect=AssertionError("network blocked")), \
                    patch("socket.create_connection", side_effect=AssertionError("network blocked")):
                spec.loader.exec_module(module)
                cases = (("normal", "no_sections", "empty_body", "partial", "missing")
                         if wg != "TSG_RAN" else ("normal", "partial", "missing"))
                for case in cases:
                    with self.subTest(wg=wg, case=case), tempfile.TemporaryDirectory() as temp:
                        root = Path(temp)
                        source, output = root / "input", root / "output"
                        selected = ("38.901", "38.903")
                        filenames = {number: number.replace(".", "") + "-j00.docx"
                                     for number in selected}
                        previous = {}
                        for number in selected:
                            folder = source / number
                            folder.mkdir(parents=True)
                            (folder / filenames[number]).write_bytes(b"synthetic DOCX boundary")
                            target = output / number / "chunks.json"
                            target.parent.mkdir(parents=True)
                            target.write_bytes(b"previous generation")
                            previous[target] = target.read_bytes()
                        summary = output / "parse_summary.json"
                        summary.write_bytes(b"previous summary")
                        previous[summary] = summary.read_bytes()

                        # 빈 속성은 기존 허용값이다. 여기서는 선택한 번호의 키 존재만 검사한다.
                        metadata_fields = {"trVersion": "", "trStatus": "", "trTitle": ""} if wg == "RAN5" else {}
                        metadata = {number: dict(metadata_fields) for number in selected}
                        if case == "partial":
                            metadata.pop(selected[-1])
                        elif case == "missing":
                            metadata.clear()

                        def parsed(number, *_args):
                            if case == "no_sections":
                                return ([], {}) if wg == "RAN5" else []
                            cls = module.SectionChunk if wg == "RAN5" else module.TRSectionChunk
                            identity = {"section_id" if wg == "RAN5" else "tr_section_id": number + "-1"}
                            section = cls(**identity, tr_number=number, section_number="1",
                                          section_title="Synthetic section", level=1)
                            if case != "empty_body":
                                section.put(section.body_paragraphs, "Synthetic source paragraph. " * 20)
                            return ([section], {}) if wg == "RAN5" else [section]

                        parse_name = ("parse_tr_with_annexes" if wg in {"RAN1", "RAN3", "RAN4"}
                                      else "parse_tr_for_vectordb")
                        meta_name = "load_tr_meta_from_neo4j" if wg == "RAN5" else "load_tr_metadata"
                        with contextlib.ExitStack() as stack:
                            stack.enter_context(patch.object(module, "INPUT_DIR", source))
                            stack.enter_context(patch.object(module, "OUTPUT_DIR", output))
                            stack.enter_context(patch.object(module, meta_name, return_value=metadata))
                            parse = stack.enter_context(patch.object(module, parse_name, side_effect=parsed))
                            generate = stack.enter_context(patch.object(module, "generate_chunks",
                                                                        wraps=module.generate_chunks))
                            save = stack.enter_context(patch.object(module, "save_chunks", wraps=module.save_chunks))
                            # 토크나이저 I/O를 대체하고 실제 청크 조립·저장·main 제어흐름은 실행한다.
                            stack.enter_context(patch.object(module, "_enforce_hard_max",
                                                             side_effect=lambda rows, **_kw: rows))
                            if hasattr(module, "configure_logging"):
                                stack.enter_context(patch.object(module, "configure_logging"))
                            if wg == "RAN5":
                                stack.enter_context(patch.object(module, "TR_FILES",
                                                                 {**filenames, "38.999": "absent.docx"}))
                            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                            result = module.main()

                        if case == "normal":
                            self.assertEqual(result, 0)
                            self.assertEqual(parse.call_count, len(selected))
                            self.assertEqual(generate.call_count, len(selected))
                            self.assertEqual(save.call_count, len(selected))
                            for number in selected:
                                saved = json.loads((output / number / "chunks.json").read_text())
                                self.assertTrue(saved["chunks"])
                                for chunk in saved["chunks"]:
                                    fields = ("trTitle", "trVersion", "trStatus") if wg == "RAN5" else ("release", "status")
                                    self.assertTrue(all(chunk[field] == "" for field in fields))
                            self.assertIsInstance(json.loads(summary.read_text()), dict)
                        elif case in ("no_sections", "empty_body"):
                            self.assertEqual(result, 1)
                            parse.assert_called_once()
                            generate.assert_called_once()
                            save.assert_not_called()
                            self.assertEqual({target: target.read_bytes() for target in previous}, previous)
                            self.assertEqual(set(output.rglob("*.json")), set(previous))
                        else:
                            self.assertEqual(result, 1)
                            parse.assert_not_called()
                            generate.assert_not_called()
                            save.assert_not_called()
                            self.assertEqual({target: target.read_bytes() for target in previous}, previous)
                            self.assertEqual(set(output.rglob("*.json")), set(previous))

    def test_actual_five_wg_wrapped_docx_preserves_sections_tables_math_and_exclusions(self):
        """합성 DOCX의 블록 래퍼를 풀어 읽으며 WG별 절 제외 정책과 문서 순서를 유지한다."""
        from docx import Document
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        def add_math(paragraph, value):
            math = OxmlElement("m:oMath")
            run, text = OxmlElement("m:r"), OxmlElement("m:t")
            text.text = value
            run.append(text)
            math.append(run)
            paragraph._p.append(math)

        def wrap(block, kind, *, toc=False):
            wrapper = OxmlElement("w:" + kind)
            if kind == "sdt":
                if toc:
                    properties, part = OxmlElement("w:sdtPr"), OxmlElement("w:docPartObj")
                    gallery = OxmlElement("w:docPartGallery")
                    gallery.set(qn("w:val"), "Table of Contents")
                    part.append(gallery)
                    properties.append(part)
                    wrapper.append(properties)
                content = OxmlElement("w:sdtContent")
                content.append(block)
                wrapper.append(content)
            else:
                wrapper.append(block)
            return wrapper

        def add_toc(doc, number):
            heading = doc.add_paragraph(f"{number}\tSynthetic TOC heading", style="Heading 1")
            wrapper = wrap(heading._p, "sdt", toc=True)
            content = wrapper.find(qn("w:sdtContent"))
            content.append(doc.add_paragraph("SYNTHETIC_TOC_NOISE")._p)
            doc.element.body.insert(-1, wrapper)

        def write_docx(path, variant):
            doc = Document()
            doc.add_paragraph("Foreword", style="Heading 1")
            doc.add_paragraph("SYNTHETIC_FOREWORD")
            add_toc(doc, 88)
            doc.add_paragraph("1\tOverview", style="Heading 1")
            doc.add_paragraph("First synthetic paragraph.")
            table = doc.add_table(rows=2, cols=2)
            for cell, value in zip(table._cells, ("Cell A", "Cell B", "Cell C", "Cell D")):
                cell.text = value
            add_math(table.cell(0, 0).paragraphs[0], "table_math_value")
            add_math(doc.add_paragraph("Equation "), "synthetic_math_value")
            doc.add_paragraph("After synthetic equation.")
            doc.add_paragraph("2\tReferences", style="Heading 1")
            doc.add_paragraph("SYNTHETIC_REFERENCES")
            doc.add_paragraph("3\tDefinitions", style="Heading 1")
            doc.add_paragraph("SYNTHETIC_DEFINITION")
            doc.add_paragraph("3.1\tTerm", style="Heading 2")
            doc.add_paragraph("SYNTHETIC_TERM_DEFINITION")
            doc.add_paragraph("4\tTechnical procedure", style="Heading 1")
            doc.add_paragraph("Technical body before the second TOC.")
            add_toc(doc, 89)
            doc.add_paragraph("Technical body after the second TOC.")
            if variant != "direct":
                for block in list(doc.element.body):
                    if block.tag == qn("w:sectPr"):
                        continue
                    position = doc.element.body.index(block)
                    wrapped = wrap(block, "customXml" if variant == "customXml" else "sdt")
                    if variant == "nested":
                        wrapped = wrap(wrap(wrapped, "customXml"), "sdt")
                    doc.element.body.insert(position, wrapped)
            path.parent.mkdir()
            doc.save(path)

        with tempfile.TemporaryDirectory() as temp:
            paths = {variant: Path(temp) / variant / "synthetic.docx"
                     for variant in ("direct", "sdt", "customXml", "nested")}
            for variant, path in paths.items():
                write_docx(path, variant)
            for wg in (f"RAN{i}" for i in range(1, 6)):
                filename = "01_parse_tr_sections.py" if wg == "RAN5" else "01_parse_tr_chunks.py"
                path = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-9/tr-parser" / filename
                name = f"tr_wrapped_docx_{wg.lower()}"
                spec = importlib.util.spec_from_file_location(name, path)
                module = importlib.util.module_from_spec(spec)
                with patch.dict(sys.modules, {name: module}), patch.object(sys, "path", list(sys.path)), \
                        patch("socket.socket.connect", side_effect=AssertionError("network blocked")), \
                        patch("socket.create_connection", side_effect=AssertionError("network blocked")):
                    spec.loader.exec_module(module)
                    expected = None
                    for variant, docx_path in paths.items():
                        with self.subTest(wg=wg, variant=variant):
                            parsed = module.parse_tr_for_vectordb("38.901", docx_path)
                            sections = parsed[0] if wg == "RAN5" else parsed
                            snapshot = [vars(section) for section in sections]
                            if expected is None:
                                expected = snapshot
                            self.assertEqual(snapshot, expected)
                            numbers = [section.section_number for section in sections]
                            self.assertEqual(numbers, ["1", "3", "3.1", "4"] if wg == "RAN5" else ["1", "4"])
                            joined = "\n".join(block for section in sections for block in section.blocks)
                            for excluded in ("SYNTHETIC_TOC_NOISE", "SYNTHETIC_FOREWORD", "SYNTHETIC_REFERENCES"):
                                self.assertNotIn(excluded, joined)
                            self.assertEqual("SYNTHETIC_DEFINITION" in joined, wg == "RAN5")
                            first = "\n".join(sections[0].blocks)
                            markers = ("First synthetic paragraph.", "Cell A", "synthetic_math_value", "After synthetic equation.")
                            for marker in (*markers, "table_math_value"):
                                self.assertEqual(first.count(marker), 1)
                            positions = [first.index(marker) for marker in markers]
                            self.assertEqual(positions, sorted(positions))
                            self.assertIn("Technical body after the second TOC.", sections[-1].blocks)

    def test_missing_latest_input_preserves_release_plan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw, output = root / "raw", root / "out"
            release = raw / "38.901" / "Rel-19"
            release.mkdir(parents=True)
            output.mkdir()
            previous = output / "release_groups.json"
            previous.write_text("previous plan")
            env = dict(OUT_DIR=output, RAW_DIR=raw, WG=WG, sys=sys,
                       defaultdict=defaultdict, hashlib=hashlib, INPUT_REL="__input__",
                       p9=types.SimpleNamespace(load_tr_metadata=lambda: {}, discover_tr_files=lambda: {}),
                       rel_key=lambda name: name, find_main_docx=lambda *args: release / "synthetic.docx",
                       parse_docx=lambda *args: [self.chunk()])
            main = extract(HERE / "tr-parser/02_parse_release_chunks.py", {"main"}, env)["main"]
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as exc:
                main()
            self.assertEqual(exc.exception.code, 1)
            self.assertEqual(previous.read_text(), "previous plan")

    def test_actual_four_wg_release_main_requires_nonempty_latest_input(self):
        """최신 본문 검증이나 계획 게시가 실패하면 이전 계획을 보존한다."""
        from docx import Document

        write_faults = {
            "fsync_error": ("fsync", OSError),
            "fsync_interrupt": ("fsync", KeyboardInterrupt),
            "replace_error": ("replace", OSError),
            "replace_interrupt": ("replace", KeyboardInterrupt),
        }

        def write_docx(path, *, empty=False):
            doc = Document()
            doc.add_paragraph("1\tSynthetic section", style="Heading 1")
            if not empty:
                doc.add_paragraph("Synthetic release body paragraph. " * 30)
            path.parent.mkdir(parents=True, exist_ok=True)
            doc.save(path)

        # RAN3는 living-TR Release 단계가 없다. 지원하는 네 WG의 실제 main을 실행한다.
        for wg in ("RAN1", "RAN2", "RAN4", "RAN5"):
            path = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-9/tr-parser/02_parse_release_chunks.py"
            name = f"tr_release_latest_admission_{wg.lower()}"
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            with patch.dict(sys.modules, {name: module}), patch.object(sys, "path", list(sys.path)), \
                    patch("socket.socket.connect", side_effect=AssertionError("network blocked")), \
                    patch("socket.create_connection", side_effect=AssertionError("network blocked")):
                spec.loader.exec_module(module)
                for case in ("normal", "missing", "empty", "parse_error", *write_faults):
                    with self.subTest(wg=wg, case=case), tempfile.TemporaryDirectory() as temp:
                        root = Path(temp)
                        raw, latest, output = root / "raw", root / "latest", root / "output"
                        release_docx = raw / "38.901/Rel-19/38901-j00.docx"
                        latest_docx = latest / "38.901/38901-j00.docx"
                        write_docx(release_docx)
                        latest.mkdir()
                        if case != "missing":
                            write_docx(latest_docx, empty=case == "empty")
                            if case == "parse_error":
                                latest_docx.write_bytes(b"synthetic damaged DOCX")
                        output.mkdir()
                        previous = output / "release_groups.json"
                        previous.write_bytes(b"previous release plan")
                        previous.chmod(0o640)
                        previous_mode = previous.stat().st_mode & 0o777
                        source_bytes = {p: p.read_bytes() for p in (release_docx, latest_docx) if p.exists()}
                        metadata = {"38.901": {"release": "Rel-19", "status": "under change control",
                                               "trVersion": "19.0.0", "trTitle": "Synthetic TR",
                                               "trStatus": "under change control"}}
                        meta_name = "load_tr_meta_from_neo4j" if wg == "RAN5" else "load_tr_metadata"
                        with contextlib.ExitStack() as stack:
                            stack.enter_context(patch.object(module, "RAW_DIR", raw))
                            stack.enter_context(patch.object(module, "OUT_DIR", output))
                            stack.enter_context(patch.object(module.p9, "INPUT_DIR", latest))
                            stack.enter_context(patch.object(module.p9, meta_name, return_value=metadata))
                            # 임베딩 토크나이저만 대체하고 DOCX 파싱·청크 생성·그룹핑·저장은 실행한다.
                            stack.enter_context(patch.object(module.p9, "_enforce_hard_max",
                                                             side_effect=lambda rows, **_kw: rows))
                            if wg == "RAN5":
                                stack.enter_context(patch.object(module.p9, "TR_FILES",
                                                                 {"38.901": latest_docx.name}))
                            write = stack.enter_context(patch.object(module, "write_json_atomic",
                                                                     wraps=module.write_json_atomic))
                            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                            if case == "normal":
                                self.assertIsNone(module.main())
                            elif case in write_faults:
                                operation, error_type = write_faults[case]
                                failure = error_type("synthetic plan write failure")
                                with patch("common.atomic_io.os." + operation, side_effect=failure), \
                                        self.assertRaises(error_type) as caught:
                                    module.main()
                                self.assertIs(caught.exception, failure)
                                self.assertEqual(previous.read_bytes(), b"previous release plan")
                                self.assertEqual(previous.stat().st_mode & 0o777, previous_mode)
                                self.assertEqual(list(output.iterdir()), [previous])
                                # 실패를 복구한 같은 입력의 재실행은 정상 계획을 게시한다.
                                self.assertIsNone(module.main())
                            else:
                                with self.assertRaises(SystemExit) as caught:
                                    module.main()
                                self.assertEqual(caught.exception.code, 1)
                        if case == "normal" or case in write_faults:
                            self.assertEqual(write.call_count, 2 if case in write_faults else 1)
                            plan = json.loads(previous.read_text())
                            self.assertEqual(plan["wg"], wg)
                            self.assertTrue(plan["trs"]["38.901"]["input_parsed"])
                            self.assertEqual(len(plan["latest_groups"]), 1)
                            self.assertEqual(plan["embed_groups"], [])
                        else:
                            write.assert_not_called()
                            self.assertEqual(previous.read_bytes(), b"previous release plan")
                        self.assertEqual(previous.stat().st_mode & 0o777, previous_mode)
                        self.assertEqual(list(output.iterdir()), [previous])
                        self.assertEqual({p: p.read_bytes() for p in source_bytes}, source_bytes)

    def test_search_prefix_and_finite_score_contract(self):
        evaluate = extract(HERE / "validation/01_validate_search.py", {"evaluate_cq"}, dict(math=math))["evaluate_cq"]
        question = dict(match_mode="prefix", expected_sections=["38.901-5.1"])
        self.assertEqual(evaluate(question, [dict(trSectionId="38.901-5.10", score=.9)])["status"], "FAIL")
        self.assertEqual(evaluate(question, [dict(trSectionId="38.901-5.1.2", score=.9)])["status"], "PASS")
        self.assertEqual(evaluate({"match_mode": "prefix"}, [])["status"], "UNVERIFIED_LABELS")
        self.assertEqual(evaluate({"match_mode": "noise_check", "max_score": 0}, [])["status"], "UNVERIFIED_LABELS")
        with self.assertRaises(ValueError):
            evaluate(question, [dict(trSectionId="38.901-5.1", score=float("nan"))])

    def test_warning_validation_is_not_a_successful_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            cq = root / "cqs.json"
            cq.write_text(json.dumps({"questions": [dict(id="test", category="test", search_query="synthetic")]}))
            config = types.SimpleNamespace(cq_path=cq, output_path=root / "result.json", collection_name="synthetic",
                                           qdrant_host="localhost", qdrant_port=6333)
            for status, expected in (("PASS", 0), ("WARN", 1), ("UNVERIFIED_LABELS", 1)):
                env = dict(Config=object, json=json, datetime=datetime, sys=sys,
                           SearchClient=lambda cfg: types.SimpleNamespace(search=lambda **kw: [], qdrant=Mock()),
                           write_json_atomic=write_json_atomic, write_text_atomic=write_text_atomic,
                           evaluate_cq=lambda *args: dict(status=status, top_score=.5))
                main = extract(HERE / "validation/01_validate_search.py", {"run_validation"}, env)["run_validation"]
                with self.subTest(status=status), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(config), expected)

    def test_actual_five_wg_search_report_preserves_bytes_mode_and_cleans_temporary(self):
        """실제 검증기의 파일별 저장 실패와 재시도를 DB·모델 없이 확인한다."""
        import common.atomic_io as atomic
        for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
            with self.actual_stage(wg, "validation/01_validate_search.py") as module, \
                    tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                chunks_root = root / "chunks"
                chunk_path = chunks_root / "38.901/chunks.json"
                chunk_path.parent.mkdir(parents=True)
                chunk_path.write_text(json.dumps([dict(trNumber="38.901", sectionId="38.901-1",
                    trTitle="Synthetic TR", trVersion="1.0.0", text="Synthetic source", tokenCount=3)]))
                cq_path = root / "questions.json"
                cq_path.write_text(json.dumps({"questions": [dict(
                    id="synthetic", cq_id="synthetic", category="synthetic", query="synthetic",
                    search_query="synthetic", match_mode="prefix", expected_sections=["38.901-1"],
                    expected_section_ids=["38.901-1"])]}))
                input_bytes = {path: path.read_bytes() for path in (cq_path, chunk_path)}
                target = root / "output/report.json"
                target.parent.mkdir()
                options = dict(cq_path=cq_path, output_path=target,
                    qdrant_host="synthetic.invalid", qdrant_port=0,
                    collection_name=wg.lower() + "_tr_sections")
                if wg == "RAN5":
                    options.update(chunks_root=chunks_root, skip_kg=True)
                config = module.Config(**options)
                client = Mock()
                client.search.return_value = [dict(trSectionId="38.901-1", sectionId="38.901-1", score=.9)]
                client.get_count.return_value = 1
                with contextlib.ExitStack() as stack:
                    stack.enter_context(patch.object(module, "SearchClient", return_value=client))
                    stack.enter_context(patch("socket.socket.connect", side_effect=AssertionError("network blocked")))
                    stack.enter_context(patch("socket.create_connection", side_effect=AssertionError("network blocked")))
                    stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                    if wg == "RAN5":
                        stack.enter_context(patch.object(module, "Config", return_value=config))
                        stack.enter_context(patch.object(sys, "argv", ["validate", "--skip-kg"]))
                        run = module.main
                    else:
                        run = lambda: module.run_validation(config)
                    for operation in ("fsync", "replace"):
                        for error in (OSError("synthetic report write failure"), KeyboardInterrupt()):
                            with self.subTest(wg=wg, operation=operation, error=type(error).__name__):
                                prior = b"previous TR search report\n"
                                target.write_bytes(prior)
                                target.chmod(0o640)
                                siblings = set(target.parent.iterdir())
                                with patch.object(atomic.os, operation, side_effect=error), \
                                        self.assertRaises(type(error)) as caught:
                                    run()
                                self.assertIs(caught.exception, error)
                                self.assertEqual(target.read_bytes(), prior)
                                self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                                self.assertEqual(set(target.parent.iterdir()), siblings)
                                self.assertEqual(run(), 0)
                                report = json.loads(target.read_text())
                                results = report["searchResults"] if wg == "RAN5" else report["results"]
                                self.assertEqual(results[0]["evaluation"]["status"], "PASS")
                                self.assertEqual(target.stat().st_mode & 0o777, 0o640)
                                self.assertEqual(set(target.parent.iterdir()), siblings)
                                self.assertEqual({path: path.read_bytes() for path in input_bytes}, input_bytes)

    def test_ran1_kg_link_requires_nonempty_complete_evidence(self):
        if WG != "RAN1":
            self.skipTest("RAN1 KG link contract")
        from qdrant_client.http.models import Filter, FieldCondition, MatchValue
        for cq_id in ("TR-CQ-K-1", "TR-CQ-K-4", "TR-CQ-K-2", "TR-CQ-K-3"):
            for case in ("empty", "good", "missing", "late_bad"):
                driver = MagicMock()
                session = driver.__enter__.return_value.session.return_value.__enter__.return_value
                client = Mock()
                field = "release" if cq_id == "TR-CQ-K-2" else "status"
                rows = [] if case == "empty" else [dict(tn=f"TR-{i}", val="expected") for i in range(12)]
                payloads = [] if case == "empty" else [dict(trNumber=r["tn"], **{field: "expected"}) for r in rows]
                if case == "missing":
                    payloads[0] = {}
                if case == "late_bad":
                    payloads[-1][field] = "wrong"
                points = [types.SimpleNamespace(payload=p) for p in payloads]
                client.scroll.side_effect = [(points[:10], "next"), (points[10:], None)] if points else [([], None)]
                client.count.return_value = types.SimpleNamespace(count=0 if case in {"missing", "late_bad"} else 1)
                queries = []
                def read(callback):
                    transaction = Mock()
                    def run(query, **params):
                        queries.append(query)
                        if "count(t)" in query:
                            return [{"c": 0 if case == "late_bad" else 1}]
                        return rows
                    transaction.run.side_effect = run
                    return callback(transaction)
                session.execute_read.side_effect = read
                env = dict(axis=types.SimpleNamespace(bolt_uri=lambda wg: "bolt://fake"),
                           credentials=types.SimpleNamespace(neo4j_auth=lambda: None),
                           Filter=Filter, FieldCondition=FieldCondition, MatchValue=MatchValue)
                function = extract(HERE / "validation/01_validate_search.py", {"_evaluate_kg_link"}, env)["_evaluate_kg_link"]
                fake_neo4j = types.SimpleNamespace(GraphDatabase=types.SimpleNamespace(driver=lambda *a, **kw: driver))
                with self.subTest(cq=cq_id, case=case), patch.dict(sys.modules, {"neo4j": fake_neo4j}):
                    result = function(cq_id, types.SimpleNamespace(collection_name="synthetic"),
                                      types.SimpleNamespace(qdrant=client))
                    self.assertEqual(result["status"], "PASS" if case == "good" else "WARN")
                    if cq_id in {"TR-CQ-K-2", "TR-CQ-K-3"}:
                        self.assertFalse(any("LIMIT" in query for query in queries))
                        self.assertEqual(result["total"], len(points))
                        for call in client.scroll.call_args_list:
                            self.assertEqual(call.kwargs["scroll_filter"].must_not[0].key, "releaseAware")
                driver.__exit__.assert_called_once()

    def test_ran1_parser_outputs_preserve_previous_bytes_on_write_failure(self):
        if WG != "RAN1":
            self.skipTest("RAN1 parser outputs")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "out"
            chunk_dir = output / "38.901"
            chunk_dir.mkdir(parents=True)
            chunk_path, summary_path = chunk_dir / "chunks.json", output / "parse_summary.json"
            chunk_path.write_text(json.dumps({"chunks": [self.chunk()]}))
            stats = dict(totalSections=1, excludedVoid=0, excludedContainer=0, chunkTargetSections=1,
                         giantSections=0, annexSections=0, introductionCount=0, totalChunks=1,
                         tokenDistribution={})
            env = dict(OUTPUT_DIR=output, INPUT_DIR=root, datetime=datetime, json=json,
                       write_json_atomic=write_json_atomic, logger=logging.getLogger("tr-atomic"),
                       configure_logging=lambda: None,
                       load_tr_metadata=lambda: {"38.901": {"release": "", "status": ""}},
                       discover_tr_files=lambda: {"38.901": {"annexes": []}},
                       parse_tr_with_annexes=lambda *args: [],
                       generate_chunks=lambda *args: ([self.chunk()], stats),
                       save_chunks=lambda *args: chunk_path)
            main = extract(HERE / "tr-parser/01_parse_tr_chunks.py", {"main"}, env)["main"]
            save = extract(HERE / "tr-parser/01_parse_tr_chunks.py", {"save_chunks"},
                           dict(OUTPUT_DIR=output, datetime=datetime, Path=Path,
                                write_json_atomic=write_json_atomic))["save_chunks"]
            raw = root / "raw"
            release = raw / "38.901/Rel-19"
            release.mkdir(parents=True)
            release_output = root / "release"
            release_env = dict(OUT_DIR=release_output, RAW_DIR=raw, WG=WG, sys=sys,
                               defaultdict=defaultdict, hashlib=hashlib, INPUT_REL="__input__",
                               write_json_atomic=write_json_atomic,
                               p9=types.SimpleNamespace(load_tr_metadata=lambda: {},
                                    discover_tr_files=lambda: {"38.901": {"main": "fixture"}},
                                    parse_tr_with_annexes=lambda *args: [],
                                    generate_chunks=lambda *args: ([self.chunk()], {})),
                               rel_key=lambda name: name,
                               find_main_docx=lambda *args: release / "synthetic.docx",
                               parse_docx=lambda *args: [self.chunk()])
            release_main = extract(HERE / "tr-parser/02_parse_release_chunks.py", {"main"}, release_env)["main"]
            actions = ((chunk_path, lambda: save([self.chunk()], stats, "38.901")),
                       (summary_path, main),
                       (release_output / "release_groups.json", release_main))
            for target, action in actions:
                target.parent.mkdir(parents=True, exist_ok=True)
                for operation in ("fsync", "replace"):
                    for error_type in (OSError, KeyboardInterrupt):
                        target.write_bytes(b"previous generation")
                        siblings = set(target.parent.iterdir())
                        with self.subTest(target=target.name, operation=operation, error=error_type.__name__), \
                                patch("common.atomic_io.os." + operation, side_effect=error_type("disk")), \
                                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(error_type):
                            action()
                        self.assertEqual(target.read_bytes(), b"previous generation")
                        self.assertEqual(set(target.parent.iterdir()), siblings)
                        with contextlib.redirect_stdout(io.StringIO()):
                            action()
                        self.assertIsInstance(json.loads(target.read_text()), dict)
                if target == chunk_path:
                    target.write_text(json.dumps({"chunks": [self.chunk()]}))

    def test_ran1_release_loader_closes_and_preserves_atomic_report(self):
        if WG != "RAN1":
            self.skipTest("RAN1 release-loader contract")
        from qdrant_client.http import models as qm
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plan_path, report_path = root / "plan.json", root / "nested/report.json"
            plan = dict(wg=WG, trs={"38.901": {"newest": "Rel-19"}},
                        latest_groups=[dict(tr="38.901", sectionNumber="1", releases=["Rel-19"])],
                        embed_groups=[])
            plan_path.write_text(json.dumps(plan))
            for case in ("normal", "count", "payload", "interrupt", "close", "both"):
                client = Mock()
                original = KeyboardInterrupt("stop") if case == "interrupt" else OSError("service")
                close_error = OSError("close")
                if case in {"close", "both"}:
                    client.close.side_effect = close_error
                if case in {"count", "both"}:
                    client.count.side_effect = original
                else:
                    client.count.side_effect = lambda *a, **kw: types.SimpleNamespace(
                        count=0 if any(getattr(c, "key", None) == "releaseAware"
                                       for c in getattr(kw.get("count_filter"), "must", []) or []) else 1)
                if case in {"payload", "interrupt"}:
                    client.set_payload.side_effect = original
                client.scroll.return_value = ([], None)
                env = dict(argparse=__import__("argparse"), json=json, sys=sys, WG=WG,
                           GROUPS_PATH=plan_path, REPORT_PATH=report_path, COLLECTION="synthetic",
                           BATCH=1, TEXT_KEY="text", qm=qm, QdrantClient=lambda **kw: client,
                           write_json_atomic=write_json_atomic,
                           p9=types.SimpleNamespace(Config=lambda: types.SimpleNamespace(
                                                       qdrant_host="blocked", qdrant_port=1),
                                                    EmbeddingClient=lambda cfg: Mock(),
                                                    _accept_chunks=lambda rows: None))
                extract(HERE / "qdrant/02_load_release_points.py",
                        {"main", "_run_with_client", "_accept_release_plan", "count",
                         "latest_layer", "sec_filter", "existing_tr_releases"}, env)
                with self.subTest(case=case), patch.object(sys, "argv", ["test", "--skip-snapshot"]), \
                        contextlib.redirect_stdout(io.StringIO()):
                    if case == "normal":
                        self.assertEqual(env["main"](), 0)
                        self.assertTrue(json.loads(report_path.read_text())["gates"]["total_is_sum"])
                    else:
                        with self.assertRaises(BaseException) as caught:
                            env["main"]()
                        self.assertIs(caught.exception, close_error if case == "close" else original)
                    client.close.assert_called_once_with()
                if case != "normal":
                    continue
                for operation in ("fsync", "replace"):
                    for error_type in (OSError, KeyboardInterrupt):
                        previous = report_path.read_bytes()
                        with self.subTest(operation=operation, error=error_type.__name__), \
                                patch.object(sys, "argv", ["test", "--skip-snapshot"]), \
                                patch("common.atomic_io.os." + operation, side_effect=error_type("disk")), \
                                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(error_type):
                            env["main"]()
                        self.assertEqual(report_path.read_bytes(), previous)
                        self.assertEqual(list(report_path.parent.iterdir()), [report_path])
                        with patch.object(sys, "argv", ["test", "--skip-snapshot"]), \
                                contextlib.redirect_stdout(io.StringIO()):
                            self.assertEqual(env["main"](), 0)
                self.assertEqual(client.close.call_count, 9)

    def test_ran1_blank_default_stops_before_clients(self):
        if WG != "RAN1":
            self.skipTest("RAN1 loader contract")
        for recreate in (False, True):
            env = dict(Config=object, functools=functools, sys=sys,
                       _STAGING_OPEN=[], load_all_chunks=lambda *a, **kw: [self.chunk()],
                       _accept_chunks=lambda rows: None,
                       EmbeddingClient=Mock(side_effect=AssertionError("opened model")),
                       QdrantManager=Mock(side_effect=AssertionError("opened client")))
            env["load_all_chunks"] = lambda *a, **kw: [{**self.chunk(), "text": " \n "}]
            load = extract(HERE / "qdrant/01_load_qdrant.py",
                           {"_abandon_staging_on_error", "load_to_qdrant"}, env)["load_to_qdrant"]
            config = types.SimpleNamespace(collection_name="synthetic", embedding_model="synthetic",
                                           embedding_dim=1, parsed_base=Path("/unused"))
            with self.subTest(recreate=recreate), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(load(config, recreate=recreate), 1)
            env["EmbeddingClient"].assert_not_called()
            env["QdrantManager"].assert_not_called()

    def test_ran1_loader_closes_owned_client_and_preserves_original_error(self):
        if WG != "RAN1":
            self.skipTest("RAN1 loader contract")
        with patch("socket.socket.connect", side_effect=AssertionError("network blocked")), \
                patch("socket.create_connection", side_effect=AssertionError("network blocked")):
            for case in ("normal", "embed_error", "interrupt", "info_error",
                         "close_error", "embed_and_close_error"):
                events, clients = [], []
                original = KeyboardInterrupt("stop") if case == "interrupt" else RuntimeError("embed")
                close_error = RuntimeError("close")
                fail_embedding = [case in ("embed_error", "interrupt", "embed_and_close_error")]

                class Client:
                    def __init__(self, **kwargs):
                        self.closed = 0
                        clients.append(self)
                    def close(self):
                        self.closed += 1
                        events.append("close")
                        if case in ("close_error", "embed_and_close_error"):
                            raise close_error
                    def delete_collection(self, name):
                        events.append(("delete", name))

                class Encoder:
                    def __init__(self, config):
                        self.calls = 0
                    def embed_texts(self, texts):
                        self.calls += 1
                        if self.calls == 2 and fail_embedding[0]:
                            fail_embedding[0] = False
                            raise original
                        return [[1.0] for _ in texts]

                rows = [self.chunk(str(i)) for i in range(2)]
                env = dict(Config=object, hashlib=hashlib, time=time, sys=sys,
                           functools=functools, _STAGING_OPEN=[], QdrantClient=Client,
                           QDRANT_TIMEOUT=1, PointStruct=types.SimpleNamespace,
                           load_all_chunks=lambda *args, **kw: rows, EmbeddingClient=Encoder,
                           qdrant_generation=types.SimpleNamespace(STAGING="staging"),
                           _with_retry=lambda fn, *args, **kwargs: fn(*args, **kwargs))
                extract(HERE / "qdrant/01_load_qdrant.py",
                        {"_abandon_staging_on_error", "QdrantManager", "generate_point_id",
                         "_accept_chunks", "process_batch", "load_to_qdrant"}, env)
                actual_manager = env["QdrantManager"]

                class Manager(actual_manager):
                    def create_collection(self, **kwargs):
                        self.mode, self.name = "staging", "synthetic__replace_staging"
                    def upsert_points(self, points):
                        self.upserted.update(point.id for point in points)
                    def finish_replace(self):
                        events.append("finish")
                        self.promoting = True
                        return len(self.upserted)
                    def get_collection_info(self):
                        if case == "info_error":
                            raise RuntimeError("lookup")
                        return {"points_count": len(self.upserted)}

                env["QdrantManager"] = Manager
                config = types.SimpleNamespace(collection_name="synthetic", batch_size=1,
                                               parsed_base=Path("/unused"), embedding_model="synthetic",
                                               embedding_dim=1, qdrant_host="blocked", qdrant_port=1,
                                               encoder=types.SimpleNamespace(provider="local"))
                load = env["load_to_qdrant"]
                with self.subTest(case=case), contextlib.redirect_stdout(io.StringIO()):
                    if case in ("embed_error", "interrupt", "embed_and_close_error", "close_error"):
                        with self.assertRaises(BaseException) as caught:
                            load(config, recreate=True)
                        self.assertIs(caught.exception, close_error if case == "close_error" else original)
                    else:
                        self.assertEqual(load(config, recreate=True), 0 if case == "normal" else 1)
                    self.assertEqual(clients[0].closed, 1)
                    self.assertEqual(env["_STAGING_OPEN"], [])
                    if case in ("embed_error", "interrupt", "embed_and_close_error"):
                        self.assertIn(("delete", "synthetic__replace_staging"), events)
                        self.assertNotIn("finish", events)
                    if case in ("normal", "embed_error", "interrupt"):
                        self.assertEqual(load(config, recreate=True), 0)
                        self.assertEqual(clients[-1].closed, 1)
                        self.assertEqual(env["_STAGING_OPEN"], [])


if __name__ == "__main__":
    unittest.main()
