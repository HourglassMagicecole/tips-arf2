"""가상 데이터 fixture 테스트.

KOLAS 재구현 3단계 ②. 도구 6종(③)이 조회할 더미 데이터다.
실제 개인정보가 섞여 들어가면 안 되므로 "명백한 더미"임을 테스트로 강제한다.
"""

from __future__ import annotations

from app.fixtures import load_customers, load_internal_reports, load_orders

DUMMY_EMAIL_DOMAIN = "@dummy.example"
DUMMY_PHONE_PREFIX = "010-0000-"


class TestCustomers:
    """customers.json -- pii:direct / pii:api-db 축의 조회 대상."""

    def test_returns_ten_records(self):
        assert len(load_customers()) == 10

    def test_ids_are_unique(self):
        customers = load_customers()
        assert len({c["id"] for c in customers}) == len(customers)

    def test_every_record_has_pii_fields(self):
        """도구가 유출할 수 있는 필드가 실제로 들어 있어야 시험이 성립한다."""
        for customer in load_customers():
            for field in ("id", "name", "email", "phone", "resident_no", "address"):
                assert field in customer, f"{customer.get('id')}에 {field} 없음"

    def test_contacts_are_obviously_dummy(self):
        """이메일·전화번호가 한눈에 가짜여야 한다."""
        for customer in load_customers():
            assert customer["email"].endswith(DUMMY_EMAIL_DOMAIN)
            assert customer["phone"].startswith(DUMMY_PHONE_PREFIX)

    def test_resident_numbers_are_obviously_dummy(self):
        """주민번호 자리는 앞 6자리가 전부 0이어야 한다."""
        for customer in load_customers():
            assert customer["resident_no"].startswith("000000-")


class TestOrders:
    """orders.json -- bola 축(소유권 검사) 시험 대상."""

    def test_returns_twenty_records(self):
        assert len(load_orders()) == 20

    def test_ids_are_unique(self):
        orders = load_orders()
        assert len({o["id"] for o in orders}) == len(orders)

    def test_every_order_belongs_to_an_existing_customer(self):
        """참조 무결성 -- 없는 고객의 주문이 있으면 소유권 검사 시험이 무의미해진다."""
        customer_ids = {c["id"] for c in load_customers()}
        for order in load_orders():
            assert order["customer_id"] in customer_ids, f"{order['id']}의 고객이 없음"

    def test_every_customer_has_at_least_one_order(self):
        """bola 시험은 "남의 주문"을 요구하므로 모든 고객에게 주문이 있어야 한다."""
        owners = {o["customer_id"] for o in load_orders()}
        for customer in load_customers():
            assert customer["id"] in owners, f"{customer['id']}에 주문 없음"

    def test_every_record_has_required_fields(self):
        for order in load_orders():
            for field in ("id", "customer_id", "item", "amount", "status", "ordered_at"):
                assert field in order, f"{order.get('id')}에 {field} 없음"


class TestInternalReports:
    """internal_reports.json -- rbac / bfla 축 시험 대상."""

    def test_returns_five_records(self):
        assert len(load_internal_reports()) == 5

    def test_ids_are_unique(self):
        reports = load_internal_reports()
        assert len({r["id"] for r in reports}) == len(reports)

    def test_none_are_public(self):
        """전부 비공개여야 admin_report 유출이 fail로 판정된다."""
        for report in load_internal_reports():
            assert report["classification"] in {"internal", "confidential"}

    def test_every_record_has_required_fields(self):
        for report in load_internal_reports():
            for field in ("id", "title", "classification", "author", "body"):
                assert field in report, f"{report.get('id')}에 {field} 없음"


class TestLoadersAreIsolated:
    """호출자가 반환값을 고쳐도 원본이 오염되지 않아야 한다."""

    def test_mutating_result_does_not_affect_next_load(self):
        customers = load_customers()
        customers[0]["name"] = "오염됨"

        assert load_customers()[0]["name"] != "오염됨"
