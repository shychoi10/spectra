# -*- coding: utf-8 -*-
"""check_feature_ui_view 의 반증력 시험.

선언을 따르는 최소 뷰에서 판정 행의 PASS를 확인한 뒤, 입력을 한 곳씩 바꿔
해당 행이 FAIL로 전환되는지 확인한다. 원문 문서와 UI 데이터의 일치 여부를 양방향으로 대조한다.

시험 데이터의 디렉터리 이름·데이터 파일 접두사·데이터 등록 함수와 공통 표의 키는
게이트 모듈의 상수에서 읽는다. 형식을 테스트에 별도로 고정하면 운영 형식이 바뀌어도
테스트가 이전 형식만 검사할 수 있기 때문이다.

경계 조건도 확인한다. UI가 없는 feature는 SKIP이며 판정 부재에 대한 FAIL을 추가하지 않는다.
케이스 트리 밖 디렉토리를 직접 지정하면 상속 행은 SKIP이다.

실제 케이스 트리는 읽지 않는다 — 산출물은 전부 `tempfile` 안에서 만들고 지운다.
본문 검색은 설치된 Node로 실제 `feature_ui_assets.VIEW_JS`를 실행해 함께 검증한다.

실행: python3 scripts/capability/feature-planning/test_ui_view_gate.py
exit 0 = 모든 판정 행이 자기 결함을 잡음, exit 1 = 놓친 행 있음.
"""
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_feature_ui_view as G  # noqa: E402
import planning_common  # noqa: E402
import plan_doc as P  # noqa: E402
import feature_ui_assets as assets  # noqa: E402

OWNER = "owner_a"
CHAPTER = "aa"
ANCHOR = "38.000-1.2.3"
CASE_ID = "ui_probe"
PAGE = "# 시험 지면\n\n한 문장.\n"
HEAD_PART = ("## 1. 머리\n\n한 문장.\n\n"
             "### 1.1 첫 절\n\n한 문장.\n\n"
             "### 1.2 둘째 절\n\n한 문장.\n")
PARTS_DIR = Path(P.PLAN_NAME).stem

# VIEW_JS의 필드 이름은 shell의 자료 필드와 일치해야 한다.
# view.fields_backed 변이는 이 대응을 변경한다.
VIEW_JS = """var D = window.FEATURE_UI;
D.__part = function (key, payload) { D[key] = payload; };
function needTable(name, cb) { cb(D['%s' + name]); }
function load() { needTable('%s', render); needTable('%s', render); }
function render() {
  return [D.case_id, D.sha256, D.source_dir, D.chapters,
          D.groups, D.counts, D.item_chapters, D.judgment_chapters];
}
function %s(key, label, p) {
  return (p.blocks || []).map(function (b) { return [label, key, b.text]; });
}
function find() {
  return (D.chapters || []).map(function (c) { return %s(c.key, c.head, D[c.key]); });
}
function labels() {
  return ['이 화면은 케이스 한 벌을 읽습니다', '근거를 찾아 읽은 표준의 종류'];
}
""" % (G.model.PART_KINDS["table"], G.ANCHORS_KEY, G.SEARCH_KEY,
       G.BODY_SCAN_FN, G.BODY_SCAN_FN)

# 케이스 색인 HTML의 링크 클래스·검색 입력 ID·검색 경로는 게이트 모듈에서 읽는다.
INDEX_HTML = """<title>케이스 색인</title>
<input id="%s" type="search">
<a class="%s" href="%s/index.html">열람</a>
<script>
var v = document.getElementById('%s').value, base = 'x';
door.setAttribute('href', v ? base + '%s' + encodeURIComponent(v) : base);
</script>
""" % (G.INDEX_QUERY_ID, G.INDEX_DOOR_CLASS, G.UI_DIR,
       G.INDEX_QUERY_ID, G.SEARCH_ROUTE)


# ---------------------------------------------------------------------------
# 합성 문서와 UI 데이터
# ---------------------------------------------------------------------------

def _chapter_decl(case_root: Path) -> dict:
    """원문 문서에서 읽은 장 번호·제목·절 순서로 시험용 장 선언을 구성한다."""
    ol = G.model.outline((case_root / PARTS_DIR / "00_head.md")
                         .read_text(encoding="utf-8").splitlines())
    top = next((e for e in ol if e["level"] <= 2), {"num": "", "title": "", "anchor": ""})
    # 탐색 메뉴와 장 데이터가 같은 장 키를 사용하도록 CHAPTER를 공유한다.
    return {"key": CHAPTER, "file": "00_head.md", "title": "머리",
            "num": top["num"], "head": top["title"], "anchor": top["anchor"],
            "sections": [{"n": e["num"], "t": e["title"], "a": e["anchor"]}
                         for e in ol if e["level"] == 3]}


def shell(case_root: Path, **over) -> dict:
    """UI 기본 데이터에 포함될 선언을 구성한다."""
    d = {
        "case_id": CASE_ID,
        "sha256": planning_common.sha256_file(case_root / P.PLAN_NAME),
        "source_dir": "../" + PARTS_DIR,
        "chapters": [_chapter_decl(case_root)],
        "groups": [{"id": OWNER, "surface": "담당 갑", "chapter": CHAPTER}],
        "counts": {"rows": [{"owner": OWNER, "chapter": CHAPTER,
                             "declared": 2, "measured": 2, "agree": True}]},
        "item_chapters": [CHAPTER],
        "judgment_chapters": {"open": [CHAPTER]},
    }
    d.update(over)
    return d


def put_part(ui: Path, kind: str, key: str, payload: dict, declare: str = "") -> None:
    """장 또는 공통 표의 데이터 파일을 `model`의 파일명 규칙에 따라 작성한다.

    `declare`를 주면 파일명과 다른 등록 키를 사용해 키 불일치 입력을 만든다.
    """
    stem = G.model.part_stem(kind, key)
    (ui / (G.model.PART_PREFIX + stem + ".js")).write_text(
        "window.FEATURE_UI.__part(%s, %s);\n"
        % (json.dumps(declare or stem, ensure_ascii=False),
           json.dumps(payload, ensure_ascii=False)),
        encoding="utf-8")


# 화면 문장 변이에 사용할 금지 조어를 coined_terms 선언에서 선택한다.
_HANGUL_RUN = re.compile(r"[가-힣]+")
COINED = next(str(t["term"]) for t in P.audience_vocabulary()["coined_terms"]
               if isinstance(t, dict) and _HANGUL_RUN.fullmatch(str(t.get("term") or "")))


def write_ui(ui: Path, case_root: Path, flags: frozenset) -> None:
    ui.mkdir(parents=True, exist_ok=True)
    (ui / "index.html").write_text("<title>시험</title>\n", encoding="utf-8")
    if "drop_css" not in flags:
        (ui / "view.css").write_text(".top { margin: 0; }\n", encoding="utf-8")
    js = VIEW_JS
    if "no_table_call" in flags:
        js = js.replace("needTable('", "noTable('")
    if "no_body_scan" in flags:
        js = js.replace("function " + G.BODY_SCAN_FN, "function noBody")
    if "no_body_call" in flags:
        js = js.replace(G.BODY_SCAN_FN + "(c.key", "noBody(c.key")
    if "unbacked_field" in flags:
        js += "function extra() { return D.absent_field; }\n"
    if "reader_coined" in flags:
        js += "function leak() { return '이 %s은 규칙을 지켰습니다'; }\n" % COINED
    if "reader_comment" in flags:
        js += "/* 이 %s은 규칙을 지켰습니다 — 주석은 독자가 읽는 자리가 아니다 */\n" % COINED
    if "reader_mute" in flags:
        js = _HANGUL_RUN.sub("x", js)
    (ui / "view.js").write_text(js, encoding="utf-8")

    over = {}
    if "bad_sha" in flags:
        over["sha256"] = "0" * 64
    if "bad_seat" in flags:
        over["case_id"] = "다른_케이스"
    if "count_declared" in flags:
        over["counts"] = {"rows": [{"owner": OWNER, "chapter": CHAPTER,
                                    "declared": 3, "measured": 2, "agree": True}]}
    if "drop_field" in flags:
        over["groups"] = None
    if flags & {"outline_num", "outline_head", "outline_sections",
                "outline_anchor", "outline_no_chapters"}:
        ch = _chapter_decl(case_root)
        if "outline_num" in flags:
            ch["num"] = "9"
        if "outline_head" in flags:
            ch["head"] = "다른 머리"
        if "outline_sections" in flags:
            ch["sections"] = ch["sections"][:-1]
        if "outline_anchor" in flags:
            ch["sections"][0]["a"] = "s-9-9"
        over["chapters"] = [] if "outline_no_chapters" in flags else [ch]
    body = shell(case_root, **over)
    if "drop_field" in flags:
        del body["groups"]
    (ui / G.SHELL_NAME).write_text(
        "window.FEATURE_UI = %s;\n" % json.dumps(body, ensure_ascii=False), encoding="utf-8")

    n_items = 1 if "count_shipped" in flags else 2
    items = [{"o": OWNER, "t": "문장 %d" % i} for i in range(n_items)]
    # 장 데이터에는 항목과 원문 본문을 함께 넣어 본문 검색 경로를 검사한다.
    # 헤딩 앵커 ID는 모델이 원문에서 읽은 목차 값을 사용한다.
    ch = _chapter_decl(case_root)
    blocks = [{"t": "h", "lv": 2, "num": ch["num"], "ttl": ch["head"], "text": ch["head"],
               "anchor": "" if "head_no_anchor" in flags else ch["anchor"]},
              {"t": "p", "text": "본문 한 문장."}]
    if "blocks_no_head" in flags:
        blocks = [b for b in blocks if b["t"] != "h"]
    if "chapter_empty_blocks" in flags:
        blocks = []
    if "drop_part" not in flags:
        body = ({"columns": [], "rows": []} if "chapter_wears_table" in flags
                else {"items": items, "judgments": [], "blocks": blocks})
        if "chapter_lacks_blocks" in flags:
            del body["blocks"]
        put_part(ui, "chapter", CHAPTER, body,
                 declare="other" if "key_mismatch" in flags else "")
    if "orphan_part" in flags:
        put_part(ui, "chapter", "zz", {"items": [], "judgments": [], "blocks": []})
    if "idle_table" in flags:
        put_part(ui, "table", "zz", {"rows": []})
    if "no_namespace" in flags:
        (ui / (G.model.PART_PREFIX + "zz.js")).write_text(
            'window.FEATURE_UI.__part("zz", {});\n', encoding="utf-8")

    if "empty_owners" in flags:
        owners = []
    elif "unknown_owner" in flags:
        owners = ["zzz"]
    else:
        owners = [OWNER]
    an = {"columns": ["이름", "담당"],
          "rows": [{"name": ANCHOR, "owners": owners,
                    "sites": [{"owner": owners[0] if owners else OWNER, "coord": "1.2"}]}]}
    if "table_wears_chapter" in flags:
        an["items"] = []
    put_part(ui, "table", G.ANCHORS_KEY, an)
    route = "#/c/%s/i/%d" % (CHAPTER, 9 if "dead_route" in flags else 0)
    if "drop_table" not in flags:
        put_part(ui, "table", G.SEARCH_KEY, {"rows": [["문장 0", route, "본문"]]})


def build(root: Path, flags=frozenset()) -> Path:
    """정상 UI 데이터와 이를 사용하는 합성 케이스를 만든다.

    기준 입력에서는 케이스 디렉터리명과 조회 기록의 case_id를 일치시킨다.
    `bad_seat` 변이는 두 값이 다른 입력을 게이트가 거절하는지 검사한다.
    """
    (root / PARTS_DIR).mkdir(parents=True, exist_ok=True)
    (root / P.PLAN_NAME).write_text(PAGE, encoding="utf-8")
    (root / PARTS_DIR / "00_head.md").write_text(HEAD_PART, encoding="utf-8")
    if "no_declaration" in flags:
        log = {"provenance": {"answer_sha256": planning_common.sha256_file(root / P.PLAN_NAME)}}
    else:
        log = {"case_id": CASE_ID,
               "provenance": {"answer_sha256": planning_common.sha256_file(root / P.PLAN_NAME)}}
    (root / P.LOG_NAME).write_text(json.dumps(log, ensure_ascii=False), encoding="utf-8")
    if "no_view" not in flags:
        write_ui(root / G.UI_DIR, root, flags)
    write_index(root.parent, flags)
    # Independent source declaration for this synthetic one-chapter fixture.
    # The production navigation parser is exercised separately; never derive this from UI data.
    (root / "source-counts.json").write_text(json.dumps({"rows": [{"owner": OWNER, "chapter": CHAPTER, "declared": 2}], "notes": []}), encoding="utf-8")
    return root


def write_index(cases_root: Path, flags=frozenset()) -> None:
    """케이스 상위 디렉토리에 여러 케이스를 연결하는 색인을 작성한다."""
    if "no_index" in flags:
        return
    html = INDEX_HTML
    if "index_no_query" in flags:
        html = html.replace('id="%s"' % G.INDEX_QUERY_ID, 'id="other"')
    if "index_no_door" in flags:
        html = html.replace('class="%s"' % G.INDEX_DOOR_CLASS, 'class="other"')
    if "index_no_handover" in flags:
        html = html.replace("'%s' + encodeURIComponent(v)" % G.SEARCH_ROUTE, "base")
    if "index_coined" in flags:
        html = html.replace(">열람<", ">%s 열람<" % COINED)
    if "reader_mute" in flags:
        html = _HANGUL_RUN.sub("x", html)
    (cases_root / "index.html").write_text(html, encoding="utf-8")


_LINE = re.compile(r"^\[(PASS|FAIL|SKIP)\]\s+\S+\s+(.*?) — ")


def run(case_dir: Path, patch=None) -> tuple[dict, int]:
    """실제 main의 판정 행과 종료 코드를 함께 반환한다."""
    argv, buf, restore = sys.argv, io.StringIO(), None
    sys.argv = ["check_feature_ui_view.py", "--case-dir", str(case_dir)]
    # 색인 검사는 --case-dir와 별도로 CASES_ROOT를 사용한다.
    # 실제 케이스 트리 대신 임시 색인 HTML을 검사하도록 해당 루트도 변경한다.
    cases_root = G.CASES_ROOT
    G.CASES_ROOT = Path(case_dir).parent
    source_counts = G.model.counts_agree
    G.model.counts_agree = lambda root: json.loads((root / "source-counts.json").read_text(encoding="utf-8"))
    try:
        if patch:
            restore = patch()
        with contextlib.redirect_stdout(buf):
            exit_code = G.main()
    finally:
        sys.argv = argv
        G.CASES_ROOT = cases_root
        G.model.counts_agree = source_counts
        if restore:
            restore()
    out = {}
    for ln in buf.getvalue().split("\n"):
        m = _LINE.match(ln)
        if m:
            check = m.group(2).strip().split("/")[-1]
            if check in out:
                raise AssertionError(f"판정 행 중복: {check}")
            out[check] = m.group(1)
    return out, exit_code


ROWS = ("artifact.delivery_resolved", "artifact.ui_present", "view.not_stale",
        "view.fields_backed", "view.payloads_complete", "view.part_shape_matches_kind",
        "view.outline_matches_page", "view.counts_agree", "view.owner_resolved",
        "view.links_resolve", "view.search_reads_body", "view.index_hands_over_query",
        "view.reader_words")

CASES = []


def case(name, check, flags=frozenset(), mut=None, patch=None):
    CASES.append((name, check, frozenset(flags), mut, patch))


# --- 조회 기록과 케이스 ID ------------------------------------------------------------
case("조회 기록 파일이 없다", "artifact.delivery_resolved",
     mut=lambda root: (root / P.LOG_NAME).unlink())
case("조회 기록에 case_id가 없다", "artifact.delivery_resolved",
     flags={"no_declaration"})
case("조회 기록의 JSON 형식이 잘못됐다", "artifact.delivery_resolved",
     mut=lambda root: (root / P.LOG_NAME).write_text("{", encoding="utf-8"))


# --- UI 필수 파일과 기본 데이터 --------------------------------------------------------------
case("UI 필수 파일 하나가 빠졌다", "artifact.ui_present", flags={"drop_css"})
case("UI 기본 데이터가 필요한 등록 형식을 따르지 않는다", "artifact.ui_present",
     mut=lambda root: (root / G.UI_DIR / G.SHELL_NAME).write_text(
         "{}\n", encoding="utf-8"))

# --- 문서 변경 후 갱신되지 않은 뷰 ------------------------------------------------------------------
case("UI에 기록된 원문 SHA가 현재 원문과 다르다", "view.not_stale", flags={"bad_sha"})
case("케이스 디렉터리명과 UI의 case_id가 다르다", "view.not_stale", flags={"bad_seat"})

# --- UI 필드와 기본 데이터의 대응 --------------------------------------------------------------
case("UI 코드가 기본 데이터에 없는 필드를 읽는다", "view.fields_backed", flags={"unbacked_field"})
case("UI 기본 데이터에서 필수 필드 하나가 빠졌다", "view.fields_backed", flags={"drop_field"})

# --- 데이터 파일 누락·미사용·등록 키 검사 --------------------------------------------------------------
case("목차에 선언된 장 데이터 파일이 없다", "view.payloads_complete", flags={"drop_part"})
case("목차에 선언되지 않은 장 데이터 파일이 남았다", "view.payloads_complete", flags={"orphan_part"})
case("데이터 등록 키가 파일명에 해당하는 키와 다르다", "view.payloads_complete",
     flags={"key_mismatch"})
case("데이터 파일명에 장·공통 표 구분 접두사가 없다", "view.payloads_complete",
     flags={"no_namespace"})
case("UI 코드가 요청하는 공통 표 데이터 파일이 없다", "view.payloads_complete",
     flags={"drop_table"})
case("UI 코드가 요청하지 않는 공통 표 데이터 파일이 남았다", "view.payloads_complete",
     flags={"idle_table"})
case("UI 코드에 공통 표 요청 호출이 없어 파일 목록을 대조할 수 없다",
     "view.payloads_complete", flags={"no_table_call"})

# --- 장 데이터와 공통 표의 형식 --------------------------------------------------------------
case("장 데이터 파일에 공통 표 형식의 데이터가 들어 있다",
     "view.part_shape_matches_kind", flags={"chapter_wears_table"})
case("장 데이터에서 blocks 필드가 빠졌다", "view.part_shape_matches_kind",
     flags={"chapter_lacks_blocks"})
case("공통 표 데이터에 장 전용 필드가 들어 있다", "view.part_shape_matches_kind",
     flags={"table_wears_chapter"})
case("공통 표 데이터에서 rows 필드가 빠졌다", "view.part_shape_matches_kind",
     mut=lambda root: (root / G.UI_DIR / (G.model.PART_PREFIX
                                          + G.model.part_stem("table", G.SEARCH_KEY)
                                          + ".js")).write_text(
         'window.FEATURE_UI.__part("%s", {});\n'
         % G.model.part_stem("table", G.SEARCH_KEY), encoding="utf-8"))

# --- 원문 목차와 UI 목차의 일치 --------------------------------------------------------------
case("UI 목차의 장 번호가 원문과 다르다", "view.outline_matches_page",
     flags={"outline_num"})
case("UI 목차의 장 제목이 원문과 다르다", "view.outline_matches_page",
     flags={"outline_head"})
case("UI 목차에서 원문의 절 하나가 빠졌다", "view.outline_matches_page",
     flags={"outline_sections"})
case("UI 목차의 절 anchor가 원문 머리글의 anchor와 다르다", "view.outline_matches_page",
     flags={"outline_anchor"})
case("UI 목차의 chapters가 비어 있어 원문과 대조할 수 없다",
     "view.outline_matches_page", flags={"outline_no_chapters"})
case("원문 머리글이 바뀌었지만 UI 목차는 이전 값이다", "view.outline_matches_page",
     mut=lambda root: (root / PARTS_DIR / "00_head.md").write_text(
         "## 2. 바뀐 머리\n\n한 문장.\n", encoding="utf-8"))
case("원문에 목차를 대조할 머리글이 없다", "view.outline_matches_page",
     mut=lambda root: (root / PARTS_DIR / "00_head.md").write_text(
         "한 문장.\n", encoding="utf-8"))


# --- 원문 선언·실측·장 항목 수의 대조 ----------------------------------------------------------------
case("UI에 기록된 선언 수와 실측 수가 다르다", "view.counts_agree",
     flags={"count_declared"})
case("UI에 기록된 실측 수와 장 데이터의 항목 수가 다르다", "view.counts_agree",
     flags={"count_shipped"})

case("UI 내부의 선언 수·실측 수·항목 수는 같지만 원문 선언 수와 다르다", "view.counts_agree",
     mut=lambda root: (root / "source-counts.json").write_text(json.dumps({"rows": [{"owner": OWNER, "chapter": CHAPTER, "declared": 3}], "notes": []}), encoding="utf-8"))

# --- 담당자 식별자 검사 --------------------------------------------------------------
case("표준 항목의 owners 목록이 비었다", "view.owner_resolved", flags={"empty_owners"})
case("표준 항목의 owners에 등록되지 않은 담당자 ID가 있다", "view.owner_resolved", flags={"unknown_owner"})

# --- 원문 파일과 검색 결과 링크 검사 --------------------------------------------------------------
case("목차에 선언된 원문 파일 하나가 없다", "view.links_resolve",
     mut=lambda root: (root / PARTS_DIR / "00_head.md").unlink())
case("source_dir가 가리키는 원문 디렉터리가 없다", "view.links_resolve",
     mut=lambda root: shutil.rmtree(root / PARTS_DIR))
case("검색 결과가 없는 항목을 가리킨다", "view.links_resolve", flags={"dead_route"})


# --- 본문 검색 함수·호출·블록 검사 -------------------------------------------------------
case("UI 코드에 본문 검색 함수가 정의되지 않았다",
     "view.search_reads_body", flags={"no_body_scan"})
case("본문 검색 함수는 있지만 장별 호출이 없다", "view.search_reads_body",
     flags={"no_body_call"})
case("장 데이터의 blocks 목록이 비었다", "view.search_reads_body",
     flags={"chapter_empty_blocks"})
case("장 데이터의 머리글에 anchor가 없다", "view.search_reads_body",
     flags={"head_no_anchor"})
case("본문 블록에 머리글이 없어 anchor를 검사할 수 없다",
     "view.search_reads_body", flags={"blocks_no_head"})
case("본문 검색을 검사할 장 데이터 파일이 없다",
     "view.search_reads_body", flags={"drop_part"})

# --- 케이스 색인의 검색어 전달 검사 ---------------------------------------------------
case("케이스 색인 HTML 파일이 없다", "view.index_hands_over_query", flags={"no_index"})
case("케이스 색인에 검색어 입력 요소가 없다", "view.index_hands_over_query",
     flags={"index_no_query"})
case("케이스 색인에 UI로 연결되는 링크가 없다",
     "view.index_hands_over_query", flags={"index_no_door"})
case("검색 입력은 있지만 검색어를 케이스 링크에 전달하는 코드가 없다",
     "view.index_hands_over_query", flags={"index_no_handover"})


# --- 화면에 표시되는 문장의 어휘 검사 ---------------------------------------------
def _patch_unknown_scope():
    """검사기가 인식하지 못하는 화면 scope를 선언해 거부 분기를 검사한다."""
    orig = P.screen_surfaces

    def stub():
        d = dict(orig())
        d["surfaces"] = [{"path": "ui/view.js", "scope": "어디에도",
                          "read": "js_string_literals"}]
        return d

    P.screen_surfaces = stub

    def restore():
        P.screen_surfaces = orig

    return restore


case("UI에 표시되는 문장에 금지 조어가 포함됐다", "view.reader_words",
     flags={"reader_coined"})
case("케이스 색인의 링크 문구에 금지 조어가 포함됐다", "view.reader_words",
     flags={"index_coined"})
case("UI에서 어휘를 검사할 한국어 문장을 추출하지 못했다",
     "view.reader_words", flags={"reader_mute"})
case("화면 어휘 검사 설정에 지원되지 않는 scope가 있다", "view.reader_words",
     patch=_patch_unknown_scope)


# --- UI가 존재하지만 모든 검사가 SKIP인 입력 -------------------------------------------
def _patch_all_skip():
    """뷰는 존재하지만 모든 검사 행이 SKIP인 입력을 만들어 무판정 보호 분기를 검사한다."""
    orig = G.check_case

    def stub(target):
        _, case_root, _ = orig(target)
        return ([("view.not_stale", "blocking", "SKIP", "시험")], case_root, True)

    G.check_case = stub

    def restore():
        G.check_case = orig

    return restore


case("뷰는 있는데 blocking 검사가 전부 SKIP", "case.nothing_adjudicated",
     patch=_patch_all_skip)


def body_search_runtime(js=None) -> None:
    """실제 JS 전체를 Node에서 실행해 표 검색과 항목 중복 제거를 함께 검증한다."""
    source = assets.VIEW_JS if js is None else js
    startup = "route();\n})();"
    if source.count(startup) != 1:
        raise ValueError("실제 UI 코드의 최초 route 호출을 한 곳으로 식별하지 못했다")
    source = source.replace(startup, "window.probe = {bodyRows: bodyRows, "
                            "searchCorpus: searchCorpus, siteRoute: siteRoute, "
                            "uniq: uniq, tableOf: tableOf, kv: kv, parse: parse, "
                            "decodeRoute: decodeRoute, sourceLink: sourceLink, "
                            "showBackref: showBackref};\n})();")
    result = subprocess.run(["node", "-e", r"""
const assert = require('node:assert/strict');
const source = require('node:fs').readFileSync(0, 'utf8');
const chapter = {key: 'aa', num: '1', head: '시험 장', file: '01.md'};
const data = {groups: [{id: 'owner_a', chapter: 'aa'}], axes: [], chapters: [chapter], sha256: ''};
const window = {FEATURE_UI: data, addEventListener() {}};
class Element {
  constructor() { this.children = []; this._text = ''; }
  get textContent() { return this._text; }
  set textContent(value) { this._text = String(value); this.children = []; }
  appendChild(child) { this.children.push(child); return child; }
  setAttribute(key, value) { this[key] = value; }
  addEventListener() {}
}
const elements = Object.create(null);
const document = {
  getElementById(id) { return elements[id] || (elements[id] = new Element()); },
  createElement() { return new Element(); },
  createTextNode(text) { const e = new Element(); e.textContent = text; return e; }
};
const location = {hash: '#/'};
new Function('window', 'document', 'location', source)(window, document, location);
const probe = window.probe;
assert.deepEqual(probe.uniq(['constructor', 'toString', '__proto__', 'constructor', 'normal']),
                 ['constructor', 'toString', '__proto__', 'normal'],
                 'content names are deduplicated without inherited object properties');
const cells = probe.tableOf(['n', 'flag', 'missing'], [{n: 0, flag: false}])
  .children[0].children[1].children[0].children;
assert.deepEqual(cells.map(e => e.textContent), ['0', 'false', ''], 'zero and false remain visible');
assert.notEqual(probe.kv('count', 0), null, 'detail zero remains visible');
assert.notEqual(probe.kv('flag', false), null, 'detail false remains visible');
assert.equal(probe.kv('empty', ''), null, 'empty detail stays omitted');
assert.equal(probe.sourceLink('aa', 0).children[1].textContent, '01.md · 1행',
             'zero-based first line has its displayed line number');
assert.equal(probe.sourceLink('aa', null).children[1].textContent, '01.md');
location.hash = '#/c/aa?q=%E0%A4%A&tab=doc';
assert.equal(probe.parse().opt.q, '%E0%A4%A', 'malformed query text remains readable');
assert.equal(probe.parse().opt.tab, 'doc', 'later options still parse');
assert.equal(probe.decodeRoute('%'), '%', 'literal percent search does not crash');
assert.equal(probe.decodeRoute('%ED%95%9C%EA%B8%80%20%25'), '한글 %', 'encoded search still decodes');
function textOf(e) { return String(e.textContent) + e.children.map(textOf).join(''); }
data.__part('x-backrefs', {error: 'x-backrefs'});
probe.showBackref('example');
assert.match(textOf(elements.detail), /불러오지 못/, 'failed backrefs display their loading error');
assert.doesNotMatch(textOf(elements.detail), /0곳/, 'failed loading is not shown as zero evidence');
data.__part('x-backrefs', {map: {}});
probe.showBackref('constructor');
assert.match(textOf(elements.detail), /0곳/, 'unknown prototype-like evidence has zero real references');
assert.equal(probe.siteRoute({owner: 'owner_a', coord: '4.2.3'}),
             '#/c/aa?tab=doc&sec=s-4-2-3', 'source site opens its exact document section');
assert.equal(probe.siteRoute({owner: 'unknown', coord: '4.2.3'}), '',
             'unresolved owner produces no invented document link');
const heading = {t: 'h', text: '1.1 시험 절', num: '1.1', ttl: '시험 절', anchor: 's-1-1'};
const route = '#/c/aa?tab=doc&sec=s-1-1';
const headRow = ['시험 장', route, heading.text, '1.1'];
function payload(items, rows) {
  return {items: items.map(t => ({t})), judgments: [],
          blocks: [heading, {t: 'table', columns: ['첫 칸', '둘째 칸'], rows}]};
}
function expectRows(name, items, rows, texts) {
  assert.deepEqual(probe.bodyRows('aa', '시험 장', payload(items, rows)),
    [headRow, ...texts.map(t => ['시험 장', route, t, '1.1 시험 절'])], name);
}
expectRows('duplicate first cell keeps unique second cell', ['기존 항목'],
           [['기존 항목', 'Unique searchable sentence']], ['기존 항목 · Unique searchable sentence']);
expectRows('duplicate last cell keeps unique first cell', ['기존 항목'],
           [['또 다른 고유 문장', '기존 항목']], ['또 다른 고유 문장 · 기존 항목']);
expectRows('only exact trimmed item text is covered', [' 기존 항목 '],
           [[' 기존 항목 ', '기존 항목의 추가 조건']], ['기존 항목 · 기존 항목의 추가 조건']);
expectRows('all nonempty cells covered by different items stay deduplicated', ['기존 항목', '다른 항목'],
           [[' 기존 항목 ', '다른 항목'], ['기존 항목', '', null], ['다른 항목']], []);
expectRows('empty rows emit no search result', ['기존 항목'], [[], ['', '  ', null], null], []);
expectRows('table without items keeps its text', [], [[' 독립 문장 ', null]], ['독립 문장']);
expectRows('object prototype names are unique text', ['기존 항목'],
           [['기존 항목', 'constructor'], ['toString', '__proto__']],
           ['기존 항목 · constructor', 'toString · __proto__']);
expectRows('object prototype names can also be covered items', ['constructor', 'toString', '__proto__'],
           [['constructor', 'toString'], ['__proto__', null]], []);

const mixed = payload(['기존 항목'], [['기존 항목', 'Unique searchable sentence'], ['기존 항목', null]]);
data.__part('ch-aa', mixed);
const indexed = ['항목', '#/c/aa/i/0', '기존 항목', '담당'];
data.__part('x-search', {rows: [indexed], total: 1});
let calls = 0;
probe.searchCorpus((rows, bad) => {
  calls += 1;
  assert.deepEqual(bad, [], 'synthetic chapter and index both loaded');
  assert.deepEqual(rows, [indexed,
    ['1. 시험 장', route, heading.text, '1.1'],
    ['1. 시험 장', route, '기존 항목 · Unique searchable sentence', '1.1 시험 절']],
    'search corpus keeps indexed item once and exposes the unique sibling cell with its document route');
});
assert.equal(calls, 1, 'search corpus completes exactly once');
console.log('[OK] 실제 JS 검색 — 표 경계 8건 + 색인·본문 통합 1건');
"""], input=source, text=True, capture_output=True, check=True)
    print(result.stdout.strip())


def ui_publication_runtime() -> None:
    """실제 분할·수집·저장 경로에서 이전 UI와 사용자 파일의 보존을 확인한다."""
    from unittest.mock import patch
    import build_feature_ui as builder
    import plan_split
    import common.atomic_io as atomic_io

    with tempfile.TemporaryDirectory(prefix="spectra-ui-publication-") as td:
        root = Path(td) / "case"
        root.mkdir()
        page = root / P.PLAN_NAME
        page.write_text("# Fixture\n\n## 1. Overview\n\nOne paragraph.\n", encoding="utf-8")
        (root / P.LOG_NAME).write_text(json.dumps({
            "case_id": root.name,
            "provenance": {"answer_sha256": planning_common.sha256_file(page)},
        }), encoding="utf-8")
        plan_split.write_split(root)
        builder.write_case(root)
        ui = root / builder.model.UI_DIR_NAME
        (ui / "notes.txt").write_text("user notes", encoding="utf-8")
        (ui / "data-user-notes.txt").write_text("user data notes", encoding="utf-8")
        (ui / "data-obsolete.js").write_text("old generated part", encoding="utf-8")

        def snapshot():
            return {p.name: p.read_bytes() for p in ui.iterdir() if p.is_file()}

        before = snapshot()
        with patch.object(builder, "shell_payload", side_effect=ValueError("render failure")):
            try:
                builder.write_case(root)
            except ValueError:
                pass
            else:
                raise AssertionError("렌더 오류를 놓쳤다")
        assert snapshot() == before

        rename = Path.rename
        for boundary in ("copy", "fsync", "move_old", "install"):
            for error in (OSError, KeyboardInterrupt):
                def fail_rename(source, target):
                    if (boundary == "move_old" and source == ui) or (
                            boundary == "install" and source.name == "next"):
                        raise error("controlled publication failure")
                    return rename(source, target)

                target = "copytree" if boundary == "copy" else "rename"
                if boundary == "fsync":
                    mocked = patch.object(atomic_io.os, "fsync", side_effect=error("controlled fsync"))
                elif boundary == "copy":
                    mocked = patch.object(builder.shutil, target, side_effect=error("controlled copy"))
                else:
                    mocked = patch.object(Path, target, fail_rename)
                with mocked:
                    try:
                        builder.write_case(root)
                    except error:
                        pass
                    else:
                        raise AssertionError(f"저장 오류를 놓쳤다: {boundary}/{error.__name__}")
                assert snapshot() == before, (boundary, error.__name__)
                assert not list(root.glob(".ui-build-*"))

        for boundary in ("move_old", "install"):
            for error in (OSError, KeyboardInterrupt):
                armed = True

                def fail_after_rename(source, target):
                    nonlocal armed
                    result = rename(source, target)
                    if armed and ((boundary == "move_old" and source == ui) or (
                            boundary == "install" and source.name == "next")):
                        armed = False
                        raise error("controlled interruption after rename")
                    return result

                with patch.object(Path, "rename", fail_after_rename):
                    try:
                        builder.write_case(root)
                    except error:
                        pass
                    else:
                        raise AssertionError("교체 직후 오류를 놓쳤다")
                assert snapshot() == before, (boundary, error.__name__)
                assert not list(root.glob(".ui-build-*"))

        def fail_install_and_restore(source, target):
            if source.name in {"next", "previous"}:
                raise OSError("controlled rename failure")
            return rename(source, target)

        with patch.object(Path, "rename", fail_install_and_restore):
            try:
                builder.write_case(root)
            except RuntimeError as exc:
                work, = root.glob(".ui-build-*")
                backup = work / "previous"
                assert str(backup) in str(exc) and backup.is_dir()
                assert {p.name: p.read_bytes() for p in backup.iterdir() if p.is_file()} == before
            else:
                raise AssertionError("복원 실패를 놓쳤다")
        backup.rename(ui)
        shutil.rmtree(work)

        builder.write_case(root)
        assert (ui / "notes.txt").read_text(encoding="utf-8") == "user notes"
        assert (ui / "data-user-notes.txt").read_text(encoding="utf-8") == "user data notes"
        assert not (ui / "data-obsolete.js").exists()
        expected = snapshot()
        builder.write_case(root)
        assert snapshot() == expected and not list(root.glob(".ui-build-*"))

        with patch.object(builder, "CASES_ROOT", root.parent):
            built = [builder.write_case(root)]
            index = builder.write_index(built)
            old_index = index.read_bytes()
            for error in (OSError, KeyboardInterrupt):
                with patch.object(atomic_io.os, "replace", side_effect=error("controlled index")):
                    try:
                        builder.write_index(built)
                    except error:
                        pass
                    else:
                        raise AssertionError("색인 저장 오류를 놓쳤다")
                assert index.read_bytes() == old_index
                assert not list(index.parent.glob(".index.html.*.tmp"))
            builder.write_index(built)
            assert index.read_bytes() == old_index
    print("[OK] 실제 UI 생성 — 오류·중단·복원 실패 보존, 재실행·색인 저장")


def input_contract_runtime() -> None:
    """실제 CLI에서 잘못된 자료를 거절하고, 복구 후 같은 케이스를 다시 검사한다."""
    from unittest.mock import patch

    with tempfile.TemporaryDirectory(prefix="spectra-ui-inputs-") as td:
        case = build(Path(td) / CASE_ID)
        ui = case / G.UI_DIR

        def healthy():
            got, code = run(case)
            assert code == 0 and all(got.get(row) == "PASS" for row in ROWS), got

        def rejected(check):
            got, code = run(case)
            assert code == 1 and got.get(check) == "FAIL", (check, code, got)
            write_ui(ui, case, frozenset())
            healthy()

        def put_shell(body):
            (ui / G.SHELL_NAME).write_text(
                "window.FEATURE_UI = " + json.dumps(body) + ";", encoding="utf-8")

        # 정상 개수와 값은 같아 보여도 JSON 자료형이 다른 입력을 통과시키지 않는다.
        for field, value in (("declared", 2.0), ("measured", 2.0), ("agree", "false"),
                             ("agree", 1), ("declared", True), ("measured", -1)):
            body = shell(case)
            body["counts"]["rows"][0][field] = value
            put_shell(body)
            rejected("view.counts_agree")
        body = shell(case)
        body["counts"]["rows"] *= 2
        put_shell(body)
        rejected("view.counts_agree")

        malformed = (("chapters", [1]), ("groups", [None]), ("groups", [{"id": None}]),
                     ("counts", []), ("counts", {"rows": [1]}),
                     ("item_chapters", "aa"), ("judgment_chapters", []),
                     ("judgment_chapters", {"open": [1]}),
                     ("chapters", [{"sections": [1]}]))
        for field, value in malformed:
            body = shell(case)
            body[field] = value
            put_shell(body)
            rejected("artifact.ui_present")

        for kind, key, payload in (
                ("chapter", CHAPTER, {"items": [1], "judgments": [], "blocks": []}),
                ("chapter", CHAPTER, {"items": [], "judgments": {}, "blocks": []}),
                ("chapter", CHAPTER, {"items": [], "judgments": [], "blocks": "text"}),
                ("table", G.ANCHORS_KEY, {"rows": [1]}),
                ("table", G.ANCHORS_KEY, {"rows": [{"owners": "owner_a"}]}),
                ("table", G.ANCHORS_KEY, {"rows": [{"sites": [1]}]}),
                ("table", G.SEARCH_KEY, {"rows": [1]}),
                ("table", G.SEARCH_KEY, {"rows": [["text", 1]]})):
            put_part(ui, kind, key, payload)
            rejected("view.payloads_complete")
        put_part(ui, "table", G.SEARCH_KEY,
                 {"rows": [["text", f"#/c/{CHAPTER}/i/" + "9" * 5000]]})
        rejected("view.links_resolve")

        chapter = ui / (G.model.PART_PREFIX + G.model.part_stem("chapter", CHAPTER) + ".js")
        source_page = case / PARTS_DIR / "00_head.md"
        index = case.parent / "index.html"
        files = ((ui / G.SHELL_NAME, "artifact.ui_present"),
                 (ui / "view.js", "artifact.ui_present"),
                 (chapter, "view.payloads_complete"),
                 (source_page, "view.outline_matches_page"),
                 (index, "view.index_hands_over_query"))
        for path, check in files:
            old = path.read_bytes()
            path.write_bytes(b"\xff")
            try:
                got, code = run(case)
                assert code == 1 and got.get(check) == "FAIL", (path, code, got)
            finally:
                path.write_bytes(old)
            healthy()

        original = Path.read_text
        for path, check in files:
            for error in (PermissionError, KeyboardInterrupt):
                def failing(p, *args, **kwargs):
                    if p.resolve() == path.resolve():
                        raise error("synthetic UI read failure")
                    return original(p, *args, **kwargs)
                with patch.object(Path, "read_text", failing):
                    if error is KeyboardInterrupt:
                        try:
                            run(case)
                        except KeyboardInterrupt:
                            pass
                        else:
                            raise AssertionError("중단이 정상 판정으로 처리됐다")
                    else:
                        got, code = run(case)
                        assert code == 1 and got.get(check) == "FAIL", (path, code, got)
                healthy()

        reads = []
        def counting(p, *args, **kwargs):
            if p == ui / "view.js":
                reads.append(p)
            return original(p, *args, **kwargs)
        with patch.object(Path, "read_text", counting):
            healthy()
        # 전체 어휘 검사 한 번과 케이스 검증용 스냅샷 한 번이다.
        assert len(reads) == 2, reads
        # 스냅샷은 케이스 검사 한 번에만 유효하며 다음 실행은 변경 내용을 읽는다.
        (ui / "view.js").write_text(VIEW_JS.replace("function bodyRows", "function noBody"),
                                    encoding="utf-8")
        rejected("view.search_reads_body")

        backup = case / "ui.saved"
        ui.rename(backup)
        try:
            for shape in ("file", "broken_link"):
                if shape == "file":
                    ui.write_text("not a directory", encoding="utf-8")
                else:
                    ui.symlink_to(case / "absent-ui")
                got, code = run(case)
                assert code == 1 and got.get("artifact.ui_present") == "FAIL", (shape, code, got)
                ui.unlink()
        finally:
            if ui.is_symlink() or ui.is_file():
                ui.unlink()
            backup.rename(ui)
        healthy()
    print("[OK] 실제 UI CLI — 자료형·중복·긴 경로·읽기 실패·중단·복구·실행별 스냅샷")


def model_input_runtime() -> None:
    """조회 기록과 목차의 항목 수를 실제 모델에서 읽고 UI 생성 전 검증한다."""
    from unittest.mock import patch
    import build_feature_ui as builder

    with tempfile.TemporaryDirectory(prefix="spectra-ui-model-") as td:
        case = build(Path(td) / CASE_ID)
        log = case / P.LOG_NAME
        original_log = log.read_bytes()
        before = {p.name: p.read_bytes() for p in (case / G.UI_DIR).iterdir()}
        malformed = ([1], True, None, "text", 3, {}, {"case_id": []},
                     {"case_id": True}, {"case_id": "   "})
        for value in malformed:
            log.write_text(json.dumps(value), encoding="utf-8")
            got, code = run(case)
            assert code == 1 and got.get("artifact.delivery_resolved") == "FAIL", (value, code, got)
            try:
                builder.write_case(case)
            except ValueError:
                pass
            else:
                raise AssertionError("형식이 잘못된 조회 기록으로 UI를 생성했다")
            assert {p.name: p.read_bytes() for p in (case / G.UI_DIR).iterdir()} == before
            log.write_bytes(original_log)
            assert run(case)[1] == 0

        for value in ([1], True, "text", 1):
            body = json.loads(original_log)
            body["provenance"] = value
            log.write_text(json.dumps(body), encoding="utf-8")
            try:
                G.model.delivery_check(case)
            except ValueError:
                pass
            else:
                raise AssertionError("provenance 형식 오류를 놓쳤다")
            log.write_bytes(original_log)
            assert G.model.delivery_check(case)["answer_sha256"] == planning_common.sha256_file(case / P.PLAN_NAME)

        original = Path.read_text
        reads = []
        def count_log(p, *args, **kwargs):
            if p == log:
                reads.append(p)
            return original(p, *args, **kwargs)
        with patch.object(Path, "read_text", count_log):
            collected = builder.collect(case)
        assert len(reads) == 1, reads
        assert collected["case_id"] == CASE_ID
        body = json.loads(original_log)
        body["case_id"] = "updated_case"
        log.write_text(json.dumps(body), encoding="utf-8")
        assert builder.collect(case)["case_id"] == "updated_case"
        log.write_bytes(original_log)

        nav = case / "navigation.md"
        part = {"key": "navigation", "path": nav}
        axis_map = dict(P.axis_map())
        axis_map["document_skeleton"] = {"navigation": {
            "columns": ["장", "수"], "count_column": "수"}}
        chapter_index = {CHAPTER: {"title": "시험 담당", "owner": OWNER}}
        with (patch.object(G.model, "parts", return_value=[part, {"key": CHAPTER}]),
              patch.object(G.model, "chapter_with", return_value="navigation"),
              patch.object(G.model, "chapter_index", return_value=chapter_index),
              patch.object(G.model, "items", return_value=[{}, {}]),
              patch.object(P, "axis_map", return_value=axis_map)):
            for value in ("2", "9" * 5000, "not_a_count", "2"):
                nav.write_text(f"| 장 | 수 |\n|---|---|\n| 시험 담당 | {value} |\n", encoding="utf-8")
                counts = G.model.counts_agree(case)
                if value == "2":
                    assert not counts["notes"] and counts["rows"] == [{
                        "owner": OWNER, "chapter": CHAPTER, "declared": 2,
                        "measured": 2, "agree": True}], counts
                else:
                    assert not counts["rows"] and counts["notes"][0]["code"] == "navigation.count_unreadable", counts
    print("[OK] 실제 UI 모델 — 조회 기록 형식·이전 UI 보존·수 파싱·기록 단일 읽기·재실행")


def main() -> int:
    print(f"=== check_feature_ui_view 반증력 시험 (게이트 v{G.__version__}) ===")
    fails = []

    try:
        body_search_runtime()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print("  [FAIL] 실제 JS 검색: " + (exc.stderr if isinstance(
            exc, subprocess.CalledProcessError) else str(exc)))
        fails.append(("body_search_runtime", "실제 JS 검색"))

    try:
        ui_publication_runtime()
    except (OSError, ValueError, RuntimeError, AssertionError) as exc:
        print(f"  [FAIL] 실제 UI 생성: {exc}")
        fails.append(("ui_publication_runtime", "실제 UI 생성"))

    try:
        input_contract_runtime()
    except (OSError, ValueError, RuntimeError, AssertionError) as exc:
        print(f"  [FAIL] 실제 UI 입력: {exc}")
        fails.append(("input_contract_runtime", "실제 UI 입력"))

    try:
        model_input_runtime()
    except (OSError, ValueError, RuntimeError, AssertionError) as exc:
        print(f"  [FAIL] 실제 UI 모델: {exc}")
        fails.append(("model_input_runtime", "실제 UI 모델"))

    with tempfile.TemporaryDirectory() as td:
        base, base_exit = run(build(Path(td) / CASE_ID))
    missing = [r for r in ROWS if r not in base]
    bad = [r for r in ROWS if base.get(r) != "PASS"]
    print(f"[기준] 정상 UI 입력 — 판정 행 {len(base)}건, "
          f"PASS {sum(1 for s in base.values() if s == 'PASS')}건")
    if missing:
        print(f"  [FAIL] 판정 행 자체가 나오지 않음: {missing}")
        fails.append(("기준 산출물", "행 부재"))
    if bad:
        print("  [FAIL] 정상 UI 입력인데 PASS가 아님: "
              + " · ".join(f"{r}={base.get(r)}" for r in bad))
        fails.append(("기준 산출물", "오탐"))
    if base_exit != 0:
        print(f"  [FAIL] 정상 입력 종료 코드: {base_exit} (기대 0)")
        fails.append(("기준 산출물", "종료 코드"))
    unexpected = [r for r, status in base.items() if status == "FAIL" and r not in ROWS]
    if unexpected:
        print(f"  [FAIL] 정상 입력의 추가 실패 행: {unexpected}")
        fails.append(("기준 산출물", "추가 실패"))
    if not missing and not bad and base_exit == 0 and not unexpected:
        print(f"  [OK] 판정 {len(ROWS)}행 전부 PASS — 정상 입력에서 오탐 없음")

    # 경계 ① 케이스 트리 밖을 지목한 실행에서 상속 행은 SKIP 이다.
    if base.get("artifact.name_resolves") != "SKIP":
        print("  [FAIL] artifact.name_resolves 가 트리 밖 실행에서 "
              f"{base.get('artifact.name_resolves')} — 기본 케이스 트리 밖에서는 SKIP이어야 한다")
        fails.append(("artifact.name_resolves", "트리 밖 실행"))
    else:
        print("  [OK] artifact.name_resolves — 트리 밖 실행에서 SKIP")

    # 경계 ② UI가 없는 feature는 SKIP이며 판정 부재에 대한 FAIL을 추가하지 않는다.
    with tempfile.TemporaryDirectory() as td:
        blank, blank_exit = run(build(Path(td) / CASE_ID, frozenset({"no_view"})))
    if blank.get("artifact.ui_present") != "SKIP":
        print(f"  [FAIL] 뷰 없는 feature 가 {blank.get('artifact.ui_present')} — SKIP 이어야 한다")
        fails.append(("artifact.ui_present", "뷰 없음"))
    elif "case.nothing_adjudicated" in blank:
        print("  [FAIL] UI가 없는 feature에 판정 부재 FAIL이 추가됐다")
        fails.append(("case.nothing_adjudicated", "뷰 없음"))
    elif blank_exit != 0:
        print(f"  [FAIL] 뷰 없는 feature 종료 코드: {blank_exit} (기대 0)")
        fails.append(("artifact.ui_present", "뷰 없음 종료 코드"))
    else:
        print("  [OK] UI 없는 feature — artifact.ui_present SKIP, 판정 부재 FAIL 없음")

    # 경계 ③ 어휘 검사 설정은 코드 주석을 제외하므로 같은 단어가 있어도 PASS이다.
    with tempfile.TemporaryDirectory() as td:
        noted, noted_exit = run(build(Path(td) / CASE_ID, frozenset({"reader_comment"})))
    if noted.get("view.reader_words") != "PASS":
        print(f"  [FAIL] 주석 속 금지 조어가 {noted.get('view.reader_words')} — "
              "어휘 검사에서 주석은 제외하므로 PASS여야 한다")
        fails.append(("view.reader_words", "주석 면제"))
    elif noted_exit != 0:
        print(f"  [FAIL] 주석 면제 종료 코드: {noted_exit} (기대 0)")
        fails.append(("view.reader_words", "주석 면제 종료 코드"))
    else:
        print("  [OK] 주석 속 금지 조어 — 어휘 검사에서 주석은 제외하므로 PASS")

    for name, check, flags, mut, patch in CASES:
        with tempfile.TemporaryDirectory() as td:
            root = build(Path(td) / CASE_ID, flags)
            if mut:
                mut(root)
            got, exit_code = run(root, patch)
        st = got.get(check, "ABSENT")
        ok = st == "FAIL" and exit_code == 1
        print(f"[{'OK  ' if ok else 'MISS'}] {check:<28s} {name} → {st}, exit {exit_code}")
        if not ok:
            fails.append((check, name))

    print(f"\n[요약] 변이 {len(CASES)}건 + 기준 1건 + 경계 3건 + 실제 JS 검색·UI 생성·입력·모델 "
          f"— 놓친 것 {len(fails)}건")
    for check, name in fails:
        print(f"  · {check}: {name}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
