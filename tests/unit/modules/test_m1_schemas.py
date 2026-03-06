"""M1 스키마 단위 테스트.

TemplateResponse, TemplateListResponse, GenerationRequest, GenerationResponse,
ValidationResult, BenchmarkResult, ValidateRequest
생성, ORM 변환, 필수 필드 검증.
Mock 사용: 없음 (내부 Pydantic 스키마 검증).
"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from core.models.template import Template
from core.schemas.test_case import TestCase, TestCaseExpectedOutput, TestCaseInput, TestType
from modules.m1.schemas import (
    VALID_CATEGORIES,
    BatchGenerationRequest,
    BatchGenerationResponse,
    BatchItemRequest,
    BatchProgressResponse,
    BatchResultResponse,
    BenchmarkResult,
    GenerationRequest,
    GenerationResponse,
    TemplateCreateRequest,
    TemplateDeleteResponse,
    TemplateListResponse,
    TemplateResponse,
    TemplateUpdateRequest,
    TransferTestCasesResponse,
    ValidateRequest,
    ValidationResult,
)


class TestTemplateResponse:
    """TemplateResponse Pydantic 모델 검증."""

    def test_create_template_response(self) -> None:
        """모든 필드로 TemplateResponse를 생성할 수 있다."""
        now = datetime.now(timezone.utc)
        resp = TemplateResponse(
            id=uuid4(),
            name="역량진단 - 기능 검증",
            agent_type="역량진단",
            category="testing",
            prompt_template="프롬프트 내용",
            parameters={"default_qa_count": 50},
            is_default=True,
            created_at=now,
            updated_at=now,
        )
        assert resp.name == "역량진단 - 기능 검증"
        assert resp.agent_type == "역량진단"
        assert resp.category == "testing"

    def test_from_orm_instance(self) -> None:
        """Template ORM 인스턴스에서 model_validate로 변환 가능하다."""
        now = datetime.now(timezone.utc)
        template = Template(
            id=uuid4(),
            name="테스트 템플릿",
            agent_type="상담",
            category="training",
            prompt_template="상담 학습 프롬프트",
            parameters={"default_qa_count": 30},
            is_default=True,
        )
        template.created_at = now
        template.updated_at = now

        resp = TemplateResponse.model_validate(template)
        assert resp.name == "테스트 템플릿"
        assert resp.agent_type == "상담"
        assert resp.category == "training"
        assert resp.parameters == {"default_qa_count": 30}

    def test_missing_required_field_raises_error(self) -> None:
        """필수 필드 누락 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TemplateResponse(
                id=uuid4(),
                name="테스트",
                # agent_type 누락
                category="testing",
                prompt_template="내용",
                parameters={},
                is_default=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )

    def test_parameters_nullable(self) -> None:
        """parameters가 None일 수 있다."""
        now = datetime.now(timezone.utc)
        resp = TemplateResponse(
            id=uuid4(),
            name="테스트",
            agent_type="역량진단",
            category="testing",
            prompt_template="내용",
            parameters=None,
            is_default=False,
            created_at=now,
            updated_at=now,
        )
        assert resp.parameters is None

    def test_has_from_attributes_config(self) -> None:
        """from_attributes=True가 설정되어 있다."""
        assert TemplateResponse.model_config.get("from_attributes") is True


class TestTemplateListResponse:
    """TemplateListResponse Pydantic 모델 검증."""

    def test_create_template_list_response(self) -> None:
        """templates 리스트와 total로 인스턴스를 생성할 수 있다."""
        now = datetime.now(timezone.utc)
        tmpl = TemplateResponse(
            id=uuid4(),
            name="테스트",
            agent_type="역량진단",
            category="testing",
            prompt_template="내용",
            parameters={},
            is_default=True,
            created_at=now,
            updated_at=now,
        )
        list_resp = TemplateListResponse(templates=[tmpl], total=1)
        assert list_resp.total == 1
        assert len(list_resp.templates) == 1

    def test_empty_list(self) -> None:
        """빈 templates 리스트도 허용된다."""
        list_resp = TemplateListResponse(templates=[], total=0)
        assert list_resp.total == 0
        assert list_resp.templates == []


class TestGenerationRequest:
    """GenerationRequest Pydantic 모델 검증."""

    def test_create_valid_request(self) -> None:
        """유효한 입력으로 GenerationRequest를 생성할 수 있다."""
        req = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        assert req.num_questions == 10
        assert req.test_type == TestType.TESTING
        assert req.language == "ko"  # 기본값

    def test_missing_required_fields_raises_error(self) -> None:
        """필수 필드(template_id, test_type, seed_data_path) 누락 시 ValidationError."""
        with pytest.raises(ValidationError):
            GenerationRequest(
                num_questions=10,
            )

    def test_num_questions_min_boundary(self) -> None:
        """num_questions=1은 허용된다."""
        req = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=1,
            seed_data_path="datasets/test/seed.txt",
        )
        assert req.num_questions == 1

    def test_num_questions_max_boundary(self) -> None:
        """num_questions=1000은 허용된다."""
        req = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=1000,
            seed_data_path="datasets/test/seed.txt",
        )
        assert req.num_questions == 1000

    def test_num_questions_below_min_raises_error(self) -> None:
        """num_questions=0은 ValidationError."""
        with pytest.raises(ValidationError):
            GenerationRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=0,
                seed_data_path="datasets/test/seed.txt",
            )

    def test_num_questions_above_max_raises_error(self) -> None:
        """num_questions=1001은 ValidationError."""
        with pytest.raises(ValidationError):
            GenerationRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=1001,
                seed_data_path="datasets/test/seed.txt",
            )

    def test_difficulty_distribution_valid_sum(self) -> None:
        """difficulty_distribution 합이 1.0이면 통과한다."""
        req = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            difficulty_distribution={"easy": 0.3, "medium": 0.5, "hard": 0.2},
        )
        assert req.difficulty_distribution == {"easy": 0.3, "medium": 0.5, "hard": 0.2}

    def test_difficulty_distribution_invalid_sum_raises_error(self) -> None:
        """difficulty_distribution 합이 1.0이 아니면 ValueError."""
        with pytest.raises(ValidationError):
            GenerationRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=10,
                seed_data_path="datasets/test/seed.txt",
                difficulty_distribution={"easy": 0.5, "medium": 0.5, "hard": 0.5},
            )

    def test_difficulty_distribution_tolerance(self) -> None:
        """difficulty_distribution 합이 0.99~1.01 허용 오차 내이면 통과."""
        req = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            difficulty_distribution={"easy": 0.33, "medium": 0.34, "hard": 0.33},
        )
        assert req.difficulty_distribution is not None

    def test_difficulty_distribution_none_allowed(self) -> None:
        """difficulty_distribution=None은 허용된다."""
        req = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
            difficulty_distribution=None,
        )
        assert req.difficulty_distribution is None

    def test_optional_fields_default_none(self) -> None:
        """domain, domain_description은 기본값이 None이다."""
        req = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/test/seed.txt",
        )
        assert req.domain is None
        assert req.domain_description is None

    def test_default_num_questions(self) -> None:
        """num_questions 기본값은 50이다."""
        req = GenerationRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            seed_data_path="datasets/test/seed.txt",
        )
        assert req.num_questions == 50


class TestGenerationResponse:
    """GenerationResponse Pydantic 모델 검증."""

    def test_create_valid_response(self) -> None:
        """유효한 입력으로 GenerationResponse를 생성할 수 있다."""
        tc = TestCase(
            input=TestCaseInput(query="질문", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=["doc_1"]),
            test_type=TestType.TESTING,
        )
        resp = GenerationResponse(
            test_cases=[tc],
            total_generated=1,
            generation_time_seconds=0.5,
        )
        assert resp.total_generated == 1
        assert len(resp.test_cases) == 1
        assert resp.generation_time_seconds == 0.5

    def test_llm_time_seconds_nullable(self) -> None:
        """llm_time_seconds가 None을 허용한다."""
        resp = GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=0.1,
            llm_time_seconds=None,
        )
        assert resp.llm_time_seconds is None

    def test_llm_time_seconds_float(self) -> None:
        """llm_time_seconds가 float 타입을 허용한다."""
        resp = GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=0.1,
            llm_time_seconds=2.5,
        )
        assert resp.llm_time_seconds == 2.5

    def test_estimated_cost_usd_nullable(self) -> None:
        """estimated_cost_usd가 None을 허용한다."""
        resp = GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=0.1,
        )
        assert resp.estimated_cost_usd is None

    def test_estimated_cost_usd_float(self) -> None:
        """estimated_cost_usd가 float 타입을 허용한다."""
        resp = GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=0.1,
            estimated_cost_usd=0.05,
        )
        assert resp.estimated_cost_usd == 0.05

    def test_system_prompt_default_none(self) -> None:
        """system_prompt 미지정 시 기본값 None."""
        resp = GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=0.1,
        )
        assert resp.system_prompt is None

    def test_system_prompt_with_value(self) -> None:
        """system_prompt 명시 시 올바르게 저장."""
        prompt = "당신은 의료 분야의 AI 어시스턴트입니다."
        resp = GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=0.1,
            system_prompt=prompt,
        )
        assert resp.system_prompt == prompt

    def test_system_prompt_serialization(self) -> None:
        """system_prompt가 model_dump에 포함된다."""
        prompt = "테스트 프롬프트"
        resp = GenerationResponse(
            test_cases=[],
            total_generated=0,
            generation_time_seconds=0.1,
            system_prompt=prompt,
        )
        data = resp.model_dump()
        assert data["system_prompt"] == prompt


class TestTransferTestCasesRequestSystemPrompt:
    """TransferTestCasesRequest.system_prompt 필드 검증."""

    def test_system_prompt_default_none(self) -> None:
        """system_prompt 미지정 시 기본값 None."""
        from modules.m1.schemas import TransferTestCasesRequest

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        req = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="테스트",
            test_cases=[tc],
        )
        assert req.system_prompt is None

    def test_system_prompt_with_value(self) -> None:
        """system_prompt 명시 시 올바르게 저장."""
        from modules.m1.schemas import TransferTestCasesRequest

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        prompt = "시스템 프롬프트 테스트"
        req = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="테스트",
            test_cases=[tc],
            system_prompt=prompt,
        )
        assert req.system_prompt == prompt


class TestTransferTestCasesRequestSourceDocumentPath:
    """TransferTestCasesRequest.source_document_path 필드 검증 (hotfix_rag-document-path)."""

    def test_source_document_path_default_none(self) -> None:
        """source_document_path 미지정 시 기본값 None."""
        from modules.m1.schemas import TransferTestCasesRequest

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        req = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="테스트",
            test_cases=[tc],
        )
        assert req.source_document_path is None

    def test_source_document_path_with_value(self) -> None:
        """source_document_path 명시 시 올바르게 저장."""
        from modules.m1.schemas import TransferTestCasesRequest

        tc = TestCase(
            input=TestCaseInput(query="Q"),
            expected_output=TestCaseExpectedOutput(response="A"),
            test_type=TestType.TESTING,
        )
        path = "datasets/exp1/corpus.parquet"
        req = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="테스트",
            test_cases=[tc],
            source_document_path=path,
        )
        assert req.source_document_path == path


class TestValidationResult:
    """ValidationResult Pydantic 모델 검증."""

    def test_create_valid_result(self) -> None:
        """유효한 입력으로 ValidationResult를 생성할 수 있다."""
        tc = TestCase(
            input=TestCaseInput(query="질문", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=["doc_1"]),
            test_type=TestType.TESTING,
        )
        result = ValidationResult(
            validated_cases=[tc],
            total=1,
            passed=1,
            failed=0,
            validation_time_seconds=0.5,
        )
        assert result.total == 1
        assert result.passed == 1
        assert result.failed == 0
        assert result.validation_time_seconds == 0.5
        assert len(result.validated_cases) == 1

    def test_estimated_cost_usd_nullable(self) -> None:
        """estimated_cost_usd가 None을 허용한다."""
        result = ValidationResult(
            validated_cases=[],
            total=0,
            passed=0,
            failed=0,
            validation_time_seconds=0.1,
        )
        assert result.estimated_cost_usd is None

    def test_estimated_cost_usd_float(self) -> None:
        """estimated_cost_usd가 float 타입을 허용한다."""
        result = ValidationResult(
            validated_cases=[],
            total=0,
            passed=0,
            failed=0,
            validation_time_seconds=0.1,
            estimated_cost_usd=0.03,
        )
        assert result.estimated_cost_usd == 0.03

    def test_empty_validated_cases(self) -> None:
        """빈 validated_cases 리스트도 허용된다."""
        result = ValidationResult(
            validated_cases=[],
            total=0,
            passed=0,
            failed=0,
            validation_time_seconds=0.0,
        )
        assert result.validated_cases == []

    def test_missing_required_field_raises_error(self) -> None:
        """필수 필드 누락 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            ValidationResult(
                validated_cases=[],
                total=0,
                # passed 누락
                failed=0,
                validation_time_seconds=0.1,
            )


class TestBenchmarkResult:
    """BenchmarkResult Pydantic 모델 검증."""

    def test_create_valid_result(self) -> None:
        """유효한 입력으로 BenchmarkResult를 생성할 수 있다."""
        result = BenchmarkResult(
            precision=0.95,
            recall=0.90,
            f1=0.92,
            meets_nfr=True,
            total=100,
            true_positive=85,
            false_positive=5,
            true_negative=5,
            false_negative=5,
        )
        assert result.precision == 0.95
        assert result.recall == 0.90
        assert result.f1 == 0.92
        assert result.meets_nfr is True
        assert result.total == 100

    def test_confusion_matrix_fields(self) -> None:
        """혼동 행렬 필드(TP, FP, TN, FN)를 올바르게 저장한다."""
        result = BenchmarkResult(
            precision=1.0,
            recall=1.0,
            f1=1.0,
            meets_nfr=True,
            total=10,
            true_positive=10,
            false_positive=0,
            true_negative=0,
            false_negative=0,
        )
        assert result.true_positive == 10
        assert result.false_positive == 0
        assert result.true_negative == 0
        assert result.false_negative == 0

    def test_meets_nfr_false(self) -> None:
        """F1 < 0.9일 때 meets_nfr=False로 생성 가능하다."""
        result = BenchmarkResult(
            precision=0.5,
            recall=0.5,
            f1=0.5,
            meets_nfr=False,
            total=10,
            true_positive=5,
            false_positive=5,
            true_negative=0,
            false_negative=0,
        )
        assert result.meets_nfr is False
        assert result.f1 == 0.5

    def test_missing_required_field_raises_error(self) -> None:
        """필수 필드 누락 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            BenchmarkResult(
                precision=0.95,
                recall=0.90,
                # f1 누락
                meets_nfr=True,
                total=100,
                true_positive=85,
                false_positive=5,
                true_negative=5,
                false_negative=5,
            )

    def test_zero_values(self) -> None:
        """모든 수치가 0인 경우도 허용된다."""
        result = BenchmarkResult(
            precision=0.0,
            recall=0.0,
            f1=0.0,
            meets_nfr=False,
            total=0,
            true_positive=0,
            false_positive=0,
            true_negative=0,
            false_negative=0,
        )
        assert result.total == 0
        assert result.f1 == 0.0


class TestValidateRequest:
    """ValidateRequest Pydantic 모델 검증."""

    def test_create_valid_request(self) -> None:
        """유효한 입력으로 ValidateRequest를 생성할 수 있다."""
        tc = TestCase(
            input=TestCaseInput(query="질문", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=["doc_1"]),
            test_type=TestType.TESTING,
        )
        req = ValidateRequest(test_cases=[tc])
        assert len(req.test_cases) == 1

    def test_empty_list_raises_error(self) -> None:
        """빈 test_cases 리스트는 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            ValidateRequest(test_cases=[])

    def test_missing_test_cases_raises_error(self) -> None:
        """test_cases 필드 누락 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            ValidateRequest()

    def test_multiple_test_cases(self) -> None:
        """여러 테스트케이스를 포함할 수 있다."""
        tc1 = TestCase(
            input=TestCaseInput(query="질문1", context=["문서1"]),
            expected_output=TestCaseExpectedOutput(response="응답1", retrieval_gt=["doc_1"]),
            test_type=TestType.TESTING,
        )
        tc2 = TestCase(
            input=TestCaseInput(query="질문2", context=["문서2"]),
            expected_output=TestCaseExpectedOutput(response="응답2", retrieval_gt=["doc_2"]),
            test_type=TestType.TESTING,
        )
        req = ValidateRequest(test_cases=[tc1, tc2])
        assert len(req.test_cases) == 2


# =============================================================================
# 배치 생성 스키마 테스트 (Story 2.5)
# =============================================================================


class TestBatchItemRequest:
    """BatchItemRequest Pydantic 모델 검증."""

    def test_create_valid_item(self) -> None:
        """유효한 입력으로 BatchItemRequest를 생성할 수 있다."""
        item = BatchItemRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/seed1.txt",
        )
        assert item.num_questions == 10
        assert item.language == "ko"

    def test_num_questions_min_boundary(self) -> None:
        """num_questions=1은 허용된다."""
        item = BatchItemRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=1,
            seed_data_path="datasets/seed1.txt",
        )
        assert item.num_questions == 1

    def test_num_questions_max_boundary(self) -> None:
        """num_questions=1000은 허용된다."""
        item = BatchItemRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=1000,
            seed_data_path="datasets/seed1.txt",
        )
        assert item.num_questions == 1000

    def test_num_questions_below_min(self) -> None:
        """num_questions=0은 ValidationError."""
        with pytest.raises(ValidationError):
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=0,
                seed_data_path="datasets/seed1.txt",
            )

    def test_num_questions_above_max(self) -> None:
        """num_questions=1001은 ValidationError."""
        with pytest.raises(ValidationError):
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=1001,
                seed_data_path="datasets/seed1.txt",
            )

    def test_difficulty_distribution_valid_sum(self) -> None:
        """difficulty_distribution 합이 1.0이면 통과."""
        item = BatchItemRequest(
            template_id=uuid4(),
            test_type=TestType.TESTING,
            num_questions=10,
            seed_data_path="datasets/seed1.txt",
            difficulty_distribution={"easy": 0.5, "hard": 0.5},
        )
        assert item.difficulty_distribution is not None

    def test_difficulty_distribution_invalid_sum(self) -> None:
        """difficulty_distribution 합이 != 1.0이면 ValidationError."""
        with pytest.raises(ValidationError):
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=10,
                seed_data_path="datasets/seed1.txt",
                difficulty_distribution={"easy": 0.3, "hard": 0.3},
            )

    def test_difficulty_distribution_value_out_of_range(self) -> None:
        """difficulty_distribution 개별 값이 0.0~1.0 범위를 벗어나면 ValidationError."""
        with pytest.raises(ValidationError):
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=10,
                seed_data_path="datasets/seed1.txt",
                difficulty_distribution={"easy": -0.1, "hard": 1.1},
            )


class TestBatchGenerationRequest:
    """BatchGenerationRequest Pydantic 모델 검증."""

    def test_create_valid_request(self) -> None:
        """유효한 입력으로 BatchGenerationRequest를 생성할 수 있다."""
        items = [
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=10,
                seed_data_path="datasets/seed1.txt",
            ),
        ]
        req = BatchGenerationRequest(
            experiment_id=uuid4(),
            suite_name="테스트 배치",
            items=items,
        )
        assert len(req.items) == 1
        assert req.suite_name == "테스트 배치"

    def test_empty_items_raises_error(self) -> None:
        """빈 items → ValueError."""
        with pytest.raises(ValidationError):
            BatchGenerationRequest(
                experiment_id=uuid4(),
                suite_name="Test",
                items=[],
            )

    def test_items_over_20_raises_error(self) -> None:
        """items 20개 초과 → ValueError."""
        items = [
            BatchItemRequest(
                template_id=uuid4(),
                test_type=TestType.TESTING,
                num_questions=5,
                seed_data_path=f"datasets/seed{i}.txt",
            )
            for i in range(21)
        ]
        with pytest.raises(ValidationError):
            BatchGenerationRequest(
                experiment_id=uuid4(),
                suite_name="Test",
                items=items,
            )

    def test_suite_name_empty_raises_error(self) -> None:
        """suite_name이 빈 문자열이면 ValidationError."""
        with pytest.raises(ValidationError):
            BatchGenerationRequest(
                experiment_id=uuid4(),
                suite_name="",
                items=[
                    BatchItemRequest(
                        template_id=uuid4(),
                        test_type=TestType.TESTING,
                        num_questions=5,
                        seed_data_path="datasets/seed.txt",
                    )
                ],
            )


class TestBatchProgressResponse:
    """BatchProgressResponse Pydantic 모델 검증."""

    def test_create_valid_response(self) -> None:
        """유효한 진행률 응답을 생성할 수 있다."""
        resp = BatchProgressResponse(
            task_id="abc",
            status="PROGRESS",
            completed_items=3,
            total_items=5,
            progress_percent=60.0,
        )
        assert resp.progress_percent == 60.0

    def test_progress_percent_min_boundary(self) -> None:
        """progress_percent=0.0은 허용된다."""
        resp = BatchProgressResponse(
            task_id="abc",
            status="PENDING",
            completed_items=0,
            total_items=5,
            progress_percent=0.0,
        )
        assert resp.progress_percent == 0.0

    def test_progress_percent_max_boundary(self) -> None:
        """progress_percent=100.0은 허용된다."""
        resp = BatchProgressResponse(
            task_id="abc",
            status="SUCCESS",
            completed_items=5,
            total_items=5,
            progress_percent=100.0,
        )
        assert resp.progress_percent == 100.0

    def test_progress_percent_above_100_raises_error(self) -> None:
        """progress_percent > 100.0 → ValidationError."""
        with pytest.raises(ValidationError):
            BatchProgressResponse(
                task_id="abc",
                status="PROGRESS",
                completed_items=3,
                total_items=5,
                progress_percent=101.0,
            )

    def test_progress_percent_below_0_raises_error(self) -> None:
        """progress_percent < 0.0 → ValidationError."""
        with pytest.raises(ValidationError):
            BatchProgressResponse(
                task_id="abc",
                status="PROGRESS",
                completed_items=3,
                total_items=5,
                progress_percent=-1.0,
            )


class TestBatchResultResponse:
    """BatchResultResponse Pydantic 모델 검증."""

    def test_create_valid_result(self) -> None:
        """유효한 결과 응답을 생성할 수 있다."""
        result = BatchResultResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/abc.json",
            total_cases=15,
            generation_time_seconds=1.5,
            llm_time_seconds=0.8,
            estimated_cost_usd=0.15,
        )
        assert result.total_cases == 15
        assert result.artifact_path == "test-suites/abc.json"

    def test_estimated_cost_usd_nullable(self) -> None:
        """estimated_cost_usd가 None을 허용한다."""
        result = BatchResultResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/abc.json",
            total_cases=10,
            generation_time_seconds=1.0,
            llm_time_seconds=0.5,
        )
        assert result.estimated_cost_usd is None


class TestBatchGenerationResponse:
    """BatchGenerationResponse Pydantic 모델 검증."""

    def test_create_valid_response(self) -> None:
        """유효한 배치 생성 응답을 생성할 수 있다."""
        resp = BatchGenerationResponse(
            task_id="task-123",
            suite_name="테스트 배치",
            total_items=3,
        )
        assert resp.task_id == "task-123"
        assert resp.status == "queued"

    def test_default_status_is_queued(self) -> None:
        """status 기본값이 'queued'이다."""
        resp = BatchGenerationResponse(
            task_id="task-123",
            suite_name="테스트",
            total_items=1,
        )
        assert resp.status == "queued"


# =============================================================================
# Transfer 스키마 테스트 (Story 2.6)
# =============================================================================


class TestTransferTestCasesRequest:
    """TransferTestCasesRequest Pydantic 모델 검증."""

    def test_create_valid_request(self) -> None:
        """유효한 입력으로 TransferTestCasesRequest를 생성할 수 있다."""
        from modules.m1.schemas import TransferTestCasesRequest

        tc = TestCase(
            input=TestCaseInput(query="질문", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="응답", retrieval_gt=["doc_1"]),
            test_type=TestType.TESTING,
        )
        req = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="테스트 전달",
            test_cases=[tc],
        )
        assert req.suite_name == "테스트 전달"
        assert len(req.test_cases) == 1

    def test_empty_test_cases_raises_error(self) -> None:
        """빈 test_cases 리스트는 ValueError가 발생한다."""
        from modules.m1.schemas import TransferTestCasesRequest

        with pytest.raises(ValidationError):
            TransferTestCasesRequest(
                experiment_id=uuid4(),
                suite_name="빈 리스트",
                test_cases=[],
            )

    def test_suite_name_min_length(self) -> None:
        """suite_name 빈 문자열은 ValidationError가 발생한다."""
        from modules.m1.schemas import TransferTestCasesRequest

        tc = TestCase(
            input=TestCaseInput(query="질문", context=["문서"]),
            expected_output=TestCaseExpectedOutput(response="응답"),
            test_type=TestType.TESTING,
        )
        with pytest.raises(ValidationError):
            TransferTestCasesRequest(
                experiment_id=uuid4(),
                suite_name="",
                test_cases=[tc],
            )

    def test_multiple_test_cases(self) -> None:
        """여러 TestCase를 포함할 수 있다."""
        from modules.m1.schemas import TransferTestCasesRequest

        tc1 = TestCase(
            input=TestCaseInput(query="질문1", context=["문서1"]),
            expected_output=TestCaseExpectedOutput(response="응답1"),
            test_type=TestType.TESTING,
        )
        tc2 = TestCase(
            input=TestCaseInput(query="질문2", context=["문서2"]),
            expected_output=TestCaseExpectedOutput(response="응답2"),
            test_type=TestType.TESTING,
        )
        req = TransferTestCasesRequest(
            experiment_id=uuid4(),
            suite_name="다중 케이스",
            test_cases=[tc1, tc2],
        )
        assert len(req.test_cases) == 2


class TestTransferTestCasesResponse:
    """TransferTestCasesResponse Pydantic 모델 검증."""

    def test_create_valid_response(self) -> None:
        """유효한 입력으로 TransferTestCasesResponse를 생성할 수 있다."""
        from modules.m1.schemas import TransferTestCasesResponse

        resp = TransferTestCasesResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/abc.json",
            total_received=5,
            total_passed=3,
            total_excluded=2,
        )
        assert resp.total_received == 5
        assert resp.total_passed == 3
        assert resp.total_excluded == 2

    def test_fields_correctness(self) -> None:
        """필드 값이 올바르게 저장된다."""
        from modules.m1.schemas import TransferTestCasesResponse

        sid = uuid4()
        resp = TransferTestCasesResponse(
            suite_id=sid,
            artifact_path="test-suites/xyz.json",
            total_received=10,
            total_passed=8,
            total_excluded=2,
        )
        assert resp.suite_id == sid
        assert resp.artifact_path == "test-suites/xyz.json"

    def test_total_received_equals_sum(self) -> None:
        """total_received == total_passed + total_excluded 검증."""
        from modules.m1.schemas import TransferTestCasesResponse

        resp = TransferTestCasesResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/abc.json",
            total_received=7,
            total_passed=5,
            total_excluded=2,
        )
        assert resp.total_received == resp.total_passed + resp.total_excluded

    def test_total_mismatch_raises_error(self) -> None:
        """total_received != total_passed + total_excluded 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TransferTestCasesResponse(
                suite_id=uuid4(),
                artifact_path="test-suites/abc.json",
                total_received=5,
                total_passed=3,
                total_excluded=1,  # 3 + 1 = 4 != 5
            )

    def test_total_mismatch_zero_excluded_raises_error(self) -> None:
        """total_excluded=0이고 total_received != total_passed 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TransferTestCasesResponse(
                suite_id=uuid4(),
                artifact_path="test-suites/abc.json",
                total_received=10,
                total_passed=8,
                total_excluded=0,  # 8 + 0 = 8 != 10
            )

    def test_all_zeros_valid(self) -> None:
        """total_received=0, total_passed=0, total_excluded=0은 합계 검증을 통과한다."""
        resp = TransferTestCasesResponse(
            suite_id=uuid4(),
            artifact_path="test-suites/empty.json",
            total_received=0,
            total_passed=0,
            total_excluded=0,
        )
        assert resp.total_received == 0


# =============================================================================
# CRUD 스키마 테스트 (Story 2.8)
# =============================================================================


class TestTemplateCreateRequest:
    """TemplateCreateRequest Pydantic 모델 검증."""

    def test_create_valid_request(self) -> None:
        """유효한 입력으로 TemplateCreateRequest를 생성할 수 있다."""
        req = TemplateCreateRequest(
            name="커스텀 템플릿",
            agent_type="역량진단",
            category="testing",
            prompt_template="프롬프트 내용입니다.",
            parameters={"param1": "value1"},
        )
        assert req.name == "커스텀 템플릿"
        assert req.agent_type == "역량진단"
        assert req.category == "testing"
        assert req.prompt_template == "프롬프트 내용입니다."
        assert req.parameters == {"param1": "value1"}

    def test_parameters_none_allowed(self) -> None:
        """parameters가 None일 수 있다."""
        req = TemplateCreateRequest(
            name="템플릿",
            agent_type="상담",
            category="training",
            prompt_template="내용",
        )
        assert req.parameters is None

    def test_valid_categories(self) -> None:
        """VALID_CATEGORIES에 있는 모든 카테고리가 허용된다."""
        for cat in VALID_CATEGORIES:
            req = TemplateCreateRequest(
                name="테스트",
                agent_type="테스트",
                category=cat,
                prompt_template="내용",
            )
            assert req.category == cat

    def test_invalid_category_raises_error(self) -> None:
        """유효하지 않은 category는 ValidationError가 발생한다."""
        with pytest.raises(ValidationError) as exc_info:
            TemplateCreateRequest(
                name="테스트",
                agent_type="테스트",
                category="invalid_category",
                prompt_template="내용",
            )
        assert "category" in str(exc_info.value)

    def test_empty_name_raises_error(self) -> None:
        """빈 name은 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TemplateCreateRequest(
                name="",
                agent_type="테스트",
                category="testing",
                prompt_template="내용",
            )

    def test_name_max_length(self) -> None:
        """name 최대 255자를 초과하면 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TemplateCreateRequest(
                name="x" * 256,
                agent_type="테스트",
                category="testing",
                prompt_template="내용",
            )

    def test_empty_prompt_template_raises_error(self) -> None:
        """빈 prompt_template은 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TemplateCreateRequest(
                name="테스트",
                agent_type="테스트",
                category="testing",
                prompt_template="",
            )

    def test_missing_required_field_raises_error(self) -> None:
        """필수 필드 누락 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TemplateCreateRequest(
                name="테스트",
                # agent_type 누락
                category="testing",
                prompt_template="내용",
            )


class TestTemplateUpdateRequest:
    """TemplateUpdateRequest Pydantic 모델 검증."""

    def test_update_single_field(self) -> None:
        """단일 필드만으로 업데이트 요청을 생성할 수 있다."""
        req = TemplateUpdateRequest(name="새 이름")
        assert req.name == "새 이름"
        assert req.agent_type is None
        assert req.category is None
        assert req.prompt_template is None
        assert req.parameters is None

    def test_update_multiple_fields(self) -> None:
        """여러 필드를 동시에 업데이트할 수 있다."""
        req = TemplateUpdateRequest(
            name="새 이름",
            category="security",
            prompt_template="새 프롬프트",
        )
        assert req.name == "새 이름"
        assert req.category == "security"
        assert req.prompt_template == "새 프롬프트"

    def test_all_none_raises_error(self) -> None:
        """모든 필드가 None이면 ValidationError가 발생한다."""
        with pytest.raises(ValidationError) as exc_info:
            TemplateUpdateRequest()
        assert "최소 1개 필드" in str(exc_info.value)

    def test_invalid_category_raises_error(self) -> None:
        """유효하지 않은 category는 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TemplateUpdateRequest(category="invalid")

    def test_valid_category_accepted(self) -> None:
        """유효한 category는 허용된다."""
        for cat in VALID_CATEGORIES:
            req = TemplateUpdateRequest(category=cat)
            assert req.category == cat

    def test_parameters_update(self) -> None:
        """parameters를 업데이트할 수 있다."""
        req = TemplateUpdateRequest(parameters={"new_key": "new_value"})
        assert req.parameters == {"new_key": "new_value"}


class TestTemplateDeleteResponse:
    """TemplateDeleteResponse Pydantic 모델 검증."""

    def test_create_valid_response(self) -> None:
        """유효한 삭제 응답을 생성할 수 있다."""
        tid = uuid4()
        resp = TemplateDeleteResponse(
            message=f"템플릿이 삭제되었습니다: {tid}",
            deleted_id=tid,
        )
        assert resp.deleted_id == tid
        assert str(tid) in resp.message

    def test_missing_required_field_raises_error(self) -> None:
        """필수 필드 누락 시 ValidationError가 발생한다."""
        with pytest.raises(ValidationError):
            TemplateDeleteResponse(message="삭제됨")
            # deleted_id 누락
