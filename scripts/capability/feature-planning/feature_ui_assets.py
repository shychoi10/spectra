#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""기능 기획서 열람 화면의 공통 HTML, CSS, JavaScript.

Spec: docs/capability/feature-planning/README.md (배치 계약 표 — 케이스를 읽는 웹 뷰)
Ontology: n/a (열람 도구)

케이스 이름, 담당, 레이어 이름은 생성된 데이터 파일에서 읽는다. 자산을 Python 모듈에
담아 이 디렉토리의 파일 배치 규칙을 따른다. 로컬 `file://` 열람을 지원하므로 데이터를
fetch 대신 등록 스크립트(`<script src>`)로 불러온다.

LLM 호출: 0건.

## Changelog
- 1.0.0: 공통 HTML, CSS, JavaScript 추가.
- 1.1.0: 문서의 장·절 번호를 유지하는 차례와 원문 보기 추가.
- 1.2.0: 열람 화면과 색인의 본문·고정폭 글꼴 설정 공유.
- 1.3.0: 머리글의 케이스 이름 중복 표시 정리.
- 1.4.0: 장 데이터(`needChapter`)와 공통 표(`needTable`)의 파일 이름 구분.
- 1.5.0: 본문 검색, 검색 결과 표시 한도 안내, 색인의 검색어 전달 추가.
"""
from __future__ import annotations

__version__ = "1.5.0"


SHELL_HTML = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<link rel="stylesheet" href="view.css">
</head>
<body>
<header class="top">
  <div class="brand"><span class="name">__CASE__</span><span class="what">기능 기획서 · 열람 전용</span></div>
  <div class="find">
    <input id="q" type="search" placeholder="이름 · 문장 · 용어로 찾기" autocomplete="off">
  </div>
  <div class="ident" id="ident"></div>
</header>
<div class="wrap">
  <nav id="side" class="side"></nav>
  <main id="main" class="main"></main>
  <aside id="detail" class="detail" hidden></aside>
</div>
<script src="data.js"></script>
<script src="view.js"></script>
</body>
</html>
"""

# 열람 화면과 색인에서 로컬 글꼴 설정을 공유한다. keep-all은 한글 어절을 유지한다.
BODY_TYPE = """font: 15px/1.7 "Pretendard Variable", Pretendard, "Apple SD Gothic Neo",
        system-ui, -apple-system, "Segoe UI", "Noto Sans KR", "Malgun Gothic", sans-serif;
  letter-spacing: -0.003em; word-break: keep-all; overflow-wrap: anywhere;
  -webkit-font-smoothing: antialiased;"""

MONO_STACK = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

VIEW_CSS = """
:root {
  --bg: #fbfbfa; --panel: #ffffff; --ink: #1c1c1a; --dim: #6b6b66;
  --line: #e2e1dc; --accent: #2f5d87; --accent-soft: #eaf1f8;
  --warn: #8a5a12; --warn-soft: #fdf4e3; --ok: #2c6b4f;
  --mono: __MONO__;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #16171a; --panel: #1d1f23; --ink: #e6e5e1; --dim: #9a9a94;
    --line: #2f3238; --accent: #8ab4de; --accent-soft: #212b36;
    --warn: #e0b060; --warn-soft: #2b2418; --ok: #7cc1a0;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--ink);
  __BODY_TYPE__
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
code, .mono { font-family: var(--mono); font-size: 0.9em; }

.top {
  display: flex; align-items: center; gap: 16px; padding: 10px 18px;
  border-bottom: 1px solid var(--line); background: var(--panel);
  position: sticky; top: 0; z-index: 10;
}
.brand { display: flex; align-items: baseline; gap: 9px; }
.brand .name { font-weight: 700; letter-spacing: -0.01em; }
.brand .what { font-size: 12px; color: var(--dim); }
.find { flex: 1; max-width: 520px; }
.find input {
  width: 100%; padding: 7px 11px; border: 1px solid var(--line); border-radius: 7px;
  background: var(--bg); color: var(--ink); font: inherit; font-size: 14px;
}
.ident { margin-left: auto; font-size: 12px; color: var(--dim); text-align: right; }

.wrap { display: flex; align-items: flex-start; }
.side {
  width: 278px; flex: none; padding: 14px 10px 40px; border-right: 1px solid var(--line);
  position: sticky; top: 53px; max-height: calc(100vh - 53px); overflow: auto;
}
.side h4 {
  margin: 14px 8px 7px; font-size: 11px; letter-spacing: 0.06em;
  color: var(--dim); font-weight: 700;
}
.side h4.sep { margin-top: 24px; padding-top: 14px; border-top: 1px solid var(--line); }
.side a {
  display: flex; justify-content: space-between; gap: 8px; align-items: baseline;
  padding: 5px 9px; border-radius: 6px; color: var(--ink); font-size: 13.5px;
}
.side a:hover { background: var(--accent-soft); text-decoration: none; }
.side a.on { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
.side a .n { font-family: var(--mono); font-size: 11px; color: var(--dim); margin-left: auto; }

/* 차례의 번호와 제목을 별도 칸에 배치해 두 자리 번호도 정렬한다. */
.side .nrow { display: flex; align-items: stretch; border-radius: 6px; }
.side .nrow:hover { background: var(--accent-soft); }
.side .nrow.on { background: var(--accent-soft); }
.side .caret {
  flex: none; width: 20px; padding: 0; border: none; background: none; cursor: pointer;
  color: var(--dim); font-size: 9px; line-height: 1;
  display: flex; align-items: center; justify-content: center;
}
.side .caret.open { transform: rotate(90deg); }
.side .caret.none { cursor: default; }
.side a.chap {
  flex: 1; min-width: 0; justify-content: flex-start; gap: 7px;
  padding: 6px 9px 6px 0; font-size: 13.5px; font-weight: 500;
}
.side a.chap:hover { background: none; }
.side .nrow.on a.chap { color: var(--accent); font-weight: 700; }
.side a.sub {
  justify-content: flex-start; gap: 7px; font-size: 12.5px; font-weight: 400;
  padding: 3px 9px 3px 10px; margin-left: 19px; color: var(--dim);
  border-left: 1px solid var(--line); border-radius: 0 6px 6px 0;
}
.side a.sub:hover { color: var(--ink); }
.side .num {
  flex: none; font-family: var(--mono); font-size: 11px; color: var(--dim);
  min-width: 24px; text-align: right; font-variant-numeric: tabular-nums;
}
.side .nrow.on .num { color: var(--accent); }
.side .ttl { flex: 1; min-width: 0; }

.main { flex: 1; min-width: 0; padding: 20px 26px 80px; }
.detail {
  width: 380px; flex: none; padding: 18px 18px 60px; border-left: 1px solid var(--line);
  background: var(--panel); position: sticky; top: 53px;
  max-height: calc(100vh - 53px); overflow: auto;
}
h1 { font-size: 21px; margin: 0 0 4px; letter-spacing: -0.01em; }
h2 { font-size: 16px; margin: 26px 0 8px; }
h3 { font-size: 14px; margin: 18px 0 6px; color: var(--dim); font-weight: 600; }
.lede { color: var(--dim); font-size: 13px; margin: 0 0 18px; }

table { border-collapse: collapse; width: 100%; font-size: 13px; margin: 8px 0 14px; }
th, td { border: 1px solid var(--line); padding: 5px 8px; text-align: left; vertical-align: top; }
th { background: var(--accent-soft); font-weight: 600; }
td.num, th.num { text-align: right; font-family: var(--mono); }
.scroll { overflow-x: auto; }

.grid td.cell { text-align: right; font-family: var(--mono); padding: 0; }
.grid td.cell a { display: block; padding: 5px 8px; color: var(--ink); }
.grid td.cell a:hover { background: var(--accent-soft); text-decoration: none; }
.grid td.zero { color: var(--dim); }
.grid th.axis { font-family: var(--mono); font-size: 11px; font-weight: 600; }
.grid tr.sum td { border-top: 2px solid var(--line); font-weight: 600; background: var(--accent-soft); }

.chip {
  display: inline-block; font-size: 11px; font-family: var(--mono);
  border: 1px solid var(--line); border-radius: 10px; padding: 0 6px;
  margin-right: 4px; color: var(--dim); white-space: nowrap;
}
.chip.on { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }
.chip.b { border-color: var(--accent); color: var(--accent); }
button.chip { cursor: pointer; background: transparent; font-family: var(--mono); line-height: 1.7; }

.filters { display: flex; flex-wrap: wrap; gap: 6px 4px; align-items: center;
  padding: 9px 10px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--panel); margin: 10px 0 16px; }
.filters .lbl { font-size: 11px; color: var(--dim); margin-right: 2px; }
.filters input.text {
  padding: 4px 8px; border: 1px solid var(--line); border-radius: 6px;
  background: var(--bg); color: var(--ink); font: inherit; font-size: 13px; min-width: 180px;
}

.sec { border: 1px solid var(--line); border-radius: 8px; margin: 0 0 10px; background: var(--panel); }
.sec > summary {
  cursor: pointer; padding: 8px 12px; font-weight: 600; font-size: 14px;
  display: flex; justify-content: space-between; gap: 10px; align-items: baseline;
}
.sec > summary::-webkit-details-marker { display: none; }
.sec > summary .meta { font-size: 11px; color: var(--dim); font-family: var(--mono); font-weight: 400; }
.sec .body { padding: 2px 12px 10px; }

ul.items { list-style: none; margin: 0; padding: 0; }
ul.items li {
  padding: 6px 8px; border-top: 1px solid var(--line); cursor: pointer;
  display: flex; gap: 8px; align-items: baseline;
}
ul.items li:first-child { border-top: none; }
ul.items li:hover { background: var(--accent-soft); }
ul.items li.on { background: var(--accent-soft); box-shadow: inset 3px 0 0 var(--accent); }
ul.items li .txt { flex: 1; min-width: 0; }
ul.items li .tags { flex: none; text-align: right; }

.note {
  border-left: 3px solid var(--warn); background: var(--warn-soft);
  padding: 7px 11px; margin: 8px 0; font-size: 13px; border-radius: 0 6px 6px 0;
}
.note.ok { border-left-color: var(--ok); background: transparent; color: var(--dim); }
.empty { color: var(--dim); font-size: 13px; padding: 10px 0; }

.detail h2 { margin-top: 0; }
.detail .kv { font-size: 13px; margin: 3px 0; }
.detail .kv b { color: var(--dim); font-weight: 600; margin-right: 6px; font-size: 12px; }
.detail .quote {
  border-left: 3px solid var(--line); padding: 4px 0 4px 10px; margin: 8px 0;
  font-size: 14px; white-space: pre-wrap;
}
.detail .close { float: right; cursor: pointer; border: none; background: none;
  color: var(--dim); font-size: 18px; line-height: 1; padding: 0 2px; }
.hit { background: var(--accent-soft); border-radius: 3px; padding: 0 1px; }
.crumb { font-size: 12px; color: var(--dim); margin-bottom: 10px; }
.crumb a { color: var(--dim); }

/* 원문 보기: 본문 폭을 제한하고 제목 단계는 크기·굵기·구분선으로 구분한다. */
.doc { max-width: 78ch; }
.doc .dh {
  display: flex; gap: 9px; align-items: baseline; scroll-margin-top: 64px;
}
.doc .dh .num {
  flex: none; font-family: var(--mono); font-weight: 600; color: var(--dim);
  font-variant-numeric: tabular-nums;
}
.doc h3 {
  font-size: 17px; font-weight: 700; color: var(--ink);
  margin: 32px 0 10px; padding-top: 15px; border-top: 1px solid var(--line);
}
.doc h4 { font-size: 15px; font-weight: 700; color: var(--ink); margin: 24px 0 7px; }
.doc h5, .doc h6 { font-size: 13.5px; font-weight: 700; color: var(--dim); margin: 18px 0 5px; }
.doc .dh.at {
  background: var(--accent-soft); border-radius: 6px;
  padding: 6px 9px; margin-left: -9px; border-top-color: transparent;
}
.doc p { margin: 0 0 13px; }
.doc blockquote {
  margin: 12px 0; padding: 9px 13px; border-left: 3px solid var(--line);
  background: var(--panel); color: var(--dim); font-size: 13.5px;
  border-radius: 0 6px 6px 0;
}
.doc ul.dl { margin: 0 0 13px; padding-left: 21px; }
.doc ul.dl li { margin: 4px 0; }
.doc ul.dl ul { margin: 4px 0; padding-left: 19px; }
.doc code { background: var(--accent-soft); border-radius: 4px; padding: 0 4px; }
.doc table { font-size: 12.5px; }
.doc .scroll { max-width: 100%; }
"""


VIEW_JS = """
(function () {
'use strict';
var D = window.FEATURE_UI;
var main = document.getElementById('main');
var side = document.getElementById('side');
var detail = document.getElementById('detail');
if (!D) { main.textContent = '이 화면의 자료 파일(data.js)을 열지 못했습니다. 화면을 다시 만들어야 합니다.'; return; }

/* 장·공통 표 데이터는 필요할 때 script로 읽어 file:// 열람을 지원한다. */
var cache = Object.create(null), waiting = Object.create(null);
var routeEpoch = 0;
D.__part = function (key, payload) {
  cache[key] = payload;
  (waiting[key] || []).forEach(function (cb) { cb(payload); });
  waiting[key] = [];
};
function part(id, cb) {
  var epoch = routeEpoch, callback = cb;
  cb = function (payload) { if (epoch === routeEpoch) callback(payload); };
  if (cache[id]) { cb(cache[id]); return; }
  (waiting[id] = waiting[id] || []).push(cb);
  if (document.getElementById('dat-' + id)) return;
  var s = document.createElement('script');
  s.id = 'dat-' + id;
  s.src = 'data-' + id + '.js';
  s.onerror = function () { D.__part(id, { error: id }); };
  document.head.appendChild(s);
}
/* 장 이름과 공통 표 이름이 같아도 파일 이름은 서로 구분한다. */
function needChapter(key, cb) { part('ch-' + key, cb); }
function needTable(name, cb) { part('x-' + name, cb); }

/* ---- 만들기 ---- */
function h(tag, attrs, kids) {
  var e = document.createElement(tag);
  if (attrs) Object.keys(attrs).forEach(function (k) {
    if (k === 'text') e.textContent = attrs[k];
    else if (k === 'cls') e.className = attrs[k];
    else if (k === 'on') Object.keys(attrs[k]).forEach(function (ev) { e.addEventListener(ev, attrs[k][ev]); });
    else if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]);
  });
  (kids || []).forEach(function (c) { if (c) e.appendChild(c); });
  return e;
}
function txt(s) { return document.createTextNode(s === null || s === undefined ? '' : String(s)); }
function tableOf(columns, rows, cellFn) {
  var thead = h('tr', null, columns.map(function (c) { return h('th', { text: c }); }));
  var body = rows.map(function (r, i) {
    return h('tr', null, columns.map(function (c) {
      var made = cellFn ? cellFn(r, c, i) : null;
      var value = r.cells ? r.cells[c] : r[c];
      return made || h('td', { text: value === null || value === undefined ? '' : value });
    }));
  });
  return h('div', { cls: 'scroll' }, [h('table', null, [h('thead', null, [thead]), h('tbody', null, body)])]);
}
function chip(label, on, fn, title) {
  return h('button', { cls: 'chip' + (on ? ' on' : ''), text: label, title: title || '', on: { click: fn } });
}
function link(label, href, cls) { return h('a', { href: href, text: label, cls: cls || '' }); }

/* ---- 이름 ---- */
var GROUP = Object.create(null), AXIS = Object.create(null);
var CH = Object.create(null), VIEW = Object.create(null);
D.groups.forEach(function (g) { GROUP[g.id] = g; });
D.axes.forEach(function (a) { AXIS[a.id] = a; });
D.chapters.forEach(function (c) { CH[c.key] = c; });
(D.views || []).forEach(function (v) { VIEW[v.id] = v; });
/* 메뉴와 화면 제목은 shell_payload의 views 선언을 함께 사용한다. */
function vtitle(id) { return (VIEW[id] || {}).title || id; }
function gname(id) { return (GROUP[id] || {}).surface || id || '담당 없음'; }
function gshort(id) { return (GROUP[id] || {}).short || id || '-'; }
function aname(id) { return (AXIS[id] || {}).concept || id || '레이어 없음'; }
function chapterOf(gid) { return (GROUP[gid] || {}).chapter; }
function siteRoute(site) {
  var chapter = site.owner && chapterOf(site.owner);
  if (!chapter) return '';
  return '#/c/' + chapter + qstr({ tab: 'doc', sec: 's-' + String(site.coord).replace(/[.]/g, '-') });
}

/* ---- URL 해석과 생성 ---- */
function go(hash) { location.hash = hash; }
function decodeRoute(value) {
  try { return decodeURIComponent(value); }
  catch (error) {
    if (!(error instanceof URIError)) throw error;
    return value; // 잘못 인코딩된 링크도 입력 문자열을 그대로 표시한다.
  }
}
function parse() {
  var raw = location.hash.replace(/^#/, '') || '/';
  var q = '', i = raw.indexOf('?');
  if (i >= 0) { q = raw.slice(i + 1); raw = raw.slice(0, i); }
  var seg = raw.split('/').filter(function (s) { return s.length; });
  var opt = Object.create(null);
  q.split('&').forEach(function (kv) {
    if (!kv) return;
    var j = kv.indexOf('='); if (j < 0) return;
    opt[kv.slice(0, j)] = decodeRoute(kv.slice(j + 1));
  });
  return { seg: seg, opt: opt };
}
function qstr(o) {
  var out = Object.keys(o).filter(function (k) { return o[k]; })
    .map(function (k) { return k + '=' + encodeURIComponent(o[k]); }).join('&');
  return out ? '?' + out : '';
}

/* ---- 사이드바: 문서의 장·절 번호와 제목 유지 ---- */
var openCh = Object.create(null);
function navChapter(c, active) {
  var on = active === 'c:' + c.key;
  var secs = c.sections || [];
  var open = openCh[c.key] === undefined ? on : openCh[c.key];
  var row = h('div', { cls: 'nrow' + (on ? ' on' : '') });
  if (secs.length) {
    row.appendChild(h('button', {
      cls: 'caret' + (open ? ' open' : ''), text: '\u25b8',
      title: open ? '절 접기' : '절 펼치기', type: 'button',
      on: { click: function (e) {
        e.preventDefault(); e.stopPropagation();
        openCh[c.key] = !open; buildSide(active);
      } }
    }));
  } else {
    row.appendChild(h('span', { cls: 'caret none' }));
  }
  var a = h('a', { href: '#/c/' + c.key, cls: 'chap' }, [
    h('span', { cls: 'num', text: c.num || '' }),
    h('span', { cls: 'ttl', text: c.head || c.title })
  ]);
  if (c.count_declared !== null && c.count_declared !== undefined) {
    a.appendChild(h('span', { cls: 'n', text: String(c.count_declared), title: '이 장이 문서에 적어 둔 항목 수' }));
  }
  row.appendChild(a);
  side.appendChild(row);
  if (!open) return;
  secs.forEach(function (sec) {
    side.appendChild(h('a', {
      href: '#/c/' + c.key + qstr({ tab: 'doc', sec: sec.a }), cls: 'sub'
    }, [h('span', { cls: 'num', text: sec.n || '' }), h('span', { cls: 'ttl', text: sec.t })]));
  });
}
function buildSide(active) {
  side.textContent = '';
  side.appendChild(h('h4', { text: '문서 차례' }));
  D.chapters.forEach(function (c) { navChapter(c, active); });

  side.appendChild(h('h4', { cls: 'sep', text: '문서를 가로질러 보기' }));
  function navView(id) {
    var v = VIEW[id] || { title: id };
    var a = link(v.title, '#/' + (id === '/' ? '' : id), active === id ? 'on' : '');
    if (v.hint) a.title = v.hint;
    side.appendChild(a);
  }
  navView('/');
  navView('flow');
  D.judgment_kinds.forEach(function (k) {
    side.appendChild(link(k.title, '#/j/' + k.id, active === 'j:' + k.id ? 'on' : ''));
  });
  navView('anchors');
  navView('terms');
  navView('src');
}

/* ---- 상세 ---- */
function closeDetail() { detail.hidden = true; detail.textContent = ''; }
function showDetail(nodes) {
  detail.textContent = '';
  detail.appendChild(h('button', { cls: 'close', text: '×', title: '닫기', on: { click: closeDetail } }));
  nodes.forEach(function (n) { if (n) detail.appendChild(n); });
  detail.hidden = false;
  detail.scrollTop = 0;
}
function kv(k, v) {
  if (v === null || v === undefined || v === '') return null;
  return h('div', { cls: 'kv' }, [h('b', { text: k }), txt(v)]);
}
function sourceLink(key, line) {
  var c = CH[key]; if (!c) return null;
  return h('div', { cls: 'kv' }, [
    h('b', { text: '원본' }),
    link(c.file + (Number.isInteger(line) && line >= 0 ? ' · ' + (line + 1) + '행' : ''), D.source_dir + '/' + c.file)
  ]);
}
function itemDetail(key, idx, it) {
  var nodes = [h('h2', { text: it.l })];
  nodes.push(h('div', { cls: 'quote', text: it.t }));
  nodes.push(kv('담당', gname(it.o !== undefined ? it.o : CH[key].owner)));
  if (it.g) nodes.push(kv('문서에 적힌 담당', it.g + (it.go && it.go !== CH[key].owner ? ' → ' + gname(it.go) : '')));
  if (it.r) nodes.push(kv('release', it.r));
  nodes.push(kv('레이어', it.a ? aname(it.a) + ' (' + it.a + ')' : '레이어 없음'));
  if (it.s) nodes.push(h('div', { cls: 'kv' }, [
    h('b', { text: '이 항목이 속한 절' }),
    h('a', { href: '#/c/' + key + qstr({ sec: it.s.a }), text: it.s.t })
  ]));
  Object.keys(it.c || {}).forEach(function (col) {
    if (String(it.c[col]).trim()) nodes.push(kv(col, it.c[col]));
  });
  nodes.push(sourceLink(key, it.ln));
  if ((it.e || []).length) {
    nodes.push(h('h3', { text: '근거' }));
    var box = h('div', null, it.e.map(function (e) {
      return chip(e, false, function () { showBackref(e); }, '이 근거를 든 다른 항목 보기');
    }));
    nodes.push(box);
  } else {
    nodes.push(h('div', { cls: 'note', text: '이 항목에는 근거 이름이 붙어 있지 않습니다.' }));
  }
  showDetail(nodes);
}
function showBackref(evid) {
  needTable('backrefs', function (bs) {
    if (bs.error) {
      showDetail([h('h2', { text: evid }), h('div', { cls: 'note',
        text: '근거 연결 자료(data-x-backrefs.js)를 불러오지 못했습니다. 화면을 다시 생성해 주세요.' })]);
      return;
    }
    var refs = bs.map && Object.prototype.hasOwnProperty.call(bs.map, evid) ? bs.map[evid] : [];
    var nodes = [h('h2', { text: evid }), h('div', { cls: 'lede', text: '이 근거를 든 항목 ' + refs.length + '곳' })];
    if (!refs.length) nodes.push(h('div', { cls: 'empty', text: '이 근거를 든 항목이 한 건도 없습니다.' }));
    var ul = h('ul', { cls: 'items' });
    refs.forEach(function (r) {
      var li = h('li', null, [
        h('span', { cls: 'txt', text: r[2] }),
        h('span', { cls: 'tags' }, [h('span', { cls: 'chip', text: gshort(CH[r[0]] ? CH[r[0]].owner : '') })])
      ]);
      li.addEventListener('click', function () { go('#/c/' + r[0] + '/i/' + r[1]); });
      ul.appendChild(li);
    });
    nodes.push(ul);
    showDetail(nodes);
  });
}

/* ---- 전체 항목 집계 ---- */
function renderHome() {
  buildSide('/');
  closeDetail();
  main.textContent = '';
  main.appendChild(h('h1', { text: vtitle('/') }));
  main.appendChild(h('p', {
    cls: 'lede',
    text: '이 기능을 구현하려면 무엇을 해야 하는지를 표준 본문에서 뽑아 정리한 것입니다. ' +
          '아래 표의 숫자는 구현 항목 수입니다. 숫자를 누르면 해당 항목을 볼 수 있습니다.'
  }));

  main.appendChild(h('h2', { text: '해야 할 일 — 담당별 · 레이어별 건수' }));
  main.appendChild(h('p', {
    cls: 'lede',
    text: '행은 구현 담당, 열은 근거 표준의 종류(레이어)입니다. ' +
          '맨 오른쪽 칸은 그 담당이 해야 할 일 전부, 맨 아랫줄은 그 레이어에서 나온 일 전부입니다.'
  }));
  var axes = D.matrix.axes.filter(function (a) {
    return D.matrix.owners.some(function (g) { return D.matrix.cells[g][a] > 0; });
  });
  var head = [h('th', { text: '담당' })].concat(axes.map(function (a) {
    return h('th', { cls: 'axis', text: a, title: aname(a) });
  })).concat([h('th', { cls: 'num', text: '합계' })]);
  var colSum = Object.create(null), total = 0;
  axes.forEach(function (a) { colSum[a] = 0; });
  var body = D.matrix.owners.map(function (g) {
    var sum = 0;
    var tds = axes.map(function (a) {
      var n = D.matrix.cells[g][a]; sum += n; colSum[a] += n;
      if (!n) return h('td', { cls: 'cell zero', text: '·' });
      return h('td', { cls: 'cell' }, [
        h('a', { href: '#/c/' + chapterOf(g) + qstr({ a: a }), text: String(n) })
      ]);
    });
    total += sum;
    return h('tr', null, [h('td', null, [link(gname(g), '#/c/' + chapterOf(g))])]
      .concat(tds).concat([h('td', { cls: 'num', text: String(sum) })]));
  });
  body.push(h('tr', { cls: 'sum' }, [h('td', { text: '합계' })]
    .concat(axes.map(function (a) { return h('td', { cls: 'num', text: String(colSum[a]) }); }))
    .concat([h('td', { cls: 'num', text: String(total) })])));
  main.appendChild(h('div', { cls: 'scroll' }, [
    h('table', { cls: 'grid' }, [h('thead', null, [h('tr', null, head)]), h('tbody', null, body)])
  ]));
  if (D.matrix.unplaced) {
    main.appendChild(h('div', {
      cls: 'note',
      text: '담당이나 레이어 정보가 없어 별도로 분류한 항목이 ' + D.matrix.unplaced + '건 있습니다.'
    }));
  }

  if (D.overview && D.overview.rows.length) {
    main.appendChild(h('h2', { text: '레이어별 — 어느 표준을 읽었고 근거가 얼마나 나왔는가' }));
    main.appendChild(h('p', { cls: 'lede', text: '레이어 이름을 누르면 그 레이어에 걸린 항목이 담당과 상관없이 한자리에 모입니다.' }));
    main.appendChild(tableOf(D.overview.columns, D.overview.rows, function (r, c) {
      if (c !== D.overview.axis_column || !r.axis) return null;
      return h('td', null, [h('a', { href: '#/a/' + r.axis, text: r.cells[c] })]);
    }));
  }
  (D.notes || []).forEach(function (n) {
    main.appendChild(h('div', { cls: 'note', text: n }));
  });
}

/* ---- 담당 장 ---- */
function renderChapter(key, opt) {
  buildSide('c:' + key);
  var c = CH[key];
  if (!c) { main.textContent = ''; main.appendChild(h('div', { cls: 'note', text: '그런 장이 없습니다.' })); return; }
  main.textContent = '';
  var crumb = [link(D.case_id, '#/')];
  if (c.owner) { crumb.push(txt(' \u00b7 ')); crumb.push(txt(gname(c.owner))); }
  main.appendChild(h('div', { cls: 'crumb' }, crumb));
  main.appendChild(h('h1', { text: (c.num ? c.num + '. ' : '') + (c.head || c.title) }));
  var busy = h('div', { cls: 'empty', text: '이 장을 불러오는 중입니다.' });
  main.appendChild(busy);
  needChapter(key, function (p) {
    if (busy.parentNode) busy.parentNode.removeChild(busy);
    if (p.error) {
      main.appendChild(h('div', { cls: 'note',
        text: '이 장의 자료 파일(data-ch-' + key + '.js)을 열지 못했습니다. 화면을 다시 만들어야 합니다.' }));
      return;
    }
    drawChapter(key, p, opt);
  });
}
/* ---- 원문 본문 표시 ---- */
/* 본문에서 홑백틱 코드와 굵게 표기를 렌더한다. 나머지 표기는 원문 텍스트로 보존한다. */
var INLINE_RE = /`([^`]+)`|\*\*([^*]+)\*\*/g;
function inline(s, into) {
  var text = (s === null || s === undefined) ? '' : String(s);
  var last = 0, m;
  INLINE_RE.lastIndex = 0;
  while ((m = INLINE_RE.exec(text)) !== null) {
    if (m.index > last) into.appendChild(txt(text.slice(last, m.index)));
    if (m[1] !== undefined) into.appendChild(h('code', { text: m[1] }));
    else into.appendChild(h('b', { text: m[2] }));
    last = m.index + m[0].length;
  }
  if (last < text.length) into.appendChild(txt(text.slice(last)));
  return into;
}
function rawTable(cols, rows) {
  var head = h('tr', null, cols.map(function (c) { return inline(c, h('th')); }));
  var body = rows.map(function (r) {
    return h('tr', null, cols.map(function (_, i) { return inline(r[i], h('td')); }));
  });
  return h('div', { cls: 'scroll' }, [h('table', null, [h('thead', null, [head]), h('tbody', null, body)])]);
}
function ulOf(items) {
  var root = h('ul', { cls: 'dl' });
  var stack = [{ indent: -1, ul: root, li: null }];
  items.forEach(function (it) {
    while (stack.length > 1 && it.indent < stack[stack.length - 1].indent) stack.pop();
    var top = stack[stack.length - 1];
    if (top.li && it.indent > top.indent) {
      var sub = h('ul');
      top.li.appendChild(sub);
      top = { indent: it.indent, ul: sub, li: null };
      stack.push(top);
    }
    var li = inline(it.text, h('li'));
    top.ul.appendChild(li);
    if (top.indent < 0) top.indent = it.indent;
    top.li = li;
  });
  return root;
}
function drawDoc(key, p, opt) {
  var bs = p.blocks || [];
  if (!bs.length) {
    main.appendChild(h('div', { cls: 'empty', text: '이 장은 본문을 싣고 있지 않습니다.' }));
    return;
  }
  var art = h('article', { cls: 'doc' });
  bs.forEach(function (b) {
    if (b.t === 'h') {
      /* 화면 상단에 표시한 장 제목은 본문에서 생략한다. */
      if (b.level <= 2) return;
      var e = h('h' + Math.min(6, b.level), { id: 'h-' + b.anchor, cls: 'dh' });
      if (b.num) e.appendChild(h('span', { cls: 'num', text: b.num }));
      inline(b.ttl, e);
      art.appendChild(e);
      return;
    }
    if (b.t === 'table') { art.appendChild(rawTable(b.columns || [], b.rows || [])); return; }
    if (b.t === 'quote') {
      var q = h('blockquote');
      (b.lines || []).forEach(function (l, i) {
        if (i) q.appendChild(h('br'));
        inline(l, q);
      });
      art.appendChild(q);
      return;
    }
    if (b.t === 'ul') { art.appendChild(ulOf(b.items || [])); return; }
    art.appendChild(inline(b.text, h('p')));
  });
  main.appendChild(art);
  if (!opt.sec) return;
  var seat = document.getElementById('h-' + opt.sec);
  if (!seat) return;
  seat.className = 'dh at';
  seat.scrollIntoView();
}

function drawChapter(key, p, opt) {
  var c = CH[key];
  var nItem = (p.items || []).length;
  var nJudg = (p.judgments || []).reduce(function (n, j) { return n + j.rows.length; }, 0);
  /* 항목이 없는 장은 기본으로 원문을 표시한다. */
  var tab = opt.tab || (nItem ? 'items' : 'doc');
  var tabs = h('div', { cls: 'filters' }, [h('span', { cls: 'lbl', text: '보기' })]);
  tabs.appendChild(chip('문서 그대로', tab === 'doc',
    function () { go('#/c/' + key + qstr(mix(opt, { tab: 'doc' }))); },
    '문서의 순서와 문장으로 보기'));
  if (nItem) {
    tabs.appendChild(chip('항목 ' + nItem, tab === 'items',
      function () { go('#/c/' + key + qstr(mix(opt, { tab: '' }))); },
      '이 장의 표에서 뽑은 항목만 골라 보기'));
  }
  if (nJudg) {
    tabs.appendChild(chip('판정 ' + nJudg, tab === 'j',
      function () { go('#/c/' + key + qstr(mix(opt, { tab: 'j' }))); },
      '이 장의 판정 표'));
  }
  main.appendChild(tabs);
  if (tab === 'doc') { drawDoc(key, p, opt); return; }
  if (tab === 'j') { drawJudgments(key, p, opt); return; }

  var axes = uniq(p.items.map(function (i) { return i.a; }));
  var kinds = uniq(p.items.map(function (i) { return i.l; }));
  var rels = uniq(p.items.map(function (i) { return i.r; }));
  var f = h('div', { cls: 'filters' });
  f.appendChild(h('span', { cls: 'lbl', text: '레이어' }));
  f.appendChild(chip('전체', !opt.a, function () { go('#/c/' + key + qstr(mix(opt, { a: '' }))); }));
  axes.forEach(function (a) {
    f.appendChild(chip(a || '레이어 없음', opt.a === a, function () {
      go('#/c/' + key + qstr(mix(opt, { a: a })));
    }, aname(a)));
  });
  f.appendChild(h('span', { cls: 'lbl', text: '종류' }));
  f.appendChild(chip('전체', !opt.k, function () { go('#/c/' + key + qstr(mix(opt, { k: '' }))); }));
  kinds.forEach(function (k) {
    f.appendChild(chip(k, opt.k === k, function () { go('#/c/' + key + qstr(mix(opt, { k: k }))); }));
  });
  if (rels.filter(function (r) { return r; }).length) {
    f.appendChild(h('span', { cls: 'lbl', text: 'release' }));
    f.appendChild(chip('전체', !opt.r, function () { go('#/c/' + key + qstr(mix(opt, { r: '' }))); }));
    rels.forEach(function (r) {
      if (!r) return;
      f.appendChild(chip(r, opt.r === r, function () { go('#/c/' + key + qstr(mix(opt, { r: r }))); }));
    });
  }
  f.appendChild(chip('근거 있는 것만', opt.e === '1', function () {
    go('#/c/' + key + qstr(mix(opt, { e: opt.e === '1' ? '' : '1' })));
  }));
  var box = h('input', { cls: 'text', type: 'search', placeholder: '이 장에서 문장 찾기', value: opt.q || '' });
  var tid = null;
  box.addEventListener('input', function () {
    clearTimeout(tid);
    tid = setTimeout(function () { go('#/c/' + key + qstr(mix(opt, { q: box.value }))); }, 250);
  });
  f.appendChild(box);
  main.appendChild(f);

  var hits = p.items.map(function (it, i) { return { it: it, i: i }; }).filter(function (x) {
    var it = x.it;
    if (opt.a && it.a !== opt.a) return false;
    if (opt.k && it.l !== opt.k) return false;
    if (opt.r && it.r !== opt.r) return false;
    if (opt.e === '1' && !(it.e || []).length) return false;
    if (opt.q && it.t.toLowerCase().indexOf(opt.q.toLowerCase()) < 0) return false;
    return true;
  });
  main.appendChild(h('p', {
    cls: 'lede',
    text: '항목 ' + hits.length + ' / ' + p.items.length + '건' +
          (c.count_declared !== null && c.count_declared !== undefined ? ' · 문서에 기재된 수 ' + c.count_declared : '')
  }));
  if (!hits.length) { main.appendChild(h('div', { cls: 'empty', text: '조건에 맞는 항목이 없습니다. 필터를 조정해 주세요.' })); return; }

  var order = [], bysec = Object.create(null);
  hits.forEach(function (x) {
    var k = x.it.s ? x.it.s.a : '-';
    if (!bysec[k]) { bysec[k] = { t: x.it.s ? x.it.s.t : '절 정보가 없는 항목', rows: [] }; order.push(k); }
    bysec[k].rows.push(x);
  });
  order.forEach(function (sk) {
    var g = bysec[sk];
    var open = !opt.sec || opt.sec === sk || order.length <= 3;
    var d = h('details', { cls: 'sec' });
    if (open) d.setAttribute('open', 'open');
    d.appendChild(h('summary', null, [
      txt(g.t),
      h('span', { cls: 'meta', text: g.rows.length + '건' })
    ]));
    var ul = h('ul', { cls: 'items' });
    g.rows.forEach(function (x) {
      var tags = h('span', { cls: 'tags' });
      if (x.it.g) tags.appendChild(h('span', { cls: 'chip b', text: x.it.g }));
      if (x.it.a) tags.appendChild(h('span', { cls: 'chip', text: x.it.a }));
      if ((x.it.e || []).length) tags.appendChild(h('span', { cls: 'chip', text: '근거 ' + x.it.e.length }));
      var li = h('li', { id: 'it-' + x.i }, [h('span', { cls: 'txt', text: x.it.t }), tags]);
      li.addEventListener('click', function () { go('#/c/' + key + '/i/' + x.i + qstr(opt)); });
      if (String(opt.sel) === String(x.i)) li.className = 'on';
      ul.appendChild(li);
    });
    d.appendChild(h('div', { cls: 'body' }, [ul]));
    main.appendChild(d);
  });
}
function drawJudgments(key, p, opt) {
  if (!p.judgments.length) { main.appendChild(h('div', { cls: 'empty', text: '이 장에는 판정 표가 없습니다.' })); return; }
  var f = h('div', { cls: 'filters' }, [h('span', { cls: 'lbl', text: '판정' })]);
  f.appendChild(chip('전체', !opt.v, function () { go('#/c/' + key + qstr(mix(opt, { v: '' }))); }));
  var seen = uniq(p.judgments.reduce(function (acc, j) {
    return acc.concat(j.rows.map(function (r) { return r.verdict; }));
  }, [])).filter(function (v) { return v; });
  seen.forEach(function (v) {
    f.appendChild(chip(D.verdict_labels[v] || v, opt.v === v, function () {
      go('#/c/' + key + qstr(mix(opt, { v: v })));
    }));
  });
  main.appendChild(f);
  p.judgments.forEach(function (j) {
    var rows = j.rows.filter(function (r) { return !opt.v || r.verdict === opt.v; });
    var d = h('details', { cls: 'sec' });
    if (rows.length) d.setAttribute('open', 'open');
    d.appendChild(h('summary', null, [txt(j.title), h('span', { cls: 'meta', text: rows.length + ' / ' + j.rows.length + '행' })]));
    var inner = rows.length ? tableOf(j.columns, rows)
                            : h('div', { cls: 'empty', text: '이 판정으로 남는 행이 없습니다.' });
    d.appendChild(h('div', { cls: 'body' }, [inner]));
    main.appendChild(d);
  });
}

/* ---- 담당별 장을 합쳐 한 레이어의 항목 표시 ---- */
function renderAxis(aid) {
  buildSide(''); closeDetail();
  main.textContent = '';
  main.appendChild(h('div', { cls: 'crumb' }, [link(D.case_id, '#/'), txt(' · 레이어')]));
  main.appendChild(h('h1', { text: aname(aid) }));
  var spec = (AXIS[aid] || {}).specs || [];
  main.appendChild(h('p', { cls: 'lede', text: aid + (spec.length ? ' · 표준 ' + spec.join(', ') : '') }));
  var keys = D.item_chapters.slice();
  var got = [], errors = [];
  var left = keys.length;
  if (!left) { main.appendChild(h('div', { cls: 'empty', text: '항목을 실은 장이 없습니다.' })); return; }
  var busy = h('div', { cls: 'empty', text: '담당 ' + left + '장을 불러오는 중입니다.' });
  main.appendChild(busy);
  keys.forEach(function (k) {
    needChapter(k, function (p) {
      if (p.error) errors.push(k);
      if (!p.error) (p.items || []).forEach(function (it, i) {
        if (it.a === aid) got.push({ k: k, i: i, it: it });
      });
      if (--left === 0) {
        if (busy.parentNode) busy.parentNode.removeChild(busy);
        if (errors.length) {
          main.appendChild(h("div", { cls: "note", text: "읽지 못한 장: " + errors.join(", ") + ". 표시된 결과는 읽은 장의 범위입니다." }));
          if (!got.length) return;
        }
        drawAxis(aid, got);
      }
    });
  });
}
function drawAxis(aid, got) {
  main.appendChild(h('p', { cls: 'lede', text: '항목 ' + got.length + '건 · 담당 ' +
    uniq(got.map(function (g) { return CH[g.k].owner; })).length + '곳' }));
  if (!got.length) { main.appendChild(h('div', { cls: 'empty', text: '이 레이어에 걸린 항목이 없습니다.' })); return; }
  var by = Object.create(null), order = [];
  got.forEach(function (g) { if (!by[g.k]) { by[g.k] = []; order.push(g.k); } by[g.k].push(g); });
  order.forEach(function (k) {
    var rows = by[k];
    var d = h('details', { cls: 'sec' });
    d.setAttribute('open', 'open');
    d.appendChild(h('summary', null, [
      txt(gname(CH[k].owner)),
      h('span', { cls: 'meta', text: rows.length + '건' })
    ]));
    var ul = h('ul', { cls: 'items' });
    rows.forEach(function (g) {
      var tags = h('span', { cls: 'tags' }, [h('span', { cls: 'chip', text: g.it.l })]);
      if (g.it.g) tags.appendChild(h('span', { cls: 'chip b', text: g.it.g }));
      var li = h('li', null, [h('span', { cls: 'txt', text: g.it.t }), tags]);
      li.addEventListener('click', function () { go('#/c/' + g.k + '/i/' + g.i); });
      ul.appendChild(li);
    });
    d.appendChild(h('div', { cls: 'body' }, [ul]));
    main.appendChild(d);
  });
}

/* ---- 절차 ---- */
function renderFlow() {
  buildSide('flow'); closeDetail();
  main.textContent = '';
  main.appendChild(h('h1', { text: vtitle('flow') }));
  main.appendChild(h('p', { cls: 'lede', text: '절차 ' + D.lanes.length + '가지 · 단계 ' +
    D.lanes.reduce(function (n, l) { return n + l.steps.length; }, 0) + '건. 상대 칸의 이름을 누르면 그 담당 장으로 갑니다.' }));
  D.lanes.forEach(function (l) {
    var d = h('details', { cls: 'sec' });
    d.appendChild(h('summary', null, [txt(l.name), h('span', { cls: 'meta', text: l.steps.length + '단계' })]));
    var body = h('div', { cls: 'body' });
    if (l.trigger) body.appendChild(h('div', { cls: 'kv' }, [h('b', { text: '이 절차가 시작되는 조건' }), txt(l.trigger)]));
    body.appendChild(tableOf(D.lane_columns, l.steps, function (r, c) {
      if (c !== D.lane_actor_column) return null;
      var td = h('td');
      (r.parties || []).forEach(function (pt, n) {
        if (n) td.appendChild(txt(' → '));
        var owner = D.party_owner[pt];
        if (owner && chapterOf(owner)) td.appendChild(link(pt, '#/c/' + chapterOf(owner)));
        else td.appendChild(txt(pt));
      });
      return td;
    }));
    d.appendChild(body);
    main.appendChild(d);
  });
}

/* ---- 담당별 장을 합쳐 판정 종류별 표시 ---- */
function renderKind(kid) {
  var k = null;
  D.judgment_kinds.forEach(function (x) { if (x.id === kid) k = x; });
  buildSide('j:' + kid); closeDetail();
  main.textContent = '';
  if (!k) { main.appendChild(h('div', { cls: 'note', text: '그런 판정 종류가 없습니다.' })); return; }
  main.appendChild(h('div', { cls: 'crumb' }, [link(D.case_id, '#/'), txt(' · 판정')]));
  main.appendChild(h('h1', { text: k.title }));
  var keys = (D.judgment_chapters || {})[kid] || [];
  var left = keys.length, got = [], errors = [];
  if (!left) { main.appendChild(h('div', { cls: 'empty', text: '판정을 실은 장이 없습니다.' })); return; }
  var busy = h('div', { cls: 'empty', text: '장 ' + left + '곳을 불러오는 중입니다.' });
  main.appendChild(busy);
  keys.forEach(function (key) {
    needChapter(key, function (p) {
      if (p.error) errors.push(key);
      if (!p.error) (p.judgments || []).forEach(function (jt) {
        if (jt.id === kid) got.push({ key: key, t: jt });
      });
      if (--left === 0) {
        if (busy.parentNode) busy.parentNode.removeChild(busy);
        if (errors.length) {
          main.appendChild(h("div", { cls: "note", text: "읽지 못한 장: " + errors.join(", ") + ". 표시된 판정은 읽은 장의 범위입니다." }));
          if (!got.length) return;
        }
        drawKind(kid, got);
      }
    });
  });
}
function drawKind(kid, got) {
  var total = got.reduce(function (n, g) { return n + g.t.rows.length; }, 0);
  main.appendChild(h('p', { cls: 'lede', text: '장 ' + got.length + '곳 · 행 ' + total + '건' }));
  if (!total) { main.appendChild(h('div', { cls: 'empty', text: '이 판정에 해당하는 행이 없습니다.' })); return; }
  var verdicts = uniq(got.reduce(function (acc, g) {
    return acc.concat(g.t.rows.map(function (r) { return r.verdict; }));
  }, [])).filter(function (v) { return v; });
  var cur = parse().opt.v || '';
  if (verdicts.length) {
    var f = h('div', { cls: 'filters' }, [h('span', { cls: 'lbl', text: '판정' })]);
    f.appendChild(chip('전체', !cur, function () { go('#/j/' + kid); }));
    verdicts.forEach(function (v) {
      f.appendChild(chip(D.verdict_labels[v] || v, cur === v, function () {
        go('#/j/' + kid + qstr({ v: v }));
      }));
    });
    main.appendChild(f);
  }
  got.forEach(function (g) {
    var rows = g.t.rows.filter(function (r) { return !cur || r.verdict === cur; });
    var d = h('details', { cls: 'sec' });
    if (rows.length) d.setAttribute('open', 'open');
    d.appendChild(h('summary', null, [
      txt(gname(CH[g.key] ? CH[g.key].owner : g.key)),
      h('span', { cls: 'meta', text: rows.length + ' / ' + g.t.rows.length + '행' })
    ]));
    var inner = rows.length ? tableOf(g.t.columns, rows)
                            : h('div', { cls: 'empty', text: '이 판정으로 남는 행이 없습니다.' });
    d.appendChild(h('div', { cls: 'body' }, [inner]));
    main.appendChild(d);
  });
}

/* ---- 이름으로 찾기 ---- */
function renderAnchors(opt) {
  buildSide('anchors'); closeDetail();
  main.textContent = '';
  main.appendChild(h('h1', { text: vtitle('anchors') }));
  var busy = h('div', { cls: 'empty', text: '색인을 불러오는 중입니다.' });
  main.appendChild(busy);
  needTable('anchors', function (p) {
    if (busy.parentNode) busy.parentNode.removeChild(busy);
    if (p.error) { main.appendChild(h('div', { cls: 'note', text: '이름 색인 자료 파일(data-x-anchors.js)을 열지 못했습니다. 화면을 다시 만들어야 합니다.' })); return; }
    var f = h('div', { cls: 'filters' }, [h('span', { cls: 'lbl', text: '담당' })]);
    f.appendChild(chip('전체', !opt.g, function () { go('#/anchors' + qstr(mix(opt, { g: '' }))); }));
    D.groups.forEach(function (g) {
      f.appendChild(chip(g.short, opt.g === g.id, function () { go('#/anchors' + qstr(mix(opt, { g: g.id }))); }, g.surface));
    });
    f.appendChild(chip('본문에 없는 것만', opt.x === '1', function () {
      go('#/anchors' + qstr(mix(opt, { x: opt.x === '1' ? '' : '1' })));
    }));
    var box = h('input', { cls: 'text', type: 'search', placeholder: '찾을 이름', title: '이름의 일부만 넣어도 됩니다', value: opt.q || '' });
    var tid = null;
    box.addEventListener('input', function () {
      clearTimeout(tid);
      tid = setTimeout(function () { go('#/anchors' + qstr(mix(opt, { q: box.value }))); }, 250);
    });
    f.appendChild(box);
    main.appendChild(f);

    var rows = p.rows.filter(function (r) {
      if (opt.g && (r.owners || []).indexOf(opt.g) < 0) return false;
      if (opt.x === '1' && !r.absent) return false;
      if (opt.q && r.name.toLowerCase().indexOf(opt.q.toLowerCase()) < 0) return false;
      return true;
    });
    main.appendChild(h('p', { cls: 'lede', text: '이름 ' + rows.length + ' / ' + p.rows.length + '건' }));
    var cap = rows.slice(0, 400);
    main.appendChild(tableOf(p.columns, cap, function (r, c) {
      if (c !== p.site_column) return null;
      var td = h('td');
      if (r.absent) { td.appendChild(h('span', { cls: 'chip', text: '본문에 없음' })); return td; }
      (r.sites || []).forEach(function (s, n) {
        if (n) td.appendChild(txt(' · '));
        var href = siteRoute(s);
        if (href) td.appendChild(link(gshort(s.owner) + ' ' + s.coord, href));
        else td.appendChild(txt(s.raw));
      });
      return td;
    }));
    if (rows.length > cap.length) {
      main.appendChild(h('div', { cls: 'note', text: '앞 ' + cap.length + '건만 그렸습니다 — 나머지 ' +
        (rows.length - cap.length) + '건은 조건을 좁히면 나옵니다.' }));
    }
  });
}

/* ---- 용어 ---- */
function renderTerms() {
  buildSide('terms'); closeDetail();
  main.textContent = '';
  main.appendChild(h('h1', { text: vtitle('terms') }));
  if (!D.terms || !D.terms.rows.length) { main.appendChild(h('div', { cls: 'empty', text: '용어 표가 없습니다.' })); return; }
  main.appendChild(tableOf(D.terms.columns, D.terms.rows));
}

/* ---- 생성에 사용한 문서와 항목 수 ---- */
function renderSource() {
  buildSide('src'); closeDetail();
  main.textContent = '';
  main.appendChild(h('h1', { text: vtitle('src') }));
  main.appendChild(h('p', { cls: 'lede', text: '화면 생성에 사용한 문서와 항목 수의 일치 여부를 확인합니다.' }));
  main.appendChild(tableOf(['항목', '값'], [
    { '항목': '케이스', '값': D.case_id },
    { '항목': '문서 sha256', '값': D.sha256 },
    { '항목': '만든 절차', '값': D.pipeline },
    { '항목': '근거 목록에 오른 표준 이름 수', '값': String(D.ledger.ids) }
  ]));

  main.appendChild(h('h2', { text: '항목 수가 문서와 맞는가' }));
  main.appendChild(h('p', { cls: 'lede',
    text: '문서에 기재된 담당별 항목 수와 화면 생성 시 집계한 수를 비교합니다. ' +
          '수가 다르면 원문과 생성 결과를 대조해 원인을 확인해 주세요.' }));
  var bad = D.counts.rows.filter(function (r) { return !r.agree; });
  main.appendChild(tableOf(['담당', '문서가 적은 수', '화면이 센 수', '일치'], D.counts.rows.map(function (r) {
    return { '담당': gname(r.owner), '문서가 적은 수': String(r.declared),
             '화면이 센 수': String(r.measured), '일치': r.agree ? '예' : '아니오' };
  })));
  main.appendChild(h('div', {
    cls: 'note' + (bad.length ? '' : ' ok'),
    text: bad.length ? '항목 수가 다른 담당 ' + bad.length + '곳. 원문과 생성 결과를 확인해 주세요.'
                     : '담당 ' + D.counts.rows.length + '개 전부 일치합니다.'
  }));
  (D.counts.notes || []).forEach(function (n) {
    main.appendChild(h('div', { cls: 'note', text: '문서에서 찾지 못한 것 ' + n.code + ' — ' + (n.value || n.chapter || '') }));
  });
  if ((D.ledger.notes || []).length) {
    main.appendChild(h('h2', { text: '근거 목록에서 찾지 못한 것' }));
    D.ledger.notes.forEach(function (n) {
      main.appendChild(h('div', { cls: 'note', text: n.code + ' — ' + (n.table || '') +
        (n.declared ? ' · 찾으려던 열 ' + n.declared : '') }));
    });
  }
  main.appendChild(h('h2', { text: '읽은 문서' }));
  main.appendChild(h('div', null, D.chapters.map(function (c) {
    return h('div', { cls: 'kv' }, [h('b', { text: c.file }), link(c.title, D.source_dir + '/' + c.file)]);
  })));
}

/* ---- 검색 ---- */
/* 본문 검색은 화면과 같은 장 데이터를 읽는다. 표의 모든 셀이 기존 항목에 포함된 경우만
   중복을 제거하고, 고유한 셀이 있으면 해당 행을 검색 결과에 유지한다. */
function bodyRows(key, label, p) {
  var skip = Object.create(null), out = [], sec = null;
  (p.items || []).forEach(function (it) { if (it.t) { skip[String(it.t).trim()] = 1; } });
  function seat() {
    return '#/c/' + key + qstr({ tab: 'doc', sec: sec ? sec.a : '' });
  }
  function tag() { return sec ? ((sec.n ? sec.n + ' ' : '') + sec.t) : ''; }
  function put(where, text, tg) {
    var t = String(text == null ? '' : text).trim();
    if (t) { out.push([label, where, t, tg]); }
  }
  (p.blocks || []).forEach(function (b) {
    if (b.t === 'h') {
      if (b.anchor) { sec = { a: b.anchor, n: b.num || '', t: b.ttl || b.text || '' }; }
      put(seat(), b.text, b.num || '');
      return;
    }
    var where = seat(), tg = tag();
    if (b.t === 'p') { put(where, b.text, tg); }
    else if (b.t === 'quote') { (b.lines || []).forEach(function (t) { put(where, t, tg); }); }
    else if (b.t === 'ul') { (b.items || []).forEach(function (x) { put(where, x.text, tg); }); }
    else if (b.t === 'table') {
      (b.rows || []).forEach(function (r) {
        var cells = (r || []).map(function (c) { return String(c == null ? '' : c).trim(); })
          .filter(function (c) { return c; });
        var dup = cells.every(function (c) { return skip[c]; });
        if (!dup) { put(where, cells.join(' · '), tg); }
      });
    }
  });
  return out;
}

/* 항목·이름·단계 색인과 본문을 함께 검색한다. 읽기 실패는 결과 건수와 별도로 알린다. */
function searchCorpus(cb) {
  var chaps = D.chapters || [], rows = [], bad = [], left = chaps.length + 1;
  function done() { left -= 1; if (left === 0) { cb(rows, bad); } }
  needTable('search', function (p) {
    if (p.error) { bad.push('찾기 색인'); }
    else {
      rows = rows.concat(p.rows || []);
      if (p.total && (p.rows || []).length < p.total) {
        bad.push('찾기 색인이 ' + p.total + '행 중 ' + p.rows.length + '행만 싣고 잘렸습니다');
      }
    }
    done();
  });
  chaps.forEach(function (c) {
    needChapter(c.key, function (p) {
      if (p.error) { bad.push('장 "' + (c.head || c.title) + '"'); }
      else { rows = rows.concat(bodyRows(c.key, chapLabel(c), p)); }
      done();
    });
  });
}
function chapLabel(c) {
  var t = c.head || c.title || c.key;
  return c.num ? c.num + '. ' + t : t;
}

function renderSearch(q) {
  buildSide(''); closeDetail();
  main.textContent = '';
  main.appendChild(h('h1', { text: '찾기' }));
  if (!q) {
    main.appendChild(h('div', { cls: 'empty',
      text: '찾을 말을 넣으면 그 말이 든 문장을 모읍니다 — 항목·이름·단계와 각 장의 본문까지 함께 봅니다.' }));
    return;
  }
  var busy = h('div', { cls: 'empty', text: '문서를 불러오는 중입니다.' });
  main.appendChild(busy);
  searchCorpus(function (rows, bad) {
    if (busy.parentNode) { busy.parentNode.removeChild(busy); }
    var needle = q.toLowerCase();
    var hits = rows.filter(function (r) { return String(r[2]).toLowerCase().indexOf(needle) >= 0; });
    main.appendChild(h('p', { cls: 'lede',
      text: '"' + q + '" — ' + hits.length + '건 · 찾아본 문장 ' + rows.length + '건' }));
    if (bad.length) {
      main.appendChild(h('div', { cls: 'note',
        text: '다음 자료를 읽지 못했습니다. 검색 결과는 읽기에 성공한 자료의 범위입니다: ' + bad.join(', ') + '.' }));
    }
    if (!hits.length) { main.appendChild(h('div', { cls: 'empty', text: '일치하는 것이 없습니다.' })); return; }
    var byKind = Object.create(null), order = [];
    hits.forEach(function (r) {
      if (!byKind[r[0]]) { byKind[r[0]] = []; order.push(r[0]); }
      byKind[r[0]].push(r);
    });
    order.forEach(function (k) {
      var grp = byKind[k], shown = grp.slice(0, 200);
      var d = h('details', { cls: 'sec' });
      d.setAttribute('open', 'open');
      d.appendChild(h('summary', null, [txt(k), h('span', { cls: 'meta', text: grp.length + '건' })]));
      var ul = h('ul', { cls: 'items' });
      shown.forEach(function (r) {
        var li = h('li', null, [
          h('span', { cls: 'txt' }, mark(r[2], needle)),
          h('span', { cls: 'tags' }, [h('span', { cls: 'chip', text: r[3] || '' })])
        ]);
        if (r[1]) li.addEventListener('click', function () { go(r[1]); });
        ul.appendChild(li);
      });
      var body = h('div', { cls: 'body' }, [ul]);
      if (grp.length > shown.length) {
        body.appendChild(h('div', { cls: 'note',
          text: '총 ' + grp.length + '건 중 처음 ' + shown.length + '건을 표시했습니다. 검색어를 구체적으로 입력해 주세요.' }));
      }
      d.appendChild(body);
      main.appendChild(d);
    });
  });
}
function mark(text, needle) {
  var out = [], low = text.toLowerCase(), at = 0;
  while (true) {
    var i = low.indexOf(needle, at);
    if (i < 0) { out.push(txt(text.slice(at))); break; }
    out.push(txt(text.slice(at, i)));
    out.push(h('span', { cls: 'hit', text: text.slice(i, i + needle.length) }));
    at = i + needle.length;
  }
  return out;
}

/* ---- 공통 함수 ---- */
function uniq(xs) {
  var seen = Object.create(null), out = [];
  xs.forEach(function (x) { var k = String(x); if (!seen[k]) { seen[k] = 1; out.push(x); } });
  return out;
}
function mix(a, b) {
  var o = Object.create(null);
  Object.keys(a).forEach(function (k) { o[k] = a[k]; });
  Object.keys(b).forEach(function (k) { o[k] = b[k]; });
  return o;
}

/* ---- URL에 따른 화면 전환 ---- */
function route() {
  routeEpoch += 1;
  var r = parse(), s = r.seg;
  if (!s.length) return renderHome();
  if (s[0] === 'c' && s[1]) {
    if (s[2] === 'i' && s[3] !== undefined) {
      var opt = mix(r.opt, { sel: s[3] });
      renderChapter(s[1], opt);
      needChapter(s[1], function (p) {
        var it = p.items && p.items[Number(s[3])];
        if (it) itemDetail(s[1], Number(s[3]), it);
      });
      return;
    }
    return renderChapter(s[1], r.opt);
  }
  if (s[0] === 'a' && s[1]) return renderAxis(s[1]);
  if (s[0] === 'flow') return renderFlow();
  if (s[0] === 'j' && s[1]) return renderKind(s[1]);
  if (s[0] === 'anchors') return renderAnchors(r.opt);
  if (s[0] === 'terms') return renderTerms();
  if (s[0] === 'src') return renderSource();
  if (s[0] === 's') return renderSearch(decodeRoute(s.slice(1).join('/')));
  return renderHome();
}
window.addEventListener('hashchange', route);

var qbox = document.getElementById('q');
var qtid = null;
qbox.addEventListener('input', function () {
  clearTimeout(qtid);
  qtid = setTimeout(function () {
    var v = qbox.value.trim();
    go(v ? '#/s/' + encodeURIComponent(v) : '#/');
  }, 280);
});
document.getElementById('ident').textContent = '문서 sha256 ' + D.sha256.slice(0, 12);
route();
})();
"""


INDEX_HTML = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>feature 열람 색인</title>
<style>
:root { --bg:#fbfbfa; --panel:#fff; --ink:#1c1c1a; --dim:#6b6b66; --line:#e2e1dc; --accent:#2f5d87; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#16171a; --panel:#1d1f23; --ink:#e6e5e1; --dim:#9a9a94; --line:#2f3238; --accent:#8ab4de; }
}
body { margin:0; background:var(--bg); color:var(--ink);
  __BODY_TYPE__ }
.page { max-width: 900px; margin: 0 auto; padding: 40px 24px 80px; }
h1 { font-size: 22px; margin: 0 0 6px; }
p.lede { color: var(--dim); font-size: 13px; margin: 0 0 26px; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.case { border:1px solid var(--line); border-radius:10px; background:var(--panel);
  padding:16px 18px; margin:0 0 14px; }
table { border-collapse: collapse; width:100%; font-size:13px; }
th, td { border:1px solid var(--line); padding:5px 8px; text-align:left; }
th { background: rgba(127,127,127,0.08); font-weight:600; }
tr.named td { background: rgba(127,127,127,0.10); }
.mono { font-family: __MONO__; }
.find { margin:0 0 10px; }
.find input { width:100%; box-sizing:border-box; padding:9px 12px; font:inherit; font-size:13px;
  color:var(--ink); background:var(--panel); border:1px solid var(--line); border-radius:8px; }
.find input:focus { outline:none; border-color:var(--accent); }
.find .hint { color:var(--dim); font-size:12px; margin:6px 2px 0; }
footer { color:var(--dim); font-size:12px; margin-top:30px; border-top:1px solid var(--line); padding-top:12px; }
</style>
</head>
<body>
<div class="page">
<h1>기능 기획서 열람</h1>
<p class="lede">기능 하나를 구현하려면 무엇을 해야 하는지를 표준 본문에서 뽑아 정리한 문서입니다.
한 줄이 기능 하나이고, 오른쪽 열람을 누르면 그 기능의 화면이 열립니다.</p>
<div class="find">
  <input id="q" type="search" placeholder="찾을 말 — 예: TCI state, 후보 셀, T304" autocomplete="off">
  <p class="hint" id="hint">검색어를 입력하고 기능을 선택하면 해당 기획서에서 검색합니다.</p>
</div>
__CASES__
<footer>항목 = 이 기능을 구현하려면 해야 할 일의 건수. 표준 이름 = 문서가 가리키는 IE·필드 · 메시지 · MAC CE · 절 번호의 가짓수.<br>
이 목록과 각 화면은 기획서에서 자동으로 만들어집니다. 기획서를 고치면 다시 만들어야 합니다.</footer>
</div>
<script>
(function () {
  var box = document.getElementById('q');
  var hint = document.getElementById('hint');
  var doors = [].slice.call(document.querySelectorAll('a.door'));
  var base = doors.map(function (a) { return a.getAttribute('href'); });
  var rows = doors.map(function (a) {
    var tr = a; while (tr && tr.tagName !== 'TR') { tr = tr.parentNode; } return tr;
  });
  function paint() {
    var v = box.value.trim();
    doors.forEach(function (a, i) {
      a.setAttribute('href', v ? base[i] + '#/s/' + encodeURIComponent(v) : base[i]);
      a.textContent = v ? '\u300e' + v + '\u300f 찾기' : '열람';
      var name = (rows[i] && rows[i].getAttribute('data-case') || '').toLowerCase();
      if (rows[i]) { rows[i].className = (v && name.indexOf(v.toLowerCase()) >= 0) ? 'named' : ''; }
    });
    hint.textContent = v
      ? '기능을 선택하면 해당 기획서에서 입력한 검색어를 찾습니다.'
      : '검색어를 입력하고 기능을 선택하면 해당 기획서에서 검색합니다.';
  }
  box.addEventListener('input', paint);
  paint();
})();
</script>
</body>
</html>
"""


# 열람 화면과 색인에 같은 글꼴 설정을 적용한다.
VIEW_CSS = VIEW_CSS.replace("__BODY_TYPE__", BODY_TYPE).replace("__MONO__", MONO_STACK)
INDEX_HTML = INDEX_HTML.replace("__BODY_TYPE__", BODY_TYPE).replace("__MONO__", MONO_STACK)
