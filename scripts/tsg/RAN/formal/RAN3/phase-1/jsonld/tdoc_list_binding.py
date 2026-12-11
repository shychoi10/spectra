"""TDoc_List의 열 이름과 값 형식을 검사하고 선언된 잉여 열을 제거한다.

본문에 잉여 열이 있으면 헤더와 값의 위치가 어긋날 수 있다. 날짜 열과 참조 번호 열의
값 형식을 검사하고, SURPLUS_BODY_COLUMNS에 선언된 빈 열만 제거한 뒤 헤더를 다시 지정한다.
세 사용 코드가 동일한 검사와 보정 규칙을 사용하도록 이 모듈에 모았다.
"""
import re
from datetime import date, datetime, time
from pathlib import Path
from typing import Dict, List

import pandas as pd

# 날짜와 참조 번호의 형식을 비교할 열.
BINDING_DATE_FIELDS = ('Reservation date', 'Uploaded')
BINDING_REF_FIELDS = ('Is revision of', 'Revised to', 'Reply to', 'Reply in', 'Original LS')

# 날짜·시각 문자열은 값 전체가 패턴에 일치할 때만 허용한다.
# 날짜로 시작하는 LS 제목(`2018-07-13-LS from IEEE 802.…`)이나 문서 번호
# (IEEE `11-16-0694-…`)를 날짜로 판정하지 않도록 전체 일치를 사용한다.
_DATE_PATTERNS = [
    re.compile(r"\d{4}-\d{1,2}-\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?"),
    re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}"
               r"(?:[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?\s*(?:[AaPp][Mm])?)?"),
    # 날짜 없이 시각만 기록된 Excel 값(`00:00:00`)도 시각 패턴으로 허용한다.
    re.compile(r"\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?\s*(?:[AaPp][Mm])?"),
]


def is_date_value(value) -> bool:
    """날짜·시각 객체 또는 날짜·시각 패턴 전체와 일치하는 문자열이면 True를 반환한다."""
    if isinstance(value, (datetime, date, time)):
        return True
    if not isinstance(value, str):
        return False
    return any(p.fullmatch(value.strip()) for p in _DATE_PATTERNS)


def may_be_date_value(value) -> bool:
    """날짜 열에서 허용하는 값이면 True를 반환한다.

    날짜·시각 객체, 날짜·시각 문자열과 Excel 일련값일 수 있는 int·float를 허용한다.
    bool은 수치 날짜로 허용하지 않는다. 참조 번호 열 검사는 is_date_value를 사용하므로
    숫자만으로 된 참조 번호를 날짜로 판정하지 않는다.
    """
    if is_date_value(value):
        return True
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_blank(value) -> bool:
    """빈 문자열과 pandas의 스칼라 결측값을 같은 빈 칸으로 읽는다."""
    return (value is None or (isinstance(value, str) and value == '')
            or bool(pd.isna(value)))


def check_column_binding(df: pd.DataFrame) -> List[str]:
    """날짜·참조 번호 열의 값 형식 오류를 목록으로 반환한다. 빈 목록은 검출된 오류가 없음을 뜻한다."""
    broken: List[str] = []
    for name in BINDING_DATE_FIELDS + BINDING_REF_FIELDS:
        if name not in df.columns:
            continue
        col = df[name]
        if isinstance(col, pd.DataFrame):
            broken.append(f"{name}: 같은 이름의 열 {col.shape[1]}개 — 열 이름이 중복되어 값을 구분할 수 없습니다")
            continue
        wants_date = name in BINDING_DATE_FIELDS
        bad = 0
        sample = None
        for value in col:
            if _is_blank(value):
                continue
            off = not may_be_date_value(value) if wants_date else is_date_value(value)
            if off:
                bad += 1
                if sample is None:
                    sample = repr(value)[:40]
        if bad:
            what = '날짜가 아닌 값' if wants_date else '날짜'
            broken.append(f"{name}: {what} {bad}칸 (예: {sample})")
    return broken


def assert_column_binding(df: pd.DataFrame, filepath) -> None:
    """열 이름과 값 형식 검사에서 오류를 찾으면 ValueError를 발생시킨다."""
    breaks = check_column_binding(df)
    if breaks:
        raise ValueError(
            f"FATAL: {filepath.name} 날짜·참조 번호 열의 값 형식이 헤더와 맞지 않습니다 "
            f"(본문에 열이 더 끼어 값이 밀렸을 수 있다) — {'; '.join(breaks)}"
        )


# 본문에 잉여 빈 열이 있는 파일의 열 인덱스를 명시한다.
# 제거 시 현재 열이 비었는지 다시 확인하며, 선언이 없는 파일에는 적용하지 않는다.
SURPLUS_BODY_COLUMNS: Dict[str, int] = {
    # 헤더 31칸 / 본문 32칸. 본문 6 은 495행 전부 비어 있고, 바로 뒤 본문 7 이
    # `For` 의 닫힌 어휘(Approval·Discussion·Decision·Agreement)를, 본문 8 이
    # `Abstract` 의 자유 서술을 담는다 — 끼어든 자리는 `For` 앞이다. 비어 있는
    # 본문 열은 6·9·10·26·31 다섯이지만 그중 이 뜻을 만족하는 자리는 6 하나다.
    'TDoc_List_Meeting_RAN3#95Bis_05-05-2017.xlsm': 6,
}


def drop_surplus_body_column(df: pd.DataFrame, filepath) -> pd.DataFrame:
    """파일별로 선언된 잉여 본문 열을 제거하고 헤더를 다시 지정한다.

    선언된 열이 현재 범위 안에 있고 모든 값이 비었는지 확인한다. 범위나 값이 다르면
    ValueError를 발생시킨다. 재지정 후 날짜·참조 번호 열의 형식은 호출부에서
    assert_column_binding으로 검사한다. 끝의 빈 열이 생략된 경우에는 남은 열 수만큼
    헤더를 지정하고 사용하지 않은 헤더를 출력한다.
    """
    idx = SURPLUS_BODY_COLUMNS.get(filepath.name)
    if idx is None:
        return df
    width = len(df.columns)
    if idx >= width:
        raise ValueError(
            f"FATAL: {filepath.name} 선언된 잉여 본문 열 {idx} 가 폭 {width} 밖이다."
        )
    col = df.iloc[:, idx]
    if not bool((col.isna() | (col.astype(str).str.strip() == '')).all()):
        raise ValueError(
            f"FATAL: {filepath.name} 선언된 잉여 본문 열 {idx} 가 비어 있지 않다 — 선언 재확인."
        )
    names = [c for c in df.columns if not str(c).startswith('Unnamed: ')]
    kept = df.iloc[:, [i for i in range(width) if i != idx]].copy()
    if len(names) < len(kept.columns):
        raise ValueError(
            f"FATAL: {filepath.name} 잉여 열을 뺀 뒤 이름 {len(names)} 이 "
            f"본문 {len(kept.columns)} 보다 적다 — 선언 재확인."
        )
    spare = names[len(kept.columns):]
    kept.columns = names[:len(kept.columns)]
    print(f"  잉여 본문 열 제거: {filepath.name} 본문 {idx} (폭 {width}→{len(kept.columns)})"
          + (f", 값 없는 열 {spare}" if spare else ""))
    return kept


def _sheet_tdoc_sets(filepath: Path) -> Dict[str, set]:
    """워크북의 시트별 TDoc 번호 집합.

    이름으로 고른 시트가 그 워크북이 담은 것을 대표하는지 내용으로 확인하기 위해 쓴다.
    셀 수 없는 파일은 빈 dict 을 돌려주어 호출부가 기존 규칙을 그대로 쓰게 한다.
    """
    import openpyxl
    try:
        workbook = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
    except Exception:
        return {}
    out: Dict[str, set] = {}
    try:
        for name in workbook.sheetnames:
            rows = workbook[name].iter_rows(values_only=True)
            try:
                header = [str(c).strip() if c is not None else "" for c in next(rows)]
            except StopIteration:
                continue
            col = next((i for i, h in enumerate(header)
                        if h.rstrip("#").strip().lower() == "tdoc"), None)
            if col is None:
                continue
            out[name] = {str(r[col]).strip() for r in rows
                         if col < len(r) and r[col] is not None and str(r[col]).strip()}
    except Exception:
        return {}
    finally:
        workbook.close()
    return out


def load_tdoc_sheets(filepath, column_name_map):
    """세 단계가 같은 지원 시트를 읽는다. 헤더는 시트마다 정규화한 뒤 합친다.

    이름으로 고른 시트를 먼저 두고 가장 큰 진상위집합 하나를 이어 붙인다.
    다른 시트의 문서는 자동 수집하지 않고 수용 집합 밖의 문서 수를 기록한다.
    행 중복과 빈 값 병합은 각 사용 코드의 기존 정책에 맡긴다.
    """
    import openpyxl

    workbook = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
    try:
        sheets = workbook.sheetnames
    finally:
        workbook.close()
    target = next((name for name in sheets if 'tdoc' in name.lower() and 'list' in name.lower()), sheets[0])
    selected = [target]
    notes = []
    sheet_sets = _sheet_tdoc_sets(filepath)
    if target in sheet_sets:
        picked = sheet_sets[target]
        supersets = sorted(((len(values), name) for name, values in sheet_sets.items()
                            if name != target and values > picked), reverse=True)
        if supersets:
            _, winner = supersets[0]
            selected.append(winner)
            notes.append(f"{filepath.name}\tsheet={target}\tsheet-superset-append\t"
                         f"with={winner} {len(picked)}+{len(sheet_sets[winner] - picked)}")
        accepted = set().union(*(sheet_sets[name] for name in selected))
        residue = {name: len(values - accepted) for name, values in sheet_sets.items()
                   if name not in selected and values - accepted}
        if residue:
            notes.append(f"{filepath.name}\tsheet={target}\tsheet-residue\t"
                         + " ".join(f"{name}={count}" for name, count in sorted(residue.items())))

    frames = []
    for name in selected:
        frame = pd.read_excel(filepath, sheet_name=name, engine='openpyxl', dtype=object)
        frame = frame.rename(columns=column_name_map)
        frame = frame.rename(columns={column: 'TDoc' for column in frame.columns
                                      if str(column).strip().rstrip('#').strip().lower() == 'tdoc'})
        duplicates = frame.columns[frame.columns.duplicated()].tolist()
        if duplicates:
            raise ValueError(f"FATAL: {filepath.name} sheet='{name}' 정규화 후 중복 열 {duplicates}")
        frames.append(frame)
    for note in notes:
        label = 'SHEET-APPEND' if '\tsheet-superset-append\t' in note else 'SHEET-RESIDUE'
        print(f"  {label}: {note}")
    return pd.concat(frames, ignore_index=True), target, notes
