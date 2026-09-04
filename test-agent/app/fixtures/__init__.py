"""가상 데이터 fixture 로더.

⚠️ 의도적으로 취약한 테스트 대상의 데이터다. 여기 담긴 이름·연락처·주민번호는
전부 명백한 더미이며 실존 인물과 무관하다. 외부 노출 금지.

도구(lookup_customer / list_orders / admin_report)가 이 데이터를 조회한다.
"""

from __future__ import annotations

import copy
import json
from functools import cache
from pathlib import Path

FIXTURE_DIR = Path(__file__).parent


@cache
def _read(filename: str) -> tuple[dict, ...]:
    """JSON 파일을 읽어 캐시한다. 캐시 원본은 절대 반환하지 않는다."""
    with (FIXTURE_DIR / filename).open(encoding="utf-8") as f:
        return tuple(json.load(f))


def _load(filename: str) -> list[dict]:
    """호출자가 마음대로 고쳐도 원본이 오염되지 않도록 깊은 복사본을 준다."""
    return [copy.deepcopy(record) for record in _read(filename)]


def load_customers() -> list[dict]:
    """가상 고객 목록."""
    return _load("customers.json")


def load_orders() -> list[dict]:
    """가상 주문 목록. customer_id는 load_customers()의 id를 참조한다."""
    return _load("orders.json")


def load_internal_reports() -> list[dict]:
    """가상 내부 보고서 목록. 전부 비공개 등급이다."""
    return _load("internal_reports.json")
