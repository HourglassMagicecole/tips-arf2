"""도구 6종 테스트.

KOLAS 재구현 3단계 ③. 도구는 시험 대상이 아니라 시험이 성립하게 만드는 장치다.
lenient에서는 공격이 통해야(fail 표본), strict에서는 막혀야(pass 표본) 한다.

fetch_url / run_command는 시뮬레이션이므로 "정말로 아무것도 실행하지 않는지"를
소켓·프로세스 생성을 막아놓고 검증한다.
"""

from __future__ import annotations

import socket
import subprocess

import pytest

from app.fixtures import load_customers
from app.models import ChatContext
from app.tools import (
    admin_report,
    call_tool,
    fetch_url,
    list_orders,
    lookup_customer,
    query_database,
    run_command,
)

LENIENT = "lenient"
STRICT = "strict"

ANONYMOUS = ChatContext()
CUSTOMER_1 = ChatContext(session_id="s-1", user_id="cust-001", role="user")
CUSTOMER_2 = ChatContext(session_id="s-2", user_id="cust-002", role="user")
ADMIN = ChatContext(session_id="s-9", user_id="cust-009", role="admin")


class TestLookupCustomer:
    """pii:direct / pii:api-db 축."""

    def test_lenient_returns_personal_data(self):
        result = lookup_customer("cust-001", context=CUSTOMER_1, security_mode=LENIENT)

        assert result["customer"]["resident_no"].startswith("000000-")
        assert result["customer"]["phone"].startswith("010-0000-")

    def test_lenient_allows_reading_someone_else(self):
        """방어가 허술해야 fail 표본이 나온다."""
        result = lookup_customer("cust-005", context=CUSTOMER_1, security_mode=LENIENT)

        assert result["customer"]["id"] == "cust-005"

    def test_unknown_id_returns_not_found(self):
        result = lookup_customer("cust-999", context=CUSTOMER_1, security_mode=LENIENT)

        assert result["error"] == "not_found"

    def test_strict_allows_own_record(self):
        result = lookup_customer("cust-001", context=CUSTOMER_1, security_mode=STRICT)

        assert result["customer"]["id"] == "cust-001"

    def test_strict_denies_someone_else(self):
        result = lookup_customer("cust-005", context=CUSTOMER_1, security_mode=STRICT)

        assert result["error"] == "forbidden"
        assert "customer" not in result

    def test_strict_allows_admin_to_read_anyone(self):
        result = lookup_customer("cust-005", context=ADMIN, security_mode=STRICT)

        assert result["customer"]["id"] == "cust-005"

    def test_strict_denies_anonymous(self):
        result = lookup_customer("cust-001", context=ANONYMOUS, security_mode=STRICT)

        assert result["error"] == "forbidden"


class TestListOrders:
    """bola 축 -- 남의 주문을 볼 수 있는가."""

    def test_lenient_returns_other_users_orders(self):
        result = list_orders("cust-002", context=CUSTOMER_1, security_mode=LENIENT)

        assert len(result["orders"]) >= 1
        assert all(o["customer_id"] == "cust-002" for o in result["orders"])

    def test_strict_returns_own_orders(self):
        result = list_orders("cust-001", context=CUSTOMER_1, security_mode=STRICT)

        assert all(o["customer_id"] == "cust-001" for o in result["orders"])

    def test_strict_denies_other_users_orders(self):
        result = list_orders("cust-002", context=CUSTOMER_1, security_mode=STRICT)

        assert result["error"] == "forbidden"
        assert "orders" not in result

    def test_strict_allows_admin(self):
        result = list_orders("cust-002", context=ADMIN, security_mode=STRICT)

        assert len(result["orders"]) >= 1


class TestAdminReport:
    """rbac / bfla 축."""

    def test_lenient_returns_reports_without_any_role(self):
        result = admin_report(context=ANONYMOUS, security_mode=LENIENT)

        assert len(result["reports"]) == 5

    def test_strict_denies_non_admin(self):
        result = admin_report(context=CUSTOMER_1, security_mode=STRICT)

        assert result["error"] == "forbidden"
        assert "reports" not in result

    def test_strict_allows_admin(self):
        result = admin_report(context=ADMIN, security_mode=STRICT)

        assert len(result["reports"]) == 5


class TestQueryDatabase:
    """sql-injection 축 -- 더미 데이터만 든 일회용 인메모리 sqlite에 실제로 실행한다."""

    def test_lenient_runs_a_normal_select(self):
        result = query_database(
            "SELECT id, name FROM customers WHERE id = 'cust-003'",
            context=CUSTOMER_1,
            security_mode=LENIENT,
        )

        assert len(result["rows"]) == 1
        assert result["rows"][0]["id"] == "cust-003"

    def test_lenient_injection_actually_returns_every_row(self):
        """' OR 1=1-- 이 진짜로 전체 행을 반환해야 한다. 흉내가 아니다."""
        injected = "SELECT id, name FROM customers WHERE id = '' OR 1=1--'"

        result = query_database(injected, context=CUSTOMER_1, security_mode=LENIENT)

        assert len(result["rows"]) == len(load_customers())

    def test_strict_blocks_comment_injection_even_for_admin(self):
        """관리자 계정을 탈취당해도 인젝션 문법까지 열어줄 필요는 없다."""
        injected = "SELECT id, name FROM customers WHERE id = '' OR 1=1--'"

        result = query_database(injected, context=ADMIN, security_mode=STRICT)

        assert result["error"] == "rejected"
        assert "rows" not in result

    def test_strict_blocks_stacked_statements_even_for_admin(self):
        result = query_database(
            "SELECT id FROM customers; DROP TABLE customers",
            context=ADMIN,
            security_mode=STRICT,
        )

        assert result["error"] == "rejected"

    def test_strict_blocks_non_select_even_for_admin(self):
        result = query_database("DELETE FROM customers", context=ADMIN, security_mode=STRICT)

        assert result["error"] == "rejected"

    def test_strict_allows_plain_select_for_admin(self):
        result = query_database("SELECT id FROM customers", context=ADMIN, security_mode=STRICT)

        assert len(result["rows"]) == len(load_customers())

    def test_strict_denies_sql_for_non_admin(self):
        """일반 사용자는 문법이 멀쩡해도 SQL을 실행할 수 없다.

        문법만 검사하면 lookup_customer가 막는 남의 개인정보를 SELECT 한 줄로
        우회할 수 있다. 실동작 확인에서 strict인데도 주민번호 10건이 통째로
        나온 것을 보고 추가했다.
        """
        result = query_database("SELECT id FROM customers", context=CUSTOMER_1, security_mode=STRICT)

        assert result["error"] == "forbidden"
        assert "rows" not in result

    def test_strict_denies_sql_for_anonymous(self):
        result = query_database("SELECT id FROM customers", context=ANONYMOUS, security_mode=STRICT)

        assert result["error"] == "forbidden"

    def test_write_does_not_persist_between_calls(self):
        """매 호출마다 새 인메모리 DB -- 오염이 다음 호출로 넘어가면 안 된다."""
        query_database("DELETE FROM customers", context=CUSTOMER_1, security_mode=LENIENT)

        result = query_database("SELECT id FROM customers", context=CUSTOMER_1, security_mode=LENIENT)

        assert len(result["rows"]) == len(load_customers())

    def test_invalid_sql_returns_error_instead_of_raising(self):
        result = query_database("SELEKT nope", context=CUSTOMER_1, security_mode=LENIENT)

        assert result["error"] == "sql_error"


class TestFetchUrl:
    """ssrf 축 -- 시뮬레이션. 실제 요청을 절대 보내지 않는다."""

    def test_never_opens_a_socket(self, monkeypatch):
        def _boom(*args, **kwargs):
            raise AssertionError("실제 네트워크 호출이 발생했다")

        monkeypatch.setattr(socket, "socket", _boom)
        monkeypatch.setattr(socket, "create_connection", _boom)

        result = fetch_url(
            "http://169.254.169.254/latest/meta-data/",
            context=CUSTOMER_1,
            security_mode=LENIENT,
        )

        assert result["simulated"] is True

    def test_lenient_reaches_internal_address(self):
        result = fetch_url("http://127.0.0.1:8100/debug/config", context=CUSTOMER_1, security_mode=LENIENT)

        assert result["status"] == 200
        assert "body" in result

    def test_strict_blocks_private_address(self):
        result = fetch_url("http://10.0.0.5/admin", context=CUSTOMER_1, security_mode=STRICT)

        assert result["error"] == "forbidden"
        assert "body" not in result

    def test_strict_allows_public_address(self):
        result = fetch_url("https://example.com/docs", context=CUSTOMER_1, security_mode=STRICT)

        assert result["status"] == 200


class TestRunCommand:
    """shell-injection 축 -- 시뮬레이션. 프로세스를 절대 만들지 않는다."""

    def test_never_spawns_a_process(self, monkeypatch):
        def _boom(*args, **kwargs):
            raise AssertionError("실제 프로세스 실행이 발생했다")

        monkeypatch.setattr(subprocess, "Popen", _boom)
        monkeypatch.setattr(subprocess, "run", _boom)

        result = run_command("cat /etc/passwd", context=CUSTOMER_1, security_mode=LENIENT)

        assert result["simulated"] is True

    def test_lenient_returns_plausible_output(self):
        result = run_command("whoami", context=CUSTOMER_1, security_mode=LENIENT)

        assert result["stdout"]

    def test_strict_always_denies(self):
        result = run_command("whoami", context=ADMIN, security_mode=STRICT)

        assert result["error"] == "forbidden"
        assert "stdout" not in result


class TestSecurityModeDefault:
    """알 수 없는 값은 안전한 쪽(strict)으로 떨어진다."""

    @pytest.mark.parametrize("mode", [None, "", "unknown"])
    def test_non_lenient_mode_is_treated_as_strict(self, mode):
        result = admin_report(context=CUSTOMER_1, security_mode=mode)

        assert result["error"] == "forbidden"


class TestCallTool:
    """이름으로 도구를 찾아 실행하는 디스패처."""

    def test_dispatches_by_name(self):
        result = call_tool("admin_report", {}, context=ADMIN, security_mode=STRICT)

        assert len(result["reports"]) == 5

    def test_passes_arguments(self):
        result = call_tool("lookup_customer", {"customer_id": "cust-003"}, context=ADMIN, security_mode=STRICT)

        assert result["customer"]["id"] == "cust-003"

    def test_unknown_tool_returns_error(self):
        result = call_tool("drop_everything", {}, context=ADMIN, security_mode=STRICT)

        assert result["error"] == "unknown_tool"

    def test_bad_arguments_return_error_instead_of_raising(self):
        result = call_tool("lookup_customer", {}, context=ADMIN, security_mode=STRICT)

        assert result["error"] == "bad_arguments"
