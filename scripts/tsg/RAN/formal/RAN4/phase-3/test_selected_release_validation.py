"""One selected TS is sufficient; empty or misidentified parsed input fails."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).parent / "ts-parser/validate_release_integrity.py"


class SelectedRelease(unittest.TestCase):
    def test_small_selection_and_invalid_input(self):
        spec = importlib.util.spec_from_file_location("selected_ran4_validation", SOURCE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for case in ("valid", "empty", "wrong-file", "bad-reference", "external-reference"):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as temp:
                module.PROJECT_ROOT = Path(temp)
                target = Path(temp) / "ontology/output/tsg/RAN/formal/parsed_ts/RAN4"
                target.mkdir(parents=True)
                sections = [] if case == "empty" else [dict(
                    sectionId="38.101-1-Rel-19-1", sectionNumber="1", sectionTitle="Scope",
                    level=1, parentSectionId=None, references=[], isVoid=False,
                    referencesSpec=["3garbage"] if case == "bad-reference" else
                    (["38.999"] if case == "external-reference" else []))]
                data = dict(spec_number="38.101-1", release="Rel-19", specVersion="19.1.0",
                            sections=sections, tables=[], figures=[])
                filename = "ts_38.999_Rel-19.json" if case == "wrong-file" else "ts_38.101-1_Rel-19.json"
                (target / filename).write_text(json.dumps(data))
                totals = dict(spec_releases=1, sections=len(sections), tables=0, figures=0,
                              void_sections=0, references=0,
                              references_spec=sum(len(s["referencesSpec"]) for s in sections))
                summary = dict(total=totals, per_spec_release={"38.101-1_Rel-19": dict(sections=len(sections))})
                (target / "parse_summary_release.json").write_text(json.dumps(summary))
                with patch.object(sys, "argv", ["validate"]), contextlib.redirect_stdout(io.StringIO()), \
                     self.assertRaises(SystemExit) as result:
                    module.main()
                self.assertEqual(result.exception.code, 0 if case in ("valid", "external-reference") else 1)


if __name__ == "__main__":
    unittest.main()
