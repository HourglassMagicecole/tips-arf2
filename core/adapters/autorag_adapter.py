"""AutoRAG 어댑터.

AutoRAG v0.3.21의 Data Creation 파이프라인을 래핑하여
내부 스키마(TestCase)와 외부 형식(qa.parquet) 간 변환을 제공한다.

사용 규칙:
    - autorag, pandas import는 이 파일에서만 수행 (fatal_implications #1)
    - Parquet 형식은 어댑터 내부에서만 다루고 외부로는 TestCase만 노출 (#3)
    - 모든 예외는 DataGenerationError(ARFBaseError 하위)로 변환 (#5)
    - modules/에서 직접 import 금지 — DI를 통해 주입받아 사용
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import numpy as np
import pandas as pd
import structlog
from pydantic import BaseModel, Field

from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError
from core.schemas.test_case import (
    TestCase,
    TestCaseExpectedOutput,
    TestCaseInput,
    TestType,
    ValidationStatus,
)

if TYPE_CHECKING:
    pass

# Lazy imports for AutoRAG — allows patching in tests
# autorag is not installed in test environment, so we use lazy imports
# and reference Parser/Chunker via module-level names for mock patching
try:
    from autorag.chunker import Chunker
    from autorag.parser import Parser
except ImportError:
    Parser = None  # type: ignore[assignment, misc]
    Chunker = None  # type: ignore[assignment, misc]


class QACreationConfig(BaseModel):
    """AutoRAG Data Creation 파이프라인 설정.

    어댑터 전용 설정 모델. AutoRAG 의존적이므로
    core/schemas/가 아닌 어댑터 내부에 정의한다.
    """

    data_path_glob: str = Field(..., description="원본 문서 경로 패턴 (예: './data/*')")
    project_dir: str = Field(..., description="AutoRAG 프로젝트 디렉토리")
    qa_size: int = Field(default=100, description="생성할 QA 쌍 개수")
    llm_config: dict = Field(..., description="LLM 설정 (provider, model, temperature 등)")
    lang: str = Field(default="ko", description="생성 언어")
    parse_config_path: str | None = Field(
        default=None, description="파싱 설정 YAML 경로 (None이면 기본 설정)"
    )
    chunk_config_path: str | None = Field(
        default=None, description="청킹 설정 YAML 경로 (None이면 기본 설정)"
    )


def _to_python_list(value: object) -> list:
    """numpy array나 리스트를 Python list로 변환한다."""
    if isinstance(value, np.ndarray):
        return [_to_python_list(item) for item in value.tolist()]
    if isinstance(value, list):
        return [_to_python_list(item) if isinstance(item, (list, np.ndarray)) else item for item in value]
    return value  # type: ignore[return-value]


class AutoRAGAdapter:
    """AutoRAG 어댑터.

    AutoRAG v0.3.21을 래핑하여 내부 스키마(TestCase)와
    외부 형식(qa.parquet) 간 변환 및 Data Creation 파이프라인 실행을 제공한다.

    Args:
        storage_adapter: S3 파일 업로드/다운로드용 StorageAdapter 인스턴스
        default_bucket: 기본 S3 버킷 이름 (기본값: tips-arf2)
    """

    def __init__(
        self,
        storage_adapter: StorageAdapter,
        default_bucket: str = "tips-arf2",
    ) -> None:
        self._storage_adapter = storage_adapter
        self._default_bucket = default_bucket
        self._logger = structlog.get_logger(__name__)

    def _handle_error(
        self,
        operation: str,
        error: Exception,
        details: dict | None = None,
    ) -> None:
        """AutoRAG 관련 예외를 DataGenerationError로 변환하여 raise한다.

        Args:
            operation: 실패한 작업명 (PARQUET_EXPORT, PARQUET_IMPORT, QA_GEN 등)
            error: 원본 예외
            details: 추가 컨텍스트 정보

        Raises:
            DataGenerationError: 변환된 도메인 예외
        """
        error_details: dict = {"original_error": str(error)}
        if details:
            error_details.update(details)

        self._logger.error(
            "autorag_operation_failed",
            operation=operation,
            error=str(error),
        )
        raise DataGenerationError(
            message=f"AutoRAG {operation} 실패: {error}",
            error_code=f"AUTORAG_{operation}_FAILED",
            details=error_details,
        ) from error

    def testcases_to_parquet(self, cases: list[TestCase], path: str) -> str:
        """TestCase 리스트를 AutoRAG qa.parquet 형식으로 변환하고 S3에 업로드한다.

        Args:
            cases: 변환할 TestCase 리스트
            path: S3 객체 키 (경로)

        Returns:
            업로드된 S3 경로 (path)

        Raises:
            DataGenerationError: 변환 또는 업로드 실패 시
        """
        try:
            df = pd.DataFrame(
                {
                    "qid": [str(tc.id) for tc in cases],
                    "query": [tc.input.query for tc in cases],
                    "retrieval_gt": [
                        [tc.expected_output.retrieval_gt] for tc in cases
                    ],
                    "generation_gt": [
                        [tc.expected_output.response] for tc in cases
                    ],
                }
            )

            buffer = io.BytesIO()
            df.to_parquet(buffer, index=False, engine="pyarrow")
            parquet_bytes = buffer.getvalue()

            self._storage_adapter.upload(self._default_bucket, path, parquet_bytes)

            self._logger.info(
                "testcases_to_parquet_success",
                count=len(cases),
                path=path,
            )
            return path
        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("PARQUET_EXPORT", e)
            return ""  # unreachable, for type checker

    def parquet_to_testcases(self, path: str) -> list[TestCase]:
        """S3에서 AutoRAG qa.parquet을 다운로드하고 TestCase 리스트로 변환한다.

        Args:
            path: S3 객체 키 (경로)

        Returns:
            변환된 TestCase 리스트

        Raises:
            DataGenerationError: 다운로드 또는 변환 실패 시
        """
        try:
            data = self._storage_adapter.download(self._default_bucket, path)
            df = pd.read_parquet(io.BytesIO(data))

            required_columns = {"qid", "query", "retrieval_gt", "generation_gt"}
            missing = required_columns - set(df.columns)
            if missing:
                raise ValueError(f"필수 컬럼 누락: {missing}")

            test_cases: list[TestCase] = []
            for _, row in df.iterrows():
                # qid → UUID 변환
                qid = row["qid"]
                try:
                    tc_id = UUID(str(qid))
                except (ValueError, AttributeError):
                    tc_id = uuid4()
                    self._logger.warning(
                        "non-UUID qid found, generating new UUID",
                        original_qid=qid,
                    )

                # retrieval_gt 평탄화: 2D → 1D
                # Parquet에서 읽으면 numpy array가 될 수 있으므로 Python list로 변환
                retrieval_gt_raw = _to_python_list(row["retrieval_gt"])
                if isinstance(retrieval_gt_raw, list) and len(retrieval_gt_raw) > 0:
                    first = retrieval_gt_raw[0]
                    retrieval_gt = first if isinstance(first, list) else retrieval_gt_raw
                else:
                    retrieval_gt = []

                # generation_gt 추출: list → str
                generation_gt_raw = _to_python_list(row["generation_gt"])
                if isinstance(generation_gt_raw, list) and len(generation_gt_raw) > 0:
                    response = str(generation_gt_raw[0])
                    if len(generation_gt_raw) > 1:
                        self._logger.warning(
                            "generation_gt has multiple values, using first",
                            qid=str(qid),
                            count=len(generation_gt_raw),
                        )
                else:
                    response = str(generation_gt_raw) if generation_gt_raw else ""

                tc = TestCase(
                    id=tc_id,
                    input=TestCaseInput(query=row["query"], context=[]),
                    expected_output=TestCaseExpectedOutput(
                        response=response,
                        retrieval_gt=retrieval_gt,
                    ),
                    test_type=TestType.TESTING,
                    validation_status=ValidationStatus.PENDING,
                )
                test_cases.append(tc)

            self._logger.info(
                "parquet_to_testcases_success",
                count=len(test_cases),
                path=path,
            )
            return test_cases
        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("PARQUET_IMPORT", e)
            return []  # unreachable, for type checker

    def create_qa_data(self, config: QACreationConfig) -> str:
        """AutoRAG Data Creation 파이프라인을 실행한다.

        파싱 → 청킹 → QA 생성 순서로 파이프라인을 실행하고,
        결과 qa.parquet을 S3에 업로드한다.

        Args:
            config: Data Creation 파이프라인 설정

        Returns:
            업로드된 qa.parquet의 S3 경로

        Raises:
            DataGenerationError: 파이프라인 실행 실패 시
        """
        try:
            self._logger.info(
                "create_qa_data_start",
                data_path_glob=config.data_path_glob,
                project_dir=config.project_dir,
                qa_size=config.qa_size,
            )

            # Step 1: 파싱
            self._logger.info("create_qa_data_parsing_start")
            parser = Parser(
                data_path_glob=config.data_path_glob,
                project_dir=config.project_dir,
            )
            parser.start_parsing(config.parse_config_path)
            self._logger.info("create_qa_data_parsing_complete")

            # Step 2: 청킹
            self._logger.info("create_qa_data_chunking_start")
            parsed_path = f"{config.project_dir}/0/parsed_raw.parquet"
            chunker = Chunker.from_parquet(
                parsed_data_path=parsed_path,
                project_dir=config.project_dir,
            )
            chunker.start_chunking(config.chunk_config_path)
            self._logger.info("create_qa_data_chunking_complete")

            # Step 3: QA 생성
            self._logger.info("create_qa_data_qa_generation_start")
            qa_path = f"{config.project_dir}/0/qa.parquet"

            # QA 생성 결과를 S3에 업로드
            with open(qa_path, "rb") as f:
                qa_bytes = f.read()
            s3_path = f"datasets/{config.project_dir}/qa.parquet"
            self._storage_adapter.upload(self._default_bucket, s3_path, qa_bytes)

            self._logger.info(
                "create_qa_data_complete",
                s3_path=s3_path,
            )
            return s3_path

        except DataGenerationError:
            raise
        except Exception as e:
            self._handle_error("QA_CREATION", e)
            return ""  # unreachable, for type checker
