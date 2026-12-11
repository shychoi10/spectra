#!/usr/bin/env python3
"""Build source-backed feature assertions from reviewed normative anchors.

Spec: docs/common/process/spectra_operations_rulebook.md §3/§4
Ontology: ontology/schema/tdoc-ontology.ttl (FeatureAssertion/EvidenceFragment)
Cycle: source definitions → reviewed manifest → checked transactional loader
배경: Terms retrieve candidates; definitions, named fields and test purposes ground relations.
사용: python3 scripts/common/ontology/build_feature_grounding.py
LLM 호출: 없음. Review decisions below are explicit, versioned and source-addressed.
"""
from __future__ import annotations
import hashlib
import json
import re
import gc
from pathlib import Path
import sys
import yaml
from feature_grounding import (ROOT, HEAD, SourceDocument, source_document,
    CAPABILITY_SOURCE, ENCODING_SOURCE, CAPABILITY_ALIASES)

sys.path.insert(0, str(ROOT / 'scripts/common'))
from common import review_artifacts

OUT = ROOT / 'ontology/config/feature_grounding_assertions.json'
CORE = 'https://w3id.org/spectra#'
PROV = 'http://www.w3.org/ns/prov#'
OLD_NAMES = {
 'Rel-18 Candidate TCI State Set (PDCCH MAC CE)': 'Rel-18 Candidate Cell TCI State Activation (LTM MAC CE)',
 'Conditional PSCell Addition/Change (CPAC, Rel-18)': 'Subsequent Conditional PSCell Addition/Change (CPAC, Rel-18)',
}
REVIEWED_FEATURE_NAMES = (
    'Rel-15 Type-II Codebook (base)',
    'Rel-16 Enhanced Type-II Codebook',
    'Rel-17 Further Enhanced Type-II Codebook',
    'Rel-18 eType-II CJT (Coherent Joint Transmission)',
    'Rel-18 eType-II Doppler CSI',
    'TCI State Framework (Rel-15 base)',
    'Unified TCI Framework (Rel-17)',
    'Rel-18 Candidate Cell TCI State Activation (LTM MAC CE)',
    'Beam Failure Detection / Recovery (Rel-15 base)',
    'SCell BFR (Rel-16)',
    'Multi-Set BFD/BFR (Rel-17)',
    'Rel-17 BFD/BFR Relaxation (Power Saving)',
    'LTM (L1/L2 Triggered Mobility, Rel-18)',
    'LTM NRDC (Rel-19)',
    'Type-I Codebook (Rel-15 base)',
    'CSI Reporting Framework (Rel-15 base)',
    'CSI-RS Resource Configuration (Rel-15 base)',
    'PDCCH Search Space Configuration (Rel-15 base)',
    'SRS (Sounding Reference Signal, Rel-15 base)',
    'Conditional Handover (CHO, Rel-16)',
    'Conditional PSCell Change (CPC, Rel-16)',
    'Subsequent Conditional PSCell Addition/Change (CPAC, Rel-18)',
)
SOURCES = {
 '38.211': 'data/corpus/tsg/RAN/formal/TS/RAN1/source/38.211/38211-j30.docx',
 '38.213': 'data/corpus/tsg/RAN/formal/TS/RAN1/source/38.213/38213-j30.docx',
 '38.214': 'data/corpus/tsg/RAN/formal/TS/RAN1/source/38.214/38214-j30.docx',
 '38.300': 'data/corpus/tsg/RAN/formal/TS/RAN2/source/38.300/38300-j20.docx',
 '38.321': 'data/corpus/tsg/RAN/formal/TS/RAN2/source/38.321/38321-j20.docx',
 '38.331': ENCODING_SOURCE,
 '38.306': CAPABILITY_SOURCE,
}


def ref(cls, name, spec=None, section=None):
    result = {'class': cls, 'name': name}
    if spec: result['specNumber'] = spec
    if section: result['sectionNumber'] = section
    return result


def evidence_id(e):
    return hashlib.sha256(json.dumps(e, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def section_evidence(spec, section, *, limit=12):
    d = source_document(SOURCES[spec])
    ps = [p.number for p in d.section(section) if p.text.strip()][:limit]
    return d.evidence(ps, method='normative feature definition and applicability clauses; source review')


def ie_evidence(name):
    d = source_document(ENCODING_SOURCE)
    headers = [p for p in d.paragraphs if p.style.startswith('Heading') and p.text.lstrip('–- ').strip() == name]
    definitions = [p for p in d.paragraphs if (m := HEAD.match(p.text)) and m.group(1) == name]
    if not definitions:
        # VarConditionalReconfig is a UE-variable ASN.1 definition and is included.
        raise ValueError('No named ASN.1 definition: '+name)
    start = definitions[0].number
    stop = next((p.number for p in d.paragraphs[start+1:]
                 if HEAD.match(p.text) or p.text.strip().startswith('-- TAG-')), start+80)
    numbers = ([headers[0].number, headers[0].number+1] if headers else []) + list(range(start, min(stop, start+160)))
    return d.evidence(numbers, method='named ASN.1 IE definition and explicit purpose/constituent fields; source review')


def build():
    cat = yaml.safe_load((ROOT/'ontology/config/feature_catalog.yaml').read_text())
    fs = cat['features']; names = [f['name'] for f in fs]
    if names != list(REVIEWED_FEATURE_NAMES):
        raise ValueError('This builder uses the reviewed default catalog in its original order; '
                         'prepare locally reviewed assertions for a customized catalog')
    caps = source_document(CAPABILITY_SOURCE).capability_definitions()
    encoding = source_document(ENCODING_SOURCE).encoding_fields()
    anchors = [
      [('38.214','5.2.2.2.3')], [('38.214','5.2.2.2.5')], [('38.214','5.2.2.2.7')],
      [('38.214','5.2.2.2.8'),('38.214','5.2.2.2.9')],
      [('38.214','5.2.2.2.10'),('38.214','5.2.2.2.11')],
      [('38.214','5.1.5')], [('38.214','5.1.5')], [('38.321','6.1.3.76')],
      [('38.321','5.17')], [('38.321','5.17')], [('38.213','6'),('38.321','6.1.3.58')],
      [('38.331','5.7.13')], [('38.300','9.2.3.5')], [('38.300','9.2.3.5')],
      [('38.214','5.2.2.2.1'),('38.214','5.2.2.2.2')], [('38.214','5.2.1')],
      [('38.214','5.2.2.3')], [('38.213','10.1'),('38.213','13')],
      [('38.214','6.2.1')], [('38.300','9.2.3.4')],
      [('38.331','5.3.5.13')], [('38.331','5.3.5.13.6'),('38.331','5.3.5.13.8')],
    ]
    feature_evidence = {}
    assertions = []

    def add(subject, predicate, obj, evidence, rationale, kind):
        if not evidence or not all(e['evidenceQuote'].strip() for e in evidence):
            raise ValueError('Empty source evidence')
        row = {'subject': subject, 'predicate': predicate, 'object': obj,
               'evidenceStatus': 'source_verified', 'assessmentMethod': rationale,
               'kind': kind, 'evidenceRows': evidence}
        row['assertionId'] = 'feature-'+hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        assertions.append(row)

    for i,f in enumerate(fs):
        ev = [section_evidence(s,n) for s,n in anchors[i]]
        if i == 6: ev.append(caps['unifiedJointTCI-r17']['evidence']); ev.append(caps['unifiedSeparateTCI-r17']['evidence'])
        if i == 9: ev.append(caps['maxNumberSCellBFR-r16']['evidence'])
        if i == 10: ev.append(caps['mTRP-BFR-twoBFD-RS-Set-r17']['evidence'])
        if i == 13: ev.extend([ie_evidence('LTM-ConfigNRDC-r19'),caps['ltm-MCG-SCG-AdditionOrChange-r19']['evidence']])
        if i == 20: ev.append(ie_evidence('VarConditionalReconfig'))
        feature_evidence[f['name']] = ev
        add(ref('Feature',f['name']), PROV+'wasDerivedFrom', ref('EvidenceFragment',evidence_id(ev[0])), ev,
            'Definition/applicability source review of the catalog concept; bounded to the quoted feature configuration or operation, without a claim of expert adjudication.', 'feature_definition')
        for ie in f.get('related_ies_38_331',[]):
            add(ref('Feature',f['name']), CORE+'usesIE', ref('RRCParameter',ie,'38.331'),
                ev+[ie_evidence(ie)], 'Source review: configuration, identifier, or explicitly named capability-encoding constituent of this concept; the ASN.1 definition and feature scope are retained together.', 'feature_ie')
        for cap in f.get('capability_items_38_306',[]):
            if cap not in caps: raise ValueError('No defining capability row: '+cap)
            add(ref('Feature',f['name']), CORE+'hasCapability', ref('CapabilityItem',cap,'38.306'),
                ev+[caps[cap]['evidence']], 'Source review: the capability definition explicitly indicates the feature or the parameter family constituting it, under the quoted applicability conditions.', 'feature_capability')

    # Reviewed correction: the standard still specifies the two codebook choices
    # separately, TCI selection is configuration-dependent, and CHO/LTM interact.
    d = source_document(SOURCES['38.300'])
    cho_ltm = [p.number for p in d.paragraphs if 'CHO' in p.text and 'LTM' in p.text]
    pairs = [(0,1,feature_evidence[names[0]]+feature_evidence[names[1]], 'Separately specified configurable typeII and typeII-r16 codebooks; no global replacement claim.'),
             (5,6,feature_evidence[names[5]]+feature_evidence[names[6]], 'Legacy and unified TCI configurations are related with explicit per-configuration restrictions, not unconditional historical replacement.'),
             (19,12,[d.evidence(cho_ltm,method='explicit normative CHO/LTM interaction')], 'Explicit CHO/LTM interaction on receiving an LTM command while evaluating a conditional handover; no global replacement claim.')]
    for a,b,ev,why in pairs:
        add(ref('Feature',names[a]), CORE+'relatedFeature',ref('Feature',names[b]),ev,why,'replacement_reconciliation')

    # Encoding bridges require BOTH a capability definition (not a mention) and
    # a real capability-message ASN.1 field. The sole spelling exception above
    # is recorded explicitly with its definition/type body, not fuzzy matching.
    primitive = {'ENUMERATED','SEQUENCE','INTEGER','OCTET','BIT','BOOLEAN'}
    live_path = review_artifacts.current_review_input(ROOT, 'feature_source_population.json')
    population = json.loads(live_path.read_text())
    cap_names = {p['capabilityItemName'] for p in population['RAN2']['capabilities']}
    cap_names = {CAPABILITY_ALIASES.get(n,n) for n in cap_names if n != 'ltm-SchedulingRequestInfo-r19'}
    cap_names |= {n for f in fs for n in f.get('capability_items_38_306',[])}
    for name in sorted(cap_names):
        if name not in caps: raise ValueError('Unresolved capability definition: '+name)
        field_name = 'codebookParametersfetype2PerBC-r17' if name == 'codebookParametersfetype2perBC-r17' else name
        fields = [r for r in encoding.get(field_name,[]) if r['section'] in {'6.3.3','6.6.2'}]
        if not fields: raise ValueError('Unresolved capability encoding: '+name)
        for field in fields:
            target = field['carrier'] if field['type'] in primitive else field['type']
            ev = [caps[name]['evidence'],field['evidence'],ie_evidence(target)]
            add(ref('CapabilityItem',name,'38.306'), CORE+'definedByIE',ref('RRCParameter',target,'38.331'),ev,
                'Explicit capability definition bound to its capability-message ASN.1 field '+field['carrier']+'.'+field_name+'; '+('primitive field carried by this IE.' if field['type'] in primitive else 'the field has this named ASN.1 type.')+(' The TS 38.306 perBC / TS 38.331 PerBC spelling distinction is retained as a reviewed source alias.' if field_name!=name else ''),'capability_encoding')

    # Procedure membership is an explicit concept-to-protocol mapping, filtered
    # through the independent source-unit review. Mere co-location is excluded.
    procedure_pairs = {
      5: [('38.321','5.18.4')], 6: [('38.321','5.18.23'),('38.321','5.18.33')],
      7: [('38.321','5.18.36')],
      8: [('38.213','6'),('38.321','5.17'),('38.300','9.2.8')],
      9: [('38.321','5.17')], 10: [('38.213','6'),('38.321','5.17')],
      12: [('38.214','5.2.4a'),('38.321','5.18.35')],
      15: [('38.213','9.2.5.1'),('38.213','9.2.5.2'),('38.321','5.18.6')],
      16: [('38.214','5.1.6.1'),('38.321','5.18.2'),('38.321','5.18.9')],
      17: [('38.213','10'),('38.213','10.1'),('38.213','13')],
      18: [('38.214','6.2.1'),('38.214','6.2.1.1'),('38.214','6.2.1.2'),('38.214','6.2.1.3'),('38.321','5.18.7')],
      19: [('38.401','8.2.1.3')], 20: [('38.401','8.2.1.3')], 21: [('38.401','8.2.1.3')],
    }
    procedure_review = json.loads((ROOT/'ontology/config/procedure_source_assessments.json').read_text())['assessments']
    for i,pairs in procedure_pairs.items():
        for review in procedure_review:
            spec,section = review['specNumber'],review['sectionNumber']
            if (spec,section) not in pairs or review['unitKind']!='individual_protocol_procedure': continue
            # The earlier 38.401 title omits subsequent CPAC, so it is not proof
            # of CPAC membership. Both source editions remain separate targets.
            if i==21 and 'subsequent CPAC' not in review['procedureName']: continue
            if spec in SOURCES:
                ev=[section_evidence(spec,section,limit=20)]
            else:
                path=next((ROOT/'data/corpus/tsg/RAN/formal/TS/RAN3/source'/spec).glob('*.docx'))
                d=SourceDocument(path)
                ps=[p.number for p in d.section(section) if p.text.strip()][:20]
                ev=[d.evidence(ps,method='explicit inter-gNB conditional mobility procedure and named CHO/CPC/subsequent CPAC actions')]
            add(ref('Feature',names[i]),CORE+'hasProcedure',ref('Procedure',review['procedureName'],spec,section),
                feature_evidence[names[i]]+ev,'Source review: this protocol procedure explicitly carries out the named feature operation; separate source-unit assessment confirms a protocol plan, not an encoding or document heading.','feature_procedure')

    # Requirement symbols need their actual defining text, not a token match in
    # an unrelated section. These reviewed sections state the CHO/CPC/BFD limits.
    perf_sections = {
      'TCHO_execution':(19,'6.1.4.2'), 'DCHOwithPSCell_PCell':(19,'6.1.6.1'),
      'DCHOwithPSCell_PSCell':(19,'6.1.6.1'), 'DCHOwithCPC_PCell':(19,'6.1.7.1'),
      'DCHOwithCPC_PSCell':(19,'6.1.7.1'), 'TEvaluate_BFD_SSB':(8,'8.5.2.2'),
      'TEvaluate_BFD_CSI-RS':(8,'8.5.3.2'), 'TIndication_interval_BFD':(8,'8.5.4'),
      'TEvaluate_BFD_SSB_Relax':(11,'8.5.2.4'), 'TEvaluate_BFD_CSI-RS_Relax':(11,'8.5.3.4'),
    }
    for filename, prefix in [('38133-j40_s0-7.docx','6.'),('38133-j40_s8-8.docx','8.')]:
        d=SourceDocument(ROOT/'ontology/input/tsg/RAN/formal/TS/RAN4/38.133'/filename)
        for symbol,(i,section) in perf_sections.items():
            if not section.startswith(prefix):continue
            ps=d.section(section)
            hits=[p.number for p in ps if symbol in p.text or symbol.replace('_','') in p.text.replace('_','')]
            if not hits: raise ValueError('Missing requirement definition '+symbol)
            nums=[p.number for p in ps[:3]]+sorted({n for hit in hits for n in range(max(ps[0].number,hit-1),min(ps[-1].number+1,hit+3))})
            ev=[d.evidence(nums,method='requirement symbol, equation/limit and feature applicability in its defining clause')]
            for feature_i in ([19,20] if symbol.startswith('DCHOwithCPC') else [i]):
                add(ref('Feature',names[feature_i]),CORE+'hasPerfRequirement',ref('PerformanceRequirement',symbol,'38.133'),
                    ev,'Source review: the quantitative definition applies explicitly to this feature; combined CHO-with-CPC delay is linked to both participating concepts.','feature_requirement')

    # All current 38.533 case headings are screened, then membership requires a
    # discriminating test-purpose/applicability statement. CSI-RS occurrence in
    # an RLM measurement is not treated as a CSI-resource-configuration test.
    tests={p['sectionNumber'] for p in population['RAN5']['tests'] if p['specNumber']=='38.533'}
    for path in sorted((ROOT/'data/corpus/tsg/RAN/formal/TS/RAN5/source/38.533').glob('*.docx')):
        if 'cover' in path.name: continue
        d=SourceDocument(path)
        for p in d.paragraphs:
            if not p.style.startswith('Heading') or p.section not in tests: continue
            title=p.text.lower()
            if not re.search('beam failure|conditional handover|ltm|tci state',title):continue
            ps=d.section(p.section)
            # Keep editorial completion conditions as part of the evidence.
            selected=[]
            for q in ps[:60]:
                if 'minimum conformance requirements' in q.text.lower():break
                selected.append(q)
            body='\n'.join(q.text for q in selected).lower()
            i=None
            if 'beam failure' in title and 'beam failure' in body and ('purpose' in body or 'verify' in body):
                if 'relaxed measurement' in title and ('goodservingcellevaluationbfd' in body or 'bfd-relaxation' in body):i=11
                elif 'trp specific' in title and ('q0,0' in body or 'two bfd' in body):i=10
                elif re.search(r'\bscell\b',title):i=9
                elif 'trp specific' not in title:i=8
            elif 'conditional handover' in title and 'conditional handover' in body:i=19
            elif 'ltm' in title and 'ltm' in body and ('cell switch' in body or 'pcell switch' in body or 'pscell switch' in body):i=12
            elif 'tci state' in title and 'tci state' in body and 'switch' in body:
                i=6 if 'unified tci' in body else 5
            if i is None:continue
            ev=[d.evidence([q.number for q in selected],method='exact conformance-case heading, stated test purpose and applicability; editorial scope conditions retained')]
            add(ref('Feature',names[i]),CORE+'hasConformanceTest',ref('ConformanceTest','38.533 §'+p.section,'38.533',p.section),ev,
                'Source review: the test purpose/applicability explicitly tests this feature operation. A link records specified test coverage, including quoted editorial scope, not execution or successful conformance.','feature_test')
        del d
        gc.collect()

    result = {'schemaVersion':1,'catalogVersion':cat['catalog_version'],
              'reviewScope':'22 catalog concept definitions; every catalog IE/capability relation; all current RAN2 capability encoding bridges; source-selected procedure, requirement and test links. source_verified describes source/structural review, not expert adjudication.',
              'featureAliases':OLD_NAMES, 'capabilityAliases':CAPABILITY_ALIASES,
              'rejectedCapabilityMentions':{'ltm-SchedulingRequestInfo-r19': 'Configuration field mentioned in the definition of ltm-SR-ConfIdInCellSwitchCommand-r19, not a capability definition.'},
              'assertions':assertions}
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'assertions':len(assertions),'features':len(feature_evidence),'capabilities':len(cap_names)}))


if __name__ == '__main__': build()
