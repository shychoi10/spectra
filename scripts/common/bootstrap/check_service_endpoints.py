"""WG 접속 설정의 레지스트리 우회와 공용 Qdrant 주소 불일치를 정적으로 검사한다.

Python AST를 읽으며 모듈 import, 자격증명 조회, 네트워크 연결을 수행하지 않는다.
WG 트리에서 NEO4J_URI/BOLT 환경을 직접 읽거나 Bolt 주소를 고정하면 거절한다.
공용화한 Qdrant 소비 경로에는 주소 리터럴의 재도입을 허용하지 않는다.
다른 경로의 기존 Qdrant 주소는 현재 공용 포트와 일치하는지 확인한다.
동적으로 조합한 모든 주소의 실행 시점을 증명하는 검사는 아니다.
"""
from __future__ import annotations

import ast
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.service_endpoints import QDRANT_URL

CENTRAL_QDRANT_CONSUMERS = frozenset({
    'scripts/capability/answer/answer_pipeline/board_semantic_probe.py',
    'scripts/common/common/resolution_vectors.py',
    'scripts/common/data-integrity/check_embedding_space_declaration.py',
    'scripts/tsg/RAN/formal/common/tdoc_supplement_vectors.py',
    'scripts/tsg/RAN/formal/common/reconcile_tdoc_source_metadata.py',
    'scripts/tsg/RAN/formal/common/reconcile_tr_source_identity.py',
    'scripts/tsg/RAN/formal/common/reconcile_tdoc_classified_views.py',
})


def inspect_source(source: str, relative: str) -> list[str]:
    """한 파일의 위반 위치를 반환한다. 주석·docstring은 접속 설정으로 보지 않는다."""
    tree = ast.parse(source, filename=relative)
    issues = []
    is_wg = bool(re.search(r'/(?:RAN[1-5]|TSG_RAN)/', '/' + relative))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)
            and isinstance(n.body[0].value.value, str)}
    for node in ast.walk(tree):
        if is_wg and isinstance(node, ast.Call) and node.args:
            name = ast.unparse(node.func)
            if name in {'os.getenv', 'os.environ.get', 'environ.get', 'getenv'}:
                key = node.args[0]
                if isinstance(key, ast.Constant) and key.value in {'NEO4J_URI', 'NEO4J_BOLT'}:
                    issues.append(f'{relative}:{node.lineno}: WG Neo4j 환경은 service_endpoints.neo4j_uri로 검증해야 합니다')
        if is_wg and isinstance(node, ast.Subscript) and ast.unparse(node.value) in {'os.environ', 'environ'}:
            if isinstance(node.slice, ast.Constant) and node.slice.value in {'NEO4J_URI', 'NEO4J_BOLT'}:
                issues.append(f'{relative}:{node.lineno}: WG Neo4j 환경의 직접 조회를 검증 함수로 옮기세요')
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str) or id(node) in docs:
            continue
        value = node.value
        if not re.match(r'^(?:https?|bolt(?:\+s|\+ssc)?|neo4j(?:\+s|\+ssc)?)://[^\s]+$', value):
            continue
        try:
            parsed = urlsplit(value)
            port = parsed.port
        except ValueError:
            if is_wg and value.startswith(('bolt:', 'neo4j:','bolt+s:', 'bolt+ssc:', 'neo4j+s:', 'neo4j+ssc:')):
                issues.append(f'{relative}:{node.lineno}: WG Bolt 주소가 올바르지 않습니다')
            continue
        if is_wg and parsed.scheme.startswith(('bolt', 'neo4j')) and port != 9:
            issues.append(f'{relative}:{node.lineno}: WG Bolt 주소는 axis 또는 service_endpoints에서 얻어야 합니다')
        # Port 9 is the deliberately unavailable endpoint used by email CQ checks.
        if parsed.scheme in {'http', 'https'} and parsed.hostname in {'localhost', '127.0.0.1'} and port in {6333, 6334}:
            if relative in CENTRAL_QDRANT_CONSUMERS:
                issues.append(f'{relative}:{node.lineno}: QDRANT_URL 정본 대신 주소 리터럴을 사용합니다')
            elif value != QDRANT_URL and port != 6334:
                # 127.0.0.1 is a valid local alias; a different scheme is not the deployed HTTP endpoint.
                if parsed.scheme != 'http':
                    issues.append(f'{relative}:{node.lineno}: 공용 Qdrant HTTP 설정과 scheme이 다릅니다')
            elif port == 6334:
                issues.append(f'{relative}:{node.lineno}: Qdrant gRPC 포트를 HTTP URL로 사용합니다')
    return issues


def inspect_repository(root: Path) -> list[str]:
    issues = []
    for path in sorted((root / 'scripts').rglob('*.py')):
        if path.name.startswith('test_') or '__pycache__' in path.parts:
            continue
        relative = path.relative_to(root).as_posix()
        try:
            issues.extend(inspect_source(path.read_text(encoding='utf-8'), relative))
        except (OSError, UnicodeError, SyntaxError) as exc:
            issues.append(f'{relative}: AST 검사 실패({type(exc).__name__})')
    return issues


def main() -> int:
    root = Path(__file__).resolve().parents[3]
    issues = inspect_repository(root)
    for issue in issues:
        print(issue)
    print(f"{'FAIL' if issues else 'PASS'} 접속 대상 정책: {len(issues)}건")
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
