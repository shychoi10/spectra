#!/usr/bin/env python3
"""미변환 사유를 실제 관측 근거로만 기록하는지 합성 입력으로 확인한다.

파일의 바이트 표지 또는 변환기가 남긴 결과가 있는 경우만 분류해야 한다.
분류 근거가 없는 파일과 읽지 못한 파일은 추정 사유로 기록하지 않는다.
최소 합성 파일로 각 분류, 변환 기록 형식, 경로 기준과 설명의 관측 범위를
대조한다. 자체 점검 실패 시 쓰기 전 중단하고, 원장 게시 실패 시 기존 바이트를
보존하는지도 확인한다.

사용:
    python3 scripts/common/data-integrity/test_record_unconvertible_reasons.py"""

import importlib.util
import io
import json
import os
import contextlib
import hashlib
import sys
import zlib
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

TOOL = Path(__file__).resolve().parent / "record_unconvertible_reasons.py"
CFB = bytes.fromhex("d0cf11e0a1b11ae1")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import axis  # noqa: E402


def load():
    spec = importlib.util.spec_from_file_location("_recorder_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ole(*names: str, pad: int = 512) -> bytes:
    """CFB 머리 + UTF-16LE 스트림 이름. 게이트가 보는 표지만 갖춘 최소 파일."""
    body = b"".join(n.encode("utf-16-le") + b"\x00\x00" for n in names)
    return CFB + body.ljust(pad, b"\x00")


def docx_bytes() -> bytes:
    """`.doc` 이름으로 올라온 OOXML. 변환기의 `is_ooxml` 이 보는 표지만 갖춘 최소 파일."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
    return buf.getvalue()


def uniform_bytes(n: int = 65536) -> bytes:
    """균등분포와 구별되지 않는 결정적 바이트열(SHA-256 카운터). 실행마다 같은 판정을 낸다."""
    return b"".join(hashlib.sha256(i.to_bytes(4, "big")).digest() for i in range(n // 32))


def cases(mod, root: Path) -> list[str]:
    """(만들 파일, 기대 부류) 쌍을 돌며 어긋난 것만 돌려준다."""
    fixtures = [
        ("empty.doc", b"", "빈 파일"),
        ("nasca.doc", b"<## NASCA wrapper ##>" + b"\x00" * 100, "NASCA 바이트 표지"),
        ("tsd.doc", b"%TSD-Header v1" + b"\x00" * 100, "TSD 바이트 표지"),
        # 변환기가 받는 형식은 머리만으로 이유가 되지 않는다. RTF 는 LibreOffice 로,
        # 내용이 OOXML 인 `.doc` 은 이름만 붙여 변환된다. 알 수 없는 머리도 변환기에
        # 보내지므로, 그 실행이 남긴 결과 없이 이유를 적으면 게이트가 조용해진다.
        ("rtf.doc", rb"{\rtf1\ansi hello}", None),
        ("ooxml.doc", docx_bytes(), None),
        ("garbage.doc", b"\x01\x02\x03\x04garbage" + b"\x00" * 100, None),
        ("partialcfb.doc", CFB[:4] + b"\x00" * 300, None),
        ("headonly.doc", CFB + b"\x00" * 300, "CFB 매직·Root Entry 바이트 표지 없음"),
        ("excel.doc", ole("Root Entry", "Workbook"), "WordDocument 바이트 표지 없음"),
        ("sound.doc", ole("Root Entry", "WordDocument", "1Table"), None),
        # 머리 표지 없는 `.docx` 는 변환기가 받지 않는다. 분포가 균등하면 그 관측을 적고,
        # 같은 바이트라도 `.doc` 이면 변환기에 보내지므로 적지 않는다. 텍스트·압축처럼
        # 분포가 치우친 것과 근사가 서지 않는 짧은 것도 적지 않는다.
        ("uniform.docx", uniform_bytes(), "알려진 머리 표지 없음 · 바이트 분포 균등"),
        ("uniform.doc", uniform_bytes(), None),
        ("text.docx", b"plain text body " * 4000, None),
        ("deflate.docx", zlib.compress(b"".join(str(i).encode() for i in range(40000)), 9), None),
        ("short.docx", uniform_bytes(1024), None),
        ("cyclic.docx", bytes(range(256)) * 256, None),
    ]
    bad = []
    # 열 수 없는 파일. 우리가 못 열었다는 사실은 문서의 성질이 아니므로 어느 부류로도
    # 새면 안 된다 — 이 자리가 비어 있으면 "읽을 수 없음"이 이유로 적혀도 아무도 모른다.
    got = mod.classify("없는파일.doc", budget=set(), root=root)
    if got is not None:
        bad.append(f"열 수 없는 파일을 이유로 적었다: {got}")

    for name, blob, expect in fixtures:
        (root / name).write_bytes(blob)
        got = mod.classify(name, budget=set(), root=root)
        symptom = got[0] if got else None
        ok = (expect is None and got is None) or (
            expect is not None and symptom is not None and symptom.startswith(expect))
        if not ok:
            bad.append(f"{name}: 기대 {expect!r} ↔ 판정 {symptom!r}")

    # 예산 초과는 변환기가 자기 실행에서 이름을 적었을 때만 성립한다.
    got = mod.classify("sound.doc", budget={"sound.doc"}, root=root)
    if not got or got[0] != "변환 예산 초과":
        bad.append(f"예산 목록에 있는 온전한 문서를 예산 초과로 잡지 못했다: {got}")
    got = mod.classify("sound.doc", budget={"다른파일.doc"}, root=root)
    if got is not None:
        bad.append(f"예산 목록에 없는데 예산 초과로 잡았다: {got}")

    # 변환기가 거절한 자리. 바이트로는 흠이 없으므로 이 갈래가 없으면 미분류로 남고,
    # 그러면 "아직 아무도 들여다보지 않은 것" 칸에 섞여 정말 안 본 것을 가린다.
    # 문구를 그대로 들고 나와야 나중에 다른 도구로 다시 시도할 근거가 된다.
    got = mod.classify("sound.doc", budget=set(), root=root,
                       refusals={"sound.doc": "Error: source file could not be loaded"})
    if not got or got[0] != "변환기가 열지 못함":
        bad.append(f"변환기가 거절한 자리를 잡지 못했다: {got}")
    elif "could not be loaded" not in got[1]:
        bad.append(f"거절 문구를 들고 나오지 않았다: {got[1]}")
    # 대조: 문구가 없으면 이유가 아니다 — 이 갈래가 아무것이나 삼키면 원장이
    # 쓰레기통이 된다.
    got = mod.classify("sound.doc", budget=set(), root=root,
                       refusals={"다른파일.doc": "Error: whatever"})
    if got is not None:
        bad.append(f"기록에 없는데 변환기 실패로 잡았다: {got}")
    # 대조: 바이트에 흠이 있으면 그쪽이 먼저다 — 도구 탓으로 덮이면 안 된다.
    got = mod.classify("excel.doc", budget=set(), root=root,
                       refusals={"excel.doc": "Error: source file could not be loaded"})
    if not got or not got[0].startswith("WordDocument 바이트 표지 없음"):
        bad.append(f"바이트로 갈리는 흠을 도구 탓으로 덮었다: {got}")
    # OLE 가 아닌 입력도 변환기가 실제로 남긴 결과가 있으면 그 결과로 적힌다.
    got = mod.classify("rtf.doc", budget={"rtf.doc"}, root=root)
    if not got or got[0] != "변환 예산 초과":
        bad.append(f"변환기가 예산 초과로 적은 RTF 를 잡지 못했다: {got}")
    got = mod.classify("rtf.doc", budget=set(), root=root,
                       refusals={"rtf.doc": "Error: source file could not be loaded"})
    if not got or got[0] != "변환기가 열지 못함" or "could not be loaded" not in got[1]:
        bad.append(f"변환기가 거절한 RTF 를 문구와 함께 잡지 못했다: {got}")
    return bad


def budget_dialects(mod, root: Path) -> list[str]:
    """변환 기록의 목록·객체 형식과 서로 다른 제한 시간 초과 키를 모두 읽는다.

    transform_stats_{stamp}.json의 timeouts와 transform_stats.json의 timeout_files를
    각각 구성한다. 한 파일에 제한 시간 초과와 실패 문구를 함께 넣어, 하나를
    읽는 동안 다른 기록을 잃지 않는지도 확인한다.
    """
    # 두 기록 형식을 서로 다른 WG에 배치한다. WG와 경로는 실제 레지스트리에서 얻는다.
    wgs = axis.wgs_of(sorted(axis.VALID_TSGS)[0])
    wg_a, wg_b = wgs[0], wgs[-1]
    dialects = [
        (wg_a, "transform_stats.json",
         {"timeout_files": ["{root}/" + wg_a.lower() + ".doc"],
          "errors": [{"file": "{root}/refused_" + wg_a.lower() + ".doc",
                      "error": "Error: source file could not be loaded"}]},
         f"{wg_a.lower()}.doc", f"refused_{wg_a.lower()}.doc"),
        (wg_b, "transform_stats_20260101_000000.json",
         [{"timeouts": ["{root}/" + wg_b.lower() + ".doc"],
           "errors": [{"file": "{root}/refused_" + wg_b.lower() + ".doc",
                       "error": "Error: no export filter"}]}],
         f"{wg_b.lower()}.doc", f"refused_{wg_b.lower()}.doc"),
    ]
    for wg, stats_name, payload, _, _ in dialects:
        f = (axis.tree_path("logs", wg=wg, track="formal", phase=0, root=root)
             / "transform" / stats_name)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(payload).replace("{root}", str(root)), encoding="utf-8")

    original = mod.PROJECT_ROOT
    mod.PROJECT_ROOT = root
    try:
        budget = mod.timed_out()
        seen = mod.refused()
    finally:
        mod.PROJECT_ROOT = original

    bad = [f"변환기 기록을 읽지 못했다: {expect} (읽은 것: {sorted(budget)})"
           for _, _, _, expect, _ in dialects if expect not in budget]
    # 실패 문구도 같은 방언 둘에 걸쳐 적힌다. 예산 초과만 읽고 실패를 흘리면
    # 그 WG 의 거절이 원장에 도달하지 못한다.
    for _, _, _, _, name in dialects:
        if name not in seen:
            bad.append(f"변환기 실패 기록을 읽지 못했다: {name} (읽은 것: {sorted(seen)})")
        elif not seen[name]:
            bad.append(f"문구 없이 이름만 읽었다: {name}")
    return bad


def write_path(mod, root: Path) -> list[str]:
    """--write 가 분류된 것만 적고 분류되지 않은 것은 남겨 두는가."""
    bad = []
    ledger = root / "ledger.tsv"
    ledger.write_text("증상\t원인\t경로\t바이트\n", encoding="utf-8")

    class Stub:
        LEDGER = ledger
        # 게이트처럼 자리 키는 파티션과 레이어의 쌍이고, 막는 자리는 사용 코드가 있는 곳뿐이다.
        # 키를 가리지 않는 가짜는 도구가 맞지 않는 키를 불러도 목록을 돌려줘 그 결함을 가린다.
        CONSUMED = {"RAN/formal": True, "RAN/email": False}

        @staticmethod
        def collect(layer, unexplained_only=False):
            return {"RAN/formal": ["empty.doc", "sound.doc"],
                    "RAN/email": ["headonly.doc"]}.get(layer, [])

    original = (mod.load_gate, mod.self_check, mod.conversion_history, mod.PROJECT_ROOT)
    mod.load_gate = lambda: Stub
    mod.self_check = lambda: True
    mod.conversion_history = lambda: (set(), {})
    mod.PROJECT_ROOT = root
    argv = sys.argv
    sys.argv = ["record_unconvertible_reasons.py", "--write"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            code = mod.main()
    finally:
        sys.argv = argv
        mod.load_gate, mod.self_check, mod.conversion_history, mod.PROJECT_ROOT = original

    rows = [ln for ln in ledger.read_text(encoding="utf-8").splitlines()[1:] if ln.strip()]
    if code != 0:
        bad.append(f"--write 가 종료코드 {code}")
    if len(rows) != 1:
        bad.append(f"원장에 {len(rows)}행 — 분류된 1건만 올라야 한다")
    elif "empty.doc" not in rows[0]:
        bad.append(f"원장에 오른 것이 분류된 파일이 아니다: {rows[0]}")
    if any("sound.doc" in r for r in rows):
        bad.append("분류되지 않은 파일이 원장에 올랐다 — 게이트를 조용하게 만들 수 있다")
    if any("headonly.doc" in r for r in rows):
        bad.append("소비자가 없다고 판정된 자리의 파일을 원장에 올렸다")
    return bad


def probe_guard(mod, root: Path) -> list[str]:
    """양성 대조가 깨지면 아무것도 적지 않고 멈추는가."""
    original = (mod.self_check, mod.load_gate, mod.PROJECT_ROOT)
    mod.PROJECT_ROOT = root
    mod.self_check = lambda: False
    called = []

    class Stub:
        LEDGER = root / "never.tsv"

        @staticmethod
        def collect(layer, unexplained_only=False):
            return []

    def spy():
        called.append(1)
        return Stub

    mod.load_gate = spy
    argv = sys.argv
    sys.argv = ["record_unconvertible_reasons.py", "--write"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            code = mod.main()
    finally:
        sys.argv = argv
        mod.self_check, mod.load_gate, mod.PROJECT_ROOT = original
    bad = []
    if code != 1:
        bad.append(f"양성 대조가 깨졌는데 종료코드 {code}")
    if called:
        bad.append("양성 대조가 깨졌는데도 원장 작업으로 넘어갔다")
    return bad


def evidence_wording(mod, root: Path) -> list[str]:
    """새 원장 설명이 관측한 표지·과거 기록을 넘는 원인을 단정하지 않는가."""
    fixtures = [
        ("empty.doc", set(), {}, "읽은 파일은 0바이트"),
        ("nasca.doc", set(), {}, "머리 16바이트에서 NASCA"),
        ("tsd.doc", set(), {}, "머리 16바이트가 %TSD-"),
        ("headonly.doc", set(), {}, "Root Entry 바이트 표지를 찾지 못함"),
        ("excel.doc", set(), {}, "WordDocument 바이트 표지를 찾지 못함"),
        ("uniform.docx", set(), {}, "균등분포와 구별되지 않음"),
        ("rtf.doc", {"rtf.doc"}, {}, "변환 기록에서 이 경로가 예산 초과"),
        ("sound.doc", {"sound.doc"}, {}, "변환 기록에서 이 경로가 예산 초과"),
        ("rtf.doc", set(), {"rtf.doc": "fixture refusal"}, "변환 기록의 실패 문구"),
        ("sound.doc", set(), {"sound.doc": "fixture refusal"}, "변환 기록의 실패 문구"),
    ]
    forbidden = ("어떤 도구로도", "본문이 잘렸다", "구조는 온전", "기고자가",
                 "Word 문서가 아닌")
    bad = []
    for name, budget, refusals, expected in fixtures:
        got = mod.classify(name, budget, root=root, refusals=refusals)
        if (got is None or expected not in got[1]
                or any(fragment in got[1] for fragment in forbidden)):
            bad.append(f"관측 범위를 넘거나 표지가 빠진 설명: {name}: {got}")
    return bad


def stats_path_roots(mod, root: Path) -> list[str]:
    """호출 폴더가 프로젝트 하위여도 두 기록 리더가 같은 루트 기준 키를 내는가."""
    caller = root / "caller"
    caller.mkdir()
    stats = root / "path_stats.json"
    fixtures = [
        ([str(root / "inputs/absolute.doc")], {"inputs/absolute.doc"}),
        (["inputs/relative.doc"], {"inputs/relative.doc"}),
        ([str(root.parent / "outside.doc")], {str(root.parent / "outside.doc")}),
        (["inputs/nested/../normalized.doc"], {"inputs/normalized.doc"}),
        (["../escape.doc"], {"../escape.doc"}),
        (["inputs/same.doc", str(root / "inputs/same.doc")], {"inputs/same.doc"}),
    ]
    original = mod.PROJECT_ROOT, mod.stats_files, Path.cwd()
    mod.PROJECT_ROOT = root
    mod.stats_files = lambda: [stats]
    bad = []
    try:
        os.chdir(caller)
        for paths, expected in fixtures:
            stats.write_text(json.dumps({"timeouts": paths,
                "errors": [{"file": path, "error": "fixture refusal"} for path in paths]}),
                encoding="utf-8")
            budget, refusals = mod.timed_out(), mod.refused()
            expected_refusals = {path: "fixture refusal" for path in expected}
            if budget != expected or refusals != expected_refusals:
                bad.append(f"프로젝트 기준 키 불일치: {paths}: 예산={sorted(budget)}, "
                           f"실패={refusals}, 기대={sorted(expected)}")
    finally:
        mod.PROJECT_ROOT, mod.stats_files, cwd = original
        os.chdir(cwd)
    return bad


def history_and_atomic_boundaries(mod, root: Path) -> list[str]:
    """기록 형식 오류와 원장 교체 실패가 기존 증거를 보존하는지 확인한다."""
    bad = []
    stats = root / "boundary_stats.json"
    invalid = ("{", "null", '[1]', '{"timeouts":"file.doc"}',
               '{"timeouts":[true]}', '{"errors":{}}', '{"errors":[{}]}',
               '{"errors":[{"file":"bad\\tname"}]}')
    with patch.object(mod, "stats_files", return_value=[stats]):
        for payload in invalid:
            stats.write_text(payload, encoding="utf-8")
            try:
                mod.conversion_history()
            except ValueError:
                pass
            else:
                bad.append(f"잘못된 변환 기록을 받았다: {payload}")
        stats.write_text('{"timeouts":["fixture.doc"],"errors":[]}', encoding="utf-8")
        with patch.object(Path, "read_text", side_effect=PermissionError("fixture")):
            try:
                mod.conversion_history()
            except OSError:
                pass
            else:
                bad.append("변환 기록 읽기 오류를 무시했다")

    import atomic_io
    for name in ("fsync", "replace"):
        for error in (OSError("fixture"), KeyboardInterrupt()):
            (root / "ledger.tsv").write_text("증상\t원인\t경로\t바이트\n", encoding="utf-8")
            before = (root / "ledger.tsv").read_bytes()
            try:
                with patch.object(atomic_io.os, name, side_effect=error):
                    write_path(mod, root)
            except type(error):
                pass
            else:
                bad.append(f"원장 교체 실패를 전파하지 않음: {name}/{type(error).__name__}")
            if (root / "ledger.tsv").read_bytes() != before:
                bad.append(f"원장 교체 실패가 기존 바이트를 바꿈: {name}")
            if list(root.glob(".ledger.tsv.*.tmp")):
                bad.append("원장 임시 파일이 남음")
            bad.extend(write_path(mod, root))
    return bad


def main() -> int:
    mod = load()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        root = root.resolve()
        failures = (cases(mod, root) + budget_dialects(mod, root)
                    + evidence_wording(mod, root)
                    + stats_path_roots(mod, root)
                    + write_path(mod, root) + probe_guard(mod, root)
                    + history_and_atomic_boundaries(mod, root))
    if failures:
        print("🔴 반증됨")
        for f in failures:
            print(f"    - {f}")
        return 1
    print("✅ 통과 — 부류 16종 판정 · 변환기 방언 2종 · 미분류 비기록 · 대조 실패 시 정지 · 설명의 관측 범위 · 경로 기준 6종 · 기록 형식·원장 교체 실패")
    return 0


if __name__ == "__main__":
    sys.exit(main())
