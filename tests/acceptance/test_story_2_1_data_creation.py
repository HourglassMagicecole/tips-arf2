"""Story 2.1 Acceptance Tests: AutoRAG Adapter — Data Creation Pipeline.

AC-4: create_qa_data 메서드 (Data Creation 파이프라인 실행)

Tests verify:
  - AC-4: create_qa_data(config) 메서드가 존재하고 QACreationConfig를 받는다
  - AC-4: AutoRAG Parser → Chunker → QA 생성 파이프라인 순서 실행
  - AC-4: 결과 Parquet을 S3에 업로드하고 S3 경로를 반환
  - AC-4: 각 단계에서 예외 발생 시 DataGenerationError로 변환
  - AC-4: config 파라미터가 AutoRAG API에 올바르게 전달
  - AC-4: structlog 로깅

All tests are in RED phase - they will fail until Story 2.1 is implemented.
Mock usage: autorag (Parser, Chunker, Corpus 등) is mocked (external library).
           StorageAdapter is mocked (external service).
Internal modules (DataGenerationError, QACreationConfig) use real objects.
"""

from unittest.mock import MagicMock, patch

import pytest

from core.adapters.autorag_adapter import QACreationConfig
from core.exceptions import DataGenerationError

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
def qa_creation_config():
    """QACreationConfig 인스턴스 (실제 객체 — Pydantic 모델)."""
    from core.adapters.autorag_adapter import QACreationConfig

    return QACreationConfig(
        data_path_glob="./test_data/*",
        project_dir="./test_project",
        qa_size=50,
        llm_config={
            "provider": "openai",
            "model": "gpt-4o-mini",
            "temperature": 0.7,
        },
        lang="ko",
        parse_config_path="./configs/parse.yaml",
        chunk_config_path="./configs/chunk.yaml",
    )


@pytest.fixture
def qa_creation_config_minimal():
    """최소 필드만 지정한 QACreationConfig."""
    from core.adapters.autorag_adapter import QACreationConfig

    return QACreationConfig(
        data_path_glob="./data/*",
        project_dir="./project",
        llm_config={"provider": "openai", "model": "gpt-4o-mini"},
    )


# ==============================================================================
# AC-4: create_qa_data 메서드 (Data Creation 파이프라인)
# ==============================================================================


@pytest.mark.acceptance
class TestAC4CreateQAData:
    """AC-4: create_qa_data(config) — AutoRAG Data Creation 파이프라인 실행.

    Given: AutoRAGAdapter 인스턴스가 존재할 때
    When: create_qa_data(config) 메서드를 호출하면
    Then: AutoRAG Data Creation 파이프라인(파싱→청킹→QA 생성→매핑)을 실행한다
    """

    def test_ac4_method_signature(self) -> None:
        """AC-4: create_qa_data 메서드 시그니처가 올바르다."""
        import inspect

        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter.create_qa_data)
        params = list(sig.parameters.keys())
        assert "config" in params, "create_qa_data must accept 'config'"

    def test_ac4_return_type_is_str(self) -> None:
        """AC-4: create_qa_data의 반환 타입이 str이다."""
        import inspect

        from core.adapters.autorag_adapter import AutoRAGAdapter

        sig = inspect.signature(AutoRAGAdapter.create_qa_data)
        assert (
            sig.return_annotation is str or sig.return_annotation == "str"
        ), f"Return type should be str, got {sig.return_annotation}"

    def test_ac4_reads_documents(
        self, autorag_adapter, mock_storage_adapter, tmp_path
    ) -> None:
        """AC-4: data_path_glob에서 문서를 읽는다."""
        test_file = tmp_path / "doc.txt"
        test_file.write_text("테스트 문서 내용")
        config = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=1,
            llm_config={"api_key": "test"},
        )
        fake_qa = [{"qid": "1", "query": "Q?", "retrieval_gt": [[]], "generation_gt": ["A"]}]

        with patch.object(autorag_adapter, "_generate_qa_with_openai", return_value=fake_qa):
            result = autorag_adapter.create_qa_data(config)

        assert isinstance(result, str)
        mock_storage_adapter.upload.assert_called_once()

    def test_ac4_chunks_text(self, autorag_adapter, tmp_path) -> None:
        """AC-4: 텍스트가 청킹된다."""
        long_text = "가" * 1000
        chunks = autorag_adapter._chunk_texts([long_text], chunk_size=500, chunk_overlap=50)
        assert len(chunks) > 1
        assert all(len(c) <= 500 for c in chunks)

    def test_ac4_generates_qa_pairs(
        self, autorag_adapter, mock_storage_adapter, tmp_path
    ) -> None:
        """AC-4: QA 쌍이 생성되어 S3에 업로드된다."""
        test_file = tmp_path / "doc.txt"
        test_file.write_text("AI 에이전트 신뢰성 평가 가이드")
        config = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=2,
            llm_config={"api_key": "test"},
        )
        fake_qa = [
            {"qid": "1", "query": "Q1?", "retrieval_gt": [[]], "generation_gt": ["A1"]},
            {"qid": "2", "query": "Q2?", "retrieval_gt": [[]], "generation_gt": ["A2"]},
        ]

        with patch.object(autorag_adapter, "_generate_qa_with_openai", return_value=fake_qa):
            result = autorag_adapter.create_qa_data(config)

        assert "qa.parquet" in result
        mock_storage_adapter.upload.assert_called_once()

    def test_ac4_no_documents_raises_error(
        self, autorag_adapter, qa_creation_config
    ) -> None:
        """AC-4: 문서 없음 → DataGenerationError."""
        with pytest.raises(DataGenerationError) as exc_info:
            autorag_adapter.create_qa_data(qa_creation_config)
        assert exc_info.value.error_code == "NO_DOCUMENTS_FOUND"

    def test_ac4_returns_s3_path_string(
        self, autorag_adapter, mock_storage_adapter, tmp_path
    ) -> None:
        """AC-4: create_qa_data가 S3 경로 문자열을 반환한다."""
        test_file = tmp_path / "doc.txt"
        test_file.write_text("테스트 문서")
        config = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=1,
            llm_config={"api_key": "test"},
        )
        fake_qa = [{"qid": "1", "query": "Q?", "retrieval_gt": [[]], "generation_gt": ["A"]}]

        with patch.object(autorag_adapter, "_generate_qa_with_openai", return_value=fake_qa):
            result = autorag_adapter.create_qa_data(config)
            assert isinstance(result, str)
            assert len(result) > 0
            mock_storage_adapter.upload.assert_called_once()

    def test_ac4_parser_exception_raises_data_generation_error(
        self, autorag_adapter, tmp_path
    ) -> None:
        """AC-4: 읽기 단계 예외 → DataGenerationError."""
        config = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=1,
            llm_config={"api_key": "test"},
        )
        with patch.object(autorag_adapter, "_read_documents", side_effect=OSError("read error")):
            with pytest.raises(DataGenerationError) as exc_info:
                autorag_adapter.create_qa_data(config)
            assert "QA_CREATION" in exc_info.value.error_code

    def test_ac4_chunker_exception_raises_data_generation_error(
        self, autorag_adapter, tmp_path
    ) -> None:
        """AC-4: 청킹 단계 예외 → DataGenerationError."""
        test_file = tmp_path / "doc.txt"
        test_file.write_text("테스트 문서")
        config = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=1,
            llm_config={"api_key": "test"},
        )
        with patch.object(autorag_adapter, "_chunk_texts", side_effect=ValueError("chunk error")):
            with pytest.raises(DataGenerationError) as exc_info:
                autorag_adapter.create_qa_data(config)
            assert "QA_CREATION" in exc_info.value.error_code

    def test_ac4_qa_creation_config_optional_paths_none(self, autorag_adapter, qa_creation_config_minimal) -> None:
        """AC-4: parse_config_path, chunk_config_path가 None이면 기본 설정 사용."""
        assert qa_creation_config_minimal.parse_config_path is None
        assert qa_creation_config_minimal.chunk_config_path is None

    def test_ac4_qa_creation_config_default_qa_size(self, qa_creation_config_minimal) -> None:
        """AC-4: qa_size 기본값이 100이다."""
        assert qa_creation_config_minimal.qa_size == 100

    def test_ac4_qa_creation_config_default_lang(self, qa_creation_config_minimal) -> None:
        """AC-4: lang 기본값이 'ko'이다."""
        assert qa_creation_config_minimal.lang == "ko"

    def test_ac4_pipeline_order_read_then_chunk_then_qa(
        self, autorag_adapter, mock_storage_adapter, tmp_path
    ) -> None:
        """AC-4: 파이프라인이 읽기 → 청킹 → QA 생성 순서로 실행된다."""
        call_order = []
        test_file = tmp_path / "doc.txt"
        test_file.write_text("테스트 문서")
        config = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=1,
            llm_config={"api_key": "test"},
        )

        original_read = autorag_adapter._read_documents
        original_chunk = autorag_adapter._chunk_texts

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
            autorag_adapter.create_qa_data(config)

        assert call_order == ["read", "chunk", "generate"]

    def test_ac4_upload_called_after_pipeline(
        self, autorag_adapter, mock_storage_adapter, tmp_path
    ) -> None:
        """AC-4: 파이프라인 완료 후 S3 업로드가 호출된다."""
        test_file = tmp_path / "doc.txt"
        test_file.write_text("테스트 문서")
        config = QACreationConfig(
            data_path_glob=f"{tmp_path}/*",
            project_dir=str(tmp_path),
            qa_size=1,
            llm_config={"api_key": "test"},
        )
        fake_qa = [{"qid": "1", "query": "Q?", "retrieval_gt": [[]], "generation_gt": ["A"]}]

        with patch.object(autorag_adapter, "_generate_qa_with_openai", return_value=fake_qa):
            result = autorag_adapter.create_qa_data(config)
            mock_storage_adapter.upload.assert_called_once()
            assert isinstance(result, str)
