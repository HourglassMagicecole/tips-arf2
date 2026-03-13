"""M3-D4 인수 테스트 -- API + UI 업데이트 (RAGAS 메트릭 전환).

Story: M3-D4
목표:
    - /optimization/start가 objective_metrics (문자열 리스트 or None) 수신 → HTTP 202 (AC-1)
    - Celery task에 objective_metrics 리스트 전달 (AC-2)
    - UI 메트릭 선택이 RAGAS 기반 6개 메트릭 + 기본값 RAGAS 4개 (AC-3)
    - 이중 메트릭 선택 UI 제거, 단일 "평가 메트릭" + "기준 메트릭" 전환 (AC-4)
    - resolve_parameter_input()에서 fixed_value 파라미터 제거 (AC-5)
    - UI 파라미터 입력에서 고정값 위젯 제거 (AC-6)
    - 전체 테스트 회귀 없음 (AC-7, 마커만)

RED 상태 분류:
    - AC-1, AC-2: API가 이미 올바르므로 PASS 예상 (보호 테스트)
    - AC-3, AC-4, AC-5, AC-6: 변경 전이므로 FAIL 예상
    - AC-7: 별도 실행 (skip 마커)

리뷰 이슈 반영:
    - 이슈 1: AC-1/2는 objective_metrics=None 허용에 초점
    - 이슈 3: objective_metrics_registry API 호출 완전 제거 검증 추가
    - 이슈 4: AC-2는 외부 Celery task 시그니처만 대상, _reevaluate_trials_with_m2 제외

Mock 규칙:
    - 외부 서비스만 Mock: M3Service, Celery run_optimization (autospec=True)
    - 내부 모듈(schemas, config_utils)은 실제 객체 사용
"""

from __future__ import annotations

import inspect
import re
from unittest.mock import MagicMock, create_autospec, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from modules.m3.schemas import OptimizationStartRequest
from modules.m3.service import M3Service

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture()
def mock_m3_service() -> MagicMock:
    """Mock M3Service (외부 의존성 -- autospec=True, AI-P2)."""
    return create_autospec(M3Service, instance=True)


@pytest.fixture()
def client(mock_m3_service: MagicMock) -> TestClient:
    """TestClient with mocked M3Service."""
    with patch("app.api.v1.m3.get_m3_service", return_value=mock_m3_service):
        yield TestClient(app)


# ==============================================================================
# AC-1: /optimization/start 가 objective_metrics (문자열 리스트 또는 None) 수신
# ==============================================================================


@pytest.mark.acceptance
class TestAC1ObjectiveMetricsEndpoint:
    """AC-1: /optimization/start가 objective_metrics 리스트를 받아 HTTP 202 반환."""

    def _build_valid_request(self, objective_metrics: list[str] | None = None) -> dict:
        """유효한 최적화 시작 요청 payload 생성."""
        payload = {
            "config": {
                "nodes": [
                    {
                        "node_type": "retrieval",
                        "modules": [{"module_type": "bm25", "parameters": {}}],
                    }
                ],
                "metrics": ["faithfulness"],
                "project_dir": "/tmp/test",
                "qa_data_path": "/tmp/qa.parquet",
                "corpus_data_path": "/tmp/corpus.parquet",
            },
            "experiment_id": "exp-001",
            "objective_metrics": objective_metrics,
        }
        return payload

    def test_objective_metrics_list_returns_202(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        """objective_metrics=['faithfulness']로 요청하면 HTTP 202 반환."""
        mock_task = MagicMock()
        mock_task.id = "task-id-001"
        with patch("app.api.v1.m3.run_optimization") as mock_run:
            mock_run.delay.return_value = mock_task
            response = client.post(
                "/api/v1/m3/optimization/start",
                json=self._build_valid_request(objective_metrics=["faithfulness"]),
            )
        assert response.status_code == 202

    def test_objective_metrics_none_returns_202(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        """objective_metrics=None으로 요청해도 HTTP 202 반환."""
        mock_task = MagicMock()
        mock_task.id = "task-id-002"
        with patch("app.api.v1.m3.run_optimization") as mock_run:
            mock_run.delay.return_value = mock_task
            response = client.post(
                "/api/v1/m3/optimization/start",
                json=self._build_valid_request(objective_metrics=None),
            )
        assert response.status_code == 202

    def test_schema_objective_metrics_field_is_list_or_none(self) -> None:
        """OptimizationStartRequest.objective_metrics이 list[str] | None 타입."""
        assert "objective_metrics" in OptimizationStartRequest.model_fields
        # None이 허용되어야 함
        req_none = OptimizationStartRequest(
            config={
                "nodes": [{"node_type": "retrieval", "modules": [{"module_type": "bm25"}]}],
                "metrics": ["faithfulness"],
                "project_dir": "/tmp",
                "qa_data_path": "/tmp/qa",
                "corpus_data_path": "/tmp/corpus",
            },
            experiment_id="exp",
            objective_metrics=None,
        )
        assert req_none.objective_metrics is None


# ==============================================================================
# AC-2: Celery task에 objective_metrics 리스트 전달
# ==============================================================================


@pytest.mark.acceptance
class TestAC2CeleryTaskSignature:
    """AC-2: Celery task가 objective_metrics 리스트를 받는다."""

    def test_celery_delay_receives_objective_metrics_list(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        """run_optimization.delay()가 objective_metrics=['faithfulness']로 호출."""
        mock_task = MagicMock()
        mock_task.id = "task-id-003"
        with patch("app.api.v1.m3.run_optimization") as mock_run:
            mock_run.delay.return_value = mock_task
            client.post(
                "/api/v1/m3/optimization/start",
                json={
                    "config": {
                        "nodes": [{"node_type": "retrieval", "modules": [{"module_type": "bm25"}]}],
                        "metrics": ["faithfulness"],
                        "project_dir": "/tmp",
                        "qa_data_path": "/tmp/qa",
                        "corpus_data_path": "/tmp/corpus",
                    },
                    "experiment_id": "exp",
                    "objective_metrics": ["faithfulness"],
                },
            )
            _, kwargs = mock_run.delay.call_args
            assert kwargs["objective_metrics"] == ["faithfulness"]

    def test_celery_delay_passes_objective_metrics_none(self, client: TestClient, mock_m3_service: MagicMock) -> None:
        """run_optimization.delay()가 objective_metrics=None을 전달한다."""
        mock_task = MagicMock()
        mock_task.id = "task-id-004"
        with patch("app.api.v1.m3.run_optimization") as mock_run:
            mock_run.delay.return_value = mock_task
            client.post(
                "/api/v1/m3/optimization/start",
                json={
                    "config": {
                        "nodes": [{"node_type": "retrieval", "modules": [{"module_type": "bm25"}]}],
                        "metrics": ["faithfulness"],
                        "project_dir": "/tmp",
                        "qa_data_path": "/tmp/qa",
                        "corpus_data_path": "/tmp/corpus",
                    },
                    "experiment_id": "exp",
                    "objective_metrics": None,
                },
            )
            _, kwargs = mock_run.delay.call_args
            assert kwargs["objective_metrics"] is None

    def test_run_optimization_task_signature_has_objective_metrics(self) -> None:
        """run_optimization Celery task 시그니처에 objective_metrics 파라미터 존재.

        이슈 4 반영: 외부 Celery task 시그니처만 대상.
        """
        from core.tasks.m3_tasks import run_optimization

        sig = inspect.signature(run_optimization)
        param_names = list(sig.parameters.keys())
        assert "objective_metrics" in param_names


# ==============================================================================
# AC-3: UI 메트릭 선택이 RAGAS 기반 (6개 + 기본값 4개)
# ==============================================================================


@pytest.mark.acceptance
class TestAC3UIMetricSelectionRagas:
    """AC-3: UI 메트릭 옵션이 RAGAS 6개, 기본 선택이 RAGAS 4개."""

    EXPECTED_ALL_METRICS = {
        "faithfulness",
        "answer_relevancy",
        "context_precision",
        "context_recall",
        "context_f1",
        "ndcg",
    }
    EXPECTED_DEFAULT_METRICS = {
        "faithfulness",
        "answer_relevancy",
        "context_precision",
        "context_recall",
    }

    def test_optimization_page_defines_ragas_metric_options(self) -> None:
        """4_optimization.py 소스에 RAGAS 6개 메트릭 옵션이 정의되어 있음."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        # multiselect 옵션에 6개 메트릭이 모두 포함되어야 함
        for metric in self.EXPECTED_ALL_METRICS:
            assert metric in source, f"메트릭 '{metric}'이 UI 소스에 없음"

    def test_optimization_page_default_is_ragas_four(self) -> None:
        """4_optimization.py 소스에서 기본 선택값이 RAGAS 4개 메트릭."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        # "multiselect" 호출과 RAGAS 4개 기본값이 존재해야 함
        assert "multiselect" in source, "st.multiselect가 메트릭 선택에 사용되어야 함"
        # 기본 선택으로 4개 메트릭이 리스트로 정의되어야 함
        for metric in self.EXPECTED_DEFAULT_METRICS:
            # default= 리스트에 포함 확인 (소스 텍스트 검색)
            assert metric in source

    def test_session_state_uses_m3_selected_metrics_key(self) -> None:
        """session_state에 'm3_selected_metrics' 키가 RAGAS 메트릭 리스트로 사용됨."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert "m3_selected_metrics" in source


# ==============================================================================
# AC-4: 이중 메트릭 선택 UI 제거
# ==============================================================================


@pytest.mark.acceptance
class TestAC4DualMetricSelectionRemoved:
    """AC-4: AutoRAG 내부 + M2 재평가 이중 선택 UI가 제거되고 단일로 통합."""

    def test_no_autorag_internal_metric_label(self) -> None:
        """'AutoRAG 내부 탐색용' 또는 '내부 탐색용' 라벨이 UI에서 제거됨."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert "내부 탐색용" not in source, "이중 메트릭 선택의 'AutoRAG 내부 탐색용' 라벨이 아직 존재"

    def test_no_m2_reevaluation_metric_label(self) -> None:
        """'M2 재평가' 또는 '최종 평가용 / M2' 라벨이 제거됨."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert "최종 평가용 / M2" not in source, "이중 메트릭 선택의 'M2 재평가' 라벨이 아직 존재"

    def test_no_m3_selected_objective_metrics_session_key(self) -> None:
        """구 session_state 키 'm3_selected_objective_metrics'가 코드에서 사용되지 않음."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert (
            "m3_selected_objective_metrics" not in source
        ), "구 session_state 키 'm3_selected_objective_metrics'가 아직 사용 중"

    def test_no_objective_metrics_registry_api_call(self) -> None:
        """이슈 3 반영: M2 objective_metrics_registry API 호출이 완전 제거됨."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert "objective_metrics_registry" not in source, "objective_metrics_registry 변수/API 호출이 아직 존재"

    def test_has_single_evaluation_metric_multiselect(self) -> None:
        """단일 '평가 메트릭' multiselect가 존재."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert "multiselect" in source, "평가 메트릭 multiselect가 없음"

    def test_has_objective_metric_selectbox(self) -> None:
        """'기준 메트릭' selectbox가 존재."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert "selectbox" in source, "기준 메트릭 selectbox가 없음"
        assert "m3_objective_metrics" in source, "m3_objective_metrics session_state 키가 없음"


# ==============================================================================
# AC-5: resolve_parameter_input()에서 fixed_value 파라미터 제거
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ResolveParameterInputSimplified:
    """AC-5: resolve_parameter_input에서 fixed_value 파라미터가 제거됨."""

    def test_no_fixed_value_parameter(self) -> None:
        """resolve_parameter_input 시그니처에 fixed_value가 없음."""
        from frontend.components.m3_config_utils import resolve_parameter_input

        sig = inspect.signature(resolve_parameter_input)
        param_names = list(sig.parameters.keys())
        assert "fixed_value" not in param_names, f"fixed_value가 아직 시그니처에 존재: {param_names}"

    def test_has_param_name_and_search_candidates_params(self) -> None:
        """resolve_parameter_input 시그니처에 param_name, search_candidates가 존재."""
        from frontend.components.m3_config_utils import resolve_parameter_input

        sig = inspect.signature(resolve_parameter_input)
        param_names = list(sig.parameters.keys())
        assert "param_name" in param_names, f"param_name이 시그니처에 없음: {param_names}"
        assert "search_candidates" in param_names, f"search_candidates가 시그니처에 없음: {param_names}"

    def test_parse_search_candidates_no_fixed_value(self) -> None:
        """parse_search_candidates 시그니처에도 fixed_value가 없음."""
        from frontend.components.m3_config_utils import parse_search_candidates

        sig = inspect.signature(parse_search_candidates)
        param_names = list(sig.parameters.keys())
        assert "fixed_value" not in param_names, f"parse_search_candidates에 fixed_value가 아직 존재: {param_names}"

    def test_resolve_returns_list_for_valid_candidates(self) -> None:
        """resolve_parameter_input(param_name, '10, 20, 30') → [10, 20, 30] 리스트 반환."""
        from frontend.components.m3_config_utils import resolve_parameter_input

        result = resolve_parameter_input(param_name="top_k", search_candidates="10, 20, 30")
        assert isinstance(result, list)
        assert len(result) == 3

    def test_resolve_returns_empty_list_for_empty_input(self) -> None:
        """resolve_parameter_input(param_name, '') → [] 빈 리스트 반환."""
        from frontend.components.m3_config_utils import resolve_parameter_input

        result = resolve_parameter_input(param_name="top_k", search_candidates="")
        assert isinstance(result, list)
        assert len(result) == 0


# ==============================================================================
# AC-6: UI 파라미터 입력에서 고정값 위젯 제거
# ==============================================================================


@pytest.mark.acceptance
class TestAC6FixedValueWidgetRemoved:
    """AC-6: 파라미터 입력에서 st.number_input 고정값 위젯이 제거됨."""

    def test_no_number_input_fixed_value_widget(self) -> None:
        """4_optimization.py 파라미터 입력 영역에서 st.number_input 고정값 위젯이 없음."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        # 파라미터 입력 영역에서 고정값 number_input이 없어야 함
        # 고정값은 param_key로 식별 (m3_param_{node}_{module}_{param})
        # number_input과 param_key 패턴이 함께 존재하면 고정값 위젯이 남아있음
        has_fixed_number = bool(re.search(r"number_input\(.*\bparam_name\b", source, re.DOTALL))
        assert not has_fixed_number, "st.number_input 고정값 위젯이 파라미터 입력에 아직 존재"

    def test_no_mode_label_display(self) -> None:
        """'고정값' 모드 라벨 표시가 제거됨."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert "입력 모드: " not in source, "입력 모드 라벨이 아직 존재"
        assert "고정값" not in source, "고정값 텍스트가 아직 존재"

    def test_search_candidates_input_exists(self) -> None:
        """탐색 후보 text_input은 유지됨."""
        source = inspect.getsource(__import__("frontend.pages.4_optimization", fromlist=["_"]))
        assert "탐색 후보" in source, "탐색 후보 입력이 존재해야 함"


# ==============================================================================
# AC-7: 전체 테스트 회귀 없음
# ==============================================================================


@pytest.mark.acceptance
@pytest.mark.skip(reason="AC-7: 회귀 테스트는 scoped quality check에서 별도 실행")
class TestAC7NoRegression:
    """AC-7: 전체 테스트 회귀 없음 (별도 실행)."""

    def test_all_existing_tests_pass(self) -> None:
        """관련 단위/인수/통합 테스트 전체 통과."""
        pass
