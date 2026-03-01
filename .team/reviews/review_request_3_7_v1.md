# 코드 리뷰 요청 패키지 — Story 3.7 v1

## 변경 요약
M2 테스트 자동화 모듈의 비동기 실행 기능을 구현했다. Celery 작업 2개(run_evaluation, run_redteam), 비동기 엔드포인트 3개(evaluate/async, redteam/async, tasks/{task_id}/status), Pydantic 스키마 4개를 추가했다.

## AC 범위

| AC | 설명 | 구현 파일 |
|----|------|-----------|
| AC-1 | RAGAS 평가 Celery 작업 | core/tasks/m2_tasks.py |
| AC-2 | Promptfoo RED팀 Celery 작업 | core/tasks/m2_tasks.py |
| AC-3 | 작업 상태 조회 API | app/api/v1/m2.py |
| AC-4 | 비동기 실행 엔드포인트 | app/api/v1/m2.py |
| AC-5 | 지수 백오프 재시도 | core/tasks/m2_tasks.py |

## 변경 파일 목록

| 파일 | 변경 유형 | 설명 |
|------|-----------|------|
| `core/tasks/m2_tasks.py` | 신규 | M2 Celery 작업: run_evaluation, run_redteam, _init_worker_deps |
| `modules/m2/schemas.py` | 수정 | TaskStatusResponse, AsyncTaskSubmitResponse, AsyncEvaluationRequest, AsyncRedTeamRequest 추가 |
| `app/api/v1/m2.py` | 수정 | GET /tasks/{task_id}/status, POST /evaluate/async, POST /redteam/async 엔드포인트 추가 |
| `tests/unit/core/test_m2_tasks.py` | 신규 | m2_tasks 단위 테스트 (30건) |
| `tests/unit/modules/test_m2_schemas.py` | 수정 | 신규 스키마 테스트 추가 (17건) |
| `tests/acceptance/conftest.py` | 신규 | Acceptance 테스트용 DB 초기화 픽스처 |

## 품질 검사 결과
- lint: ✅ PASS (ruff + black)
- test: ✅ 2707 passed, 91.01% 커버리지
- 인수 테스트: 77/77 PASS
- TEA 리뷰: 88/100 (A-, Approve with Comments)

## 리뷰 검증 포인트

- [ ] 어댑터 패턴 준수: 외부 라이브러리가 `core/adapters/`에서만 import되는가
- [ ] 내부 스키마 사용: 모듈 간 데이터 교환이 Pydantic v2 스키마를 경유하는가
- [ ] 에러 처리 계층: 도메인 예외가 ARFBaseError 하위 클래스이고 전역 핸들러에서 처리되는가
- [ ] Celery 데이터 전달: S3 파일 경로/설정값만 전달하고 대용량 데이터를 직접 전달하지 않는가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가 (ADR-003: cross-module import 금지)
- [ ] APIResponse 형식: 모든 API 엔드포인트가 통합 응답 구조를 사용하는가
- [ ] Worker DI 패턴: M1(core/tasks/m1_tasks.py) 패턴과 일관적인가
- [ ] Mock 규칙: 단위 테스트에서 내부 모듈(M2Evaluator, M2Service, M2RedTeamRunner)을 직접 Mock하지 않는가
- [ ] AI-T1: _init_worker_deps() 헬퍼가 5-tuple을 반환하고 두 작업에서 공유되는가
- [ ] AI-P2: Mock에 spec=TargetClass 사용되는가
- [ ] AI-C3: 작업 실패 시 EvaluationRunRecord status="failed" 갱신이 보장되는가
- [ ] 기존 동기 엔드포인트(POST /evaluate, POST /redteam) 유지 확인

## 참조 문서 (반드시 읽고 정합성 검증에 활용할 것)
- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md` (ADR-004 Celery Canvas, ADR-006 큐 라우팅)
- Story 상세: `_bmad-output/implementation-artifacts/3-7-m2-async-celery-tasks.md`
- M1 Celery 패턴: `core/tasks/m1_tasks.py` (참조 구현)
- Celery 앱 설정: `core/tasks/celery_app.py` (큐/어노테이션 설정)

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록:
- 이슈 N: [심각도 C/H/M/L] [파일:라인] [설명]
