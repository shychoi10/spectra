"""Ontology verification checkers."""
from .syntax import check_syntax, SyntaxCheckResult
from .version_sync import check_version_sync, VersionSyncResult
from .structure import check_structure, StructureCheckResult
from .doc_consistency import check_doc_consistency, DocConsistencyResult
from .instances import check_instances, InstanceCheckResult

__all__ = [
    'check_syntax', 'SyntaxCheckResult',
    'check_version_sync', 'VersionSyncResult',
    'check_structure', 'StructureCheckResult',
    'check_doc_consistency', 'DocConsistencyResult',
    'check_instances', 'InstanceCheckResult'
]
