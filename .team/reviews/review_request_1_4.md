# Story 1.4 코드 리뷰 요청

## 변경 요약
Story 1.4: 내부 표준 스키마 정의 (TestCase, EvaluationResult, OptimizationResult, Pipeline)

Pydantic v2 기반 18개 내부 표준 데이터 스키마 정의. 모듈 간 데이터 교환의 기본 단위를 구성.

## 변경 파일

### 신규 소스 (4개)
- `core/schemas/test_case.py` — TestType, ValidationStatus, TestCaseInput, TestCaseExpectedOutput, TestCaseMetadata, TestCase, TestSuite (7 모델)
- `core/schemas/evaluation_result.py` — MetricScores, SecurityFinding, EvaluationResult, EvaluationSummary (4 모델)
- `core/schemas/optimization_result.py` — TrialResult, WeakPoint, SuggestedTestCase, OptimizationResult (4 모델)
- `core/schemas/pipeline.py` — PipelineStage, PipelineConfig, PipelineStatus (3 모델)

### 수정 소스 (1개)
- `core/schemas/__init__.py` — 18개 신규 스키마 export 추가 (총 20개)

### 신규 테스트 (6개)
- `tests/acceptance/test_story_1_4_internal_schemas.py` — 66개 인수 테스트
- `tests/unit/core/test_schemas_test_case.py` — 30개 단위 테스트
- `tests/unit/core/test_schemas_evaluation_result.py` — 18개 단위 테스트
- `tests/unit/core/test_schemas_optimization_result.py` — 11개 단위 테스트
- `tests/unit/core/test_schemas_pipeline.py` — 22개 단위 테스트
- `tests/unit/core/test_schemas_init.py` — 7개 단위 테스트

## 품질 검사 결과
- 테스트: 577 passed (2 failed + 8 errors는 기존 Docker-in-Docker 이슈)
- 커버리지: 95.71% (기준: 80%)
- 린트: All checks passed
- TEA 검토: Approved (92/100), Mock 0건

## 검증 포인트
- [ ] Pydantic v2 규칙: model_config 사용, class Config 금지, field_validator 사용
- [ ] Python 3.10+ 타입 힌트: `X | Y` 통일 (Optional[X] 미사용)
- [ ] 필드 정의가 architecture.md ADR-002와 일치하는지
- [ ] FR-M1-006 TestCase 스키마 준수 (id, input.query, input.context, expected_output, test_type, metadata, validation_status)
- [ ] 유효성 검증: MetricScores 0.0~1.0, PipelineStatus progress 0~100, TestSuite min 1 TestCase
- [ ] __init__.py export: 20개 이름 (기존 2 + 신규 18)
- [ ] 의존성 방향: core 내부만 (외부 의존 없음)
- [ ] Mock 미사용: 모든 테스트에서 실제 Pydantic 모델 인스턴스 사용

## 참조 문서
- 스토리 파일: `_bmad-output/implementation-artifacts/1-4-internal-standard-schemas.md`
- architecture.md: ADR-002 (데이터 아키텍처)
- prd.md: FR-M1-006
