"""RAN5 TDoc List의 날짜 보정 진입점. 판정 알고리즘은 공통 모듈에서 제공한다."""
from pathlib import Path
import sys

_COMMON = Path(__file__).resolve().parents[3] / "common" / "phase-1"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from date_columns import DATE_COLUMNS, _ambiguous, _swapped, unswap_day_month
