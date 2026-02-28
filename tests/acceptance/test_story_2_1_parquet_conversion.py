"""Story 2.1 Acceptance Tests: AutoRAG Adapter — Parquet Conversion & Compatibility.

AC-2: testcases_to_parquet (내부 → 외부 변환 + S3 업로드)
AC-3: parquet_to_testcases (외부 → 내부 변환)
AC-6: CLI 출력 형식(qa.parquet 컬럼 스키마) 호환성 검증

Tests verify:
  - AC-2: TestCase 리스트 → AutoRAG qa.parquet DataFrame 변환
  - AC-2: 올바른 컬럼 매핑 (id→qid, query→query, retrieval_gt→retrieval_gt, response→generation_gt)
  - AC-2: retrieval_gt 1D→2D 래핑, generation_gt str→list 래핑
  - AC-2: StorageAdapter.upload 호출로 S3 업로드
  - AC-2: 반환값이 S3 경로
  - AC-2: 빈 리스트 입력 처리
  - AC-2: S3 업로드 실패 시 DataGenerationError
  - AC-3: Parquet → TestCase 리스트 변환
  - AC-3: retrieval_gt 2D→1D 평탄화, generation_gt list→str 추출
  - AC-3: 기본 TestType, ValidationStatus 설정
  - AC-3: 라운드트립 변환 검증
  - AC-3: 잘못된 Parquet 형식 에러 처리
  - AC-6: qa.parquet 컬럼 스키마 호환성 (qid, query, retrieval_gt, generation_gt)

All tests are in RED phase - they will fail until Story 2.1 is implemented.
Mock usage: StorageAdapter (external service) is mocked.
           pandas Parquet I/O is real (allowed per rules).
Internal modules (TestCase, TestCaseInput, TestCaseExpectedOutput, TestType,
                  ValidationStatus, DataGenerationError) use real objects.
"""

import io
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pandas as pd
import pytest

from core.exceptions import DataGenerationError
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
    ValidationStatus,
)

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (external service mock — allowed)."""
    from core.adapters.storage_adapter import StorageAdapter

    adapter = MagicMock(spec=StorageAdapter)
    adapter.upload.return_value = "datasets/test/qa.parquet"
    return adapter


@pytest.fixture
def autorag_adapter(mock_storage_adapter):
    """AutoRAGAdapter with mocked StorageAdapter."""
    from core.adapters.autorag_adapter import AutoRAGAdapter

    return AutoRAGAdapter(
        storage_adapter=mock_storage_adapter,
        default_bucket="test-bucket",
    )


@pytest.fixture
def sample_test_cases() -> list[TestCase]:
    """테스트용 TestCase 리스트 (실제 객체 — Mock 금지)."""
    return [
        TestCase(
            input=TestCaseInput(
                query="테스트 질문 1",
                context=["문서 1 내용"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="기대 응답 1",
                retrieval_gt=["doc_1", "doc_2"],
            ),
            test_type=TestType.TESTING,
        ),
        TestCase(
            input=TestCaseInput(
                query="테스트 질문 2",
                context=["문서 2 내용"],
            ),
            expected_output=TestCaseExpectedOutput(
                response="기대 응답 2",
                retrieval_gt=["doc_3"],
            ),
            test_type=TestType.TRAINING,
        ),
    ]


@pytest.fixture
def single_test_case() -> TestCase:
    """단일 TestCase (실제 객체)."""
    return TestCase(
        input=TestCaseInput(
            query="단일 질문",
            context=["컨텍스트 문서"],
        ),
        expected_output=TestCaseExpectedOutput(
            response="단일 응답",
            retrieval_gt=["doc_a"],
        ),
        test_type=TestType.TESTING,
    )


@pytest.fixture
def qa_parquet_bytes() -> bytes:
    """AutoRAG qa.parquet 형식을 모방한 Parquet 바이트 데이터."""
    df = pd.DataFrame(
        {
            "qid": [str(uuid4()), str(uuid4())],
            "query": ["파싱 질문 1", "파싱 질문 2"],
            "retrieval_gt": [[["ret_doc_1", "ret_doc_2"]], [["ret_doc_3"]]],
            "generation_gt": [["생성 응답 1"], ["생성 응답 2"]],
        }
    )
    buffer = io.BytesIO()
    df.to_parquet(buffer, index=False, engine="pyarrow")
    return buffer.getvalue()


# ==============================================================================
# AC-2: testcases_to_parquet 메서드
# ==============================================================================


@pytest.mark.acceptance
class TestAC2TestcasesToParquet:
    """AC-2: testcases_to_parquet(cases, path) — 내부 → 외부 변환 + S3 업로드.

    Given: AutoRAGAdapter 인스턴스가 존재할 때
    When: testcases_to_parquet(cases, path) 메서드를 호출하면
    Then: TestCase 리스트를 AutoRAG qa.parquet 형식으로 변환하고 S3에 업로드한다
    """

    def test_ac2_method_signature(self) -> None:
        """AC-2: testcases_to_parquet 메서드 시그니처가 올바르다."""
        import inspect

        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter.testcases_to_parquet)
        params = list(sig.parameters.keys())
        assert "cases" in params, "testcases_to_parquet must accept 'cases'"
        assert "path" in params, "testcases_to_parquet must accept 'path'"

    def test_ac2_return_type_is_str(self) -> None:
        """AC-2: testcases_to_parquet의 반환 타입이 str이다."""
        import inspect

        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter.testcases_to_parquet)
        assert (
            sig.return_annotation is str or sig.return_annotation == "str"
        ), f"Return type should be str, got {sig.return_annotation}"

    def test_ac2_returns_s3_path(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: testcases_to_parquet이 S3 경로(문자열)를 반환한다."""
        result = autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        assert isinstance(result, str)
        assert len(result) > 0

    def test_ac2_calls_storage_upload(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: StorageAdapter.upload가 올바르게 호출된다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args
        # 첫 번째 인자: bucket (default_bucket)
        assert call_args[0][0] == "test-bucket" or call_args.kwargs.get("bucket") == "test-bucket"

    def test_ac2_upload_uses_default_bucket(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: 업로드 시 생성자의 default_bucket을 사용한다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        # bucket은 항상 self.default_bucket ("test-bucket")
        args = call_args[0] if call_args[0] else ()
        kwargs = call_args[1] if call_args[1] else {}
        bucket_used = args[0] if len(args) > 0 else kwargs.get("bucket", "")
        assert bucket_used == "test-bucket", (
            f"Should use default_bucket 'test-bucket', got '{bucket_used}'"
        )

    def test_ac2_upload_data_is_parquet_bytes(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: 업로드되는 데이터가 유효한 Parquet 바이트이다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        # 세 번째 인자: data (parquet bytes)
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        # Parquet 바이트를 DataFrame으로 읽을 수 있어야 한다
        df = pd.read_parquet(io.BytesIO(data))
        assert isinstance(df, pd.DataFrame)

    def test_ac2_parquet_has_correct_columns(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: 생성된 Parquet에 qid, query, retrieval_gt, generation_gt 컬럼이 존재한다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))

        expected_columns = {"qid", "query", "retrieval_gt", "generation_gt"}
        assert expected_columns.issubset(
            set(df.columns)
        ), f"Columns should include {expected_columns}, got {set(df.columns)}"

    def test_ac2_qid_maps_from_test_case_id(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: TestCase.id가 qid로 매핑된다 (str 변환)."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))

        for i, tc in enumerate(sample_test_cases):
            assert df.iloc[i]["qid"] == str(tc.id)

    def test_ac2_query_maps_from_input_query(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: TestCase.input.query가 query로 매핑된다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))

        for i, tc in enumerate(sample_test_cases):
            assert df.iloc[i]["query"] == tc.input.query

    def test_ac2_retrieval_gt_wrapped_as_2d_list(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: retrieval_gt가 2D 리스트로 래핑된다 ([retrieval_gt])."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))

        # sample_test_cases[0].expected_output.retrieval_gt = ["doc_1", "doc_2"]
        # 변환 후: [["doc_1", "doc_2"]]
        # Note: pandas 2.x + pyarrow returns numpy arrays for nested list columns
        row0_gt = df.iloc[0]["retrieval_gt"]
        assert isinstance(row0_gt, (list, type(row0_gt))), f"retrieval_gt should be list-like, got {type(row0_gt)}"
        assert len(row0_gt) >= 1, "retrieval_gt should be 2D (at least 1 inner list)"
        inner = row0_gt[0]
        assert list(inner) == ["doc_1", "doc_2"]

    def test_ac2_generation_gt_wrapped_as_list(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: generation_gt가 리스트로 래핑된다 ([response])."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))

        # sample_test_cases[0].expected_output.response = "기대 응답 1"
        # 변환 후: ["기대 응답 1"]
        # Note: pandas 2.x + pyarrow returns numpy arrays for nested list columns
        row0_gen = df.iloc[0]["generation_gt"]
        assert list(row0_gen) == ["기대 응답 1"]

    def test_ac2_empty_list_input(self, autorag_adapter, mock_storage_adapter) -> None:
        """AC-2: 빈 리스트 입력 시 빈 DataFrame이 생성된다."""
        autorag_adapter.testcases_to_parquet([], "datasets/empty/qa.parquet")
        mock_storage_adapter.upload.assert_called_once()
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))
        assert len(df) == 0

    def test_ac2_upload_failure_raises_data_generation_error(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: S3 업로드 실패 시 DataGenerationError가 발생한다."""
        from core.exceptions import StorageError

        mock_storage_adapter.upload.side_effect = StorageError(
            message="Upload failed",
            error_code="STORAGE_UPLOAD_FAILED",
            details={"original_error": "connection error"},
        )
        with pytest.raises(DataGenerationError):
            autorag_adapter.testcases_to_parquet(
                sample_test_cases, "datasets/test/qa.parquet"
            )

    def test_ac2_row_count_matches_input(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-2: 생성된 DataFrame 행 수가 입력 TestCase 수와 일치한다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))
        assert len(df) == len(sample_test_cases)


# ==============================================================================
# AC-3: parquet_to_testcases 메서드
# ==============================================================================


@pytest.mark.acceptance
class TestAC3ParquetToTestcases:
    """AC-3: parquet_to_testcases(path) — 외부 → 내부 변환.

    Given: AutoRAGAdapter 인스턴스가 존재할 때
    When: parquet_to_testcases(path) 메서드를 호출하면
    Then: AutoRAG qa.parquet를 TestCase 리스트로 변환한다
    """

    def test_ac3_method_signature(self) -> None:
        """AC-3: parquet_to_testcases 메서드 시그니처가 올바르다."""
        import inspect

        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter.parquet_to_testcases)
        params = list(sig.parameters.keys())
        assert "path" in params, "parquet_to_testcases must accept 'path'"

    def test_ac3_returns_list_of_testcases(
        self, autorag_adapter, qa_parquet_bytes, mock_storage_adapter
    ) -> None:
        """AC-3: parquet_to_testcases가 TestCase 리스트를 반환한다."""
        mock_storage_adapter.download.return_value = qa_parquet_bytes

        result = autorag_adapter.parquet_to_testcases("datasets/test/qa.parquet")
        assert isinstance(result, list)
        assert all(isinstance(tc, TestCase) for tc in result)

    def test_ac3_correct_number_of_testcases(
        self, autorag_adapter, qa_parquet_bytes, mock_storage_adapter
    ) -> None:
        """AC-3: 반환된 TestCase 수가 Parquet 행 수와 일치한다."""
        mock_storage_adapter.download.return_value = qa_parquet_bytes

        result = autorag_adapter.parquet_to_testcases("datasets/test/qa.parquet")
        df = pd.read_parquet(io.BytesIO(qa_parquet_bytes))
        assert len(result) == len(df)

    def test_ac3_query_mapped_correctly(
        self, autorag_adapter, qa_parquet_bytes, mock_storage_adapter
    ) -> None:
        """AC-3: query가 TestCase.input.query로 올바르게 매핑된다."""
        mock_storage_adapter.download.return_value = qa_parquet_bytes

        result = autorag_adapter.parquet_to_testcases("datasets/test/qa.parquet")
        df = pd.read_parquet(io.BytesIO(qa_parquet_bytes))

        for i, tc in enumerate(result):
            assert tc.input.query == df.iloc[i]["query"]

    def test_ac3_qid_mapped_to_uuid_id(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-3: UUID 형식의 qid가 TestCase.id (UUID)로 매핑된다."""
        test_uuid = uuid4()
        df = pd.DataFrame(
            {
                "qid": [str(test_uuid)],
                "query": ["질문"],
                "retrieval_gt": [[["doc_1"]]],
                "generation_gt": [["응답"]],
            }
        )
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].id == test_uuid

    def test_ac3_non_uuid_qid_generates_new_uuid(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-3: UUID 형식이 아닌 qid는 새 UUID를 생성한다."""
        df = pd.DataFrame(
            {
                "qid": ["not-a-uuid-format"],
                "query": ["질문"],
                "retrieval_gt": [[["doc_1"]]],
                "generation_gt": [["응답"]],
            }
        )
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert isinstance(result[0].id, UUID)

    def test_ac3_retrieval_gt_flattened_from_2d_to_1d(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-3: retrieval_gt가 2D 리스트에서 1D 리스트로 평탄화된다."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc_a", "doc_b"]]],
                "generation_gt": [["응답"]],
            }
        )
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].expected_output.retrieval_gt == ["doc_a", "doc_b"]

    def test_ac3_retrieval_gt_empty_list_handled(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-3: 빈 retrieval_gt가 올바르게 처리된다."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[[]]],
                "generation_gt": [["응답"]],
            }
        )
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].expected_output.retrieval_gt == []

    def test_ac3_generation_gt_first_element_extracted(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-3: generation_gt 리스트에서 첫 번째 요소가 response로 추출된다."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc_1"]]],
                "generation_gt": [["첫 번째 응답"]],
            }
        )
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].expected_output.response == "첫 번째 응답"

    def test_ac3_generation_gt_multiple_values_uses_first(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-3: generation_gt에 복수 값이 있으면 첫 번째만 사용한다."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc_1"]]],
                "generation_gt": [["첫 번째 응답", "두 번째 응답", "세 번째 응답"]],
            }
        )
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].expected_output.response == "첫 번째 응답"

    def test_ac3_default_test_type_is_testing(
        self, autorag_adapter, qa_parquet_bytes, mock_storage_adapter
    ) -> None:
        """AC-3: 변환된 TestCase의 test_type이 TestType.TESTING이다."""
        mock_storage_adapter.download.return_value = qa_parquet_bytes

        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        for tc in result:
            assert tc.test_type == TestType.TESTING

    def test_ac3_default_validation_status_is_pending(
        self, autorag_adapter, qa_parquet_bytes, mock_storage_adapter
    ) -> None:
        """AC-3: 변환된 TestCase의 validation_status가 ValidationStatus.PENDING이다."""
        mock_storage_adapter.download.return_value = qa_parquet_bytes

        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        for tc in result:
            assert tc.validation_status == ValidationStatus.PENDING

    def test_ac3_download_uses_default_bucket(
        self, autorag_adapter, qa_parquet_bytes, mock_storage_adapter
    ) -> None:
        """AC-3: 다운로드 시 생성자의 default_bucket을 사용한다."""
        mock_storage_adapter.download.return_value = qa_parquet_bytes

        autorag_adapter.parquet_to_testcases("test/qa.parquet")
        call_args = mock_storage_adapter.download.call_args
        args = call_args[0] if call_args[0] else ()
        kwargs = call_args[1] if call_args[1] else {}
        bucket_used = args[0] if len(args) > 0 else kwargs.get("bucket", "")
        assert bucket_used == "test-bucket"

    def test_ac3_download_failure_raises_data_generation_error(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-3: S3 다운로드 실패 시 DataGenerationError가 발생한다."""
        from core.exceptions import StorageError

        mock_storage_adapter.download.side_effect = StorageError(
            message="Download failed",
            error_code="STORAGE_DOWNLOAD_FAILED",
            details={"original_error": "not found"},
        )
        with pytest.raises(DataGenerationError):
            autorag_adapter.parquet_to_testcases("nonexistent/qa.parquet")

    def test_ac3_invalid_parquet_missing_columns_raises_error(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-3: 필수 컬럼이 누락된 Parquet 시 DataGenerationError가 발생한다."""
        # qid, query만 있고 retrieval_gt, generation_gt 누락
        df = pd.DataFrame({"qid": ["id1"], "query": ["질문"]})
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        with pytest.raises(DataGenerationError):
            autorag_adapter.parquet_to_testcases("test/invalid.parquet")

    def test_ac3_roundtrip_conversion(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-3 + AC-2: testcases_to_parquet → parquet_to_testcases 라운드트립이 올바르다."""
        # Step 1: TestCase → Parquet
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/roundtrip/qa.parquet"
        )
        # upload로 전달된 parquet bytes를 가져온다
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        parquet_bytes = args[2] if len(args) > 2 else call_args[1].get("data", b"")

        # Step 2: Parquet → TestCase (download mock으로 같은 bytes 반환)
        mock_storage_adapter.download.return_value = parquet_bytes
        result = autorag_adapter.parquet_to_testcases("datasets/roundtrip/qa.parquet")

        # Step 3: 핵심 필드 비교
        assert len(result) == len(sample_test_cases)
        for original, converted in zip(sample_test_cases, result, strict=True):
            assert converted.id == original.id
            assert converted.input.query == original.input.query
            assert converted.expected_output.response == original.expected_output.response
            assert converted.expected_output.retrieval_gt == original.expected_output.retrieval_gt


# ==============================================================================
# AC-6: CLI 출력 형식 호환성 검증
# ==============================================================================


@pytest.mark.acceptance
class TestAC6ParquetSchemaCompatibility:
    """AC-6: qa.parquet 컬럼 스키마 호환성 검증.

    Given: AutoRAG가 데이터를 생성할 때
    When: 실제 CLI 출력 형식과 파서가 호환되는지 검증하면
    Then: qa.parquet 컬럼 스키마(qid, query, retrieval_gt, generation_gt)가 올바르게 파싱된다
    """

    def test_ac6_autorag_format_fixture_parseable(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-6: AutoRAG qa.parquet 형식 fixture가 parquet_to_testcases로 파싱 가능하다."""
        # AutoRAG 실제 출력을 모방한 DataFrame
        df = pd.DataFrame(
            {
                "qid": [str(uuid4()), str(uuid4()), str(uuid4())],
                "query": [
                    "RAG 시스템의 장점은 무엇인가요?",
                    "벡터 데이터베이스란 무엇인가요?",
                    "청킹 전략에는 어떤 것이 있나요?",
                ],
                "retrieval_gt": [
                    [["chunk_001", "chunk_002"]],
                    [["chunk_003"]],
                    [["chunk_004", "chunk_005", "chunk_006"]],
                ],
                "generation_gt": [
                    ["RAG는 검색과 생성을 결합한 시스템입니다."],
                    ["벡터 데이터베이스는 벡터 임베딩을 저장하는 DB입니다."],
                    ["고정 크기 청킹, 시맨틱 청킹, 재귀적 청킹 등이 있습니다."],
                ],
            }
        )
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        result = autorag_adapter.parquet_to_testcases("autorag_output/qa.parquet")

        assert len(result) == 3
        assert result[0].input.query == "RAG 시스템의 장점은 무엇인가요?"
        assert result[0].expected_output.retrieval_gt == ["chunk_001", "chunk_002"]
        assert result[0].expected_output.response == "RAG는 검색과 생성을 결합한 시스템입니다."

    def test_ac6_all_required_columns_present_in_export(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-6: testcases_to_parquet으로 생성된 Parquet에 필수 컬럼이 모두 존재한다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))

        required_columns = ["qid", "query", "retrieval_gt", "generation_gt"]
        for col in required_columns:
            assert col in df.columns, f"Column '{col}' must be present in qa.parquet"

    def test_ac6_qid_column_is_string_type(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-6: qid 컬럼이 string 타입이다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))

        # pandas 2.x + pyarrow may use StringDtype instead of object
        assert pd.api.types.is_string_dtype(df["qid"]), f"qid should be string type, got {df['qid'].dtype}"

    def test_ac6_query_column_is_string_type(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """AC-6: query 컬럼이 string 타입이다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        args = call_args[0] if call_args[0] else ()
        data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
        df = pd.read_parquet(io.BytesIO(data))

        # pandas 2.x + pyarrow may use StringDtype instead of object
        assert pd.api.types.is_string_dtype(df["query"]), f"query should be string type, got {df['query'].dtype}"

    def test_ac6_autorag_non_uuid_qid_format_handled(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """AC-6: AutoRAG 자체 생성 데이터의 비-UUID qid 형식도 파싱 가능하다."""
        df = pd.DataFrame(
            {
                "qid": ["autorag_generated_001", "autorag_generated_002"],
                "query": ["질문 1", "질문 2"],
                "retrieval_gt": [[["doc_1"]], [["doc_2"]]],
                "generation_gt": [["응답 1"], ["응답 2"]],
            }
        )
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        mock_storage_adapter.download.return_value = buffer.getvalue()

        result = autorag_adapter.parquet_to_testcases("autorag_output/qa.parquet")
        assert len(result) == 2
        # 비-UUID qid여도 새 UUID가 생성되어 유효한 TestCase가 됨
        for tc in result:
            assert isinstance(tc.id, UUID)
            assert isinstance(tc.input.query, str)
