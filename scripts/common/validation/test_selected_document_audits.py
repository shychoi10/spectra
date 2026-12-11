"""Document audits distinguish missing inputs and follow actual OOXML/Markdown structure."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import audit_extraction_completeness as extraction
import spec_residue_audit as residue
import spec_body_audit as body
import verify_vid_references as vid


class SelectedDocumentAudits(unittest.TestCase):
    def test_body_audit_code_example_cannot_hide_subsequent_body(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            path = root / "phase-7/design-spec/nested/spec.md"
            path.parent.mkdir(parents=True)
            path.write_text("~~~markdown\n## Appendix A\n~~~\nUse scripts/fixture.py\n")
            violations = body.scan_spec(path)
            self.assertEqual([row['category'] for row in violations], ['INTERNAL_PATH'])
            with patch.object(body, 'PROJECT_ROOT', root), patch.object(body.axis, 'tree_path', return_value=root):
                self.assertTrue(body.scan_wg('RAN1', 7))
                with self.assertRaises(ValueError):
                    body.scan_wg('RAN1', 9)
    def test_vid_requires_selected_files_and_ends_appendix_a_at_peer_heading(self):
        with patch.object(vid, "find_spec_files", return_value=[]), self.assertRaises(ValueError):
            vid.verify_wg("RAN1")
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "spec.md"
            path.write_text("Body [P1-V1]\n## Appendix A\n| P1-V1 | check |\n"
                            "### Detail\n| P1-V2 | check |\n## Appendix B\n| P1-V3 | unrelated |\n[P1-V3]\n")
            body, _, definitions, _ = vid.scan_file(path)
            self.assertEqual(definitions, {"P1-V1", "P1-V2"})
            self.assertEqual(body, {"P1-V1", "P1-V3"})

    def test_residue_audit_visits_nested_specs_and_exposes_input_failure(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            nested = root / "phase-7/design-spec/subsystem"
            nested.mkdir(parents=True)
            path = nested / "spec.md"
            path.write_text("   ~~~python\nR1-123456\n   ~~~\nR1-123457\n")
            with patch.object(residue, "PROJECT_ROOT", root), \
                    patch.object(residue.axis, "tree_path", return_value=root):
                issues = residue.walk_wg_specs("RAN3", "7")
                identities = [row['found'] for row in issues if row['category'] == 'TDOC_PREFIX']
                self.assertEqual(identities, ["R1-123457"])
                with self.assertRaises(ValueError):
                    residue.walk_wg_specs("RAN3", "9")
                path.write_bytes(b'\xff')
                with self.assertRaises(UnicodeError):
                    residue.walk_wg_specs("RAN3", "7")

    def test_extraction_audit_reads_relationship_selected_strict_main_part(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "fixture.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Type="http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument" '
                    'Target="/word/body%20part.xml" Id="main"/></Relationships>')
                archive.writestr("word/document.xml", "unused")
                archive.writestr("word/body part.xml", '<w:document xmlns:w="http://purl.oclc.org/ooxml/wordprocessingml/main">'
                    '<w:body><w:p><w:r><w:t>Fixture field descriptions</w:t></w:r></w:p></w:body></w:document>')
            self.assertEqual(extraction.extract_docx_text(path), "Fixture field descriptions")


if __name__ == "__main__":
    unittest.main()
