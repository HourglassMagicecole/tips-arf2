# 코드 리뷰 요청 — Story 4.3 v1

**Story**: 4.3 — 모듈/파라미터 조합 자동 생성 및 Grid Search 실행
**날짜**: 2026-03-02
**리뷰 유형**: 코드 리뷰

---

## 변경 요약

M3 최적화 모듈에 Grid Search 실행 기능을 추가했다. OptimizationRunRecord ORM 모델, M3Service.run_optimization() 순수 최적화 메서드, Celery 비동기 작업(m3.optimize), DB CRUD 독립 함수, API 엔드포인트 3개를 구현했다.

### AC 범위

| AC | 설명 | 구현 상태 |
|----|------|----------|
| AC-1 | Grid Search 실행 (PipelineConfigBuilder → AutoRAGAdapter → OptimizationResult) | 완료 |
| AC-2 | optimization_runs DB 테이블 (ORM 모델, FK, 컬럼, status enum) | 완료 |
| AC-3 | Celery 비동기 최적화 (m3.optimize task, autoretry, on_failure 보상, 시간 측정) | 완료 |

---

## 변경 파일 목록

### 신규 파일 (4개)

| 파일 | 설명 |
|------|------|
| `core/models/optimization_run.py` | OptimizationRunRecord ORM 모델 (12 컬럼, experiment/evaluation_run FK) |
| `core/tasks/m3_tasks.py` | M3 Celery 작업 — run_optimization task, _M3TaskBase(on_failure), _init_m3_worker_deps, _execute_optimization 헬퍼, DB CRUD 독립 async 함수 |
| `tests/unit/core/test_optimization_run_model.py` | ORM 모델 단위 테스트 (29개) |
| `tests/unit/core/test_m3_tasks.py` | Celery 작업 단위 테스트 (19개) |

### 수정 파일 (7개)

| 파일 | 변경 내용 |
|------|----------|
| `core/models/__init__.py` | OptimizationRunRecord export 추가 |
| `modules/m3/schemas.py` | OptimizationStartRequest, OptimizationStartResponse, OptimizationRunResponse 추가 |
| `modules/m3/service.py` | run_optimization() 메서드 추가 (순수 최적화, DB 접근 없음) |
| `app/api/v1/m3.py` | POST /optimization/start (202), GET /optimization/{id} (200), GET /optimization/{id}/status (200) |
| `tests/unit/modules/test_m3_service.py` | run_optimization 테스트 + DI 검증 테스트 추가 |
| `tests/unit/modules/test_m3_schemas.py` | 새 스키마 테스트 추가 |
| `tests/unit/app/test_m3_routes.py` | 새 엔드포인트 테스트 추가 (14개) |

### 인수 테스트 수정 (2개)

| 파일 | 변경 이유 |
|------|----------|
| `tests/acceptance/test_story_4_3_optimization_run.py` | faithfulness → bleu (MetricRegistry에 미등록 메트릭 수정) |
| `tests/acceptance/test_story_4_3_celery_tasks.py` | bind=True 검증 방식 변경 (Celery PromiseProxy 특성) |

---

## 품질 검사 결과

| 항목 | 결과 |
|------|------|
| ruff check | All passed |
| 전체 테스트 | 3349 passed (기존 3180 + 169 신규) |
| 인수 테스트 | 88/88 PASS |
| 커버리지 | 88% (>80% 최소 충족) |
| 회귀 | 0건 (3 failed + 22 errors = 기존 Docker/DB) |
| TEA 점수 | 88/100 (A-, Approve with Comments) |

---

## 핵심 설계 결정

1. **DB 기록 책임 분리**: M3Service.run_optimization()은 순수 최적화만. DB 기록은 Celery 헬퍼 독립 함수(`_create_optimization_run`, `_update_optimization_run`)에서만 수행
2. **on_failure 보상**: optimization_run_id는 task 인자가 아닌 task meta에 저장 → `self.backend.get_task_meta()`로 조회
3. **_init_m3_worker_deps()**: dict 반환 (session_factory, service, storage_adapter, cost_tracker)
4. **PromiseProxy 재바인딩**: `run_optimization = celery_app.tasks[run_optimization.name]`

---

## 리뷰 검증 포인트

- [ ] 어댑터 패턴 준수: AutoRAG CLI 호출이 `core/adapters/autorag_adapter.py`에서만 수행되는가
- [ ] 내부 스키마 사용: 모듈 간 데이터 교환이 Pydantic v2 스키마를 경유하는가
- [ ] 에러 처리 계층: 도메인 예외가 OptimizationError(ARFBaseError) 하위 클래스인가
- [ ] 테스트 커버리지: 88% 이상이고 TDD로 작성되었는가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가
- [ ] Celery 데이터 전달: config JSON만 전달, 대용량 데이터 직접 전달 없는가
- [ ] APIResponse 형식: 모든 API 엔드포인트가 통합 응답 구조를 사용하는가
- [ ] M3Service에 session_factory 미주입: 순수 최적화 로직만 수행하는가
- [ ] on_failure 보상: task meta에서 optimization_run_id를 읽어 status="failed" 갱신하는가

---

## 참조 문서

- 스토리 파일: `_bmad-output/implementation-artifacts/4-3-module-parameter-grid-search.md`
- TEA 리뷰 보고서: `.team/reports/tea/4-3_review.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md` (ADR-004 Celery, ADR-005 어댑터)
- 프로젝트 규칙: `_bmad-output/project-context.md`
