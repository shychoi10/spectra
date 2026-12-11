#!/usr/bin/env python3
"""VectorDB 품질 표본 감사 — 메인 직접 실행 (Neo4j 감사 스타일).

5 WG × 4 컬렉션 (tdoc/ts/cr/tr) × 10 항목 감사(WG 별 병렬).
Qdrant HTTP API 직접 호출. 실측 증거 저장.

점 개수만 exact count 이고, payload 항목은 컬렉션마다 scroll 첫 500점, 벡터 무결성은 첫 10점
표본이다(NaN 은 벡터 앞 10성분, 영벡터는 앞 50성분의 절댓값 합으로 본다).

`--all-vectors --out <receipt>`는 모든 컬렉션의 모든 벡터 성분과 고유 ID의 exact
coverage를 검사한다. `--auxiliary-provenance --out <receipt>`는 보조 컬렉션의
원문·판본·정의/참조 역할을 정식 생성 코드로 재현해 대조한다.

Qdrant 호출이 실패하면 그 컬렉션의 `errors` 에 단계와 오류를 남기고 점 개수는 None 으로 둔다.
실패를 0 으로 적으면 빈 컬렉션과 갈리지 않기 때문이다. 오류가 하나라도 있으면 exit 1 이다.
손상된 응답과 표본 계산 오류도 단계별로 남기며 다른 조회와 컬렉션의 감사를 계속한다.
"""
from __future__ import annotations
import json, time, math, sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib import request as urlrequest
from collections import Counter

QDRANT = "http://localhost:6333"
WGS = ["ran1","ran2","ran3","ran4","ran5"]
COLLECTIONS = ["tdoc_chunks","ts_sections","cr_chunks","tr_sections"]

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_text_atomic

AUDIT_BASE = PROJECT_ROOT / "logs/common/validation/vdb_audit"


def qdrant_get(path: str, body: dict = None, method: str = "GET") -> dict:
    url = f"{QDRANT}{path}"
    data = json.dumps(body).encode() if body else None
    req = urlrequest.Request(url, data=data, method=method,
                             headers={"Content-Type":"application/json"})
    try:
        with urlrequest.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read())
            if not isinstance(result, dict):
                raise ValueError("Qdrant 응답은 객체여야 합니다")
            return result
    except Exception as e:
        return {"error": str(e)}


def _record_error(result: dict, step: str, error: object) -> None:
    result["errors"].append({"step": step, "error": str(error)[:200]})


def _call_ok(result: dict, step: str, r: object) -> bool:
    """호출 실패를 결과의 `errors` 에 남기고 성공 여부를 돌려준다."""
    error = None
    if not isinstance(r, dict):
        error = "Qdrant 응답은 객체여야 합니다"
    elif "error" in r:
        error = r["error"]
    elif r.get("status", "ok") != "ok":
        error = f"Qdrant 응답 상태 오류: {r.get('status')}"
    elif not isinstance(r.get("result"), dict):
        error = "Qdrant result 객체가 없거나 형식이 잘못됐습니다"
    else:
        return True
    _record_error(result, step, error)
    return False


def _payload(point: dict) -> dict:
    payload = point.get("payload")
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ValueError("Qdrant payload는 객체 또는 null이어야 합니다")
    return payload


def _scroll_points(result: dict, step: str, response: object,
                   *, with_payload: bool = False) -> list | None:
    if not _call_ok(result, step, response):
        return None
    points = response["result"].get("points")
    if not isinstance(points, list) or any(not isinstance(p, dict) for p in points):
        _record_error(result, step, "Qdrant points 객체 배열이 없거나 형식이 잘못됐습니다")
        return None
    if with_payload:
        try:
            for point in points:
                _payload(point)
        except ValueError as exc:
            _record_error(result, step, exc)
            return None
    return points


def _audit_payload(pts: list, result: dict) -> None:
    # === 4. Payload schema (key frequency) ===
    key_counter = Counter()
    for p in pts:
        pl = _payload(p)
        for k in pl:
            key_counter[k] += 1
    result["audit"]["payload_keys"] = dict(key_counter.most_common(30))

    # === 5. Key field null/empty rates ===
    key_fields = ["tdocNumber","chunkId","chunkType","specNumber","sectionId","title","text","crNumber","trNumber"]
    field_stats = {}
    for field in key_fields:
        total = 0
        null_or_empty = 0
        for p in pts:
            pl = _payload(p)
            if field in pl:
                total += 1
                v = pl[field]
                if v is None or (isinstance(v, str) and not v.strip()):
                    null_or_empty += 1
        if total > 0:
            field_stats[field] = {
                "total": total, "null_or_empty": null_or_empty,
                "null_pct": round(100*null_or_empty/total, 2)
            }
    result["audit"]["field_null_rate"] = field_stats

    # === 6. chunkType distribution ===
    ct_counter = Counter()
    for p in pts:
        ct = _payload(p).get("chunkType", "__missing__")
        ct_counter[ct] += 1
    result["audit"]["chunkType_dist"] = dict(ct_counter)

    # === 7. Duplicate chunkId ===
    chunk_ids = Counter()
    for p in pts:
        cid = _payload(p).get("chunkId")
        if cid:
            chunk_ids[cid] += 1
    dups = {cid: c for cid, c in chunk_ids.items() if c > 1}
    result["audit"]["duplicate_chunkIds_in_sample"] = {
        "count": len(dups),
        "samples": list(dups.items())[:5]
    }

    # === 8. Token count distribution ===
    token_counts = [_payload(p).get("tokenCount") for p in pts]
    token_counts = [t for t in token_counts if t is not None and isinstance(t, (int,float))]
    if token_counts:
        result["audit"]["token_stats"] = {
            "n": len(token_counts),
            "min": min(token_counts),
            "max": max(token_counts),
            "avg": round(sum(token_counts)/len(token_counts), 1),
            "zero_count": sum(1 for t in token_counts if t == 0),
        }

    # === 9. Text length distribution (text OR content field) ===
    text_lens = []
    empty_texts = 0
    text_key_used = Counter()
    for p in pts:
        pl = _payload(p)
        # content 또는 text 키 (WG간 차이 감안)
        actual = pl.get("text") or pl.get("content") or ""
        if pl.get("text"): text_key_used["text"] += 1
        elif pl.get("content"): text_key_used["content"] += 1
        else: text_key_used["NEITHER"] += 1
        if not actual:
            empty_texts += 1
        else:
            text_lens.append(len(actual))
    result["audit"]["text_key_used"] = dict(text_key_used)
    result["audit"]["text_len_stats"] = {
        "samples_with_text": len(text_lens),
        "samples_empty_text": empty_texts,
        "min_len": min(text_lens) if text_lens else 0,
        "max_len": max(text_lens) if text_lens else 0,
        "avg_len": round(sum(text_lens)/len(text_lens), 1) if text_lens else 0,
    }


def _audit_vectors(vec_pts: list, result: dict) -> None:
    vec_issues = {"null_vectors": 0, "nan_found": 0, "wrong_size": 0, "zero_norm": 0}
    # 차원은 컬렉션 설정에서 읽은 값과만 비교한다. 설정을 못 읽었으면 크기 검사를 하지 않는다.
    expected_size = result["audit"].get("vector_size")
    for p in vec_pts:
        v = p.get("vector")
        if v is None:
            vec_issues["null_vectors"] += 1
            continue
        if isinstance(v, dict):  # named vectors
            v = next(iter(v.values()), None)
        if v is None:
            vec_issues["null_vectors"] += 1
            continue
        if expected_size and len(v) != expected_size:
            vec_issues["wrong_size"] += 1
        if any(math.isnan(x) for x in v[:10] if isinstance(x, float)):
            vec_issues["nan_found"] += 1
        if sum(abs(x) for x in v[:50]) < 1e-6:
            vec_issues["zero_norm"] += 1
    result["audit"]["vector_integrity_sample10"] = vec_issues


def audit_collection(col: str) -> dict:
    """한 컬렉션의 응답 오류를 남기고 독립적인 조회는 계속한다."""
    result = {"collection": col, "audit": {}, "errors": []}

    # === 1. Point count ===
    result["audit"]["point_count"] = None
    r = qdrant_get(f"/collections/{col}/points/count", {"exact": True}, "POST")
    if _call_ok(result, "point_count", r):
        count = r["result"].get("count")
        if type(count) is not int or count < 0:
            _record_error(result, "point_count", "Qdrant count는 0 이상의 정수여야 합니다")
        else:
            result["audit"]["point_count"] = count

    # === 2. Collection info (vector size, etc) ===
    result["audit"].update(vector_size=None, distance=None,
                           segments_count=None, indexed_vectors_count=None)
    r = qdrant_get(f"/collections/{col}")
    if _call_ok(result, "collection_info", r):
        try:
            info = r["result"]
            config = info.get("config")
            if not isinstance(config, dict) or not isinstance(config.get("params"), dict):
                raise ValueError("Qdrant config.params 객체가 없거나 형식이 잘못됐습니다")
            vcfg = config["params"].get("vectors")
            if vcfg is None:
                vcfg = {}
            if not isinstance(vcfg, dict):
                raise ValueError("Qdrant vectors 설정은 객체 또는 null이어야 합니다")
            size = vcfg.get("size")
            distance = vcfg.get("distance")
            if size is not None and (type(size) is not int or size <= 0):
                raise ValueError("Qdrant vector size는 양의 정수여야 합니다")
            if distance is not None and not isinstance(distance, str):
                raise ValueError("Qdrant vector distance는 문자열이어야 합니다")
            result["audit"].update(vector_size=size, distance=distance,
                                   segments_count=info.get("segments_count"),
                                   indexed_vectors_count=info.get("indexed_vectors_count"))
        except (ValueError, TypeError, AttributeError) as exc:
            _record_error(result, "collection_info", exc)

    # === 3. Sample 500 points for payload audit ===
    r = qdrant_get(f"/collections/{col}/points/scroll",
                   {"limit": 500, "with_payload": True, "with_vector": False}, "POST")
    pts = _scroll_points(result, "payload_scroll", r, with_payload=True)
    if pts is not None:
        result["audit"]["sample_size"] = len(pts)
        if not pts:
            return result
        try:
            _audit_payload(pts, result)
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            _record_error(result, "payload_audit", exc)

    # === 10. Vector integrity (sample 10) ===
    r = qdrant_get(f"/collections/{col}/points/scroll",
                   {"limit": 10, "with_payload": False, "with_vector": True}, "POST")
    vec_pts = _scroll_points(result, "vector_scroll", r)
    if vec_pts is not None:
        try:
            _audit_vectors(vec_pts, result)
        except (ValueError, TypeError, AttributeError, OverflowError) as exc:
            _record_error(result, "vector_audit", exc)
    return result


def audit_wg(wg: str) -> dict:
    print(f"[{wg}] starting audit...", flush=True)
    result = {"wg": wg, "collections": {}}
    for suffix in COLLECTIONS:
        col = f"{wg}_{suffix}"
        t0 = time.time()
        result["collections"][col] = audit_collection(col)
        result["collections"][col]["elapsed"] = round(time.time()-t0, 2)
    print(f"[{wg}] done in {sum(c['elapsed'] for c in result['collections'].values()):.1f}s", flush=True)
    return result


def main():
    if "--all-vectors" in sys.argv:
        from vdb_vector_integrity import main as vector_main
        return vector_main([a for a in sys.argv[1:] if a != "--all-vectors"])
    if "--auxiliary-provenance" in sys.argv:
        from vdb_auxiliary_provenance import main as auxiliary_main
        return auxiliary_main([a for a in sys.argv[1:] if a != "--auxiliary-provenance"])
    results = {}
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(audit_wg, wg): wg for wg in WGS}
        for f in as_completed(futs):
            wg = futs[f]
            results[wg] = f.result()

    # 저장
    AUDIT_BASE.mkdir(parents=True, exist_ok=True)
    write_text_atomic(AUDIT_BASE / "vdb_audit_full.json", json.dumps(results, ensure_ascii=False, indent=2))

    # 요약 매트릭스 출력
    print("\n" + "=" * 100)
    print("VDB 감사 요약 매트릭스")
    print("=" * 100)
    print(f"{'WG':<6} {'Collection':<22} {'Points':>10} {'Vec Size':>9} {'Dup':>5} {'Empty Text':>11} {'Zero Tokens':>12}")
    print("-" * 100)
    for wg in WGS:
        for col in [f"{wg}_{s}" for s in COLLECTIONS]:
            a = results[wg]["collections"][col]["audit"]
            pc = a.get("point_count", "?")
            vs = a.get("vector_size") or "?"  # 설정 조회가 실패하면 키는 있고 값이 None 이다
            dup = a.get("duplicate_chunkIds_in_sample", {}).get("count", 0)
            etext = a.get("text_len_stats", {}).get("samples_empty_text", 0)
            ztok = a.get("token_stats", {}).get("zero_count", 0)
            if pc is None:
                pc = "ERROR"
            print(f"{wg:<6} {col:<22} {pc:>10} {vs:>9} {dup:>5} {etext:>11} {ztok:>12}")

    # 각 WG별 파일 저장
    for wg in WGS:
        wg_dir = AUDIT_BASE / wg
        wg_dir.mkdir(exist_ok=True)
        write_text_atomic(wg_dir / "audit.json", json.dumps(results[wg], ensure_ascii=False, indent=2))

    errors = [(col, e) for wg in WGS for col, c in results[wg]["collections"].items()
              for e in c.get("errors", [])]
    if errors:
        print(f"\n조회 실패 {len(errors)}건(해당 컬렉션의 값은 감사 결과가 아니다):")
        for col, e in errors:
            print(f"  {col} [{e['step']}] {e['error']}")
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
