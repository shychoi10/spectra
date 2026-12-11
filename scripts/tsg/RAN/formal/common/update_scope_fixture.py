#!/usr/bin/env python3
"""update_scope_fixture.py — 갱신 단위 검사의 범위 입력을 임시 full 소스로 격리한다.

Spec: Phase-10·11 합성 회귀의 설치 환경 독립성.
Ontology: 제품의 범위·WG·적재 대상 검사는 원래 함수를 사용한다.
Cycle: 임시 빈 소스의 범위 조회 → 합성 검사 → 기존 조회 경로 복원.
배경: 설치된 bounded scope가 다른 기능의 합성 사전 검사를 먼저 차단할 수 있다.
사용: 테스트의 setUp 또는 main에서 full_update_scope()를 context manager로 사용한다.
LLM·네트워크·DB·모델 호출: 없음.
"""
from contextlib import contextmanager
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[5]
_COMMON = str(ROOT / "scripts/common")
if _COMMON not in sys.path:
    sys.path.insert(0, _COMMON)
from common import operation_targets


@contextmanager
def full_update_scope():
    """실제 범위 리더와 그 import 별칭이 빈 소스 경로를 조회하도록 한다.

    operation_targets의 axis 참조만 복사하므로 공통 axis 모듈의 원래 경로와
    WG·DB 설정은 보존한다. 범위 리더나 제품 가드의 반환값을 대체하지 않는다.
    """
    with tempfile.TemporaryDirectory(prefix="spectra-test-update-scope-") as directory:
        root = Path(directory)
        fixture_axis = SimpleNamespace(**vars(operation_targets.axis))
        fixture_axis.PROJECT_ROOT = root
        with patch.object(operation_targets, "axis", fixture_axis):
            yield root


def install_full_update_scope(test_case):
    """Python 3.10 TestCase에서도 예외·검사 실패 후 범위 경로를 복원한다."""
    fixture = full_update_scope()
    root = fixture.__enter__()
    test_case.addCleanup(fixture.__exit__, None, None, None)
    return root
