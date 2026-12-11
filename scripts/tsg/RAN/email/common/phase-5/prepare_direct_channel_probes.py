#!/usr/bin/env python3
"""prepare_direct_channel_probes.py — E-5 질문의 원문에서 현재 정답 청크 신원을 해소한다.

Spec: RAN1 phase-5 direct_query_channel_spec §7·§9; e5_direct_channel_questions.json.
Ontology: EmailMessage 신원·본문 SHA 및 기존 CQ-5.8~5.12 계약.
Cycle: E-2 적재·E-5 inventory → 원문 probe 준비 → 기존 θ 도출·CQ.
배경: 과거 위치 기반 chunk ID 대신 독립 확인한 원문과 현행 E-2 청커를 사용한다.
사용: bootstrap --wg RAN1 --scope-file logs/common/bootstrap/scope.json.
LLM 호출: 없음. 로컬 토크나이저만 사용하며 Qdrant payload/config/count는 읽기 전용이다.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common/bootstrap"))
from bootstrap_runtime import Refused, bootstrap_lock, file_hash, relative_file  # noqa: E402

CONFIG = Path("ontology/config/tsg/RAN/email/common/e5_direct_channel_questions.json")
EXAMPLE_CONFIG = CONFIG.with_suffix(".example.json")
CORPUS = Path("data/corpus/tsg/RAN/email/RAN1/threads.jsonl")
OUTPUT = Path("logs/tsg/RAN/email/RAN1/phase-5/verification/direct_channel_probes.json")
STATE = Path("logs/common/bootstrap/state.json")
COLLECTION = "ran1_email_chunks"
QDRANT = "http://localhost:6333"


class ReviewPending(Refused):
    """자기 PC 원문에서 독립 작성·검토할 입력을 기다린다. CQ 통과와 구분한다."""


def review_pending() -> ReviewPending:
    return ReviewPending(
        "local_review_pending: E-5는 자기 PC 이메일에서 독립 작성·검토한 EX1/EX2 입력이 필요하다. "
        + EXAMPLE_CONFIG.as_posix() + "를 참고해 " + CONFIG.as_posix()
        + "를 준비하고 --question-digest 경로 및 --check-review로 확인한다. "
        "벡터 점수 확인 전 질문·근거를 고정하며 EX1 marginal/EX2 clean과 기존 CQ는 유지한다")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def read(root: Path, path: Path):
    relative_file(root, path)
    if any(p.is_symlink() for p in (path, *path.parents) if p != root.parent):
        raise Refused("E-5 입력·산출에 symlink를 사용할 수 없다")
    return json.loads(path.read_text(encoding="utf-8"))


def fold(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def question_digest(value: dict) -> str:
    if not isinstance(value, dict):
        raise Refused("E-5 authored 질문 스키마가 다르다")
    examples = value.get("examples", [])
    if (value.get("schema") != 1 or not isinstance(examples, list)
            or any(not isinstance(e, dict) for e in examples)
            or [e.get("name") for e in examples] != ["EX1", "EX2"]
            or any(not isinstance(e.get(k), str) or not e[k].strip()
                   for e in examples for k in ("question", "topic"))):
        raise Refused("E-5 authored 질문 스키마가 다르다")
    question_bytes = json.dumps([{k: e[k] for k in ("name", "question", "topic")}
                                 for e in examples], ensure_ascii=False, sort_keys=True,
                                separators=(",", ":")).encode()
    return sha(question_bytes)


def authored(root: Path, config_path: Path | None = None) -> dict:
    path = config_path or root / CONFIG
    relative_file(root, path)
    if not path.is_file():
        raise review_pending()
    value = read(root, path)
    if not isinstance(value, dict):
        raise Refused("E-5 authored 질문 스키마가 다르다")
    if value.get("examples") == []:
        raise review_pending()
    digest = question_digest(value)
    provenance = value.get("provenance", {})
    if not isinstance(provenance, dict) or digest != provenance.get("questions_sha256"):
        raise Refused("E-5 authored 질문 SHA가 다르다")
    if provenance.get("expected_labels") != {"EX1": "marginal", "EX2": "clean"}:
        raise Refused("E-5 EX1/EX2 원래 품질 계약이 다르다")
    if not isinstance(value.get("purpose"), str) or not value["purpose"].strip():
        raise Refused("E-5 authored 질문 목적이 없다")
    message_ids = set()
    for e in value["examples"]:
        ev = e.get("evidence", {})
        if (not isinstance(ev, dict)
                or not isinstance(ev.get("body_sha256"), str)
                or not re.fullmatch(r"[a-f0-9]{64}", ev["body_sha256"])
                or not isinstance(ev.get("required_quotes"), list) or not ev["required_quotes"]
                or any(not isinstance(q, str) or not fold(q) for q in ev["required_quotes"])):
            raise Refused("E-5 본문 SHA·축자 근거가 없다")
        if (not isinstance(ev.get("msg_id"), str)
                or not re.fullmatch(r"[a-f0-9]+\.[0-9]{4}[A-E](?:_[0-9]+)?", ev["msg_id"])):
            raise Refused("E-5 원문 메시지 ID 형식이 다르다")
        if (not isinstance(ev.get("archive_code"), str)
                or not re.fullmatch(r"[0-9]{4}[A-E](?:_[0-9]+)?", ev["archive_code"])
                or ev["msg_id"].split(".", 1)[1] != ev["archive_code"]):
            raise Refused("E-5 원문 archive 형식이 다르다")
        if any(not isinstance(ev.get(k), str) or not ev[k].strip() for k in ("thread_key", "url")):
            raise Refused("E-5 원문 thread·URL 신원이 없다")
        if ev["msg_id"] in message_ids:
            raise Refused("E-5 독립 근거 메시지 ID가 중복된다")
        message_ids.add(ev["msg_id"])
    return value


def normalize_raw(root: Path, raw_path: Path) -> str:
    """기존 E-0 변환을 별도 Python에서 그대로 실행해 common import 이름 충돌을 피한다."""
    path = root / "scripts/tsg/RAN/email/common/phase-0/06_strip_quotes.py"
    code = ("import importlib.util,json,sys;from pathlib import Path;"
            "sys.path.insert(0,str(Path(sys.argv[1]).parent));"
            "s=importlib.util.spec_from_file_location('e5_strip',sys.argv[1]);"
            "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
            "print(json.dumps(m.process_message(sys.argv[2]),ensure_ascii=False))")
    result = subprocess.run([sys.executable, "-c", code, str(path), str(raw_path)],
                            capture_output=True, text=True, timeout=120, check=True)
    value = json.loads(result.stdout)
    if "error" in value or not isinstance(value.get("body_original"), str):
        raise Refused("E-5 기존 E-0 원문 정제에 실패했다")
    return value["body_original"]


def source_messages(root: Path, config: dict, normalizer=None) -> dict:
    """정답·점수를 조회하기 전에 현재 정규 원문과 raw 원문을 독립 확인한다."""
    selected = {}
    by_id = {e["evidence"]["msg_id"]: e for e in config["examples"]}
    path = root / CORPUS
    relative_file(root, path)
    before = file_hash(path)
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            thread = json.loads(line)
            for message in thread.get("messages", []):
                ex = by_id.get(message.get("msg_id"))
                if ex is None:
                    continue
                name, ev = ex["name"], ex["evidence"]
                if name in selected:
                    raise Refused("E-5 근거 메시지가 정규 원문에 중복된다: " + name)
                body = message.get("body_original") or ""
                if (thread.get("thread_key") != ev["thread_key"]
                        or message.get("archive_code") != ev["archive_code"]
                        or sha(body.encode()) != ev["body_sha256"]
                        or not all(fold(q) in fold(body) for q in ev["required_quotes"])):
                    raise Refused("E-5 근거 메시지의 신원·본문 SHA·축자 근거가 다르다: " + name)
                raw_path = (root / CORPUS.parent / "source/messages" / ev["archive_code"]
                            / (ev["msg_id"] + ".json"))
                raw_sha = file_hash(raw_path)
                raw = read(root, raw_path)
                if (raw.get("msg_id") != ev["msg_id"] or raw.get("archive_code") != ev["archive_code"]
                        or raw.get("wg") != "RAN1" or raw.get("detail_url") != ev["url"]
                        or raw.get("fetch_status") != "ok"
                        or fold(body) not in fold(raw.get("body_plain") or "")):
                    raise Refused("E-5 정규 메시지가 현재 raw 원문과 연결되지 않는다: " + name)
                fresh_body = (normalizer or normalize_raw)(root, raw_path)
                if fresh_body != body or raw_sha != file_hash(raw_path):
                    raise Refused("E-5 실제 E-0 정제 결과·raw SHA가 정규 원문과 다르다: " + name)
                selected[name] = {"thread": thread, "message": message,
                                  "raw_path": relative_file(root, raw_path),
                                  "raw_sha256": raw_sha,
                                  "raw_body_plain_sha256": sha(raw["body_plain"].encode())}
    if before != file_hash(path):
        raise Refused("E-5 근거 검색 중 정규 원문이 바뀌었다")
    missing = sorted(set(e["name"] for e in config["examples"]) - set(selected))
    if missing:
        archives = sorted({e["evidence"]["archive_code"] for e in config["examples"]})
        raise Refused("E-5 독립 원문 근거 미발견: " + ",".join(missing)
                      + "; 검토 입력의 archive " + ",".join(archives)
                      + "를 포함한 E-0 수집·정규화를 먼저 완료한다")
    return selected


def check_review(root: Path, config_path: Path | None = None, *, normalizer=None) -> dict:
    """원문 검토만 수행한다. DB·임베딩·점수·정답 rank·CQ는 조회하지 않는다."""
    path = config_path or root / CONFIG
    config = authored(root, path)
    before = file_hash(path)
    selected = source_messages(root, config, normalizer)
    if before != file_hash(path):
        raise Refused("E-5 원문 검토 중 질문 설정이 바뀌었다")
    return {"status": "local_review_source_verified", "examples": len(selected),
            "config_path": relative_file(root, path), "config_sha256": before,
            "questions_sha256": config["provenance"]["questions_sha256"],
            "expected_labels": config["provenance"]["expected_labels"],
            "vector_measurement_performed": False, "cq_status": "not_run"}


def read_probes(root: Path) -> dict:
    """직접 도출·CQ도 로컬 검토 입력과 준비 산출의 동일 신원을 먼저 확인한다."""
    config = authored(root)
    if not (root / OUTPUT).is_file():
        raise ReviewPending("local_review_pending: E-5 원문 probe 준비가 필요하다. "
                            "검토한 실제 설정으로 bootstrap의 email.p5.prepare_probes를 먼저 완료한다")
    value = read(root, root / OUTPUT)
    contract = value.get("source_contract", {})
    examples = value.get("examples", [])
    if (contract.get("config_path") != CONFIG.as_posix()
            or contract.get("config_sha256") != file_hash(root / CONFIG)
            or contract.get("expected_labels") != config["provenance"]["expected_labels"]
            or not isinstance(examples, list) or len(examples) != len(config["examples"])):
        raise Refused("E-5 probe와 현재 로컬 검토 설정의 SHA·예시 계약이 다르다")
    for actual, expected in zip(examples, config["examples"]):
        if (not isinstance(actual, dict)
                or any(actual.get(k) != expected[k] for k in ("name", "topic", "question"))
                or any(actual.get("source_evidence", {}).get(k) != v
                       for k, v in expected["evidence"].items())
                or not actual.get("answer_chunkId")):
            raise Refused("E-5 probe의 질문·독립 원문 근거가 현재 로컬 검토 설정과 다르다")
    return value


def load_chunker(root: Path):
    path = root / "scripts/tsg/RAN/email/RAN1/phase-2/qdrant/01_load_email_chunks.py"
    spec = importlib.util.spec_from_file_location("e5_current_e2_loader", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def qrequest(path: str, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(QDRANT + path, data=data,
                                    headers={"Content-Type": "application/json"},
                                    method="GET" if body is None else "POST")
    with urllib.request.urlopen(request, timeout=120) as response:
        value = json.load(response)
    if value.get("status") != "ok":
        raise Refused("E-5 Qdrant 읽기가 성공하지 않았다")
    return value["result"]


def collection_identity():
    info = qrequest("/collections/" + COLLECTION)
    count = qrequest("/collections/" + COLLECTION + "/points/count", {"exact": True})
    return {"collection": COLLECTION, "config": info["config"], "points_count": count["count"]}


def fetch_payload(chunk_id: str):
    result = qrequest("/collections/" + COLLECTION + "/points/scroll", {
        "filter": {"must": [{"key": "chunkId", "match": {"value": chunk_id}}]},
        "limit": 2, "with_payload": True, "with_vector": False})
    return result["points"]


def resolve(root: Path, config: dict, selected: dict, chunker, fetch) -> list[dict]:
    result = []
    for ex in config["examples"]:
        name, ev = ex["name"], ex["evidence"]
        item = selected[name]
        thread, message = item["thread"], item["message"]
        chunks = chunker.message_chunks(ev["thread_key"], message, chunker.thread_anchor_fields(thread))
        candidates = [(cid, text, payload) for cid, text, payload in chunks
                      if all(fold(q) in fold(text) for q in ev["required_quotes"])]
        if len(candidates) != 1:
            raise Refused(f"E-5 축자 근거를 모두 담은 청크가 유일하지 않다: {name} count={len(candidates)}")
        cid, text, expected = candidates[0]
        points = fetch(cid)
        if len(points) != 1:
            raise Refused(f"E-5 현재 원문 청크의 Qdrant 포인트가 유일하지 않다: {name} count={len(points)}")
        point = points[0]
        payload = point.get("payload", {})
        keys = ("chunkId", "messageId", "threadKey", "archiveCode", "chunkIndex", "totalChunks")
        if (point.get("id") != chunker.generate_point_id(cid)
                or any(payload.get(k) != expected[k] for k in keys)
                or payload.get("text") != text or payload.get("textSha256") != sha(text.encode())):
            raise Refused("E-5 Qdrant 포인트 신원·본문·본문 SHA가 원문 청크와 다르다: " + name)
        result.append({"name": name, "topic": ex["topic"], "question": ex["question"],
                       "answer_chunkId": cid, "source_evidence": {
                           **ev, "raw_path": item["raw_path"], "raw_sha256": item["raw_sha256"],
                           "raw_body_plain_sha256": item["raw_body_plain_sha256"],
                           "point_id": point["id"], "text_sha256": sha(text.encode())}})
    return result


def immutable(root: Path, path: Path, value) -> None:
    relative_file(root, path)
    if path.exists():
        if read(root, path) != value:
            raise Refused("E-5 기존 probe의 원문·설정·범위·컬렉션 신원이 달라 재생성을 거절한다")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".e5-probes-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(canonical(value)); stream.flush(); os.fsync(stream.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            if read(root, path) != value:
                raise Refused("E-5 probe 동시 생성 값이 다르다")
    finally:
        os.unlink(tmp)


def installation_identity(root: Path, scope: dict, selected: dict) -> dict:
    state = read(root, root / STATE)
    context = state.get("context", {})
    if (state.get("schema") != 2 or not state.get("started") or context.get("scope") != scope
            or context.get("email_cq_config", {}).get(CONFIG.as_posix()) != file_hash(root / CONFIG)):
        raise Refused("E-5 실행 중 설치의 scope·build·질문 설정 신원을 확인하지 못했다")
    for key in ("email.p2.embed@RAN1", "email.p5.inventory@RAN1",
                "email.p5.injection@RAN1", "email.p5.cq@RAN1"):
        prior = state.get("steps", {}).get(key, {})
        if prior.get("status") != "done" or prior.get("exit") != 0:
            raise Refused("E-5 선행 적재·기존 CQ 완료 검증 기록이 없다: " + key)
    required = {CORPUS.as_posix(): file_hash(root / CORPUS)}
    required.update({item["raw_path"]: item["raw_sha256"] for item in selected.values()})
    if any(state.get("artifacts", {}).get(name) != digest for name, digest in required.items()):
        raise Refused("E-5 원문 SHA가 설치기의 선행 산출 검증 기록과 다르다")
    return {"build_started": state["started"], "context_sha256": sha(canonical(context))}


def prepare(root: Path, scope_file: Path, *, chunker=None, fetch=None, identity=None, normalizer=None,
            output: Path | None = None, require_state: bool = True) -> dict:
    config = authored(root)
    config_sha = file_hash(root / CONFIG)
    scope_sha = file_hash(scope_file)
    corpus_sha = file_hash(root / CORPUS)
    scope = read(root, scope_file)
    if "RAN1" not in scope.get("wgs", []):
        raise Refused("E-5 RAN1 probe는 선택 범위 밖이다")
    selected = source_messages(root, config, normalizer)
    state_sha = file_hash(root / STATE) if require_state else None
    build_identity = installation_identity(root, scope, selected) if require_state else None
    identity = identity or collection_identity
    chunker = chunker or load_chunker(root)
    fetch = fetch or fetch_payload
    before = identity()
    examples = resolve(root, config, selected, chunker, fetch)
    if (examples != resolve(root, config, selected, chunker, fetch)
            or before != identity() or config_sha != file_hash(root / CONFIG)
            or scope_sha != file_hash(scope_file) or corpus_sha != file_hash(root / CORPUS)
            or (require_state and state_sha != file_hash(root / STATE))
            or any(item["raw_sha256"] != file_hash(root / item["raw_path"])
                   for item in selected.values())):
        raise Refused("E-5 준비 중 컬렉션·대상 포인트·설정·범위·원문 신원이 바뀌었다")
    value = {"schema": 1, "purpose": config["purpose"], "examples": examples,
             "source_contract": {"config_path": CONFIG.as_posix(), "config_sha256": config_sha,
                                 "scope_sha256": scope_sha,
                                 "corpus_sha256": corpus_sha,
                                 "collection_identity": before,
                                 "installation_identity": build_identity,
                                 "source_fixed_before_vector_measurement": True,
                                 "expected_labels": config["provenance"]["expected_labels"]}}
    immutable(root, output or root / OUTPUT, value)
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wg", choices=["RAN1"])
    parser.add_argument("--scope-file", type=Path)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--question-digest", type=Path,
                        help="검토 JSON의 name/question/topic SHA만 계산한다(파일 변경·DB 접근 없음)")
    action.add_argument("--check-review", action="store_true",
                        help="로컬 검토 질문·본문 SHA·축자 근거·실제 E-0 정제를 검사한다(DB 접근 없음)")
    parser.add_argument("--review-file", type=Path,
                        help="--check-review에서만 사용할 저장소 내부 초안 경로(기본: 실제 설정 경로)")
    args = parser.parse_args()
    if args.review_file and not args.check_review:
        parser.error("--review-file은 --check-review에만 사용한다")
    if not (args.question_digest or args.check_review) and not (args.wg and args.scope_file):
        parser.error("probe 준비에는 --wg와 --scope-file이 필요하다")
    try:
        if args.question_digest:
            value = read(ROOT, ROOT / args.question_digest)
            print(json.dumps({"status": "question_digest_only", "questions_sha256": question_digest(value),
                              "source_review_performed": False, "cq_status": "not_run"}))
            return 0
        if args.check_review:
            result = check_review(ROOT, ROOT / args.review_file if args.review_file else None)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        with bootstrap_lock(ROOT):
            result = prepare(ROOT, args.scope_file)
        print(json.dumps({"status": "source_probes_ready", "examples": len(result["examples"]),
                          "config_sha256": result["source_contract"]["config_sha256"]}))
        return 0
    except ReviewPending as exc:
        print(json.dumps({"status": "local_review_pending", "detail": str(exc)}, ensure_ascii=False),
              file=sys.stderr)
        return 2
    except (Refused, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print("FAIL: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
