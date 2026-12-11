#!/usr/bin/env python3
"""독자 계약 · 판정 가능성 게이트의 반증력 시험.

`check_feature_reader_contract.py` 와 `check_feature_decidability.py` 가 "깨진 입력에서
실제로 FAIL 하는가" 를 확인한다. `MUTATIONS` 에 등록한 변이마다 입력이 바뀌었고,
기대한 blocking FAIL 이 포함되며 게이트가 exit 1 을 돌려주는지 본다. 다른 검사의 동반
FAIL 은 허용하며, 두 게이트의 전체 blocking 검사 목록과의 대응을 자동 검증하지는 않는다.

변이가 문서를 실제로 바꿨는지까지 자기 점검한다 — 앵커를 못 찾아 아무것도 바뀌지 않은
채 FAIL 이 났다면 그것은 반증력의 증거가 아니라 픽스처 결함이다.

용어집과 전역 선언을 직접 변이하는 검사는 모듈을 불러와 해당 경로를 임시 사본으로
갈아 끼운다. 케이스 문서는 `WORK` 아래에 쓰지만, 독립 본문·정의 자리 픽스처는 시험용
케이스 이름의 실제 리포 로그 자리에 쓰고 성공·실패·중단 뒤 걷는다. 그 자리가 이미 있으면
중단한다. 일부 release 검사는 corpus 이름 등록부를 읽으므로 외부 서비스와 무관한 시험은
아니다. 아래에 남긴 과거 확인 건수는 현재 실행 결과를 대신하지 않는다.

## Changelog
- 신설: 두 게이트의 blocking 검사 전부(24종)에 1:1 대응하는 변이 시험.
- `vocab.machine_token` 변이 추가(토큰은 선언에서 뽑는다) + 선언 단일화 지점 제자리
  확인 추가 — 산출물 문구와 게이트 대조 문구를 한 자리에 모아 둔 선언을 비우면 생성이
  멈추는지 본다(본문 변이 검사의 반대편).
- 보호 표기 계약(`vocab.protected_*`) · 완료 판정의 갈래·단계 연결(`completion.anchored_to_lane_step`
  · `completion.rows_distinguishable`) 변이 추가. 보호 표기 쪽은 맨꼴뿐 아니라 조사·서술
  어미가 이어 붙은 꼴('갈래에서는' · '촉발된')도 잡는지 따로 본다 — 닫힌 형태 목록으로
  대조하던 때 빠지던 자리다.
- 선언을 깨면 **검사**가 FAIL 하는지 보는 제자리 확인 추가(`vocab.match_rule_declared` ·
  `vocab.protected_declaration`). 선언 단일화 지점 확인이 "생성이 멈추는가" 를 본다면
  이쪽은 "대조가 조용히 좁아지지 않는가" 를 본다.
- 오검출 반증 추가 — 넓힌 꼬리 쪼갬이 '구축' · '축소' · '단축값' 같은 닮은꼴까지 잡지는
  않는지 본다. 반증력만 키우고 오검출을 안 보면 산출물 쪽에서 멀쩡한 문장을 고치게 된다.
- 주체 대조(`actor.cue_in_evidence_body`) 변이 두 건과 통과 방향 확인 세 건 추가. 회수 기록
  픽스처는 케이스 디렉토리가 아니라 로그 자리에 세운다 — 검사가 그 자리를 읽는 이유가 독립성
  이므로, 픽스처를 케이스 안에 넣으면 시험도 검사와 함께 무효가 된다. 같은 손질에서 행위 항목의
  인용을 선언된 꼬리 꼴(`body_citation.tail`)로 맞췄다: 렌더러가 내는 꼴과 다른 픽스처는 인용을
  뜨는 검사를 통째로 0건으로 만들고, 0건은 위반 없음과 구분되지 않는다.
- 행 단위 release 귀속 변이 세 건 추가(`release.row_own_evidence` · `release.row_identifier_release` ·
  `release.inline_label_identifier`). 마지막 건을 위해 제약값 표에 corpus 가 `-r19` 로 아는 이름과
  (R19) 라벨이 함께 선 행을 심었다 — 라벨이 붙은 줄이 없으면 그 검사는 대조 대상 0건으로 통과해
  '판정했다' 가 아니라 '볼 것이 없었다' 가 되기 때문이다.
  앞은 묶음 단위 검사가 통과하는 자리에서만 깨지도록 세웠다 — 묶음은 자기 release 근거를 그대로
  인용한 채 그 안의 한 행만 반대쪽 근거를 들게 한다. 뒤는 픽스처 본문에 corpus 가 아는 Rel-18
  식별자를 미리 심어 두고 변이에서 Rel-19 접미사를 가진 이름으로 바꾼다 — 통제군이 SKIP 이면
  '깨지는가' 만 보이고 '멀쩡한 입력에서 판정하는가' 는 보이지 않기 때문이다(0건 ≠ 통과).
- 제어 아티팩트 표 변이 세 건 추가(`artifact.unmapped_stated` · `artifact.coverage_stated` ·
  `artifact.linked_in_step_evidence`). 픽스처 갈래 하나에 표를 세우고 그 아래 대응 확보 줄을
  둔다 — 표가 없으면 세 검사가 SKIP 으로만 지나가 반증 확인이 성립하지 않는다. 세 변이는
  서로 격리된다: 빈칸 변이는 이미 대응을 얻은 행을 건드리므로 대응 확보 수를 바꾸지 않고,
  수 변이는 표를 건드리지 않으며, 이름 변이는 연결만 끊는다.
- 물러난 빈 자리 표기 갈래 반증 추가 — 선언이 대상 문구를 고친 뒤 렌더된 적 없는 판본의 칸을
  게이트가 지어낸 문구로 읽지 않는지 네 방향으로 확인한다. 케이스를 고르지 않으므로 어느 판본도
  깨끗하지 않은 날에도 선다.
"""

from __future__ import annotations

import contextlib
import copy
import importlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import plan_doc  # noqa: E402  경로를 세운 뒤에 불러온다

GATES = {
    "reader": (SCRIPT_DIR / "check_feature_reader_contract.py", "FEATURE-READER-CONTRACT"),
    "decide": (SCRIPT_DIR / "check_feature_decidability.py", "FEATURE-DECIDABILITY"),
}

FAIL_RE = re.compile(r"^\[FAIL\]\s+(blocking|advisory)\s+\S+?/(\S+)\s")

WORK: Path

# 회수 기록은 케이스 디렉토리가 아니라 로그 자리에서 온다. 시험 전용 이름을 쓰며,
# FIXTURE_CASE_ABSENT 는 만들지 않는다 — 기록이 없을 때의 판정을 보는 자리다.
FIXTURE_CASE_ID = "fp_gate_fixture"
FIXTURE_CASE_OFF_AXIS = "fp_gate_fixture_off_axis"
FIXTURE_CASE_ABSENT = "fp_gate_fixture_absent"
FIXTURE_CASE_OWNERSHIP = "fp_gate_fixture_ownership"
# 표의 부재 표기는 현재 선언에서 생성해 픽스처와 선언의 표기를 일치시킨다.
FIX_CAP = "ltm-MCG-IntraFreq-r18"
_st = plan_doc.artifact_unmapped_state
CELL_NOT_NAMED_MAC = _st("not_named", column="MAC CE")
CELL_NOT_NAMED_CAP = _st("not_named", column="UE capability")
CELL_UNRESOLVED_CAP = _st("named_but_unresolved", column="UE capability",
                          names=f"`{FIX_CAP}`")
ROW1 = ("| 1 | Measurement Report 전송 | `RRCReconfiguration` | "
        f"{CELL_NOT_NAMED_MAC} | {CELL_UNRESOLVED_CAP} |")
ROW2 = ("| 2 | Switch Command 수신 | `RRCReconfiguration` | "
        f"{CELL_NOT_NAMED_MAC} | {CELL_NOT_NAMED_CAP} |")

ACTOR_CHECK = "actor.cue_in_evidence_body"
UNC_CHECK = "actor.uncontrasted_subject_absent"
FIXTURE_CASE_UNCONTRASTED = "fp_gate_fixture_uncontrasted"
FIXTURE_CASE_OPEN_SUBJECT = "fp_gate_fixture_open_subject"
AXIS_CHECK = "actor.axis_correspondence"
COMPLETION_BLOCK_CHECK = "completion.recovered_axis_block"
_MADE_LOG_DIRS = []


# ---------------------------------------------------------------------------
# 픽스처 — 두 게이트를 모두 통과하는 완전한 케이스
# ---------------------------------------------------------------------------

_CH_RE = re.compile(r"\{CH:([a-z0-9_]+)\}")
_ITEM_RE = re.compile(r"\{ITEM:([a-z0-9_]+)\}")


def item_heading(block_key: str) -> str:
    """선언 블록의 item_label을 읽는다. 비어 있으면 픽스처 오류로 중단한다.

    선언과 다른 제목을 사용하면 해당 블록의 검사가 SKIP할 수 있으므로 픽스처도 같은 제목을 사용한다.
    """
    label = plan_doc.item_label(block_key)
    if not label:
        raise SystemExit(f"픽스처 무결성: 선언 {block_key}.item_label 이 비었다 — "
                         f"픽스처를 지을 수 없다")
    return label


def chapter_heading(cid: str) -> str:
    """장·부록 id에 해당하는 제목과 순서를 선언에서 읽어 마크다운 제목을 만든다.

    해당 id가 없으면 픽스처 오류로 중단한다. 선언의 제목 변경을 픽스처에도 반영한다.
    """
    skel = plan_doc.document_skeleton()
    for c in (skel.get("chapters") or []):
        if str(c.get("id")) == cid:
            return f"## {c.get('order')}. {str(c.get('title') or '').strip()}"
    for a in (skel.get("appendices") or []):
        if str(a.get("id")) == cid:
            return f"## {str(a.get('title') or '').strip()}"
    raise SystemExit(f"픽스처 무결성: 선언 document_skeleton 에 챕터 {cid!r} 이 없다 — "
                     f"픽스처를 지을 수 없다")


_REL_RE = re.compile(r"\{REL:(base|delta|untagged)((?::[^}:\s]+)*)\}")


def release_heading(kind: str, **vals) -> str:
    """선언된 release 제목 형식에 값을 넣고 공통 파서가 인식하는지 확인한다.

    형식 누락·치환하지 못한 값·파싱 실패는 픽스처 오류로 중단한다. 제목 변경으로 release
    변이 검사가 대상 0건이 되는 상황을 방지한다.
    """
    surf = str((plan_doc.release_attribution().get("label_surface") or {}).get(kind) or "")
    if not surf:
        raise SystemExit(f"release 묶음 표기 `{kind}` 선언이 없다 — 이 픽스처는 성립하지 않는다")
    out = surf
    for k, v in vals.items():
        out = out.replace("{" + k + "}", v)
    if "{" in out or "}" in out:
        raise SystemExit(f"release 묶음 표기 `{kind}` 에 못 채운 자리가 남았다: {out!r}")
    if plan_doc.parse_release_heading(out) is None:
        raise SystemExit(f"지은 제목이 선언 문법으로 되읽히지 않는다: {out!r}")
    return out


def _rel_slot(m) -> str:
    kind = m.group(1)
    args = [a for a in m.group(2).split(":") if a]
    keys = {"base": ["release"], "delta": ["release", "base"], "untagged": []}[kind]
    if len(args) != len(keys):
        raise SystemExit(f"release 자리 인자 수가 맞지 않다: {m.group(0)!r}")
    return release_heading(kind, **dict(zip(keys, args)))


def fill(text: str) -> str:
    """픽스처의 ANCHOR_ABSENT·CH 자리표시자를 현재 선언 값으로 치환한다."""
    text = _CH_RE.sub(lambda m: chapter_heading(m.group(1)), text)
    text = _ITEM_RE.sub(lambda m: "#### " + item_heading(m.group(1)), text)
    text = text.replace("{ANCHOR_ABSENT}", plan_doc.completion_anchor_absent())
    text = _REL_RE.sub(_rel_slot, text)
    for slot, val in (("{CELL_NOT_NAMED_MAC}", CELL_NOT_NAMED_MAC),
                      ("{CELL_NOT_NAMED_CAP}", CELL_NOT_NAMED_CAP),
                      ("{CELL_UNRESOLVED_CAP}", CELL_UNRESOLVED_CAP)):
        text = text.replace(slot, val)
    return text


def build_plan() -> str:
    """선언된 장 순서·제목과 레이어 소절을 가진 최소 계획 문서 픽스처를 만든다.

    담당이 없는 장에도 ### 소절을 넣어 앞 장의 소절 본문이 다음 장까지 포함되지 않게 한다."""
    return fill("""# 시험용 이동성 기능 — 구현 계획

{CH:reading}

### 목차

| 자리 | 장 | 이 장의 주체 | 이 장이 담는 레이어 | 항목 수 |
| --- | --- | --- | --- | --- |
| 4 | 단말 물리계층 | UE-PHY | - | - |
| 5 | 단말 MAC | UE-MAC | 매체 접근 제어 | 1 |
| 7 | 단말 RRC | UE-RRC | 무선 자원 제어 | 1 |
| 9 | 망 | gNB-DU | 무선 접속망 인터페이스 | 1 |

{CH:scope}

| 항목 | 내용 |
| --- | --- |
| 대상 기능 | 시험용 이동성 기능 |
| 기준 문서 | TS 38.331 · TS 38.321 · TS 38.473 |

Rel-18 에서 기본 동작이 규정되었고 Rel-19 에서 확장이 더해졌다.

다루지 않는 것: 코어망 내부 절차, 과금 동작.

{CH:flow}

### 절차 — 상위 계층 측정 기반 전환

개시 조건: Neighbor Cell Measurement Report 조건이 만족될 때 `TS-38331-Rel-18-0001`

| # | 단계 | 선행 조건 | 주체 → 상대 | 교환 수단 | 근거 |
| ---: | --- | --- | --- | --- | --- |
| 1 | Measurement Report 전송 | 선행 조건 없음 | UE → gNB | 상향 RRC 메시지 | `TS-38331-Rel-18-0001` |
| 2 | Switch Command 수신 | 보고가 망에 올라와 있을 것 (→ 1번 단계) | gNB → UE | RRC 설정 IE | `TS-38331-Rel-18-0001` |

**단계별 제어 아티팩트**

| # | 단계 | RRC IE | MAC CE | UE capability | 정의 자리 |
| ---: | --- | --- | --- | --- | --- |
| 1 | Measurement Report 전송 | `RRCReconfiguration` | {CELL_NOT_NAMED_MAC} | {CELL_UNRESOLVED_CAP} | `38.331-asn1-RRCReconfiguration-001` |
| 2 | Switch Command 수신 | `RRCReconfiguration` | {CELL_NOT_NAMED_MAC} | {CELL_NOT_NAMED_CAP} | `38.331-asn1-RRCReconfiguration-001` |

> 대응 확보: 단계 2 중 2

### 절차 — 하위 계층 측정 기반 전환

개시 조건: 하위 계층 보고가 실행 조건을 만족할 때 `TS-38321-Rel-18-0002`

| # | 단계 | 선행 조건 | 주체 → 상대 | 교환 수단 | 근거 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 하위 계층 보고 전송 | 선행 조건 없음 | UE → gNB | MAC CE | `TS-38321-Rel-18-0002` |
| 2 | 전환 실행 | 보고가 망에 올라와 있을 것 (→ 1번 단계) | UE → gNB | Random Access 절차 | `TS-38321-Rel-18-0002` |
| 3 | 실행 조건 평가 | 선행 조건 없음 | UE | 교환 없음(자기 처리) | `TS-38321-Rel-18-0002` |
| 4 | 개시 보고 | 실행 조건이 만족됐을 것 (→ 3번 단계) | UE → gNB | L1 Measurement Report 또는 상향 RRC 메시지 | `TS-38321-Rel-18-0002` |

### 절차 — 후보 셀 준비

개시 조건: 상위 노드가 후보 셀 설정을 요청할 때 `TS-38473-Rel-18-0005`

| # | 단계 | 선행 조건 | 주체 → 상대 | 교환 수단 | 근거 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 후보 셀 설정 전달 | 선행 조건 없음 | gNB → gNB | 노드 간 메시지 | `TS-38473-Rel-18-0005` |

{CH:ue_phy}

### 이 담당에 배정된 항목

이 담당으로 배정된 항목이 없다.

{CH:ue_mac}

### 매체 접근 제어 `mac`

근거 상태: 표준 근거 있음

{ITEM:normative_actor_rules}

##### {REL:base:Rel-18}

- **[UE-MAC]** 하위 계층 보고 조건이 만족되면 상위 계층에 알린다. — `TS-38321-Rel-18-0002`

##### {REL:delta:Rel-19:Rel-18}

- **[UE-MAC]** 확장된 보고 조건도 함께 평가한다. — `TS-38321-Rel-19-0004`

{ITEM:constraint_bounds}

| 항목 | 최소 | 최대 | 단위 | 근거 |
| --- | --- | --- | --- | --- |
| 보고 주기 | 20 | 640 | ms | `TS-38321-Rel-18-0002` |
| `T304` 만료 시간 | 근거 못 찾음 | 근거 못 찾음 | ms | 근거 못 찾음 |

{ITEM:completion_criteria}

| 판정 대상 | Path · 단계 | 판정 | 관측 항목 | 근거 |
| --- | --- | --- | --- | --- |
| 절차 | 하위 계층 측정 기반 전환 · 1 | 성공 | 하위 계층 보고가 상위 계층에 전달됨 | `TS-38321-Rel-18-0002` |
| 절차 | 하위 계층 측정 기반 전환 · 1 | 실패 | 보고 조건 평가가 주기 안에 끝나지 않음 | `TS-38321-Rel-18-0002` |
| 구현 | {ANCHOR_ABSENT} | 성공 | 보고 조건 평가 경로가 모두 동작 | `TS-38321-Rel-18-0002` |
| 구현 | {ANCHOR_ABSENT} | 실패 | 확장된 보고 조건 평가가 빠져 있음 | `TS-38321-Rel-18-0002` |

{CH:ue_l2u}

### 이 담당에 배정된 항목

이 담당으로 배정된 항목이 없다.

{CH:ue_rrc}

### 무선 자원 제어 `rrc`

근거 상태: 표준 근거 있음

{ITEM:normative_actor_rules}

##### {REL:base:Rel-18}

- **[UE-RRC]** 후보 셀 설정을 저장하고 실행 조건이 맞으면 적용한다(대상 설정은 `LTM-CSI-ReportConfig`). — `TS-38331-Rel-18-0001`

##### {REL:delta:Rel-19:Rel-18}

- **[UE-RRC]** 다른 주파수의 후보 셀 설정도 함께 저장한다. — `TS-38331-Rel-19-0003`

{ITEM:constraint_bounds}

| 항목 | 최소 | 최대 | 단위 | 근거 |
| --- | --- | --- | --- | --- |
| 저장 가능한 후보 셀 수 | 1 | 8 | 개 | `TS-38331-Rel-18-0001` |
| 후보 셀별 `LTM-NZP-CSI-RS-ResourceSet` 자원 인덱스 수 (R19) | 1 | 16 | 개 | `TS-38331-Rel-19-0003` |

{ITEM:completion_criteria}

| 판정 대상 | Path · 단계 | 판정 | 관측 항목 | 근거 |
| --- | --- | --- | --- | --- |
| 절차 | 상위 계층 측정 기반 전환 · 2 | 성공 | 전환 완료 메시지가 상대에게 도달 | `TS-38331-Rel-18-0001` |
| 절차 | 상위 계층 측정 기반 전환 · 2 | 실패 | 타이머 만료 후 Reconfiguration 절차 개시 | `TS-38331-Rel-18-0001` |
| 구현 | {ANCHOR_ABSENT} | 성공 | 설정 저장과 적용 경로가 모두 동작 | `TS-38331-Rel-18-0001` |
| 구현 | {ANCHOR_ABSENT} | 실패 | 저장 한도 초과 요청을 거절하지 못함 | `TS-38331-Rel-18-0001` |

{CH:ue_common}

### 이 담당에 배정된 항목

이 담당으로 배정된 항목이 없다.

{CH:nw}

### 무선 접속망 인터페이스 `ng_ran_interfaces`

근거 상태: 표준 근거 있음

{ITEM:normative_actor_rules}

##### {REL:base:Rel-18}

- **[gNB-DU]** 후보 셀 설정을 상위 노드에 전달한다. — `TS-38473-Rel-18-0005`

##### {REL:delta:Rel-19:Rel-18}

- **[gNB-DU]** 확장된 후보 셀 설정도 함께 전달한다. — `TS-38473-Rel-19-0006`

{ITEM:constraint_bounds}

| 항목 | 최소 | 최대 | 단위 | 근거 |
| --- | --- | --- | --- | --- |
| 준비 가능한 후보 셀 수 | 1 | 8 | 개 | `TS-38473-Rel-18-0005` |

{ITEM:completion_criteria}

| 판정 대상 | Path · 단계 | 판정 | 관측 항목 | 근거 |
| --- | --- | --- | --- | --- |
| 절차 | 후보 셀 준비 · 1 | 성공 | 준비 응답을 요청 노드가 수신 | `TS-38473-Rel-18-0005` |
| 절차 | 후보 셀 준비 · 1 | 실패 | 준비 거절 응답을 수신 | `TS-38473-Rel-18-0005` |
| 구현 | {ANCHOR_ABSENT} | 성공 | 설정 전달 경로가 모두 동작 | `TS-38473-Rel-18-0005` |
| 구현 | {ANCHOR_ABSENT} | 실패 | 한도 초과 요청을 거절하지 못함 | `TS-38473-Rel-18-0005` |

{CH:test}

### 완료 판정 모음

| 레이어 | 무엇을 통과하면 끝인가 | 근거 |
| --- | --- | --- |
| 무선 자원 제어 | 전환 완료 도달과 한도 초과 거절이 모두 확인됨 | `TS-38331-Rel-18-0001` |
| 매체 접근 제어 | 보고 전달과 확장 조건 평가가 모두 확인됨 | `TS-38321-Rel-18-0002` |
| 무선 접속망 인터페이스 | 준비 응답 수신과 한도 초과 거절이 모두 확인됨 | `TS-38473-Rel-18-0005` |

{CH:impact}

| 문서 | 변경 성격 | 근거 |
| --- | --- | --- |
| TS 38.331 | 후보 셀 설정 필드 추가 | `TS-38331-Rel-19-0003` |
| TS 38.321 | 보고 조건 확장 | `TS-38321-Rel-19-0004` |

{CH:anchors}

| 이름 | 어디에서 다루는가 |
| --- | --- |
| `LTM-CSI-ReportConfig` | 무선 자원 제어 |
| `RRCReconfiguration` | 상위 계층 측정 기반 전환 |

{CH:terms}

| 이 문서의 표기 | 뜻 |
| --- | --- |
| 근거 상태 | 표준 문서에서 해당 규정을 찾았는지에 대한 표시 |
| 절차 Path | 개시 조건이 서로 다른 동작 흐름 |
""")


def build_scope() -> str:
    return """# 시험용 이동성 기능 — 범위

## 대상

시험용 이동성 기능. Rel-18 에서 들어온 기본 동작과 Rel-19 에서 더해진 확장을 다룬다.

## 다루지 않는 것

코어망 내부 절차와 과금 동작은 다루지 않는다.
"""


def build_ledger() -> str:
    """식별자 열 이름을 현재 선언에서 읽어 근거 원장 픽스처를 만든다."""
    idcol = str(plan_doc.ledger_table("chunk")["id_column"])
    return f"""# 시험용 이동성 기능 — 근거 대장

| {idcol} | 문서 | 인용 |
| --- | --- | --- |
| `TS-38331-Rel-18-0001` | TS 38.331 | 후보 셀 설정 저장과 적용 |
| `TS-38321-Rel-18-0002` | TS 38.321 | 하위 계층 보고 조건 |
| `TS-38473-Rel-18-0005` | TS 38.473 | 후보 셀 준비 요청 |
"""


def build_log() -> dict:
    """축별 verdict·specs와 본문 컬렉션 hit.spec을 가진 회수 로그 픽스처를 만든다.

    own_body_specs와 완료 판정 표 요구 조건을 시험할 수 있도록 값을 채운다."""
    def hits(spec, n):
        return [{"chunkId": f"{spec}-fixture-{i:03d}", "spec": spec} for i in range(1, n + 1)]
    return {
        "feature": "시험용 이동성 기능",
        "case_id": FIXTURE_CASE_ID,
        "axes": [
            {"axis_id": "rrc", "verdict": "recovered", "specs": ["38.331"],
             "probes": [{"query": "후보 셀 설정 저장 개수 상한",
                         "collection": "ran2_ts_sections", "hits": hits("38.331", 2)}]},
            {"axis_id": "mac", "verdict": "recovered", "specs": ["38.321"],
             "probes": [{"query": "T304 만료 시간 규정",
                         "collection": "ran2_ts_sections", "hits": hits("38.321", 1)},
                        {"query": "하위 계층 보고 주기 상한",
                         "collection": "ran2_ts_sections", "hits": hits("38.321", 2)}]},
            {"axis_id": "ng_ran_interfaces", "verdict": "recovered", "specs": ["38.473"],
             "probes": [{"query": "후보 셀 준비 응답 절차",
                         "collection": "ran3_ts_sections", "hits": hits("38.473", 2)}]},
        ],
    }


def build_bodies() -> dict:
    """주체 대조용 합성 본문을 담은 회수 기록 픽스처.

    시험용 로그 자리에 두어 게이트가 케이스 문서 밖의 본문을 읽는 경로를 확인한다.
    로그 위치를 분리했다는 사실이 원문 회수나 출처의 독립성을 입증하지는 않는다.
    정의 자리 등록부와 다른 본문 변형도 별도 시험용 로그에 선다.

    아래 문장은 시험을 위해 작성한 합성 본문이며 표준 원문 인용이 아니다. 레이어 주어
    ("The MAC entity shall ...")와 총칭 주어("The UE shall ...")를 넣어 직접 대조와
    소유 축 인용이라는 두 코드 경로를 겨냥한다.
    """
    return {
        "case_id": FIXTURE_CASE_ID,
        "bodies": {
            "TS-38331-Rel-18-0001": {
                "axis_id": "rrc",
                "body": "The UE shall store the candidate cell configurations received in the "
                        "RRCReconfiguration message and shall apply a stored configuration when "
                        "the associated execution condition is fulfilled.",
            },
            "TS-38331-Rel-19-0003": {
                "axis_id": "rrc",
                "body": "The UE shall store candidate cell configurations of a frequency other "
                        "than the frequency of the serving cell.",
            },
            "TS-38321-Rel-18-0002": {
                "axis_id": "mac",
                "body": "The MAC entity shall, when the configured report condition is met, "
                        "indicate the report to upper layers.",
            },
            "TS-38321-Rel-19-0004": {
                "axis_id": "mac",
                "body": "The MAC entity shall also evaluate the extended report conditions "
                        "configured for the candidate cells.",
            },
            "TS-38473-Rel-18-0005": {
                "axis_id": "ng_ran_interfaces",
                "body": "The gNB-DU shall include the candidate cell configuration in the "
                        "UE CONTEXT MODIFICATION RESPONSE message.",
            },
            "TS-38473-Rel-19-0006": {
                "axis_id": "ng_ran_interfaces",
                "body": "The gNB-DU shall include the extended candidate cell configuration "
                        "when the corresponding capability is indicated.",
            },
        },
    }


def build_bodies_off_axis() -> dict:
    """본문과 인용 ID는 유지하고 한 청크의 회수 축만 다른 축으로 변경한 기록을 만든다."""
    b = build_bodies()
    b["case_id"] = FIXTURE_CASE_OFF_AXIS
    b["bodies"]["TS-38331-Rel-18-0001"] = dict(
        b["bodies"]["TS-38331-Rel-18-0001"], axis_id="mac")
    return b


def build_bodies_ownership() -> dict:
    """MAC 축에 RRC 규범 주어가 있는 본문을 추가해 UE-RRC 귀속 대조 입력을 만든다."""
    b = build_bodies()
    b["case_id"] = FIXTURE_CASE_OWNERSHIP
    b["bodies"]["TS-38331-Rel-18-0007"] = {
        "axis_id": "mac",
        "body": "The RRC shall configure the MAC entity with the candidate cell report "
                "conditions before the candidate configuration is stored.",
    }
    return b


def build_definition_sites() -> dict:
    """아티팩트 표의 미확보·해당 없음 상태와 대조할 합성 정의 등록부를 만든다.

    RRC IE와 UE capability의 이름·정의 청크를 등록한다. MAC CE는 등록하지 않아 이름이
    없는 종류를 해당 없음으로 표시하는 정상 입력도 함께 검사한다.
    """
    return {
        "schema_version": 1,
        "case_id": FIXTURE_CASE_ID,
        "identifiers": [
            {"display": "RRCReconfiguration", "name": "RRCReconfiguration",
             "via": {"rrc_ie": "resolution"},
             "sites": {"rrc_ie": [{"chunkId": "38.331-asn1-RRCReconfiguration-001"}]}},
            {"display": FIX_CAP, "name": FIX_CAP,
             "via": {"ue_capability": "resolution"},
             "sites": {"ue_capability": [
                 {"chunkId": "38.306-cap-4.2.9-ltm-MCG-IntraFreq-r18-001"}]}},
        ],
    }


def write_bodies(case_id: str, bodies: dict, sites: dict | None = None) -> Path:
    """시험용 회수 본문을 로그 경로에 쓰고 생성한 경로를 정리 목록에 등록한다.

    기존 파일이 있으면 AssertionError로 중단해 덮어쓰기를 방지한다."""
    planning_common = importlib.import_module("planning_common")
    gate = importlib.import_module("check_feature_decidability")
    d = planning_common.log_dir_ro(case_id)
    if d.exists():
        raise AssertionError(f"회수 로그 자리가 이미 차 있다: {d} — 시험 전용 이름이 아니다")
    d.mkdir(parents=True)
    _MADE_LOG_DIRS.append(d)
    (d / gate.BODIES_NAME).write_text(
        json.dumps(bodies, ensure_ascii=False, indent=2), encoding="utf-8")
    if sites is not None:
        reader = importlib.import_module("check_feature_reader_contract")
        (d / reader.DEFINITION_SITES_NAME).write_text(
            json.dumps(sites, ensure_ascii=False, indent=2), encoding="utf-8")
    return d


def drop_fixture_logs() -> None:
    """이 시험이 생성해 추적한 회수 기록 디렉토리를 내용과 함께 삭제한다."""
    while _MADE_LOG_DIRS:
        try:
            shutil.rmtree(_MADE_LOG_DIRS[-1])
        except FileNotFoundError:
            pass
        _MADE_LOG_DIRS.pop()


def write_case(dst: Path, log, scope, plan, ledger) -> None:
    """계획·원장·회수 기록·분할 뷰를 포함한 시험용 케이스를 작성한다."""
    dst.mkdir(parents=True, exist_ok=True)
    if plan is not None:
        (dst / "01_feature_plan.md").write_text(plan, encoding="utf-8")
    if scope is not None:
        (dst / "00_feature_scope.md").write_text(scope, encoding="utf-8")
    if ledger is not None:
        (dst / "02_evidence_ledger.md").write_text(ledger, encoding="utf-8")
    if log is not None:
        (dst / "retrieval_log.json").write_text(
            json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    if plan is not None:
        importlib.import_module("plan_split").write_split(dst)


def run_gate(gate: str, case_dir: Path) -> tuple:
    script, token = GATES[gate]
    p = subprocess.run([sys.executable, str(script), "--case-dir", str(case_dir)],
                       capture_output=True, text=True)
    fails = set()
    for line in p.stdout.splitlines():
        m = FAIL_RE.match(line.strip())
        if m and m.group(1) == "blocking":
            fails.add(m.group(2))
    return p.returncode, fails, token in p.stdout, p.stdout + p.stderr


# ---------------------------------------------------------------------------
# 변이 도우미
# ---------------------------------------------------------------------------

def gate_row(gate: str, case_dir: Path, check: str) -> tuple:
    """게이트 출력에서 검사 id에 해당하는 판정과 설명을 추출한다.

    실패 id 집합에 포함되지 않은 PASS와 SKIP을 구분하기 위해 해당 출력 행을 읽는다.
    """
    _rc, _fails, _tok, out = run_gate(gate, case_dir)
    marker = "/" + check + " "
    for line in out.splitlines():
        line = line.strip()
        if marker in line and line.startswith("["):
            status = line[1:line.index("]")]
            detail = line.split(" — ", 1)[1] if " — " in line else ""
            return (status, detail)
    return ("없음", "그 검사 행이 출력에 없다")


def sub(docs: dict, key: str, old: str, new: str) -> None:
    """앵커를 한 번 치환한다. 앵커가 없으면 AssertionError를 발생시킨다."""
    old, new = fill(old), fill(new)
    txt = docs[key]
    if old not in txt:
        raise AssertionError(f"변이 앵커 없음 [{key}]: {old[:60]!r}")
    docs[key] = txt.replace(old, new, 1)


def machine_token() -> str:
    """변이 본문에 넣을 기계 토큰을 현재 선언에서 골라 반환한다.

    토큰이 없으면 변이를 만들 수 없으므로 AssertionError로 중단한다.
    """
    toks = sorted(importlib.import_module("plan_doc").machine_tokens())
    if not toks:
        raise AssertionError("선언된 기계 토큰이 없다 — 이 변이는 성립하지 않는다")
    return toks[0]


IMPACT_H = chapter_heading("impact")
OWNER_H = chapter_heading("ue_phy")
# 선언에 없는 제목 — 챕터 제목 변조 변이가 겨냥하는 자리. 선언과 겹치면 변이가 무효라 확인한다.
IMPACT_PROBE_H = IMPACT_H + " ZZ-PROBE"
if any(IMPACT_PROBE_H.endswith(str(c.get("title") or "").strip())
       for c in (plan_doc.document_skeleton().get("chapters") or [])):
    raise SystemExit(f"픽스처 무결성: 변조 제목 {IMPACT_PROBE_H!r} 이 선언에 있다 — 변이가 무효다")

STEP_TABLE_1 = """| # | 단계 | 선행 조건 | 주체 → 상대 | 교환 수단 | 근거 |
| ---: | --- | --- | --- | --- | --- |
| 1 | Measurement Report 전송 | 선행 조건 없음 | UE → gNB | 상향 RRC 메시지 | `TS-38331-Rel-18-0001` |
| 2 | Switch Command 수신 | 보고가 망에 올라와 있을 것 (→ 1번 단계) | gNB → UE | RRC 설정 IE | `TS-38331-Rel-18-0001` |"""

NG_COMPLETION_BLOCK = """{ITEM:completion_criteria}

| 판정 대상 | Path · 단계 | 판정 | 관측 항목 | 근거 |
| --- | --- | --- | --- | --- |
| 절차 | 후보 셀 준비 · 1 | 성공 | 준비 응답을 요청 노드가 수신 | `TS-38473-Rel-18-0005` |
| 절차 | 후보 셀 준비 · 1 | 실패 | 준비 거절 응답을 수신 | `TS-38473-Rel-18-0005` |
| 구현 | {ANCHOR_ABSENT} | 성공 | 설정 전달 경로가 모두 동작 | `TS-38473-Rel-18-0005` |
| 구현 | {ANCHOR_ABSENT} | 실패 | 한도 초과 요청을 거절하지 못함 | `TS-38473-Rel-18-0005` |
"""


# (이름, 무엇을 깨는가, 게이트, 기대 검사 id, 변이 함수)
MUTATIONS = [
    # ---- 제어 아티팩트 표 ------------------------------------------------
    ("대응 없는 칸을 빈칸으로",
     "대응을 찾지 못한 칸을 `근거 미확보` 대신 빈칸으로 둠 — '해당 없음' 과 '못 찾음' 이 겹침",
     "reader", "artifact.unmapped_stated",
     lambda log, docs: sub(docs, "plan", ROW1,
                           "| 1 | Measurement Report 전송 | `RRCReconfiguration` |  | "
                           f"{CELL_UNRESOLVED_CAP} |")),

    ("대응 확보 수를 표와 어긋나게",
     "표 아래에 적은 대응 확보 수가 표를 다시 센 값과 다름",
     "reader", "artifact.coverage_stated",
     lambda log, docs: sub(docs, "plan",
                           "> 대응 확보: 단계 2 중 2",
                           "> 대응 확보: 단계 2 중 1")),

    ("단계 근거에 서지 않는 이름을 칸에",
     "아티팩트 이름을 그 단계의 근거 본문에 없는 이름으로 바꿈 — 독자가 건너갈 다리가 끊김",
     "decide", "artifact.linked_in_step_evidence",
     lambda log, docs: sub(docs, "plan", ROW1,
                           ROW1.replace("`RRCReconfiguration`",
                                        "`RRCReconfigurationSidelink`"))),

    ("빈 자리를 선언 밖 문구로",
     "빈 칸을 선언에 없는 문구로 적음 — 문구가 어느 축인지 알 수 없어 독자가 무엇을 할지 갈리지 않음",
     "reader", "artifact.unmapped_axis_grounded",
     lambda log, docs: sub(docs, "plan", ROW1,
                           ROW1.replace(CELL_NOT_NAMED_MAC, "근거 미확보"))),

    ("못 찾은 이름을 등록부에 없는 이름으로",
     "「근거 못 찾음」 칸이 정의 자리 등록부에 없는 이름을 듦 — 독자를 실재하지 않는 이름으로 보냄",
     "reader", "artifact.unmapped_axis_grounded",
     lambda log, docs: sub(docs, "plan", ROW1,
                           ROW1.replace(f"`{FIX_CAP}`", "`ltm-NoSuchCapability-r18`"))),

    ("못 찾았다면서 무엇을 못 찾았는지는 안 적기",
     "「근거 못 찾음」 칸이 이름 자리를 산문으로 채움 — 표준 원문을 열라면서 무엇을 찾을지는 안 줌",
     "reader", "artifact.unmapped_axis_grounded",
     lambda log, docs: sub(docs, "plan", ROW1,
                           ROW1.replace(f"`{FIX_CAP}`", "알 수 없음"))),

    ("부르는 이름이 있는데 성립하지 않는다고 적기",
     "단계 서술이 등록부의 이름을 부르는데 그 종류 칸을 「해당 없음」 으로 둠 — 있는 것을 없다고 적음",
     "reader", "artifact.unmapped_axis_grounded",
     lambda log, docs: sub(docs, "plan", ROW2,
                           ROW2.replace("Switch Command 수신",
                                        f"Switch Command 수신 — `{FIX_CAP}` 보유 시"))),

    # ---- 독자 계약 게이트 ------------------------------------------------
    ("용어집 표제어를 본문에 그대로",
     "산출물 본문에 `[SPECTRA-coined]` 내부 용어(프로브)를 노출",
     "reader", "vocab.coined_term_in_body",
     lambda log, docs: sub(docs, "plan",
                           IMPACT_H + "\n",
                           IMPACT_H + "\n\n각 레이어마다 프로브를 돌려 확인했다.\n")),

    ("기계 토큰을 본문에 그대로",
     "선언에서 뽑은 여러 마디 기계 토큰을 산문 줄에 노출",
     "reader", "vocab.machine_token",
     lambda log, docs: sub(docs, "plan",
                           IMPACT_H + "\n",
                           IMPACT_H + "\n\n남은 항목의 상태는 "
                           f"{machine_token()} 이다.\n")),

    ("표준 영문 표기를 한국어로 옮김",
     "`keep_source` 로 선언된 표기(Random Access)를 한국어로 옮겨 적음",
     "reader", "vocab.protected_keep_source",
     lambda log, docs: sub(docs, "plan",
                           "| 2 | 전환 실행 | 보고가 망에 올라와 있을 것 (→ 1번 단계) | UE → gNB | Random Access 절차 |",
                           "| 2 | 전환 실행 | 보고가 망에 올라와 있을 것 (→ 1번 단계) | UE → gNB | 임의 접속 |")),

    ("보호 표기에 조사가 붙은 꼴",
     "`갈래` 에 조사 두 개가 이어 붙은 꼴(갈래+에서+는) — 닫힌 형태 목록으로는 빠지는 자리",
     "reader", "vocab.protected_keep_source",
     lambda log, docs: sub(docs, "plan",
                           IMPACT_H + "\n",
                           IMPACT_H + "\n\n두 갈래에서는 같은 설정을 쓴다.\n")),

    ("보호 표기에 서술 어미가 붙은 꼴",
     "`촉발` 에 서술 어미가 붙은 꼴(촉발+된) — 조사 목록만으로는 빠지는 자리",
     "reader", "vocab.protected_keep_source",
     lambda log, docs: sub(docs, "plan",
                           IMPACT_H + "\n",
                           IMPACT_H + "\n\n하위 계층 보고로 촉발된 전환이다.\n")),

    ("한 개념을 두 표기로",
     "`unify` 로 선언된 표기(목표 셀)를 통일 대상 표기 대신 사용",
     "reader", "vocab.protected_unify",
     lambda log, docs: sub(docs, "plan",
                           IMPACT_H + "\n",
                           IMPACT_H + "\n\n목표 셀 설정도 함께 저장한다.\n")),

    ("판정 없는 병기를 본문에",
     "선언이 판정한 적 없는 한국어(영문) 병기를 본문에 심음 — 본문이 표준 표기를 알면서 "
     "한국어로 적기로 한 판단이 선언 밖에 서 있는 자리",
     "reader", "vocab.protected_candidates_adjudicated",
     lambda log, docs: sub(docs, "plan",
                           IMPACT_H + "\n",
                           IMPACT_H + "\n\n대역폭 부분(Bandwidth Part) 설정도 "
                           "함께 본다.\n")),

    ("원문에만 서고 본문에 없는 표기",
     "인용 원문 칸에 선 여러 낱말짜리 표기가 본문에는 한 번도 나타나지 않음 — 본문이 그 "
     "개념을 다른 표기로 부르고 있는데 병기가 없어 앞 갈래로는 보이지 않는 자리",
     "reader", "vocab.protected_candidates_adjudicated",
     lambda log, docs: sub(docs, "ledger",
                           "| `TS-38473-Rel-18-0005` | TS 38.473 | 후보 셀 준비 요청 |",
                           "| `TS-38473-Rel-18-0005` | TS 38.473 | 후보 셀 준비 요청 |\n"
                           "| `TS-38473-Rel-18-0006` | TS 38.473 | the Beam Failure Recovery "
                           "procedure shall be initiated by the UE |")),

    ("앞말이 붙어 한 어절이 된 보호 표기",
     "보호 표기 앞에 다른 말이 붙어 한 어절이 된 꼴(비+서빙 셀) — 옮겨 적기를 잡는 행의 "
     "경계가 어절 앞머리라 그 행은 지나가고, 병기도 없어 앞 두 갈래로도 보이지 않는 자리",
     "reader", "vocab.protected_candidates_adjudicated",
     lambda log, docs: sub(docs, "plan",
                           IMPACT_H + "\n",
                           IMPACT_H + "\n\n비서빙 셀 관심 표시도 함께 본다.\n")),

    ("근거 상태 표기를 선언 밖 문구로",
     "`근거 상태:` 값이 선언된 4개 표기 중 어느 것도 아님",
     "reader", "vocab.verdict_surface",
     lambda log, docs: sub(docs, "plan",
                           "### 무선 자원 제어 `rrc`\n\n근거 상태: 표준 근거 있음",
                           "### 무선 자원 제어 `rrc`\n\n근거 상태: 대체로 있음")),

    ("역할 챕터 제목 변조",
     "선언된 챕터 제목과 다른 `##` 가 존재",
     "reader", "skeleton.role_chapters",
     lambda log, docs: sub(docs, "plan",
                           IMPACT_H,
                           IMPACT_PROBE_H)),

    ("단말 챕터에 망 주체 동작",
     "단말 챕터 안에 side=network 주체(gNB-DU) 동작이 들어감",
     "reader", "skeleton.actor_chapter_placement",
     lambda log, docs: sub(docs, "plan",
                           "- **[UE-RRC]** 후보 셀 설정을 저장하고",
                           "- **[gNB-DU]** 후보 셀 설정을 저장하고")),

    ("절차 갈래 선언 챕터에서 갈래 제거",
     "lanes 를 싣기로 선언한 챕터에 이름 붙은 절차 갈래가 0개",
     "reader", "lane.declared",
     lambda log, docs: (
         sub(docs, "plan", "### 절차 — 상위 계층 측정 기반 전환", "### 상위 계층 측정 기반 전환 안내"),
         sub(docs, "plan", "### 절차 — 하위 계층 측정 기반 전환", "### 하위 계층 측정 기반 전환 안내"),
         sub(docs, "plan", "### 절차 — 후보 셀 준비", "### 후보 셀 준비 안내"))),

    ("개시 조건에서 근거 제거",
     "절차 갈래 개시 조건에 chunkId 인용이 없음",
     "reader", "lane.trigger_grounded",
     lambda log, docs: sub(docs, "plan",
                           "개시 조건: Neighbor Cell Measurement Report 조건이 만족될 때 `TS-38331-Rel-18-0001`",
                           "개시 조건: Neighbor Cell Measurement Report 조건이 만족될 때")),

    ("절차 단계표를 갈래 밖에 배치",
     "어느 절차 갈래에도 속하지 않는 단계표가 존재",
     "reader", "lane.step_assignment",
     lambda log, docs: sub(docs, "plan",
                           OWNER_H + "\n",
                           OWNER_H + "\n\n" + STEP_TABLE_1 + "\n")),

    ("교환 수단을 선언 밖 산문으로",
     "단계 표의 교환 수단 칸을 선언에 없는 표기로 적어 같은 수단이 표마다 다른 말로 불림",
     "reader", "lane.step_means_declared",
     lambda log, docs: sub(docs, "plan",
                           "| 1 | 하위 계층 보고 전송 | 선행 조건 없음 | UE → gNB | MAC CE |",
                           "| 1 | 하위 계층 보고 전송 | 선행 조건 없음 | UE → gNB | MAC 제어 요소 |")),

    ("대안 수단 가운데 하나를 선언 밖으로",
     "규격이 대안으로 적은 수단을 이어 적을 때 한쪽만 선언 밖이면 통째 대조는 놓친다",
     "reader", "lane.step_means_declared",
     lambda log, docs: sub(docs, "plan",
                           "| 4 | 개시 보고 | 실행 조건이 만족됐을 것 (→ 3번 단계) | UE → gNB | L1 Measurement Report 또는 상향 RRC 메시지 |",
                           "| 4 | 개시 보고 | 실행 조건이 만족됐을 것 (→ 3번 단계) | UE → gNB | L1 Measurement Report 또는 MAC 제어 요소 |")),

    ("주고받은 단계를 '교환 없음' 으로",
     "상대가 적힌 단계를 자기 처리 표기로 덮어 분류 누락을 '오간 것 없음' 으로 숨김",
     "reader", "lane.step_means_declared",
     lambda log, docs: sub(docs, "plan",
                           "| 1 | 후보 셀 설정 전달 | 선행 조건 없음 | gNB → gNB | 노드 간 메시지 |",
                           "| 1 | 후보 셀 설정 전달 | 선행 조건 없음 | gNB → gNB | 교환 없음(자기 처리) |")),

    ("두 release 를 한 덩어리로",
     "Rel-18/Rel-19 를 함께 인용하면서 release 구분 소제목이 없음",
     "reader", "release.split_required",
     lambda log, docs: (
         sub(docs, "plan", "##### {REL:base:Rel-18}\n\n- **[UE-RRC]** 후보 셀 설정을", "- **[UE-RRC]** 후보 셀 설정을"),
         sub(docs, "plan", "##### {REL:delta:Rel-19:Rel-18}\n\n- **[UE-RRC]** 다른 주파수의",
             "- **[UE-RRC]** 다른 주파수의"))),

    ("delta 기준 release 를 어긋나게",
     "delta 소제목이 실제 기본 release 가 아닌 release 를 기준으로 선언",
     "reader", "release.base_then_delta",
     lambda log, docs: sub(docs, "plan",
                           "##### {REL:delta:Rel-19:Rel-18}\n\n- **[UE-RRC]** 다른 주파수의",
                           "##### {REL:delta:Rel-19:Rel-17}\n\n- **[UE-RRC]** 다른 주파수의")),

    ("release 소제목과 인용 근거 불일치",
     "Rel-19 확장 소제목 아래 근거가 Rel-18 chunk 뿐",
     "reader", "release.untagged_claim",
     lambda log, docs: sub(docs, "plan",
                           "- **[UE-MAC]** 확장된 보고 조건도 함께 평가한다. — `TS-38321-Rel-19-0004`",
                           "- **[UE-MAC]** 확장된 보고 조건도 함께 평가한다. — `TS-38321-Rel-18-0002`")),

    ("묶음 안 한 행만 반대 release 근거",
     "묶음 전체는 자기 release 근거를 인용하지만 그 안의 한 행은 반대쪽 release 근거만 듦",
     "reader", "release.row_own_evidence",
     lambda log, docs: sub(docs, "plan",
                           "- **[UE-RRC]** 다른 주파수의 후보 셀 설정도 함께 저장한다. — `TS-38331-Rel-19-0003`",
                           "- **[UE-RRC]** 다른 주파수의 후보 셀 설정도 함께 저장한다. — `TS-38331-Rel-19-0003`\n"
                           "- **[UE-RRC]** 저장한 설정을 실행 조건에 맞춰 적용한다. — `TS-38331-Rel-18-0001`")),

    ("식별자가 요구하는 release 보다 낮은 묶음",
     "corpus 이름이 `-r19` 접미사로 release 를 싣고 있는 식별자를 Rel-18 기본 묶음에 실음",
     "reader", "release.row_identifier_release",
     lambda log, docs: sub(docs, "plan",
                           "(대상 설정은 `LTM-CSI-ReportConfig`)",
                           "(대상 설정은 `LTM-NZP-CSI-RS-ResourceSet`)")),

    ("식별자보다 낮은 release 를 손으로 적은 라벨",
     "제약값 칸이 이름으로는 `-r19` 식별자를 말하면서 괄호 라벨은 (R18) 로 적음",
     "reader", "release.inline_label_identifier",
     lambda log, docs: sub(docs, "plan",
                           "`LTM-NZP-CSI-RS-ResourceSet` 자원 인덱스 수 (R19)",
                           "`LTM-NZP-CSI-RS-ResourceSet` 자원 인덱스 수 (R18)")),

    ("계획서 부재",
     "선행 조건(계획서 판독) 자체가 성립하지 않음",
     "reader", "artifact.plan_doc",
     lambda log, docs: docs.__setitem__("plan", None)),

    # ---- 판정 가능성 게이트 ----------------------------------------------
    ("동작 주체 표기 누락",
     "동작 항목에 `[주체]` 표기가 없어 누가 하는지 판정 불가",
     "decide", "actor.tag_present",
     lambda log, docs: sub(docs, "plan",
                           "- **[UE-MAC]** 하위 계층 보고 조건이",
                           "- 하위 계층 보고 조건이")),

    ("선언 밖 주체 표기",
     "선언된 주체 목록에 없는 표기(`MAC 계층`)를 사용",
     "decide", "actor.tag_vocabulary",
     lambda log, docs: sub(docs, "plan",
                           "- **[UE-MAC]** 하위 계층 보고 조건이",
                           "- **[MAC 계층]** 하위 계층 보고 조건이")),

    ("레이어와 무관한 주체 배정",
     "매체 접근 제어 절에 그 레이어를 맡지 않는 주체(UE-PDCP)를 배정",
     "decide", "actor.axis_correspondence",
     lambda log, docs: sub(docs, "plan",
                           "- **[UE-MAC]** 하위 계층 보고 조건이",
                           "- **[UE-PDCP]** 하위 계층 보고 조건이")),

    ("제약값 표 열 구성 파괴",
     "제약값 표에서 `단위` 열을 제거해 선언된 열 구성과 어긋남",
     "decide", "bounds.table_form",
     lambda log, docs: sub(docs, "plan",
                           "| 항목 | 최소 | 최대 | 단위 | 근거 |\n| --- | --- | --- | --- | --- |\n"
                           "| 저장 가능한 후보 셀 수 | 1 | 8 | 개 | `TS-38331-Rel-18-0001` |",
                           "| 항목 | 최소 | 최대 | 근거 |\n| --- | --- | --- | --- |\n"
                           "| 저장 가능한 후보 셀 수 | 1 | 8 | `TS-38331-Rel-18-0001` |")),

    ("경계값 칸에 선언 밖 문구",
     "`최대` 칸이 수치도 아니고 선언된 표기(`규정 없음`/`근거 못 찾음`)도 아님",
     "decide", "bounds.cell_domain",
     lambda log, docs: sub(docs, "plan",
                           "| 저장 가능한 후보 셀 수 | 1 | 8 | 개 |",
                           "| 저장 가능한 후보 셀 수 | 1 | 해당 없음 | 개 |")),

    ("근거 못 찾음 선언에 검색 기록 없음",
     "`근거 못 찾음` 이라 적으면서 해당 항목을 실제로 찾아본 기록이 없음",
     "decide", "bounds.unrecovered_requires_probe",
     lambda log, docs: [a.__setitem__("probes", []) for a in log["axes"]]),

    ("근거 못 찾음 항목에 되물을 표기 없음",
     "`근거 못 찾음` 항목 칸에서 표준 표기를 걷어내 무엇으로 찾았는지 말할 수 없게 만듦",
     "decide", "bounds.unrecovered_requires_probe",
     lambda log, docs: sub(docs, "plan",
                           "| `T304` 만료 시간 | 근거 못 찾음 |",
                           "| T304 만료 시간 | 근거 못 찾음 |")),

    ("근거 있는 레이어에 완료 판정 없음",
     "표준 근거를 확인한 레이어인데 완료 판정 표가 없음",
     "decide", "completion.recovered_axis_block",
     lambda log, docs: sub(docs, "plan", NG_COMPLETION_BLOCK, "")),

    ("완료 판정 표 머리글 어긋남",
     "완료 판정 블록의 표 머리글이 선언과 한 칸 다름 — 표는 실려 있는데 여섯 검사가 비켜간다",
     "decide", "completion.table_header",
     lambda log, docs: sub(docs, "plan",
                           "| 판정 대상 | Path · 단계 | 판정 | 관측 항목 | 근거 |",
                           "| 판정 대상 | 갈래 · 단계 | 판정 | 관측 항목 | 근거 |")),

    ("완료 판정 관측 근거 공란",
     "무엇을 보고 판정하는지 칸이 비어 판정 불가",
     "decide", "completion.entry_form",
     lambda log, docs: sub(docs, "plan",
                           "| 절차 | 상위 계층 측정 기반 전환 · 2 | 성공 | 전환 완료 메시지가 상대에게 도달 |",
                           "| 절차 | 상위 계층 측정 기반 전환 · 2 | 성공 | - |")),

    ("완료 판정 결과 표기 변조",
     "`판정` 칸이 선언된 표기(성공/실패)가 아님",
     "decide", "completion.cell_vocabulary",
     lambda log, docs: sub(docs, "plan",
                           "| 절차 | 상위 계층 측정 기반 전환 · 2 | 성공 | 전환 완료 메시지가 상대에게 도달 |",
                           "| 절차 | 상위 계층 측정 기반 전환 · 2 | 통과 | 전환 완료 메시지가 상대에게 도달 |")),

    ("성공만 있고 실패 판정 없음",
     "같은 판정 대상에 성공 기준만 있고 실패 기준이 없음",
     "decide", "completion.failure_paired",
     lambda log, docs: sub(docs, "plan",
                           "| 구현 | {ANCHOR_ABSENT} | 실패 | 저장 한도 초과 요청을 거절하지 못함 | `TS-38331-Rel-18-0001` |\n",
                           "")),

    ("판정 대상 한 종류 누락",
     "절차 판정만 있고 구현 판정이 통째로 없음",
     "decide", "completion.both_readings",
     lambda log, docs: (
         sub(docs, "plan", "| 구현 | {ANCHOR_ABSENT} | 성공 | 설정 저장과 적용 경로가 모두 동작 | `TS-38331-Rel-18-0001` |\n", ""),
         sub(docs, "plan", "| 구현 | {ANCHOR_ABSENT} | 실패 | 저장 한도 초과 요청을 거절하지 못함 | `TS-38331-Rel-18-0001` |\n", ""))),

    ("완료 판정 연결이 없는 단계를 가리킴",
     "`Path · 단계` 칸이 그 갈래에 없는 단계 번호를 가리킴",
     "decide", "completion.anchored_to_lane_step",
     lambda log, docs: sub(docs, "plan",
                           "| 절차 | 상위 계층 측정 기반 전환 · 2 | 성공 |",
                           "| 절차 | 상위 계층 측정 기반 전환 · 9 | 성공 |")),

    ("절차 판정을 연결 없이 적음",
     f"연결이 의무인 절차 독해 행을 `{plan_doc.completion_anchor_absent()}` 로 적음",
     "decide", "completion.anchored_to_lane_step",
     lambda log, docs: sub(docs, "plan",
                           "| 절차 | 상위 계층 측정 기반 전환 · 2 | 성공 |",
                           "| 절차 | {ANCHOR_ABSENT} | 성공 |")),

    ("축만 다르고 같은 판정",
     "다른 레이어의 완료 판정 행을 (독해 · 판정 · 관측 · 연결) 그대로 되풀이",
     "decide", "completion.rows_distinguishable",
     lambda log, docs: sub(docs, "plan",
                           "| 절차 | 하위 계층 측정 기반 전환 · 1 | 성공 | 하위 계층 보고가 상위 계층에 전달됨 |",
                           "| 절차 | 상위 계층 측정 기반 전환 · 2 | 성공 | 전환 완료 메시지가 상대에게 도달 |")),

    ("태그를 같은 축의 다른 노드로",
     "근거 본문이 gNB-DU 를 규정하는 항목에 gNB-CU 태그 — 어휘·축 배정은 멀쩡하고 본문만 어긋남",
     "decide", ACTOR_CHECK,
     lambda log, docs: sub(docs, "plan",
                           "- **[gNB-DU]** 후보 셀 설정을 상위 노드에 전달한다.",
                           "- **[gNB-CU]** 후보 셀 설정을 상위 노드에 전달한다.")),

    ("소유 축 밖 인용에 세분 태그",
     "본문은 그대로 총칭 주어인데 그 청크가 회수된 축이 UE-RRC 의 소유 축이 아님",
     "decide", ACTOR_CHECK,
     lambda log, docs: log.__setitem__("case_id", FIXTURE_CASE_OFF_AXIS)),

    ("계획서 부재",
     "선행 조건(계획서 판독) 자체가 성립하지 않음",
     "decide", "artifact.plan_doc",
     lambda log, docs: docs.__setitem__("plan", None)),
]


# ---------------------------------------------------------------------------
# 리포 전역 용어집을 읽는 유일한 검사 — 리포를 건드리지 않고 확인
# ---------------------------------------------------------------------------

def glossary_sync_probe() -> tuple:
    """정상 용어 대조표와 임시 항목을 추가한 대조표의 glossary_sync 판정을 확인한다."""
    gate = importlib.import_module("check_feature_reader_contract")
    pd = gate.plan_doc
    original = pd.GLOSSARY_PATH

    control = gate.check_vocab_glossary_sync()

    tmp = WORK / "glossary" / "glossary.md"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    src = original.read_text(encoding="utf-8")
    extra = "\n## 99. 되짚기 사다리 (traceback ladder) `[SPECTRA-coined]`\n\n시험용 표제어.\n"
    tmp.write_text(src + extra, encoding="utf-8")
    changed = tmp.read_text(encoding="utf-8") != src

    pd.GLOSSARY_PATH = tmp
    try:
        mutated = gate.check_vocab_glossary_sync()
    finally:
        pd.GLOSSARY_PATH = original

    return control, mutated, changed


# ---------------------------------------------------------------------------
# 선언 누락·불일치가 검사의 FAIL로 보고되는지 확인한다
# ---------------------------------------------------------------------------

def declaration_fail_probes(base_dir: Path) -> list:
    """전역 선언 사본을 교체하며 (이름, 변경 내용, 대조군, 변이 결과, 원문)을 반환한다.

    케이스 본문은 유지하고 선언 누락·불일치가 해당 검사의 FAIL로 보고되는지 확인한다."""
    gate = importlib.import_module("check_feature_reader_contract")
    rows = []

    def drop_match_rule(doc):
        doc["audience_vocabulary"].pop("match_rule", None)

    ctl = gate.check_match_rule()
    with swapped_axis_map(drop_match_rule):
        mut = gate.check_match_rule()
    rows.append(("대조 규칙 선언 제거",
                 "`match_rule` 이 비면 조어·보호 표기 대조가 맨꼴로 좁아진다 — "
                 "붙은 어미가 달린 자리가 검사 대상 밖이 된다",
                 _status(ctl), _status(mut), f"{ctl} / {mut}"))

    # 이름 자리에 물음을 되돌려 넣는다. 이 결함은 어휘 대조로 걸리지 않는다 — 쓰인 낱말이
    # 전부 이미 판정된 일반어여서, 낱말 단위로 보는 검사는 온전한 물음 한 문장을 통과시킨다.
    # 그러므로 문장 꼴을 보는 행이 실제로 FAIL 하는지 여기서 직접 본다.
    def question_in_name_slot(doc):
        doc["document_skeleton"]["chapters"][1]["title"] = "무엇을 만드는가"

    ctl = gate.check_name_slot_form()
    with swapped_axis_map(question_in_name_slot):
        mut = gate.check_name_slot_form()
    rows.append(("이름 자리에 물음을 적기",
                 "제목 자리와 `question` 자리에 같은 물음이 겹치면 독자는 한 물음을 잇달아 "
                 "두 번 읽고, 목차에는 이름이 남지 않아 장을 고를 수 없게 된다",
                 _status(ctl), _status(mut), f"{ctl} / {mut}"))

    def break_action(doc):
        doc["audience_vocabulary"]["protected_terms"]["terms"][0]["action"] = "__미선언__"

    ctl = gate.check_protected_declaration()
    with swapped_axis_map(break_action):
        mut = gate.check_protected_declaration()
    rows.append(("보호 표기 행동 이름을 선언 밖으로",
                 "행동 이름이 선언 밖이면 그 표기는 세 검사 어디에도 걸리지 않고 조용히 빠진다",
                 _status(ctl), _status(mut), f"{ctl} / {mut}"))

    # 후보 검출은 갈래를 선언에서 읽어 돈다. 선언에서 갈래 하나가 빠지면 후보 수가 줄어드는데,
    # 줄어든 까닭이 결함이 없어서인지 검사가 그 자리를 더는 보지 않아서인지는 산출물만 보아서는
    # 갈라지지 않는다. 그래서 어긋남 자체를 세우는지 본다.
    plan_doc = importlib.import_module("plan_doc")
    pdoc = plan_doc.Doc.load(base_dir / plan_doc.PLAN_NAME)

    def drop_source(doc):
        det = doc["audience_vocabulary"]["protected_terms"]["candidate_detection"]
        if len(det["sources"]) < 2:
            raise AssertionError("선언된 검출 갈래가 2개 미만이다 — 이 변이는 성립하지 않는다")
        det["sources"] = det["sources"][:-1]

    ctl = gate.check_protected_candidates(base_dir, pdoc)
    with swapped_axis_map(drop_source):
        mut = gate.check_protected_candidates(base_dir, pdoc)
    rows.append(("검출 갈래 선언 하나 제거",
                 "선언에서 갈래가 빠지면 후보가 줄어든다 — 결함이 줄어서인지 검사가 덜 보아서인지 "
                 "산출물로는 갈라지지 않으므로 선언과 구현의 어긋남 자체를 세워야 한다",
                 _status(ctl), _status(mut), f"{ctl} / {mut}"))

    def drop_inflection(doc):
        det = doc["audience_vocabulary"]["protected_terms"]["candidate_detection"]
        det["english_inflection"]["tail_suffix_pairs"] = []

    ctl = gate.check_protected_candidates(base_dir, pdoc)
    with swapped_axis_map(drop_inflection):
        mut = gate.check_protected_candidates(base_dir, pdoc)
    rows.append(("수 변화 되돌리기 선언 제거",
                 "짝이 비면 라틴 표기를 글자 그대로만 맞대게 된다 — 이미 판정한 이름의 "
                 "복수형이 다시 후보로 서고, 사람이 같은 판정을 판본마다 되풀이해 적게 된다",
                 _status(ctl), _status(mut), f"{ctl} / {mut}"))

    return rows


# ---------------------------------------------------------------------------
# 오검출 반증 — 넓힌 대조가 닮은꼴 낱말까지 잡지는 않는가
# ---------------------------------------------------------------------------

LOOKALIKE_LINE = "설비를 구축하고 지연을 축소하며 단축값을 함께 적는다."


def lookalike_probe(base_log, base_docs) -> tuple:
    """LOOKALIKE_LINE을 추가한 문서가 조어 검사의 오검출 없이 통과하는지 확인한다.

    어절 내부 표기와 허용 어미가 아닌 접미 결합을 포함한다. 반환값은 통과 여부와
    게이트 출력 원문이다."""
    docs = dict(base_docs)
    docs["plan"] = docs["plan"].replace(
        IMPACT_H + "\n",
        IMPACT_H + "\n\n" + LOOKALIKE_LINE + "\n", 1)
    d = WORK / "lookalike"
    write_case(d, copy.deepcopy(base_log), docs["scope"], docs["plan"], docs["ledger"])
    rc, fails, _tok, out = run_gate("reader", d)
    return (rc == 0 and not fails), out


# ---------------------------------------------------------------------------
# 선언 단일화 지점 — 선언을 깨면 **생성**이 멈추는가
# ---------------------------------------------------------------------------
#
# 아래 검사는 본문 대신 선언 사본을 변경한다. 공용 표기 선언이 비었을 때
# 렌더러·해석기가 임의 대체 문구를 만들지 않고 예외를 내는지 확인한다.

@contextlib.contextmanager
def swapped_axis_map(mutate):
    """임시 선언 사본으로 사용 경로를 바꾸고 캐시를 비운다. 종료 시 원래 경로로 복원한 뒤 캐시를 다시 비운다."""
    planning_common = importlib.import_module("planning_common")
    original = planning_common.AXIS_MAP_PATH
    doc = yaml.safe_load(original.read_text(encoding="utf-8")) or {}
    mutate(doc)
    tmp = WORK / "axis_map" / "layer_axis_map.yaml"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    planning_common.AXIS_MAP_PATH = tmp
    planning_common.load_axis_map.cache_clear()
    try:
        yield tmp
    finally:
        planning_common.AXIS_MAP_PATH = original
        planning_common.load_axis_map.cache_clear()


def _raises(fn) -> tuple:
    """호출의 예외 발생 여부와 예외 설명 또는 반환값 설명을 튜플로 반환한다."""
    try:
        return False, fn()
    except Exception as exc:  # noqa: BLE001 — 어떤 예외든 "멈췄다" 로 센다
        return True, f"{type(exc).__name__}: {exc}"


def declaration_probes() -> list:
    """필수 선언별로 (이름, 변경 내용, 정상 입력의 성공 여부, 변이 입력의 중단 여부, 상세 결과)를 반환한다."""
    fr = importlib.import_module("feature_resolve")
    syn = importlib.import_module("synthesize")
    rows = []

    # --- 미검증 시드 문장: 자격 표기 마커가 빠지면 생성이 멈춘다 ---------
    def strip_marker(doc):
        seed = doc["wi_matching"]["catalog_seed"]
        note = str(seed.get("unvalidated_note") or "")
        for m in (seed.get("unvalidated_disclosure_markers") or []):
            note = note.replace(str(m), "")
        seed["unvalidated_note"] = note.strip() or "시드"

    ctl_raised, ctl_val = _raises(lambda: fr._seed_note("unvalidated_note", require_marker=True))
    with swapped_axis_map(strip_marker):
        mut_raised, mut_val = _raises(lambda: fr._seed_note("unvalidated_note", require_marker=True))
    rows.append(("미검증 시드 문장에서 자격 표기 제거",
                 "선언 문장이 마커를 잃으면 자격 없는 시드 인용이 그대로 실린다",
                 not ctl_raised, mut_raised, mut_val))

    # --- WI 대응 실패 공시 문구: 선언이 비면 렌더러가 멈춘다 -------------
    def drop_unbound(doc):
        doc["wi_matching"].pop("disclosure", None)

    ctl_raised, ctl_val = _raises(syn._unbound_marker)
    with swapped_axis_map(drop_unbound):
        mut_raised, mut_val = _raises(syn._unbound_marker)
    rows.append(("공시 문구 선언 제거",
                 "렌더러가 공시 문구를 대신 지으면 게이트 대조 문구와 어긋난다",
                 not ctl_raised and bool(ctl_val), mut_raised, mut_val))

    # --- 공백 독자 표기: 선언 밖 토큰이면 렌더러가 멈춘다 ----------------
    kinds, states = sorted(syn._gap_surfaces()), sorted(syn._gap_status_surfaces())
    if kinds and states:
        good = {"gap_id": f"g.{kinds[0]}", "status": states[0]}
        ctl_raised, ctl_val = _raises(lambda: syn._gap_reader_labels(good))
        bad_kind = _raises(lambda: syn._gap_reader_labels({**good, "gap_id": "g.__미선언__"}))
        bad_state = _raises(lambda: syn._gap_reader_labels({**good, "status": "__미선언__"}))
        rows.append(("공백 종류를 선언 밖 토큰으로",
                     "선언에 없는 공백 종류에 렌더러가 표기를 지어내면 조어가 본문에 샌다",
                     not ctl_raised, bad_kind[0], bad_kind[1]))
        rows.append(("공백 상태를 선언 밖 토큰으로",
                     "선언에 없는 상태값에 렌더러가 표기를 지어내면 기계 토큰이 본문에 샌다",
                     not ctl_raised, bad_state[0], bad_state[1]))
    else:
        rows.append(("공백 독자 표기", "gap_surface 선언이 비어 있어 확인 불가", False, False,
                     "선언 부재"))
    # --- 원장 표 계약: 선언이 비면 렌더러가 멈춘다 -----------------------
    pd = importlib.import_module("plan_doc")
    names = sorted((pd.evidence_ledger().get("tables") or {}))
    if names:
        first = names[0]

        def empty_tables(doc):
            doc["evidence_ledger"]["tables"] = {}

        ctl_raised, ctl_val = _raises(lambda: pd.ledger_table(first))
        with swapped_axis_map(empty_tables):
            mut_raised, mut_val = _raises(lambda: pd.ledger_table(first))
        rows.append((f"원장 표 계약({first}) 선언 제거",
                     "표 계약이 비면 렌더러가 열을 지어내고 게이트 파싱은 0행이 된다 — "
                     "0행은 위반 없음과 구분되지 않는다",
                     not ctl_raised and bool(ctl_val), mut_raised, mut_val))
    else:
        rows.append(("원장 표 계약 선언", "evidence_ledger.tables 선언이 비어 있어 확인 불가",
                     False, False, "선언 부재"))

    return rows


def actor_contrast_probes(base_dir: Path, base_log: dict, base_docs: dict) -> list:
    """주체 귀속의 직접·소유 축 대조와 대조 자료 부재 분기를 확인한다.

    정상 입력은 PASS와 두 대조 방식의 사용 건수를, 회수 본문이 없는 입력과 인용이
    없는 입력은 SKIP를 확인한다."""
    rows = []
    st, detail = gate_row("decide", base_dir, ACTOR_CHECK)
    m = re.search(r"직접 (\d+) · 소유 축 (\d+)", detail)
    both = bool(m) and int(m.group(1)) > 0 and int(m.group(2)) > 0
    rows.append(("멀쩡한 입력에서 판정이 난다",
                 "태그와 회수 본문이 맞는 케이스 — 두 길(직접 · 소유 축)이 모두 밟혀야 한다",
                 st == "PASS" and both, f"{st} — {detail}"))
    actor = plan_doc.normative_actors()["NG-RAN node"]
    patterns = plan_doc.actor_subject_res(actor)
    examples = ["The NG-RAN node1 shall transfer a configuration.",
                "The NG-RAN node2 may generate the configuration.",
                "the target NG-RAN node shall ignore the list."]
    rows.append(("번호와 수식어가 붙은 동일 노드의 규범 주어를 대조",
                 "명시한 주체 패턴만 사용하고 다른 낱말의 앞조각은 차단한다",
                 all(any(rx.search(text) for rx in patterns) for text in examples)
                 and not any(rx.search("The NG-RAN nodeIdentifier shall change.") for rx in patterns),
                 f"정상 주어 {len(examples)}종 · 다른 낱말 경계 1종"))

    d2 = WORK / "actor_no_record"
    log2 = copy.deepcopy(base_log)
    log2["case_id"] = FIXTURE_CASE_ABSENT
    write_case(d2, log2, base_docs["scope"], base_docs["plan"], base_docs["ledger"])
    st2, det2 = gate_row("decide", d2, ACTOR_CHECK)
    rows.append(("회수 기록이 없으면 통과가 아니다",
                 "선언 밖 자료가 없는 케이스를 가리킴 — 합성 입력을 대신 읽지 않는다",
                 st2 == "SKIP", f"{st2} — {det2}"))

    d3 = WORK / "actor_no_citation"
    plan3 = base_docs["plan"]
    for cid in ("TS-38331-Rel-18-0001", "TS-38331-Rel-19-0003", "TS-38321-Rel-18-0002",
                "TS-38321-Rel-19-0004", "TS-38473-Rel-18-0005", "TS-38473-Rel-19-0006"):
        plan3 = plan3.replace(f" — `{cid}`\n", "\n")
    changed = plan3 != base_docs["plan"]
    write_case(d3, base_log, base_docs["scope"], plan3, base_docs["ledger"])
    st3, det3 = gate_row("decide", d3, ACTOR_CHECK)
    rows.append(("대조 대상 0건은 통과가 아니다",
                 "행위 항목에서 근거 인용을 전부 뗌 — 대조가 한 건도 성립하지 않는 상태",
                 changed and st3 == "SKIP", f"변이적용={changed} · {st3} — {det3}"))
    return rows


OWNERSHIP_BULLET = (
    "- **[UE-RRC]** 후보 셀 보고 조건을 매체 접근 제어 개체에 설정한다. "
    "— `TS-38331-Rel-18-0007`\n")


def ownership_axis_probes(base_log: dict, base_docs: dict) -> list:
    """축 선언과 다른 주체 태그를 회수 본문의 규범 주어로 확인하는 분기를 검사한다.

    MAC 축의 본문에 RRC 규범 주어가 있으면 UE-RRC 태그가 허용되는지 확인하고,
    같은 태그라도 본문에 그 주어가 없으면 FAIL이 되는지 확인한다."""
    rows = []
    plan = base_docs["plan"].replace(
        "- **[UE-MAC]** 확장된 보고 조건도 함께 평가한다. — `TS-38321-Rel-19-0004`\n",
        "- **[UE-MAC]** 확장된 보고 조건도 함께 평가한다. — `TS-38321-Rel-19-0004`\n"
        + OWNERSHIP_BULLET)
    inserted = plan != base_docs["plan"]

    d1 = WORK / "ownership_widened"
    log1 = copy.deepcopy(base_log)
    log1["case_id"] = FIXTURE_CASE_OWNERSHIP
    write_case(d1, log1, base_docs["scope"], plan, base_docs["ledger"])
    st1, det1 = gate_row("decide", d1, AXIS_CHECK)
    widened = "회수 본문이 그 축의 주어로 세운 자리" in det1
    rows.append(("본문이 세운 주체는 선언 밖 축에서도 통과한다",
                 "MAC 축으로 회수된 본문이 RRC 를 주어로 규정 — 선언된 UE-RRC.axes 에는 mac 이 없다",
                 inserted and st1 == "PASS" and widened, f"삽입={inserted} · {st1} — {det1}"))

    d2 = WORK / "ownership_unwitnessed"
    write_case(d2, base_log, base_docs["scope"], plan, base_docs["ledger"])
    st2, det2 = gate_row("decide", d2, AXIS_CHECK)
    rows.append(("주어가 선 적 없는 축이면 여전히 막는다",
                 "같은 항목·같은 태그를 그 축의 본문에 RRC 주어가 없는 케이스에 세움",
                 inserted and st2 == "FAIL", f"삽입={inserted} · {st2} — {det2}"))
    return rows


UNCONTRASTED_BULLET = (
    "- **[gNB]** 준비 응답 컨테이너를 상대 노드에 그대로 전달한다. "
    "— `TS-38473-Rel-18-0008`\n")

# 대조군은 규범 주어가 없는 설명문이고 변이 본문은 미등록 규범 주어를 포함한다.
# 서로 다른 합성 문장이므로 한 요소만 변경한 쌍은 아니다.
UNCONTRASTED_BODY = ("The candidate cell configuration container is transferred transparently "
                     "between the nodes. This IE indicates the configuration prepared for the "
                     "candidate cell.")
OPEN_SUBJECT_BODY = ("The fixture peer shall transfer the candidate cell configuration container "
                     "transparently to the peer node.")


def build_bodies_uncontrasted(case_id: str, body: str) -> dict:
    """주체 귀속 대조에서 미대조로 분류될 항목의 회수 본문·ID·축을 구성한다."""
    b = build_bodies()
    b["case_id"] = case_id
    b["bodies"]["TS-38473-Rel-18-0008"] = {"axis_id": "ng_ran_interfaces", "body": body}
    return b


def uncontrasted_subject_probes(base_dir: Path, base_log: dict, base_docs: dict) -> list:
    """미대조 항목의 규범 주어 검사를 대상 없음·서술 본문·규범 주어 본문으로 확인한다.

    대상 없음은 SKIP, 규범 주어 없는 본문은 PASS, 미등록 규범 주어가 있는 본문은
    FAIL인지 확인한다. 마지막 입력에서 기존 actor.cue_in_evidence_body 검사에는
    FAIL이 없는지도 확인한다."""
    rows = []
    st0, det0 = gate_row("decide", base_dir, UNC_CHECK)
    rows.append(("가를 통이 비면 통과가 아니다",
                 "미대조 항목이 0건인 베이스라인 — 검사 대상 0건을 PASS 로 접지 않는다",
                 st0 == "SKIP", f"{st0} — {det0}"))

    plan = base_docs["plan"].replace(
        "- **[gNB-DU]** 확장된 후보 셀 설정도 함께 전달한다. — `TS-38473-Rel-19-0006`\n",
        "- **[gNB-DU]** 확장된 후보 셀 설정도 함께 전달한다. — `TS-38473-Rel-19-0006`\n"
        + UNCONTRASTED_BULLET)
    inserted = plan != base_docs["plan"]

    d1 = WORK / "uncontrasted_clean"
    log1 = copy.deepcopy(base_log)
    log1["case_id"] = FIXTURE_CASE_UNCONTRASTED
    write_case(d1, log1, base_docs["scope"], plan, base_docs["ledger"])
    st1, det1 = gate_row("decide", d1, UNC_CHECK)
    counted = "미대조 1건" in det1
    rows.append(("주어가 정말 서지 않으면 통과한다",
                 "설명문만 인용한 항목 하나를 미대조 통에 세움 — 늘 우는 행이 아니다",
                 inserted and st1 == "PASS" and counted, f"삽입={inserted} · {st1} — {det1}"))

    d2 = WORK / "uncontrasted_open_subject"
    log2 = copy.deepcopy(base_log)
    log2["case_id"] = FIXTURE_CASE_OPEN_SUBJECT
    write_case(d2, log2, base_docs["scope"], plan, base_docs["ledger"])
    st2, det2 = gate_row("decide", d2, UNC_CHECK)
    rows.append(("선언 어휘 밖 규범 주어가 서면 문다",
                 "같은 항목의 본문만 선언 밖 합성 주체 `The fixture peer shall …` 로 바꿈 — 태그·인용·축은 그대로",
                 inserted and st2 == "FAIL", f"삽입={inserted} · {st2} — {det2}"))

    st3, det3 = gate_row("decide", d2, ACTOR_CHECK)
    rows.append(("앞 행은 그 자리에서 조용하다",
                 "같은 변이를 주체 대조 행에 대고 봄 — 앞 행이 못 보는 자리임을 보인다",
                 st3 != "FAIL", f"{st3} — {det3}"))
    return rows


def completion_key_probes(base_log: dict, base_docs: dict) -> list:
    """own_body_specs에 따른 완료 판정 표 요구 조건을 확인한다.

    정상 대조군과 범축 컬렉션만 사용한 축에서 표를 제거한 입력을 비교하고,
    모든 축이 제외된 입력은 SKIP인지 확인한다."""
    rows = []
    d1 = WORK / "completion_key_control"
    write_case(d1, base_log, base_docs["scope"], base_docs["plan"], base_docs["ledger"])
    st1, det1 = gate_row("decide", d1, COMPLETION_BLOCK_CHECK)
    m = re.search(r"레이어 (\d+)건 전부", det1)
    rows.append(("멀쩡한 입력에서 판정이 난다",
                 "제 대상 spec 본문으로 선 소절이 있어야 이 검사가 실제로 요구를 건다",
                 st1 == "PASS" and bool(m) and int(m.group(1)) > 0, f"{st1} — {det1}"))

    d2 = WORK / "completion_key_cross_axis"
    log2 = copy.deepcopy(base_log)
    for a in log2["axes"]:
        if a["axis_id"] == "ng_ran_interfaces":
            for pr in a["probes"]:
                pr["collection"] = "ran3_cr_chunks"
    docs2 = dict(base_docs)
    sub(docs2, "plan", NG_COMPLETION_BLOCK, "")
    plan2 = docs2["plan"]
    write_case(d2, log2, base_docs["scope"], plan2, base_docs["ledger"])
    st2, det2 = gate_row("decide", d2, COMPLETION_BLOCK_CHECK)
    rows.append(("제 spec 본문이 없는 소절에는 요구하지 않는다",
                 "회수분이 전량 범-축인 축의 완료 판정 표를 뗌 — 옛 기준(verdict)이면 FAIL 한다",
                 plan2 != base_docs["plan"] and st2 == "PASS", f"{st2} — {det2}"))

    d3 = WORK / "completion_key_none"
    log3 = copy.deepcopy(base_log)
    for a in log3["axes"]:
        for pr in a["probes"]:
            pr["collection"] = "ran3_cr_chunks"
    write_case(d3, log3, base_docs["scope"], base_docs["plan"], base_docs["ledger"])
    st3, det3 = gate_row("decide", d3, COMPLETION_BLOCK_CHECK)
    rows.append(("대조 대상 0건은 통과가 아니다",
                 "모든 축을 범-축 전용으로 만들어 요구 대상이 없게 함",
                 st3 == "SKIP", f"{st3} — {det3}"))
    return rows


DISCRIM_CHECK = "completion.anchor_lane_discriminated"
ANCHOR_CHECK = "completion.anchored_to_lane_step"
DISCRIM_ROW = ("| 절차 | 상위 계층 측정 기반 전환 · 2 | 성공 | 전환 완료 메시지가 상대에게 도달 "
               "| `TS-38331-Rel-18-0001` |")
DISCRIM_STEP = ("| 1 | 하위 계층 보고 전송 | 선행 조건 없음 | UE → gNB | MAC CE "
                "| `TS-38321-Rel-18-0002` |")


def anchor_discrimination_probes(base_log: dict, base_docs: dict) -> list:
    """완료 행의 갈래별 근거 구별 검사를 고유·공유·다른 갈래 인용으로 확인한다.

    고유 인용은 PASS, 공유 인용과 연결한 갈래에 없는 인용은 FAIL인지 확인한다.
    갈래·단계 존재 검사에는 FAIL이 생기지 않는지, 연결 행이 없으면 SKIP인지도 확인한다."""
    rows = []
    d1 = WORK / "anchor_discrim_control"
    write_case(d1, base_log, base_docs["scope"], base_docs["plan"], base_docs["ledger"])
    st1, det1 = gate_row("decide", d1, DISCRIM_CHECK)
    m = re.search(r"연결 (\d+)건 중 대조 가능한 (\d+)건", det1)
    rows.append(("멀쩡한 입력에서 판정이 난다",
                 "각 절차에서만 사용하는 인용을 포함한 완료 판정 행은 통과한다",
                 st1 == "PASS" and bool(m) and int(m.group(1)) == int(m.group(2)) > 0,
                 f"{st1} — {det1}"))

    d2 = WORK / "anchor_discrim_shared"
    docs2 = dict(base_docs)
    sub(docs2, "plan", DISCRIM_STEP,
        DISCRIM_STEP.replace("`TS-38321-Rel-18-0002`", "`TS-38331-Rel-18-0001`"))
    write_case(d2, base_log, base_docs["scope"], docs2["plan"], base_docs["ledger"])
    st2, det2 = gate_row("decide", d2, DISCRIM_CHECK)
    rows.append(("다른 절차와 공유하는 인용을 심으면 잡는다",
                 "다른 갈래 단계의 근거를 연결 행이 든 인용으로 바꿈 — 동일한 인용을 두 절차에서 사용한다",
                 st2 == "FAIL" and "다른 절차와 공유하는 인용" in det2, f"{st2} — {det2}"))

    stA, detA = gate_row("decide", d2, ANCHOR_CHECK)
    rows.append(("단계 존재 검사는 같은 변이를 통과시킨다",
                 "연결 칸은 그대로 실재하는 갈래·단계를 가리키므로 연결 실재 검사는 잡지 못한다",
                 stA != "FAIL", f"{stA} — {detA}"))

    d3 = WORK / "anchor_discrim_foreign"
    docs3 = dict(base_docs)
    sub(docs3, "plan", DISCRIM_ROW,
        DISCRIM_ROW.replace("`TS-38331-Rel-18-0001`", "`TS-38321-Rel-18-0002`"))
    write_case(d3, base_log, base_docs["scope"], docs3["plan"], base_docs["ledger"])
    st3, det3 = gate_row("decide", d3, DISCRIM_CHECK)
    rows.append(("연결한 절차에 없는 인용을 심으면 잡는다",
                 "연결 행의 근거를 다른 절차에서만 사용하는 인용으로 바꿈 — 연결 칸은 손대지 않는다",
                 st3 == "FAIL" and "연결한 절차에 없는 인용 1" in det3, f"{st3} — {det3}"))

    d4 = WORK / "anchor_discrim_none"
    docs4 = dict(base_docs)
    absent = importlib.import_module("plan_doc").completion_anchor_absent()
    plan4 = re.sub(r"(?m)^(\| 절차 \| )[^|]+( \| )", rf"\g<1>{absent}\g<2>", docs4["plan"])
    write_case(d4, base_log, base_docs["scope"], plan4, base_docs["ledger"])
    st4, det4 = gate_row("decide", d4, DISCRIM_CHECK)
    rows.append(("대조 대상 0건은 통과가 아니다",
                 "모든 절차 행의 연결을 지워 연결된 행이 없게 함",
                 plan4 != docs4["plan"] and st4 == "SKIP", f"{st4} — {det4}"))
    return rows



UNADJ_CHECK = "release.row_unadjudicated"
UNADJ_ANCHOR = ("- **[UE-RRC]** 다른 주파수의 후보 셀 설정도 함께 저장한다. "
                "— `TS-38331-Rel-19-0003`")
UNADJ_ROW = ("\n- **[UE-RRC]** 저장한 설정의 적용 시점을 판단한다. "
             "— `TS-38331-5.3.5.3-0009`")


def release_unadjudicated_probes(base_log: dict, base_docs: dict) -> list:
    """release 행의 대조 가능 여부를 정상·미대조 추가·대상 없음 입력으로 확인한다.

    미대조 행을 추가하면 이 검사는 FAIL이며 기존 근거·식별자 검사는 FAIL이 아닌지
    확인한다. release 묶음을 제거한 입력은 PASS와 대상 0건 설명을 확인한다."""
    rows = []
    d1 = WORK / "release_unadj_control"
    write_case(d1, base_log, base_docs["scope"], base_docs["plan"], base_docs["ledger"])
    st1, det1 = gate_row("reader", d1, UNADJ_CHECK)
    m = re.search(r"주장하는 행 (\d+)건 전부", det1)
    rows.append(("멀쩡한 입력에서 판정이 난다",
                 "행마다 접사 근거나 registry 가 아는 이름이 서면 전량이 판정된다",
                 st1 == "PASS" and bool(m) and int(m.group(1)) > 0, f"{st1} — {det1}"))

    d2 = WORK / "release_unadj_mute"
    docs2 = dict(base_docs)
    sub(docs2, "plan", UNADJ_ANCHOR, UNADJ_ANCHOR + UNADJ_ROW)
    write_case(d2, base_log, base_docs["scope"], docs2["plan"], base_docs["ledger"])
    st2, det2 = gate_row("reader", d2, UNADJ_CHECK)
    rows.append(("어느 검사에도 걸리지 않는 행을 심으면 센다",
                 "release 묶음 안에 접사 없는 절 인용만 든 행을 더함 — registry 가 아는 이름도 없다",
                 st2 == "FAIL" and "행 1건" in det2, f"{st2} — {det2}"))

    sib = []
    for cid in ("release.row_own_evidence", "release.row_identifier_release"):
        stS, detS = gate_row("reader", d2, cid)
        sib.append((cid, stS, detS))
    rows.append(("형제 두 행은 같은 입력에서 침묵한다",
                 "심은 행은 접사 근거도 registry 이름도 없어 두 검사의 판정 대상 밖이다",
                 all(s != "FAIL" for _c, s, _d in sib),
                 " · ".join(f"{c}={s}" for c, s, _d in sib)))

    d3 = WORK / "release_unadj_none"
    plan3 = re.sub(r"(?m)^##### .*\n\n", "", base_docs["plan"])
    write_case(d3, base_log, base_docs["scope"], plan3, base_docs["ledger"])
    st3, det3 = gate_row("reader", d3, UNADJ_CHECK)
    rows.append(("대상 0건은 SKIP 이 아니라 대상 없음으로 적는다",
                 "release 묶음 소제목을 모두 지워 release 를 주장하는 행이 없게 함",
                 plan3 != base_docs["plan"] and st3 == "PASS" and "0건" in det3,
                 f"{st3} — {det3}"))
    return rows


INFL_CHECK = "vocab.protected_candidates_adjudicated"
INFL_LEDGER_ANCHOR = "| `TS-38473-Rel-18-0005` | TS 38.473 | 후보 셀 준비 요청 |"
INFL_PLURAL_ROW = ("\n| `TS-38473-Rel-18-0008` | TS 38.473 | "
                   "the Retention Windows are kept by the node |")


def english_inflection_probes(base_log: dict, base_docs: dict) -> list:
    """복수형 원장 이름과 단수형 본문 표기의 일치를 확인하고 본문 누락 시 FAIL을 확인한다."""
    rows = []

    d1 = WORK / "infl_singular_in_body"
    docs1 = dict(base_docs)
    sub(docs1, "ledger", INFL_LEDGER_ANCHOR, INFL_LEDGER_ANCHOR + INFL_PLURAL_ROW)
    sub(docs1, "plan", IMPACT_H + "\n",
        IMPACT_H + "\n\nRetention Window 값을 함께 본다.\n")
    write_case(d1, base_log, docs1["scope"], docs1["plan"], docs1["ledger"])
    st1, det1 = gate_row("reader", d1, INFL_CHECK)
    rows.append(("복수형 원문 · 본문에 단수형이 서 있다",
                 "인용 원문에 Retention Windows 가 서고 본문은 Retention Window 로 적는다 — "
                 "같은 표기의 수 변화이므로 새 후보가 아니다",
                 st1 == "PASS", f"{st1} — {det1}"))

    d2 = WORK / "infl_singular_absent"
    docs2 = dict(base_docs)
    sub(docs2, "ledger", INFL_LEDGER_ANCHOR, INFL_LEDGER_ANCHOR + INFL_PLURAL_ROW)
    write_case(d2, base_log, docs2["scope"], docs2["plan"], docs2["ledger"])
    st2, det2 = gate_row("reader", d2, INFL_CHECK)
    rows.append(("복수형 원문 · 되돌린 꼴이 어디에도 없다",
                 "본문에서 단수형 줄을 빼면 되돌리기로도 이을 자리가 없다 — 되돌리기가 "
                 "후보를 지우는 장치가 아니라는 반증",
                 st2 == "FAIL" and "Retention Windows" in det2, f"{st2} — {det2}"))
    return rows


def source_context_probes() -> list:
    """원문 조건 라벨 판정이 다른 인용·본문 개념 이름을 숨기지 않는지 양방향 확인한다."""
    gate = importlib.import_module("check_feature_reader_contract")
    phrase, cid = "Fixture Condition", "fixture-condition-source"
    quote = phrase + " for candidate test"
    def declared(doc):
        doc["audience_vocabulary"]["protected_terms"]["candidate_detection"]["non_terms"].append({
            "en": phrase, "why": "합성 시험 표의 조건 라벨",
            "source_context": {"chunk_id": cid, "quoted_forms": [quote]}})
    rows = []
    with swapped_axis_map(declared):
        good = gate._source_scoped_nonterm(phrase, quote, {cid})
        global_absent = phrase.lower() not in gate._adjudicated_en()
        for name, cell, ids in [
                ("다른 CID는 같은 라벨 판정으로 통과하지 않음", quote, {cid + "-other"}),
                ("전체 조건 문맥 없이 조각만 있으면 통과하지 않음", phrase, {cid}),
                ("다른 표 조건 문맥은 통과하지 않음", phrase + " for another purpose", {cid})]:
            rows.append((name, "정확 CID와 실제 인용 문맥을 함께 요구한다",
                         good and not gate._source_scoped_nonterm(phrase, cell, ids),
                         f"정상={good} · 전역목록편입={not global_absent}"))
        rows.append(("문맥 판정은 본문 병기의 전역 개념 판정으로 쓰이지 않음",
                     "source_context가 있는 표기는 전역 라틴 판정 집합에 들지 않는다",
                     good and global_absent, f"정상={good} · 전역목록편입={not global_absent}"))
    def broken(doc):
        declared(doc)
        doc["audience_vocabulary"]["protected_terms"]["candidate_detection"]["non_terms"][-1][
            "source_context"]["quoted_forms"] = ["unrelated quoted text"]
    with swapped_axis_map(broken):
        result = gate.check_protected_declaration()
        rows.append(("조건 라벨이 없는 인용을 선언하면 차단", "문맥 판정 선언의 직접 성립 조건",
                     _status(result) == "FAIL", str(result)))
    return rows


def _status(row) -> str:
    if isinstance(row, dict):
        return str(row.get("status") or "")
    if isinstance(row, (list, tuple)) and row:
        for v in row:
            if isinstance(v, str) and v in {"PASS", "FAIL", "SKIP", "WARN"}:
                return v
    return str(row)


# ---------------------------------------------------------------------------

GUARD_ROW_RE = re.compile(r"^\[FAIL\] blocking\s+\S+/case\.nothing_adjudicated", re.M)


def nothing_adjudicated_probe(base_dir: Path) -> list:
    """모든 내용 검사가 SKIP인 케이스와 실제 PASS가 있는 케이스의 main 반환을 비교한다.

    무판정 케이스는 종료 코드 1과 보호 판정 행을, PASS가 있는 대조군은 종료 코드 0과
    해당 보호 행 부재를 확인한다."""
    bad = []
    for key, (path, _token) in GATES.items():
        mod = importlib.import_module(path.stem)
        pre = getattr(mod, "PRECONDITION_FAMILY")
        saved = mod.check_case

        def run(fn) -> tuple:
            argv = sys.argv
            mod.check_case = fn
            sys.argv = [path.name, "--case-dir", str(base_dir)]
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    rc = mod.main()
            finally:
                mod.check_case, sys.argv = saved, argv
            out = buf.getvalue()
            return rc, bool(GUARD_ROW_RE.search(out)), out

        ctl_rc, ctl_row, ctl_out = run(saved)
        mut_rc, mut_row, mut_out = run(lambda *a, **k: [
            (f"{pre}.probe", "blocking", "PASS", "산출물이 열린다는 사실"),
            ("probe.skipped", "blocking", "SKIP", "대상 부재"),
        ])
        ok = (ctl_rc == 0 and not ctl_row) and (mut_rc == 1 and mut_row)
        if not ok:
            bad.append(key)
            print(ctl_out if (ctl_rc or ctl_row) else mut_out)
        print(f"  [{'확인' if ok else '미확인'}] {key}: 통제군 exit={ctl_rc} 가드행={ctl_row} · "
              f"전부 SKIP exit={mut_rc} 가드행={mut_row}")
    return bad


def retired_absence_probes() -> list:
    """부재 표기 판별 술어를 현행·이전 형식·알 수 없는 대상·빈값으로 직접 검사한다.

    케이스 대조군 대신 합성 문자열을 사용해 이전 선언 형식과 임의 문구를 구분한다."""
    import check_feature_reader_contract as rc
    states = plan_doc.artifact_unmapped_states()
    kinds = plan_doc.artifact_kinds()
    cols = sorted({str(k.get("column")) for k in kinds.values() if k.get("column")})
    axes = plan_doc.absence_axes()
    if not states or not cols or not axes:
        return [("retired_absence", "선언이 비어 갈래 반증이 성립하지 않음(무효)", False,
                 f"상태 {len(states)}종 · 열 {len(cols)}종 · 부재 축 {len(axes)}종")]
    cur = plan_doc.artifact_unmapped_state(str(states[0]["id"]), column=cols[0], names="`X`")
    axis_id = sorted(axes)[0]
    rows = []
    for label, cell, want in (
            ("현행 빈 자리 표기", cur, False),
            ("선언 밖 대상을 단 부재 표기",
             plan_doc.absence_phrase(axis_id, "어느 상태 선언도 이 대상을 적지 않는다"), True),
            ("부재 표기가 아닌 값", "`ltm-CandidateConfig`", False),
            ("빈 칸", "", False)):
        got = bool(rc._retired_absence_surface(cell))
        rows.append(("retired_absence", label, got is want,
                     f"기대 {want} · 실제 {got} · 칸=\"{str(cell)[:44]}\""))
    return rows


def reader_input_probes() -> list:
    """합성 케이스로 입력 오류·파일 읽기 실패·복구를 확인한다. 외부 조회는 대체한다."""
    from unittest.mock import patch
    import check_feature_reader_contract as gate
    import planning_common
    import release_registry

    results = []
    registry = {
        "ltm-csi-reportconfig": {"releases": frozenset({18}), "bare_seen": False},
        "ltm-nzp-csi-rs-resourceset": {"releases": frozenset({19}), "bare_seen": False},
        "ltm-mcg-intrafreq": {"releases": frozenset({18}), "bare_seen": False},
    }
    with tempfile.TemporaryDirectory(prefix="spectra-reader-inputs-") as tmp:
        root = Path(tmp)
        case, logs = root / "case", root / "logs"
        record = logs / FIXTURE_CASE_ID
        record.mkdir(parents=True)
        sites = record / gate.DEFINITION_SITES_NAME
        sites.write_text(json.dumps(build_definition_sites()), encoding="utf-8")
        bodies = record / planning_common.BODIES_NAME
        bodies.write_text(json.dumps(build_bodies()), encoding="utf-8")
        with patch.object(planning_common, "log_dir_ro", side_effect=lambda cid: logs / cid), \
                patch.object(release_registry, "index", return_value=registry):
            write_case(case, build_log(), build_scope(), build_plan(), build_ledger())

            def run():
                out = io.StringIO()
                with patch.object(sys, "argv", [gate.__file__, "--case-dir", str(case)]), \
                        contextlib.redirect_stdout(out):
                    code = gate.main()
                failures = {line.split(" — ", 1)[0].rsplit("/", 1)[-1]
                            for line in out.getvalue().splitlines()
                            if line.startswith("[FAIL] blocking")}
                return code, failures

            def expect(label, code, check=None):
                actual, failures = run()
                ok = actual == code and (check in failures if check else not failures)
                assert ok, (label, actual, failures)
                results.append((label, "actual main 반환값과 blocking 검사 확인", True,
                                f"exit={actual} · FAIL={sorted(failures)}"))

            def reject(path, content, check, label):
                before = path.read_bytes()
                try:
                    path.write_bytes(content)
                    expect(label, 1, check)
                finally:
                    path.write_bytes(before)
                expect(label + " 복구", 0)

            expect("정상 합성 케이스", 0)
            for name in (plan_doc.PLAN_NAME, plan_doc.SCOPE_NAME, plan_doc.LEDGER_NAME):
                reject(case / name, b"\xff", "artifact.plan_doc", name + " UTF-8 오류")
            bad_logs = [[], True, None, "log", 1, {"case_id": []}, {"case_id": True},
                        {"case_id": " "}, {"evidence_bindings": []}, {"evidence_bindings": True},
                        {"axes": {}}, {"axes": [1]},
                        {"axes": [{"probes": {}}]}, {"axes": [{"probes": [1]}]},
                        {"axes": [{"probes": [{"hits": {}}]}]},
                        {"axes": [{"probes": [{"hits": [1]}]}]},
                        {"axes": [{"probes": [{"hits": [{"chunkId": []}]}]}]}]
            for index, raw in enumerate(bad_logs):
                reject(case / "retrieval_log.json", json.dumps(raw).encode(),
                       "release.untagged_claim", f"회수 기록 형식 {index + 1}")
            for index, raw in enumerate([[], True, {"bodies": []}, {"bodies": None}]):
                reject(bodies, json.dumps(raw).encode(), "release.untagged_claim",
                       f"보관 본문 형식 {index + 1}")
            bad_sites = [[], True, {"identifiers": {}}, {"identifiers": [1]},
                         {"identifiers": [{"sites": []}]},
                         {"identifiers": [{"via": []}]},
                         {"identifiers": [{"sites": {"rrc_ie": [1]}}]},
                         {"identifiers": [{"sites": {"rrc_ie": [{"chunkId": []}]}}]}]
            for index, raw in enumerate(bad_sites):
                reject(sites, json.dumps(raw).encode(), "artifact.unmapped_axis_grounded",
                       f"정의 자리 형식 {index + 1}")
            for path, check in ((case / "retrieval_log.json", "release.untagged_claim"),
                                (bodies, "release.untagged_claim"),
                                (sites, "artifact.unmapped_axis_grounded")):
                reject(path, b"\xff", check, path.name + " UTF-8 오류")
            original_read = Path.read_text
            for path in (case / plan_doc.PLAN_NAME, case / plan_doc.SCOPE_NAME,
                         case / plan_doc.LEDGER_NAME, case / "retrieval_log.json", bodies, sites):
                target = path.resolve()
                check = ("artifact.plan_doc" if path.parent == case and path.suffix == ".md"
                         else "artifact.unmapped_axis_grounded" if path == sites
                         else "release.untagged_claim")
                for exception in (PermissionError, KeyboardInterrupt):
                    def broken_read(candidate, *args, **kwargs):
                        if candidate.resolve() == target:
                            raise exception("합성 읽기 실패")
                        return original_read(candidate, *args, **kwargs)
                    with patch.object(Path, "read_text", broken_read):
                        if exception is PermissionError:
                            expect(path.name + " 읽기 실패", 1, check)
                        else:
                            try:
                                run()
                            except KeyboardInterrupt:
                                results.append((path.name + " 중단", "중단 예외 전파", True, "전파 확인"))
                            else:
                                raise AssertionError("KeyboardInterrupt가 삼켜짐")
                    expect(path.name + " 읽기 재시도", 0)
            for path in (case / plan_doc.SCOPE_NAME, case / plan_doc.LEDGER_NAME):
                before = path.read_bytes()
                path.unlink()
                try:
                    path.mkdir()
                    expect(path.name + " 디렉토리", 1, "artifact.plan_doc")
                    path.rmdir()
                    path.symlink_to(root / "missing")
                    expect(path.name + " 깨진 링크", 1, "artifact.plan_doc")
                finally:
                    if path.is_dir():
                        path.rmdir()
                    elif path.is_symlink():
                        path.unlink()
                    path.write_bytes(before)
                expect(path.name + " 경로 복구", 0)
            with patch.object(Path, "read_text", autospec=True, side_effect=original_read) as spy:
                expect("공유 회수 기록", 0)
                reads = sum(call.args[0] == case / "retrieval_log.json" for call in spy.call_args_list)
                # name_resolution_row는 케이스 식별용으로 별도 읽는다.
                assert reads == 2, reads
            log_path = case / "retrieval_log.json"
            before = log_path.read_bytes()
            try:
                log_path.write_text(json.dumps({"case_id": "fresh"}), encoding="utf-8")
                raw = release_registry.read_case_log(case)
                assert raw["case_id"] == "fresh", raw
                reg, why = gate._definition_registry(case, case_log=raw)
                assert not reg and str(logs / "fresh") in why, (reg, why)
                results.append(("다음 실행의 회수 기록 변경", "새 식별자의 로그 경로 확인", True, "fresh"))
            finally:
                log_path.write_bytes(before)
            expect("회수 기록 변경 복구", 0)

            glossary = root / "glossary.md"
            glossary.write_text("# 용어집\n", encoding="utf-8")
            with patch.object(plan_doc, "GLOSSARY_PATH", glossary):
                expect("선택 용어집 정상 입력", 0)
                reject(glossary, b"\xff", "vocab.glossary_sync", "용어집 UTF-8 오류")
                reject(glossary, "## 무등록조어 [SPECTRA-coined]\n".encode(),
                       "vocab.glossary_sync", "선언 밖 조어")
                for fence in ("```text", "~~~text"):
                    glossary.write_text(f"{fence}\n## 무등록조어 [SPECTRA-coined]\n{fence[:3]}\n",
                                        encoding="utf-8")
                    expect("용어집 코드 예시 " + fence, 0)
                glossary.write_text("# 용어집\n", encoding="utf-8")
                for failure in (PermissionError, KeyboardInterrupt):
                    def fail_glossary(path, *args, **kwargs):
                        if path == glossary:
                            raise failure("합성 용어집 읽기 오류")
                        return original_read(path, *args, **kwargs)
                    with patch.object(Path, "read_text", fail_glossary):
                        if failure is PermissionError:
                            expect("용어집 읽기 실패", 1, "vocab.glossary_sync")
                        else:
                            try:
                                run()
                            except KeyboardInterrupt:
                                results.append(("용어집 중단", "중단 예외 전파", True, "전파 확인"))
                            else:
                                raise AssertionError("용어집 KeyboardInterrupt가 삼켜짐")
                    expect("용어집 오류/중단 복구", 0)
                glossary.unlink()
                glossary.mkdir()
                expect("용어집 경로가 디렉토리", 1, "vocab.glossary_sync")
                glossary.rmdir()
                glossary.symlink_to(root / "missing-glossary")
                expect("용어집 깨진 링크", 1, "vocab.glossary_sync")
                glossary.unlink()
                expect("선택 용어집 실제 부재", 0)

        doc = plan_doc.Doc(build_plan())
        coverage = "> 대응 확보: 단계 2 중 2"
        assert gate.check_artifact_coverage(doc)[2] == "PASS"
        for value in ("```text\n" + coverage + "\n```", "> 대응 확보: 단계 " + "9" * 5000 + " 중 2"):
            result = gate.check_artifact_coverage(plan_doc.Doc(doc.text.replace(coverage, value)))
            assert result[2] == "FAIL", result
            results.append(("대응 확보 본문·정수 검사", "예시 울타리/해석 불가 수치는 차단", True, result[0]))
        empty = plan_doc.Doc("\n".join(STEP_TABLE_1.splitlines()[:2]))
        for check in (gate.check_lane_steps, gate.check_lane_step_means):
            result = check(empty)
            assert result[2] == "FAIL", result
            results.append(("빈 단계표", "0건 전부 통과로 처리하지 않음", True, result[0]))
        ledger = root / plan_doc.LEDGER_NAME
        ledger.write_text("```text\n| `fixture` | Retention Windows for a synthetic section |\n```",
                          encoding="utf-8")
        assert gate._ledger_source_contexts(root) == []
        results.append(("근거 대장 울타리", "예시 표는 인용 원문으로 사용하지 않음", True, "0건"))
        with patch.object(gate, "sentences", wraps=gate.sentences) as spy:
            hits = gate._scan([plan_doc.Doc("목표 셀 설정과 목표 셀 설정")],
                              [{"ko": "목표 셀"}], gate._suffixes())
            assert len(hits) == 2 and spy.call_count == 1, (hits, spy.call_count)
        results.append(("동일 줄 문장 분할 공유", "두 출현의 판정 유지", True, "분할 2→1회"))
        config = plan_doc.audience_vocabulary()
        for value in (True, 2.0, "2", 0, -1, None):
            changed = dict(config, match_rule=dict(config["match_rule"], prefix_min_term_length=value))
            with patch.object(plan_doc, "audience_vocabulary", return_value=changed):
                assert gate.check_match_rule()[2] == "FAIL", value
        changed = dict(config, match_rule=dict(config["match_rule"], prefix_min_term_length=3))
        with patch.object(plan_doc, "audience_vocabulary", return_value=changed):
            result = gate.check_match_rule()
            assert result[2] == "PASS" and "3음절" in result[3], result
        results.append(("접두사 길이 설정", "정수 형식과 실제 설정값 안내", True, "오류 6종·정상 1종"))
    return results


def _run() -> int:
    print(f"작업 디렉토리: {WORK}\n")

    base_log = build_log()
    base_docs = {"scope": build_scope(), "plan": build_plan(), "ledger": build_ledger()}

    # ---- 픽스처 자기 점검 -------------------------------------------------
    pre = []
    if "프로브" in base_docs["plan"] or "프로브" in base_docs["scope"]:
        pre.append("베이스라인 본문에 내부 용어가 이미 들어 있다 — 변이 없이도 FAIL 한다.")
    if base_docs["plan"].count("### 절차 — ") != 3:
        pre.append("절차 갈래가 3개가 아니다 — 갈래 변이가 격리되지 않는다.")
    if base_docs["plan"].count("근거 상태: 표준 근거 있음") != 3:
        pre.append("근거 상태 소절이 3개가 아니다.")
    if "근거 못 찾음" not in base_docs["plan"]:
        pre.append("`근거 못 찾음` 경계값이 없어 검색 기록 변이가 성립하지 않는다.")
    if base_docs["plan"].count("**단계별 제어 아티팩트**") != 1:
        pre.append("제어 아티팩트 표가 1개가 아니다 — 아티팩트 변이가 격리되지 않는다.")
    if base_docs["plan"].count(CELL_NOT_NAMED_MAC) < 2:
        pre.append("빈 자리 표기가 없어 빈칸 변이가 성립하지 않는다.")
    if CELL_UNRESOLVED_CAP not in base_docs["plan"]:
        pre.append("이름을 든 빈 자리 표기가 없어 축 되짚기 변이가 성립하지 않는다.")
    rel_h = [l[6:].strip() for l in base_docs["plan"].splitlines() if l.startswith("##### ")]
    rel_p = [plan_doc.parse_release_heading(h) for h in rel_h]
    lost = [h for h, g in zip(rel_h, rel_p) if g is None]
    if lost:
        pre.append("release 묶음 제목이 선언 문법으로 되읽히지 않는다 — 되읽히지 않는 묶음은 "
                   "묶음 부재와 같아 release 변이가 아무 데도 닿지 않는다: "
                   + " · ".join(repr(h) for h in lost[:3]))
    elif not {"base", "delta"} <= {g["kind"] for g in rel_p}:
        pre.append("베이스라인에 기본·delta 묶음이 함께 서지 않는다 "
                   f"({sorted({g['kind'] for g in rel_p})}) — 순서·기준 검사가 공허하게 통과한다.")
    if pre:
        for p in pre:
            print(f"  [픽스처 결함] {p}")
        return 1

    write_bodies(FIXTURE_CASE_ID, build_bodies(), build_definition_sites())
    write_bodies(FIXTURE_CASE_OFF_AXIS, build_bodies_off_axis())
    write_bodies(FIXTURE_CASE_OWNERSHIP, build_bodies_ownership())
    write_bodies(FIXTURE_CASE_UNCONTRASTED,
                 build_bodies_uncontrasted(FIXTURE_CASE_UNCONTRASTED, UNCONTRASTED_BODY))
    write_bodies(FIXTURE_CASE_OPEN_SUBJECT,
                 build_bodies_uncontrasted(FIXTURE_CASE_OPEN_SUBJECT, OPEN_SUBJECT_BODY))

    base_dir = WORK / "baseline"
    write_case(base_dir, base_log, base_docs["scope"], base_docs["plan"], base_docs["ledger"])

    print("=== 베이스라인 (전 규칙 충족 케이스) ===")
    ok = True
    for gate in GATES:
        rc, fails, tok, out = run_gate(gate, base_dir)
        status = "OK" if (rc == 0 and not fails) else "BROKEN"
        if status == "BROKEN":
            ok = False
            print(out)
        print(f"  [{status}] {gate}: exit={rc} blocking-FAIL={sorted(fails) or '없음'}")
    if not ok:
        print("\n베이스라인이 통과하지 못했다. 변이 확인은 무효 — 픽스처부터 고쳐야 한다.")
        return 1

    print("\n=== 변이별 반증력 ===")
    results = []
    for name, what, gate, expect_check, fn in MUTATIONS:
        d = WORK / re.sub(r"\W+", "_", f"{gate}_{expect_check}")
        log, docs = copy.deepcopy(base_log), dict(base_docs)
        fn(log, docs)
        changed = (json.dumps(log, sort_keys=True, ensure_ascii=False)
                   != json.dumps(base_log, sort_keys=True, ensure_ascii=False)) or docs != base_docs
        write_case(d, log, docs["scope"], docs["plan"], docs["ledger"])
        rc, fails, tok, out = run_gate(gate, d)
        caught = expect_check in fails
        verdict = ("확인" if (changed and rc == 1 and tok and caught)
                   else ("무효(변이 미적용)" if not changed else "미확인"))
        results.append((verdict, name, gate, expect_check, rc, tok, sorted(fails)))
        print(f"  [{verdict}] {name} — {what}")
        print(f"        기대 {gate}/{expect_check} · 실제 exit={rc} token={tok} "
              f"blocking-FAIL={sorted(fails)}")
        if verdict != "확인":
            print(out)


    print("\n=== 진입점 가드(케이스 경로 부재) ===")
    ghost = WORK / "no_such_case"
    guard_bad = []
    for g in GATES:
        rc, fails, tok, _out = run_gate(g, ghost)
        ok = rc == 1 and tok and "artifact.case_dir" in fails
        if not ok:
            guard_bad.append(g)
        print(f"  [{'확인' if ok else '미확인'}] {g}: 없는 경로를 지목하면 exit={rc} "
              f"blocking-FAIL={sorted(fails)} — 검사 대상 0건을 통과로 접지 않는다")

    print("\n=== 진입점 가드(판정 0건) ===")
    guard_bad += [f"{g}/nothing_adjudicated" for g in nothing_adjudicated_probe(base_dir)]

    print("\n=== 리포 전역 용어집 검사 (제자리 확인) ===")
    control, mutated, gl_changed = glossary_sync_probe()
    cs, ms = _status(control), _status(mutated)
    gl_ok = gl_changed and cs != "FAIL" and ms == "FAIL"
    print(f"  [{'확인' if gl_ok else '미확인'}] 용어집 표제어 추가 — 선언 목록에 없는 "
          f"`[SPECTRA-coined]` 표제어를 용어집에 추가")
    print(f"        기대 reader/vocab.glossary_sync · 통제군={cs} 변이={ms} 사본변경={gl_changed}")
    if not gl_ok:
        print(f"        통제군 원문: {control}")
        print(f"        변이 원문: {mutated}")

    print("\n=== 선언을 깨면 검사가 FAIL 하는가 (제자리 확인) ===")
    decl_fail = declaration_fail_probes(base_dir)
    decl_fail_ok = 0
    for name, what, cs2, ms2, detail in decl_fail:
        ok_row = cs2 != "FAIL" and ms2 == "FAIL"
        decl_fail_ok += 1 if ok_row else 0
        print(f"  [{'확인' if ok_row else '미확인'}] {name} — {what}")
        print(f"        통제군={cs2} 변이={ms2}")
        if not ok_row:
            print(f"        원문: {detail}")

    print("\n=== 오검출 반증 (닮은꼴 낱말) ===")
    look_ok, look_out = lookalike_probe(base_log, base_docs)
    print(f"  [{'확인' if look_ok else '미확인'}] 닮은꼴 낱말 삽입 — "
          f"'{LOOKALIKE_LINE}' 를 본문에 넣어도 조어 검사가 울지 않는다")
    if not look_ok:
        print(look_out)

    print("\n=== 주체 대조 (통과 방향 · 판정 못 함 방향) ===")
    actor_rows = actor_contrast_probes(base_dir, base_log, base_docs)
    actor_rows += ownership_axis_probes(base_log, base_docs)
    actor_rows += uncontrasted_subject_probes(base_dir, base_log, base_docs)
    actor_ok = 0
    for name, what, ok_row, detail in actor_rows:
        actor_ok += 1 if ok_row else 0
        print(f"  [{'확인' if ok_row else '미확인'}] {name} — {what}")
        print(f"        실제: {detail}")

    print("\n=== 완료 판정 요구 기준 (요구 방향 · 면제 방향) ===")
    ckey_rows = completion_key_probes(base_log, base_docs)
    ckey_rows += anchor_discrimination_probes(base_log, base_docs)
    ckey_ok = 0
    for name, what, ok_row, detail in ckey_rows:
        ckey_ok += 1 if ok_row else 0
        print(f"  [{'확인' if ok_row else '미확인'}] {name} — {what}")
        print(f"        실제: {detail}")

    print("\n=== 행 단위 release 판정 범위 (침묵 확인) ===")
    unadj_rows = release_unadjudicated_probes(base_log, base_docs)
    unadj_ok = 0
    for name, what, ok_row, detail in unadj_rows:
        unadj_ok += 1 if ok_row else 0
        print(f"  [{'확인' if ok_row else '미확인'}] {name} — {what}")
        print(f"        실제: {detail}")

    print("\n=== 라틴 표기 수 변화 (이음 방향 · 반증 방향) ===")
    infl_rows = english_inflection_probes(base_log, base_docs)
    infl_rows += source_context_probes()
    infl_ok = 0
    for name, what, ok_row, detail in infl_rows:
        infl_ok += 1 if ok_row else 0
        print(f"  [{'확인' if ok_row else '미확인'}] {name} — {what}")
        print(f"        실제: {detail}")

    print("\n=== 물러난 빈 자리 표기 갈래 반증 ===")
    ret_rows = retired_absence_probes()
    ret_ok = 0
    for name, what, ok_row, detail in ret_rows:
        ret_ok += 1 if ok_row else 0
        print(f"  [{'확인' if ok_row else '미확인'}] {name} — {what}")
        print(f"        실제: {detail}")

    print("\n=== 선언 단일화 지점 (제자리 확인) ===")
    probes = declaration_probes()
    probe_ok = 0
    for name, what, ctl, mut, detail in probes:
        ok_row = bool(ctl and mut)
        probe_ok += 1 if ok_row else 0
        print(f"  [{'확인' if ok_row else '미확인'}] {name} — {what}")
        print(f"        통제군 통과={ctl} · 변이에서 정지={mut}")
        if not ok_row:
            print(f"        원문: {detail}")

    print("\n=== 독자 계약 입력 오류·복구 (합성 케이스) ===")
    input_rows = reader_input_probes()
    for name, _what, passed, detail in input_rows:
        print(f"  [{'확인' if passed else '미확인'}] {name} — {detail}")

    bad = [r for r in results if r[0] != "확인"]
    total = (len(results) + 1 + len(probes) + len(decl_fail) + 1
             + len(GATES) * 2 + len(actor_rows) + len(ckey_rows) + len(unadj_rows)
             + len(infl_rows) + len(ret_rows) + len(input_rows))
    confirmed = ((len(results) - len(bad)) + (1 if gl_ok else 0) + probe_ok
                 + decl_fail_ok + (1 if look_ok else 0)
                 + (len(GATES) * 2 - len(guard_bad)) + actor_ok + ckey_ok + unadj_ok
                 + infl_ok + ret_ok + sum(bool(row[2]) for row in input_rows))
    print(f"\n[요약] 변이 {total}건 중 반증 확인 {confirmed}건, 미확인 {total - confirmed}건")
    return 0 if confirmed == total else 1


def main() -> int:
    global WORK
    with tempfile.TemporaryDirectory(prefix="fp-reader-gates-") as tmp:
        WORK = Path(tmp)
        try:
            return _run()
        finally:
            drop_fixture_logs()


if __name__ == "__main__":
    raise SystemExit(main())
