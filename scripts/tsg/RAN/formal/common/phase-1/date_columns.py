"""TDoc List 날짜 열에서 일·월이 뒤바뀐 값을 보정한다.

Spec: scripts/tsg/RAN/formal/common/README.md (WG별 진입점과 공통 구현).
Ontology: ontology/schema/tdoc-ontology.ttl; TDoc 목록의 날짜 값을 정규화한다.
Cycle: 정상 날짜 범위 확인, 모호한 값 비교, 조건을 만족하는 열만 보정.
배경: 다섯 WG에서 같은 보정 조건을 사용하도록 공통 함수로 제공한다.
사용: 각 WG phase-1/jsonld/date_swap.py에서 공개 함수를 가져온다.
LLM 호출: 없음.

일이 13 이상인 정상 날짜로 열의 범위를 정한다. 모호한 날짜가 모두 원래 범위
밖에 있고 일·월을 교환한 값이 모두 범위 안에 있을 때만 해당 열을 보정한다.
정상적인 범위 밖 날짜나 두 해석이 함께 가능한 열은 그대로 유지한다.
"""
from datetime import datetime
from typing import List

import pandas as pd

DATE_COLUMNS = ("Reservation date", "Uploaded")


def _ambiguous(value) -> bool:
    return isinstance(value, datetime) and not pd.isna(value) and value.day <= 12 and value.day != value.month


def _swapped(value: datetime) -> datetime:
    return value.replace(month=value.day, day=value.month)


def unswap_day_month(df: pd.DataFrame, filename: str, notes: List[str]) -> pd.DataFrame:
    """뒤바뀐 열의 일 12 이하 칸을 바꿔 쓴 표를 돌려준다. 바꾼 열은 `notes` 에 한 줄씩 적는다."""
    for column in DATE_COLUMNS:
        if column not in df.columns:
            continue
        values = df[column]
        fixed = [v for v in values if isinstance(v, datetime) and not pd.isna(v) and v.day > 12]
        ambiguous = [v for v in values if _ambiguous(v)]
        if not fixed or not ambiguous:
            continue
        low, high = min(fixed), max(fixed)
        if any(low <= v <= high for v in ambiguous):
            continue
        if not all(low <= _swapped(v) <= high for v in ambiguous):
            continue
        df[column] = [_swapped(v) if _ambiguous(v) else v for v in values]
        notes.append(f"{filename}\t{column}\tswapped={len(ambiguous)}"
                     f"\trange={low.date().isoformat()}..{high.date().isoformat()}")
    return df
