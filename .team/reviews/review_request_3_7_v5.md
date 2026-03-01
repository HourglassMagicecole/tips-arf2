# 코드 리뷰 요청 패키지 — Story 3.7 v5

## v4 리뷰 이슈 수정 사항

| 이슈 | 심각도 | 상태 | 수정 내용 |
|------|--------|------|-----------|
| 1 | H | 수정완료 | `_M2TaskBase` 클래스 추가. `on_failure` 콜백에서 DB status="failed" 갱신. 두 task에 `base=_M2TaskBase` 적용. 재시도 소진 시 "running" 잔존 해결 |
| 2 | H | 수정완료 | `_async_run_redteam` + 외부 `run_redteam`에 `except (PromptfooExecutionError, PromptfooTimeoutError)` 전용 분기 추가. 원래 예외 타입 보존 |
| 3 | M | 설계 결정 | 동기 엔드포인트 테스트 — v3에서 이미 판정. 범위 밖 |

## v1 → v5 이력

| 라운드 | 결과 | 이슈 | 수용 | 설계 결정 | 거부 |
|--------|------|------|------|-----------|------|
| v1 | CR | C:1,H:2,M:1,L:1 | 5 | 0 | 0 |
| v2 | CR | H:1,M:2 | 1 | 1 | 1 |
| v3 | CR | H:2,M:2 | 2 | 2 | 0 |
| v4 | CR | H:2,M:1 | 2 | 1 | 0 |
| v5 | 이번 리뷰 | — | — | — | — |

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
| `core/tasks/m2_tasks.py` | 신규+v2~v5수정 | M2 Celery 작업. _M2TaskBase(on_failure), autoretry 수정, PromptfooError 전용 분기, retryable 상태 갱신 제거 |
| `modules/m2/schemas.py` | 수정 | TaskStatusResponse, AsyncTaskSubmitResponse, AsyncEvaluationRequest, AsyncRedTeamRequest 추가 |
| `app/api/v1/m2.py` | 수정+v2수정 | 비동기 엔드포인트 + apply_async 보상 로직 |
| `tests/unit/core/test_m2_tasks.py` | 신규+v2~v5수정 | m2_tasks 단위 테스트 (42건: 기존 28+v2 4건+v5 8건 추가+기존 2건 제거) |
| `tests/unit/modules/test_m2_schemas.py` | 수정 | 신규 스키마 테스트 추가 (17건) |
| `tests/acceptance/conftest.py` | 신규 | Acceptance 테스트용 DB 초기화 픽스처 |
| `tests/acceptance/test_story_3_7_celery_tasks.py` | 신규(TEA)+v4수정 | AC-1/AC-2/AC-5 인수 테스트 (34건) + asyncio.run Mock RuntimeWarning 수정 |
| `tests/acceptance/test_story_3_7_async_api.py` | 신규(TEA) | AC-3/AC-4 인수 테스트 (14건) |
| `tests/acceptance/test_story_3_7_di_wiring.py` | 신규(TEA) | DI 배선 검증 (29건) |

## 품질 검사 결과
- lint: ✅ PASS (ruff + black)
- test: ✅ 2845 passed, 91% 커버리지
- 인수 테스트: 77/77 PASS
- TEA 리뷰: 88/100 (A-, Approve with Comments)

## 리뷰 검증 포인트

### v5 핵심 검증 (이번 수정)
- [ ] `_M2TaskBase.on_failure`이 evaluation_run_id를 추출하여 status="failed"를 갱신하는가
- [ ] `run_evaluation`과 `run_redteam` 데코레이터에 `base=_M2TaskBase`가 설정되어 있는가
- [ ] max_retries 초과 시 Celery가 on_failure를 호출하여 DB status가 "failed"로 확정되는가
- [ ] `_async_run_redteam`에서 `PromptfooExecutionError`/`PromptfooTimeoutError`가 래핑 없이 re-raise되는가
- [ ] 외부 `run_redteam`에서도 동일하게 PromptfooError가 래핑 없이 re-raise되는가

### 전체 예외 처리 흐름 요약

```
_async_run_evaluation / _async_run_redteam 내부:
  1. except (RedTeamError, EvaluationError): → status="failed" + re-raise (도메인 에러)
  2. except (PromptfooExecutionError, PromptfooTimeoutError): → status="failed" + re-raise (redteam만, 원인 보존)
  3. except (ConnectionError, TimeoutError): → 로그만 + re-raise (재시도 가능)
  4. except Exception: → status="failed" + 도메인 에러로 래핑

run_evaluation / run_redteam 외부:
  1. except (ConnectionError, TimeoutError): → 로그 + re-raise (Celery autoretry)
  2. except (EvaluationError | RedTeamError): → 로그 + re-raise
  3. except (PromptfooExecutionError, PromptfooTimeoutError): → 로그 + re-raise (redteam만)
  4. except Exception: → 도메인 에러로 래핑

on_failure (max_retries 초과 시):
  → _M2TaskBase.on_failure → _init_worker_deps → status="failed" (best-effort)
```

### 기존 검증 포인트 유지
- [ ] 어댑터 패턴, 의존성 방향, APIResponse 형식
- [ ] v1~v4 수정 사항 유지

## 참조 문서
- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- Story 상세: `_bmad-output/implementation-artifacts/3-7-m2-async-celery-tasks.md`
- v1~v4 리뷰 결과: `.team/reviews/review_request_3_7_v[1-4].md`

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록:
- 이슈 N: [심각도 C/H/M/L] [파일:라인] [설명]
