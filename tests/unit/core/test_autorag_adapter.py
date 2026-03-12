"""AutoRAGAdapter 단위 테스트.

AutoRAGAdapter 기본 구조, testcases_to_parquet, parquet_to_testcases,
create_qa_data 메서드, 예외 처리를 검증한다.

Mock 사용 범위:
    - 허용: autorag (외부 라이브러리), StorageAdapter (외부 서비스), pandas Parquet I/O (부분)
    - 금지: TestCase, DataGenerationError 등 내부 모듈 (실제 객체 사용)
"""

import io
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import pandas as pd
import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter, QACreationConfig, _to_python_list
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError
from core.schemas.optimization_result import TrialEvaluationBatch
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    ValidationStatus,
)

# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def mock_storage_adapter():
    """StorageAdapter mock (외부 서비스 — mock 허용)."""
    adapter = MagicMock(spec=StorageAdapter)
    adapter.upload.return_value = "datasets/test/qa.parquet"
    adapter.download.return_value = b""
    return adapter


@pytest.fixture
def autorag_adapter(mock_storage_adapter):
    """AutoRAGAdapter with mocked StorageAdapter."""
    return AutoRAGAdapter(
        storage_adapter=mock_storage_adapter,
        default_bucket="test-bucket",
    )


@pytest.fixture
def sample_test_cases():
    """테스트용 TestCase 리스트 (실제 객체 — mock 금지)."""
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
        ),
    ]


# ==============================================================================
# Task 1.3: 기본 구조 테스트
# ==============================================================================


class TestAutoRAGAdapterBasicStructure:
    """AutoRAGAdapter 기본 구조 검증."""

    def test_instance_creation(self, autorag_adapter) -> None:
        """AutoRAGAdapter 인스턴스가 정상 생성된다."""
        assert isinstance(autorag_adapter, AutoRAGAdapter)

    def test_storage_adapter_injected(self, autorag_adapter, mock_storage_adapter) -> None:
        """StorageAdapter가 DI로 주입된다."""
        assert autorag_adapter._storage_adapter is mock_storage_adapter

    def test_default_bucket_set(self, autorag_adapter) -> None:
        """default_bucket이 올바르게 설정된다."""
        assert autorag_adapter._default_bucket == "test-bucket"

    def test_default_bucket_default_value(self, mock_storage_adapter) -> None:
        """default_bucket 기본값은 'tips-arf2'이다."""
        adapter = AutoRAGAdapter(storage_adapter=mock_storage_adapter)
        assert adapter._default_bucket == "tips-arf2"

    def test_handle_error_raises_data_generation_error(self, autorag_adapter) -> None:
        """_handle_error가 DataGenerationError를 raise한다."""
        with pytest.raises(DataGenerationError):
            autorag_adapter._handle_error("TEST_OP", RuntimeError("test error"))

    def test_handle_error_error_code_format(self, autorag_adapter) -> None:
        """_handle_error의 error_code 형식: AUTORAG_{OPERATION}_FAILED."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter._handle_error("PARQUET_EXPORT", RuntimeError("fail"))
        assert exc_info.value.error_code == "AUTORAG_PARQUET_EXPORT_FAILED"

    def test_handle_error_includes_original_error(self, autorag_adapter) -> None:
        """_handle_error의 details에 original_error가 포함된다."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter._handle_error("PARSE", ValueError("parse error"))
        assert "original_error" in exc_info.value.details
        assert "parse error" in exc_info.value.details["original_error"]

    def test_handle_error_includes_custom_details(self, autorag_adapter) -> None:
        """_handle_error에 추가 details가 전달된다."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter._handle_error(
                "QA_GEN",
                RuntimeError("fail"),
                details={"config": "test"},
            )
        assert "config" in exc_info.value.details
        assert exc_info.value.details["config"] == "test"

    def test_handle_error_message_contains_operation(self, autorag_adapter) -> None:
        """_handle_error message에 operation이 포함된다."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter._handle_error("CHUNKING", RuntimeError("err"))
        assert "CHUNKING" in exc_info.value.message


# ==============================================================================
# Task 2.2: testcases_to_parquet 테스트
# ==============================================================================


class TestTestcasesToParquet:
    """testcases_to_parquet 메서드 검증."""

    def test_returns_s3_path(self, autorag_adapter, sample_test_cases) -> None:
        """S3 경로(path)를 반환한다."""
        result = autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")
        assert result == "datasets/test/qa.parquet"

    def test_calls_storage_upload(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """StorageAdapter.upload가 호출된다."""
        autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")
        mock_storage_adapter.upload.assert_called_once()

    def test_upload_uses_default_bucket(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """upload에 default_bucket이 전달된다."""
        autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")
        call_args = mock_storage_adapter.upload.call_args
        assert call_args[0][0] == "test-bucket"

    def test_correct_columns(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """Parquet에 qid, query, retrieval_gt, generation_gt 컬럼이 존재한다."""
        autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        assert set(df.columns) == {"qid", "query", "retrieval_gt", "generation_gt"}

    def test_qid_mapping(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """TestCase.id → qid (str 변환)."""
        autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        for i, tc in enumerate(sample_test_cases):
            assert df.iloc[i]["qid"] == str(tc.id)

    def test_retrieval_gt_2d_list(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """retrieval_gt가 2D 리스트로 래핑된다."""
        autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        row0_gt = _to_python_list(df.iloc[0]["retrieval_gt"])
        assert isinstance(row0_gt, list)
        assert isinstance(row0_gt[0], list)
        assert row0_gt[0] == ["doc_1", "doc_2"]

    def test_generation_gt_list(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """generation_gt가 리스트로 래핑된다."""
        autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        row0_gen = _to_python_list(df.iloc[0]["generation_gt"])
        assert isinstance(row0_gen, list)
        assert row0_gen == ["기대 응답 1"]

    def test_empty_list_input(self, autorag_adapter, mock_storage_adapter) -> None:
        """빈 리스트 입력 시 빈 DataFrame이 생성된다."""
        autorag_adapter.testcases_to_parquet([], "datasets/empty/qa.parquet")
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        assert len(df) == 0

    def test_upload_failure_raises_error(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """S3 업로드 실패 시 DataGenerationError가 발생한다."""
        from core.exceptions import StorageError

        mock_storage_adapter.upload.side_effect = StorageError(
            message="Upload failed",
            error_code="STORAGE_UPLOAD_FAILED",
            details={"original_error": "conn error"},
        )
        with pytest.raises(DataGenerationError):
            autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")

    def test_row_count_matches(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """DataFrame 행 수가 입력 TestCase 수와 일치한다."""
        autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/test/qa.parquet")
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        assert len(df) == len(sample_test_cases)


# ==============================================================================
# Task 3.2: parquet_to_testcases 테스트
# ==============================================================================


class TestParquetToTestcases:
    """parquet_to_testcases 메서드 검증."""

    def _make_parquet_bytes(self, df: pd.DataFrame) -> bytes:
        """DataFrame을 Parquet 바이트로 변환."""
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False, engine="pyarrow")
        return buffer.getvalue()

    def test_returns_list_of_testcases(self, autorag_adapter, mock_storage_adapter) -> None:
        """TestCase 리스트를 반환한다."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc_1"]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert isinstance(result, list)
        assert all(isinstance(tc, TestCase) for tc in result)

    def test_correct_count(self, autorag_adapter, mock_storage_adapter) -> None:
        """반환된 TestCase 수가 Parquet 행 수와 일치한다."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4()), str(uuid4())],
                "query": ["질문1", "질문2"],
                "retrieval_gt": [[["d1"]], [["d2"]]],
                "generation_gt": [["응답1"], ["응답2"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert len(result) == 2

    def test_query_mapping(self, autorag_adapter, mock_storage_adapter) -> None:
        """query → TestCase.input.query 매핑."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["테스트 질문"],
                "retrieval_gt": [[["doc"]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].input.query == "테스트 질문"

    def test_uuid_qid_mapping(self, autorag_adapter, mock_storage_adapter) -> None:
        """UUID 형식의 qid → TestCase.id (UUID) 매핑."""
        test_uuid = uuid4()
        df = pd.DataFrame(
            {
                "qid": [str(test_uuid)],
                "query": ["질문"],
                "retrieval_gt": [[["doc"]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].id == test_uuid

    def test_non_uuid_qid_generates_new_uuid(self, autorag_adapter, mock_storage_adapter) -> None:
        """비-UUID qid → 새 UUID 생성."""
        df = pd.DataFrame(
            {
                "qid": ["not-a-uuid"],
                "query": ["질문"],
                "retrieval_gt": [[["doc"]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert isinstance(result[0].id, UUID)

    def test_retrieval_gt_flattened(self, autorag_adapter, mock_storage_adapter) -> None:
        """retrieval_gt 2D → 1D 평탄화."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc_a", "doc_b"]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].expected_output.retrieval_gt == ["doc_a", "doc_b"]

    def test_retrieval_gt_empty(self, autorag_adapter, mock_storage_adapter) -> None:
        """빈 retrieval_gt 처리."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[[]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].expected_output.retrieval_gt == []

    def test_generation_gt_first_element(self, autorag_adapter, mock_storage_adapter) -> None:
        """generation_gt 리스트에서 첫 번째 요소 추출."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc"]]],
                "generation_gt": [["첫 번째 응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].expected_output.response == "첫 번째 응답"

    def test_generation_gt_multiple_values_uses_first(self, autorag_adapter, mock_storage_adapter) -> None:
        """generation_gt 다중값 → 첫 번째만 사용."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc"]]],
                "generation_gt": [["첫 번째", "두 번째", "세 번째"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].expected_output.response == "첫 번째"

    def test_default_test_type(self, autorag_adapter, mock_storage_adapter) -> None:
        """기본 validation_status는 PENDING."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc"]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].validation_status.value == "PENDING"

    def test_default_validation_status(self, autorag_adapter, mock_storage_adapter) -> None:
        """기본 validation_status는 ValidationStatus.PENDING."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc"]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert result[0].validation_status == ValidationStatus.PENDING

    def test_download_uses_default_bucket(self, autorag_adapter, mock_storage_adapter) -> None:
        """download에 default_bucket이 전달된다."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc"]]],
                "generation_gt": [["응답"]],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        autorag_adapter.parquet_to_testcases("test/qa.parquet")
        assert mock_storage_adapter.download.call_args[0][0] == "test-bucket"

    def test_download_failure_raises_error(self, autorag_adapter, mock_storage_adapter) -> None:
        """S3 다운로드 실패 시 DataGenerationError."""
        from core.exceptions import StorageError

        mock_storage_adapter.download.side_effect = StorageError(
            message="Download failed",
            error_code="STORAGE_DOWNLOAD_FAILED",
            details={"original_error": "not found"},
        )
        with pytest.raises(DataGenerationError):
            autorag_adapter.parquet_to_testcases("test/qa.parquet")

    def test_missing_columns_raises_error(self, autorag_adapter, mock_storage_adapter) -> None:
        """필수 컬럼 누락 시 DataGenerationError."""
        df = pd.DataFrame({"qid": ["id1"], "query": ["질문"]})
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        with pytest.raises(DataGenerationError):
            autorag_adapter.parquet_to_testcases("test/invalid.parquet")

    def test_roundtrip(self, autorag_adapter, sample_test_cases, mock_storage_adapter) -> None:
        """testcases_to_parquet → parquet_to_testcases 라운드트립."""
        autorag_adapter.testcases_to_parquet(sample_test_cases, "datasets/rt/qa.parquet")
        parquet_bytes = mock_storage_adapter.upload.call_args[0][2]
        mock_storage_adapter.download.return_value = parquet_bytes

        result = autorag_adapter.parquet_to_testcases("datasets/rt/qa.parquet")

        assert len(result) == len(sample_test_cases)
        for orig, conv in zip(sample_test_cases, result, strict=True):
            assert conv.id == orig.id
            assert conv.input.query == orig.input.query
            assert conv.expected_output.response == orig.expected_output.response
            assert conv.expected_output.retrieval_gt == orig.expected_output.retrieval_gt

    def test_ac6_fixture_verification(self, autorag_adapter, mock_storage_adapter) -> None:
        """AC-6: AutoRAG qa.parquet fixture 파싱 검증."""
        df = pd.DataFrame(
            {
                "qid": [str(uuid4()), str(uuid4()), str(uuid4())],
                "query": [
                    "RAG 시스템의 장점은?",
                    "벡터 DB란?",
                    "청킹 전략은?",
                ],
                "retrieval_gt": [
                    [["chunk_001", "chunk_002"]],
                    [["chunk_003"]],
                    [["chunk_004", "chunk_005"]],
                ],
                "generation_gt": [
                    ["RAG는 검색+생성을 결합"],
                    ["벡터 임베딩 저장 DB"],
                    ["고정 크기, 시맨틱 등"],
                ],
            }
        )
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        result = autorag_adapter.parquet_to_testcases("autorag_output/qa.parquet")

        assert len(result) == 3
        assert result[0].input.query == "RAG 시스템의 장점은?"
        assert result[0].expected_output.retrieval_gt == ["chunk_001", "chunk_002"]


# ==============================================================================
# Trial 결과 추출 테스트
# ==============================================================================


class TestExtractTrialEvaluationBatch:
    """extract_trial_evaluation_batch() 검증."""

    def test_extracts_generated_outputs_and_contexts(self, autorag_adapter, tmp_path) -> None:
        """generator best parquet에서 M2 재평가 입력을 추출한다."""
        generator_dir = tmp_path / "trial_0" / "0" / "post_retrieve_node_line" / "generator"
        generator_dir.mkdir(parents=True)
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc-1"]]],
                "generation_gt": [["정답"]],
                "retrieved_contents": [["문맥 1", "문맥 2"]],
                "generated_texts": ["실제 응답"],
            }
        )
        df.to_parquet(generator_dir / "best_0.parquet", index=False, engine="pyarrow")

        result = autorag_adapter.extract_trial_evaluation_batch(str(tmp_path / "trial_0"), 0)

        assert isinstance(result, TrialEvaluationBatch)
        assert len(result.test_cases) == 1
        assert result.test_cases[0].input.context == ["문맥 1", "문맥 2"]
        assert result.actual_outputs == ["실제 응답"]
        assert result.retrieved_contexts == [["문맥 1", "문맥 2"]]

    def test_fallback_to_suffixed_retrieved_contents(self, autorag_adapter, tmp_path) -> None:
        """retrieved_contents가 없으면 retrieved_contents_* 컬럼에서 fallback한다."""
        generator_dir = tmp_path / "trial_0" / "0" / "post_retrieve_node_line" / "generator"
        generator_dir.mkdir(parents=True)
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc-1"]]],
                "generation_gt": [["정답"]],
                "retrieved_contents_lexical": [["lexical 문맥"]],
                "retrieved_contents_semantic": [["semantic 문맥 1", "semantic 문맥 2"]],
                "generated_texts": ["실제 응답"],
            }
        )
        df.to_parquet(generator_dir / "best_0.parquet", index=False, engine="pyarrow")

        result = autorag_adapter.extract_trial_evaluation_batch(str(tmp_path / "trial_0"), 0)

        assert isinstance(result, TrialEvaluationBatch)
        assert result.actual_outputs == ["실제 응답"]
        # 마지막 retrieved_contents_* 컬럼(semantic)에서 가져옴
        assert result.retrieved_contexts == [["semantic 문맥 1", "semantic 문맥 2"]]

    def test_empty_contexts_when_no_retrieved_contents_at_all(self, autorag_adapter, tmp_path) -> None:
        """retrieved_contents 계열 컬럼이 전혀 없으면 빈 컨텍스트를 반환한다."""
        generator_dir = tmp_path / "trial_0" / "0" / "post_retrieve_node_line" / "generator"
        generator_dir.mkdir(parents=True)
        df = pd.DataFrame(
            {
                "qid": [str(uuid4())],
                "query": ["질문"],
                "retrieval_gt": [[["doc-1"]]],
                "generation_gt": [["정답"]],
                "generated_texts": ["실제 응답"],
            }
        )
        df.to_parquet(generator_dir / "best_0.parquet", index=False, engine="pyarrow")

        result = autorag_adapter.extract_trial_evaluation_batch(str(tmp_path / "trial_0"), 0)

        assert isinstance(result, TrialEvaluationBatch)
        assert result.actual_outputs == ["실제 응답"]
        assert result.retrieved_contexts == [[]]


# ==============================================================================
# Task 4.3: create_qa_data 테스트
# ==============================================================================


class TestCreateQAData:
    """create_qa_data 메서드 검증."""

    @pytest.fixture
    def qa_config(self):
        return QACreationConfig(
            data_path_glob="./test_data/*",
            project_dir="./test_project",
            qa_size=50,
            llm_config={"provider": "openai", "model": "gpt-4o-mini"},
            lang="ko",
            parse_config_path="./configs/parse.yaml",
            chunk_config_path="./configs/chunk.yaml",
        )

    @pytest.fixture
    def qa_config_minimal(self):
        return QACreationConfig(
            data_path_glob="./data/*",
            project_dir="./project",
            llm_config={"provider": "openai", "model": "gpt-4o-mini"},
        )

    def test_qa_creation_config_required_fields(self) -> None:
        """QACreationConfig 필수 필드 존재."""
        fields = QACreationConfig.model_fields
        assert "data_path_glob" in fields
        assert "project_dir" in fields
        assert "llm_config" in fields

    def test_qa_creation_config_defaults(self) -> None:
        """QACreationConfig 기본값 검증."""
        fields = QACreationConfig.model_fields
        assert fields["qa_size"].default == 100
        assert fields["lang"].default == "ko"

    def test_qa_creation_config_optional_paths_none(self, qa_config_minimal) -> None:
        """parse_config_path, chunk_config_path 기본값은 None."""
        assert qa_config_minimal.parse_config_path is None
        assert qa_config_minimal.chunk_config_path is None

    def test_read_documents_and_upload(self, autorag_adapter, mock_storage_adapter, tmp_path) -> None:
        """문서를 읽고 QA를 생성하여 S3에 업로드한다."""
        test_file = tmp_path / "doc.txt"
        test_file.write_text("AI 에이전트 신뢰성 평가 가이드입니다.")
        qa_config_local = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=2,
            llm_config={"provider": "openai", "model": "gpt-4o-mini", "api_key": "test-key"},
            lang="ko",
        )

        fake_qa = [
            {"qid": "1", "query": "Q1?", "retrieval_gt": [[]], "generation_gt": ["A1"]},
            {"qid": "2", "query": "Q2?", "retrieval_gt": [[]], "generation_gt": ["A2"]},
        ]

        with patch.object(autorag_adapter, "_generate_qa_with_openai", return_value=fake_qa):
            result = autorag_adapter.create_qa_data(qa_config_local)

        mock_storage_adapter.upload.assert_called_once()
        assert isinstance(result, str)
        assert "qa.parquet" in result

    def test_no_documents_raises_error(self, autorag_adapter, qa_config) -> None:
        """문서 없음 → DataGenerationError."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter.create_qa_data(qa_config)
        assert exc_info.value.error_code == "NO_DOCUMENTS_FOUND"

    def test_qa_generation_failure_raises_error(self, autorag_adapter, tmp_path) -> None:
        """QA 생성이 빈 결과 → DataGenerationError."""
        test_file = tmp_path / "doc.txt"
        test_file.write_text("테스트 문서 내용입니다.")
        qa_config_local = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=2,
            llm_config={"provider": "openai", "model": "gpt-4o-mini", "api_key": "test-key"},
        )

        with patch.object(autorag_adapter, "_generate_qa_with_openai", return_value=[]):
            with pytest.raises(DataGenerationError) as exc_info:
                autorag_adapter.create_qa_data(qa_config_local)
            assert exc_info.value.error_code == "QA_GENERATION_EMPTY"

    def test_general_exception_raises_data_generation_error(self, autorag_adapter, tmp_path) -> None:
        """일반 예외 → DataGenerationError (QA_CREATION)."""
        test_file = tmp_path / "doc.txt"
        test_file.write_text("테스트 문서.")
        qa_config_local = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=1,
            llm_config={"api_key": "k"},
        )

        with patch.object(autorag_adapter, "_read_documents", side_effect=OSError("disk error")):
            with pytest.raises(DataGenerationError) as exc_info:
                autorag_adapter.create_qa_data(qa_config_local)
            assert "QA_CREATION" in exc_info.value.error_code

    def test_pipeline_order(self, autorag_adapter, mock_storage_adapter, tmp_path) -> None:
        """파이프라인 순서: 읽기 → 청킹 → QA 생성."""
        call_order = []
        original_read = autorag_adapter._read_documents
        original_chunk = autorag_adapter._chunk_texts
        test_file = tmp_path / "doc.txt"
        test_file.write_text("테스트 문서 내용입니다.")
        qa_config_local = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=1,
            llm_config={"api_key": "k"},
        )

        def mock_read(*a, **kw):
            call_order.append("read")
            return original_read(*a, **kw)

        def mock_chunk(*a, **kw):
            call_order.append("chunk")
            return original_chunk(*a, **kw)

        def mock_gen(*a, **kw):
            call_order.append("generate")
            return [{"qid": "1", "query": "Q?", "retrieval_gt": [[]], "generation_gt": ["A"]}]

        with (
            patch.object(autorag_adapter, "_read_documents", side_effect=mock_read),
            patch.object(autorag_adapter, "_chunk_texts", side_effect=mock_chunk),
            patch.object(autorag_adapter, "_generate_qa_with_openai", side_effect=mock_gen),
        ):
            autorag_adapter.create_qa_data(qa_config_local)

        assert call_order == ["read", "chunk", "generate"]


# ==============================================================================
# 노드 타입 매핑: 내부 "retrieval" → AutoRAG 호환 노드 타입
# ==============================================================================


class TestNodeConfigToDicts:
    """_node_config_to_dicts: retrieval 노드 → AutoRAG 호환 타입 분리 검증."""

    def test_non_retrieval_node_passes_through(self) -> None:
        """retrieval이 아닌 노드 타입은 그대로 전달된다."""
        from core.adapters.autorag_adapter import ModuleConfig, NodeConfig, StrategyConfig

        node = NodeConfig(
            node_type="passage_reranker",
            strategy=StrategyConfig(metrics=["retrieval_f1"]),
            modules=[ModuleConfig(module_type="rankgpt", parameters={})],
        )
        result = AutoRAGAdapter._node_config_to_dicts(node)
        assert len(result) == 1
        assert result[0]["node_type"] == "passage_reranker"

    def test_retrieval_bm25_maps_to_lexical(self) -> None:
        """bm25 모듈은 lexical_retrieval 노드로 매핑된다."""
        from core.adapters.autorag_adapter import ModuleConfig, NodeConfig, StrategyConfig

        node = NodeConfig(
            node_type="retrieval",
            strategy=StrategyConfig(metrics=["retrieval_f1"]),
            modules=[ModuleConfig(module_type="bm25", parameters={"top_k": 10})],
        )
        result = AutoRAGAdapter._node_config_to_dicts(node)
        assert len(result) == 1
        assert result[0]["node_type"] == "lexical_retrieval"
        assert result[0]["modules"][0]["module_type"] == "bm25"

    def test_retrieval_vectordb_maps_to_semantic(self) -> None:
        """vectordb 모듈은 semantic_retrieval 노드로 매핑된다."""
        from core.adapters.autorag_adapter import ModuleConfig, NodeConfig, StrategyConfig

        node = NodeConfig(
            node_type="retrieval",
            strategy=StrategyConfig(metrics=["retrieval_f1"]),
            modules=[ModuleConfig(module_type="vectordb", parameters={"top_k": 10})],
        )
        result = AutoRAGAdapter._node_config_to_dicts(node)
        assert len(result) == 1
        assert result[0]["node_type"] == "semantic_retrieval"

    def test_retrieval_hybrid_maps_to_hybrid(self) -> None:
        """hybrid_rrf, hybrid_cc 모듈은 hybrid_retrieval 노드로 매핑된다."""
        from core.adapters.autorag_adapter import ModuleConfig, NodeConfig, StrategyConfig

        node = NodeConfig(
            node_type="retrieval",
            strategy=StrategyConfig(metrics=["retrieval_f1"]),
            modules=[
                ModuleConfig(module_type="hybrid_rrf", parameters={"top_k": 10}),
                ModuleConfig(module_type="hybrid_cc", parameters={"top_k": 10}),
            ],
        )
        result = AutoRAGAdapter._node_config_to_dicts(node)
        assert len(result) == 1
        assert result[0]["node_type"] == "hybrid_retrieval"
        assert len(result[0]["modules"]) == 2

    def test_mixed_retrieval_splits_into_multiple_nodes(self) -> None:
        """bm25 + vectordb가 함께 있으면 lexical + semantic 2개 노드로 분리된다."""
        from core.adapters.autorag_adapter import ModuleConfig, NodeConfig, StrategyConfig

        node = NodeConfig(
            node_type="retrieval",
            strategy=StrategyConfig(metrics=["retrieval_f1"]),
            modules=[
                ModuleConfig(module_type="bm25", parameters={"top_k": 10}),
                ModuleConfig(module_type="vectordb", parameters={"top_k": 5}),
            ],
        )
        result = AutoRAGAdapter._node_config_to_dicts(node)
        assert len(result) == 2
        node_types = {r["node_type"] for r in result}
        assert node_types == {"lexical_retrieval", "semantic_retrieval"}

    def test_hybrid_retrieval_is_ordered_after_lexical_and_semantic(self) -> None:
        """hybrid는 lexical/semantic 뒤에 배치되어 prerequisite 결과를 받는다."""
        from core.adapters.autorag_adapter import ModuleConfig, NodeConfig, StrategyConfig

        node = NodeConfig(
            node_type="retrieval",
            strategy=StrategyConfig(metrics=["retrieval_f1"]),
            modules=[
                ModuleConfig(module_type="hybrid_rrf", parameters={"weight": 60}),
                ModuleConfig(module_type="vectordb", parameters={"top_k": 10}),
                ModuleConfig(module_type="bm25", parameters={"top_k": 10}),
            ],
        )
        result = AutoRAGAdapter._node_config_to_dicts(node)
        assert [entry["node_type"] for entry in result] == [
            "lexical_retrieval",
            "semantic_retrieval",
            "hybrid_retrieval",
        ]

    def test_strategy_and_top_k_preserved(self) -> None:
        """전략 설정과 top_k가 분리된 노드에도 보존된다."""
        from core.adapters.autorag_adapter import ModuleConfig, NodeConfig, StrategyConfig

        node = NodeConfig(
            node_type="retrieval",
            strategy=StrategyConfig(metrics=["retrieval_f1"], speed_threshold=5.0),
            modules=[ModuleConfig(module_type="bm25", parameters={})],
            top_k=20,
        )
        result = AutoRAGAdapter._node_config_to_dicts(node)
        assert result[0]["strategy"]["speed_threshold"] == 5.0
        assert result[0]["top_k"] == 20


# ==============================================================================
# Task 8: AutoRAG 어댑터 메트릭 상수/로직 제거 검증
# ==============================================================================


class TestAutoRAGAdapterMetricCleanup:
    """Task 8: _RETRIEVAL_METRICS, _GENERATION_METRICS, _classify_metric_area 제거 검증."""

    def test_no_retrieval_metrics_attr(self) -> None:
        """AutoRAGAdapter에 _RETRIEVAL_METRICS 클래스 속성이 없다."""
        assert not hasattr(AutoRAGAdapter, "_RETRIEVAL_METRICS")

    def test_no_generation_metrics_attr(self) -> None:
        """AutoRAGAdapter에 _GENERATION_METRICS 클래스 속성이 없다."""
        assert not hasattr(AutoRAGAdapter, "_GENERATION_METRICS")

    def test_no_classify_metric_area_method(self) -> None:
        """AutoRAGAdapter에 _classify_metric_area 메서드가 없다."""
        assert not hasattr(AutoRAGAdapter, "_classify_metric_area")

    def test_extract_weak_points_processes_all_metrics(self) -> None:
        """_extract_weak_points()가 모든 메트릭을 대상으로 WeakPoint를 추출한다."""
        from unittest.mock import create_autospec

        mock_storage = create_autospec(StorageAdapter, instance=True)
        adapter = AutoRAGAdapter(storage_adapter=mock_storage)

        metrics = {"faithfulness": 0.3, "bleu": 0.2, "context_precision": 0.5}
        weak_points = adapter._extract_weak_points(metrics, 0.7)

        # 3개 모두 임계값 미만이므로 3개의 WeakPoint
        assert len(weak_points) == 3
        metric_names = {wp.metric_name for wp in weak_points}
        assert metric_names == {"faithfulness", "bleu", "context_precision"}

    def test_extract_weak_points_uses_metric_name_as_area(self) -> None:
        """_extract_weak_points()가 area에 메트릭 이름 자체를 사용한다."""
        from unittest.mock import create_autospec

        mock_storage = create_autospec(StorageAdapter, instance=True)
        adapter = AutoRAGAdapter(storage_adapter=mock_storage)

        metrics = {"faithfulness": 0.3, "bleu": 0.2}
        weak_points = adapter._extract_weak_points(metrics, 0.7)

        areas = {wp.area for wp in weak_points}
        # "retrieval"/"generation" 분류가 아닌 메트릭 이름 자체
        assert "faithfulness" in areas
        assert "bleu" in areas
        assert "retrieval" not in areas
        assert "generation" not in areas
