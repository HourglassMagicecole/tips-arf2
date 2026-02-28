"""M1 모듈 API 엔드포인트.

템플릿 관리, 합성 테스트케이스 생성, 시드 데이터 업로드 API를 제공한다.
M1Service, TemplateService는 요청별 AsyncSession에서 직접 생성한다.
"""

from datetime import datetime, timezone
from pathlib import PurePosixPath
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import (
    get_autorag_adapter,
    get_cost_tracker,
    get_db_session,
    get_ragas_adapter,
    get_settings,
    get_storage_adapter,
)
from core.adapters.autorag_adapter import AutoRAGAdapter
from core.adapters.ragas_adapter import RAGASAdapter
from core.adapters.storage_adapter import StorageAdapter
from core.config import Settings
from core.exceptions import DataGenerationError
from core.middleware.cost_tracker import LLMCostTracker
from core.schemas.response import APIResponse
from modules.m1.schemas import (
    GenerationRequest,
    GenerationResponse,
    TemplateListResponse,
    TemplateResponse,
    ValidateRequest,
    ValidationResult,
)
from modules.m1.service import M1Service
from modules.m1.templates import TemplateService
from modules.m1.validator import M1Validator

router = APIRouter()

# 시드 데이터 지원 확장자
_ALLOWED_EXTENSIONS = {".txt", ".pdf", ".md", ".json"}


@router.get("/templates")
async def list_templates(
    agent_type: str | None = None,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateListResponse]:
    """템플릿 목록을 조회한다.

    Args:
        agent_type: Agent 유형 필터 (선택). 예: "역량진단", "상담", "학습멘토".
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateListResponse]: 템플릿 목록.
    """
    service = TemplateService(session)
    templates = await service.list_templates(agent_type=agent_type)
    return APIResponse(
        status="success",
        data=TemplateListResponse(templates=templates, total=len(templates)),
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.get("/templates/{template_id}")
async def get_template(
    template_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[TemplateResponse]:
    """특정 템플릿을 조회한다.

    Args:
        template_id: 템플릿 UUID.
        session: DB 세션 (DI 주입).

    Returns:
        APIResponse[TemplateResponse]: 단일 템플릿.

    Raises:
        DataGenerationError: 존재하지 않는 template_id → 400 에러.
    """
    service = TemplateService(session)
    template = await service.get_template(template_id)
    return APIResponse(
        status="success",
        data=template,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/generate")
async def generate_test_cases(
    request: GenerationRequest,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
    autorag_adapter: AutoRAGAdapter = Depends(get_autorag_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
) -> APIResponse[GenerationResponse]:
    """합성 테스트케이스를 생성한다.

    Args:
        request: 생성 요청 (template_id, test_type, num_questions 등).
        session: DB 세션 (DI 주입).
        autorag_adapter: AutoRAG 어댑터 (DI 주입).
        cost_tracker: LLM 비용 추적기 (DI 주입).
        storage_adapter: S3 스토리지 어댑터 (DI 주입).

    Returns:
        APIResponse[GenerationResponse]: 생성 결과.
    """
    service = M1Service(session, autorag_adapter, cost_tracker, storage_adapter)
    result = await service.generate_test_cases(request)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/seed-data")
async def upload_seed_data(
    file: UploadFile,
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> APIResponse[dict]:
    """시드 데이터를 S3에 업로드한다.

    업로드된 파일을 S3의 datasets/{uuid}/ 경로에 저장하고 S3 경로를 반환한다.
    이후 GenerationRequest.seed_data_path에 사용 가능.

    Args:
        file: 업로드할 파일.
        storage_adapter: S3 스토리지 어댑터 (DI 주입).
        settings: 앱 설정 (DI 주입).

    Returns:
        APIResponse[dict]: {"s3_path": "datasets/{uuid}/filename"}.

    Raises:
        DataGenerationError: 지원하지 않는 파일 형식.
    """
    # 확장자 검증
    filename = file.filename or "unknown"
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in _ALLOWED_EXTENSIONS:
        raise DataGenerationError(
            message=f"지원하지 않는 파일 형식입니다: {suffix}. 지원: {_ALLOWED_EXTENSIONS}",
            error_code="UNSUPPORTED_FILE_TYPE",
            details={"filename": filename, "extension": suffix},
        )

    # S3 업로드 — 기본 버킷은 Settings에서 DI로 주입받는다
    upload_id = str(uuid4())
    s3_key = f"datasets/{upload_id}/{filename}"
    content = await file.read()
    storage_adapter.upload(settings.s3_bucket_name, s3_key, content)

    return APIResponse(
        status="success",
        data={"s3_path": s3_key},
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )


@router.post("/validate")
async def validate_test_cases(
    request: ValidateRequest,
    ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
) -> APIResponse[ValidationResult]:
    """테스트케이스 품질 검증을 실행한다.

    Args:
        request: 검증 요청 (test_cases 목록).
        ragas_adapter: RAGAS 어댑터 (DI 주입).
        cost_tracker: LLM 비용 추적기 (DI 주입).

    Returns:
        APIResponse[ValidationResult]: 검증 결과.
    """
    validator = M1Validator(ragas_adapter, cost_tracker)
    result = await validator.validate_test_cases(request.test_cases)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
