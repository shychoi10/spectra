#!/usr/bin/env python3
"""Qdrant 적재기의 포인트 ID 기반 재개와 입력 범위 선택을 검사한다.

기존 `--resume` 구현은 컬렉션의 포인트 수만큼 입력 앞부분을 건너뛰었다.
사전순 목록 중간에 새 회의가 추가되면 새 청크까지 제외할 수 있으므로,
이미 적재한 포인트 ID를 대조해 새 청크를 전부 적재하는지 확인한다.
합성 입력의 회의 순서는 `#100` < `#124b` < `#84`이며, 첫째와 셋째 회의만
기존 컬렉션에 둔다. 검사 전에 이 정렬 조건도 확인한다.

`--meetings`는 파싱 산출물의 정규 회의 ID(`RAN1#124b`)를 받는다.
FTP 폴더명(`TSGR1_124b`) 등 존재하지 않는 이름을 전달하면 종료코드 2로
거절하는지, Phase-10이 실제로 정규 회의 ID를 전달하는지도 검사한다.
Phase-6 검사는 RAN1~RAN5의 실제 적재 모듈을 각각 사용하며,
Qdrant와 임베딩 호출만 대체한다.

Phase-7/8/9 적재기에는 포인트 ID 대조가 있는지 정적으로 확인하고,
5WG Phase-7 모듈은 새 규격·빈 입력·공백 본문과 정상 재개를 합성 입력으로 실행한다.
Phase-8/9도 실제 5WG 진입점에서 정상 입력·빈 입력·공백 본문·정상 재개를 검사한다.
뒤의 검사에는 컬렉션 교체 실패 처리와 선택 TDoc의 입력 오류도 포함한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-10/test_qdrant_resume_identity.py
"""

import ast
import contextlib
import io
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((label, bool(ok), detail))
    return bool(ok)


def loader_path(wg: str) -> Path:
    return PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-6" / "qdrant" / "02_load_qdrant.py"


def pipeline_path(wg: str) -> Path:
    return PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-10" / "pipelines" / "meeting_pipeline.py"


def import_loader(wg: str):
    spec = importlib.util.spec_from_file_location(f"load_qdrant_{wg}", loader_path(wg))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# =============================================================================
# 표본
# =============================================================================

def build_fixture(base: Path, wg: str) -> dict[str, list[tuple[str, int]]]:
    """세 회의를 만든다. 사전순으로 새 회의가 가운데 오도록 이름을 고른다.

    돌려주는 값: {회의ID: [(tdocNumber, chunkIndex), ...]}
    """
    layout = {
        f"{wg}#100": [("X-2400001", 2), ("X-2400002", 2), ("X-2400003", 2)],
        f"{wg}#124b": [("X-2600001", 2), ("X-2600002", 2)],
        f"{wg}#84": [("X-2100001", 2), ("X-2100002", 2)],
    }
    made: dict[str, list[tuple[str, int]]] = {}
    for meeting, tdocs in layout.items():
        made[meeting] = []
        for tdoc, n in tdocs:
            d = base / meeting / tdoc
            d.mkdir(parents=True)
            chunks = [{"chunkId": f"{tdoc}-{i:03d}", "chunkIndex": i,
                       "content": f"{meeting} {tdoc} chunk {i}", "sectionTitle": "",
                       "tokenCount": 5} for i in range(1, n + 1)]
            (d / "chunks.json").write_text(json.dumps(
                {"tdocNumber": tdoc, "type": "TDoc", "metadata": {}, "chunks": chunks}),
                encoding="utf-8")
            made[meeting].extend((tdoc, i) for i in range(1, n + 1))
    return made


class StubQdrant:
    """이미 적재된 point id 집합만 들고 있는 대역."""

    def __init__(self, preloaded: set[int], dim: int):
        self.preloaded = set(preloaded)
        self.upserted: list = []
        # 테스트 대체 객체도 실제 설정의 벡터 차원을 사용한다.
        # 모델 설정이 바뀌어도 차원 값을 별도로 수정할 필요가 없다.
        self.dim = dim
        self.client = self
        self.close_count = 0

    def close(self):
        self.close_count += 1

    def create_collection(self, recreate: bool = False, chunk_type: str = "all"):
        pass

    def get_collection_info(self) -> dict:
        return {"vector_size": self.dim, "points_count": len(self.preloaded)}

    def existing_point_ids(self, ids, batch: int = 1000) -> set[int]:
        want = set(ids)
        return {i for i in self.preloaded if i in want}

    def upsert_points(self, points):
        self.upserted.extend(points)


class StubEmbedding:
    def __init__(self, dim: int):
        self.dim = dim

    def embed_texts(self, texts):
        return [[0.0] * self.dim for _ in texts]


# =============================================================================
# 판정
# =============================================================================

def run_case(wg: str) -> None:
    mod = import_loader(wg)

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        made = build_fixture(base, wg)

        # 새 회의가 사전순 목록 가운데에 있는지 검사한다.
        order = sorted(made)
        new_meeting = f"{wg}#124b"
        check(f"{wg} 표본 판별력 — 새 회의가 열거 가운데",
              order.index(new_meeting) == 1, f"열거 순서 {order}")

        gen_id = mod.generate_point_id
        ids_of = {m: {gen_id(t, i) for t, i in v} for m, v in made.items()}
        preloaded = ids_of[order[0]] | ids_of[order[2]]

        # 기존 포인트 수만큼 앞에서 제외하면 새 회의 청크도 누락되는지 확인한다.
        flat = [(m, t, i) for m in order for t, i in made[m]]
        swallowed = [x for x in flat[:len(preloaded)] if x[0] == new_meeting]
        check(f"{wg} 표본 판별력 — 위치 기준 제외로 새 회의가 누락되는 조건",
              len(swallowed) == len(made[new_meeting]),
              f"누락되는 새 회의 청크 {len(swallowed)}/{len(made[new_meeting])}")

        cfg = mod.Config(parsed_base=base, batch_size=10_000)
        stub_q = StubQdrant(preloaded, cfg.embedding_dim)
        mod.QdrantManager = lambda _cfg: stub_q
        mod.EmbeddingClient = lambda _cfg: StubEmbedding(cfg.embedding_dim)

        mod.load_to_qdrant(cfg, recreate=False, resume=True)

        got = {p.id for p in stub_q.upserted}
        check(f"{wg} 재개 후 새 회의 전량 적재",
              got == ids_of[new_meeting],
              f"적재 {len(got)}건 · 기대 {len(ids_of[new_meeting])}건 · "
              f"누락 {len(ids_of[new_meeting] - got)} · 군더더기 {len(got - ids_of[new_meeting])}")

        # 선택한 회의만 적재하고, 존재하지 않는 회의 이름은 오류로 처리해야 한다.
        stub_q2 = StubQdrant(set(), cfg.embedding_dim)
        mod.QdrantManager = lambda _cfg: stub_q2
        mod.load_to_qdrant(cfg, recreate=False, resume=False, meetings=[new_meeting])
        got2 = {p.id for p in stub_q2.upserted}
        check(f"{wg} --meetings 좁힘이 대상만 고른다",
              got2 == ids_of[new_meeting], f"적재 {len(got2)}건")

        # 같은 회의의 실제 FTP 폴더명을 전달해 정규 회의 ID와 구분하는지 검사한다.
        # WG마다 다른 FTP 폴더 접두사는 레지스트리에서 읽는다.
        raised = None
        try:
            mod.load_to_qdrant(cfg, recreate=False, resume=False,
                               meetings=[f"{axis.meeting_folder_prefixes(wg)[0]}124b"])
        except SystemExit as e:
            raised = e.code
        check(f"{wg} 존재하지 않는 회의 ID에 종료 코드 2 반환",
              raised == 2, f"SystemExit 코드 {raised!r} (2 여야 함)")

        # 열거기 자체
        only = list(mod.load_chunks_from_directory(base, meetings=[new_meeting]))
        check(f"{wg} 열거기 필터",
              {c["meetingId"] for c in only} == {new_meeting} and len(only) == len(made[new_meeting]),
              f"{len(only)}건 · 회의 {sorted({c['meetingId'] for c in only})}")


# --- Task 4-2가 전달하는 회의 이름 형식의 출처 검사 -----------------------------
PARSED_DIALECT_SOURCE = "parsed_meeting_dir_names"
FTP_DIALECT_SOURCES = ("meeting_id_to_ftp_folder", "_ftp_folder")


def _resolve_provenance(expr: ast.expr, fn: ast.AST) -> set[str]:
    """식이 쓰는 이름을 같은 함수 안의 대입으로 끝까지 되짚어 출처 이름을 모은다."""
    assigns: dict[str, list[ast.expr]] = {}
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    assigns.setdefault(tgt.id, []).append(node.value)

    pending, seen_names, provenance = [expr], set(), set()
    while pending:
        node = pending.pop()
        for n in ast.walk(node):
            if isinstance(n, ast.Attribute):
                provenance.add(n.attr)
            elif isinstance(n, ast.Call):
                f = n.func
                provenance.add(f.id if isinstance(f, ast.Name) else
                               f.attr if isinstance(f, ast.Attribute) else "?")
            elif isinstance(n, ast.Name) and n.id not in seen_names:
                seen_names.add(n.id)
                pending.extend(assigns.get(n.id, []))
    return provenance


def qdrant_meetings_provenance(source: str) -> tuple[bool, set[str], str]:
    """AST의 호출 인자와 대입문을 따라 `--meetings` 값의 출처를 확인한다.

    호출문 주변의 일부 문자열만 읽으면 앞선 대입문을 놓치거나 다른 단계의
    FTP 폴더명을 잘못 포함할 수 있어, 같은 함수 안의 대입 관계를 확인한다.
    """
    tree = ast.parse(source)
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for call in ast.walk(fn):
            if not isinstance(call, ast.Call) or len(call.args) < 2:
                continue
            if not any(isinstance(n, ast.Constant) and n.value == "02_load_qdrant.py"
                       for n in ast.walk(call.args[0])):
                continue
            argv = call.args[1]
            if not isinstance(argv, ast.List):
                return False, set(), "argv 가 리스트 리터럴이 아니라 되짚을 수 없다"
            idx = next((i for i, e in enumerate(argv.elts)
                        if isinstance(e, ast.Constant) and e.value == "--meetings"), None)
            if idx is None:
                return False, set(), "argv 에 --meetings 가 없다"
            if idx + 1 >= len(argv.elts):
                return False, set(), "--meetings 뒤에 값이 없다"
            return True, _resolve_provenance(argv.elts[idx + 1], fn), ""
    return False, set(), "02_load_qdrant.py 를 부르는 자리를 찾지 못했다"


def check_sources() -> None:
    """5WG 재개 구현과 파이프라인이 전달하는 회의 ID의 출처를 검사한다."""
    for wg in WGS:
        src = loader_path(wg).read_text(encoding="utf-8")
        check(f"{wg} 위치 skip 잔존 없음",
              "i < skip_count" not in src and "total_points = skip_count" not in src)
        check(f"{wg} 신원 대조 존재", "existing_point_ids" in src)
        check(f"{wg} --meetings 플래그 존재", '"--meetings"' in src)

        pipe = pipeline_path(wg).read_text(encoding="utf-8")
        found, prov, why = qdrant_meetings_provenance(pipe)
        check(f"{wg} 파이프라인 Task 4-2 가 --meetings 를 넘긴다", found, why)

        # 적재기는 payload.meetingId와 같은 파싱 산출 디렉터리 이름으로 선택한다.
        # FTP 폴더명을 전달하던 기존 호출을 재발시키지 않도록 인자 출처를 검사한다.
        dialect = found and PARSED_DIALECT_SOURCE in prov \
            and not any(f in prov for f in FTP_DIALECT_SOURCES)
        check(f"{wg} 파이프라인이 파싱 산출 이름 방언으로 넘긴다", dialect,
              f"출처 {sorted(prov)}")

        # FTP 폴더명을 전달하도록 바꾼 소스에서 검사기가 차이를 찾아야 한다.
        mutated = pipe.replace('",".join(dir_names)', "self._ftp_folder", 1)
        _, mprov, _ = qdrant_meetings_provenance(mutated)
        check(f"{wg} 술어 판별력 — FTP 방언 변이를 잡는다",
              mutated != pipe and any(f in mprov for f in FTP_DIALECT_SOURCES),
              f"변이 출처 {sorted(mprov)}")



# =============================================================================
# Phase-7/8/9 적재기의 같은 재개 조건 검사
# =============================================================================
#
# TS 섹션(Phase-7), CR(Phase-8), TR 섹션(Phase-9)도 규격 디렉터리를 사전순으로
# 읽으므로 새 규격이 목록 중간에 추가될 수 있다. 아래에서 실제 적재기 목록을
# 수집해 기존 포인트 ID를 대조하는 구현이 있는지 확인한다.
#
# 5WG Phase-7 모듈은 새 규격이 정렬 순서 가운데에 오는 합성 입력으로
# 실행해 해당 규격의 청크가 전부 적재되는지도 확인한다.

SIBLINGS = sorted(
    p
    for wg in ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5", "TSG_RAN"]
    for phase in [7, 8, 9]
    for p in [PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg
              / f"phase-{phase}" / "qdrant" / "01_load_qdrant.py"]
    if p.exists()
)


def build_ts_fixture(base: Path) -> dict[str, list[str]]:
    """spec 디렉토리 셋. 사전순으로 가운데가 새 spec 이 되게 짠다."""
    ids: dict[str, list[str]] = {}
    for spec in ["38.211", "38.213", "38.999"]:
        d = base / spec
        d.mkdir(parents=True)
        chunks = []
        for i in range(4):
            cid = f"{spec}_sec{i}"
            ids.setdefault(spec, []).append(cid)
            chunks.append({
                "chunkId": cid,
                "sectionId": f"{spec}#{i}",
                "sectionNumber": str(i),
                "sectionTitle": f"section {i}",
                "level": 1,
                "chunkIndex": 0,
                "totalChunks": 1,
                "text": f"body of {cid}",
                "tokenCount": 3,
                "isAnnex": False,
                "hasTables": False,
                "hasFigures": False,
            })
        (d / "chunks.json").write_text(json.dumps({
            "specNumber": spec,
            "release": "Rel-99",
            "sourceFiles": [],
            "chunks": chunks,
        }), encoding="utf-8")
    return ids


def run_sibling_case(wg: str) -> None:
    """5WG의 실제 Phase-7 함수로 정상·빈 입력·포인트 ID 재개를 확인한다."""
    path = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-7" / "qdrant" / "01_load_qdrant.py"
    spec = importlib.util.spec_from_file_location(f"load_qdrant_ts_{wg}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        ids = build_ts_fixture(base)

        order = mod.load_all_chunks(base)
        new_first = next(i for i, c in enumerate(order) if c["chunkId"].startswith("38.213"))
        new_last = max(i for i, c in enumerate(order) if c["chunkId"].startswith("38.213"))
        preloaded = [mod.generate_point_id(c) for s in ("38.211", "38.999") for c in ids[s]]

        check(f"{wg} P7 표본 판별력: 새 규격이 열거 가운데에 있다",
              0 < new_first and new_last < len(order) - 1,
              f"{new_first}~{new_last} / 전체 {len(order)}")
        check(f"{wg} P7 표본 판별력: 위치로 재개하면 새 규격이 누락된다",
              new_last < len(preloaded),
              f"새 spec 마지막 {new_last} < 위치 skip 창 {len(preloaded)}")

        upserted: list[int] = []
        managers = []
        collection_calls = []
        embedding_clients = []
        embedding_calls = []

        class StubManager:
            def __init__(self, config):
                self.config = config
                managers.append(self)

            def get_collection_info(self):
                return {"vector_size": self.config.embedding_dim,
                        "points_count": len(preloaded)}

            def create_collection(self, recreate=False, chunk_type="all"):
                collection_calls.append((recreate, chunk_type))
                return None

            def existing_point_ids(self, point_ids, batch=1000):
                return set(preloaded) & set(point_ids)

            def upsert_points(self, points):
                upserted.extend(int(pt.id) for pt in points)

        class StubEmbedding:
            def __init__(self, config):
                self.config = config
                embedding_clients.append(self)

            def embed_texts(self, texts):
                embedding_calls.append(list(texts))
                return [[0.0] * self.config.embedding_dim for _ in texts]

        mod.QdrantManager = StubManager
        mod.EmbeddingClient = StubEmbedding
        # 신원 재개 표본에 선언한 합성 tokenCount만 사용한다.
        mod.count_tokens = lambda _text: 3

        config = mod.Config(parsed_base=base, batch_size=2)
        status = mod.load_to_qdrant(config, recreate=False, resume=True)

        want = {mod.generate_point_id(c) for c in ids["38.213"]}
        check(f"{wg} P7 재개 후 새 규격 전량 적재",
              status == 0 and set(upserted) == want,
              f"적재 {len(upserted)}건 · 새 spec {len(want) - len(set(upserted) & want)}건 누락")

        preloaded.clear()
        upserted.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            status = mod.load_to_qdrant(config)
        all_ids = {mod.generate_point_id(cid) for values in ids.values() for cid in values}
        check(f"{wg} P7 정상 입력은 모든 포인트를 적재하고 성공한다",
              status == 0 and set(upserted) == all_ids)

        preloaded.extend(all_ids)
        upserted.clear()
        previous_embeddings = len(embedding_calls)
        with contextlib.redirect_stdout(io.StringIO()):
            status = mod.load_to_qdrant(config, resume=True)
        check(f"{wg} P7 유효 입력이 이미 적재됐으면 추가 임베딩·업서트 없이 성공한다",
              status == 0 and not upserted and len(embedding_calls) == previous_embeddings)

        outputs = sorted(base.glob("*/chunks.json"))
        originals = {output: json.loads(output.read_text(encoding="utf-8")) for output in outputs}
        previous_side_effects = (len(managers), len(collection_calls), len(embedding_clients), len(embedding_calls))
        for body in ("", " \t\n"):
            for output in outputs:
                data = json.loads(json.dumps(originals[output]))
                for chunk in data["chunks"]:
                    chunk["text"] = body
                output.write_text(json.dumps(data), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                status = mod.load_to_qdrant(config)
            check(f"{wg} P7 {body!r} 본문만 있으면 client·컬렉션·임베딩 호출 전에 실패한다",
                  status == 1 and previous_side_effects ==
                  (len(managers), len(collection_calls), len(embedding_clients), len(embedding_calls)))

        if wg in {"RAN1", "RAN4"}:
            # 이 두 WG의 기존 교체 규칙은 일부 청크의 본문만 비어도 거절한다.
            for output, data in originals.items():
                output.write_text(json.dumps(data), encoding="utf-8")
            mixed = json.loads(outputs[0].read_text(encoding="utf-8"))
            mixed["chunks"][0]["text"] = " "
            outputs[0].write_text(json.dumps(mixed), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                status = mod.load_to_qdrant(config, recreate=True)
            check(f"{wg} P7 일부 빈 본문도 교체 전 거절하는 기존 조건을 유지한다",
                  status == 1 and previous_side_effects ==
                  (len(managers), len(collection_calls), len(embedding_clients), len(embedding_calls)))

        if wg == "RAN5":
            for output, original in originals.items():
                data = json.loads(json.dumps(original))
                for chunk in data["chunks"]:
                    chunk["content"] = chunk.pop("text")
                output.write_text(json.dumps(data), encoding="utf-8")
            upserted.clear()
            with contextlib.redirect_stdout(io.StringIO()):
                status = mod.load_to_qdrant(config)
            check("RAN5 P7 text가 없으면 유효 content를 쓰는 기존 규칙을 유지한다",
                  status == 0 and set(upserted) == all_ids)

        previous_side_effects = (len(managers), len(collection_calls), len(embedding_clients), len(embedding_calls))
        empty = base / "empty-input"
        empty.mkdir()
        config.parsed_base = empty
        with contextlib.redirect_stdout(io.StringIO()):
            status = mod.load_to_qdrant(config)
        check(f"{wg} P7 빈 디렉터리는 client·컬렉션·임베딩 호출 전에 실패한다",
              status == 1 and previous_side_effects ==
              (len(managers), len(collection_calls), len(embedding_clients), len(embedding_calls)))


def check_sibling_sources() -> None:
    """16개 TS·CR·TR 적재기의 포인트 ID 기반 재개 구현을 정적으로 확인한다."""
    check("형제 대상 16벌", len(SIBLINGS) == 16, f"{len(SIBLINGS)}벌")
    for path in SIBLINGS:
        rel = str(path.relative_to(PROJECT_ROOT)).replace("scripts/tsg/RAN/formal/", "")
        src = path.read_text(encoding="utf-8")
        check(f"{rel} 위치 skip 잔존 없음", "skip_count" not in src)
        check(f"{rel} 신원 대조 존재",
              "existing_point_ids" in src and "resume_by_identity" in src)

def run_load_boundaries(wg: str) -> None:
    """선택 WG의 실제 함수로 빈 입력·실패·복구와 증분 보존을 확인한다."""
    mod = import_loader(wg)
    managers = []

    class BoundaryManager(StubQdrant):
        def __init__(self, config):
            super().__init__(set(), config.embedding_dim)
            self.created = 0
            self.upserted = set()
            self.points = {999: "old tail"}
            self.events = []
            self.mode = "in_place"
            self.name = "fixture"
            self.fail_upsert = False
            self.staging = False
            self.closed = False
            managers.append(self)

        def create_collection(self, recreate=False, chunk_type="all"):
            self.created += 1

        def upsert_points(self, points):
            if self.fail_upsert:
                self.staging = True
                mod._STAGING_OPEN.append(self)
                raise RuntimeError("fixture upsert failure")
            self.upserted.update(p.id for p in points)
            self.points.update((p.id, p.payload["content"]) for p in points)

        def get_collection_info(self):
            return {"vector_size": self.dim, "points_count": len(self.points)}

        def abandon_replace(self):
            if self.closed:
                raise AssertionError("cleanup must precede client close")
            self.events.append("abandon")
            self.staging = False

        def close(self):
            self.events.append("close")
            self.closed = True
            super().close()

    def run(config, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return mod.load_to_qdrant(config, **kwargs)

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        cfg = mod.Config(parsed_base=base, batch_size=1)
        mod.QdrantManager = BoundaryManager
        mod.EmbeddingClient = lambda _cfg: StubEmbedding(cfg.embedding_dim)
        status = run(cfg)
        check(f"{wg} 빈 벌크 입력 실패·컬렉션 생성 없음·client 종료",
              status == 1 and managers[-1].created == 0 and managers[-1].close_count == 1)
        doc = base / f"{wg}#121" / f"R{wg[-1]}-2500001"
        doc.mkdir(parents=True)
        status = run(cfg)
        check(f"{wg} chunks.json 없는 벌크 입력 실패·생성 없음",
              status == 1 and managers[-1].created == 0 and managers[-1].close_count == 1)
        path = doc / "chunks.json"

        def write_chunks(contents):
            path.write_text(json.dumps({"tdocNumber": doc.name, "metadata": {},
                                       "chunks": [{"chunkId": f"{doc.name}-{i:03d}",
                                                   "chunkIndex": i, "content": text}
                                                  for i, text in enumerate(contents, start=1)]}),
                            encoding="utf-8")

        write_chunks([" "])
        status = run(cfg, meetings=[f"{wg}#121"])
        check(f"{wg} 선택 회의의 본문 수용0은 실패·생성 없음",
              status == 1 and managers[-1].created == 0 and managers[-1].close_count == 1)
        write_chunks(["original fixture body"])
        status = run(cfg)
        check(f"{wg} 정상 벌크 적재0·client 종료",
              status == 0 and len(managers[-1].upserted) == 1 and managers[-1].close_count == 1)

        manager = BoundaryManager(cfg)
        manager.preloaded.add(mod.generate_point_id(doc.name, 1))
        mod.QdrantManager = lambda _cfg: manager
        status = run(cfg, resume=True)
        check(f"{wg} 유효 입력의 모든 포인트가 이미 적재됐으면 정상 재개0·client 종료",
              status == 0 and manager.upserted == set() and manager.close_count == 1)

        # 클라이언트를 인자로 받은 내부 함수는 그 객체의 소유권을 가져오지 않는다.
        external_manager = BoundaryManager(cfg)
        with contextlib.redirect_stdout(io.StringIO()):
            status = mod._load_with_clients(
                cfg, StubEmbedding(cfg.embedding_dim), external_manager,
                False, False, None, "all")
        check(f"{wg} 외부에서 전달한 클라이언트는 내부 적재 함수가 닫지 않는다",
              status == 0 and external_manager.close_count == 0)
        external_manager.close()
        mod.QdrantManager = BoundaryManager
        try:
            run(cfg, meetings=[f"{wg}#absent"])
            raised = None
        except SystemExit as e:
            raised = e.code
        check(f"{wg} 없는 회의2·client 종료",
              raised == 2 and managers[-1].created == 0 and managers[-1].close_count == 1)

        def failing_manager(config):
            manager = BoundaryManager(config)
            manager.fail_upsert = True
            return manager

        mod.QdrantManager = failing_manager
        try:
            run(cfg)
            raised = None
        except RuntimeError as e:
            raised = str(e)
        check(f"{wg} 원래 업서트 예외·staging 정리 후 client 종료",
              raised == "fixture upsert failure" and managers[-1].events == ["abandon", "close"]
              and not managers[-1].staging and managers[-1].points == {999: "old tail"})
        def close_failure_manager(config):
            manager = failing_manager(config)
            original_close = manager.close
            def broken_close():
                original_close()
                raise RuntimeError("fixture close failure")
            manager.close = broken_close
            return manager
        mod.QdrantManager = close_failure_manager
        try:
            run(cfg)
            raised = None
        except RuntimeError as e:
            raised = str(e)
        check(f"{wg} 종료 실패가 원래 업서트 예외를 덮지 않는다",
              raised == "fixture upsert failure" and managers[-1].close_count == 1)
        mod.QdrantManager = BoundaryManager
        check(f"{wg} 실패 후 정상 재시도0", run(cfg) == 0 and managers[-1].close_count == 1)

        manager = BoundaryManager(cfg)
        manager.points[mod.generate_point_id(doc.name, 2)] = "prior longer document tail"
        mod.QdrantManager = lambda _cfg: manager
        with contextlib.redirect_stdout(io.StringIO()):
            status = mod.load_incremental(cfg, [doc.name])
        check(f"{wg} TDoc 증분 upsert는 기존 tail 보존·client 종료",
              status == 0 and manager.points[mod.generate_point_id(doc.name, 2)]
              == "prior longer document tail" and manager.close_count == 1)
        write_chunks([])
        manager = BoundaryManager(cfg)
        before = dict(manager.points)
        with contextlib.redirect_stdout(io.StringIO()):
            status = mod.load_incremental(cfg, [doc.name])
        check(f"{wg} 존재하는 빈 TDoc 산출은 입력 오류1·기존 포인트 보존",
              status == 1 and manager.points == before and manager.close_count == 0)
        count = len(managers)
        with contextlib.redirect_stdout(io.StringIO()):
            status = mod.load_incremental(cfg, [f"R{wg[-1]}-absent"])
        check(f"{wg} 누락 TDoc 입력1·client 생성 없음", status == 1 and len(managers) == count)
        write_chunks(["body"])
        manager = BoundaryManager(cfg)
        manager.fail_upsert = True
        # 증분은 staging을 열지 않는다. 실제 쓰기 예외 경계만 검사한다.
        def failing_incremental(points):
            raise RuntimeError("fixture incremental upsert failure")
        manager.upsert_points = failing_incremental
        with contextlib.redirect_stdout(io.StringIO()):
            status = mod.load_incremental(cfg, [doc.name])
        check(f"{wg} 증분 처리 실패1·기존 포인트 보존·client 종료",
              status == 1 and manager.points == {999: "old tail"} and manager.close_count == 1)

        mod.QdrantManager = BoundaryManager
        original_embed = mod.EmbeddingClient
        class FailingEncoder:
            def __init__(self, config):
                pass
            def embed_texts(self, texts):
                raise RuntimeError("fixture encoder failure")
        mod.EmbeddingClient = FailingEncoder
        try:
            run(cfg)
            raised = None
        except RuntimeError as e:
            raised = str(e)
        check(f"{wg} 임베딩 예외 원문 유지·client 종료",
              raised == "fixture encoder failure" and managers[-1].close_count == 1)
        mod.EmbeddingClient = original_embed

        def cli(*args):
            original_argv = sys.argv
            sys.argv = ["02_load_qdrant.py", "--input", str(base), *args]
            try:
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    return mod.main()
            finally:
                sys.argv = original_argv

        write_chunks([])
        check(f"{wg} 실제 CLI 빈 벌크1", cli() == 1 and managers[-1].close_count == 1)
        previous_managers = len(managers)
        check(f"{wg} 실제 CLI 존재하는 빈 TDoc1·client 생성 없음",
              cli("--tdocs", doc.name) == 1 and len(managers) == previous_managers)
        if wg == "RAN1":
            for option in ("--recreate", "--resume", "--meetings", "--chunk-type"):
                args = ["--tdocs", doc.name, option]
                if option == "--meetings":
                    args.append(f"{wg}#121")
                if option == "--chunk-type":
                    args.append("header")
                try:
                    cli(*args)
                    raised = None
                except SystemExit as e:
                    raised = e.code
                check(f"{wg} 실제 CLI TDoc 선택과 {option} 결합 거절2", raised == 2)


def run_other_phase_boundaries(wg: str, phase: int) -> None:
    """실제 CR/TR 적재기가 유효 입력 없이 성공하거나 컬렉션을 만들지 않는지 검사한다."""
    path = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / f"phase-{phase}" / "qdrant" / "01_load_qdrant.py"
    spec = importlib.util.spec_from_file_location(f"load_qdrant_p{phase}_{wg}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary)
        if phase == 8:
            output = base / "chunks.json"
            config = mod.Config(chunks_path=output, batch_size=2)
        else:
            output = base / "38.999" / "chunks.json"
            output.parent.mkdir()
            key = "chunks_root" if wg == "RAN5" else "parsed_base"
            config = mod.Config(**{key: base}, batch_size=2)
        original_config = mod.Config
        managers, collection_calls, embedding_clients, embedding_calls, upserted = [], [], [], [], []
        preloaded = set()

        class Manager:
            def __init__(self, _config):
                managers.append(self)

            def get_collection_info(self):
                return {"vector_size": config.embedding_dim,
                        "points_count": self.get_count()}

            def get_count(self):
                return len(preloaded | set(upserted))

            def create_collection(self, recreate=False, chunk_type="all"):
                collection_calls.append((recreate, chunk_type))

            def existing_point_ids(self, point_ids, batch=1000):
                return preloaded & set(point_ids)

            def upsert_points(self, points):
                upserted.extend(point.id for point in points)

        class Encoder:
            def __init__(self, _config):
                embedding_clients.append(self)

            def embed_texts(self, texts):
                embedding_calls.append(list(texts))
                return [[0.0] * config.embedding_dim for _ in texts]

        mod.QdrantManager = Manager
        mod.EmbeddingClient = Encoder

        def run(*, resume=False, recreate=False, chunk_type="all"):
            with contextlib.redirect_stdout(io.StringIO()):
                if phase == 9 and wg == "RAN5":
                    # RAN5 TR은 실제 main()의 인자 해석을 사용하고 입력 Config만 대체한다.
                    saved_argv = sys.argv
                    sys.argv = [path.name, "--chunk-type", chunk_type]
                    if resume:
                        sys.argv.append("--resume")
                    if recreate:
                        sys.argv.append("--recreate")
                    mod.Config = lambda: config
                    try:
                        return mod.main()
                    finally:
                        sys.argv = saved_argv
                        mod.Config = original_config
                return mod.load_to_qdrant(config, resume=resume, recreate=recreate,
                                          chunk_type=chunk_type)

        def write(bodies):
            chunks = [{
                "chunkId": f"{wg}-p{phase}-{index}", "chunkIndex": index,
                "text": body, "chunkType": "body", "totalChunks": len(bodies),
                "trNumber": "38.999", "trSectionId": "38.999#1",
                "sectionId": "38.999#1", "sectionNumber": "1",
                "sectionTitle": "synthetic section", "level": 1,
                "tokenCount": 3,
            } for index, body in enumerate(bodies)]
            output.write_text(json.dumps({"chunks": chunks}), encoding="utf-8")
            return chunks

        def untouched():
            return tuple(len(values) for values in
                         (managers, collection_calls, embedding_clients, embedding_calls, upserted))

        success, failure = (True, False) if phase == 8 else (0, 1)
        chunks = write(["first synthetic body", "second synthetic body"])
        expected_ids = {mod.generate_point_id(chunk["chunkId"]) for chunk in chunks}
        check(f"{wg} P{phase} 정상 입력은 모든 포인트를 적재하고 성공한다",
              run() == success and set(upserted) == expected_ids)
        preloaded.update(expected_ids)
        upserted.clear()
        embedding_calls.clear()
        check(f"{wg} P{phase} 유효 입력의 완전 재개는 임베딩·upsert 없이 성공한다",
              run(resume=True) == success and not upserted and not embedding_calls)

        for body in ("", " \t\n"):
            write([body, body])
            for resume in (False, True):
                before = untouched()
                status = run(resume=resume)
                check(f"{wg} P{phase} 본문 {body!r} 전부·resume={resume}는 클라이언트 생성 전 거절한다",
                      status == failure and untouched() == before)
        write([])
        before = untouched()
        check(f"{wg} P{phase} 청크0 입력은 클라이언트 생성 전 거절한다",
              run() == failure and untouched() == before)
        output.unlink()
        if phase == 9:
            output.parent.rmdir()
        before = untouched()
        check(f"{wg} P{phase} 입력 {'파일 누락' if phase == 8 else '디렉터리0'}은 클라이언트 생성 전 거절한다",
              run() == failure and untouched() == before)

        if phase == 9:
            output.parent.mkdir()
        if wg == "RAN4":
            write(["valid body", " "])
            before = untouched()
            check(f"{wg} P{phase} 교체 입력 일부의 빈 본문도 기존 정책대로 거절한다",
                  run(recreate=True) == failure and untouched() == before)
        if phase == 8 and wg == "RAN5":
            chunks = write([""])
            chunks[0].update(content="synthetic content fallback", chunkType="body_section")
            output.write_text(json.dumps({"chunks": chunks}), encoding="utf-8")
            upserted.clear()
            check("RAN5 P8 body 선택은 body_section의 content 본문도 적재한다",
                  run(chunk_type="body") is True and set(upserted)
                  == {mod.generate_point_id(chunks[0]["chunkId"])})


def run_incremental_selection_boundaries() -> None:
    """실제 5WG 진입점이 선택 문서 JSON만 읽고 기존 upsert 계약을 유지하는지 검사한다."""
    for index, wg in enumerate(WGS, start=1):
        mod = import_loader(wg)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            meeting = f"{wg}#999-e"
            number = f"R{index}-9990001"
            selected = base / meeting / number
            selected.mkdir(parents=True)
            output = selected / "chunks.json"
            body = {"tdocNumber": number, "metadata": {}, "chunks": [
                {"chunkId": f"{number}-001", "chunkIndex": 1,
                 "content": "selected synthetic document", "tokenCount": 3}]}
            output.write_text(json.dumps(body), encoding="utf-8")
            # 같은 회의와 다른 회의의 비대상 문서에 손상된 JSON과 산출물 누락을 둔다.
            for parent in (base / meeting, base / f"{wg}#998"):
                damaged = parent / f"R{index}-9990002"
                damaged.mkdir(parents=True)
                (damaged / "chunks.json").write_text("{damaged", encoding="utf-8")
                (parent / f"R{index}-9990003").mkdir()

            missing, accepted = [], set()
            chunks = list(mod.load_chunks_from_directory(
                base, no_output=missing, accepted_output_tdocs=accepted,
                tdoc_numbers={number}))
            check(f"{wg} TDoc 선택은 비대상 손상 JSON과 누락 산출물을 읽지 않는다",
                  len(chunks) == 1 and accepted == {number} and missing == []
                  and chunks[0]["meetingId"] == meeting)

            cfg = mod.Config(parsed_base=base, batch_size=1)
            managers, embedding_clients, embedding_calls, collection_calls = [], [], [], []
            collection_points = {0: "unselected existing point"}
            class IncrementalManager(StubQdrant):
                def create_collection(self, recreate=False, chunk_type="all"):
                    collection_calls.append((recreate, chunk_type))
                def upsert_points(self, points):
                    super().upsert_points(points)
                    collection_points.update({point.id: point.payload for point in points})
            def manager_factory(_config):
                manager = IncrementalManager(set(), cfg.embedding_dim)
                managers.append(manager)
                return manager
            class IncrementalEmbedding(StubEmbedding):
                def __init__(self, _config):
                    super().__init__(cfg.embedding_dim)
                    embedding_clients.append(self)
                def embed_texts(self, texts):
                    embedding_calls.append(tuple(texts))
                    return super().embed_texts(texts)
            mod.QdrantManager = manager_factory
            mod.EmbeddingClient = IncrementalEmbedding
            original_bytes = output.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()):
                status = mod.load_incremental(cfg, [number])
            check(f"{wg} 실제 TDoc 증분 적재는 선택한 전자회의 문서만 upsert한다",
                  status == 0 and len(managers) == 1
                  and {point.id for point in managers[0].upserted}
                  == {mod.generate_point_id(number, 1)}
                  and collection_points[0] == "unselected existing point"
                  and output.read_bytes() == original_bytes)

            for contents in ([], [""], [" \t\n"]):
                changed = dict(body, chunks=[dict(body["chunks"][0], content=text)
                                             for text in contents])
                output.write_text(json.dumps(changed), encoding="utf-8")
                before_bytes = output.read_bytes()
                before_points = dict(collection_points)
                before_calls = (len(managers), len(embedding_clients),
                                len(embedding_calls), len(collection_calls))
                with contextlib.redirect_stdout(io.StringIO()):
                    status = mod.load_incremental(cfg, [number])
                check(f"{wg} 증분 선택 본문 {contents!r}는 client·컬렉션·임베딩 호출 전에 거절한다",
                      status == 1 and before_calls ==
                      (len(managers), len(embedding_clients), len(embedding_calls), len(collection_calls))
                      and collection_points == before_points
                      and output.read_bytes() == before_bytes)

            output.write_bytes(original_bytes)
            before_points = dict(collection_points)
            previous_embeddings = len(embedding_calls)
            # 실제 소유권 함수에 합성 회의 선언만 더해 유효 입력의 전량 제외를 재현한다.
            with mock.patch.dict(mod.drop_misplaced.__globals__["DECLARED_OWNER"],
                                 {number: (f"{wg}#998", "synthetic owner declaration")}):
                with contextlib.redirect_stdout(io.StringIO()):
                    status = mod.load_incremental(cfg, [number])
            check(f"{wg} 유효 문서가 선언된 소유 회의 규칙으로 전부 제외되면 정상 건너뛰기를 유지한다",
                  status == 0 and managers[-1].upserted == []
                  and len(embedding_calls) == previous_embeddings
                  and collection_points == before_points
                  and output.read_bytes() == original_bytes)

            previous_managers = len(managers)
            output.write_text("{selected damaged", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                status = mod.load_incremental(cfg, [number])
            check(f"{wg} 선택 문서의 손상 JSON은 DB 생성 전에 실패한다",
                  status == 1 and len(managers) == previous_managers)
            output.unlink()
            with contextlib.redirect_stdout(io.StringIO()):
                status = mod.load_incremental(cfg, [number])
            check(f"{wg} 선택 문서의 누락 산출물은 DB 생성 전에 실패한다",
                  status == 1 and len(managers) == previous_managers)


def main() -> int:
    for wg in WGS:
        run_load_boundaries(wg)
    run_incremental_selection_boundaries()
    for wg in WGS:
        run_case(wg)
    check_sources()
    for wg in WGS:
        run_sibling_case(wg)
    for phase in (8, 9):
        for wg in WGS:
            run_other_phase_boundaries(wg, phase)
    check_sibling_sources()

    print()
    for label, ok, detail in RESULTS:
        print(f"  {'✅' if ok else '❌'} {label}" + (f" — {detail}" if not ok else ""))

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 통과")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
