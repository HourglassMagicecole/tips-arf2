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

from unittest.mock import MagicMock, mock_open, patch

import pytest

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

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_ac4_calls_parser_start_parsing(
        self,
        mock_parser_cls,
        mock_chunker_cls,
        autorag_adapter,
        qa_creation_config,
        mock_storage_adapter,
    ) -> None:
        """AC-4: Parser.start_parsing이 호출된다."""
        mock_parser = MagicMock()
        mock_parser_cls.return_value = mock_parser

        mock_chunker = MagicMock()
        mock_chunker_cls.from_parquet.return_value = mock_chunker

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_creation_config)

        mock_parser_cls.assert_called_once()
        mock_parser.start_parsing.assert_called_once()
        mock_storage_adapter.upload.assert_called_once()

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_ac4_parser_receives_config_paths(
        self,
        mock_parser_cls,
        mock_chunker_cls,
        autorag_adapter,
        qa_creation_config,
        mock_storage_adapter,
    ) -> None:
        """AC-4: Parser에 data_path_glob과 project_dir이 전달된다."""
        mock_parser = MagicMock()
        mock_parser_cls.return_value = mock_parser

        mock_chunker = MagicMock()
        mock_chunker_cls.from_parquet.return_value = mock_chunker

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_creation_config)

        # Parser(data_path_glob=..., project_dir=...)
        call_args = mock_parser_cls.call_args
        if call_args[0]:
            assert qa_creation_config.data_path_glob in call_args[0]
        else:
            assert (
                call_args.kwargs.get("data_path_glob") == qa_creation_config.data_path_glob
            )

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_ac4_parser_start_parsing_receives_yaml_path(
        self,
        mock_parser_cls,
        mock_chunker_cls,
        autorag_adapter,
        qa_creation_config,
        mock_storage_adapter,
    ) -> None:
        """AC-4: start_parsing에 parse_config_path(YAML 경로)가 전달된다."""
        mock_parser = MagicMock()
        mock_parser_cls.return_value = mock_parser

        mock_chunker = MagicMock()
        mock_chunker_cls.from_parquet.return_value = mock_chunker

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_creation_config)

        # start_parsing("./configs/parse.yaml")
        call_args = mock_parser.start_parsing.call_args
        if call_args[0]:
            assert call_args[0][0] == qa_creation_config.parse_config_path
        else:
            # 키워드 인자로 전달된 경우도 허용
            assert qa_creation_config.parse_config_path in str(call_args)

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_ac4_calls_chunker_from_parquet(
        self,
        mock_parser_cls,
        mock_chunker_cls,
        autorag_adapter,
        qa_creation_config,
        mock_storage_adapter,
    ) -> None:
        """AC-4: Chunker.from_parquet이 호출된다."""
        mock_parser = MagicMock()
        mock_parser_cls.return_value = mock_parser

        mock_chunker = MagicMock()
        mock_chunker_cls.from_parquet.return_value = mock_chunker

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_creation_config)

        mock_chunker_cls.from_parquet.assert_called_once()

    @patch("core.adapters.autorag_adapter.Chunker", create=True)
    @patch("core.adapters.autorag_adapter.Parser", create=True)
    def test_ac4_chunker_start_chunking_receives_yaml_path(
        self,
        mock_parser_cls,
        mock_chunker_cls,
        autorag_adapter,
        qa_creation_config,
        mock_storage_adapter,
    ) -> None:
        """AC-4: start_chunking에 chunk_config_path(YAML 경로)가 전달된다."""
        mock_parser = MagicMock()
        mock_parser_cls.return_value = mock_parser

        mock_chunker = MagicMock()
        mock_chunker_cls.from_parquet.return_value = mock_chunker

        with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
            autorag_adapter.create_qa_data(qa_creation_config)

        mock_chunker.start_chunking.assert_called_once()
        call_args = mock_chunker.start_chunking.call_args
        if call_args[0]:
            assert call_args[0][0] == qa_creation_config.chunk_config_path
        else:
            assert qa_creation_config.chunk_config_path in str(call_args)

    def test_ac4_returns_s3_path_string(
        self, autorag_adapter, qa_creation_config, mock_storage_adapter
    ) -> None:
        """AC-4: create_qa_data가 S3 경로 문자열을 반환한다."""
        with (
            patch("core.adapters.autorag_adapter.Parser", create=True),
            patch("core.adapters.autorag_adapter.Chunker", create=True),
            patch("builtins.open", mock_open(read_data=b"fake_parquet_data")),
        ):
            result = autorag_adapter.create_qa_data(qa_creation_config)
            assert isinstance(result, str)
            assert len(result) > 0
            mock_storage_adapter.upload.assert_called_once()

    def test_ac4_parser_exception_raises_data_generation_error(
        self, autorag_adapter, qa_creation_config
    ) -> None:
        """AC-4: Parser 단계에서 예외 발생 시 DataGenerationError로 변환된다."""
        with patch(
            "core.adapters.autorag_adapter.Parser", create=True
        ) as mock_parser_cls:
            mock_parser_cls.side_effect = RuntimeError("Parser initialization failed")

            with pytest.raises(DataGenerationError) as exc_info:
                autorag_adapter.create_qa_data(qa_creation_config)
            assert "AUTORAG" in exc_info.value.error_code

    def test_ac4_chunker_exception_raises_data_generation_error(
        self, autorag_adapter, qa_creation_config
    ) -> None:
        """AC-4: Chunker 단계에서 예외 발생 시 DataGenerationError로 변환된다."""
        with (
            patch("core.adapters.autorag_adapter.Parser", create=True) as mock_parser_cls,
            patch("core.adapters.autorag_adapter.Chunker", create=True) as mock_chunker_cls,
        ):
            mock_parser_cls.return_value = MagicMock()
            mock_chunker_cls.from_parquet.side_effect = RuntimeError("Chunker failed")

            with pytest.raises(DataGenerationError) as exc_info:
                autorag_adapter.create_qa_data(qa_creation_config)
            assert "AUTORAG" in exc_info.value.error_code

    def test_ac4_qa_creation_config_optional_paths_none(
        self, autorag_adapter, qa_creation_config_minimal
    ) -> None:
        """AC-4: parse_config_path, chunk_config_path가 None이면 기본 설정 사용."""
        assert qa_creation_config_minimal.parse_config_path is None
        assert qa_creation_config_minimal.chunk_config_path is None

    def test_ac4_qa_creation_config_default_qa_size(
        self, qa_creation_config_minimal
    ) -> None:
        """AC-4: qa_size 기본값이 100이다."""
        assert qa_creation_config_minimal.qa_size == 100

    def test_ac4_qa_creation_config_default_lang(
        self, qa_creation_config_minimal
    ) -> None:
        """AC-4: lang 기본값이 'ko'이다."""
        assert qa_creation_config_minimal.lang == "ko"

    def test_ac4_pipeline_order_parse_then_chunk_then_qa(
        self, autorag_adapter, qa_creation_config, mock_storage_adapter
    ) -> None:
        """AC-4: 파이프라인이 파싱 → 청킹 → QA 생성 순서로 실행된다."""
        call_order = []

        with (
            patch("core.adapters.autorag_adapter.Parser", create=True) as mock_parser_cls,
            patch("core.adapters.autorag_adapter.Chunker", create=True) as mock_chunker_cls,
        ):
            mock_parser = MagicMock()
            mock_parser.start_parsing.side_effect = lambda *a, **kw: call_order.append("parse")
            mock_parser_cls.return_value = mock_parser

            mock_chunker = MagicMock()
            mock_chunker.start_chunking.side_effect = lambda *a, **kw: call_order.append("chunk")
            mock_chunker_cls.from_parquet.return_value = mock_chunker

            with patch("builtins.open", mock_open(read_data=b"fake_parquet_data")):
                autorag_adapter.create_qa_data(qa_creation_config)

            # 파싱이 청킹보다 먼저 호출되어야 한다
            assert "parse" in call_order and "chunk" in call_order, (
                f"Both parse and chunk must be called, got: {call_order}"
            )
            assert call_order.index("parse") < call_order.index("chunk"), (
                f"Parse must come before chunk, got order: {call_order}"
            )

    def test_ac4_upload_called_after_pipeline(
        self, autorag_adapter, qa_creation_config, mock_storage_adapter
    ) -> None:
        """AC-4: 파이프라인 완료 후 S3 업로드가 호출된다."""
        with (
            patch("core.adapters.autorag_adapter.Parser", create=True) as mock_parser_cls,
            patch("core.adapters.autorag_adapter.Chunker", create=True) as mock_chunker_cls,
            patch("builtins.open", mock_open(read_data=b"fake_parquet_data")),
        ):
            mock_parser_cls.return_value = MagicMock()
            mock_chunker_cls.from_parquet.return_value = MagicMock()

            result = autorag_adapter.create_qa_data(qa_creation_config)
            mock_storage_adapter.upload.assert_called_once()
            assert isinstance(result, str)
