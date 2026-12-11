"""RAN1 제출자 Source 칸의 회사·역할 해석 API."""
from pathlib import Path
import sys

_COMMON = Path(__file__).resolve().parents[3] / "common" / "phase-1"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from submitter_role_rules import (
    ROLE_WORD, _CHAIR, _CLOSE_ONLY, _DASH_LEADING, _DASH_TRAILING,
    _PAREN_LEADING, _PAREN_TRAILING, _QUALIFIERS, _ROLE, _SPACE_TRAILING,
    _WG_TOKEN, _company, _tidy, is_role_only, unwrap_roles,
    split_source_parts,
)
