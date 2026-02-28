"""AutoRAGAdapter 단위 테스트.

AutoRAGAdapter 기본 구조, testcases_to_parquet, parquet_to_testcases,
create_qa_data 메서드, 예외 처리를 검증한다.

Mock 사용 범위:
    - 허용: autorag (외부 라이브러리), StorageAdapter (외부 서비스), pandas Parquet I/O (부분)
    - 금지: TestCase, DataGenerationError 등 내부 모듈 (실제 객체 사용)
"""

import io
from unittest.mock import MagicMock, mock_open, patch
from uuid import UUID, uuid4

import pandas as pd
import pytest

from core.adapters.autorag_adapter import AutoRAGAdapter, QACreationConfig, _to_python_list
from core.adapters.storage_adapter import StorageAdapter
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
        result = autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        assert result == "datasets/test/qa.parquet"

    def test_calls_storage_upload(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """StorageAdapter.upload가 호출된다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        mock_storage_adapter.upload.assert_called_once()

    def test_upload_uses_default_bucket(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """upload에 default_bucket이 전달된다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        call_args = mock_storage_adapter.upload.call_args
        assert call_args[0][0] == "test-bucket"

    def test_correct_columns(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """Parquet에 qid, query, retrieval_gt, generation_gt 컬럼이 존재한다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        assert set(df.columns) == {"qid", "query", "retrieval_gt", "generation_gt"}

    def test_qid_mapping(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """TestCase.id → qid (str 변환)."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        for i, tc in enumerate(sample_test_cases):
            assert df.iloc[i]["qid"] == str(tc.id)

    def test_retrieval_gt_2d_list(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """retrieval_gt가 2D 리스트로 래핑된다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
        data = mock_storage_adapter.upload.call_args[0][2]
        df = pd.read_parquet(io.BytesIO(data))
        row0_gt = _to_python_list(df.iloc[0]["retrieval_gt"])
        assert isinstance(row0_gt, list)
        assert isinstance(row0_gt[0], list)
        assert row0_gt[0] == ["doc_1", "doc_2"]

    def test_generation_gt_list(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """generation_gt가 리스트로 래핑된다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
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

    def test_upload_failure_raises_error(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """S3 업로드 실패 시 DataGenerationError가 발생한다."""
        from core.exceptions import StorageError

        mock_storage_adapter.upload.side_effect = StorageError(
            message="Upload failed",
            error_code="STORAGE_UPLOAD_FAILED",
            details={"original_error": "conn error"},
        )
        with pytest.raises(DataGenerationError):
            autorag_adapter.testcases_to_parquet(
                sample_test_cases, "datasets/test/qa.parquet"
            )

    def test_row_count_matches(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """DataFrame 행 수가 입력 TestCase 수와 일치한다."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/test/qa.parquet"
        )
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

    def test_returns_list_of_testcases(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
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

    def test_non_uuid_qid_generates_new_uuid(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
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

    def test_retrieval_gt_flattened(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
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

    def test_generation_gt_first_element(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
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

    def test_generation_gt_multiple_values_uses_first(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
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
        """기본 test_type은 TestType.TESTING."""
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
        assert result[0].test_type == TestType.TESTING

    def test_default_validation_status(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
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

    def test_download_uses_default_bucket(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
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

    def test_download_failure_raises_error(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """S3 다운로드 실패 시 DataGenerationError."""
        from core.exceptions import StorageError

        mock_storage_adapter.download.side_effect = StorageError(
            message="Download failed",
            error_code="STORAGE_DOWNLOAD_FAILED",
            details={"original_error": "not found"},
        )
        with pytest.raises(DataGenerationError):
            autorag_adapter.parquet_to_testcases("test/qa.parquet")

    def test_missing_columns_raises_error(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
        """필수 컬럼 누락 시 DataGenerationError."""
        df = pd.DataFrame({"qid": ["id1"], "query": ["질문"]})
        mock_storage_adapter.download.return_value = self._make_parquet_bytes(df)
        with pytest.raises(DataGenerationError):
            autorag_adapter.parquet_to_testcases("test/invalid.parquet")

    def test_roundtrip(
        self, autorag_adapter, sample_test_cases, mock_storage_adapter
    ) -> None:
        """testcases_to_parquet → parquet_to_testcases 라운드트립."""
        autorag_adapter.testcases_to_parquet(
            sample_test_cases, "datasets/rt/qa.parquet"
        )
        parquet_bytes = mock_storage_adapter.upload.call_args[0][2]
        mock_storage_adapter.download.return_value = parquet_bytes

        result = autorag_adapter.parquet_to_testcases("datasets/rt/qa.parquet")

        assert len(result) == len(sample_test_cases)
        for orig, conv in zip(sample_test_cases, result, strict=True):
            assert conv.id == orig.id
            assert conv.input.query == orig.input.query
            assert conv.expected_output.response == orig.expected_output.response
            assert conv.expected_output.retrieval_gt == orig.expected_output.retrieval_gt

    def test_ac6_fixture_verification(
        self, autorag_adapter, mock_storage_adapter
    ) -> None:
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

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_parser_called(
        self, mock_parser_cls, mock_chunker_cls, autorag_adapter, qa_config, mock_storage_adapter
    ) -> None:
        """Parser가 호출된다."""
        mock_parser = MagicMock()
        mock_parser_cls.return_value = mock_parser
        mock_chunker_cls.from_parquet.return_value = MagicMock()

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            result = autorag_adapter.create_qa_data(qa_config)

        mock_parser_cls.assert_called_once()
        mock_parser.start_parsing.assert_called_once()
        mock_storage_adapter.upload.assert_called_once()
        assert isinstance(result, str)

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_parser_receives_config(
        self, mock_parser_cls, mock_chunker_cls, autorag_adapter, qa_config, mock_storage_adapter
    ) -> None:
        """Parser에 data_path_glob과 project_dir이 전달된다."""
        mock_parser = MagicMock()
        mock_parser_cls.return_value = mock_parser
        mock_chunker_cls.from_parquet.return_value = MagicMock()

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_config)

        call_kwargs = mock_parser_cls.call_args
        if call_kwargs[0]:
            assert qa_config.data_path_glob in call_kwargs[0]
        else:
            assert call_kwargs.kwargs.get("data_path_glob") == qa_config.data_path_glob

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_start_parsing_receives_yaml(
        self, mock_parser_cls, mock_chunker_cls, autorag_adapter, qa_config, mock_storage_adapter
    ) -> None:
        """start_parsing에 parse_config_path가 전달된다."""
        mock_parser = MagicMock()
        mock_parser_cls.return_value = mock_parser
        mock_chunker_cls.from_parquet.return_value = MagicMock()

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_config)

        call_args = mock_parser.start_parsing.call_args
        assert call_args[0][0] == qa_config.parse_config_path

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_chunker_from_parquet_called(
        self, mock_parser_cls, mock_chunker_cls, autorag_adapter, qa_config, mock_storage_adapter
    ) -> None:
        """Chunker.from_parquet이 호출된다."""
        mock_parser_cls.return_value = MagicMock()
        mock_chunker_cls.from_parquet.return_value = MagicMock()

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_config)

        mock_chunker_cls.from_parquet.assert_called_once()

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_start_chunking_receives_yaml(
        self, mock_parser_cls, mock_chunker_cls, autorag_adapter, qa_config, mock_storage_adapter
    ) -> None:
        """start_chunking에 chunk_config_path가 전달된다."""
        mock_parser_cls.return_value = MagicMock()
        mock_chunker = MagicMock()
        mock_chunker_cls.from_parquet.return_value = mock_chunker

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_config)

        mock_chunker.start_chunking.assert_called_once()
        call_args = mock_chunker.start_chunking.call_args
        assert call_args[0][0] == qa_config.chunk_config_path

    def test_parser_exception_raises_data_generation_error(
        self, autorag_adapter, qa_config
    ) -> None:
        """Parser 예외 → DataGenerationError."""
        with patch(
            "core.adapters.autorag_adapter.Parser", create=True
        ) as mock_parser_cls:
            mock_parser_cls.side_effect = RuntimeError("Parser init failed")
            with pytest.raises(DataGenerationError) as exc_info:
                autorag_adapter.create_qa_data(qa_config)
            assert "AUTORAG" in exc_info.value.error_code

    def test_chunker_exception_raises_data_generation_error(
        self, autorag_adapter, qa_config
    ) -> None:
        """Chunker 예외 → DataGenerationError."""
        with (
            patch("core.adapters.autorag_adapter.Parser", create=True) as mock_parser_cls,
            patch("core.adapters.autorag_adapter.Chunker", create=True) as mock_chunker_cls,
        ):
            mock_parser_cls.return_value = MagicMock()
            mock_chunker_cls.from_parquet.side_effect = RuntimeError("Chunker failed")
            with pytest.raises(DataGenerationError) as exc_info:
                autorag_adapter.create_qa_data(qa_config)
            assert "AUTORAG" in exc_info.value.error_code

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_pipeline_order(
        self, mock_parser_cls, mock_chunker_cls, autorag_adapter, qa_config, mock_storage_adapter
    ) -> None:
        """파이프라인 순서: 파싱 → 청킹."""
        call_order = []

        mock_parser = MagicMock()
        mock_parser.start_parsing.side_effect = lambda *a, **kw: call_order.append("parse")
        mock_parser_cls.return_value = mock_parser

        mock_chunker = MagicMock()
        mock_chunker.start_chunking.side_effect = lambda *a, **kw: call_order.append("chunk")
        mock_chunker_cls.from_parquet.return_value = mock_chunker

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_config)

        assert "parse" in call_order and "chunk" in call_order
        assert call_order.index("parse") < call_order.index("chunk")
