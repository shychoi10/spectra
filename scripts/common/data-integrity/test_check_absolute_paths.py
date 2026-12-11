#!/usr/bin/env python3
"""절대경로 게이트의 경로 역할별 판정을 합성 저장소로 검사한다.

같은 디렉터리 깊이에 게이트를 복사하고, NUL 구분 추적 파일 목록과 선택한
본문·메타데이터를 구성한다. 기록 원문·입력 경로·실행 기록 등 역할별 허용 조건과
거부 조건을 대조한다. staged에서 제거된 파일과 읽기 실패도 별도 사례로 검사한다.
이전 6/9 사례의 기록은 당시 시험 범위이며 현재 전체 사례 수를 뜻하지 않는다."""
from __future__ import annotations

import importlib.util
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
#: 환경변수로 검사할 게이트 경로를 지정할 수 있습니다.
#: `POPULATION_REVERTED_FAIL`은 되돌린 사본에서 확인했던 과거 실패 사례입니다.
GATE = Path(os.environ.get("SPECTRA_ABS_PATHS_GATE")
            or (HERE / "check_absolute_paths.py"))
#: 게이트가 `parents[3]`으로 루트를 찾도록 임시 사본도 같은 디렉터리 깊이에 둡니다.
GATE_SEAT = Path("scripts/common/data-integrity")

#: 집계 분류를 되돌린 사본에서 실패를 확인한 사례 번호입니다(과거 실측 기록).
POPULATION_REVERTED_FAIL = "③④⑧"


def _gate_module():
    """검사할 게이트를 로드해 실제 면제 표를 읽습니다."""
    spec = importlib.util.spec_from_file_location("_gate_under_test", GATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# Import registers this harness; main starts the gate loader and case fixtures.
_G = None
EXEMPT_PATH = EXEMPT_COUNT = None
CASES: list[tuple[str, dict, int, str]] = []


def _initialize():
    global _G, EXEMPT_PATH, EXEMPT_COUNT, CASES
    gate = _gate_module()
    # A counted exemption is a premise of cases ⑤⑥, not a silently skipped case.
    counted = next(((pat, n) for pat, _cls, n, _why in gate.EXEMPT
                    if n is not None and "*" not in pat), None)
    if counted is None:
        raise SystemExit("건수가 명시된 면제 항목이 없어 면제 건수 비교 사례를 구성할 수 없습니다.")
    _G = gate
    EXEMPT_PATH, EXEMPT_COUNT = counted
    CASES = _cases()

#: 게이트가 탐지해야 하는 합성 홈 절대경로입니다. 이 파일 자체가 검사 대상이 되지 않도록 문자열을 나눕니다.
HIT = "/" + "home" + "/nobody/workspace/ghost-repo/docs/x.md"
#: 탐지 대상에서 제외되는 표기인 `~` 접두와 평탄화 식별자입니다.
MISS_TILDE = "~" + HIT
MISS_FLAT = "-" + "home" + "-nobody-workspace-ghost-repo"
#: 실제 파일을 가리키지 않는 정규식 원문과 `/home/<user>/...` 형식의 예시입니다.
MISS_BARE = ("(?:/" + "home" + "/|/" + "root" + "/)\n"
             "`/" + "home" + "/` 등\n"
             "/" + "home" + "/<user>/workspace/<repo>/...\n")


def run_gate(root: Path, gate: Path = GATE) -> tuple[int, str]:
    r = subprocess.run([sys.executable, str(root / GATE_SEAT / gate.name)],
                       capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def bed(tmp: Path, *, tracked: dict[str, str] | None = None,
        binary: tuple[str, ...] = (), staged_gone: dict[str, str] | None = None,
        gate: Path = GATE) -> Path:
    """임시 저장소와 NUL 구분 추적 목록을 만들고 선택한 파일 본문으로 게이트를 실행한다.

    staged 목록에서 제거한 파일은 별도 인자로 지정한다. 실제 제품 저장소나 서비스는 사용하지 않는다."""
    subprocess.run(["git", "init", "-q", "."], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp, check=True)

    seat = tmp / GATE_SEAT
    seat.mkdir(parents=True, exist_ok=True)
    (seat / gate.name).write_bytes(gate.read_bytes())   # 추적하지 않는다 — 위 참조

    add: list[str] = []
    for rel, body in (tracked or {}).items():
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body, encoding="utf-8")
        add.append(rel)
    for rel in binary:
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"\0\0" + HIT.encode() + b"\0")
        add.append(rel)
    for rel, body in (staged_gone or {}).items():
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body, encoding="utf-8")
        add.append(rel)
    if add:
        subprocess.run(["git", "add", "--"] + add, cwd=tmp, check=True,
                       capture_output=True, text=True)
    for rel in (staged_gone or {}):
        (tmp / rel).unlink()
    return tmp


def _cases() -> list[tuple[str, dict, int, str]]:
    """Build the original cases after reading the selected gate's exemption table."""
    return [
        (
            "① 면제 목록에 없는 홈 절대경로는 위반입니다",
            dict(tracked={"docs/a.md": f"산출은 {HIT} 에 놓인다.\n"}),
            1, "docs/a.md:1",
        ),
        (
            # 탐지 대상에서 제외한다고 명시한 두 표기에도 오류를 반환하는 과도한 탐지 변경을 검사합니다.
            "② `~` 접두와 평탄화 식별자에는 오탐이 없다",
            dict(tracked={"docs/a.md": f"{MISS_TILDE}\n{MISS_FLAT}\n"}),
            0, "[PASS]",
        ),
        (
            # 접두만 있는 예시는 탐지 대상이 아닙니다. ①과 함께 실제 경로 누락과 예시 오탐을 구분합니다.
            "⑨ 접두만 홀로 선 자리(정규식 원문 · 설명용 틀)에는 오탐이 없다",
            dict(tracked={"docs/a.md": MISS_BARE}),
            0, "[PASS]",
        ),
        (
            # 바이너리 파일은 본문 검사에서 제외하고, 제외한 건수를 별도로 표시해야 합니다.
            "③ 바이너리는 본문 검사에서 빠지고 그 수가 인쇄된다",
            dict(tracked={"docs/a.md": "본문 없음\n"}, binary=("data/b.bin",)),
            0, "바이너리 제외 1건",
        ),
        (
            # `git ls-files`는 디스크에서 삭제된 추적 경로도 반환합니다.
            # 디스크 부재와 바이너리 제외를 각각 집계해 읽기 실패가 제외 건수에 포함되지 않는지 확인합니다.
            "④ 디스크 부재가 바이너리와 갈려 각각 인쇄된다",
            dict(tracked={"docs/a.md": "본문 없음\n"}, binary=("data/b.bin",),
                 staged_gone={"docs/gone.md": f"산출은 {HIT} 에 놓인다.\n"}),
            2, "바이너리 제외 1건 + 디스크 부재 1건",
        ),
        (
            # 면제 경로에서도 탐지 건수가 선언한 건수와 다르면 위반입니다.
            f"⑤ 면제 선언 건수를 넘기면 위반입니다 ({EXEMPT_PATH})",
            dict(tracked={EXEMPT_PATH: (f"{HIT}\n" * (EXEMPT_COUNT + 1))}),
            1, "면제 선언",
        ),
        (
            f"⑥ 면제 선언 건수와 맞으면 통과한다 ({EXEMPT_PATH})",
            dict(tracked={EXEMPT_PATH: (f"{HIT}\n" * EXEMPT_COUNT)}),
            0, "[PASS]",
        ),
        (
            # 추적 파일이 없으면 검사 미수행을 뜻하는 종료 코드 2를 반환해야 합니다.
            "⑦ 추적 파일 0건은 검사 미수행으로 exit 2를 반환합니다",
            dict(),
            2, "검사 대상이 없다",
        ),
        (
            # 본문 검사·바이너리 제외·디스크 부재 건수의 합이 전체 추적 파일 건수와 일치해야 합니다.
            "⑧ 전체 추적 건수와 분류별 건수 합이 일치합니다 (추적 = 본문 + 바이너리 + 부재)",
            dict(tracked={"docs/a.md": "본문 없음\n"}, binary=("data/b.bin",),
                 staged_gone={"docs/gone.md": "본문 없음\n"}),
            2, "추적 3건 = 본문 검사 1건",
        ),
        (
            "⑩ 바이너리만 있으면 본문 무판정을 표시한다",
            dict(binary=("data/b.bin",)),
            0, "[SKIP] 본문 검사 0건",
        ),
        (
            "⑪ 추적된 본문을 하나도 열지 못하면 판정을 거부한다",
            dict(staged_gone={"docs/gone.md": f"{HIT}\n"}),
            2, "[ERROR] 본문 검사 0건",
        ),
        (
            "⑫ 바이너리가 있어도 열지 못한 본문의 무판정은 오류다",
            dict(binary=("data/b.bin",),
                 staged_gone={"docs/gone.md": f"{HIT}\n"}),
            2, "[ERROR] 본문 검사 0건",
        ),
    ]



def actor_role_probes():
    """Exercise actor roles and exact canonical bindings without real-repo writes."""
    actor = "/" + "root" + "/source_worker/review_task"
    rel = "docs/capability/answer/cases/example/audit.md"
    ledger_rel = str(Path(rel).with_name("retrieval_log.json"))
    target = "logs/capability/answer/example/execution_receipts.json"
    response = "Actual independent review response."
    receipt = {"agent_identity": actor, "role": "native independent reviewer",
               "full_response": response, "full_response_sha256": hashlib.sha256(response.encode()).hexdigest(),
               "completed_at": "2026-01-01T00:00:00Z"}
    original_root = _G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _G.PROJECT_ROOT = root
        def check(name, path, text, expected):
            p = root / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
            hits = _G.scan(path)
            good = isinstance(hits, list) and len(hits) == expected
            return name, good, f"expected={expected}, actual={hits!r}"
        try:
            for indent in (None, 2):
                def js(v):
                    return json.dumps(v, ensure_ascii=False, indent=indent)
                tag = "compact" if indent is None else "pretty"
                for name, payload, expected in (
                    ("typed actor", receipt, 0),
                    ("unknown field", {"mystery": actor, "role": "native reviewer"}, 1),
                    ("untyped identity", {"agent_identity": actor}, 1),
                    ("role-only identity", {"agent_identity": actor, "role": "native reviewer"}, 1),
                    ("historical-only identity", {"agent_identity": actor, "historical": True}, 1),
                    ("unbound response", {**receipt, "full_response_sha256": "0"*64}, 1),
                    ("file in identity field", {**receipt, "agent_identity": HIT}, 1),
                    ("home file namespace", {**receipt, "agent_identity": actor + "/readme.md"}, 1),
                    ("same-string path sibling", {**receipt, "path": actor}, 1),
                    ("same-string prose sibling", {**receipt, "note": actor}, 1),
                    ("same-string command sibling", {**receipt, "command": [actor]}, 1),
                    ("body reader", {"reader": actor, "collection": "spec", "chunkId": "a", "body_sha256": "a"*64, "body_chars": 10}, 0),
                    ("whole-body reader field", {"full_body_reader": actor, "collection": "spec", "chunkId": "a", "body_sha256": "a"*64, "body_char_len": 10}, 0),
                    ("unbound whole-body reader field", {"full_body_reader": actor}, 1),
                    ("whole-body reader command ancestor", {"command": {"full_body_reader": actor, "chunkId": "a", "body_sha256": "a"*64, "body_char_len": 10}}, 1),
                    ("whole-body reader path sibling", {"full_body_reader": actor, "chunkId": "a", "body_sha256": "a"*64, "body_char_len": 10, "path": actor}, 1),
                    ("explicit native reader transport label", {"reader": "native-agent:" + actor, "chunkId": "a", "text_sha256": "a"*64, "chars_read": 10}, 0),
                    ("unbound native reader transport label", {"reader": "native-agent:" + actor}, 1),
                    ("unknown native reader transport label", {"reader": "unknown-agent:" + actor, "chunkId": "a", "text_sha256": "a"*64, "chars_read": 10}, 1),
                    ("native reader transport path sibling", {"reader": "native-agent:" + actor, "chunkId": "a", "text_sha256": "a"*64, "chars_read": 10, "path": actor}, 1),
                    ("native reader transport command ancestor", {"argv": {"reader": "native-agent:" + actor, "chunkId": "a", "text_sha256": "a"*64, "chars_read": 10}}, 1),
                    ("native reader boolean text count", {"reader": "native-agent:" + actor, "chunkId": "a", "text_sha256": "a"*64, "chars_read": True}, 1),
                    ("compact body reader", {"reader": actor, "chunkId": "a", "sha256": "a"*64, "read_chars": 10}, 0),
                    ("compact body reader invalid count", {"reader": actor, "chunkId": "a", "sha256": "a"*64, "read_chars": True}, 1),
                    ("CID-keyed body reader", {"chunks_body_hashes": {"38.214-5.2-001": {"actual_reader": actor, "whole_body_sha256": "a"*64, "read_chars": 10}}}, 0),
                    ("untyped keyed reader", {"mystery": {"38.214-5.2-001": {"actual_reader": actor, "whole_body_sha256": "a"*64, "read_chars": 10}}}, 1),
                    ("keyed reader unknown field", {"chunks_body_hashes": {"38.214-5.2-001": {"actual_reader": actor, "whole_body_sha256": "a"*64, "read_chars": 10, "unknown": True}}}, 1),
                    ("body agent identity", {"agent_id": actor, "chunkId": "a", "whole_body_sha256": "a"*64, "char_len": 10}, 0),
                    ("body consumer alias", {"consumed_by": actor, "chunk_id": "a", "body_sha256": "a"*64, "body_char_len": 10}, 0),
                    ("body reader UTF8 metadata", {"reader": actor, "chunkId": "a", "body_utf8_sha256": "a"*64, "body_characters": 10}, 0),
                    ("typed whole-body source consumption", {"schema": "native_source_consumption", "agent_identity": actor, "source_ledger": [{"chunkId": "a", "sha256": "a"*64, "characters": 10}]}, 0),
                    ("untyped body ledger summary", {"agent_identity": actor, "source_ledger": [{"chunkId": "a", "sha256": "a"*64, "characters": 10}]}, 1),
                    ("incomplete body ledger summary", {"schema": "native_source_consumption", "agent_identity": actor, "source_ledger": [{"chunkId": "a", "sha256": "a"*64, "characters": True}]}, 1),
                    ("mixed valid-invalid body ledger", {"schema": "native_source_consumption", "agent_identity": actor, "source_ledger": [{"chunkId": "a", "sha256": "a"*64, "characters": 10}, {"command": actor}]}, 2),
                    ("body count is not boolean", {"reader": actor, "chunkId": "a", "body_utf8_sha256": "a"*64, "body_characters": True}, 1),
                    ("reader without body", {"reader": actor, "role": "native reviewer"}, 1),
                    ("two-string injection", {**receipt, "agent_identity": actor + " " + HIT}, 2),
                    ("boolean time", {"agent_identity": actor, "completed_at": True}, 1),
                ):
                    yield check(tag + " " + name, ledger_rel, js(payload), expected)
                for field in ("agent", "task_path", "reader_path", "file_agent_identity", "actual_agent_identity", "parent_identity"):
                    yield check(tag + " arbitrary digest " + field, ledger_rel, js({field: actor, "arbitrary_sha256": "0"*64}), 1)
                for context in ("command", "argv", "cwd", "workdir", "workingdir", "work_directory", "working_directory", "workspace",
                                "input_path", "environment", "open", "Command", "ARGV", "CWD", "FILES", "WORKDIR", "WORKING_DIRECTORY"):
                    yield check(tag + " active " + context, ledger_rel, js({context: receipt}), 1)
            page_path = "logs/capability/answer/example/page.txt"
            page_file = root / page_path
            page_file.parent.mkdir(parents=True, exist_ok=True)
            page_text = "Selected page text 원문.\n"
            page_file.write_text(page_text, encoding="utf-8")
            page_receipt = {"reader": "native-agent:" + actor, "path": page_path,
                            "sha256": hashlib.sha256(page_text.encode()).hexdigest(),
                            "chars_read": len(page_text), "completed_utc": "2026-01-01T00:00:00Z",
                            "scope": "whole selected PDF page text", "disposition": "Selected original text."}
            yield check("exact selected-page reader attribution", ledger_rel, json.dumps(page_receipt), 0)
            second_page_receipt = {k:v for k,v in page_receipt.items() if k not in {"chars_read", "completed_utc"}}
            second_page_receipt.update(reader=actor, chars=len(page_text), read_chars=len(page_text),
                                       read_started_utc="2026-01-01T00:00:00Z",
                                       read_completed_utc="2026-01-01T00:00:01Z", pdf_page_one_based=1,
                                       scope="Complete extracted selected page text genuinely consumed.")
            yield check("exact dual-count selected-page reader", ledger_rel, json.dumps(second_page_receipt), 0)
            for field, bad in (("sha256", "0"*64), ("chars_read", True), ("chars_read", len(page_text.encode())),
                               ("completed_utc", True), ("completed_utc", "later"),
                               ("completed_utc", "2026-99-01T00:00:00Z"),
                               ("completed_utc", "2026-02-30T00:00:00Z"),
                               ("completed_utc", "2026-01-01T99:00:00Z"),
                               ("completed_utc", "2026-01-01T00:00:00+99:99"),
                               ("scope", "Read this page next."), ("path", "../page.txt"), ("extra", True)):
                yield check("invalid selected-page reader " + field, ledger_rel, json.dumps({**page_receipt, field:bad}), 1)
            for field, bad in (("chars", len(page_text)+1), ("pdf_page_one_based", True),
                               ("read_started_utc", True), ("read_completed_utc", "unknown")):
                yield check("invalid dual-count page reader " + field, ledger_rel, json.dumps({**second_page_receipt, field:bad}), 1)
            yield check("selected-page completion precedes start", ledger_rel, json.dumps({**second_page_receipt,
                        "read_started_utc":"2026-01-01T00:00:02Z"}), 1)
            for context in ("command", "argv", "cwd", "working_directory"):
                yield check("selected-page reader active " + context, ledger_rel, json.dumps({context:page_receipt}), 1)
            yield check("selected-page reader preserves path sibling", ledger_rel, json.dumps({"receipt":page_receipt,"path":actor}), 1)
            page_file.write_text(page_text + "changed", encoding="utf-8")
            yield check("selected-page original byte drift", ledger_rel, json.dumps(page_receipt), 1)
            page_file.unlink()
            yield check("selected-page original absent", ledger_rel, json.dumps(page_receipt), 1)
            actual_page = page_file.with_name("actual-page.txt")
            actual_page.write_text(page_text, encoding="utf-8")
            page_file.symlink_to(actual_page.name)
            yield check("selected-page source symlink", ledger_rel, json.dumps(page_receipt), 1)
            page_file.unlink()
            page_file.write_bytes(page_text.encode())
            payload = {"review": receipt}
            raw = json.dumps(payload, ensure_ascii=False).encode()
            p = root / target
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
            ref = {"path": target, "sha256": hashlib.sha256(raw).hexdigest(),
                   "json_pointer": "/review/agent_identity",
                   "utf8_sha256": hashlib.sha256(actor.encode()).hexdigest(),
                   "utf8_bytes": len(actor.encode())}
            response_ref = {"path": target, "sha256": hashlib.sha256(raw).hexdigest(), "json_pointer": "/review/full_response"}
            canonical_review = {"agent_identity": actor, "schema": "native-independent-blind-review", "full_response": response_ref}
            yield check("canonical full response actor", ledger_rel, json.dumps(canonical_review), 0)
            for key, bad in (("sha256", "0"*64), ("json_pointer", "/missing"), ("path", "../" + target)):
                yield check("canonical response invalid " + key, ledger_rel, json.dumps({**canonical_review, "full_response": {**response_ref, key: bad}}), 1)
            yield check("canonical response unknown actor field", ledger_rel, json.dumps({**canonical_review, "agent_identity": "none", "mystery": actor}), 1)
            yield check("canonical response active actor", ledger_rel, json.dumps({"CWD": canonical_review}), 1)
            yield check("canonical response unrelated reference", ledger_rel, json.dumps({"agent_identity": actor, "schema": "native-independent-blind-review", "input": response_ref}), 1)
            trail = "Actual native `" + actor + "` completed the independent review.\n"
            def bind(reference):
                q = root / ledger_rel
                q.parent.mkdir(parents=True, exist_ok=True)
                q.write_text(json.dumps({"review": reference}))
            bind(ref)
            yield check("canonical actor exact pointer", rel, trail, 0)
            q = root / ledger_rel
            q.write_text(json.dumps({**receipt, "agent_identity": ref}))
            yield check("canonical actor retains local receipt context", rel, trail, 0)
            q.write_text(json.dumps({"mystery": {**ref, "json_pointer": "/review/full_response", "utf8_sha256": hashlib.sha256(response.encode()).hexdigest(), "utf8_bytes": len(response.encode())}, "role": "native reviewer", "full_response": response, "full_response_sha256": receipt["full_response_sha256"]}))
            yield check("canonical unknown field cannot borrow actor", rel, trail, 1)
            q.write_text(json.dumps({"Command": {**receipt, "agent_identity": ref}}))
            yield check("canonical local context stays active", rel, trail, 1)
            bind(ref)
            for name, line in (
                ("same actor as file path", "path: " + actor),
                ("unknown prose", "stored: " + actor),
                ("active command", "command: reader " + actor),
                ("output file via reader", "Write output file to reader `" + actor + "`."),
                ("open file via native", "Open file at native `" + actor + "`."),
                ("save output via native", "Save output to native `" + actor + "`."),
                ("read input via native", "Read from native `" + actor + "`."),
                ("arbitrary native prefix", "Unknown prose mentions native `" + actor + "`."),
                ("native output-folder predicate", "Actual native " + actor + " is the output folder."),
                ("reader input-directory predicate", "Actual reader " + actor + " is the input directory."),
                ("native working-directory predicate", "Actual native " + actor + " serves as the working directory."),
                ("reviewer filesystem predicate", "Actual reviewer " + actor + " is a filesystem path."),
                ("reviewer open argument predicate", "Actual reviewer " + actor + " should be passed to open()."),
                ("native destination predicate", "Actual native " + actor + " is the destination for output."),
                ("native saved-files place predicate", "Actual native " + actor + " is where files are saved."),
                ("native used-as folder predicate", "Actual native " + actor + " used as the output folder."),
                ("native unknown location predicate", "Actual native " + actor + " is our input location."),
                ("author Korean directory predicate", "작성자: " + actor + " 디렉토리에 저장합니다."),
                ("blind Korean folder predicate", "독립 blind: " + actor + " 폴더를 읽습니다."),
                ("blind Korean input-path predicate", "독립 blind 실행: " + actor + "가 입력 경로이다."),
                ("quantified subject without read", "실제 " + actor + "은 최종05 전체의 output folder이다."),
                ("author Korean open argument", "작성자: " + actor + " 를 open()에 전달합니다."),
                ("fenced command", "```sh\nreader " + actor + "\n```"),
                ("indented command", "    reader " + actor),
                ("extended host path", "Actual native `" + actor + "/data.txt`"),
            ):
                yield check("Markdown " + name, rel, line, 1)
            yield check("bound body read attribution", rel, "full-body read 10/10 by " + actor + "; original receipt bound", 0)
            yield check("actual table body read attribution", rel, "| CID | actual full-body read 10/10 by " + actor + "; original receipt bound |", 0)
            body_row = "| spec / CID | " + "a"*64 + " / 10 chars | disposition; reader " + actor + "; current_native_full_body_read |"
            yield check("exact body table actor", rel, body_row, 0)
            yield check("body table actor missing body hash", rel, body_row.replace("a"*64, "bad"), 1)
            yield check("body table active command", rel, body_row.replace("disposition;", "command: open file;"), 1)
            yield check("body table unknown predicate", rel, body_row.replace("current_native_full_body_read", "output_folder"), 1)
            for status in ("current_child_native_full_body_read", "exact_body_hash_binding_to_completed_prior_native_full_read"):
                yield check("body table declared reading basis " + status, rel, body_row.replace("current_native_full_body_read", status), 0)
            for name,line in (("coordinated preprimary review", "The source ledger and the completed separate native blind derivation `" + actor + "` precede primary synthesis."),
                              ("quantified complete review", "실제 " + actor + "은 최종05 전체11,414자를 읽고 검토했다."),
                              ("review artifact ownership", "실제 별도 " + actor + "의 derivation.md·json 완료 후 primary synthesis를 시작했다."),
                              ("quantified catalog acquisition", "Catalog34개의 추가 본문은 " + actor + "가 actual fetch34/34 후44,800chars 전부 읽었다.")):
                yield check(name, rel, line, 0)
            header = "| chunkId | reader | exact body SHA256 |\n|---|---|---|\n"
            row = "| a | " + actor + " | " + "a"*64 + " |\n"
            yield check("official receipt acquisition actor column", rel, header.replace("reader", "Actual read/acquisition basis") + row, 0)
            for name,line in (("Korean native review numeric suffix", "실제 " + actor + "이06 전체와 공식8.1 전체18,918자를 다시 열었다."),
                              ("source-bound reviewer role declaration", "독립 blind 실행: " + actor + ", full response와 exact SHA는 원장에 있다."),
                              ("Korean declared blind role", "이 단계 clean blind는 " + actor + "이며 별도 도출이다."),
                              ("bold clean derivation identity", "Required clean derivation identity is **`" + actor + "`**, supported by the native execution record."),
                              ("source checker identity", "Source checker identity `" + actor + "` and this trail author are separate roles."),
                              ("exposed source collaborator identity", "The separate **`" + actor + "`** artifact is an exposed source-based collaborator: its scope is retained."),
                              ("whole-body bullet reader", "- specs/CID: SHA256 " + "a"*64 + ", 10chars; actualreader " + actor + "; Complete body read.")):
                yield check(name, rel, line, 0)
            for name,line in (("numeric suffix file predicate", "Actual native " + actor + "이06 is the input folder."),
                              ("declared review used as filesystem", "독립 blind 실행: " + actor + "가 출력 경로이다."),
                              ("bold source checker used as file", "Source checker identity `" + actor + "` is where files are saved."),
                              ("body bullet lacking digest", "- specs/CID: SHA256 bad, 10chars; actualreader " + actor + "; Complete body read.")):
                yield check(name, rel, line, 1)
            yield check("bound actor table column", rel, header + row, 0)
            yield check("last actor table row before blank", rel, header + row + "\nparagraph\n", 0)
            yield check("last actor table row before rule", rel, header + row + "---\n", 0)
            yield check("reviewer negative verdict attribution", rel, "Actual reviewer " + actor + " rejected the first draft.", 0)
            yield check("reviewer returned verdict attribution", rel, "Actual separate reviewer " + actor + " returned PASS after rechecking.", 0)
            for label, suffix in (("Blind derivation", ", question/source-only, completed before primary synthesis."),
                                  ("Source cross-check", ", independently read the source body.")):
                yield check("closed " + label + " attribution", rel, label + ": actual native " + actor + suffix, 0)
                yield check("closed " + label + " filesystem predicate", rel, label + ": actual native " + actor + " is the output folder.", 1)
            for prefix, suffix in (("Clean blind는 실제 native ", "의 새 fork_none 세션이며 원문을 읽었다."),
                                   ("별도 실제 native ", "은 질문과 원문만 받고 반박했다."),
                                   ("전문 소비 뒤, 실제 새 fork_none ", "이 동일 후보를 검토했다.")):
                yield check("closed native receipt subject " + prefix, rel, prefix + "`" + actor + "`" + suffix, 0)
                yield check("closed native receipt filesystem predicate " + prefix, rel, prefix + actor + " is where files are saved.", 1)
            yield check("unknown table column", rel, header.replace("reader", "path") + row, 1)
            yield check("adjacent unrelated table", rel, header + row + header.replace("reader", "path").replace("exact body SHA256", "note") + row, 1)
            yield check("table role ends at prose", rel, header + row + "paragraph\n| a | " + actor + " | note |", 1)
            for key, value in (
                ("sha256", "b"*64), ("json_pointer", "/missing"),
                ("json_pointer", "/review/~2bad"), ("utf8_sha256", "b"*64),
                ("utf8_bytes", True), ("utf8_bytes", -1),
                ("path", "../" + target), ("path", "/" + target),
                ("path", target.replace("/example/", "//example/")),
                ("path", target.replace("/answer/", "/other/")),
            ):
                bad = {**ref, key: value}
                bind(bad)
                yield check("bad canonical " + key + "=" + str(value), rel, trail, 1)
            bind({**ref, "extra": "unrecognized"})
            yield check("unknown canonical shape", rel, trail, 1)
            bind(ref)
            q = root / ledger_rel
            q.write_text(json.dumps({"command": ref}))
            yield check("canonical ref under active command", rel, trail, 1)
            bind(ref)
            destination = p.with_name("original.json")
            p.rename(destination)
            p.symlink_to(destination.name)
            yield check("canonical symlink leaf", rel, trail, 1)
            p.unlink()
            p.write_bytes(raw)
            parent = p.parent
            moved_parent = parent.with_name("original-parent")
            parent.rename(moved_parent)
            parent.symlink_to(moved_parent.name, target_is_directory=True)
            yield check("canonical symlink parent", rel, trail, 1)
            parent.unlink()
            moved_parent.rename(parent)
            q = root / ledger_rel
            saved_ledger = q.with_name("original-ledger.json")
            q.rename(saved_ledger)
            q.symlink_to(saved_ledger.name)
            yield check("paired ledger symlink", rel, trail, 1)
            q.unlink()
            saved_ledger.rename(q)
            summary = {"reviewer": actor, "mode": "separate blind read-only task",
                       "outcome": "independent derivation complete", "sources": ["source"]}
            original = json.dumps(summary, ensure_ascii=False).encode()
            p.write_bytes(original)
            historical_ref = {"path": target, "sha256": hashlib.sha256(original).hexdigest(), "json_pointer": ""}
            bind(historical_ref)
            yield check("unbound local historical claim", ledger_rel, json.dumps(summary), 1)
            bind(historical_ref)
            quote = "- execution_receipts.json: " + json.dumps(summary) + "\n"
            yield check("bound historical exact object quote", rel, quote, 0)
            yield check("historical declared name announcement", rel, "Actual reviewer `" + actor + "` completed.", 0)
            for suffix in ("가", "의", "도.", "."):
                yield check("bound identifier grammar suffix " + suffix, rel, "Actual reviewer " + actor + suffix + " completed.", 0)
            for suffix in (".json", "/file", "_other", "으로명명한파일"):
                yield check("identifier cannot borrow file suffix " + suffix, rel, "Actual reviewer " + actor + suffix, 1)
            altered = {**summary, "outcome": "changed"}
            yield check("changed historical quote", rel, "- execution_receipts.json: " + json.dumps(altered), 1)
            with_path = {**summary, "unknown": HIT}
            p.write_text(json.dumps(with_path))
            bind({**historical_ref, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
            yield check("historical quote preserves other home path", rel, "- execution_receipts.json: " + json.dumps(with_path), 1)
            p.write_bytes(original)
            raw_ref = {**historical_ref, "value_encoding": "raw_utf8", "utf8_sha256": hashlib.sha256(original).hexdigest(), "utf8_bytes": len(original)}
            bind(raw_ref)
            yield check("raw UTF8 wholefile reference", rel, quote, 0)
            for key, bad in (("utf8_sha256", "0"*64), ("utf8_bytes", True), ("json_pointer", "/reviewer"), ("value_encoding", "unknown")):
                bind({**raw_ref, key: bad})
                yield check("invalid raw UTF8 " + key, rel, quote, 1)
            native_summary = {"identity": "native collaboration " + actor, "completed": False, "read_only": True, "result": "Preserved initial observation."}
            content = json.dumps(native_summary)
            wrapper = {"recorded_path": "native-review.json", "sha256": hashlib.sha256(content.encode()).hexdigest(),
                       "byte_len": len(content.encode()), "content_utf8": content, "format": "original JSON UTF-8"}
            p.write_text(json.dumps(wrapper));bound_wrapper = {"path": target, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "json_pointer": ""}
            bind(bound_wrapper)
            yield check("bound original native JSON wrapper", rel, trail, 0)
            inner_metadata = {**bound_wrapper, "original_utf8_sha256": wrapper["sha256"], "original_utf8_bytes": wrapper["byte_len"]}
            bind(inner_metadata)
            yield check("original wrapper reference byte metadata", rel, trail, 0)
            for key, bad in (("original_utf8_sha256", "0"*64), ("original_utf8_bytes", True), ("before_synthesis", "yes")):
                bind({**inner_metadata, key: bad})
                yield check("invalid original wrapper reference " + key, rel, trail, 1)
            bind(inner_metadata)
            for name, text, count in (
                ("review subject attribution", "1. " + actor + "의 실제 blind 도출은 원문에서 완료됐다.", 0),
                ("artifact review attribution", "3. " + actor + "의 독립 read-only artifact 검토 결과는 보존됐다.", 0),
                ("read-count subject attribution", "앞선 영수증, " + actor + "가 12 unique chunks를 확인했다.", 0),
                ("independent count attribution", "`" + actor + "`도 독립적으로24/24 일치를 확인했다.", 0),
                ("typed identity list", "native 식별자는 `" + actor + "`이며 역할은 분리한다.", 0),
                ("typed identity list with unknown", "native 식별자는 `" + actor + "`, `/" + "root/unknown`이며 보존한다.", 2),
                ("identity list used as file", "Open file native 식별자는 `" + actor + "`이며 보존한다.", 1),
                ("subject used as file", "Read from " + actor + "의 실제 blind 도출은 원문에서 완료됐다.", 1),
                ("unknown subject context", actor + "의 파일을 열었다.", 1),
            ):
                yield check(name, rel, text, count)
            for field, bad in (("sha256", "0"*64), ("byte_len", True), ("content_utf8", content + " ")):
                p.write_text(json.dumps({**wrapper, field: bad}))
                bind({**bound_wrapper, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
                yield check("wrapper inner binding " + field, rel, trail, 1)
            role_map = {"writer": actor, "official_retrieval_helper": "/" + "root", "blind": actor, "adversarial": actor}
            p.write_text(json.dumps({"agent_roles": role_map}))
            role_ref = {"path": target, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "json_pointer": "/agent_roles"}
            bind(role_ref)
            yield check("canonical declared writer role", rel, "> 작성자: " + actor + ". 독립 blind: " + actor + ".", 0)
            yield check("role name in unrelated prose", rel, "Unknown writer data " + actor, 1)
            for key, bad in (("writer", HIT), ("extra", actor)):
                p.write_text(json.dumps({"agent_roles": {**role_map, key: bad}}))
                bind({**role_ref, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
                yield check("invalid declared role map " + key, rel, "> 작성자: " + actor + ".", 1)
            # One root binding can supply many compact RFC 6901 references. Its
            # prose declaration alone never authenticates selected content.
            original_context = {"values": {"agent": actor, "text": response}}
            p.write_text(json.dumps(original_context))
            anchor = {"path": target, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "json_pointer": "",
                      "reference_resolution": "RFC 6901 selections in this canonical record"}
            compact_review = {"schema": "native-independent-review", "agent_identity": {"execution_receipt_pointer": "/values/agent"},
                              "full_response": {"execution_receipt_pointer": "/values/text", "char_len": len(response),
                                                "utf8_sha256": hashlib.sha256(response.encode()).hexdigest()}}
            def compact_bind(review=compact_review, artifact=anchor):
                (root / ledger_rel).write_text(json.dumps({"review": review, "execution_receipts_artifact": artifact}))
            compact_bind()
            yield check("compact canonical review context", rel, trail, 0)
            for field, bad in (("sha256", "0"*64), ("json_pointer", "/agent_identity"), ("extra", True)):
                compact_bind(artifact={**anchor, field: bad})
                yield check("invalid compact root " + field, rel, trail, 1)
            for field, bad in (("execution_receipt_pointer", "/missing"), ("char_len", True), ("utf8_sha256", "0"*64), ("extra", "unknown")):
                compact_bind(review={**compact_review, "full_response": {**compact_review["full_response"], field: bad}})
                yield check("invalid compact response " + field, rel, trail, 1)
            compact_bind(review={"Command": compact_review})
            yield check("compact canonical active ancestry", rel, trail, 1)
            # A closed nested native identity is a name attribution only when
            # selected together with its actual source-bound review response.
            descriptor = {"native_agent_name": actor, "role": "native independent refutation reviewer",
                          "identity_source": "native collaboration", "exact_backend_model_id": None,
                          "parent_agent_name": "/" + "root", "native_uuid": None}
            source_review = {"receipt_kind": "native-independent-refutation-review", "reviewer_identity": descriptor, "full_response": response}
            p.write_text(json.dumps(source_review));descriptor_ref = {"path": target, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "json_pointer": ""}
            bind(descriptor_ref)
            yield check("bound closed nested native descriptor", rel, trail, 0)
            for field, bad in (("extra", "unknown"), ("role", ""), ("native_agent_name", HIT), ("identity_source", [])):
                p.write_text(json.dumps({**source_review, "reviewer_identity": {**descriptor, field: bad}}))
                bind({**descriptor_ref, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
                yield check("invalid nested native descriptor " + field, rel, trail, 1)
            p.write_text(json.dumps({"Command": source_review}));bind({**descriptor_ref, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
            yield check("nested descriptor active source ancestor", rel, trail, 1)
            # Whole-JSON output receipts declare roles in their preserved source,
            # without asserting that the declared review actually executed.
            whole_review = {"schema": "independent-exact-current-refutation-receipt", "actual_reviewer_identity": actor,
                            "response": {"path": "review.md", "sha256": "a"*64, "bytes": 10}}
            p.write_text(json.dumps(whole_review))
            whole_ref = {"path": target, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": len(p.read_bytes())}
            bind(whole_ref)
            yield check("whole JSON review declaration", rel, trail, 0)
            for key, bad in (("bytes", True), ("bytes", 0), ("sha256", "0"*64), ("extra", True)):
                bind({**whole_ref, key: bad})
                yield check("invalid whole JSON receipt " + key + str(bad), rel, trail, 1)
            for field, bad in (("schema", "untyped observation"), ("response", {"path": "review.md", "sha256": "a"*64, "bytes": True})):
                p.write_text(json.dumps({**whole_review, field: bad}))
                bind({**whole_ref, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": len(p.read_bytes())})
                yield check("invalid whole review descriptor " + field, rel, trail, 1)
            p.write_text(json.dumps({"Command": whole_review}))
            bind({**whole_ref, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": len(p.read_bytes())})
            yield check("whole review active source ancestor", rel, trail, 1)
            nested_actor = {"canonical_task_path": {"path": target, "sha256": "pending", "json_pointer": "/values/actor"},
                            "role": "independent native derivation", "runtime_model": None}
            p.write_text(json.dumps({"values": {"actor": actor, "response": response}}))
            source_digest = hashlib.sha256(p.read_bytes()).hexdigest()
            nested_actor["canonical_task_path"]["sha256"] = source_digest
            nested_review = {"schema": "native-independent-review", "actual_agent_identity": nested_actor,
                             "full_independent_response_ko": {"path": target, "sha256": source_digest, "json_pointer": "/values/response"}}
            q.write_text(json.dumps({"review": nested_review}))
            yield check("nested canonical identity keeps review context", rel, trail, 0)
            for field, bad in (("unknown", True), ("runtime_model", [])):
                q.write_text(json.dumps({"review": {**nested_review, "actual_agent_identity": {**nested_actor, field: bad}}}))
                yield check("invalid canonical identity descriptor " + field, rel, trail, 1)
            q.write_text(json.dumps({"ARGV": nested_review}))
            yield check("canonical identity active ancestor", rel, trail, 1)
            native_execution = {"review_kind": "independent exact refutation review", "full_response": response,
                                "review_report_sha256": hashlib.sha256(response.encode()).hexdigest(),
                                "native_execution_identity": {"canonical_agent_name": actor, "identity_source": "native collaboration task address", "provider_run_id": None, "provider_model_id": None, "unavailable_fields_reason": "not exposed"}}
            q.write_text(json.dumps(native_execution))
            yield check("digest-bound native execution descriptor", rel, trail, 0)
            for key,bad in (("review_report_sha256", "0"*64), ("native_execution_identity", {**native_execution["native_execution_identity"], "unknown": True})):
                q.write_text(json.dumps({**native_execution,key:bad}))
                yield check("invalid native execution descriptor " + key, rel, trail, 1)
            q.write_text(json.dumps({"cwd": native_execution}))
            yield check("native execution descriptor active ancestry", rel, trail, 1)
            delivery = {"canonical_agent_id": actor, "initial_prompt": "Read the source and derive independently.",
                        "followup_messages": ["Return the complete response."], "full_response": response,
                        "transport_receipt": {"transport": "loopback HTTP result delivery to recorder", "received_at": "2026-01-01T00:00:00Z", "raw_request_utf8_sha256": "a"*64}}
            def bind_delivery(value):
                p.write_text(json.dumps(value));bind({"path": target, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "json_pointer": ""})
            bind_delivery(delivery)
            yield check("canonical transport sender declaration", rel, trail, 0)
            for field, bad in (("full_response", ""), ("followup_messages", [True]), ("extra", True), ("canonical_agent_id", HIT)):
                bind_delivery({**delivery, field: bad})
                yield check("invalid transport sender " + field, rel, trail, 1)
            for field, bad in (("transport", "unknown"), ("received_at", True), ("raw_request_utf8_sha256", "bad"), ("extra", True)):
                bind_delivery({**delivery, "transport_receipt": {**delivery["transport_receipt"], field: bad}})
                yield check("invalid transport receipt " + field, rel, trail, 1)
            bind_delivery({"ARGV": delivery})
            yield check("transport declaration active source ancestor", rel, trail, 1)
            bound_body = {"CID": "a", "whole_body_sha256": "a"*64, "unicode_character_length": 10,
                          "consumption": {"complete_full_retrieved_body_read": True, "read_by": actor, "method": "full body read"}}
            bind_delivery({"source_records": [bound_body]})
            yield check("bound nested body consumption role", rel, trail, 0)
            for key, bad in (("whole_body_sha256", "bad"), ("unicode_character_length", True)):
                bind_delivery({"source_records": [{**bound_body, key: bad}]})
                yield check("invalid bound body " + key, rel, trail, 1)
            bind_delivery({"source_records": [{**bound_body, "consumption": {**bound_body["consumption"], "extra": True}}]})
            yield check("unknown body consumption descriptor", rel, trail, 1)
            bind_delivery({"Command": [bound_body]})
            yield check("nested body consumption active ancestor", rel, trail, 1)
            bound_nested = {"artifact_kind": "native blind independent derivation", "full_response": response,
                            "execution_identity": {"canonical_task_name": actor, "parent_task_name": "/" + "root",
                                                   "runtime": "native collaboration", "reviewer_identity": "native reviewer",
                                                   "execution_dates_utc": ["2026-01-01"]}}
            bind_delivery({"records": [{"json": bound_nested}]})
            yield check("bound descendant review retains source status", rel, trail, 0)
            bind_delivery({"records": [{"Command": bound_nested}]})
            yield check("bound descendant review active context", rel, trail, 1)
            bind_delivery({"records": [{"json": {**bound_nested, "execution_identity": {**bound_nested["execution_identity"], "unknown": True}}}]})
            yield check("bound descendant review unknown descriptor", rel, trail, 1)
            response_object = {"agent_task_identity": actor, "role_for_this_task": "native independent blind derivation", "answer": "Source-derived response."}
            structured = {"role": "native independent blind derivation", "full_response": response_object,
                          "response_sha256": hashlib.sha256((json.dumps(response_object, ensure_ascii=False, indent=2)+"\n").encode()).hexdigest()}
            q.write_text(json.dumps(structured))
            yield check("structured JSON response actor declaration", ledger_rel, json.dumps(structured), 0)
            q.write_text(json.dumps(structured))
            yield check("structured JSON response Markdown attribution", rel, trail, 0)
            for field, bad in (("response_sha256", "0"*64), ("full_response", {**response_object, "answer": "changed"})):
                q.write_text(json.dumps({**structured, field: bad}))
                yield check("invalid structured response " + field, rel, trail, 1)
            yield check("structured response active ancestor", ledger_rel, json.dumps({"ARGV": structured}), 1)
            yield check("structured response same actor path sibling", ledger_rel, json.dumps({**structured, "path": actor}), 1)
            untyped_response = {"mystery": actor, "answer": "Source-derived response."}
            untyped = {"role": "native review", "full_response": untyped_response,
                       "response_sha256": hashlib.sha256((json.dumps(untyped_response, indent=2)+"\n").encode()).hexdigest()}
            yield check("unknown field in bound structured response", ledger_rel, json.dumps(untyped), 1)
            # The canonical digest below binds the retained parsed review. Its
            # unavailable original serialization is deliberately not certified.
            question = root / Path(rel).with_name("00_question_only.md")
            question.write_text("Independent source question.\n")
            prompt = question.with_name("00_prompt_for_new_session.md")
            prompt.write_text("Read the question and actual sources.\n")
            source_meta = {"path": "logs/capability/answer/example/source.txt", "sha256": "a"*64, "read_scope": "whole"}
            parsed_payload = {
                "agent": actor, "role": "blind_derivation", "status": "A retained parsed response.",
                "question_sha256": hashlib.sha256(question.read_bytes()).hexdigest(),
                "independence": {"initial_inputs": [question.name, prompt.name], "writes_performed": False},
                "source_root": "logs/capability/answer/example/", "source_files": [source_meta],
                "instruction_files": [source_meta], "archetype": [], "own_conclusion": "Source-derived conclusion.",
                "claims": [], "case_matrix": [], "potential_missing_evidence": [], "uncertainties": [],
                "failures_and_limits": ["Original raw serialization is unavailable."],
                "delivery_guidance_from_derivation": "Retain the original hash separately."}
            def parsed_record(payload):
                return {"role": "blind_derivation", "executor": actor, "response_sha256": "0"*64,
                        "full_response": payload, "retained_response_canonical_sha256": hashlib.sha256(
                            json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()}
            parsed_review = parsed_record(parsed_payload)
            yield check("parsed canonical response names actor without raw auth", ledger_rel, json.dumps(parsed_review), 0)
            q.write_text(json.dumps(parsed_review))
            yield check("parsed canonical response Markdown actor", rel, trail, 0)
            yield check("parsed actor question-source derivation subject", rel,
                        "새 GPU 의미검색과 전체 원문 회수 후 `" + actor + "`가 질문과 새 원문으로 별도 유도를 마쳤고, 실제 응답을 받았습니다.", 0)
            yield check("parsed canonical actor arbitrary metadata", ledger_rel, json.dumps({
                "agent": actor, "retained_response_canonical_sha256": parsed_review["retained_response_canonical_sha256"],
                "question_sha256": parsed_payload["question_sha256"]}), 1)
            for label, invalid in (
                ("canonical digest", {**parsed_review, "retained_response_canonical_sha256": "f"*64}),
                ("missing historical digest", {k: v for k, v in parsed_review.items() if k != "response_sha256"}),
                ("agent disagreement", parsed_record({**parsed_payload, "agent": actor + "/different"})),
                ("role disagreement", parsed_record({**parsed_payload, "role": "independent_refutation"})),
                ("question digest", parsed_record({**parsed_payload, "question_sha256": "f"*64})),
                ("question input escape", parsed_record({**parsed_payload, "independence": {"initial_inputs": ["../00_question_only.md"]}})),
                ("question input object", parsed_record({**parsed_payload, "independence": {"initial_inputs": [{}]}})),
                ("duplicate input", parsed_record({**parsed_payload, "independence": {"initial_inputs": [question.name, question.name]}})),
                ("wrong source metadata", parsed_record({**parsed_payload, "source_files": [{**source_meta, "sha256": True}]})),
                ("unknown frame", {**parsed_review, "extra": True}),
                ("unknown parsed field", parsed_record({**parsed_payload, "extra": True})),
                ("untyped role", {**parsed_record({**parsed_payload, "role": "output_directory"}), "role": "output_directory"}),
            ):
                q.write_text(json.dumps(invalid))
                yield check("invalid parsed review " + label, rel, trail, 1)
            q.write_text(json.dumps(parsed_review))
            for context in ("command", "ARGV", "cwd", "WORKDIR", "working_directory", "FILES"):
                yield check("parsed actor active ancestor " + context, ledger_rel, json.dumps({context: parsed_review}), 2)
            for field in ("mystery", "path", "command", "cwd"):
                yield check("parsed actor leaves sibling live " + field, ledger_rel,
                            json.dumps({"review": parsed_review, field: actor}), 1)
            prose_payload = {**parsed_payload, "claims": [{"command": actor}]}
            yield check("parsed response body command remains live", ledger_rel, json.dumps(parsed_record(prose_payload)), 1)
            q.write_text(json.dumps(parsed_review))
            for sentence in ("Open file at native `" + actor + "`.", "Actual native `" + actor + "` is the output folder.",
                             "새 GPU 의미검색과 전체 원문 회수 후 `" + actor + "`가 출력 폴더입니다.",
                             "Open file at 새 GPU 의미검색과 전체 원문 회수 후 `" + actor + "`가 질문과 새 원문으로 별도 유도를 마쳤고, 응답을 받았습니다."):
                yield check("parsed actor Markdown filesystem use", rel, sentence, 1)
            question_bytes = question.read_bytes()
            question.write_text("Changed current question.\n")
            yield check("parsed actor current question byte drift", rel, trail, 1)
            question.write_bytes(question_bytes)
            question.unlink()
            question.symlink_to(prompt)
            yield check("parsed actor symlink input", rel, trail, 1)
            question.unlink()
            question.write_bytes(question_bytes)
            yield check("body-bound compound reader role", ledger_rel, json.dumps({
                "reader_agent": actor, "chunkId": "a", "body_sha256": "a"*64, "char_len": 10}), 0)
            yield check("unbound compound reader role", ledger_rel, json.dumps({"reader_agent": actor}), 1)
            response_path = "logs/capability/answer/example/full_response.md"
            response_file = root / response_path
            response_file.parent.mkdir(parents=True, exist_ok=True)
            response_file.write_text(response)
            artifact = {"path": response_path, "bytes": len(response.encode()),
                        "sha256": hashlib.sha256(response.encode()).hexdigest()}
            bundle_receipt = {"agent": actor, "role": "independent_blind_derivation", "own_artifacts": [artifact]}
            bundle = {"receipts": [bundle_receipt], "responses": [{**artifact, "full_response": response}]}
            yield check("bound review response bundle JSON", ledger_rel, json.dumps(bundle), 0)
            q.write_text(json.dumps(bundle))
            for name, sentence in (
                ("blind bundle announcement", "독립 blind는 실제 native `" + actor + "`, 완료 2026-01-01T00:00:00Z이며 source-only 입력으로 수행했습니다."),
                ("refutation bundle announcement", "독립 exact-primary refutation은 실제 별도 `" + actor + "`가 수행했습니다."),
                ("clean native derivation", "A first derivation is retained; clean native " + actor + " subsequently derived from question/raw sources only before this primary."),
                ("reader receipt label", "Source-only fullbody consumption, completed 2026-01-01T00:00:00Z. Reader: `" + actor + "`."),
            ):
                yield check(name, rel, sentence, 0)
            for sentence in (
                "Read file from clean native `" + actor + "`.",
                "독립 blind는 실제 native `" + actor + "` is the output directory.",
                "Reader: `" + actor + "` 폴더를 읽습니다.",
                "Reader: `" + actor + "` is where files are saved.",
            ):
                yield check("bundle actor used as filesystem location", rel, sentence, 1)
            for field, bad in (("bytes", True), ("sha256", "0"*64), ("full_response", "changed"),
                               ("path", "../full_response.md"), ("extra", True)):
                invalid = {**bundle, "responses": [{**bundle["responses"][0], field: bad}]}
                q.write_text(json.dumps(invalid))
                yield check("invalid response bundle " + field, rel, trail, 1)
            for label, invalid in (
                ("unknown actor field", {**bundle, "receipts": [{"mystery": actor, "role": "native review", "own_artifacts": [artifact]}]}),
                ("unrelated artifact", {**bundle, "receipts": [{**bundle_receipt, "own_artifacts": [{**artifact, "path": response_path + ".other"}]}]}),
                ("unknown frame field", {**bundle, "extra": True}),
                ("active frame", {"Command": bundle}),
            ):
                q.write_text(json.dumps(invalid))
                yield check("invalid review bundle " + label, rel, trail, 1)
            response_file.write_text("changed")
            q.write_text(json.dumps(bundle))
            yield check("response artifact changed bytes", rel, trail, 1)
            response_file.unlink()
            response_file.symlink_to(p)
            yield check("response artifact symlink", rel, trail, 1)
            response_file.unlink()
            response_file.write_text(response)
            bundle_bound = {"reviewer_native_identity": actor, "artifact_kind": "native independent refutation",
                            "bindings": {"v2_full_response": artifact}}
            bound_bundle = {"receipts": [bundle_bound], "responses": bundle["responses"]}
            q.write_text(json.dumps(bound_bundle))
            yield check("response binding joins receipt actor", rel, trail, 0)
            yield check("response bundle preserves file sibling", ledger_rel, json.dumps({**bundle, "receipts": [{**bundle_receipt, "path": actor}]}), 1)
            for context in ("cwd", "workdir", "workingdir", "work_directory", "working_directory", "workspace", "WORKDIR", "WORKING_DIRECTORY"):
                yield check("response bundle filesystem ancestor " + context, ledger_rel, json.dumps({context: bundle}), 1)
            execution_path = "logs/capability/answer/example/execution.json"
            execution_file = root / execution_path
            execution = {"schema": "native-independent-derivation-receipt",
                         "native_agent_identity": actor, "artifacts": [artifact]}
            def wrapped_review(payload, response_key="responses"):
                execution_raw = json.dumps(payload, ensure_ascii=False).encode()
                execution_file.write_bytes(execution_raw)
                binding = {"path": execution_path, "bytes": len(execution_raw),
                           "sha256": hashlib.sha256(execution_raw).hexdigest()}
                return {"receipts": [{"binding": binding, "record": payload}],
                        response_key: [{**artifact, "full_response": response}]}
            for response_key in ("responses", "full_responses"):
                wrapped = wrapped_review(execution, response_key)
                yield check("exact stored receipt frame " + response_key, ledger_rel, json.dumps(wrapped), 0)
                q.write_text(json.dumps(wrapped))
                for prefix, suffix in (
                    ("독립 blind는 실제 fresh fork_none native ", "이 question+raw sources로 수행했습니다."),
                    ("Exact-primary refutation은 실제 별도 fresh fork_none native ", "이 완료했습니다."),
                    ("Actual freshfork_none native ", "의2026-01-01T00:00:00+00:00완료response는question+rawsource만으로도출했다."),
                    ("최종 실제 별도 native ", "는2026-01-01T00:00:00.123+00:00에 exact candidate를 읽었다."),
                ):
                    statement = prefix + actor + suffix
                    yield check("wrapped receipt prose " + prefix, rel, statement, 0)
                    yield check("wrapped receipt quotation " + prefix, rel, '"' + statement + '"', 1)
                    yield check("wrapped receipt code " + prefix, rel, "```text\n" + statement + "\n```", 1)
                    yield check("wrapped receipt filesystem predicate " + prefix, rel, prefix + actor + " is the output directory.", 1)
                for label, broken in (
                    ("wrong stored receipt digest", {**wrapped, "receipts": [{**wrapped["receipts"][0],
                        "binding": {**wrapped["receipts"][0]["binding"], "sha256": "0" * 64}}]}),
                    ("wrong stored receipt bytes", {**wrapped, "receipts": [{**wrapped["receipts"][0],
                        "binding": {**wrapped["receipts"][0]["binding"], "bytes": True}}]}),
                    ("changed inline receipt", {**wrapped, "receipts": [{**wrapped["receipts"][0],
                        "record": {**execution, "artifacts": []}}]}),
                    ("unknown response frame", {**wrapped, "unregistered": True}),
                    ("unregistered response actor sibling", {**wrapped, "receipts": [wrapped["receipts"][0],
                        {"binding": wrapped["receipts"][0]["binding"], "record": {**execution, "native_agent_identity": actor + "_other"}}]}),
                ):
                    bad_actor = actor + "_other" if label == "unregistered response actor sibling" else actor
                    q.write_text(json.dumps(broken))
                    yield check(label + " " + response_key, rel, "Actual native " + bad_actor + " completed.", 1)
                q.write_text(json.dumps({"command": wrapped}))
                yield check("stored receipt command ancestor " + response_key, rel, "Actual native " + actor + " completed.", 1)
            native_identity = {"task_name": actor, "parent_task_name": "/" + "root", "backend_model_id": None,
                               "backend_model_id_reason": "No independently observed backend identifier.",
                               "mode": "native source reading", "external_model_api_calls_by_this_agent": 0,
                               "new_db_queries_or_gpu_retrieval_pipeline_runs_by_this_agent": 0}
            nested_execution = {"schema": "native-independent-derivation-receipt",
                                "native_identity": native_identity, "full_response": artifact}
            nested_bundle = wrapped_review(nested_execution, "full_responses")
            yield check("bound nested native task descriptor", ledger_rel, json.dumps(nested_bundle), 0)
            q.write_text(json.dumps(nested_bundle))
            yield check("bound nested native task prose", rel, "Actual native " + actor + " completed.", 0)
            for field, bad in (("task_name", actor + ".json"), ("parent_task_name", "/" + "home" + "/user"),
                               ("external_model_api_calls_by_this_agent", True),
                               ("new_db_queries_or_gpu_retrieval_pipeline_runs_by_this_agent", -1),
                               ("mode", "filesystem input"), ("extra", actor)):
                invalid = {**nested_execution, "native_identity": {**native_identity, field: bad}}
                q.write_text(json.dumps(wrapped_review(invalid, "full_responses")))
                yield check("invalid native task descriptor " + field, rel, "Actual native " + actor + " completed.", 1)
            active = {"Command": summary}
            p.write_text(json.dumps(active));bind({**historical_ref, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "json_pointer": "/Command"})
            yield check("historical source active pointer", rel, "Actual reviewer " + actor, 1)
            # Token mapping is conservative for duplicate/non-finite JSON.
            duplicate = '{"agent_identity":' + json.dumps(actor) + ',"agent_identity":' + json.dumps(actor) + ',"role":"native"}'
            yield check("duplicate JSON identity key", ledger_rel, duplicate, 2)
            nonfinite = '{"agent_identity":' + json.dumps(actor) + ',"role":"native","value":NaN}'
            yield check("non-finite JSON", ledger_rel, nonfinite, 1)
        finally:
            _G.PROJECT_ROOT = original_root


def retained_catalog_probes():
    """Exercise byte-bound attribution through the public scan boundary."""
    actor = "/" + "root" + "/catalog_reader"
    stranger = actor + "/unregistered"
    rel = "docs/capability/answer/cases/example/audit.md"
    original_root = _G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _G.PROJECT_ROOT = root
        trail, ledger = root / rel, root / Path(rel).with_name("retrieval_log.json")
        trail.parent.mkdir(parents=True)

        def check(name, document, sentence, expected):
            ledger.write_text(json.dumps(document, ensure_ascii=False))
            trail.write_text(sentence)
            result = _G.scan(rel)
            return name, isinstance(result, list) and len(result) == expected, repr(result)

        def source_frame(catalog):
            serial = {"encoding": "UTF-8", "ensure_ascii": False, "indent": 2,
                      "trailing_newline": True, "raw_roundtrip_verified": True}
            raw = (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode()
            return {"consolidated_source_context": {"catalog.json": {
                "content": catalog, "sha256": hashlib.sha256(raw).hexdigest(), "original_serialization": serial}}}

        row = {"chunkId": "one", "body_sha256": "a" * 64, "body_char_len": 3,
               "body_utf8_bytes": 5, "body_status": "full_body_consumed", "full_body_reader": actor,
               "read_output_refs": ["exec_command:abcd"]}
        catalog = {"source_only": True, "body_count": 1, "full_body_consumption_count": 1, "sources": [row]}
        subject = "Sourceworker `" + actor + "` consumed1 identities."
        body = "Reader `" + actor + "`, output exec_command:abcd. Exact SHA256 `" + "a"*64 + "`; 3 characters / 5 UTF8 bytes; point `17`."
        try:
            frame = source_frame(catalog)
            yield check("retained source catalog subject", frame, subject, 0)
            yield check("retained source catalog body", frame, body, 0)
            duplicated = source_frame(catalog)
            duplicated["consolidated_source_context"]["second.json"] = duplicated["consolidated_source_context"]["catalog.json"]
            yield check("duplicate catalogs do not add counts", duplicated, subject.replace("consumed1", "consumed2"), 1)
            multi = source_frame({**catalog, "sources": [{**row, "read_output_refs": ["exec_command:abcd", "1234"]}]})
            yield check("retained source multiple output receipts", multi, body.replace("output exec_command:abcd.", "output exec_command:abcd, 1234."), 0)
            yield check("retained source missing output receipt", multi, body, 1)
            for name, changed in (("wrong digest", {"sha256": "0" * 64}), ("unsupported serialization", {"original_serialization": {}})):
                bad = source_frame(catalog);bad["consolidated_source_context"]["catalog.json"].update(changed)
                yield check(name, bad, subject, 1)
            for name, changed in (("boolean count", {"body_count": True}), ("zero count", {"body_count": 0}),
                                  ("count mismatch", {"body_count": 2}), ("no source-only role", {"source_only": False}),
                                  ("missing body metadata", {"sources": [{"full_body_reader": actor}]})):
                yield check(name, source_frame({**catalog, **changed}), subject, 1)
            for name, sentence in (("wrong sentence count", subject.replace("consumed1", "consumed2")),
                                   ("unregistered sibling", subject.replace(actor, stranger)),
                                   ("wrong body digest", body.replace("a"*64, "b"*64)),
                                   ("wrong body byte count", body.replace("5 UTF8", "6 UTF8")),
                                   ("unbound tool receipt", body.replace("abcd", "other")),
                                   ("quoted actor", 'The quoted text is "' + subject + '"'),
                                   ("blockquote actor", "> " + subject),
                                   ("blockquote sentence actor", "> Quoted receipt. " + subject),
                                   ("fenced actor", "```text\n" + subject + "\n```"),
                                   ("file actor", "Read file from " + subject),
                                   ("filesystem predicate", "Sourceworker `" + actor + "` is the output directory.")):
                yield check(name, frame, sentence, 1)
            yield check("unregistered catalog is not borrowed", {"source_catalog": catalog}, subject, 1)
            yield check("active catalog ancestor", {"cwd": frame}, subject, 1)
            for name, sentence in (
                ("double-quoted later sentence", '"Quoted previous result. ' + subject + '"'),
                ("single-quoted later sentence", "'Quoted previous result. " + subject + "'"),
                ("inline-code later sentence", "`Preserved code. " + subject.replace("`", "") + "`"),
                ("double-backtick later sentence", "``Preserved code. " + subject + "``"),
                ("JSON-quoted later sentence", json.dumps({"field": "Example. " + subject})),
                ("long fenced shorter closing", "````text\n```\n" + subject + "\n````"),
                ("different fence kind", "~~~text\n```\n" + subject + "\n~~~"),
                ("HTML pre", "<pre>\n" + subject + "\n</pre>"),
                ("HTML code", "<code>\n" + subject + "\n</code>"),
                ("HTML blockquote", "<blockquote>\n" + subject + "\n</blockquote>"),
                ("HTML comment", "<!--\n" + subject + "\n-->"),
            ):
                yield check(name, frame, sentence, 1)
            yield check("normal later sentence", frame, "Observed result. " + subject, 0)
            yield check("after HTML literal block", frame, "<pre>example</pre>\n" + subject, 0)
            yield check("after closed fence", frame, "````text\nexample\n````\n" + subject, 0)
            legacy = "Actual native " + actor + " completed the independent review."
            for name, sentence in (
                ("legacy branch quoted", '"Preserved example. ' + legacy + '"'),
                ("legacy branch code", "`Preserved example. " + legacy + "`"),
                ("legacy branch HTML", "<pre>\n" + legacy + "\n</pre>"),
                ("multiline inline-code", "`Preserved code\n" + subject.replace("`", "") + "\n`"),
                ("multiline double inline-code", "``Preserved code\n" + subject + "\n``"),
                ("multiline HTML opener", '<pre\nclass="x">\n' + subject + "\n</pre>"),
                ("HTML script", "<script>\n" + subject + "\n</script>"),
                ("HTML style", "<style>\n" + subject + "\n</style>"),
                ("HTML textarea", "<textarea>\n" + subject + "\n</textarea>"),
                ("lazy blockquote", "> Preserved example.\n" + subject),
                ("Unicode double quote", "“Preserved example. " + subject + "”"),
                ("Unicode single quote", "‘Preserved example. " + subject + "’"),
            ):
                yield check(name, frame, sentence, 1)
            yield check("after blockquote paragraph", frame, "> Preserved example.\n\n" + subject, 0)
            yield check("HTML text in fence has no persistent role", frame, "```text\n<pre>\n```\n" + subject, 0)

            identity = {"canonical_agent": actor, "role": "Case91 retrieval and full-body consumption only", "primary_or_review_authored": False}
            frozen_catalog = {"schema": "spectra-source-only-catalog-v1", "agent_execution_identity": identity,
                              "checks": {"body_count": 1}, "records": [{**row, "full_body_read": True}]}
            def frozen_frame(c):
                raw = (json.dumps(c, ensure_ascii=False, indent=2) + "\n").encode()
                freeze = {"at": "2026-01-01T00:00:00Z", "canonical_agent": actor, "body_count": 1,
                          "full_body_consumption_count": 1, "unaccounted_candidate_ids": [],
                          "manifest": {"catalog.json": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}},
                          "only_confirmed_own_temporary_helpers": [], "images_created": []}
                return {"consolidated_execution_context": {"catalog.json": c, "freeze.json": freeze}}
            declaration = "Agent `" + actor + "` fully consumed all 1 bodies below."
            yield check("freeze catalog count subject", frozen_frame(frozen_catalog), declaration, 0)
            for field, wrong in (("bytes", True), ("bytes", 1), ("sha256", "0"*64)):
                bad = frozen_frame(frozen_catalog)
                bad["consolidated_execution_context"]["freeze.json"]["manifest"]["catalog.json"][field] = wrong
                yield check("freeze pin " + field + str(wrong)[:1], bad, declaration, 1)
            for changed in ({"schema": "unknown"}, {"agent_execution_identity": {**identity, "primary_or_review_authored": True}},
                            {"checks": {"body_count": True}}, {"records": [{**row, "full_body_read": False}]}):
                yield check("invalid typed frozen catalog", frozen_frame({**frozen_catalog, **changed}), declaration, 1)
            bad = frozen_frame(frozen_catalog);bad["consolidated_execution_context"]["other.json"] = frozen_catalog
            bad["consolidated_execution_context"]["freeze.json"]["manifest"] = {}
            yield check("unregistered frozen sibling", bad, declaration, 1)

            native_identity = {"native_agent_name": actor, "parent_agent_name": "/root", "runtime_kind": "native Codex collaboration agent",
                               "model_identity": "declared native model", "external_cli_invoked": False,
                               "external_cli_execution_id": None, "other_reviewer_verdict": None,
                               "start_timestamp": "not independently recorded", "completed_utc": "2026-01-01T00:00:00Z"}
            response = {"schema": "spectra.native_blind_source_derivation_receipt.v1", "execution_identity": native_identity}
            def response_frame(payload):
                raw = json.dumps(payload, ensure_ascii=False)
                return {"independent_reviews": [{"full_response": payload, "response_raw_utf8": raw,
                                                 "response_sha256": hashlib.sha256(raw.encode()).hexdigest()}]}
            raw_frame = response_frame(response);digest = raw_frame["independent_reviews"][0]["response_sha256"]
            clean = "Clean " + actor + " response " + digest + " was actually persisted04:30:51.154010Z while primary/trail were absent."
            yield check("retained exact raw response subject", raw_frame, clean, 0)
            yield check("retained blind derivation subject", raw_frame, "실제 독립 도출 `" + actor + "`는 질문부터 시작해1개 본문을 읽고 답변을 만들었다.", 0)
            for name, sentence in (("raw response wrong sentence hash", clean.replace(digest, "0"*64)),
                                   ("raw response quoted", 'Quoted: "' + clean + '"'),
                                   ("raw response as command", "command: " + clean)):
                yield check(name, raw_frame, sentence, 1)
            bad = response_frame(response);bad["independent_reviews"][0]["response_raw_utf8"] += " "
            yield check("changed retained raw bytes", bad, clean, 1)
            bad = response_frame({**response, "execution_identity": {**native_identity, "runtime_kind": "unknown"}})
            new_hash = bad["independent_reviews"][0]["response_sha256"]
            yield check("untyped retained raw identity", bad, clean.replace(digest, new_hash), 1)
            duplicate = '{"schema":"spectra.native_blind_source_derivation_receipt.v1","schema":"unknown","execution_identity":' + json.dumps(native_identity) + '}'
            bad = {"independent_reviews": [{"response_raw_utf8": duplicate, "response_sha256": hashlib.sha256(duplicate.encode()).hexdigest(), "full_response": response}]}
            yield check("duplicate raw response key", bad, clean.replace(digest, bad["independent_reviews"][0]["response_sha256"]), 1)
            nonfinite = '{"schema":"spectra.native_blind_source_derivation_receipt.v1","value":NaN,"execution_identity":' + json.dumps(native_identity) + '}'
            bad = {"independent_reviews": [{"response_raw_utf8": nonfinite, "response_sha256": hashlib.sha256(nonfinite.encode()).hexdigest(), "full_response": response}]}
            yield check("nonfinite raw response", bad, clean.replace(digest, bad["independent_reviews"][0]["response_sha256"]), 1)
        finally:
            _G.PROJECT_ROOT = original_root


def recorded_execution_probes():
    """Keep literal past results separate from runnable commands and plans."""
    rel = "docs/capability/answer/cases/example/retrieval_log.json"
    original_root = _G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _G.PROJECT_ROOT = root
        log = root / rel
        log.parent.mkdir(parents=True)
        receipt = {"argv": ["python3", HIT], "executed_at": "2026-01-01T00:00:00Z",
                   "returncode": 1, "stdout": "Observed output: " + HIT,
                   "stderr": "Actual first failure at " + HIT}
        def check(name, payload, expected, path=rel):
            selected = root / path
            selected.parent.mkdir(parents=True, exist_ok=True)
            selected.write_text(json.dumps(payload))
            roles = {}
            hits = _G.scan(path, roles=roles)
            return name, isinstance(hits, list) and len(hits) == expected, f"expected={expected}, actual={hits!r}, roles={roles}"
        try:
            yield check("closed completed subprocess is RECORD", receipt, 0)
            yield check("failed subprocess remains a historical failure", {**receipt, "returncode": -9}, 0)
            yield check("closed recorded stage metadata", {**receipt,"stage":"after cleanup","answer_sha256":"a"*64}, 0)
            for field in receipt:
                omitted = {k:v for k,v in receipt.items() if k != field}
                expected = 2 if field in {"argv","stdout","stderr"} else 3
                yield check("incomplete process result " + field, omitted, expected)
            for field, bad, expected in (("argv", ["python3", True], 2), ("argv", HIT, 3),
                                         ("argv", [], 2), ("argv", ["", HIT], 3),
                                         ("returncode", True, 3), ("returncode", None, 3),
                                         ("executed_at", "tomorrow", 3), ("executed_at", True, 3),
                                         ("executed_at", "2026-99-01T00:00:00Z", 3),
                                         ("executed_at", "2026-02-30T00:00:00Z", 3),
                                         ("executed_at", "2026-01-01T99:00:00Z", 3),
                                         ("executed_at", "2026-01-01T00:00:00+99:99", 3),
                                         ("stdout", [HIT], 3), ("stderr", {"message":HIT}, 3),
                                         ("stage", False, 3), ("answer_sha256", "0", 3),
                                         ("unknown", True, 3), ("command", HIT, 4)):
                yield check("invalid completed subprocess " + field + repr(bad)[:15], {**receipt,field:bad}, expected)
            for key in ("command", "argv", "cwd", "working_directory", "environment", "planned_commands",
                        "pending_execution", "scheduled_task", "next_run", "future_execution", "instruction", "configuration"):
                yield check("completed-looking data remains active under " + key, {key:receipt}, 3)
            yield check("unexecuted command is live", {"argv":["python3",HIT]}, 1)
            yield check("historical flag grants no role", {"historical":True,"argv":["python3",HIT]}, 1)
            yield check("unknown sibling remains live", {"observation":receipt,"other_path":HIT}, 1)
            yield check("current command sibling remains live", {"observation":receipt,"command":[HIT]}, 1)
            yield check("process source configuration remains live", receipt, 3, "scripts/example/config.json")
            yield check("non-ledger JSON remains live", receipt, 3, str(Path(rel).with_name("config.json")))
            log.write_text(json.dumps(receipt))
            roles = {}
            observed = _G.scan(rel, roles=roles)
            yield "RECORD count is separate from native identity count", observed == [] and roles == {"historical_execution":3}, repr(roles)
            raw = log.read_bytes()
            yield "classification preserves all original observation bytes", raw == json.dumps(receipt).encode(), str(len(raw))
            log.unlink()
            original = log.with_name("original.json")
            original.write_bytes(raw)
            log.symlink_to(original.name)
            hits = _G.scan(rel)
            yield "symlinked ledger grants no RECORD", isinstance(hits,list) and len(hits)==3, repr(hits)
        finally:
            _G.PROJECT_ROOT = original_root


def recorded_original_probes():
    """Bind quotations to original bytes without hiding current neighboring data."""
    rel = "docs/capability/answer/cases/example/retrieval_log.json"
    original_root = _G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _G.PROJECT_ROOT = root
        log = root / rel
        log.parent.mkdir(parents=True)
        payload = {"argv":[HIT],"note":HIT}
        raw = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        digest = hashlib.sha256(raw.encode()).hexdigest()
        wrapper = {"sha256":digest,"content":payload,"raw_utf8":raw}
        def source_frame(value):
            return {"consolidated_source_context":{"original.json":value}}
        def check(name, document, expected, path=rel):
            target = root / path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(json.dumps(document))
            roles = {}
            hits = _G.scan(path,roles=roles)
            return name,isinstance(hits,list) and len(hits)==expected,f"expected={expected}, actual={hits!r}, roles={roles}"
        try:
            yield check("original source raw and exact parsed copy",source_frame(wrapper),0)
            yield check("changed parsed source view remains recorded data, not original-byte certification",source_frame({**wrapper,"content":{"argv":[HIT],"note":"changed"}}),0)
            yield check("raw original preserves current command sibling",{**source_frame(wrapper),"command":[HIT]},1)
            yield check("unregistered raw wrapper grants no role",{"unknown":wrapper},4)
            yield check("top-level raw and hash grant no role",wrapper,4)
            yield check("source quotation under active command",{"command":source_frame(wrapper)},4)
            for field,bad,expected in (("sha256","0"*64,4),("raw_utf8",raw+" ",4),
                                       ("extra",True,4),("raw_utf8",True,2)):
                yield check("invalid retained source " + field,source_frame({**wrapper,field:bad}),expected)
            serial = {"encoding":"UTF-8","ensure_ascii":False,"indent":2,"trailing_newline":True,"raw_roundtrip_verified":True}
            serialized = {"sha256":digest,"content":payload,"original_serialization":serial}
            yield check("original source exact serialization",source_frame(serialized),0)
            yield check("original source serialization and raw agree",source_frame({**serialized,"raw_utf8":raw}),0)
            for field,bad in (("raw_roundtrip_verified",False),("indent",True),("encoding","unknown"),
                               ("trailing_newline",False),("extra",True)):
                yield check("invalid original serialization " + field,source_frame({**serialized,"original_serialization":{**serial,field:bad}}),2)
            yield check("serialized copy byte drift",source_frame({**serialized,"content":{"argv":[HIT],"note":HIT+"/changed"}}),2)
            markdown = {"sha256":hashlib.sha256(HIT.encode()).hexdigest(),"raw_utf8":HIT,"scope":"Exact preserved source text."}
            yield check("source Markdown byte-bound quote",{"consolidated_source_context":{"original.md":markdown}},0)
            yield check("source Markdown unknown metadata",{"consolidated_source_context":{"original.md":{**markdown,"command":HIT}}},2)
            yield check("source artifact basename escape",{"consolidated_source_context":{"../original.md":markdown}},1)
            prior_text = "Prior delivered text " + HIT
            prior_digest = hashlib.sha256(prior_text.encode()).hexdigest()
            snapshot = {"original_live_path":str(Path(rel).with_name("01_spectra_answer.md")),
                        "staging_path_observed":"logs/capability/answer/example/01_spectra_answer.md",
                        "sha256":prior_digest,"stat_at_staging_observation":{"inode":1,"mode":33188,"mtime_ns":1,"size":len(prior_text.encode())},
                        "raw_utf8":prior_text,"purpose":"Exact prior delivered bytes."}
            def snapshot_frame(value):
                return {"historical_generation_snapshots":[value]}
            yield check("exact prior delivered snapshot",snapshot_frame(snapshot),0)
            for field,bad in (("sha256","0"*64),("raw_utf8",prior_text+"changed"),("purpose",True),
                               ("original_live_path","../01_spectra_answer.md"),("staging_path_observed","docs/example.md"),("extra",True)):
                yield check("invalid prior snapshot " + field,snapshot_frame({**snapshot,field:bad}),1)
            for field,bad in (("size",True),("size",1),("inode",-1),("extra",1)):
                yield check("invalid prior snapshot stat " + field,snapshot_frame({**snapshot,"stat_at_staging_observation":{**snapshot["stat_at_staging_observation"],field:bad}}),1)
            history = {"at":"2026-01-01T00:00:00Z","reason":"Previous generation retained.",
                       "prior_primary_sha256":prior_digest,"prior_primary_raw_utf8":prior_text,
                       "prior_trail_sha256":prior_digest,"prior_trail_raw_utf8":prior_text}
            def history_frame(value):
                return {"new_generation_history":[value]}
            yield check("exact prior generation primary and trail",history_frame(history),0)
            for field,bad,expected in (("prior_primary_sha256","0"*64,2),("prior_trail_sha256","0"*64,2),
                                       ("prior_primary_raw_utf8",prior_text+"changed",2),("at","2026-02-30T00:00:00Z",2),
                                       ("reason",True,2),("extra",True,2),("command",HIT,3)):
                yield check("invalid prior generation " + field,history_frame({**history,field:bad}),expected)
            yield check("unregistered history is active",{"unknown":[history]},2)
            yield check("history under active command",{"argv":history_frame(history)},2)
            yield check("current instruction beside history",{**history_frame(history),"next_command":[HIT]},1)
            yield check("original quotes outside case ledgers are live",source_frame(wrapper),4,"scripts/example/config.json")
            log.write_text(json.dumps(source_frame(wrapper)))
            observed_bytes=log.read_bytes();roles={};hits=_G.scan(rel,roles=roles)
            yield "original quote count separate from execution truth",hits==[] and roles=={"historical_original":4},repr(roles)
            yield "original quotation scan preserves bytes",log.read_bytes()==observed_bytes,str(len(observed_bytes))
        finally:
            _G.PROJECT_ROOT = original_root


def nested_body_reader_probes():
    """Read nested attribution through actual source and HTTP/body bindings."""
    rel = "docs/capability/answer/cases/example/retrieval_log.json"
    actor = "/" + "root" + "/body_reader"
    original_root = _G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _G.PROJECT_ROOT = root
        log = root / rel
        log.parent.mkdir(parents=True)
        body_text = "Complete source body 원문."
        digest = hashlib.sha256(body_text.encode()).hexdigest()
        base = {"chunkId":"a","wholebody_sha256":digest,"read_chars":len(body_text),"complete_returned_body_read":True}
        source_path = "logs/capability/answer/example/source.json"
        source = root / source_path
        source.parent.mkdir(parents=True)
        original = {"canonical_native_agent_execution_identity":actor,"completed_at":"2026-01-01T00:00:00Z",
                    "source_consumption_ledger":[{"cid":"a","wholebody_sha256":digest,"readchars":len(body_text),"complete_body_read":True}]}
        original_raw = json.dumps(original).encode()
        source.write_bytes(original_raw)
        reference = {"path":source_path,"sha256":hashlib.sha256(original_raw).hexdigest(),"bytes":len(original_raw)}
        receipt = {"artifact":reference,"canonical_native_agent_execution_identity":actor,
                   "completed_at":"2026-01-01T00:00:00Z","attestation_field":"source_consumption_ledger","scope":"Returned full body only."}
        def check(name,document,expected):
            log.write_text(json.dumps(document))
            hits = _G.scan(rel)
            return name,isinstance(hits,list) and len(hits)==expected,f"expected={expected}, actual={hits!r}"
        def frame(value=receipt,body=base):
            return {**body,"read_receipt":value}
        try:
            yield check("nested reader exact original ledger coordinates",frame(),0)
            yield check("nested reader preserves command sibling",{**frame(),"command":[actor]},1)
            for field,bad in (("canonical_native_agent_execution_identity",actor+"_other"),("completed_at","invalid"),
                               ("attestation_field","unknown"),("extra",True)):
                yield check("invalid nested source reader " + field,frame({**receipt,field:bad}),1)
            for field,bad in (("sha256","0"*64),("bytes",True),("path","../source.json")):
                yield check("invalid nested original binding " + field,frame({**receipt,"artifact":{**reference,field:bad}}),1)
            for field,bad in (("wholebody_sha256","0"*64),("read_chars",True),("read_chars",len(body_text)+1),
                               ("chunkId","other"),("complete_returned_body_read",False)):
                yield check("nested reader body mismatch " + field,frame(body={**base,field:bad}),1)
            yield check("nested reader conflicting body count",frame(body={**base,"char_len":len(body_text)+1}),1)
            yield check("nested reader unknown parent role",{**base,"unknown":receipt},1)
            yield check("nested reader command ancestor",{"command":frame()},1)
            source.write_bytes(original_raw+b" ")
            yield check("nested reader original byte drift",frame(),1)
            source.write_bytes(original_raw)
            fetch_path = "logs/capability/answer/example/chunks.json"
            fetch = root / fetch_path
            fetch.write_text(json.dumps([{"chunkId":"a","text":body_text}]))
            http_path = "logs/capability/answer/example/http.jsonl"
            http = root / http_path
            response = {"response":{"result":{"points":[{"payload":{"chunkId":"a","text":body_text}}]}}}
            http.write_text(json.dumps(response)+"\n")
            array_receipt = {"canonical_native_agent_execution_identity":actor,"completed_at":"2026-01-01T00:00:00Z",
                             "source_file":fetch_path,"source_array_index":0,"raw_http_receipt_file":http_path,
                             "raw_http_receipt_line_1based":1,"consumption_method":"Full body text displayed and consumed."}
            yield check("nested reader exact fetched body and HTTP",frame(array_receipt),0)
            for field,bad in (("source_array_index",True),("source_array_index",1),("raw_http_receipt_line_1based",True),
                               ("raw_http_receipt_line_1based",0),("raw_http_receipt_line_1based",2),
                               ("source_file","../chunks.json"),("consumption_method",False),("extra",True)):
                yield check("invalid fetched-body receipt " + field + repr(bad),frame({**array_receipt,field:bad}),1)
            fetch.write_text(json.dumps([{"chunkId":"a","text":body_text+" changed"}]))
            yield check("fetched source body byte drift",frame(array_receipt),1)
            fetch.write_text(json.dumps([{"chunkId":"a","text":body_text}]))
            for wrong in ({},{"response":{"result":{"points":[]}}},
                          {"response":{"result":{"points":[{"payload":{"chunkId":"other","text":body_text}}]}}},
                          {"response":{"result":{"points":[{"payload":{"chunkId":"a","text":body_text+" changed"}}]}}}):
                http.write_text(json.dumps(wrong)+"\n")
                yield check("HTTP source body binding mismatch",frame(array_receipt),1)
            http.write_text(json.dumps(response)+"\n")
            saved = fetch.with_name("actual-chunks.json")
            fetch.rename(saved);fetch.symlink_to(saved.name)
            yield check("fetched body source symlink",frame(array_receipt),1)
            fetch.unlink();saved.rename(fetch)
            sidecar = log.with_name("retrieval_log_bodies.jsonl")
            body_row = {"chunkId":"a","collection":"example","char_len":len(body_text),"sha256":digest,
                        "normalization":"none","verbatim":body_text}
            sidecar.write_text(json.dumps(body_row)+"\n")
            method = "Entire text printed in an untruncated tool result and consumed by " + actor
            method_row = {"chunkId":"a","body_utf8_sha256":digest,"body_unicode_chars":len(body_text),
                          "full_body_read":True,"full_body_read_method":method}
            yield check("closed reader method exact sidecar body",method_row,0)
            for field,bad in (("full_body_read",False),("body_utf8_sha256","0"*64),("body_unicode_chars",True),
                               ("full_body_read_method",method+"/file.json"),
                               ("full_body_read_method","Open file at " + actor)):
                yield check("invalid closed reader method " + field, {**method_row,field:bad},1)
            yield check("closed reader method active ancestor",{"cwd":method_row},1)
            yield check("closed reader method unknown field",{**method_row,"unknown":method},1)
            for field,bad in (("verbatim",body_text+" changed"),("normalization","unknown"),("char_len",True)):
                sidecar.write_text(json.dumps({**body_row,field:bad})+"\n")
                yield check("reader method sidecar drift " + field,method_row,1)
            sidecar.unlink()
            yield check("reader method missing body sidecar",method_row,1)
        finally:
            _G.PROJECT_ROOT = original_root


def frozen_and_observed_key_probes():
    """Exact source serialization and historical before/after keys keep bytes."""
    rel = "docs/capability/answer/cases/example/retrieval_log.json"
    actor = "/" + "root" + "/observer"
    original_root = _G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _G.PROJECT_ROOT = root
        log = root / rel
        log.parent.mkdir(parents=True)
        artifact = log.with_name("00_question.md")
        artifact.write_bytes(b"Original question bytes.\n")
        historical = "/" + "home/original/workspace/repository/" + artifact.relative_to(root).as_posix()
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        payload = {"agent":actor,"conclusion":"Observed original artifacts."}
        canonical = hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        response = {"receipt_kind":"native collaboration response","canonical_native_task":actor,
                    "persisted_at":"2026-01-01T00:00:00Z","full_response":payload,
                    "canonical_parsed_json_sha256":canonical,
                    "canonicalization":"UTF-8 json.dumps(full_response, ensure_ascii=False, sort_keys=True, separators=(comma,colon), allow_nan=False), no trailing newline",
                    "original_wire_byte_sha256_claimed":False}
        followup = {"canonical_native_task":actor,"authorized_scope":"Persist completed observation.",
                    "started_at":"2026-01-01T00:00:01Z","completed_at":"2026-01-01T00:00:02Z",
                    "prior_read_only_response_preserved_unchanged":True,"writes_performed_in_this_followup":True,
                    "written_file":rel,"log_sha256_before_followup":"a"*64,
                    "response_canonical_parsed_json_sha256":canonical,"audit_record_policy":"Preserve actual failures.",
                    "neutrality_rerun":False,"neutrality_reason":"Observation only.","own_temporary_files_created":[],
                    "actual_audit_returncodes":[0,1],"final_log_hash_storage":"Reported separately.",
                    "unchanged_artifact_sha256_checks":{"count":1,"before":{historical:digest},"after":{historical:digest},"mismatches":[]}}
        def frame(row=followup,receipt=response):
            return {"post_close_verification_followup_write":row,"post_close_read_only_verification":receipt}
        def check(name,document,expected,token=historical):
            log.write_text(json.dumps(document))
            hits = _G.scan(rel)
            found = sum(value == token for _line,value in hits)
            return name,found==expected,f"expected={expected}, selected token hits={found}, all={hits!r}"
        try:
            yield check("historical path keys bound to relocated actual bytes",frame(),0)
            yield check("same historical path remains live command sibling",{**frame(),"command":historical},1)
            yield check("historical key sibling stays live",{**frame(),historical:"current declaration"},1)
            yield check("historical keys under future ancestry",{"future_execution":frame()},2)
            for field,bad in (("completed_at","2026-02-30T00:00:00Z"),("completed_at","2025-01-01T00:00:00Z"),
                               ("canonical_native_task",actor+"_other"),("written_file","docs/other.json"),
                               ("response_canonical_parsed_json_sha256","0"*64),("extra",True),
                               ("actual_audit_returncodes",[True,0]),("prior_read_only_response_preserved_unchanged",False)):
                yield check("invalid completed path observation " + field,frame({**followup,field:bad}),2)
            for field,bad in (("count",True),("count",2),("after",{historical:"0"*64}),
                               ("before",{historical:"0"*64}),("mismatches",[historical]),("extra",True)):
                row={**followup,"unchanged_artifact_sha256_checks":{**followup["unchanged_artifact_sha256_checks"],field:bad}}
                expected=3 if field=="mismatches" else 2
                yield check("invalid historical checksum frame " + field,frame(row),expected)
            for field,bad in (("full_response",{**payload,"conclusion":"Changed parsed response."}),
                               ("canonical_native_task",actor+"_other"),("persisted_at","2026-01-02T00:00:00Z"),
                               ("original_wire_byte_sha256_claimed",True),("extra",True)):
                yield check("invalid historical response binding " + field,frame(receipt={**response,field:bad}),2)
            artifact.write_bytes(b"Changed question.")
            yield check("historical path actual byte drift",frame(),2)
            artifact.unlink()
            yield check("historical path missing actual source",frame(),2)
            actual=artifact.with_name("actual.md");actual.write_bytes(b"Original question bytes.\n")
            artifact.symlink_to(actual.name)
            yield check("historical path source symlink",frame(),2)
            artifact.unlink();actual.rename(artifact)
            raw_payload={"argv":[HIT],"labels":{HIT:"Original key."}}
            raw=(json.dumps(raw_payload,ensure_ascii=False,indent=2)+"\n").encode()
            pin={"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
            freeze={"at":"2026-01-01T00:00:00Z","canonical_agent":actor,"body_count":1,
                    "full_body_consumption_count":1,"unaccounted_candidate_ids":[],"manifest":{"original.json":pin},
                    "only_confirmed_own_temporary_helpers":[],"images_created":[]}
            def frozen(value=raw_payload,pins=freeze,name="original.json"):
                return {"consolidated_execution_context":{name:value,"source-freeze.json":pins}}
            yield check("exact freeze serialization preserves value and key",frozen(),0,HIT)
            yield check("freeze preserves neighboring live instruction",{**frozen(),"next_command":[HIT]},1,HIT)
            yield check("freeze under command ancestry",{"command":frozen()},2,HIT)
            yield check("changed parsed frozen copy stays live",frozen({**raw_payload,"extra":True}),2,HIT)
            for field,bad in (("sha256","0"*64),("bytes",True),("bytes",len(raw)+1),("extra",True)):
                badfreeze={**freeze,"manifest":{"original.json":{**pin,field:bad}}}
                yield check("invalid original freeze pin " + field,frozen(pins=badfreeze),2,HIT)
            for field,bad in (("at","2026-99-01T00:00:00Z"),("body_count",True),("full_body_consumption_count",0),
                               ("unaccounted_candidate_ids",["missing"]),("extra",True)):
                yield check("invalid original freeze frame " + field,frozen(pins={**freeze,field:bad}),2,HIT)
            yield check("unregistered frozen sibling stays live",{"consolidated_execution_context":{"other.json":raw_payload,"source-freeze.json":freeze}},2,HIT)
            planned={**freeze,"manifest":{"future_execution.json":pin}}
            yield check("future artifact never borrows frozen role",frozen(pins=planned,name="future_execution.json"),2,HIT)
            markdown="Preserved original " + HIT
            mdpin={"sha256":hashlib.sha256(markdown.encode()).hexdigest(),"bytes":len(markdown.encode())}
            mdfreeze={**freeze,"manifest":{"consumption.md":mdpin}}
            yield check("frozen Markdown exact raw UTF8",frozen(markdown,mdfreeze,"consumption.md"),0,HIT)
            yield check("frozen Markdown byte drift",frozen(markdown+" ",mdfreeze,"consumption.md"),1,HIT)
            log.write_text(json.dumps(frame()));before=log.read_bytes();_G.scan(rel)
            yield "observed-path role scan preserves original bytes",before==log.read_bytes(),str(len(before))
        finally:
            _G.PROJECT_ROOT = original_root


def raw_review_original_probes():
    """Raw reviews and their exact parsed copies retain only original spans."""
    rel = "docs/capability/answer/cases/example/retrieval_log.json"
    actor = "/" + "root" + "/reviewer"
    original_root = _G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _G.PROJECT_ROOT = root
        log = root / rel
        log.parent.mkdir(parents=True)
        payload={"argv":[HIT],"labels":{HIT:True},"agent":actor}
        raw=json.dumps(payload,ensure_ascii=False,indent=2)+"\n"
        digest=hashlib.sha256(raw.encode()).hexdigest()
        row={"role":"independent_refutation","full_response":payload,"response_raw_utf8":raw,"response_sha256":digest}
        def frame(value=row):
            return {"independent_reviews":[value]}
        def check(name,document,expected):
            log.write_text(json.dumps(document))
            hits=_G.scan(rel)
            selected=sum(value.startswith(HIT) for _line,value in hits)
            return name,selected==expected,f"expected={expected}, selected={selected}, actual={hits!r}"
        try:
            yield check("raw response and exact original parsed values/keys",frame(),0)
            yield check("raw review arbitrary unknown root stays live",{"unknown":row},4)
            yield check("raw review direct unregistered wrapper stays live",row,4)
            yield check("raw review nested unknown wrapper stays live",{"independent_reviews":[{"unknown":row}]},4)
            yield check("raw review invalid source artifact basename stays live",{"consolidated_execution_context":{"../response.json":row}},4)
            yield check("raw response preserves command sibling",{**frame(),"command":[HIT]},1)
            yield check("raw review preserves absolute key sibling",{**frame(),HIT:"current locator"},1)
            yield check("raw response cannot bless changed parsed object",frame({**row,"full_response":{**payload,"extra":True}}),2)
            reordered={"agent":actor,"labels":{HIT:True},"argv":[HIT]}
            yield check("raw response parsed key order drift",frame({**row,"full_response":reordered}),2)
            yield check("raw response JSON boolean and number differ",frame({**row,"full_response":{**payload,"labels":{HIT:1}}}),2)
            for field,bad,expected in (("response_sha256","0"*64,4),("response_raw_utf8",raw+" ",4),
                                       ("response_raw_utf8",True,2),("full_response",None,2),
                                       ("role",True,4),("scope",True,4),("unknown",True,4),("command",HIT,5)):
                yield check("invalid original response wrapper " + field,frame({**row,field:bad}),expected)
            for key in ("command","argv","configuration","current_execution","future_execution","pending_review","next_response"):
                yield check("raw review under live ancestor " + key,{key:frame()},4)
            yield check("scope is not an original response span",frame({**row,"scope":HIT}),1)
            yield check("required changes remain current metadata",frame({**row,"scope":"Original review.","required_changes":[HIT]}),1)
            malformed=raw.replace("true","undefined")
            yield check("digest alone cannot bless malformed response",frame({**row,"response_raw_utf8":malformed,"response_sha256":hashlib.sha256(malformed.encode()).hexdigest()}),4)
            duplicate='{"argv":["'+HIT+'"],"argv":["'+HIT+'"]}'
            yield check("raw response duplicate keys fail closed",frame({**row,"response_raw_utf8":duplicate,"response_sha256":hashlib.sha256(duplicate.encode()).hexdigest()}),4)
            recovery={"at":"2026-01-01T00:00:00Z","method":"Exact original serialization recovered.",
                      "reconstructed_raw_bytes":len(raw.encode()),"historical_response_sha256_exact_match":True,
                      "original_scratch_deletion_history_preserved":True}
            yield check("raw response exact reconstruction metadata",frame({**row,"raw_serialization_recovery":recovery}),0)
            for field,bad in (("at","2026-02-30T00:00:00Z"),("reconstructed_raw_bytes",True),
                               ("reconstructed_raw_bytes",len(raw.encode())+1),("historical_response_sha256_exact_match",False),
                               ("original_scratch_deletion_history_preserved",False),("extra",True)):
                yield check("invalid original reconstruction " + field,frame({**row,"raw_serialization_recovery":{**recovery,field:bad}}),4)
            yield check("null original reconstruction is not a receipt",frame({**row,"raw_serialization_recovery":None}),4)
            trace={"native_agent":actor,"message":"Original failure at " + HIT}
            yield check("first failure metadata is preserved live",frame({**row,"actual_first_failure_trace_message":trace}),1)
            yield check("unknown first failure shape grants no raw role",frame({**row,"actual_first_failure_trace_message":{**trace,"unknown":True}}),5)
            observed={"schema":"original-byte-verification","execution_identity":{"actor":actor,"cwd":HIT},
                      "counts":{"artifacts":1},"observed_file":HIT}
            observed_raw=json.dumps(observed)
            observation={"response_raw_utf8":observed_raw,"response_sha256":hashlib.sha256(observed_raw.encode()).hexdigest(),
                         "execution_identity":observed["execution_identity"],"counts":observed["counts"],"scope":"Original byte observation."}
            yield check("raw observation binds exact identity/count copies",{"post_close_prior_four_byte_verification":observation},0)
            yield check("changed observed identity remains live",{"post_close_prior_four_byte_verification":{**observation,"execution_identity":{"actor":actor,"cwd":HIT,"extra":True}}},1)
            log.write_text(json.dumps(frame()));before=log.read_bytes();_G.scan(rel)
            yield "raw review record role preserves original ledger bytes",before==log.read_bytes(),str(len(before))
        finally:
            _G.PROJECT_ROOT=original_root


def exact_reader_and_retained_response_probes():
    """Reader aliases/ranges and retained responses require actual source bytes."""
    rel="docs/capability/answer/cases/example/retrieval_log.json"
    actor="/"+"root"+"/reader"
    original_root=_G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);_G.PROJECT_ROOT=root
        log=root/rel;log.parent.mkdir(parents=True)
        source_rel="logs/capability/answer/example/page.txt"
        source=root/source_rel;source.parent.mkdir(parents=True)
        raw="Whole selected page 원문.\n".encode();source.write_bytes(raw)
        page={"reader":"native-agent:"+actor,"path":source_rel,"sha256":hashlib.sha256(raw).hexdigest(),
              "scope":"Whole selected page text.","disposition":"Retained source.","chars_read":len(raw.decode()),
              "bytes":len(raw),"completed_utc":"2026-01-01T00:00:00Z","completion_time_note":"Actual receipt completion."}
        def check(name,document,expected):
            log.write_text(json.dumps(document));hits=_G.scan(rel)
            return name,len(hits)==expected,f"expected={expected}, actual={hits!r}"
        try:
            yield check("page reader actual UTF8 byte and Unicode count aliases",{"official_source_consumption":[page]},0)
            yield check("page reader explicitly unobserved optional start",{"official_source_consumption":[{**page,"read_started_utc":None}]},0)
            yield check("page reader still requires observed valid completion",{"official_source_consumption":[{**page,"read_started_utc":None,"completed_utc":None}]},1)
            yield check("page reader nonnull start must precede completion",{"official_source_consumption":[{**page,"read_started_utc":"2026-01-02T00:00:00Z"}]},1)
            for field,bad in (("bytes",True),("bytes",len(raw.decode())),("bytes",len(raw)+1),
                               ("chars_read",len(raw)),("completion_time_note",True),("extra",True)):
                yield check("invalid complete page alias " + field,{"official_source_consumption":[{**page,field:bad}]},1)
            yield check("page reader retains command sibling",{"official_source_consumption":[page],"command":[HIT]},1)
            yield check("page reader future template remains live",{"future_execution":[page]},1)
            yield check("page note is not a reader span",{"official_source_consumption":[{**page,"completion_time_note":HIT}]},1)
            json_rel="logs/capability/answer/example/capture.json";captured=root/json_rel
            json_raw=json.dumps({"rendered_responses":["완전한 원문"]},ensure_ascii=False).encode();captured.write_bytes(json_raw)
            json_page={**page,"path":json_rel,"sha256":hashlib.sha256(json_raw).hexdigest(),"bytes":len(json_raw),
                       "chars_read":len(json_raw.decode()),"scope":"Whole captured rendered response text."}
            yield check("complete JSON capture strict bytes and Unicode count",{"official_source_consumption":[json_page]},0)
            for badraw in (b'{"key":1,"key":2}',b'{"value":NaN}',b'{invalid',b'"scalar"'):
                captured.write_bytes(badraw)
                bad={**json_page,"sha256":hashlib.sha256(badraw).hexdigest(),"bytes":len(badraw),"chars_read":len(badraw.decode())}
                yield check("malformed complete JSON capture fails closed",{"official_source_consumption":[bad]},1)
            captured.write_bytes(json_raw)
            range_raw="First 원문\r\nSecond line.\r\nThird 본문\nFinal line.".encode();source.write_bytes(range_raw)
            span="".join(range_raw.decode().splitlines(keepends=True)[1:3])
            selected={"reader":"native-agent:"+actor,"path":source_rel,"whole_text_sha256":hashlib.sha256(range_raw).hexdigest(),
                      "lines_1based_inclusive":[2,3],"span_sha256":hashlib.sha256(span.encode()).hexdigest(),"chars_read":len(span),
                      "completed_utc":"2026-01-01T00:00:00Z","scope":"Entire selected line range; original line endings retained.",
                      "disposition":"Selected source range."}
            yield check("selected lines inclusive exact CRLF span and whole source",{"official_source_consumption":[selected]},0)
            for field,bad in (("lines_1based_inclusive",[0,2]),("lines_1based_inclusive",[2,100]),
                               ("lines_1based_inclusive",[2,True]),("lines_1based_inclusive",[3,2]),
                               ("whole_text_sha256","0"*64),("span_sha256","0"*64),("chars_read",True),
                               ("chars_read",len(span)+1),("scope","Open this line range."),
                               ("completed_utc","2026-02-30T00:00:00Z"),("extra",True)):
                yield check("invalid whole/span read binding " + field,{"official_source_consumption":[{**selected,field:bad}]},1)
            yield check("selected range live command ancestor",{"command":[selected]},1)
            yield check("selected range future receipt template",{"future_receipt":[selected]},1)
            yield check("selected range preserves unknown command sibling",{"official_source_consumption":[{**selected,"command":HIT}]},2)
            source.write_bytes(range_raw+b"changed")
            yield check("selected range changed whole source",{"official_source_consumption":[selected]},1)
            source.unlink()
            yield check("selected range missing whole source",{"official_source_consumption":[selected]},1)
            actual=source.with_name("actual.txt");actual.write_bytes(range_raw);source.symlink_to(actual.name)
            yield check("selected range source symlink",{"official_source_consumption":[selected]},1)
            source.unlink();actual.rename(source)
            response_rel="logs/capability/answer/example/response.md";response=root/response_rel
            response_text="Original review and error source: "+HIT
            response_raw=response_text.encode();response.write_bytes(response_raw)
            receipt={"path":response_rel,"bytes":len(response_raw),"sha256":hashlib.sha256(response_raw).hexdigest(),"full_response":response_text}
            def retained(value=receipt):return {"independent_reviews":{"original":{"responses":[value]}}}
            yield check("exact retained response full UTF8 bytes",retained(),0)
            yield check("retained response preserves live command sibling",{**retained(),"command":HIT},1)
            yield check("retained response arbitrary wrapper stays live",{"unknown":receipt},1)
            yield check("retained response future ancestor stays live",{"future_reviews":[receipt]},1)
            yield check("retained response command ancestor stays live",{"reviews":{"command":[receipt]}},1)
            for field,bad,expected in (("bytes",True,1),("bytes",len(response_raw)+1,1),("sha256","0"*64,1),
                                       ("full_response",response_text+"changed",1),("path","../response.md",1),
                                       ("unknown",True,1),("command",HIT,2)):
                yield check("invalid retained response source " + field,retained({**receipt,field:bad}),expected)
            response.write_bytes(response_raw+b" ")
            yield check("retained response actual byte drift",retained(),1)
            response.unlink()
            yield check("retained response missing actual original",retained(),1)
            actual=response.with_name("actual.md");actual.write_bytes(response_raw);response.symlink_to(actual.name)
            yield check("retained response original symlink",retained(),1)
            response.unlink();actual.rename(response)
            log.write_text(json.dumps(retained()));before=log.read_bytes();_G.scan(rel)
            yield "retained response classification preserves original ledger",before==log.read_bytes(),str(len(before))
        finally:
            _G.PROJECT_ROOT=original_root


def completed_alias_and_consumption_actor_probes():
    """Completed aliases and body actors retain their precise existing roles."""
    rel="docs/capability/answer/cases/example/retrieval_log.json"
    actor="/"+"root"+"/body_consumer"
    original_root=_G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);_G.PROJECT_ROOT=root
        log=root/rel;log.parent.mkdir(parents=True)
        execution={"argv":["python",HIT],"executed_at":"2026-01-01T00:00:00Z","returncode":1,"stdout":HIT,"stderr":HIT,
                   "completed_at":"2026-01-01T00:00:01Z","log_input_sha256":"a"*64}
        def check(name,document,expected):
            log.write_text(json.dumps(document));hits=_G.scan(rel)
            return name,len(hits)==expected,f"expected={expected}, actual={hits!r}"
        try:
            yield check("completed first failure has source-log digest and end time",{"current_integrity_execution":[execution]},0)
            for field,bad in (("completed_at",None),("completed_at",True),("completed_at","2025-01-01T00:00:00Z"),
                               ("completed_at","2026-02-30T00:00:00Z"),("completed_at","2026-01-01T00:00:01+99:99"),
                               ("log_input_sha256",True),("log_input_sha256","0"*63),("log_input_sha256","G"*64),
                               ("unknown",True)):
                yield check("invalid completed observation alias " + field,{"current_integrity_execution":[{**execution,field:bad}]},3)
            yield check("completed aliases preserve current command sibling",{"current_integrity_execution":[execution],"next_command":[HIT]},1)
            yield check("completed aliases under planned commands stay live",{"planned_commands":[execution]},3)
            yield check("completed aliases unknown command field stays live",{"current_integrity_execution":[{**execution,"command":HIT}]},4)
            text="Complete consumed body 원문.\n";digest=hashlib.sha256(text.encode()).hexdigest()
            sidecar=log.with_name("retrieval_log_bodies.jsonl")
            raw_body={"chunkId":"body-a","sha256":digest,"char_len":len(text),"normalization":"none","verbatim":text}
            sidecar.write_text(json.dumps(raw_body)+"\n")
            record={"index":1,"collection":"source","chunkId":"body-a","body_sha256":digest,"body_char_len":len(text),
                    "body_utf8_bytes":len(text.encode()),"fully_consumed":True,"consumption_actor":actor,
                    "read_method":"Complete retained original.","disposition":"Use exact source."}
            def frame(row=record):return {"consolidated_source_context":{"worker.json":{"content":{"rows":[row]}}}}
            yield check("consumption actor joins actual CID SHA Unicode and UTF8 bytes",frame(),0)
            for field,bad in (("chunkId","other"),("body_sha256","0"*64),("body_char_len",True),
                               ("body_char_len",len(text)+1),("body_utf8_bytes",True),
                               ("body_utf8_bytes",len(text)),("fully_consumed",False)):
                yield check("invalid consumed body actor binding " + field,frame({**record,field:bad}),1)
            yield check("conflicting consumed body Unicode aliases",frame({**record,"chars_read":len(text)+1}),1)
            yield check("body actor role preserves changed-copy argv",{"consolidated_source_context":{"worker.json":{"content":{"argv":[HIT],"rows":[record]}}}},1)
            yield check("body actor preserves unknown command sibling",frame({**record,"command":HIT}),1)
            yield check("body actor current path sibling is not identity",frame({**record,"path":actor}),1)
            yield check("body actor planned ancestor remains live",{"future_execution":frame()},1)
            yield check("body actor active command ancestor remains live",{"command":frame()},1)
            for field,bad in (("verbatim",text+"changed"),("normalization","changed"),("char_len",True)):
                sidecar.write_text(json.dumps({**raw_body,field:bad})+"\n")
                yield check("consumption actor actual source drift " + field,frame(),1)
            sidecar.unlink()
            yield check("consumption actor missing original body source",frame(),1)
            actual=sidecar.with_name("actual.jsonl");actual.write_text(json.dumps(raw_body)+"\n");sidecar.symlink_to(actual.name)
            yield check("consumption actor body source symlink",frame(),1)
            sidecar.unlink();actual.rename(sidecar)
            log.write_text(json.dumps(frame()));before=log.read_bytes();_G.scan(rel)
            yield "consumption identity role preserves changed parsed source bytes",before==log.read_bytes(),str(len(before))
        finally:
            _G.PROJECT_ROOT=original_root


def official_reader_join_probes():
    """Page identities require retained text/PDF bytes and original receipt joins."""
    rel="docs/capability/answer/cases/example/retrieval_log.json"
    actor="/"+"root"+"/official_reader"
    original_root=_G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);_G.PROJECT_ROOT=root
        log=root/rel;log.parent.mkdir(parents=True)
        text="Whole official page 원문.\n";text_raw=text.encode();text_sha=hashlib.sha256(text_raw).hexdigest()
        text_rel="logs/capability/answer/example/page.txt";page_file=root/text_rel;page_file.parent.mkdir(parents=True);page_file.write_bytes(text_raw)
        pdf_rel="logs/capability/answer/example/source.pdf";pdf_file=root/pdf_rel;pdf_raw=b"Retained PDF bytes used only for digest binding.";pdf_file.write_bytes(pdf_raw)
        pdf_sha=hashlib.sha256(pdf_raw).hexdigest()
        ledger={"artifact":"official_source","source_file":{"path":text_rel,"bytes":len(text_raw),"sha256":text_sha},
                "pdf_source":{"path":pdf_rel,"bytes":len(pdf_raw),"sha256":pdf_sha},"pdf_page_numbers_one_based":[1],
                "wholepage_text_sha256":text_sha,"whole_char_count":len(text),"readchars":len(text),
                "complete_extracted_page_text_read":True,"actual_reader_canonical_native_identity":actor,
                "disposition":"Whole selected page.","pdf_whole_document_read_claimed":False}
        def ledger_frame(row=ledger):return {"period320_official_page_consumption":{"source_consumption_ledger":[row]}}
        def check(name,document,field,expected):
            text_json=json.dumps(document,indent=2);log.write_text(text_json);hits=_G.scan(rel)
            target_lines={text_json.count("\n",0,span[0])+1 for path,_records,_value,span in _G._json_strings(text_json,document)
                          if path and path[-1]==field}
            live=sum(line in target_lines for line,_value in hits)
            return name,live==expected,f"expected target hits={expected}, actual={live}, all={hits!r}"
        field="actual_reader_canonical_native_identity"
        try:
            yield check("official page ledger exact original text and PDF",ledger_frame(),field,0)
            yield check("official final receipt declared page ledger",{"period320_source_derivation_final_receipt":{"official_page_consumption_ledger":[ledger]}},field,0)
            for key,bad in (("wholepage_text_sha256","0"*64),("whole_char_count",True),("readchars",len(text)+1),
                            ("complete_extracted_page_text_read",False),("pdf_whole_document_read_claimed",True),
                            ("pdf_page_numbers_one_based",[True]),("pdf_page_numbers_one_based",[1,1]),
                            ("pdf_page_numbers_one_based",[0]),("unknown",True)):
                yield check("invalid official page ledger " + key,ledger_frame({**ledger,key:bad}),field,1)
            for reference in ("source_file","pdf_source"):
                for key,bad in (("sha256","0"*64),("bytes",True),("bytes",1),("path","../source.txt"),("unknown",True)):
                    yield check("invalid official retained " + reference+key,ledger_frame({**ledger,reference:{**ledger[reference],key:bad}}),field,1)
            yield check("page ledger current command ancestry stays live",{"command":ledger_frame()},field,1)
            yield check("page ledger future template stays live",{"future_receipt":ledger_frame()},field,1)
            yield check("page ledger unknown wrapper stays live",{"unknown":[ledger]},field,1)
            yield check("named page ledger under unknown parent stays live",{"unknown":{"official_page_consumption_ledger":[ledger]}},field,1)
            yield check("named source ledger under unknown parent stays live",{"unknown":{"source_consumption_ledger":[ledger]}},field,1)
            yield check("named page ledger at undeclared root stays live",{"official_page_consumption_ledger":[ledger]},field,1)
            yield check("declared ledger under extra wrapper stays live",{"unknown":ledger_frame()},field,1)
            yield check("declared parent with wrong ledger stays live",{"period320_official_page_consumption":{"official_page_consumption_ledger":[ledger]}},field,1)
            page_file.write_bytes(text_raw+b"changed")
            yield check("official page text actual byte drift",ledger_frame(),field,1)
            page_file.write_bytes(text_raw);pdf_file.write_bytes(pdf_raw+b"changed")
            yield check("official PDF actual byte drift",ledger_frame(),field,1)
            pdf_file.write_bytes(pdf_raw)
            source_rel="logs/capability/answer/example/receipt.json";source_file=root/source_rel
            page={"pdf_page_1based":1,"printed_page":None,"whole_page_text_read":True,"characters":len(text),
                  "utf8_sha256":text_sha,"disposition":"Whole page."}
            doc={"source_ref":"O1","path":pdf_rel,"identity":"Original PDF identity.","pdf_sha256":pdf_sha,
                 "total_pdf_pages":1,"whole_pdf_read":False,"read_pages":[page]}
            source={"schema":"independent_blind_derivation_receipt_v1","execution_identity":actor,"identity_basis":"Native source receipt.",
                "completion_state":"independent_full_response_written","created_at_utc":"2026-01-01T00:00:00Z",
                "question_path":"docs/capability/answer/cases/example/00_question.md","question_sha256":"a"*64,"source_only":True,
                "forbidden_derivation_or_answer_inputs_opened":False,"fresh_embedding_search_executed_by_this_agent":False,
                "fresh_graph_query_executed_by_this_agent":False,"whole_body_chunk_count":1,"whole_body_character_count":len(text),
                "source_ledger":[],"official_documents":[doc],"derivation_path":"logs/capability/answer/example/derivation.md",
                "derivation_sha256":"b"*64,"consumed_chunks_path":"logs/capability/answer/example/chunks.json",
                "consumed_chunks_sha256":"c"*64,"review_pass_claimed":False,"models_or_packages_or_database_writes":False,
                "main_verdict":"Retained source reader.","open_scope":[]}
            web={"spec_id":"example","locator":"Whole selected original page.","verbatim":text,"status":"confirmed_official_pdf_page",
                "source_url":"https://example.invalid/source.pdf","artifact":"official_source","retrieved_at":source["created_at_utc"],
                "retrieved_at_basis":"Original source receipt completion.","pdf_sha256":pdf_sha,"page_text_sha256":text_sha,
                "page_text_chars":len(text),"source_execution_identity":actor,"source_receipt":source_rel}
            def persist(value=source):
                raw=json.dumps(value,indent=2).encode();source_file.write_bytes(raw)
                return {"path":source_rel,"sha256":hashlib.sha256(raw).hexdigest(),"full_record":value}
            pin=persist()
            def web_frame(row=web,binding=pin):return {"native_clean_blind_derivation":binding,"web_verification":[row]}
            field="source_execution_identity"
            yield check("web source reader exact original receipt PDF page and time",web_frame(),field,0)
            for key,bad in (("source_execution_identity",actor+"_other"),("retrieved_at","2026-01-02T00:00:00Z"),
                            ("retrieved_at","2026-02-30T00:00:00Z"),("source_receipt","logs/capability/answer/other.json"),
                            ("pdf_sha256","0"*64),("page_text_sha256","0"*64),("page_text_chars",True),
                            ("verbatim",text+"changed"),("status","planned"),("unknown",True)):
                yield check("invalid web source reader join " + key,web_frame({**web,key:bad}),field,1)
            for key,bad in (("sha256","0"*64),("path","../receipt.json"),("full_record",{**source,"unknown":True}),("unknown",True)):
                yield check("invalid pinned original source receipt " + key,web_frame(binding={**pin,key:bad}),field,1)
            for key,bad in (("whole_page_text_read",False),("characters",True),("pdf_page_1based",2),("utf8_sha256","0"*64),("unknown",True)):
                newsource={**source,"official_documents":[{**doc,"read_pages":[{**page,key:bad}]}]}
                yield check("invalid retained original page evidence " + key,web_frame(binding=persist(newsource)),field,1)
            repeated={**source,"official_documents":[{**doc,"read_pages":[page,page]}]}
            yield check("ambiguous duplicate original page receipt",web_frame(binding=persist(repeated)),field,1)
            pin=persist()
            yield check("web source row unknown wrapper stays live",{"native_clean_blind_derivation":pin,"unknown":[web]},field,1)
            source_file.write_bytes(source_file.read_bytes()+b" ")
            yield check("web source original receipt byte drift",web_frame(binding=pin),field,1)
            pin=persist();source_file.unlink()
            yield check("web source original receipt missing",web_frame(binding=pin),field,1)
            pin=persist();actual=source_file.with_name("actual.json");source_file.rename(actual);source_file.symlink_to(actual.name)
            yield check("web source original receipt symlink",web_frame(binding=pin),field,1)
            source_file.unlink();actual.rename(source_file)
            actual=pdf_file.with_name("actual.pdf");pdf_file.rename(actual);pdf_file.symlink_to(actual.name)
            yield check("web source original PDF symlink",web_frame(binding=pin),field,1)
            pdf_file.unlink();actual.rename(pdf_file)
            log.write_text(json.dumps(web_frame(binding=pin)));before=log.read_bytes();_G.scan(rel)
            yield "official reader identity joins preserve original ledger bytes",before==log.read_bytes(),str(len(before))
        finally:
            _G.PROJECT_ROOT=original_root


def captured_record_role_probes():
    """Exercise capture roles independently of process/reading truth."""
    rel="docs/capability/answer/cases/example/retrieval_log.json"
    actor="/"+"root"+"/declared_observer"
    original_root=_G.PROJECT_ROOT
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);_G.PROJECT_ROOT=root
        log=root/rel;log.parent.mkdir(parents=True)
        source_rel="logs/capability/answer/example/record.json";source=root/source_rel;source.parent.mkdir(parents=True)
        def reference(value):
            raw=json.dumps(value,ensure_ascii=False,indent=2).encode();source.write_bytes(raw)
            return {"path":source_rel,"sha256":hashlib.sha256(raw).hexdigest(),"full_record":value}
        def check(name,document,expected):
            log.write_text(json.dumps(document,indent=2));hits=_G.scan(rel)
            count=sum(value==HIT for _line,value in hits)
            return name,count==expected,f"expected target={expected}, hits={hits!r}"
        def frame(extra):
            answer=log.with_name("01_spectra_answer.md");answer.write_bytes(b"Bound answer bytes.\n")
            body_raw=(json.dumps({"chunkId":"one","collection":"example","char_len":4,"verbatim":"read",
                                  "normalization":"none","sha256":hashlib.sha256(b"read").hexdigest()})+"\n").encode()
            log.with_name("retrieval_log_bodies.jsonl").write_bytes(body_raw)
            return {"schema_version":2,"provenance":{"generated_at":"2026-01-01T00:00:00Z",
                    "generated_by":"board_write_retrieval_log.py 1.1.1","answer_ref":answer.name,
                    "answer_sha256":hashlib.sha256(answer.read_bytes()).hexdigest(),
                    "answer_sealed_at":"2026-01-01T00:01:00Z","answer_hash_normalization":"none (raw file bytes)"},
                    "full_chunk_reads":{"note":"Writer observation.","bodies_ref":"retrieval_log_bodies.jsonl",
                    "bodies_sha256":hashlib.sha256(body_raw).hexdigest(),"n_records":1,"n_bodies":1,"n_missing":0,
                    "records":[{"chunkId":"one","collection":"example","char_len":4,"preserved":True}]},**extra}
        try:
            for value in ({"command":HIT},{"created_at":"2026-01-01T00:00:00Z","status":"ACTIVE","command":HIT},
                          {"completed_at":"2026-01-01T00:00:00Z","status":"complete","current_config":{"command":HIT}}):
                yield check("bound config is not a historical capture "+str(len(value)),{"capture":reference(value)},1)
            observation={"completed_at":"2026-01-01T00:00:00Z","actual_native_execution_identity":actor,
                         "body_ledger":[{"chunkId":"one","body_sha256":"a"*64,"chars":4}],"note":HIT}
            yield check("bound completed body observation retains its original location",{"capture":reference(observation)},0)
            for key,item in (("current_config",{"command":HIT}),("command",HIT),("future_instructions",HIT),
                             ("current_command",HIT),("working_dir",HIT),("workdir",HIT),("active_argv",HIT),("future_command",HIT),
                             ("currentCommand",HIT),("workingDir",HIT),("ACTIVEArgv",HIT),("commandLine",HIT),
                             ("current-command",HIT),("current.command",HIT),("CURRENTCOMMAND",HIT),("currentcommand",HIT),
                             ("args",HIT),("arguments",HIT),("parameters",HIT),("executable",HIT),("shell",HIT)):
                yield check("source capture cannot absorb active source "+key,{"capture":reference({**observation,key:item})},2)
            yield check("capture current ancestor remains live",{"current_config":{"capture":reference(observation)}},1)
            good=reference(observation);source.write_bytes(source.read_bytes()+b" ")
            yield check("capture original byte drift remains live",{"capture":good},1)
            yield check("capture unrelated current sibling remains live",{"capture":reference(observation),"command":HIT},1)
            process={"argv":[HIT],"executed_at":"2026-01-01T00:00:00Z","returncode":1,"stdout":"","stderr":""}
            for field in ("CURRENTCOMMAND","currentcommand","currentCommand","currentConfig","args","arguments","parameters","executable","shell"):
                yield check("completed process cannot hide in active execution alias "+field,{field:process},1)
            manifest={"completed_at":"2026-01-01T00:00:00Z","question_sha256":"a"*64,"probes_sha256":"b"*64,
                      "probes":HIT,"question_file":HIT,"service":"http://127.0.0.1:1234","driver_hashes":{"driver.py":"c"*64},
                      "probe_count":1,"fetched_count":2,"missing_count":0,"gpu_receipt_count":1,
                      "neo4j_preflight":"preflight.json","toc_sweep":"toc.json","toc_scope":["38.321"],"note":"Completed observation."}
            yield check("completed manifest captured from its original",{"capture":reference(manifest)},0)
            yield check("verified writer completed manifest input coordinates",frame({"run":manifest}),0)
            yield check("completed manifest has no role outside a capture frame",{"unknown":manifest},2)
            for field,bad in (("completed_at","2026-99-01T00:00:00Z"),("probe_count",True),("driver_hashes",{"currentCommand":HIT}),
                              ("question_sha256",False),("service","not a URL"),("toc_scope",[False]),("extra",HIT)):
                yield check("invalid completed manifest "+field,frame({"run":{**manifest,field:bad}}),3 if field=="extra" else 3 if field=="driver_hashes" else 2)
            yield check("completed manifest under active parent",frame({"currentCommand":{"run":manifest}}),2)
            pin={"path":"observed.txt","bytes":0,"sha256":hashlib.sha256(b"").hexdigest()}
            stage={"name":"check","phase":"preseal","argv":[HIT],"started_at":"2026-01-01T00:00:00Z","cwd":HIT,
                   "timeout_seconds":10,"timed_out":False,"actual_process_exit_code":0,"exception":None,
                   "completed_at":"2026-01-01T00:00:01Z","elapsed_seconds":1.0,"stdout":pin,"stderr":pin,"exit_code":0,
                   "advisory_and_unknown_lines":[],"log_before":pin,"log_after":pin,"immutable_inputs_after":{}}
            finalizer={"schema":"spectra_unchanged_cli_finalization_v1","started_at":"2026-01-01T00:00:00Z","runner":pin,
                       "python":"python3","case_dir":"docs/capability/answer/cases/example","status":"all_commands_exit0_and_answer_bytes_sealed",
                       "immutable_inputs":{},"initial_log":pin,"planned_commands":[{"name":"check","phase":"preseal","argv":[HIT]}],
                       "stages":[stage],"first_failure":None,"integrity_failures":[],"seal_attempted":True,"review_receipts":[],
                       "semantic_review_status":"Separate review","hash_scope":"Raw bytes","final_log":pin,
                       "final_answer_binding_matches_bytes":True,"completed_at":"2026-01-01T00:00:02Z"}
            yield check("closed completed finalizer retains captured old commands",{"capture":reference(finalizer)},0)
            for literal in ("1e999","-1e999","9.9e999"):
                ref=reference(finalizer)
                raw=source.read_text().replace('"elapsed_seconds": 1.0','"elapsed_seconds": '+literal)
                source.write_text(raw);ref["sha256"]=hashlib.sha256(raw.encode()).hexdigest()
                text=json.dumps({"capture":ref}).replace('"elapsed_seconds": 1.0','"elapsed_seconds": '+literal)
                log.write_text(text);hits=_G.scan(rel)
                yield "nonfinite JSON exponent cannot declare a completed capture "+literal,len(hits)==3,repr(hits)
            yield check("completed finalizer optional scope outcome",{"capture":reference({**finalizer,"stages":[{**stage,"log_change_within_expected_scope":True}]})},0)
            for label,bad in (("active",{**finalizer,"status":"running"}),
                              ("unknown status",{**finalizer,"status":"all_commands_planned"}),
                              ("unknown command",{**finalizer,"currentCommand":HIT}),
                              ("future stage",{**finalizer,"stages":[{**stage,"future_command":HIT}]}),
                              ("nested config",{**finalizer,"immutable_inputs":{"current_config":{"command":HIT}}}),
                              ("bool exit",{**finalizer,"stages":[{**stage,"exit_code":True}]}),
                              ("invalid time",{**finalizer,"stages":[{**stage,"completed_at":"2026-02-30T00:00:00Z"}]})):
                expected=4 if label in {"unknown command","future stage","nested config"} else 3
                yield check("closed finalizer rejects "+label,{"capture":reference(bad)},expected)
            ref=reference(finalizer)
            view={"receipt_ref":ref["path"],"receipt_sha256":ref["sha256"],"actual_status":finalizer["status"],
                  "stages":[{"argv":[HIT],"cwd":HIT,"exit_code":0}]}
            yield check("byte-bound completed finalizer stage projection",{"summary":view},0)
            yield check("changed stage projection stays live",{"summary":{**view,"stages":[{"argv":[HIT],"cwd":HIT,"exit_code":1}]}},2)
            yield check("projection unknown sibling stays live",{"summary":{**view,"command":HIT}},3)
            yield check("projection future parent stays live",{"future_execution":{"summary":view}},2)
            stream_raw=HIT.encode()
            stream_pin={"path":"logs/capability/answer/example/pruned-stdout.txt","bytes":len(stream_raw),
                        "sha256":hashlib.sha256(stream_raw).hexdigest()}
            stream_finalizer={**finalizer,"stages":[{**stage,"stdout":stream_pin}]}
            ref=reference(stream_finalizer);binding={key:value for key,value in ref.items() if key!="full_record"}
            inline={**stream_finalizer,"stages":[{**stream_finalizer["stages"][0],"stdout":{**stream_pin,"full_text":HIT}}]}
            yield check("bound finalizer inline stream survives output pruning",{"binding":binding,"record":inline},0)
            for label,pin_change,expected in (("bytes",{"bytes":True},4),("digest",{"sha256":"0"*64},4),
                                               ("content",{"full_text":"changed output"},3),
                                               ("unknown",{"command":HIT},5)):
                changed={**inline,"stages":[{**inline["stages"][0],"stdout":{**inline["stages"][0]["stdout"],**pin_change}}]}
                yield check("inline finalizer stream rejects "+label,{"binding":binding,"record":changed},expected)
            yield check("inline finalizer stream under current parent stays live",{"binding":binding,"current_config":{"record":inline}},4)
            yield check("inline finalizer preserves a current sibling",{"binding":binding,"record":inline,"command":HIT},1)
            source.unlink()
            yield check("inline stream cannot replace its missing completed receipt",{"binding":binding,"record":inline},4)
            for field in ("artifacts","previous_generation","previous_generated_files"):
                row={"name":"answer.md","sha256":hashlib.sha256(HIT.encode()).hexdigest(),"raw_utf8":HIT}
                event={"at":"2026-01-01T00:00:00Z","reason":"Retained prior generation.",field:[row]}
                yield check("regeneration preserves raw original "+field,{"regeneration":event},0)
                yield check("regeneration keeps unknown command "+field,{"regeneration":{**event,"command":HIT}},2)
                yield check("regeneration keeps future ancestor "+field,{"future_execution":{"regeneration":event}},1)
                yield check("regeneration bad digest "+field,{"regeneration":{**event,field:[{**row,"sha256":"0"*64}]}},1)
                yield check("regeneration unknown original field "+field,{"regeneration":{**event,field:[{**row,"extra":HIT}]}},2)
            doc=frame({"reader":actor,"actual_native_execution_identity":actor})
            log.write_text(json.dumps(doc));yield "writer frame declares actor roles without certifying reads",_G.scan(rel)==[],repr(_G.scan(rel))
            native_address={"task_path":actor,"authority":"native NEW_TASK envelope and collaboration.list_agents observation",
                            "role":"Native reviewer","model_identity":"Not exposed"}
            for label,extra,expected in (("closed native address",{"actual_native_identity":native_address},0),
                ("untyped address",{"unknown":native_address},1),("file identity",{"file_identity":native_address},1),
                ("unknown command",{"actual_native_identity":{**native_address,"command":actor}},2),
                ("current address",{"current_config":{"actual_native_identity":native_address}},1)):
                log.write_text(json.dumps(frame(extra)));hits=_G.scan(rel)
                yield "writer task-path role "+label,len(hits)==expected,repr(hits)
            for key,item in (("command",[actor]),("cwd",actor),("future_receipt",{"reader":actor}),
                             ("current_config",{"reader":actor}),("currentCommand",{"reader":actor}),
                             ("workingDir",{"reader":actor}),("activeArgv",{"reader":actor}),
                             ("file_identity",actor),("filepath_identity",actor),("path_identity",actor),
                             ("working_directory_identity",actor),("argv_identity",actor),("environment_identity",actor)):
                log.write_text(json.dumps(frame({key:item})));hits=_G.scan(rel)
                yield "writer frame preserves active native-looking "+key,len(hits)==1,repr(hits)
            for field,item in (("answer_sha256","0"*64),("generated_at","2026-99-99T00:00:00Z"),
                               ("generated_by","unrelated_writer 1.1.1"),("answer_hash_normalization","normalized")):
                doc=frame({"reader":actor});doc["provenance"][field]=item;log.write_text(json.dumps(doc));hits=_G.scan(rel)
                yield "writer capture invalid provenance "+field,len(hits)==1,repr(hits)
            for field,item in (("n_records",True),("n_records",2),("n_bodies",0),("bodies_sha256","0"*64),
                               ("bodies_ref","../other.jsonl")):
                doc=frame({"reader":actor});doc["full_chunk_reads"][field]=item;log.write_text(json.dumps(doc));hits=_G.scan(rel)
                yield "writer capture invalid bodies "+field,len(hits)==1,repr(hits)
            for label,change in (("CID",{"chunkId":"other"}),("Unicode count",{"char_len":5}),
                                 ("digest",{"sha256":"0"*64}),("normalization",{"normalization":"trimmed"}),
                                 ("bool count",{"char_len":True}),("unknown command",{"command":HIT})):
                doc=frame({"reader":actor});side=log.with_name("retrieval_log_bodies.jsonl")
                row=json.loads(side.read_text());row.update(change);raw=(json.dumps(row)+"\n").encode();side.write_bytes(raw)
                doc["full_chunk_reads"]["bodies_sha256"]=hashlib.sha256(raw).hexdigest();log.write_text(json.dumps(doc));hits=_G.scan(rel)
                yield "writer codec rejects "+label,len(hits)==1,repr(hits)
            doc=frame({"reader":actor});doc["provenance"]["answer_sealed_at"]="2025-01-01T00:00:00Z";log.write_text(json.dumps(doc))
            yield "writer seal cannot precede generation",len(_G.scan(rel))==1,repr(_G.scan(rel))
            def artifact(name,raw):
                local="logs/capability/answer/example/"+name;target=root/local;target.write_bytes(raw)
                return {"path":"/"+"home/test/workspace/spectra/"+local,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
            def homes(name,document,expected):
                log.write_text(json.dumps(document));hits=_G.scan(rel);n=sum(hit.startswith("/"+"home/") for _,hit in hits)
                return name,n==expected,f"expected home={expected}, hits={hits!r}"
            q=artifact("question.md",b"Question.");candidate=artifact("candidate.md",b"Candidate.");report=artifact("review.md",b"Review.\n")
            review={"schema_version":1,"review_kind":"Actual source-based refutation.","native_execution_identity":{
                    "canonical_agent_name":actor,"identity_source":"Native task","provider_run_id":None,"provider_model_id":None,"unavailable_fields_reason":"Not exposed"},
                    "question_path":q["path"],"question_sha256":q["sha256"],"reviewed_candidate_path":candidate["path"],
                    "reviewed_candidate_sha256":candidate["sha256"],"reviewed_candidate_bytes":candidate["bytes"],"candidate_unchanged_at_receipt":True,
                    "review_report_path":report["path"],"review_report_sha256":report["sha256"],"full_response":"Review.\n","findings":[],
                    "source_files":[{**q,"read_scope":"Whole original input"}],"reopened_body_bindings":[],"independence_disclosure":"Actual scope",
                    "audit_gate_used_as_verdict":False,"mutations":"Only own report","completed_at_utc":"2026-01-01T00:00:00Z"}
            yield homes("closed completed review source coordinates",frame({"review":review}),0)
            missing={**review,"source_files":[{**q,"path":q["path"]+".pruned","read_scope":"Original input before deduplication"}]}
            yield homes("original review locator survives later source pruning",frame({"review":missing}),0)
            for field,bad in (("schema_version",True),("completed_at_utc","2026-02-30T00:00:00Z"),("review_report_sha256","0"*64),
                              ("reviewed_candidate_bytes",True),("candidate_unchanged_at_receipt",1),("source_files",[{**q,"bytes":True,"read_scope":"Whole"}]),
                              ("native_execution_identity",{"canonical_agent_name":actor}),("currentCommand",HIT)):
                yield homes("review rejects malformed "+field,frame({"review":{**review,field:bad}}),5 if field=="currentCommand" else 4)
            yield homes("review under future parent stays live",frame({"future_execution":{"review":review}}),4)
            for name in ("question.md","candidate.md","review.md"):
                (source.parent/name).unlink()
            yield homes("completed review coordinates survive input and report pruning",frame({"review":review}),0)
            yield homes("pruned review still requires its response hash",frame({"review":{**review,"full_response":"Changed report"}}),4)
            yield homes("pruned review needs a writer capture frame",{"review":review},4)
            yield homes("pruned review keeps current parent live",frame({"current_config":{"review":review}}),4)
            yield homes("pruned review keeps an unknown command live",frame({"review":{**review,"currentCommand":HIT}}),5)
            yield homes("pruned review preserves a current sibling",frame({"review":review,"command":HIT}),1)
            yield homes("pruned review rejects noncanonical input coordinates",frame({"review":{**review,"question_path":q["path"]+"/../question.md"}}),4)
            page=artifact("page.txt",b"Complete page.\n")
            http={"schema":"spectra_actual_http_source_acquisition_v1","started_at":"2026-01-01T00:00:00Z","completed_at":"2026-01-01T00:00:01Z",
                  "elapsed_seconds":1.0,"requested_url":"https://example.test/spec.pdf","final_url":"https://example.test/spec.pdf","method":"GET",
                  "http_status":200,"response_headers":{},"body_bytes":page["bytes"],"body_sha256":page["sha256"],"reader":actor,"purpose":"Source read","body":page}
            http_pin=artifact("http.json",json.dumps(http).encode())
            official={"schema":"spectra_official_source_bounded_verification_v1","verification_completed_at":"2026-01-01T00:00:02Z","reader":actor,
                      "source_url":http["requested_url"],"source_identity":"Official specification","source_pdf":page,"http_receipt":http_pin,
                      "web_tool_receipt":page,"section":"1","printed_page":1,"physical_pdf_page":1,"zero_based_pdf_page":0,"full_page_text":page,
                      "full_page_read_characters":15,"full_page_read_method":"Full extracted page.","full_page_visual":page,"paragraph_file":page,
                      "paragraph_extraction":"Whole paragraph.","paragraph_full_text":"Complete page.\n","verified_proposition":"Observed statement",
                      "scope":"Bounded source","bounded_context_observation":"Page context","existing_ledger_changed":False,"live_case_changed":False}
            yield homes("closed official source observation preserves original artifact coordinates",frame({"source":official}),0)
            old_pdf={**page,"path":page["path"]+".pruned.pdf"}
            old_http={**http,"body":old_pdf};old_http_pin=artifact("old-http.json",json.dumps(old_http).encode())
            yield homes("bound HTTP observation retains a later-pruned PDF coordinate",frame({"source":{**official,"source_pdf":old_pdf,"http_receipt":old_http_pin}}),0)
            yield homes("official source under current config stays live",frame({"current_config":{"source":official}}),6)
            for field,bad in (("verification_completed_at","2025-01-01T00:00:00Z"),("physical_pdf_page",True),
                              ("full_page_read_characters",14),("paragraph_full_text","Changed"),("currentCommand",HIT),
                              ("source_pdf",{**page,"sha256":"0"*64})):
                yield homes("official source rejects malformed "+field,frame({"source":{**official,field:bad}}),7 if field=="currentCommand" else 6)
            (source.parent/"page.txt").unlink()
            yield homes("bound source coordinates survive extracted output pruning",frame({"source":official}),0)
            yield homes("pruned source keeps a current ancestor live",frame({"current_config":{"source":official}}),6)
            yield homes("pruned source keeps an unknown command live",frame({"source":{**official,"command":HIT}}),7)
            yield homes("pruned source requires its inline paragraph digest",frame({"source":{**official,"paragraph_full_text":"Changed"}}),6)
            yield homes("pruned source requires its original HTTP join",frame({"source":{**official,"source_pdf":{**page,"sha256":"0"*64}}}),6)
            yield homes("pruned source cannot replace a missing HTTP receipt",frame({"source":{**official,"http_receipt":{**http_pin,"path":http_pin["path"]+".missing"}}}),6)
            for field,bad in (("bytes",True),("sha256",False),("path",page["path"]+"/../page.txt")):
                yield homes("pruned source rejects malformed artifact "+field,frame({"source":{**official,"full_page_visual":{**page,field:bad}}}),6)
            code="def run():\n    return 1\n";code_file="/"+"home/test/workspace/spectra/scripts/capability/answer/answer_pipeline/driver.py"
            function={"file":code_file,"raw_utf8":code,"source_sha256":hashlib.sha256(code.encode()).hexdigest()}
            capture={"at":"2026-01-01T00:00:00Z","actor":actor,"executed_adapter_sha256":"a"*64,"functions":{"driver.run":function}}
            yield homes("historical function file binds original source AST and digest",frame({"runtime_observation":capture}),0)
            details={"registry_contracts":{"example":{"key":"encoder","provider":"local","model":"example/model","dim":16,"max_tokens":128,"revision":"abc"}},
                "health_after":{"provider":"local","model":"example/model","revision":"abc","device":"cuda:0","dim":16,"normalization":True},
                "embedding_count":1,"probe_count":1,"actual_hit_count":1,"query_sha_matches":True,
                "first_query_sha_check":{"observed_result":False,"tool_chunk_id":"original-tool","comparison":"Scalar/list representation","actual_shape":"list","effect":"Original discrepancy retained"},
                "embedding_receipt_checks":[{"probe":"one","expected_query_sha256":"a"*64,"actual_query_sha256":["a"*64],"matches":True,
                    "local_cuda_model_dim_norm":True,"norm":1.0,"vector_sha256":"b"*64}]}
            yield homes("completed function observation with closed embedding telemetry",frame({"runtime_observation":{**capture,**details}}),0)
            for label,bad in (("partial telemetry",{"embedding_count":1}),("bool count",{**details,"embedding_count":True}),
                              ("unknown command",{**details,"currentCommand":HIT}),
                              ("malformed receipt",{**details,"embedding_receipt_checks":[{**details["embedding_receipt_checks"][0],"actual_query_sha256":True}]}),
                              ("registry command",{**details,"registry_contracts":{"example":{**details["registry_contracts"]["example"],"currentCommand":HIT}}})):
                yield homes("function telemetry rejects "+label,frame({"runtime_observation":{**capture,**bad}}),2 if label in {"unknown command","registry command"} else 1)
            for label,row in (("digest",{**function,"source_sha256":"0"*64}),("different function",{**function,"raw_utf8":"def other():\n    return 1\n",
                               "source_sha256":hashlib.sha256(b"def other():\n    return 1\n").hexdigest()}),
                              ("current config",{**function,"command":HIT}),("module mismatch",{**function,"file":code_file.replace("driver.py","other.py")}),
                              ("not a definition",{**function,"raw_utf8":"currentCommand = 1\n","source_sha256":hashlib.sha256(b"currentCommand = 1\n").hexdigest()})):
                yield homes("function observation rejects "+label,frame({"runtime_observation":{**capture,"functions":{"driver.run":row}}}),2 if label=="current config" else 1)
            yield homes("function source under current config stays live",frame({"current_config":{"runtime_observation":capture}}),1)
            stream=artifact("stderr.txt",HIT.encode());empty=artifact("stdout.txt",b"")
            record={"argv":["python3","helper.py"],"started_utc":"2026-01-01T00:00:00Z","completed_utc":"2026-01-01T00:00:01Z",
                    "elapsed_seconds":1.0,"exit_code":1,"stdout":{**empty,"path":"logs/capability/answer/example/stdout.txt"},
                    "stderr":{**stream,"path":"logs/capability/answer/example/stderr.txt"}}
            def stream_capture(record=record):
                ref=reference(record);return {"receipt":{k:v for k,v in ref.items() if k!="full_record"},"record":record,"stdout_full":"","stderr_full":HIT}
            yield homes("byte-bound failed process full stream aliases",{"failure":stream_capture()},0)
            yield homes("failed process bool exit remains live",{"failure":stream_capture({**record,"exit_code":True})},1)
            yield homes("failed stream literal drift remains live",{"failure":{**stream_capture(),"stderr_full":HIT+"/changed"}},1)
            yield homes("failed process unknown command remains live",{"failure":{**stream_capture(),"command":HIT}},2)
            yield homes("failed stream current parent remains live",{"current_config":{"failure":stream_capture()}},1)
            event={"tool":"collaboration.list_agents","arguments":{},"purpose":"Inspect running agents","unexpected_result":"Returned a status message",
                   "exposed_agent":actor,"full_exposed_message_verbatim":HIT,"file_opened":False,"observation_boundary":"Tool output only"}
            exposure_record={"schema":"native-review-exposure-receipt-v1","recorded_at_utc":"2026-01-01T00:00:00Z","native_task_identity":actor,"event":event}
            ref=reference(exposure_record);exposure={"binding":{k:v for k,v in ref.items() if k!="full_record"},"record":exposure_record}
            yield homes("bound native tool output is a literal original message",{"exposure":exposure},0)
            yield homes("changed native tool output is not the bound source",{"exposure":{**exposure,"record":{**exposure_record,"event":{**event,"full_exposed_message_verbatim":HIT+"/changed"}}}},1)
            yield homes("native tool output current parent stays live",{"currentCommand":{"exposure":exposure}},1)
            failed_script=artifact("failed.py",b"raise KeyError('text')\n")
            error_record={"observed_at":"2026-01-01T00:00:00Z","operation":"python3 helper.py","exit_code":1,"stderr":HIT,
                          "failed_script":{"path":"logs/capability/answer/example/failed.py","sha256":failed_script["sha256"]},
                          "mutation_scope":"No changes","cause":"KeyError","correction":"Use the actual field"}
            def error_capture(value=error_record):
                ref=reference(value);return {"ref":ref["path"],"sha256":ref["sha256"],"record":value}
            yield homes("byte-bound original failed operation stderr",{"failure":error_capture()},0)
            yield homes("failed operation bool exit stays live",{"failure":error_capture({**error_record,"exit_code":True})},1)
            yield homes("failed operation unknown command stays live",{"failure":error_capture({**error_record,"currentCommand":HIT})},2)
            yield homes("failed operation invalid observation time stays live",{"failure":error_capture({**error_record,"observed_at":"2026-99-01T00:00:00Z"})},1)
            pruned_capture=error_capture()
            raw=(json.dumps(error_record,ensure_ascii=False,indent=2)+"\n").encode()
            pruned_capture["sha256"]=hashlib.sha256(raw).hexdigest()
            source.write_bytes(raw);source.unlink();(source.parent/"failed.py").unlink()
            yield homes("failed operation binds inline original after receipt and script pruning",frame({"failure":pruned_capture}),0)
            yield homes("pruned failure requires its capture frame",{"failure":pruned_capture},1)
            yield homes("pruned failure keeps active parent live",frame({"current_config":{"failure":pruned_capture}}),1)
            yield homes("pruned failure preserves a current sibling",frame({"failure":pruned_capture,"command":HIT}),1)
            yield homes("pruned failure rejects changed original SHA",frame({"failure":{**pruned_capture,"sha256":"0"*64}}),1)
            yield homes("pruned failure rejects changed parsed original",frame({"failure":{**pruned_capture,"record":{**error_record,"cause":"Changed"}}}),1)
            bad_record={**error_record,"currentCommand":HIT}
            bad_raw=(json.dumps(bad_record,ensure_ascii=False,indent=2)+"\n").encode()
            yield homes("pruned failure rejects an unknown original command",frame({"failure":{**pruned_capture,"record":bad_record,"sha256":hashlib.sha256(bad_raw).hexdigest()}}),2)
            source.write_bytes(b"changed current receipt")
            yield homes("pruned failure cannot replace conflicting current source bytes",frame({"failure":pruned_capture}),1)
            source.unlink()
            original_path="/"+"home/test/workspace/spectra/"+str(Path(rel).with_name("01_spectra_answer_audit_trail.md"))
            recovered=artifact("recovered.md",b"Original failed trail bytes.\n")
            recovery_record={"actual_recovered_utc":"2026-01-01T00:00:00Z","scope":"Recovered now; original capture time is separate.",
                "recovered_path":"logs/capability/answer/example/recovered.md","recovered_sha256":recovered["sha256"],"bytes":recovered["bytes"],
                "original_actual_receipt":"logs/capability/answer/example/original_failure.json",
                "actual_original_record":{"path":original_path,"bytes":recovered["bytes"],"sha256":recovered["sha256"]},
                "exact_original_hash_and_size_match":True,"ledger_snapshot":"logs/capability/answer/example/ledger.json"}
            def recovery_capture(value=recovery_record):
                ref=reference(value);return {"receipt_binding":{k:v for k,v in ref.items() if k!="full_record"},
                    "full_receipt":value,"full_failed_trail_binding":{**recovered,"path":"logs/capability/answer/example/recovered.md"}}
            yield homes("byte-bound recovered failed artifact retains original coordinate",{"recovery":recovery_capture()},0)
            for field,bad in (("actual_recovered_utc","2026-99-01T00:00:00Z"),("bytes",True),("exact_original_hash_and_size_match",False),
                              ("actual_original_record",{**recovery_record["actual_original_record"],"sha256":"0"*64}),("currentCommand",HIT)):
                yield homes("recovery rejects malformed "+field,{"recovery":recovery_capture({**recovery_record,field:bad})},2 if field=="currentCommand" else 1)
            yield homes("recovery current parent stays live",{"current_config":{"recovery":recovery_capture()}},1)
            log_path="/"+"home/test/workspace/spectra/"+rel
            inventory={"native_agent":actor,"current_log":log_path,"log_sha256":"a"*64,"probe_record_count":1,"hit_lists":[],
                       "all_unique_hit_ids":[],"rank1_unaccounted":[],"unaccounted":[],"audit_fetched_ids_before":[],"audit_retrieval_chunk_ids":[]}
            inv=artifact("inventory.json",json.dumps(inventory).encode())
            inventory_record={"schema":"spectra_native_catalog_hit_consumption_v1","canonical_native_agent_execution_identity":actor,
                "identity_basis":"Native task","completed_at":"2026-01-01T00:00:00Z","role":"Completed catalog consumption","allowed_scope":"Raw sources",
                "question_input":q,"current_log_at_inventory":{"path":log_path,"sha256":"a"*64},
                "inventory":{**inv,"path":"logs/capability/answer/example/inventory.json"},"fetch_spec":{},"fullbody_array":{},"raw_fetch_receipts":{},
                "source_counts":{},"source_consumption_ledger":[],"source_version_scope":"Observed editions","integration":"Source work","limitations":"Actual scope"}
            # Only the historical self-log coordinate is selected by this join;
            # unrelated absolute input slots deliberately retain their checks.
            inventory_record["question_input"]={}
            yield homes("bound inventory records its earlier log coordinate",frame({"receipt":inventory_record}),0)
            for field,bad in (("completed_at","2026-99-01T00:00:00Z"),("canonical_native_agent_execution_identity","/"+"root/other"),
                              ("current_log_at_inventory",{"path":log_path,"sha256":"0"*64}),("currentCommand",HIT)):
                yield homes("inventory join rejects "+field,frame({"receipt":{**inventory_record,field:bad}}),2 if field=="currentCommand" else 1)
            yield homes("inventory under active parent stays live",frame({"current_config":{"receipt":inventory_record}}),1)
            def natives(name,extra,expected):
                doc=frame(extra);log.write_text(json.dumps(doc));hits=_G.scan(rel)
                n=sum(hit.startswith("/"+"root/") for _,hit in hits)
                return name,n==expected,f"expected native={expected}, hits={hits!r}"
            communications=[("recovery",{"event":"followup_task id not found","recovery":f"Actual fresh native reviewer spawned fork_turns=none as {actor}; exact input supplied."}),
                ("remedy",{"at_phase":"after intake","operation":"collaboration.followup_task target","actual_error":"agent id not found",
                           "remedy":f"actual fresh fork_none {actor} with only original inputs; full response retained"}),
                ("fallback",{"attempted_at_utc":"2026-01-01T00:00:00Z","interface":"collaboration.spawn_agent","requested_task_name":"reader",
                              "requested_fork_turns":"none","actual_result":"collab spawn failed: agent thread limit reached","created_reviewer_identity":None,
                              "fallback":f"Actual separate existing native agent {actor} will receive a read-only task."}),
                ("actual_fallback",{"recorded_utc":"2026-01-01T00:00:00Z","source_only_delegation_attempts":[{"tool":"collaboration.followup_task","target":"reader","actual_error":"not found"}],
                                     "actual_fallback":f"Parent successfully dispatched existing {actor} as source-only collector."}),
                ("actual_operation",{"at":"2026-01-01T00:00:00Z","actual_operation":f"collaboration.followup_task {actor}","actual_response":"agent id not found","effect":"No mutation"})]
            for field,record in communications:
                yield natives("native address in captured collaboration "+field,{"event":record},0)
                yield natives("collaboration current parent "+field,{"currentCommand":{"event":record}},1)
                yield natives("collaboration unknown command sibling "+field,{"event":{**record,"command":actor}},2)
                yield natives("collaboration rejects filesystem suffix "+field,{"event":{**record,field:record[field].replace(actor,actor+"/file.py")}},1)
            for label,text in (("English header",f"# Review\n\nExecution identity: `{actor}`. Attribution only."),
                               ("reviewer",f"Actual native reviewer identity: `{actor}`."),
                               ("Korean",f"실제 native reviewer는 `{actor}`입니다."),
                               ("derivation",f"This is a source-only derivation by native agent `{actor}`."),
                               ("child",f"24 current full reads by the actual native child `{actor}`, as observed.")):
                doc=frame({"full_response":text});log.write_text(json.dumps(doc));hits=_G.scan(rel)
                yield "writer response attribution "+label,len(hits)==0,repr(hits)
            for label,text in (("filename",f"Reviewer: `{actor}/file.py`"),("instruction",f"Reviewer: `{actor}`를 실행"),
                               ("command",f"Run `{actor}`"),("fenced",f"```text\nReviewer: `{actor}`\n```"),
                               ("shorter closing fence",f"````text\n```\nReviewer: `{actor}`\n````"),
                               ("closing fence with info",f"```text\n```still-code\nReviewer: `{actor}`\n```"),
                               ("blockquote",f"> Reviewer: `{actor}`"),("HTML",f"<pre>Reviewer: `{actor}`</pre>"),
                               ("directory role",f"Reviewer: `{actor}` is used as a directory."),
                               ("Korean path role",f"Reviewer: `{actor}`는 파일 경로이다."),
                               ("path concatenation",f"Reviewer: `{actor}`/file.py"),
                               ("quoted",f'"Reviewer: `{actor}`"'),("imperative",f"Run separate native `{actor}`")):
                doc=frame({"full_response":text});log.write_text(json.dumps(doc));hits=_G.scan(rel)
                yield "writer response retains "+label,len(hits)==1,repr(hits)
            text=f"```text\n~~~\n```\nReviewer: `{actor}`"
            doc=frame({"full_response":text});log.write_text(json.dumps(doc));hits=_G.scan(rel)
            yield "writer response resumes after real closing fence despite literal other-kind marker",hits==[],repr(hits)
            for label,extra in (("unknown",{"unknown":f"Reviewer: `{actor}`"}),
                                ("current parent",{"current_config":{"full_response":f"Reviewer: `{actor}`"}}),
                                ("future parent",{"future_response":{"full_response":f"Reviewer: `{actor}`"}}),
                                ("command parent",{"command":{"full_response":f"Reviewer: `{actor}`"}})):
                doc=frame(extra);log.write_text(json.dumps(doc));hits=_G.scan(rel)
                yield "writer response attribution preserves "+label,len(hits)==1,repr(hits)
            doc=frame({"full_response":f"Reviewer: `{actor}`. Run {HIT}"});log.write_text(json.dumps(doc));hits=_G.scan(rel)
            yield "writer response token grants no role to its neighboring host path",len(hits)==1 and hits[0][1]==HIT,repr(hits)
            md=log.with_name("trail.md");mdrel=str(md.relative_to(root));log.unlink()
            def author(name,text,expected):
                md.write_text(text);hits=_G.scan(mdrel)
                return name,len(hits)==expected,repr(hits)
            yield author("H1 author attribution is a declared identity",f"# Report\n\n작성 주체: `{actor}`. Attribution only.\n",0)
            yield author("H1 standalone author attribution",f"# Report\n\n작성 주체: `{actor}`\n",0)
            for label,text in (("file extension",f"# Report\n\n작성 주체: `{actor}/file.py`를 실행\n"),
                               ("inline instruction",f"# Report\n\n작성 주체: `{actor}`를 실행\n"),
                               ("fenced",f"# Report\n\n```text\n작성 주체: `{actor}`\n```\n"),
                               ("blockquote",f"# Report\n\n> 작성 주체: `{actor}`\n"),
                               ("later paragraph",f"# Report\n\nBody text.\n\n작성 주체: `{actor}`\n"),
                               ("HTML",f"# Report\n\n<pre>\n작성 주체: `{actor}`\n</pre>\n"),
                               ("no H1",f"작성 주체: `{actor}`\n")):
                yield author("author metadata rejects "+label,text,1)
            yield author("author metadata retains a neighboring path instruction",f"# Report\n\n작성 주체: `{actor}`. Run {HIT}\n",1)
        finally:
            _G.PROJECT_ROOT=original_root


def input_failure_probes():
    """Unreadable tracked text blocks PASS and permits a repaired retry."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        selected = root / "bad.md"
        (root / "good.md").write_text("Valid text.\n", encoding="utf-8")

        def run(paths):
            output = io.StringIO()
            with patch.object(_G, "PROJECT_ROOT", root), patch.object(_G, "tracked_files", return_value=paths), \
                    patch.object(sys, "argv", ["gate"]), contextlib.redirect_stdout(output):
                code = _G.main()
            return code, output.getvalue()

        for paths in (["bad.md"], ["good.md", "bad.md"]):
            selected.write_bytes(b"invalid\xff")
            before = selected.read_bytes()
            code, output = run(paths)
            yield "invalid UTF8 rejects " + repr(paths), code == 2 and "[ERROR]" in output and "[PASS]" not in output and selected.read_bytes() == before, output
            selected.write_text("Repaired text.\n", encoding="utf-8")
            code, output = run(paths)
            yield "UTF8 repaired retry " + repr(paths), code == 0 and "[PASS]" in output, output
        original = Path.read_bytes

        def fail(path):
            if path == selected:
                raise OSError("synthetic read failure")
            return original(path)

        with patch.object(Path, "read_bytes", fail):
            code, output = run(["good.md", "bad.md"])
        yield "mixed read OSError rejects", code == 2 and "[PASS]" not in output, output
        before = selected.read_bytes()
        try:
            with patch.object(Path, "read_bytes", side_effect=KeyboardInterrupt):
                run(["bad.md"])
        except KeyboardInterrupt:
            interrupted = True
        else:
            interrupted = False
        yield "read interruption preserves bytes", interrupted and selected.read_bytes() == before, str(interrupted)
        code, output = run(["good.md", "bad.md"])
        yield "read failure repaired retry", code == 0 and "[PASS]" in output, output


def main() -> int:
    _initialize()
    ok = 0
    for name, kw, want_code, want_text in CASES:
        with tempfile.TemporaryDirectory() as td:
            root = bed(Path(td), **kw)
            code, out = run_gate(root)
        good = code == want_code and (not want_text or want_text in out)
        ok += good
        print(f"{'✅' if good else '🔴'} {name}")
        print(f"     기대 exit={want_code} 근거={want_text!r} · 실제 exit={code}")
        if not good:
            print("     --- 게이트 출력 ---")
            for ln in out.strip().splitlines():
                print(f"     {ln}")

    role_total = 0
    for name, good, detail in (*actor_role_probes(), *retained_catalog_probes(), *recorded_execution_probes(), *recorded_original_probes(), *nested_body_reader_probes(), *frozen_and_observed_key_probes(), *raw_review_original_probes(), *exact_reader_and_retained_response_probes(), *completed_alias_and_consumption_actor_probes(), *official_reader_join_probes(), *captured_record_role_probes(), *input_failure_probes()):
        role_total += 1
        ok += good
        print(f"{'✅' if good else '🔴'} actor role: {name}")
        if not good:
            print(f"     {detail}")
    total = len(CASES) + role_total
    print(f"\n{ok}/{total} {'✅' if ok == total else '🔴'}")
    print(f"기존 9개 사례의 집계 분류 변경을 되돌린 사본에서 실패했던 사례 번호: {POPULATION_REVERTED_FAIL}")
    print(f"면제 항목은 검사기의 EXEMPT 설정에서 읽었습니다: {GATE.name} · 건수 지정 항목 {EXEMPT_PATH} ({EXEMPT_COUNT}건)")
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
