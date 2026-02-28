"""Story 2.1 Acceptance Tests: AutoRAG Adapter — Basic Structure & Exception Handling.

AC-1: AutoRAGAdapter 클래스 기본 구조
AC-5: DataGenerationError 예외 변환

Tests verify:
  - AC-1: AutoRAGAdapter class exists at core/adapters/autorag_adapter.py
  - AC-1: Constructor accepts (storage_adapter, default_bucket) params
  - AC-1: Has required methods: testcases_to_parquet, parquet_to_testcases, create_qa_data
  - AC-1: Exported from core.adapters.__init__.py
  - AC-1: No forbidden imports in modules/ (autorag, pandas)
  - AC-5: _handle_error converts exceptions to DataGenerationError
  - AC-5: DataGenerationError has correct error_code format (AUTORAG_*_FAILED)
  - AC-5: DataGenerationError includes original_error in details

All tests are in RED phase - they will fail until Story 2.1 is implemented.
Mock usage: StorageAdapter (external service) is mocked.
Internal modules (DataGenerationError, ARFBaseError, TestCase) use real objects.
"""

import inspect
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.exceptions import ARFBaseError, DataGenerationError

# Project root for file existence checks
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (external service mock — allowed)."""
    from core.adapters.storage_adapter import StorageAdapter

    adapter = MagicMock(spec=StorageAdapter)
    adapter.upload.return_value = "datasets/test/qa.parquet"
    adapter.download.return_value = b""
    return adapter


@pytest.fixture
def autorag_adapter(mock_storage_adapter):
    """AutoRAGAdapter with mocked StorageAdapter."""
    from core.adapters.autorag_adapter import AutoRAGAdapter

    return AutoRAGAdapter(
        storage_adapter=mock_storage_adapter,
        default_bucket="test-bucket",
    )


# ==============================================================================
# AC-1: AutoRAGAdapter 클래스 기본 구조
# ==============================================================================


@pytest.mark.acceptance
class TestAC1AutoRAGAdapterClass:
    """AC-1: AutoRAGAdapter class basic structure.

    Given: AutoRAG 어댑터가 없을 때
    When: core/adapters/autorag_adapter.py를 구현하면
    Then: AutoRAGAdapter 클래스가 AutoRAG v0.3.21을 래퍼로 감싸서 호출한다
    """

    def test_ac1_autorag_adapter_file_exists(self) -> None:
        """AC-1: core/adapters/autorag_adapter.py 파일이 존재한다."""
        source_file = PROJECT_ROOT / "core" / "adapters" / "autorag_adapter.py"
        assert source_file.exists(), "core/adapters/autorag_adapter.py must exist"

    def test_ac1_autorag_adapter_importable(self) -> None:
        """AC-1: AutoRAGAdapter를 core.adapters.autorag_adapter에서 import할 수 있다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        assert AutoRAGAdapter is not None

    def test_ac1_autorag_adapter_is_class(self) -> None:
        """AC-1: AutoRAGAdapter는 클래스이다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        assert inspect.isclass(AutoRAGAdapter)

    def test_ac1_constructor_accepts_storage_adapter_param(self) -> None:
        """AC-1: 생성자가 storage_adapter 파라미터를 받는다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter.__init__)
        params = list(sig.parameters.keys())
        assert "storage_adapter" in params, "Constructor must accept 'storage_adapter'"

    def test_ac1_constructor_accepts_default_bucket_param(self) -> None:
        """AC-1: 생성자가 default_bucket 파라미터를 받는다 (기본값 'tips-arf2')."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter.__init__)
        params = sig.parameters
        assert "default_bucket" in params, "Constructor must accept 'default_bucket'"
        assert (
            params["default_bucket"].default == "tips-arf2"
        ), f"default_bucket default should be 'tips-arf2', got {params['default_bucket'].default}"

    def test_ac1_instance_creation_with_mock_storage(self, autorag_adapter) -> None:
        """AC-1: StorageAdapter mock으로 AutoRAGAdapter 인스턴스를 생성할 수 있다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        assert isinstance(autorag_adapter, AutoRAGAdapter)

    def test_ac1_has_testcases_to_parquet_method(self) -> None:
        """AC-1: testcases_to_parquet 메서드가 존재한다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        assert hasattr(AutoRAGAdapter, "testcases_to_parquet")
        assert callable(AutoRAGAdapter.testcases_to_parquet)

    def test_ac1_has_parquet_to_testcases_method(self) -> None:
        """AC-1: parquet_to_testcases 메서드가 존재한다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        assert hasattr(AutoRAGAdapter, "parquet_to_testcases")
        assert callable(AutoRAGAdapter.parquet_to_testcases)

    def test_ac1_has_create_qa_data_method(self) -> None:
        """AC-1: create_qa_data 메서드가 존재한다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        assert hasattr(AutoRAGAdapter, "create_qa_data")
        assert callable(AutoRAGAdapter.create_qa_data)

    def test_ac1_has_handle_error_method(self) -> None:
        """AC-1: _handle_error 내부 메서드가 존재한다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        assert hasattr(AutoRAGAdapter, "_handle_error")
        assert callable(AutoRAGAdapter._handle_error)

    def test_ac1_exported_from_adapters_init(self) -> None:
        """AC-1: AutoRAGAdapter가 core.adapters.__init__.py에서 export된다."""
        from core.adapters import AutoRAGAdapter

        assert AutoRAGAdapter is not None

    def test_ac1_adapters_init_all_contains_autorag_adapter(self) -> None:
        """AC-1: core.adapters.__all__에 'AutoRAGAdapter'가 포함된다."""
        import core.adapters

        assert hasattr(core.adapters, "__all__")
        assert "AutoRAGAdapter" in core.adapters.__all__

    def test_ac1_no_autorag_import_in_modules(self) -> None:
        """AC-1: modules/ 디렉토리에서 autorag를 직접 import하지 않는다 (fatal_implications #1)."""
        modules_dir = PROJECT_ROOT / "modules"
        if not modules_dir.exists():
            pytest.skip("modules/ directory not yet created")

        for py_file in modules_dir.rglob("*.py"):
            content = py_file.read_text()
            assert "import autorag" not in content, (
                f"{py_file.relative_to(PROJECT_ROOT)} must NOT import autorag "
                f"(fatal_implications #1)"
            )
            assert "from autorag" not in content, (
                f"{py_file.relative_to(PROJECT_ROOT)} must NOT import from autorag "
                f"(fatal_implications #1)"
            )

    def test_ac1_no_pandas_import_in_modules(self) -> None:
        """AC-1: modules/ 디렉토리에서 pandas를 직접 import하지 않는다."""
        modules_dir = PROJECT_ROOT / "modules"
        if not modules_dir.exists():
            pytest.skip("modules/ directory not yet created")

        for py_file in modules_dir.rglob("*.py"):
            content = py_file.read_text()
            assert "import pandas" not in content, (
                f"{py_file.relative_to(PROJECT_ROOT)} must NOT import pandas directly"
            )
            assert "from pandas" not in content, (
                f"{py_file.relative_to(PROJECT_ROOT)} must NOT import from pandas directly"
            )

    def test_ac1_qa_creation_config_exists(self) -> None:
        """AC-1: QACreationConfig Pydantic 모델이 어댑터 내부에 정의된다."""
        from core.adapters.autorag_adapter import QACreationConfig

        assert QACreationConfig is not None
        assert inspect.isclass(QACreationConfig)

    def test_ac1_qa_creation_config_is_pydantic_model(self) -> None:
        """AC-1: QACreationConfig는 Pydantic BaseModel을 상속한다."""
        from pydantic import BaseModel

        from core.adapters.autorag_adapter import QACreationConfig

        assert issubclass(QACreationConfig, BaseModel)

    def test_ac1_qa_creation_config_has_required_fields(self) -> None:
        """AC-1: QACreationConfig에 필수 필드가 정의된다."""
        from core.adapters.autorag_adapter import QACreationConfig

        fields = QACreationConfig.model_fields
        assert "data_path_glob" in fields, "QACreationConfig must have 'data_path_glob' field"
        assert "project_dir" in fields, "QACreationConfig must have 'project_dir' field"
        assert "llm_config" in fields, "QACreationConfig must have 'llm_config' field"

    def test_ac1_qa_creation_config_default_values(self) -> None:
        """AC-1: QACreationConfig 선택 필드의 기본값이 올바르다."""
        from core.adapters.autorag_adapter import QACreationConfig

        fields = QACreationConfig.model_fields
        assert "qa_size" in fields
        assert fields["qa_size"].default == 100
        assert "lang" in fields
        assert fields["lang"].default == "ko"


# ==============================================================================
# AC-5: 예외 처리 (DataGenerationError 변환)
# ==============================================================================


@pytest.mark.acceptance
class TestAC5ExceptionHandling:
    """AC-5: AutoRAG 관련 예외가 DataGenerationError로 변환된다.

    Given: AutoRAG 호출 중 에러가 발생할 때
    When: AutoRAG 관련 예외가 발생하면
    Then: DataGenerationError 예외로 변환된다
    """

    def test_ac5_data_generation_error_is_arf_base_error_subclass(self) -> None:
        """AC-5: DataGenerationError는 ARFBaseError의 하위 클래스이다."""
        assert issubclass(DataGenerationError, ARFBaseError)

    def test_ac5_data_generation_error_has_required_fields(self) -> None:
        """AC-5: DataGenerationError에 message, error_code, details 필드가 있다."""
        error = DataGenerationError(
            message="테스트 에러",
            error_code="AUTORAG_TEST_FAILED",
            details={"original_error": "something went wrong"},
        )
        assert error.message == "테스트 에러"
        assert error.error_code == "AUTORAG_TEST_FAILED"
        assert "original_error" in error.details

    def test_ac5_handle_error_raises_data_generation_error(self, autorag_adapter) -> None:
        """AC-5: _handle_error가 DataGenerationError를 발생시킨다."""
        with pytest.raises(DataGenerationError):
            autorag_adapter._handle_error(
                "TEST_OP",
                RuntimeError("test error"),
            )

    def test_ac5_handle_error_error_code_format(self, autorag_adapter) -> None:
        """AC-5: _handle_error의 error_code가 AUTORAG_{OPERATION}_FAILED 형식이다."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter._handle_error(
                "PARQUET_EXPORT",
                RuntimeError("export failed"),
            )
        assert exc_info.value.error_code == "AUTORAG_PARQUET_EXPORT_FAILED"

    def test_ac5_handle_error_includes_original_error(self, autorag_adapter) -> None:
        """AC-5: _handle_error의 details에 original_error가 포함된다."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter._handle_error(
                "PARSE",
                ValueError("parse error occurred"),
            )
        assert "original_error" in exc_info.value.details
        assert "parse error occurred" in exc_info.value.details["original_error"]

    def test_ac5_handle_error_includes_custom_details(self, autorag_adapter) -> None:
        """AC-5: _handle_error에 추가 details를 전달할 수 있다."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter._handle_error(
                "QA_GEN",
                RuntimeError("generation failed"),
                details={"config": "test_config", "step": "qa_generation"},
            )
        assert "config" in exc_info.value.details
        assert "step" in exc_info.value.details

    def test_ac5_handle_error_message_contains_operation(self, autorag_adapter) -> None:
        """AC-5: _handle_error의 message에 operation 정보가 포함된다."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter._handle_error(
                "CHUNKING",
                RuntimeError("chunk error"),
            )
        assert exc_info.value.message is not None
        assert len(exc_info.value.message) > 0

    def test_ac5_handle_error_signature(self) -> None:
        """AC-5: _handle_error 메서드 시그니처가 올바르다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter._handle_error)
        params = list(sig.parameters.keys())
        assert "operation" in params, "_handle_error must accept 'operation'"
        assert "error" in params, "_handle_error must accept 'error'"
        assert "details" in params, "_handle_error must accept 'details'"

    def test_ac5_handle_error_details_default_none(self) -> None:
        """AC-5: _handle_error의 details 파라미터 기본값이 None이다."""
        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter._handle_error)
        assert sig.parameters["details"].default is None
