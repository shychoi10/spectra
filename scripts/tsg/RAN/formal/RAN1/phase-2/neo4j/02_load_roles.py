#!/usr/bin/env python3
"""
Load Phase-2 Role data (Summary, SessionNotes) into Neo4j using direct Cypher.

Spec: docs/tsg/RAN/formal/RAN1/phase-2/step1_parsing.md.
Ontology: primary belongsTo, source-qualified reportedUnderAgenda and EvidenceAssertion.
Cycle: canonical roles -> original relationship loader -> guarded source-placement sync.
사용: python3 -B 02_load_roles.py. LLM 호출: none.

Creates/Updates nodes:
- Summary (extending Tdoc)
- SessionNotes (extending Tdoc)

Creates relationships:
- MODERATED_BY (Summary -> Company)
- CHAIRED_BY (SessionNotes -> Company)
- PRESENTED_AT (Summary/SessionNotes -> Meeting)
- REPORTED_UNDER_AGENDA for source-verified report placement
- EvidenceAssertion/Fragment with ASSERTION_SUBJECT, ASSERTION_OBJECT, HAS_EVIDENCE

All three role artifacts are reproduced from accepted source before connecting.
The complete role write is fenced and atomic; registered BELONGS_TO stays owned
by Phase-1. Pending placements without an AgendaItem retain their complete
source record in the evidence artifact; accepted claims use exact live endpoints.

PRESENTED_AT 자리에는 두 생성 코드가 쓴다. phase-1 적재기는 TDoc 목록의 회의를
`_presentedAt` 으로, 이 적재기는 Final Report 가 그 문서를 다룬 회의를 `_reportedAt`
으로 선언한다. 온톨로지는 presentedAt 을 0..* 로 둔다(연속 회의 재상정). 그래서 두
적재기의 되찾기는 두 선언의 합집합 밖의 간선만 지운다. 한쪽 선언만 기준으로 삼으면
다른 생성 코드의 옳은 간선을 지운다.

MODERATED_BY·CHAIRED_BY 도 MERGE 라서, moderator 회사를 읽는 규칙이나 입력이 바뀌면
옛 회사로 가는 간선이 새 간선 곁에 남는다. 이 두 관계를 쓰는 적재기는 이것 하나다.
그래서 이번 실행이 MERGE 한 간선에 `_run` 을 찍고 도장이 다른 간선을 거둔다. 되찾기에서
Company 를 고르는 규칙을 다시 쓰지 않는다. 규칙이 두 벌이면 둘이 어긋나는 자리에서
옳은 간선이 지워진다.
"""

import json
import hashlib
import importlib.util
import uuid
from pathlib import Path
from neo4j import GraphDatabase
import os

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
PROJECT_ROOT = Path(__file__).resolve().parents[7]
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
_FORMAL_COMMON = PROJECT_ROOT / "scripts/tsg/RAN/formal/common"
for _directory in (_SCRIPTS_COMMON, _FORMAL_COMMON):
    if str(_directory) not in sys.path:
        sys.path.insert(0, str(_directory))
from common import axis, credentials  # noqa: E402
from common import service_endpoints as endpoints  # noqa: E402
from ontology.jsonld_context import canonical_document, require_core_context  # noqa: E402


# Paths
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN1"

# Neo4j connection
NEO4J_URI = endpoints.neo4j_uri("RAN1")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()


from attachment_accounting import AttachAccounting as _AttachAccounting


ATTACHMENTS = _AttachAccounting()
ATTACHMENTS.expect("CHAIRED_BY", "MODERATED_BY", "PRESENTED_AT")

ROLE_FILES = ('summaries.jsonld', 'session_notes.jsonld', 'role_agenda_evidence.jsonld')
ROLE_OWNER = 'RAN1:phase2:roles'
ROLE_PREFIX = 'RAN1:role-agenda:'
REGENERATE_ROLES = ('python3 -B scripts/tsg/RAN/formal/RAN1/phase-2/'
                    'ontology/01_generate_jsonld.py --roles-only')


class RoleInputs(dict):
    """Keep accepted role artifacts bound to their complete source generation."""

    def __init__(self, rows, fingerprints, parsed_dir, report_paths):
        super().__init__(rows)
        self.fingerprints = fingerprints
        self.parsed_dir = parsed_dir
        self.report_paths = report_paths

    def check_sources(self):
        if tuple(sorted(self.parsed_dir.glob('RAN1_*.json'))) != self.report_paths:
            raise ValueError('Role parsed-report source list changed; regenerate role artifacts')
        for path, (resolved, digest) in self.fingerprints.items():
            if path.resolve() != resolved:
                raise ValueError(f'Role source target changed: {path.name}')
            current = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            if current != digest:
                raise ValueError(f'Role source SHA changed: {path.name}')


def _role_generator():
    """Reuse the producer's accepted-heading, actual Tdoc and quote validation."""
    path = Path(__file__).resolve().parents[1] / 'ontology/01_generate_jsonld.py'
    spec = importlib.util.spec_from_file_location('_ran1_role_source_generator', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.PROJECT_ROOT = PROJECT_ROOT
    module.PARSED_DIR = PROJECT_ROOT / 'ontology/output/tsg/RAN/formal/parsed_reports/RAN1'
    return module


def _role_rule_paths():
    """Fence the actual heading, accepted-text, Tdoc and RDF normalization rules."""
    from agenda_source_supplements import _rule_paths
    import docx_text
    import decision_marks
    import ontology.jsonld_context as context_rules
    parser = Path(__file__).resolve().parents[1] / 'report-parser'
    return _rule_paths() | {
        Path(__file__), parser / 'role_extractor.py', parser / 'annex.py',
        parser.parent / 'ontology/01_generate_jsonld.py',
        PROJECT_ROOT / 'scripts/tsg/RAN/formal/common/role_agenda_evidence.py',
        *(Path(module.__file__) for module in (context_rules, decision_marks,
            docx_text.docx_reader, docx_text.doc_fields, docx_text.metafile_text)),
    }


def _graph_records(document, label):
    rows = _input_graph(document, label)
    identities = [row.get('@id') for row in rows]
    if any(not isinstance(value, str) or not value for value in identities):
        raise ValueError(f'{label}: every node requires its source @id')
    # A shared Tdoc can occur in several report meetings. Preserve those rows
    # rather than collapse distinct presentation/placement facts by @id.
    return sorted(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in rows)


def _accept_source_generation(inputs):
    """Reproduce all three documents from current source before opening a driver."""
    fingerprints = {}

    def remember(path):
        path = Path(path)
        resolved = path.resolve()
        if not resolved.is_relative_to(PROJECT_ROOT.resolve()):
            raise ValueError(f'Role input must stay inside the repository: {path.name}')
        raw = path.read_bytes() if path.is_file() else None
        fingerprints[path] = (resolved, hashlib.sha256(raw).hexdigest() if raw is not None else None)
        return raw

    for path in sorted(_role_rule_paths()):
        remember(path)
    producer = _role_generator()
    documents = {}
    for name in ROLE_FILES:
        raw = remember(INSTANCES_DIR / name)
        if raw is None:
            raise ValueError(f'Missing {name}; regenerate role artifacts: {REGENERATE_ROLES}')
        document = json.loads(raw)
        require_core_context(document)
        if document['@graph'] != inputs[name]:
            raise ValueError(f'Role input changed while reading {name}')
        documents[name] = document
    report_paths = tuple(sorted(producer.PARSED_DIR.glob('RAN1_*.json')))
    if not report_paths:
        raise ValueError('Role source preflight requires parsed RAN1 reports')
    reports = [json.loads(remember(path)) for path in report_paths]
    for report in reports:
        remember(PROJECT_ROOT / report['docx_path'])
    registration = PROJECT_ROOT / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/tdocs.jsonld'
    remember(registration)
    remember(PROJECT_ROOT / 'ontology/schema/tdoc-ontology.ttl')
    remember(axis.tree_path('ontology_intermediate', wg='RAN1', root=PROJECT_ROOT)
             / 'phase-1/company_aliases_significant.json')
    registered = producer.load_registered_role_agendas(registration)
    placements = producer.prepare_role_placements(reports)
    expected = {
        'summaries.jsonld': producer.generate_summaries_jsonld(reports, registered, placements),
        'session_notes.jsonld': producer.generate_session_notes_jsonld(reports, registered, placements),
        'role_agenda_evidence.jsonld': producer.evidence_document(placements.values(), producer.CONTEXT),
    }
    for name, document in expected.items():
        expected_document = canonical_document(document, wg='RAN1')
        if (documents[name].get('@context') != expected_document['@context']
                or _graph_records(documents[name], name) != _graph_records(expected_document, name)):
            raise ValueError(f'Stale or altered {name}; regenerate role artifacts: {REGENERATE_ROLES}')
    result = RoleInputs(inputs, fingerprints, producer.PARSED_DIR, report_paths)
    result.check_sources()
    return result


def _input_graph(data, label):
    """빈 목록과 잘못된 JSON-LD 구조를 구분한다."""
    if not isinstance(data, dict) or not isinstance(data.get('@graph'), list):
        raise ValueError(f'{label}: @graph 목록이 필요합니다')
    graph = data['@graph']
    if any((not isinstance(row, dict) for row in graph)):
        raise ValueError(f'{label}: 각 항목은 객체여야 합니다')
    return graph

def _input_text(value, label, allow_none=False):
    if allow_none and value is None:
        return
    if not isinstance(value, str):
        raise ValueError(f'{label}: 문자열이 필요합니다')

def _input_property(value, label):
    """기존 nullable/scalar 속성을 보존하고 JSON 객체·중첩 목록을 거부한다."""
    scalar = (str, int, float, bool)
    if value is None or isinstance(value, scalar):
        return
    if isinstance(value, list) and all((isinstance(v, scalar) for v in value)):
        return
    raise ValueError(f'{label}: 스칼라 속성 또는 스칼라 목록이 필요합니다')

def _accept_inputs():
    """전체 의존 입력을 읽고 실제 소비 형식을 쓰기 전에 확인한다."""
    inputs = {name: load_jsonld(name) for name in ROLE_FILES}
    for name in ROLE_FILES[:2]:
        rows = inputs[name]
        for row in rows:
            for field in {'summaries.jsonld': ['roundNumber', 'summaryType', 'title'], 'session_notes.jsonld': ['title']}[name]:
                _input_property(row.get(field), field)
            _input_text(row.get('tdocNumber'), 'tdocNumber')
            key = {'summaries.jsonld': 'moderatedBy', 'session_notes.jsonld': 'chairedBy'}[name]
            if key in row:
                _input_text(row[key], key)
            if 'meeting' in row:
                _input_text(row['meeting'], 'meeting', allow_none=True)
    return _accept_source_generation(inputs)


def load_jsonld(filename: str) -> list[dict]:
    """Load instances from JSON-LD file."""
    path = INSTANCES_DIR / filename
    if not path.is_file():
        raise ValueError(f'Missing {filename}; regenerate role artifacts: {REGENERATE_ROLES}')
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return _input_graph(data, filename)


def parse_company_uri(uri: str) -> str:
    """Parse company URI to get company name."""
    # "tdoc:company/Huawei" -> "Huawei"
    return uri.replace("tdoc:company/", "").replace("_", " ")


class CompanyResolver:
    """역할 문서에 적힌 회사 표기를 Phase-1 Company 하나로 푼다.

    파서는 `Moderator (X)` 의 괄호 안을 그대로 `tdoc:company/<X>` 로 적고, 이 URI 는 Phase-1 이
    `Company.id` 를 만드는 규칙(공백과 `/` 를 `_` 로)과 같다. 그래서 첫 자리는 URI 를 `Company.id`
    와 그대로 맞춘다. `parse_company_uri` 는 `_` 를 공백으로만 되돌리므로 `Nokia/Nokia Shanghai
    Bell` 처럼 `/` 가 든 이름은 원래 모양으로 돌아오지 않아 이름 대조만으로는 짝을 놓친다.
    둘째 자리는 되살린 이름을 `companyName`·`aliases` 와 맞춘다. 괄호 안이 사람 이름이거나
    오타(`Moderator (Haipeng)`·`Moderator (Sumsung)`)면 두 자리가 다 빈다. 셋째 자리는 그 역할
    문서를 낸 회사다. 회사가 풀린 MODERATED_BY 는 거의 모두 그 Summary 의 SUBMITTED_BY 회사와
    같다(사회자 회사가 요약 문서를 낸다). 제출 회사가 정확히 하나일 때만 쓰고, 어느 자리도 하나로
    좁혀지지 않으면 풀지 않고 센다. 붙임은 늘 `Company.id` 로 하므로 한 선언이 여러 회사에
    걸리지 않는다.
    """

    def __init__(self, tx):
        self.ids = set()
        self.by_name = {}
        for row in tx.run("MATCH (c:Company) RETURN c.id AS id, c.companyName AS name, c.aliases AS aliases"):
            self.ids.add(row["id"])
            names = row["name"] if isinstance(row["name"], list) else [row["name"]]
            for name in names + list(row["aliases"] or []):
                self.by_name.setdefault(name, set()).add(row["id"])
        self.tiers = {}
        self.unresolved = []

    def resolve(self, tx, label: str, tdoc_number: str, uri: str):
        if uri in self.ids:
            return self._count("id", uri)
        hits = self.by_name.get(parse_company_uri(uri), set())
        if len(hits) == 1:
            return self._count("name", next(iter(hits)))
        submitters = tx.run(f"""
            MATCH (t:{label}) WHERE t.tdocNumber = $tdocNumber
            MATCH (t)-[:SUBMITTED_BY]->(c:Company)
            RETURN collect(DISTINCT c.id) AS ids
        """, tdocNumber=tdoc_number).single()["ids"]
        if len(submitters) == 1:
            return self._count("submitter", submitters[0])
        self.unresolved.append((label, tdoc_number, uri))
        return self._count("unresolved", None)

    def _count(self, tier: str, company_id):
        self.tiers[tier] = self.tiers.get(tier, 0) + 1
        return company_id

    def report(self, prefix="  "):
        print(f"{prefix}Role company resolution: {self.tiers}")
        for label, tdoc_number, uri in self.unresolved:
            print(f"{prefix}  unresolved {label} {tdoc_number}: {uri}")


def create_summary_nodes(tx, summaries: list[dict]):
    """Create or update Summary nodes (which are also Tdocs).

    Two-pass approach to avoid duplicate nodes:
    - Step 1: Match existing Phase-1 Tdoc by scalar tdocNumber, add Summary label
    - Step 2: Only CREATE new node if Step 1 found no match
    """
    for s in summaries:
        # Step 1: Try to match existing Tdoc and add Summary label
        result = tx.run("""
            MATCH (t:Tdoc) WHERE t.tdocNumber = $tdocNumber
            SET t:Summary,
                t.summaryType = $summaryType,
                t.roundNumber = $roundNumber
            RETURN count(t) AS matched
        """,
            tdocNumber=s["tdocNumber"],
            summaryType=s.get("summaryType"),
            roundNumber=s.get("roundNumber")
        )
        matched = result.single()["matched"]

        # Step 2: Only create new node if no existing Tdoc was found
        if matched == 0:
            tx.run("""
                CREATE (sum:Tdoc:Summary {
                    tdocNumber: $tdocNumber,
                    title: $title,
                    summaryType: $summaryType,
                    roundNumber: $roundNumber
                })
            """,
                tdocNumber=s["tdocNumber"],
                title=s["title"],
                summaryType=s.get("summaryType"),
                roundNumber=s.get("roundNumber")
            )


def create_session_notes_nodes(tx, session_notes: list[dict]):
    """Create or update SessionNotes nodes (which are also Tdocs).

    Two-pass approach to avoid duplicate nodes:
    - Step 1: Match existing Phase-1 Tdoc by scalar tdocNumber, add SessionNotes label
    - Step 2: Only CREATE new node if Step 1 found no match
    """
    for n in session_notes:
        # Step 1: Try to match existing Tdoc and add SessionNotes label
        result = tx.run("""
            MATCH (t:Tdoc) WHERE t.tdocNumber = $tdocNumber
            SET t:SessionNotes
            RETURN count(t) AS matched
        """, tdocNumber=n["tdocNumber"])
        matched = result.single()["matched"]

        # Step 2: Only create new node if no existing Tdoc was found
        if matched == 0:
            tx.run("""
                CREATE (sn:Tdoc:SessionNotes {
                    tdocNumber: $tdocNumber,
                    title: $title
                })
            """,
                tdocNumber=n["tdocNumber"],
                title=n["title"]
            )


def create_summary_relationships(tx, summaries: list[dict], run: str, resolver: CompanyResolver):
    """Create relationships for Summary nodes."""
    for s in summaries:
        # MODERATED_BY relationship
        if "moderatedBy" in s:
            company_id = resolver.resolve(tx, "Summary", s["tdocNumber"], s["moderatedBy"])
            ATTACHMENTS.run(tx, "MODERATED_BY", """
                MATCH (sum:Summary) WHERE sum.tdocNumber = $tdocNumber
                MATCH (c:Company {id: $companyId})
                MERGE (sum)-[r:MODERATED_BY]->(c)
                SET r._run = $run
                RETURN count(*) AS n
            """, tdocNumber=s["tdocNumber"], companyId=company_id, run=run)

        # Link to meeting
        # 미팅 신원의 주인은 Phase-1 이고 산출물의 `meeting` 이 바로 그 `Meeting.id` 다.
        # 표기를 옮겨 적는 두 번째 읽기 규칙을 두면 개최 형식 표기가 갈릴 때마다 짝을 놓친다.
        if "meeting" in s:
            ATTACHMENTS.run(tx, "PRESENTED_AT", """
                MATCH (sum:Summary) WHERE sum.tdocNumber = $tdocNumber
                MATCH (m:Meeting {id: $meetingId})
                MERGE (sum)-[:PRESENTED_AT]->(m)
                SET sum._reportedAt = CASE
                        WHEN sum._reportedRun = $run AND m.id IN sum._reportedAt THEN sum._reportedAt
                        WHEN sum._reportedRun = $run THEN sum._reportedAt + m.id
                        ELSE [m.id] END,
                    sum._reportedRun = $run
                RETURN count(*) AS n
            """, tdocNumber=s["tdocNumber"], meetingId=s["meeting"], run=run)


def create_session_notes_relationships(tx, session_notes: list[dict], run: str, resolver: CompanyResolver):
    """Create relationships for SessionNotes nodes."""
    for n in session_notes:
        # CHAIRED_BY relationship
        if "chairedBy" in n:
            company_id = resolver.resolve(tx, "SessionNotes", n["tdocNumber"], n["chairedBy"])
            ATTACHMENTS.run(tx, "CHAIRED_BY", """
                MATCH (sn:SessionNotes) WHERE sn.tdocNumber = $tdocNumber
                MATCH (c:Company {id: $companyId})
                MERGE (sn)-[r:CHAIRED_BY]->(c)
                SET r._run = $run
                RETURN count(*) AS n
            """, tdocNumber=n["tdocNumber"], companyId=company_id, run=run)

        # Link to meeting
        # 미팅 신원의 주인은 Phase-1 이고 산출물의 `meeting` 이 바로 그 `Meeting.id` 다.
        # 표기를 옮겨 적는 두 번째 읽기 규칙을 두면 개최 형식 표기가 갈릴 때마다 짝을 놓친다.
        if "meeting" in n:
            ATTACHMENTS.run(tx, "PRESENTED_AT", """
                MATCH (sn:SessionNotes) WHERE sn.tdocNumber = $tdocNumber
                MATCH (m:Meeting {id: $meetingId})
                MERGE (sn)-[:PRESENTED_AT]->(m)
                SET sn._reportedAt = CASE
                        WHEN sn._reportedRun = $run AND m.id IN sn._reportedAt THEN sn._reportedAt
                        WHEN sn._reportedRun = $run THEN sn._reportedAt + m.id
                        ELSE [m.id] END,
                    sn._reportedRun = $run
                RETURN count(*) AS n
            """, tdocNumber=n["tdocNumber"], meetingId=n["meeting"], run=run)


def reclaim_report_edges(tx, run: str) -> tuple[int, int]:
    """이번 실행이 새로 적지 않은 보고 선언을 거두고, 어느 선언에도 없는 간선을 지운다.

    MERGE 는 추가만 하므로 Final Report 의 회의 귀속이 바뀌어도 옛 간선은 남는다.
    지우는 범위는 두 생성 코드의 선언(`_presentedAt` ∪ `_reportedAt`) 밖의 간선이다.
    """
    dropped = tx.run("""
        MATCH (n) WHERE (n:Summary OR n:SessionNotes)
          AND n._reportedRun IS NOT NULL AND n._reportedRun <> $run
        REMOVE n._reportedAt, n._reportedRun
        RETURN count(n) AS c
    """, run=run).single()["c"]
    removed = tx.run("""
        MATCH (n)-[r:PRESENTED_AT]->(m:Meeting)
        WHERE (n:Summary OR n:SessionNotes)
          AND m.id <> coalesce(n._presentedAt, '')
          AND NOT m.id IN coalesce(n._reportedAt, [])
        DELETE r
        RETURN count(r) AS c
    """).single()["c"]
    return dropped, removed


def reclaim_role_edges(tx, run: str) -> dict[str, int]:
    """이번 실행이 쓰지 않은 MODERATED_BY·CHAIRED_BY 간선을 지운다.

    두 관계를 쓰는 적재기는 이것 하나이고, 이번 실행이 MERGE 한 간선에는 `_run` 이 찍혀
    있다. 도장이 다른 간선은 옛 회사 읽기나 옛 입력이 남긴 것이다.
    """
    removed = {}
    for label, rel in (("Summary", "MODERATED_BY"), ("SessionNotes", "CHAIRED_BY")):
        removed[rel] = tx.run(f"""
            MATCH (n:{label})-[r:{rel}]->()
            WHERE coalesce(r._run, '') <> $run
            DELETE r
            RETURN count(r) AS c
        """, run=run).single()["c"]
    return removed


def reclaim_role_labels(tx, summaries: list[dict], session_notes: list[dict]) -> dict[str, tuple[int, int]]:
    """이번 입력이 선언하지 않은 TDoc 에서 Summary·SessionNotes 라벨을 거둔다.

    라벨은 `SET t:Summary` 로 더하기만 하므로 파싱 범위가 바뀌어 어떤 TDoc 이 역할 목록에서 빠져도
    라벨과 `summaryType`·`roundNumber` 는 남는다(부록을 읽던 예전 파싱이 붙인 라벨이 그 예다).
    두 라벨을 붙이는 생성 코드는 이 적재기 하나이고 입력은 늘 전체 JSON-LD 이므로, 선언 밖 라벨은 옛
    실행의 것이다. Phase-1 TDoc(`id` 있음)은 라벨만 벗기고, 짝이 없어 이 적재기가 만든 노드(`id`
    없음)는 지운다. 입력이 비면 아무것도 거두지 않는다.
    """
    removed = {}
    for label, items, props in (("Summary", summaries, ", n.summaryType, n.roundNumber"),
                                ("SessionNotes", session_notes, "")):
        declared = [x["tdocNumber"] for x in items]
        if not declared:
            removed[label] = (0, 0)
            continue
        unlabeled = tx.run(f"""
            MATCH (n:{label})
            WHERE n.id IS NOT NULL AND NOT n.tdocNumber IN $declared
            REMOVE n:{label}{props}
            RETURN count(n) AS c
        """, declared=declared).single()["c"]
        deleted = tx.run(f"""
            MATCH (n:{label})
            WHERE n.id IS NULL AND NOT n.tdocNumber IN $declared
            DETACH DELETE n
            RETURN count(*) AS c
        """, declared=declared).single()["c"]
        removed[label] = (unlabeled, deleted)
    return removed


def _role_evidence_rows(inputs):
    assertions, fragments = [], []
    for node in inputs['role_agenda_evidence.jsonld']:
        if node['@type'] == 'EvidenceFragment':
            fragments.append({'id': node['@id'], 'properties': {
                **{key: value for key, value in node.items() if not key.startswith('@')},
                'id': node['@id'], '_roleAgendaOwner': ROLE_OWNER}})
        elif node['@type'] == 'EvidenceAssertion':
            assertions.append({
                'assertionId': node['assertionId'], 'subject': node['assertionSubject'],
                'number': node['assertionSubject'].removeprefix('tdoc:'),
                'object': node['assertionObject'], 'evidence': node['hasEvidence'],
                'status': node['evidenceStatus'], 'properties': {
                    **{key: value for key, value in node.items() if not key.startswith('@')
                       and key not in ('assertionSubject', 'assertionObject', 'hasEvidence')},
                    'id': node['@id']}})
        else:
            raise ValueError(f'Unexpected role evidence class: {node.get("@type")}')
    return assertions, fragments


def _check_role_endpoints(tx, assertions, fragments):
    """Read every actual identity before the transaction performs its first write."""
    rows = tx.run('''
        UNWIND $rows AS row
        OPTIONAL MATCH (t:Tdoc) WHERE t.tdocNumber = row.number
        WITH row, count(t) AS subjects, collect(t.id) AS subjectIds
        OPTIONAL MATCH (canonical:Tdoc {id:row.subject})
        WITH row, subjects, subjectIds, count(canonical) AS canonicalSubjects
        OPTIONAL MATCH (agenda:AgendaItem {id:row.object})
        WITH row, subjects, subjectIds, canonicalSubjects, count(agenda) AS objects
        OPTIONAL MATCH (a:EvidenceAssertion {assertionId:row.assertionId})
        RETURN row.assertionId AS assertionId, subjects, subjectIds, canonicalSubjects, objects,
               count(a) AS existingAssertions
    ''', rows=assertions).data()
    by_id = {row['assertionId']: row for row in rows}
    if len(rows) != len(assertions) or len(by_id) != len(assertions):
        raise ValueError('Incomplete role evidence endpoint preflight')
    accepted, deferred = [], []
    for assertion in assertions:
        row = by_id[assertion['assertionId']]
        if (row['subjects'] != 1 or row['subjectIds'] != [assertion['subject']] or row['canonicalSubjects'] != 1
                or row['objects'] not in (0, 1) or row['existingAssertions'] > 1
                or row['objects'] == 0 and assertion['status'] != 'pending'):
            source_paths = sorted({fragment['properties']['evidencePath'] for fragment in fragments
                                   if fragment['id'] in assertion['evidence']})
            raise ValueError('Missing or ambiguous role evidence endpoint: '
                f'{assertion["assertionId"]} status={assertion["status"]} '
                f'subject={assertion["subject"]} object={assertion["object"]} source={source_paths}')
        if row['objects'] == 0:
            deferred.append(assertion['assertionId'])
        else:
            accepted.append(assertion)
    fragment_ids = {identity for assertion in accepted for identity in assertion['evidence']}
    fragments = [row for row in fragments if row['id'] in fragment_ids]
    rows = tx.run('''
        UNWIND $ids AS id
        OPTIONAL MATCH (e:EvidenceFragment {id:id})
        RETURN id, count(e) AS existingFragments
    ''', ids=[row['id'] for row in fragments]).data()
    if (len(rows) != len(fragments) or {row['id'] for row in rows} != {row['id'] for row in fragments}
            or any(row['existingFragments'] > 1 for row in rows)):
        raise ValueError('Missing or ambiguous role evidence fragment identity preflight')
    return accepted, fragments, deferred


def _write_count(tx, query, rows, label, **params):
    attached = tx.run(query, rows=rows, **params).single()['n']
    if attached != len(rows):
        raise ValueError(f'Role evidence {label}: expected {len(rows)}, attached {attached}')


def _load_role_evidence(tx, assertions, fragments, run):
    """Refresh only this producer's claims and confirmed placement relationships."""
    tx.run('''MATCH (a:EvidenceAssertion)-[r:ASSERTION_SUBJECT|ASSERTION_OBJECT|HAS_EVIDENCE]->()
        WHERE a.assertionId STARTS WITH $prefix DELETE r''', prefix=ROLE_PREFIX).consume()
    _write_count(tx, '''UNWIND $rows AS row
        MERGE (e:EvidenceFragment {id:row.id}) SET e = row.properties
        RETURN count(e) AS n''', fragments, 'fragments')
    _write_count(tx, '''UNWIND $rows AS row
        MERGE (a:EvidenceAssertion {assertionId:row.assertionId}) SET a = row.properties
        WITH row,a
        MATCH (t:Tdoc {id:row.subject}), (agenda:AgendaItem {id:row.object})
        MERGE (a)-[:ASSERTION_SUBJECT]->(t)
        MERGE (a)-[:ASSERTION_OBJECT]->(agenda)
        RETURN count(a) AS n''', assertions, 'assertion endpoints')
    evidence = [{'assertionId': row['assertionId'], 'id': fragment}
                for row in assertions for fragment in row['evidence']]
    _write_count(tx, '''UNWIND $rows AS row
        MATCH (a:EvidenceAssertion {assertionId:row.assertionId}), (e:EvidenceFragment {id:row.id})
        MERGE (a)-[:HAS_EVIDENCE]->(e) RETURN count(e) AS n''', evidence, 'source fragments')
    verified = sorted({(row['subject'], row['object']) for row in assertions
                       if row['status'] == 'source_verified'})
    _write_count(tx, '''UNWIND $rows AS row
        MATCH (t:Tdoc {id:row.subject}), (agenda:AgendaItem {id:row.object})
        MERGE (t)-[r:REPORTED_UNDER_AGENDA]->(agenda)
        SET r._roleAgendaOwner=$owner, r._roleAgendaRun=$run
        RETURN count(r) AS n''', [{'subject': subject, 'object': target} for subject, target in verified],
        'confirmed placements', owner=ROLE_OWNER, run=run)
    tx.run('''MATCH ()-[r:REPORTED_UNDER_AGENDA]->()
        WHERE r._roleAgendaOwner=$owner AND coalesce(r._roleAgendaRun,'')<>$run DELETE r''',
        owner=ROLE_OWNER, run=run).consume()
    tx.run('''MATCH (a:EvidenceAssertion) WHERE a.assertionId STARTS WITH $prefix
        AND NOT a.assertionId IN $ids DETACH DELETE a''', prefix=ROLE_PREFIX,
        ids=[row['assertionId'] for row in assertions]).consume()
    tx.run('''MATCH (e:EvidenceFragment) WHERE e._roleAgendaOwner=$owner
        AND NOT (e)--() DELETE e''', owner=ROLE_OWNER).consume()
    return {'assertions': len(assertions), 'fragments': len(fragments),
            'confirmedPlacements': len(verified)}


def write_role_generation(tx, inputs, run):
    """Fence and commit the role generation as one retriable transaction."""
    inputs.check_sources()
    assertions, fragments = _role_evidence_rows(inputs)
    assertions, fragments, deferred = _check_role_endpoints(tx, assertions, fragments)
    summaries, notes = inputs['summaries.jsonld'], inputs['session_notes.jsonld']
    create_summary_nodes(tx, summaries)
    create_session_notes_nodes(tx, notes)
    resolver = CompanyResolver(tx)
    create_summary_relationships(tx, summaries, run, resolver)
    create_session_notes_relationships(tx, notes, run, resolver)
    evidence = _load_role_evidence(tx, assertions, fragments, run)
    artifact = INSTANCES_DIR / 'role_agenda_evidence.jsonld'
    evidence.update(deferredIds=deferred,
        deferredReason='pending_agenda_endpoint_absent' if deferred else None,
        evidenceArtifact=str(artifact.relative_to(PROJECT_ROOT)),
        evidenceArtifactSha256=inputs.fingerprints[artifact][1])
    reclaimed = (reclaim_report_edges(tx, run), reclaim_role_edges(tx, run),
                 reclaim_role_labels(tx, summaries, notes))
    inputs.check_sources()
    return resolver, evidence, reclaimed


def main():
    """Main function to load all role data into Neo4j."""
    inputs = _accept_inputs()
    print("Connecting to Neo4j...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    try:
        with driver.session() as session:
            # §4.2: 적재 전 Summary·SessionNotes 수 스냅샷
            result = session.run("""
                OPTIONAL MATCH (s:Summary) WITH count(s) AS sum_cnt
                OPTIONAL MATCH (sn:SessionNotes)
                RETURN sum_cnt, count(sn) AS sn_cnt
            """)
            snap = result.single()
            before_summaries = snap["sum_cnt"]
            before_session_notes = snap["sn_cnt"]
            print(f"[Snapshot] 적재 전: Summary={before_summaries}, "
                  f"SessionNotes={before_session_notes}")

            summaries = inputs['summaries.jsonld']
            session_notes = inputs['session_notes.jsonld']
            inputs.check_sources()
            run = uuid.uuid4().hex
            resolver, evidence_stats, reclaimed_stats = session.execute_write(write_role_generation, inputs, run)
            (dropped, reclaimed), role_removed, label_removed = reclaimed_stats
            print(f"  Loaded {len(summaries)} summaries and {len(session_notes)} session notes")
            print(f"  Source-bound role evidence: {evidence_stats}")
            print(f"  Report declarations not renewed by this run, dropped: {dropped}")
            print(f"  PRESENTED_AT edges outside both declarations, removed: {reclaimed}")
            for rel, count in role_removed.items():
                print(f"  {rel} edges not written by this run, removed: {count}")
            for label, (unlabeled, deleted) in label_removed.items():
                print(f"  {label} labels outside this run's input, removed: {unlabeled} (nodes deleted: {deleted})")

            # Summary
            result = session.run("""
                MATCH (s:Summary) RETURN 'Summary' AS type, count(s) AS count
                UNION ALL
                MATCH (sn:SessionNotes) RETURN 'SessionNotes' AS type, count(sn) AS count
            """)

            print("\n" + "="*60)
            print("SUMMARY")
            print("="*60)
            for record in result:
                print(f"  {record['type']}: {record['count']}")

            # Count relationships
            result = session.run("""
                MATCH ()-[r:MODERATED_BY]->() RETURN 'MODERATED_BY' AS type, count(r) AS count
                UNION ALL
                MATCH ()-[r:CHAIRED_BY]->() RETURN 'CHAIRED_BY' AS type, count(r) AS count
            """)

            print("\nRelationships:")
            for record in result:
                print(f"  {record['type']}: {record['count']}")

            # §4.2: 적재 후 Summary·SessionNotes 수
            result = session.run("""
                OPTIONAL MATCH (s:Summary) WITH count(s) AS sum_cnt
                OPTIONAL MATCH (sn:SessionNotes)
                RETURN sum_cnt, count(sn) AS sn_cnt
            """)
            snap_after = result.single()
            after_summaries = snap_after["sum_cnt"]
            after_session_notes = snap_after["sn_cnt"]

    finally:
        driver.close()

    new_summaries = max(0, after_summaries - before_summaries)
    new_session_notes = max(0, after_session_notes - before_session_notes)

    ATTACHMENTS.report()
    resolver.report()
    print("\nDone!")
    print(f"  New summaries: {new_summaries}, New session notes: {new_session_notes}")
    return {
        "summaries": len(summaries),
        "session_notes": len(session_notes),
        "new_summaries": new_summaries,
        "new_session_notes": new_session_notes,
        "role_evidence": evidence_stats,
    }


if __name__ == "__main__":
    import json as _json
    stats = main()
    # Phase-10 §4.2: 파이프라인 메트릭 수집용
    print("##METRICS##" + _json.dumps(stats))
