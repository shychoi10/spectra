"""기존 기능 기획 사용 코드를 공통 마크다운 구조 파서에 연결한다."""

from pathlib import Path
import sys

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_COMMON = str(_ROOT / "scripts/common")
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)

from common.markdown_structure import FENCE_RE, fence_mask  # noqa: E402

__all__ = ["FENCE_RE", "fence_mask"]
