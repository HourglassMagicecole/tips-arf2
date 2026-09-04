"""M1Service — 합성 테스트케이스 생성 비즈니스 로직.

AutoRAG Data Creation 파이프라인을 통해 LLM 기반 합성 테스트케이스를 생성한다.
시드 데이터 S3→로컬 스테이징, 도메인 조건 프롬프트 주입, 비용 추적, 성능 계측을 수행한다.

사용 규칙:
    - autorag, pandas 등 외부 라이브러리를 직접 import하지 않는다 (fatal_implications #1)
    - AutoRAGAdapter를 DI로 주입받아 사용한다 (ADR-005)
    - 모든 예외는 DataGenerationError(ARFBaseError 하위)로 변환한다 (#5)
    - LLMCostTracker로 비용을 기록한다 (#6)
"""

from __future__ import annotations

import json as _json
import os
import random
import shutil
import tempfile
from collections.abc import Callable
from uuid import UUID, uuid4

import structlog
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from core.adapters.autorag_adapter import AutoRAGAdapter, QACreationConfig
from core.adapters.storage_adapter import StorageAdapter
from core.exceptions import DataGenerationError, StorageError
from core.middleware.cost_tracker import LLMCostTracker
from core.middleware.performance import measure_time
from core.models.experiment import Experiment
from core.models.test_suite import TestSuiteRecord
from core.schemas.test_case import TestCase, TestSuite, ValidationStatus
from modules.m1.feedback_mapper import FeedbackMapper
from modules.m1.schemas import (
    BatchItemRequest,
    BatchResultResponse,
    ChunkGenerationStat,
    FeedbackGenerationRequest,
    FeedbackGenerationResponse,
    GenerationRequest,
    GenerationResponse,
    GenerationTimingDetail,
    GenerationTokenUsage,
    TemplateResponse,
    TransferTestCasesRequest,
    TransferTestCasesResponse,
)
from modules.m1.templates import TemplateService

logger = structlog.get_logger(__name__)

# 추정 토큰 상수 (질문당 평균 입력/출력 토큰, 향후 실측 데이터로 보정 가능)
_ESTIMATED_TOKENS_PER_QA = {"input": 200, "output": 300}


def _get_default_llm_config() -> dict:
    """LLM 설정 기본값을 Settings에서 로드하여 반환한다."""
    from core.config import get_settings

    settings = get_settings()
    config: dict = {
        "provider": "openai",
        "model": settings.m1_llm_model or settings.default_llm_model,
    }
    if settings.default_llm_temperature is not None:
        config["temperature"] = settings.default_llm_temperature
    return config


class M1Service:
    """합성 테스트케이스 생성 서비스.

    생성자에서 AsyncSession, AutoRAGAdapter, LLMCostTracker, StorageAdapter를
    모두 주입받는다. API 핸들러에서 요청별로 인스턴스를 생성한다.

    Args:
        session: DB 세션 (요청별 DI).
        autorag_adapter: AutoRAG 어댑터 (싱글턴 DI).
        cost_tracker: LLM 비용 추적기 (DI).
        storage_adapter: S3 스토리지 어댑터 (싱글턴 DI).
    """

    def __init__(
        self,
        session: AsyncSession,
        autorag_adapter: AutoRAGAdapter,
        cost_tracker: LLMCostTracker,
        storage_adapter: StorageAdapter,
    ) -> None:
        self._session = session
        self._autorag_adapter = autorag_adapter
        self._cost_tracker = cost_tracker
        self._storage_adapter = storage_adapter
        self._logger = logger.bind(service="M1Service")

    async def generate_test_cases(self, request: GenerationRequest) -> GenerationResponse:
        """합성 테스트케이스를 생성한다.

        1. 템플릿 조회
        2. S3→로컬 스테이징
        3. AutoRAG 파이프라인 설정 조립
        4. 이중 타이머로 성능 계측
        5. AutoRAG Data Creation 실행
        6. Parquet → TestCase 변환
        7. 도메인 메타데이터 적용
        8. LLM 비용 추적
        9. GenerationResponse 반환

        Args:
            request: 생성 요청.

        Returns:
            GenerationResponse.

        Raises:
            DataGenerationError: 템플릿 미존재, 파이프라인 실패, 변환 실패 시.
        """
        try:
            # 1. 템플릿 조회
            template = await self._get_template(request.template_id)

            # 1.5. 시스템 프롬프트 자동 조합
            system_prompt = self._compose_system_prompt(request, template)

            # 2. S3→로컬 스테이징
            tmp_dir = tempfile.mkdtemp()
            try:
                # S3에서 bytes 다운로드 (bucket, key 계약 준수)
                data = self._storage_adapter.download(
                    self._storage_adapter.default_bucket,
                    request.seed_data_path,
                )
                # 로컬 파일로 저장 (AutoRAG가 로컬 파일을 읽으므로)
                local_path = os.path.join(tmp_dir, os.path.basename(request.seed_data_path))
                with open(local_path, "wb") as f:
                    f.write(data)

                # 3. AutoRAG 파이프라인 설정 조립
                qa_config = self._build_qa_config(request, template, tmp_dir)

                # 4+5. 이중 타이머로 성능 계측 + AutoRAG 실행
                async with measure_time("m1_generate_total", category="system") as total_timer:
                    async with measure_time("m1_llm_call", category="llm") as llm_timer:
                        s3_path = self._autorag_adapter.create_qa_data(qa_config)

                    # 6. Parquet → TestCase 변환
                    test_cases = self._autorag_adapter.parquet_to_testcases(s3_path)

                    # 7. 도메인 메타데이터 적용
                    test_cases = self._apply_domain_metadata(test_cases, request, template)

                # LLM 시간 = qa_parallel_dispatch ~ qa_generation_complete (순수 LLM 구간)
                adapter_llm_gen_sec = getattr(self._autorag_adapter, "_last_timing", {}).get(
                    "llm_generation_sec", llm_timer.elapsed
                )
                llm_time = adapter_llm_gen_sec
                # 시스템 시간 = 전체 시간 - LLM 시간
                system_time = total_timer.elapsed - llm_time

            finally:
                # 임시 디렉토리 정리 (성공/실패 모두)
                shutil.rmtree(tmp_dir, ignore_errors=True)

            # 9. LLM 비용 추적
            llm_config = qa_config.llm_config
            provider = llm_config.get("provider", "openai")
            from core.config import get_settings

            _s = get_settings()
            model = llm_config.get("model", _s.m1_llm_model or _s.default_llm_model)
            estimated_input = request.num_questions * _ESTIMATED_TOKENS_PER_QA["input"]
            estimated_output = request.num_questions * _ESTIMATED_TOKENS_PER_QA["output"]

            cost_record = await self._cost_tracker.track_call(
                module="m1",
                operation="generate",
                provider=provider,
                model=model,
                input_tokens=estimated_input,
                output_tokens=estimated_output,
            )

            estimated_cost = getattr(cost_record, "estimated_cost_usd", None)

            # hotfix_20260415_system_time: task 레이어의 DB 'system_time'과 이름 충돌을
            # 피하기 위해 service 내부 값은 pipeline_overhead_sec로 표기.
            # (이 값은 task 레이어에서 generation_time_seconds로 덮어써지는 "내부 관측용" 값.)
            self._logger.info(
                "generate_test_cases_complete",
                total_generated=len(test_cases),
                pipeline_overhead_sec=round(system_time, 4),
                llm_time=round(llm_time, 4),
            )

            # 10. adapter에서 단계별 타이밍/토큰/청크 정보 수집
            adapter_timing = getattr(self._autorag_adapter, "_last_timing", {})
            adapter_tokens = getattr(self._autorag_adapter, "_last_token_usage", {})
            adapter_chunks = getattr(self._autorag_adapter, "_last_chunk_stats", [])

            timing_detail = GenerationTimingDetail(**adapter_timing) if adapter_timing else None
            token_usage = (
                GenerationTokenUsage(**adapter_tokens)
                if adapter_tokens and adapter_tokens.get("input_tokens", 0) > 0
                else None
            )
            chunk_stats = [ChunkGenerationStat(**cs) for cs in adapter_chunks] if adapter_chunks else None

            # 11. GenerationResponse 반환
            return GenerationResponse(
                test_cases=test_cases,
                total_generated=len(test_cases),
                generation_time_seconds=round(system_time, 4),
                llm_time_seconds=round(llm_time, 4),
                estimated_cost_usd=estimated_cost,
                timing_detail=timing_detail,
                token_usage=token_usage,
                chunk_stats=chunk_stats,
                system_prompt=system_prompt,
            )
        except DataGenerationError:
            raise  # 이미 도메인 예외 → 그대로 전파
        except Exception as e:
            raise DataGenerationError(
                message=f"테스트케이스 생성 실패: {e}",
                error_code="GENERATION_FAILED",
                details={"original_error": str(e)},
            ) from e

    async def _get_template(self, template_id) -> TemplateResponse:
        """템플릿을 조회한다.

        TemplateService를 사용하여 DB에서 템플릿을 조회한다.
        내부 모듈이므로 실제 객체를 사용한다 (mock 금지).

        Args:
            template_id: 조회할 템플릿 ID.

        Returns:
            TemplateResponse.

        Raises:
            DataGenerationError: 템플릿 미존재 또는 DB 조회 실패 시.
        """
        try:
            service = TemplateService(self._session)
            return await service.get_template(template_id)
        except DataGenerationError:
            raise
        except SQLAlchemyError as e:
            raise DataGenerationError(
                message=f"템플릿 조회 중 DB 오류: {e}",
                error_code="TEMPLATE_DB_ERROR",
                details={"original_error": str(e), "template_id": str(template_id)},
            ) from e

    def _compose_system_prompt(
        self,
        request: GenerationRequest,
        template: TemplateResponse,
    ) -> str:
        """M1 입력값으로 시스템 프롬프트를 자동 조합한다.

        조합 공식:
        "당신은 {도메인카테고리} 분야의 {Agent유형} AI 어시스턴트입니다.
         {도메인설명}. 주어진 문서를 기반으로 정확하게 답변하세요.
         {언어}로 응답합니다."

        Edge case:
        - domain이 None이면 "일반" 사용
        - domain_description이 None이면 해당 문구 생략
        - language "ko" → "한국어", "en" → "영어"

        Args:
            request: 생성 요청.
            template: 템플릿 응답.

        Returns:
            조합된 시스템 프롬프트 문자열.
        """
        agent_type = template.agent_type
        domain = request.domain or "일반"
        lang_map = {"ko": "한국어", "en": "영어"}
        language = lang_map.get(request.language, request.language)

        parts = [f"당신은 {domain} 분야의 {agent_type} AI 어시스턴트입니다."]
        if request.domain_description:
            parts.append(f"{request.domain_description}.")
        parts.append("주어진 문서를 기반으로 정확하게 답변하세요.")
        parts.append(
            "문서에 없는 내용은 추측하거나 지어내지 마세요. 문서에서 답을 찾을 수 없으면 '제공된 문서에서 해당 정보를 찾을 수 없습니다'라고 답하세요."
        )
        parts.append(f"{language}로 응답합니다.")

        return " ".join(parts)

    def _build_qa_config(
        self,
        request: GenerationRequest,
        template: TemplateResponse,
        local_data_path: str,
    ) -> QACreationConfig:
        """AutoRAG 파이프라인 설정을 조립한다.

        템플릿 parameters에서 기본값을 추출하고 request 설정으로 오버라이드한다.
        도메인 조건이 있으면 LLM 프롬프트에 주입한다.

        Args:
            request: 생성 요청.
            template: 템플릿 응답.
            local_data_path: S3→로컬 다운로드된 임시 경로.

        Returns:
            QACreationConfig.
        """
        # llm_config 소스 우선순위:
        # 1순위: template.parameters의 llm_config
        # 2순위: 환경변수 (OPENAI_API_KEY, LLM_MODEL 등)
        # 3순위: 하드코딩 fallback
        template_params = template.parameters or {}
        llm_config = dict(template_params.get("llm_config", _get_default_llm_config()))

        # 도메인 조건 프롬프트 주입
        if request.domain:
            llm_config["domain_prompt"] = f"다음 도메인에 특화된 질문을 생성하세요: {request.domain}"
        if request.domain_description:
            llm_config["domain_description"] = request.domain_description

        return QACreationConfig(
            data_path_glob=f"{local_data_path}/*",
            project_dir=local_data_path,
            qa_size=request.num_questions,
            llm_config=llm_config,
            lang=request.language,
        )

    def _apply_domain_metadata(
        self,
        test_cases: list[TestCase],
        request: GenerationRequest,
        template: TemplateResponse,
    ) -> list[TestCase]:
        """생성된 TestCase에 도메인 메타데이터를 적용한다.

        Args:
            test_cases: 메타데이터를 적용할 TestCase 목록.
            request: 생성 요청.
            template: 템플릿 응답.

        Returns:
            메타데이터가 적용된 TestCase 목록.
        """
        # 도메인 설정
        domain = request.domain or request.domain_description

        # 난이도 분포 계산
        difficulties = self._distribute_difficulties(len(test_cases), request.difficulty_distribution)

        for i, tc in enumerate(test_cases):
            tc.metadata.domain = domain
            tc.metadata.agent_type = template.agent_type
            if i < len(difficulties):
                tc.metadata.difficulty = difficulties[i]

        return test_cases

    def _distribute_difficulties(
        self,
        count: int,
        distribution: dict[str, float] | None,
    ) -> list[str]:
        """난이도 분포에 따라 난이도 목록을 생성한다.

        Args:
            count: 총 건수.
            distribution: 난이도 분포 (예: {"easy": 0.3, "medium": 0.5, "hard": 0.2}).

        Returns:
            난이도 문자열 목록.
        """
        if not distribution:
            return ["medium"] * count

        difficulties: list[str] = []
        remaining = count
        sorted_items = sorted(distribution.items())

        for i, (difficulty, ratio) in enumerate(sorted_items):
            if i == len(sorted_items) - 1:
                # 마지막 항목: 나머지 전부
                n = remaining
            else:
                n = round(count * ratio)
                remaining -= n
            difficulties.extend([difficulty] * n)

        # 셔플하여 랜덤 분배
        random.shuffle(difficulties)
        return difficulties[:count]

    async def generate_from_feedback(
        self,
        request: FeedbackGenerationRequest,
    ) -> FeedbackGenerationResponse:
        """피드백 기반 추가 테스트케이스를 생성한다.

        1. FeedbackMapper로 WeakPoint/SuggestedTestCase → GenerationRequest 매핑
        2. 각 GenerationRequest에 대해 self.generate_test_cases() 호출
        3. 결과를 S3 저장 + DB 기록
        4. FeedbackGenerationResponse 반환

        generate_test_cases() 내부에서 LLM 비용 추적이 수행되므로
        별도 비용 추적 코드를 두지 않는다.

        빈 입력(weak_points + suggested_testcases 모두 빈 리스트)이면
        빈 결과를 반환한다 (에러 아님).

        Args:
            request: 피드백 생성 요청.

        Returns:
            FeedbackGenerationResponse.

        Raises:
            DataGenerationError: 외부 서비스 실패, S3/DB 저장 실패 시
                (FEEDBACK_GENERATION_FAILED).
        """
        try:
            # 1. FeedbackMapper로 GenerationRequest 목록 생성
            mapper = FeedbackMapper()
            gen_requests = mapper.map_all(request)

            # 빈 입력 → 빈 결과 (에러 아님)
            if not gen_requests:
                return FeedbackGenerationResponse(
                    suite_id=uuid4(),
                    artifact_path="",
                    total_generated=0,
                    generation_sources=[],
                )

            # 2. 각 GenerationRequest에 대해 generate_test_cases() 호출
            #    generate_test_cases() 내부에서 LLM 비용 추적도 수행됨
            all_test_cases: list[TestCase] = []
            generation_sources: list[str] = []

            for gen_req in gen_requests:
                gen_response = await self.generate_test_cases(gen_req)
                all_test_cases.extend(gen_response.test_cases)
                generation_sources.append(f"{gen_req.domain}: {len(gen_response.test_cases)}건")

            # 3. S3 저장 + DB 기록
            suite_id = uuid4()
            suite_name = f"feedback-{request.optimization_run_id}"
            artifact_path = f"test-suites/{suite_id}.json"

            # JSON 직렬화 (빈 리스트여도 저장)
            suite_data = {
                "id": str(suite_id),
                "name": suite_name,
                "test_cases": [tc.model_dump(mode="json") for tc in all_test_cases],
                "total_generated": len(all_test_cases),
            }
            suite_json = _json.dumps(suite_data, ensure_ascii=False)

            try:
                self._storage_adapter.upload(
                    self._storage_adapter.default_bucket,
                    artifact_path,
                    suite_json,
                )
            except Exception as e:
                raise DataGenerationError(
                    message=f"피드백 생성 결과 S3 저장 실패: {e}",
                    error_code="FEEDBACK_GENERATION_FAILED",
                    details={"original_error": str(e)},
                ) from e

            # DB에 TestSuiteRecord 저장 (피드백 생성은 시스템 프롬프트 대상 아님)
            record = TestSuiteRecord(
                id=suite_id,
                experiment_id=request.experiment_id,
                name=suite_name,
                total_cases=len(all_test_cases),
                artifact_path=artifact_path,
                system_prompt=None,
            )
            self._session.add(record)
            try:
                await self._session.commit()
            except SQLAlchemyError as e:
                # best-effort S3 보상 삭제
                try:
                    self._storage_adapter.delete(
                        self._storage_adapter.default_bucket,
                        artifact_path,
                    )
                except Exception:
                    self._logger.warning("s3_cleanup_failed", artifact_path=artifact_path)
                raise DataGenerationError(
                    message=f"피드백 생성 DB 저장 실패: {e}",
                    error_code="FEEDBACK_GENERATION_FAILED",
                    details={"original_error": str(e)},
                ) from e

            self._logger.info(
                "generate_from_feedback_complete",
                suite_id=str(suite_id),
                total_generated=len(all_test_cases),
                sources=generation_sources,
            )

            # 4. 응답 반환
            return FeedbackGenerationResponse(
                suite_id=suite_id,
                artifact_path=artifact_path,
                total_generated=len(all_test_cases),
                generation_sources=generation_sources,
            )

        except DataGenerationError:
            raise  # 이미 도메인 예외 → 그대로 전파
        except Exception as e:
            raise DataGenerationError(
                message=f"피드백 기반 생성 실패: {e}",
                error_code="FEEDBACK_GENERATION_FAILED",
                details={"original_error": str(e)},
            ) from e

    async def transfer_to_m2(
        self,
        request: TransferTestCasesRequest,
    ) -> TransferTestCasesResponse:
        """검증 통과(PASSED) TestCase만 필터링하여 M2로 전달한다.

        1. experiment_id 존재 확인
        2. PASSED 상태 TestCase만 필터링
        3. PASSED 0건이면 DataGenerationError 발생
        4. TestSuite 생성 + S3에 JSON 업로드
        5. TestSuiteRecord DB 저장
        6. TransferTestCasesResponse 반환

        Args:
            request: 전달 요청 (experiment_id, suite_name, test_cases).

        Returns:
            TransferTestCasesResponse (suite_id, artifact_path, 건수 상세).

        Raises:
            DataGenerationError: experiment 미존재, PASSED 0건, S3/DB 실패 시.
        """
        try:
            # 1. experiment_id 존재 확인
            experiment = await self._session.get(Experiment, request.experiment_id)
            if experiment is None:
                raise DataGenerationError(
                    message=f"실험을 찾을 수 없습니다: {request.experiment_id}",
                    error_code="EXPERIMENT_NOT_FOUND",
                    details={"experiment_id": str(request.experiment_id)},
                )

            # 2. 시스템 판정 + 전문가 판정 모두 PASSED인 케이스만 필터링
            total_received = len(request.test_cases)
            passed_cases = [
                tc
                for tc, gold in zip(request.test_cases, request.gold_labels, strict=True)
                if tc.validation_status == ValidationStatus.PASSED and gold == ValidationStatus.PASSED
            ]
            total_passed = len(passed_cases)
            total_excluded = total_received - total_passed

            # 3. PASSED 0건 → 에러
            if total_passed == 0:
                raise DataGenerationError(
                    message="시스템 판정과 전문가 판정이 모두 PASSED인 TestCase가 없습니다.",
                    error_code="NO_PASSED_TESTCASES",
                    details={
                        "total_received": total_received,
                        "total_excluded": total_excluded,
                    },
                )

            # 4. TestSuite 생성 + S3 업로드
            suite_id = uuid4()
            test_suite = TestSuite(
                id=suite_id,
                name=request.suite_name,
                test_cases=passed_cases,
            )
            artifact_path = f"test-suites/{suite_id}.json"
            suite_json = test_suite.model_dump_json()
            try:
                self._storage_adapter.upload(
                    self._storage_adapter.default_bucket,
                    artifact_path,
                    suite_json,
                )
            except StorageError as e:
                raise DataGenerationError(
                    message=f"S3 저장 실패: {e}",
                    error_code="TRANSFER_FAILED",
                    details={"original_error": str(e)},
                ) from e

            # 5. DB에 메타데이터 저장 (실패 시 best-effort S3 보상 삭제)
            record = TestSuiteRecord(
                id=suite_id,
                experiment_id=request.experiment_id,
                name=request.suite_name,
                total_cases=total_passed,
                artifact_path=artifact_path,
                system_prompt=request.system_prompt,
                source_document_path=request.source_document_path,
            )
            self._session.add(record)
            try:
                await self._session.commit()
            except SQLAlchemyError as e:
                # best-effort S3 보상 삭제 (orphan 방지)
                try:
                    self._storage_adapter.delete(
                        self._storage_adapter.default_bucket,
                        artifact_path,
                    )
                except Exception:
                    self._logger.warning("s3_cleanup_failed", artifact_path=artifact_path)
                raise DataGenerationError(
                    message=f"DB 저장 실패: {e}",
                    error_code="TRANSFER_FAILED",
                    details={"original_error": str(e)},
                ) from e

            self._logger.info(
                "transfer_to_m2_complete",
                suite_id=str(suite_id),
                total_received=total_received,
                total_passed=total_passed,
                total_excluded=total_excluded,
            )

            # 6. 응답 반환
            return TransferTestCasesResponse(
                suite_id=suite_id,
                artifact_path=artifact_path,
                total_received=total_received,
                total_passed=total_passed,
                total_excluded=total_excluded,
            )

        except DataGenerationError:
            raise  # 도메인 예외 → 그대로 전파

    async def process_batch(
        self,
        experiment_id: UUID,
        suite_name: str,
        items: list[BatchItemRequest],
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> BatchResultResponse:
        """배치 테스트케이스를 생성한다.

        각 item에 대해 generate_test_cases를 순차 호출하고,
        결과 TestCase를 누적하여 TestSuite를 생성한다.
        개별 item 실패 시 로깅 후 스킵 (부분 성공).

        Args:
            experiment_id: 실험 ID.
            suite_name: TestSuite 이름.
            items: 배치 항목 목록.
            progress_callback: 진행률 콜백 (completed, total).

        Returns:
            BatchResultResponse.

        Raises:
            DataGenerationError: 전체 배치 실패 시.
        """
        total = len(items)
        all_test_cases: list[TestCase] = []
        total_cost: float = 0.0
        total_llm_time: float = 0.0
        last_system_prompt: str | None = None
        last_seed_data_path: str | None = None

        try:
            async with measure_time("m1_batch_total", category="system") as total_timer:
                for i, item in enumerate(items):
                    try:
                        # BatchItemRequest → GenerationRequest 변환
                        gen_request = GenerationRequest(
                            template_id=item.template_id,
                            num_questions=item.num_questions,
                            difficulty_distribution=item.difficulty_distribution,
                            domain=item.domain,
                            domain_description=item.domain_description,
                            seed_data_path=item.seed_data_path,
                            language=item.language,
                        )
                        result = await self.generate_test_cases(gen_request)
                        all_test_cases.extend(result.test_cases)
                        last_system_prompt = result.system_prompt
                        last_seed_data_path = item.seed_data_path

                        # 비용 누적
                        if result.estimated_cost_usd is not None:
                            total_cost += result.estimated_cost_usd
                        if result.llm_time_seconds is not None:
                            total_llm_time += result.llm_time_seconds

                    except (DataGenerationError, Exception) as e:
                        self._logger.warning(
                            "batch_item_failed",
                            item_index=i,
                            error=str(e),
                        )
                        # 개별 item 실패 → 스킵 (부분 성공)

                    # 진행률 콜백
                    if progress_callback is not None:
                        progress_callback(i + 1, total)

            # 시스템 시간 = 전체 시간 - item별 LLM 시간 합산
            system_time = total_timer.elapsed - total_llm_time

            # TestSuite 생성 + S3 저장 (전부 실패 시 업로드 건너뜀)
            suite_id = uuid4()
            if all_test_cases:
                test_suite = TestSuite(id=suite_id, name=suite_name, test_cases=all_test_cases)
                artifact_path = f"test-suites/{suite_id}.json"
                suite_json = test_suite.model_dump_json()
                self._storage_adapter.upload(
                    self._storage_adapter.default_bucket,
                    artifact_path,
                    suite_json,
                )
            else:
                artifact_path = ""

            # DB에 메타데이터 저장
            record = TestSuiteRecord(
                id=suite_id,
                experiment_id=experiment_id,
                name=suite_name,
                total_cases=len(all_test_cases),
                artifact_path=artifact_path,
                system_prompt=last_system_prompt,
                source_document_path=last_seed_data_path,
            )
            self._session.add(record)
            await self._session.commit()

            # hotfix_20260415_system_time: task 레이어 DB 'system_time'과 이름 충돌 방지.
            self._logger.info(
                "process_batch_complete",
                suite_id=str(suite_id),
                total_cases=len(all_test_cases),
                pipeline_overhead_sec=round(system_time, 4),
                llm_time=round(total_llm_time, 4),
            )

            return BatchResultResponse(
                suite_id=suite_id,
                artifact_path=artifact_path,
                total_cases=len(all_test_cases),
                generation_time_seconds=round(system_time, 4),
                llm_time_seconds=round(total_llm_time, 4),
                estimated_cost_usd=total_cost if total_cost > 0 else None,
            )
        except DataGenerationError:
            raise
        except Exception as e:
            raise DataGenerationError(
                message=f"배치 생성 실패: {e}",
                error_code="BATCH_GENERATION_FAILED",
                details={"original_error": str(e)},
            ) from e
