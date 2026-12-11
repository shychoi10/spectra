#!/usr/bin/env python3
"""Embedded chart/image targets follow OOXML package relationships."""
import io
import os
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

WG = os.environ.get('SPECTRA_TEST_WG', 'RAN1')
if WG not in {'RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'}:
    raise ValueError('SPECTRA_TEST_WG must select RAN1 through RAN5')
sys.path.insert(0, str(Path(__file__).parents[3] / WG / 'phase-2/report-parser'))
if WG in {'RAN1', 'RAN4'}:
    from chart_extractor import ChartExtractor
from figure_extractor import FigureExtractor

CHART = b'<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart><c:plotArea><c:barChart/></c:plotArea></c:chart></c:chartSpace>'


def package(target, *, main='word/document.xml', mode=''):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('_rels/.rels', '<Relationships><Relationship Type="office/officeDocument" Target="'+main+'"/></Relationships>')
        z.writestr(main, '<document/>')
        directory, name = main.rsplit('/', 1)
        z.writestr(directory+'/_rels/'+name+'.rels', '<Relationships><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="'+target+'" TargetMode="'+mode+'"/></Relationships>')
        z.writestr('word/charts/chart one.xml', CHART)
        z.writestr('word/media/image one.png', b'synthetic image')
    buf.seek(0)
    return zipfile.ZipFile(buf)


class EmbeddedTargets(unittest.TestCase):
    @unittest.skipUnless(WG == 'RAN1', 'RAN1 figure publication contract')
    def test_figure_actual_extraction_preserves_output_and_closes_zip_on_failure(self):
        from docx import Document
        import struct
        import zlib

        def chunk(kind, content):
            return (struct.pack('>I', len(content)) + kind + content
                    + struct.pack('>I', zlib.crc32(kind+content)))
        png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
               + chunk(b'IDAT', zlib.compress(b'\x00\xff\x00\x00')) + chunk(b'IEND', b''))
        module = sys.modules[FigureExtractor.__module__]
        writer = sys.modules[module.save_bytes_atomic.__module__]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root/'source.docx'
            doc = Document(); doc.add_paragraph('Source topic', style='Heading 1')
            doc.add_picture(io.BytesIO(png)); doc.add_paragraph('Figure 1: Synthetic caption'); doc.save(source)
            before = source.read_bytes(); out = root/'out'; out.mkdir()
            destination = out/'FIG-123-001.png'
            extractor = FigureExtractor(source, 'RAN1#123')
            for error in (OSError, KeyboardInterrupt):
                for boundary in ('fsync', 'replace'):
                    with self.subTest(error=error, boundary=boundary):
                        destination.write_bytes(b'previous image')
                        with patch.object(writer.os, boundary, side_effect=error('figure publication failed')):
                            with self.assertRaises(error): extractor.extract_figures(out)
                        self.assertIsNone(extractor._zf)
                        self.assertEqual(destination.read_bytes(), b'previous image')
                        self.assertEqual(list(out.iterdir()), [destination])
                        for _ in range(2):
                            figures, charts = extractor.extract_figures(out)
                            self.assertEqual(len(figures), 1); self.assertEqual(charts, [])
                            self.assertEqual(figures[0].figure_id, 'FIG-123-001')
                            self.assertEqual(figures[0].caption, 'Figure 1: Synthetic caption')
                            self.assertEqual(destination.read_bytes(), png)
                            self.assertIsNone(extractor._zf)
                        self.assertEqual(source.read_bytes(), before)

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 chart publication contract')
    def test_chart_publication_preserves_bytes_on_failure_and_retries(self):
        module = sys.modules[ChartExtractor.__module__]
        writer = sys.modules[module.save_bytes_atomic.__module__]
        candidate = {'chart_target': 'charts/chart1.xml', 'paragraph_index': 0}
        xml = ('<?xml version="1.0" encoding="UTF-16"?>' + CHART.decode()).encode('utf-16')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'source.docx'
            drawing = ('<w:document xmlns:w="'+module.W_NS+'" xmlns:c="'+module.C_NS+
                       '" xmlns:r="'+module.R_NS+'"><w:body><w:p><w:r><w:drawing>'
                       '<c:chart r:id="rId1"/></w:drawing></w:r></w:p></w:body></w:document>')
            with zipfile.ZipFile(source, 'w') as z:
                z.writestr('word/document.xml', drawing)
                z.writestr('word/_rels/document.xml.rels', '<Relationships><Relationship '
                           'Id="rId1" Type="'+module.REL_CHART_TYPE+'" Target="charts/chart1.xml"/></Relationships>')
                z.writestr('word/charts/chart1.xml', xml)
            before = source.read_bytes()
            out = root/'out'; out.mkdir()
            destination = out/'CHT-123-001.xml'
            extractor = ChartExtractor(source, 'RAN1#123')
            for route in ('candidates', 'standalone'):
                def extract():
                    if route == 'candidates':
                        return extractor.extract_charts([candidate], out)
                    return extractor.extract_charts_standalone(out)
                for error in (OSError, KeyboardInterrupt):
                    for boundary in ('write', 'flush', 'fsync', 'replace'):
                        with self.subTest(route=route, error=error, boundary=boundary):
                            destination.write_bytes(b'previous chart'); destination.chmod(0o640)
                            named_temporary = writer.tempfile.NamedTemporaryFile
                            @contextmanager
                            def broken_stream(**kwargs):
                                with named_temporary(**kwargs) as stream:
                                    class Broken:
                                        name = stream.name
                                        def write(self, data):
                                            if boundary == 'write':
                                                stream.write(data[:7])
                                                raise error('partial chart write')
                                            return stream.write(data)
                                        def flush(self):
                                            raise error('chart flush failed')
                                        def fileno(self):
                                            return stream.fileno()
                                    yield Broken()
                            if boundary in ('write', 'flush'):
                                fault = patch.object(writer.tempfile, 'NamedTemporaryFile', broken_stream)
                            else:
                                fault = patch.object(writer.os, boundary, side_effect=error('chart publication failed'))
                            with fault, self.assertRaises(error):
                                extract()
                            self.assertEqual(destination.read_bytes(), b'previous chart')
                            self.assertEqual(list(out.iterdir()), [destination])
                            for _ in range(2):
                                charts = extract()
                                self.assertEqual([chart.chart_id for chart in charts], ['CHT-123-001'])
                                self.assertEqual(charts[0].chart_type, 'barChart')
                                self.assertEqual(destination.read_bytes(), xml)
                                self.assertEqual(destination.stat().st_mode & 0o777, 0o640)
                            self.assertEqual(source.read_bytes(), before)
            destination.unlink()
            user_file = root/'user.xml'; user_file.write_bytes(b'preserved user bytes')
            destination.symlink_to(user_file)
            with self.assertRaisesRegex(ValueError, 'regular file'):
                extractor.extract_charts([candidate], out)
            self.assertEqual(user_file.read_bytes(), b'preserved user bytes')
            self.assertTrue(destination.is_symlink())

    @unittest.skipUnless(WG == 'RAN1', 'RAN1 chart extraction scope')
    def test_chart_scope_skips_invalid_parts_rasters_external_refs_and_annex(self):
        module = sys.modules[ChartExtractor.__module__]
        def drawing(rid, *, raster=False):
            return ('<w:p><w:r><w:drawing>' + ('<a:blip/>' if raster else '')
                    + '<c:chart r:id="'+rid+'"/></w:drawing></w:r></w:p>')
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); source = root/'source.docx'
            body = (drawing('missing') + drawing('broken') + drawing('valid', raster=True)
                    + drawing('external') + drawing('valid')
                    + '<w:p><w:pPr><w:outlineLvl w:val="0"/></w:pPr>'
                      '<w:r><w:t>Annex A source</w:t></w:r></w:p>' + drawing('valid'))
            with zipfile.ZipFile(source, 'w') as z:
                z.writestr('word/document.xml', '<w:document xmlns:w="'+module.W_NS+
                           '" xmlns:a="'+module.A_NS+'" xmlns:c="'+module.C_NS+
                           '" xmlns:r="'+module.R_NS+'"><w:body>'+body+'</w:body></w:document>')
                z.writestr('word/_rels/document.xml.rels', '<Relationships>' + ''.join(
                    '<Relationship Id="'+rid+'" Type="'+module.REL_CHART_TYPE+
                    '" Target="'+target+'"'+mode+'/>'
                    for rid, target, mode in [('valid', 'charts/chart.xml', ''),
                        ('broken', 'charts/broken.xml', ''),
                        ('external', 'charts/chart.xml', ' TargetMode="External"')])+'</Relationships>')
                z.writestr('word/charts/chart.xml', CHART)
                z.writestr('word/charts/broken.xml', '<broken')
            before = source.read_bytes()
            extractor = ChartExtractor(source, 'RAN1#123')
            for _ in range(2):
                charts = extractor.extract_charts_standalone(root/'out')
                self.assertEqual([(c.chart_id, c.paragraph_index) for c in charts], [('CHT-123-001', 4)])
                self.assertEqual((root/'out/CHT-123-001.xml').read_bytes(), CHART)
                empty = root/'unused'
                self.assertEqual(extractor.extract_charts([], empty), [])
                invalid = [{'chart_target': target, 'paragraph_index': 0}
                           for target in ('charts/missing.xml', 'charts/broken.xml')]
                self.assertEqual(extractor.extract_charts(invalid, empty), [])
                self.assertFalse(empty.exists())
            self.assertEqual(source.read_bytes(), before)

    @unittest.skipUnless(WG in {"RAN1", "RAN4"}, "Selected WG uses its integrated chart path")
    def test_chart_resolves_absolute_parent_and_uri_encoded_targets(self):
        for target, main in [('/word/charts/chart%20one.xml', 'word/document.xml'),
                             ('charts/chart%20one.xml', 'word/document.xml'),
                             ('../charts/chart%20one.xml', 'word/alternate/document.xml')]:
            with self.subTest(target=target), package(target, main=main) as z:
                chart = ChartExtractor(Path('unused'), f'{WG}#123')._process_candidate(
                    z, dict(chart_target=target, paragraph_index=0), 0, None)
                self.assertIsNotNone(chart)
                self.assertEqual(chart.chart_path if WG == 'RAN1' else chart.file_path,
                                 'word/charts/chart one.xml')

    def test_figure_uses_same_resolved_part_and_excludes_external_relationship(self):
        for mode in ('', 'External'):
            with self.subTest(mode=mode), package('/word/media/image%20one.png', mode=mode) as z:
                extractor = FigureExtractor(Path('unused'), f'{WG}#123')
                extractor._zf = z
                extractor._load_relationships()
                self.assertEqual(extractor._part_name('rId1'), None if mode else '/word/media/image one.png')


if __name__ == '__main__':
    unittest.main()
