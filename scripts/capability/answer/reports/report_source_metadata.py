#!/usr/bin/env python3
"""Report source-metadata aggregation and query observations, without DB/model calls.

Spec: feature/modulation decision report company activity fields.
Ontology: a company activity unit is one distinct source TDoc, with coauthorship.
Cycle: retrieved source rows -> canonical company identity -> distinct document sets.
"""


def company_tdoc_counts(rows: list[dict], canonical_company) -> dict[str, int]:
    """Count each TDoc once per company, including joint submissions.

    Duplicate query rows and aliases do not add votes. The activity population is
    the supplied document set; counts describe submissions, not a stance or support.
    """
    documents: dict[str, set[str]] = {}
    for row in rows:
        number = str(row.get("tdocNumber") or "").strip()
        if not number:
            continue
        companies = row.get("companies") or []
        if isinstance(companies, str):
            companies = [companies]
        for original in companies:
            original = str(original or "").strip()
            if not original:
                continue
            company = canonical_company(original) or original
            documents.setdefault(company, set()).add(number)
    return {company: len(ids) for company, ids in sorted(documents.items())}


DECISION_VDB_COLLECTIONS = (
    "ran1_tdoc_chunks", "ran1_tr_sections", "ran1_cr_chunks", "ran1_ts_sections",
)


def new_vdb_observations(collections=DECISION_VDB_COLLECTIONS) -> dict:
    """지정한 컬렉션의 실제 호출 횟수만 기록하며 실행 간 상태를 공유하지 않는다."""
    return {collection: {"embedding_attempts": 0, "query_attempts": 0,
                         "completed_queries": 0, "embedding_failures": 0,
                         "query_failures": 0, "other_failures": 0,
                         "error_types": [], "blocked_by": ""}
            for collection in collections}


def observe_vdb_call(observations, collection, operation, function, *args, **kwargs):
    """호출 결과·예외를 유지하고 임베딩·조회 성공 여부를 별도로 센다."""
    if operation not in {"embedding", "query"}:
        raise ValueError("VectorDB 관측 작업은 embedding 또는 query여야 합니다")
    row = observations[collection] if observations is not None else None
    if row is not None:
        row[f"{operation}_attempts"] += 1
    try:
        result = function(*args, **kwargs)
    except BaseException as error:
        if row is not None:
            row[f"{operation}_failures"] += 1
            kind = type(error).__name__
            if kind not in row["error_types"]:
                row["error_types"].append(kind)
        raise
    if row is not None and operation == "query":
        row["completed_queries"] += 1
    return result


def vdb_observation_state(row: dict) -> str:
    """정상 빈 응답과 조회 실패·미실행을 구분한다."""
    failures = row["embedding_failures"] + row["query_failures"] + row["other_failures"]
    if failures:
        return "부분 실패" if row["completed_queries"] else "실패"
    return "성공" if row["completed_queries"] else "미실행"


def vdb_observation_note(observations, collection: str) -> str:
    """보고서에 안전한 오류 종류와 실제 시도·완료 횟수를 표시한다."""
    row = (observations or new_vdb_observations([collection]))[collection]
    errors = ", ".join(row["error_types"]) or "없음"
    blocked = f"; 미실행 사유: {row['blocked_by']}" if row["blocked_by"] else ""
    return (f"{vdb_observation_state(row)} — 정상 조회 {row['completed_queries']}/"
            f"{row['query_attempts']}회, 임베딩 실패 {row['embedding_failures']}회, "
            f"조회 실패 {row['query_failures']}회, 기타 실패 {row['other_failures']}회, "
            f"오류 종류: {errors}{blocked}")


def observe_vdb_stage_failure(observations, active_collection, error) -> None:
    """검색 단계 중단을 기록하고 호출하지 못한 컬렉션에 중단 이유를 남긴다.

    앞서 회수한 자료를 유지할지는 각 생성기의 기존 처리 방식을 따른다.
    예외 메시지·주소·자격증명은 기록하지 않는다.
    """
    kind = type(error).__name__
    if active_collection is not None:
        row = observations[active_collection]
        row["other_failures"] += 1
        if kind not in row["error_types"]:
            row["error_types"].append(kind)
    for row in observations.values():
        if not row["embedding_attempts"] and not row["query_attempts"] and not row["other_failures"]:
            row["blocked_by"] = ("연결 실패" if active_collection is None else "선행 검색 중단") + f" ({kind})"
