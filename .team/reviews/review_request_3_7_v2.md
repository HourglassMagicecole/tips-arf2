# 코드 리뷰 요청 패키지 — Story 3.7 v2

## v1 리뷰 이슈 수정 사항

| 이슈 | 심각도 | 상태 | 수정 내용 |
|------|--------|------|-----------|
| 1 | C | 수정완료 | `ConnectionError`/`TimeoutError`를 먼저 잡아 re-raise하여 `autoretry_for` 정상 동작 (AC-5) |
| 2 | H | 수정완료 | `apply_async()` 실패 시 `status="failed"` 갱신 + `EvaluationError` 전파 |
| 3 | H | 수정완료 | `_init_worker_deps()` 실패 시 fallback DB 연결로 best-effort `status="failed"` 갱신 (AI-C3) |
| 4 | M | 수정완료 | asyncio.run Mock에서 코루틴 `close()` + 신규 테스트 4건 (ConnectionError/TimeoutError re-raise 검증) |
| 5 | L | 수정완료 | 변경 파일 목록 보완 (아래 참조) |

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
| `core/tasks/m2_tasks.py` | 신규+v2수정 | M2 Celery 작업 + autoretry 수정 + _init_worker_deps fallback |
| `modules/m2/schemas.py` | 수정 | TaskStatusResponse, AsyncTaskSubmitResponse, AsyncEvaluationRequest, AsyncRedTeamRequest 추가 |
| `app/api/v1/m2.py` | 수정+v2수정 | 비동기 엔드포인트 + apply_async 보상 로직 |
| `tests/unit/core/test_m2_tasks.py` | 신규+v2수정 | m2_tasks 단위 테스트 (34건) + RuntimeWarning 해결 + re-raise 테스트 4건 |
| `tests/unit/modules/test_m2_schemas.py` | 수정 | 신규 스키마 테스트 추가 (17건) |
| `tests/acceptance/conftest.py` | 신규 | Acceptance 테스트용 DB 초기화 픽스처 |
| `tests/acceptance/test_story_3_7_celery_tasks.py` | 신규(TEA) | AC-1/AC-2/AC-5 인수 테스트 (34건) |
| `tests/acceptance/test_story_3_7_async_api.py` | 신규(TEA) | AC-3/AC-4 인수 테스트 (14건) |
| `tests/acceptance/test_story_3_7_di_wiring.py` | 신규(TEA) | DI 배선 검증 (29건) |

## 품질 검사 결과
- lint: ✅ PASS (ruff + black)
- test: ✅ 2837 passed, 91% 커버리지
- 인수 테스트: 77/77 PASS
- TEA 리뷰: 88/100 (A-, Approve with Comments)

## 리뷰 검증 포인트

- [ ] 이슈 1 수정: ConnectionError/TimeoutError가 래핑되지 않고 그대로 전파되어 autoretry_for가 동작하는가
- [ ] 이슈 2 수정: apply_async() 실패 시 evaluation_run 상태가 "failed"로 갱신되는가
- [ ] 이슈 3 수정: _init_worker_deps() 실패 시 best-effort status="failed" 갱신이 존재하는가
- [ ] 이슈 4 수정: RuntimeWarning "coroutine was never awaited"가 해결되었는가
- [ ] 이슈 5 수정: 변경 파일 목록이 실제 변경과 일치하는가
- [ ] 기존 검증 포인트 유지: 어댑터 패턴, 의존성 방향, APIResponse 형식, 기존 동기 엔드포인트

## 참조 문서
- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- Story 상세: `_bmad-output/implementation-artifacts/3-7-m2-async-celery-tasks.md`
- v1 리뷰 결과: `.team/reviews/review_request_3_7_v1.md`
- M1 Celery 패턴: `core/tasks/m1_tasks.py`

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록:
- 이슈 N: [심각도 C/H/M/L] [파일:라인] [설명]
