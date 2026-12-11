#!/usr/bin/env python3
"""feature_grounding.py — Source locators for feature and encoding assertions.

Spec: docs/tsg/RAN/formal/RAN2/phase-3/design-spec/tdoc_ontology_specs(TS).md §Step 8
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: source definitions → evidence-bearing Feature/CapabilityItem relations
배경: A shared token is a retrieval candidate; a definition or encoding field is evidence.
사용: SourceDocument(path), capability_rows(), encoding_fields().
LLM 호출: 없음
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
import re
import threading
import xml.etree.ElementTree as ET
import zipfile
from functools import lru_cache


ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
M = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'
HEAD = re.compile(r'^\s*([A-Za-z][A-Za-z0-9-]*)\s*::=\s*(.*)')
FIELD = re.compile(r'^\s+([a-z][A-Za-z0-9-]*)\s+([A-Z][A-Za-z0-9-]*)\b')
SECTION = re.compile(r'^([A-Z]?\d*(?:\.\d+)*(?:[a-z]\d*)?)(?=[^\d.]|$)\s*(.*)$')
CAPABILITY_SOURCE = 'data/corpus/tsg/RAN/formal/TS/RAN2/source/38.306/Rel-19/38306-j20.docx'
ENCODING_SOURCE = 'data/corpus/tsg/RAN/formal/TS/RAN2/source/38.331/Rel-19/38331-j20.docx'
# TS 38.306 uses lower-case perBC in Rel-17/18/19. TS 38.331's
# corresponding encoding field uses PerBC; this is an explicit reviewed alias.
CAPABILITY_ALIASES = {'codebookParametersfetype2PerBC-r17': 'codebookParametersfetype2perBC-r17'}


def element_text(element: ET.Element) -> str:
    return ''.join(e.text or '' for e in element.iter() if e.tag in {W+'t', M+'t'})


@dataclass(frozen=True)
class Paragraph:
    number: int
    text: str
    style: str
    section: str


class SourceDocument:
    """Read actual DOCX paragraphs and table rows; locators include source hashes."""

    def __init__(self, path: str | Path, *, keep_xml: bool = True, raw: bytes | None = None):
        self.path = Path(path).resolve()
        raw = self.path.read_bytes() if raw is None else raw
        self.sha256 = hashlib.sha256(raw).hexdigest()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.xml = ET.fromstring(archive.read('word/document.xml'))
        self.paragraphs = []
        self._indices = {}
        section = ''
        for number, element in enumerate(self.xml.iter(W+'p')):
            self._indices[id(element)] = number
            style_element = element.find('./'+W+'pPr/'+W+'pStyle')
            style = style_element.get(W+'val', '') if style_element is not None else ''
            text = element_text(element)
            if style.startswith('Heading'):
                match = SECTION.match(text)
                if match and match.group(1):
                    section = match.group(1)
            self.paragraphs.append(Paragraph(number, text, style, section))
        if not keep_xml:
            self.xml = None
            self._indices.clear()

    def evidence(self, numbers: list[int], *, method: str) -> dict:
        numbers = list(dict.fromkeys(numbers))
        return {'evidencePath': str(self.path.relative_to(ROOT)),
                'evidenceSha256': self.sha256,
                'evidenceLocator': {'paragraphs': numbers,
                                    'sections': list(dict.fromkeys(self.paragraphs[i].section for i in numbers))},
                'evidenceQuote': '\n'.join(self.paragraphs[i].text for i in numbers),
                'assessmentMethod': method}

    def section(self, number: str, *, descendants: bool = True) -> list[Paragraph]:
        starts = [p for p in self.paragraphs
                  if p.style.startswith('Heading') and p.section == number]
        if len(starts) != 1:
            raise ValueError(f'{self.path.name}: expected one heading for {number}, found {len(starts)}')
        start = starts[0]
        level = int(re.search(r'\d+', start.style).group())
        result = []
        for paragraph in self.paragraphs[start.number:]:
            if paragraph.number > start.number and paragraph.style.startswith('Heading'):
                next_level = int(re.search(r'\d+', paragraph.style).group())
                if not descendants or next_level <= level:
                    break
            result.append(paragraph)
        return result

    def capability_rows(self) -> dict[str, dict]:
        """Return exact first-cell identifiers and the complete defining table row."""
        result = {}
        for row in self.xml.iter(W+'tr'):
            cells = list(row.findall('./'+W+'tc'))
            if not cells:
                continue
            cell_paragraphs = [element_text(p).strip() for p in cells[0].iter(W+'p')]
            first = next((text for text in cell_paragraphs if text), '')
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9-]*', first):
                continue
            paragraphs = [self._indices[id(p)] for p in row.iter(W+'p')]
            candidate = {'name': first, 'paragraphs': paragraphs,
                             'section': self.paragraphs[paragraphs[0]].section,
                             'cells': [element_text(cell) for cell in cells],
                             'evidence': self.evidence(paragraphs, method='exact capability table-row definition')}
            if first not in result or len(candidate['evidence']['evidenceQuote']) > len(result[first]['evidence']['evidenceQuote']):
                result[first] = candidate
        return result

    def capability_definitions(self) -> dict[str, dict]:
        """Include named subparameters only when their own definition is explicit.

        Merely mentioning a configuration field inside a capability description
        does not make that field a capability (e.g. ltm-SchedulingRequestInfo-r19).
        """
        rows = self.capability_rows()
        result = dict(rows)
        definition = re.compile(r'^[-\u2013]([a-z][A-Za-z0-9-]*)(?:\s+indicates\b|,\s+which\s+indicates\b)')
        for row in rows.values():
            for number in row['paragraphs']:
                match = definition.match(self.paragraphs[number].text.strip())
                if match:
                    name = match.group(1)
                    result.setdefault(name, {'name': name, 'section': row['section'],
                        'parentCapability': row['name'], 'paragraphs': [number],
                        'evidence': self.evidence([row['paragraphs'][0], number],
                            method='explicit named capability subparameter definition in table row')})
        return result

    def encoding_fields(self) -> dict[str, list[dict]]:
        """Map exact ASN.1 field names to their enclosing and declared type IEs.

        A field is recognized only within a named ASN.1 definition. The caller
        must bind a capability table row to that field before asserting a bridge.
        """
        result = {}
        current = None
        head_number = None
        for paragraph in self.paragraphs:
            head = HEAD.match(paragraph.text)
            if head:
                current, head_number = head.group(1), paragraph.number
                continue
            field = FIELD.match(paragraph.text) if paragraph.style == 'PL' else None
            if field and current:
                name, value_type = field.groups()
                result.setdefault(name, []).append({
                    'field': name, 'carrier': current, 'type': value_type,
                    'section': paragraph.section,
                    'paragraph': paragraph.number, 'headParagraph': head_number,
                    'evidence': self.evidence([head_number, paragraph.number],
                                              method='exact ASN.1 encoding field and enclosing named IE')})
        return result


_DOCUMENTS = OrderedDict()
_CACHE_LOCK = threading.RLock()


def _source_document(path: str, *, keep_xml: bool) -> SourceDocument:
    target = (ROOT / path).resolve()
    raw = target.read_bytes()
    key = (target, hashlib.sha256(raw).hexdigest(), keep_xml)
    with _CACHE_LOCK:
        document = _DOCUMENTS.get(key)
        if document is None:
            document = SourceDocument(target, keep_xml=keep_xml, raw=raw)
            _DOCUMENTS[key] = document
            if len(_DOCUMENTS) > 52:
                _DOCUMENTS.popitem(last=False)
        _DOCUMENTS.move_to_end(key)
        return document


def _clear_documents():
    with _CACHE_LOCK:
        _DOCUMENTS.clear()


def source_document(path: str) -> SourceDocument:
    return _source_document(path, keep_xml=True)


@lru_cache(maxsize=1)
def _capability_definitions(document: SourceDocument) -> dict[str, dict]:
    return document.capability_definitions()


def current_capability_definitions() -> dict[str, dict]:
    return _capability_definitions(source_document(CAPABILITY_SOURCE))


def canonical_capability_name(name: str, *, definitions: dict | None = None) -> str | None:
    canonical = CAPABILITY_ALIASES.get(name, name)
    definitions = current_capability_definitions() if definitions is None else definitions
    return canonical if canonical in definitions else None


def source_text(path: str) -> SourceDocument:
    return _source_document(path, keep_xml=False)


# Retain callers' explicit per-validation cache reset API.
source_document.cache_clear = _clear_documents
source_text.cache_clear = _clear_documents
current_capability_definitions.cache_clear = _capability_definitions.cache_clear


def validate_evidence(record: dict, *, documents: dict | None = None) -> None:
    """Check stored quote and locator against current source bytes, without a DB."""
    path = record['evidencePath']
    if documents is None:
        document = source_text(path)
    else:
        if path not in documents:
            documents[path] = source_text(path)
        document = documents[path]
    if document.sha256 != record['evidenceSha256']:
        raise ValueError(f"Source hash changed: {record['evidencePath']}")
    paragraphs = record['evidenceLocator']['paragraphs']
    if (not isinstance(paragraphs, list) or not paragraphs
            or any(type(i) is not int or i < 0 or i >= len(document.paragraphs)
                   for i in paragraphs)
            or len(paragraphs) != len(set(paragraphs))):
        raise ValueError(f"Invalid source paragraph locator: {record['evidencePath']}")
    quote = record['evidenceQuote']
    if not isinstance(quote, str) or not quote.strip():
        raise ValueError(f"Empty source quotation: {record['evidencePath']}")
    actual = '\n'.join(document.paragraphs[i].text for i in paragraphs)
    if actual != quote:
        raise ValueError(f"Source quotation changed: {record['evidencePath']}")
