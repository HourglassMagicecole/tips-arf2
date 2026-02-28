"""도메인 예외 클래스 계층.

ARFBaseError 최상위 예외와 모듈별/인프라 예외 클래스를 정의한다.
모든 도메인 예외는 ARFBaseError를 상속하며,
전역 에러 핸들러(app/error_handlers.py)에서 HTTP 응답으로 변환된다.

예외 계층:
    Exception
    └── ARFBaseError (message, error_code, details)
        ├── DataGenerationError          → HTTP 400
        ├── ValidationError              → HTTP 400
        ├── EvaluationError              → HTTP 400
        ├── RedTeamError                 → HTTP 400
        ├── OptimizationError            → HTTP 400
        ├── PipelineError                → HTTP 400
        ├── StorageError                 → HTTP 502
        ├── ExternalServiceError         → HTTP 502
        │   ├── PromptfooExecutionError  → HTTP 502
        │   ├── PromptfooTimeoutError    → HTTP 502
        │   └── LLMAPIError              → HTTP 502
        └── CostLimitExceededError       → HTTP 429
"""


class ARFBaseError(Exception):
    """최상위 도메인 예외 클래스.

    모든 도메인 예외는 이 클래스를 상속한다.
    message, error_code, details 필드를 포함하여
    전역 에러 핸들러에서 통합 에러 응답으로 변환할 수 있다.
    """

    def __init__(
        self,
        message: str,
        error_code: str,
        details: dict | None = None,
    ) -> None:
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)


# --- 모듈별 예외 ---


class DataGenerationError(ARFBaseError):
    """M1 합성데이터 생성 실패."""


class ValidationError(ARFBaseError):
    """M1 품질 검증 실패."""


class EvaluationError(ARFBaseError):
    """M2 평가 실행 실패."""


class RedTeamError(ARFBaseError):
    """M2 RED팀 테스트 실패."""


class OptimizationError(ARFBaseError):
    """M3 최적화 실행 실패."""


class PipelineError(ARFBaseError):
    """파이프라인 오케스트레이션 실패."""


# --- 인프라 예외 ---


class StorageError(ARFBaseError):
    """S3/MinIO 스토리지 접근 실패."""


class ExternalServiceError(ARFBaseError):
    """외부 서비스(LLM API, AutoRAG 등) 호출 실패."""


class PromptfooExecutionError(ExternalServiceError):
    """Promptfoo CLI 실행 실패."""


class PromptfooTimeoutError(ExternalServiceError):
    """Promptfoo CLI 타임아웃."""


class LLMAPIError(ExternalServiceError):
    """LLM API 호출 실패."""


class CostLimitExceededError(ARFBaseError):
    """LLM API 비용 상한 초과."""
