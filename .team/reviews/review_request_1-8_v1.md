# 코드 리뷰 요청 패키지 — Story 1.8 v1

## 변경 요약

LLM API 비용 추적 미들웨어(LLMCostTracker)와 성능 계측 유틸리티(measure_time, measure_performance)를 구현했다. LLMCostRecord ORM 모델과 Alembic 마이그레이션도 포함된다. 이는 ADR-008에서 정의한 핵심 인프라이며, 향후 Epic 2~4에서 모든 LLM API 호출에 사용될 예정이다.

## 변경 파일 목록

| 파일 | 변경 유형 | 설명 |
|------|-----------|------|
| `core/models/cost.py` | 신규 | LLMCostRecord ORM 모델 (Base + TimestampMixin 상속, llm_cost_tracking 테이블) |
| `core/middleware/cost_tracker.py` | 신규 | LLMCostTracker 클래스 (track_call, check_budget, _estimate_cost, COST_PER_1K_TOKENS) |
| `core/middleware/performance.py` | 신규 | TimerResult dataclass, measure_time async context manager, measure_performance 데코레이터 |
| `alembic/versions/002_create_llm_cost_tracking_table.py` | 신규 | Alembic 마이그레이션 (llm_cost_tracking 테이블 생성) |
| `core/models/__init__.py` | 수정 | LLMCostRecord re-export 추가 |
| `core/middleware/__init__.py` | 수정 | LLMCostTracker, measure_time, measure_performance re-export + __all__ |
| `tests/unit/core/test_cost_model.py` | 신규 | ORM 모델 단위 테스트 29건 |
| `tests/unit/core/test_cost_tracker.py` | 신규 | LLMCostTracker 단위 테스트 22건 |
| `tests/unit/core/test_performance.py` | 신규 | 성능 계측 단위 테스트 19건 |
| `tests/acceptance/test_story_1_8_llm_cost_tracking.py` | 신규 | ATDD 인수 테스트 77건 (AC-1~6 + DI배선) |

## 품질 검사 결과

- lint: ✅ PASS (ruff check .)
- formatting: ✅ PASS (black .)
- test: ✅ PASS — 1085 passed, 2 failed (Docker 전용, Story 1.8 무관)
- coverage: ✅ 97.57% (80% 기준 초과)
- 인수 테스트: 77/77 PASS
- 단위 테스트: 70/70 PASS (cost_model 29 + cost_tracker 22 + performance 19)
- TEA 테스트 품질 검토: 91/100 (A등급), Approve with Comments

## 리뷰 검증 포인트

아래 항목을 기준으로 코드를 검증하세요:

- [ ] **어댑터 패턴 준수**: 외부 라이브러리가 `core/adapters/` 에서만 import되는가 (이 Story는 core/ 내부만 변경, 외부 라이브러리 import: sqlalchemy, structlog — core 내에서 허용)
- [ ] **내부 스키마 사용**: 모듈 간 데이터 교환이 Pydantic v2 스키마를 경유하는가 (이 Story는 ORM 모델 + 비즈니스 클래스, 모듈 간 교환 아직 없음)
- [ ] **에러 처리 계층**: 도메인 예외가 ARFBaseError 하위 클래스이고 FastAPI 전역 핸들러에서 처리되는가 (CostLimitExceededError 사용, 이미 error_handlers.py에서 429 매핑)
- [ ] **테스트 커버리지**: 80% 이상이고 TDD로 작성되었는가 (97.57%, 신규 파일 100%)
- [ ] **LLM 비용 추적**: LLMCostTracker가 올바르게 구현되었는가 (track_call, check_budget, COST_PER_1K_TOKENS 4모델 + fallback)
- [ ] **성능 계측**: LLM 호출 시간과 시스템 처리 시간이 분리 측정되는가 (category 파라미터: "system" / "llm")
- [ ] **의존성 방향**: app → modules → core 단방향만 사용되는가 (core/ 내부만 변경, 역참조 없음)
- [ ] **Celery 데이터 전달**: S3 파일 경로만 전달하는가 (이 Story에서 Celery 미사용)
- [ ] **APIResponse 형식**: 해당 없음 (이 Story에서 API 엔드포인트 미추가)

## 추가 검증 포인트 (이 Story 고유)

- [ ] **pipeline_run_id FK 보류**: pipeline_runs 테이블 미구현(Epic 5)으로 FK 제약 없이 UUID nullable로 생성했는가
- [ ] **COST_PER_1K_TOKENS 하드코딩**: 클래스 속성으로 4개 모델(gpt-4o, gpt-4o-mini, claude-3-5-sonnet, claude-3-haiku) + _DEFAULT_COST fallback이 올바르게 정의되었는가
- [ ] **비용 계산 공식**: `(input_tokens / 1000) * input_rate + (output_tokens / 1000) * output_rate`, round(, 6) 정밀도
- [ ] **Mock 정책**: DB 세션(AsyncSession), structlog만 Mock. 내부 모듈(LLMCostTracker, LLMCostRecord)은 실제 객체 사용
- [ ] **measure_performance 데코레이터**: 동기/비동기 함수 모두 지원하는가
- [ ] **structlog 이벤트**: track_call → "llm_api_call", measure_time/measure_performance → "performance_measurement"
- [ ] **Alembic 마이그레이션**: down_revision = "001", 테이블명 "llm_cost_tracking", 컬럼 스펙 AC-4와 일치

## 참조 문서 (반드시 읽고 정합성 검증에 활용할 것)

- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md` (ADR-008: 에러 처리 및 로깅 전략, line 889-1111)
- 해당 Story AC: `_bmad-output/implementation-artifacts/1-8-llm-cost-tracking-middleware.md` (AC-1~6, line 13-72)
- 프로젝트 규칙: `CLAUDE.md` (critical_rules, fatal_implications)

## 리뷰 결과 형식

Approved 또는 Changes Requested + 이슈 목록 (심각도 H/M/L 포함):
- 이슈 1: [심각도] [파일:라인] [설명]
- 이슈 2: [심각도] [파일:라인] [설명]
