# 코드 리뷰 요청 패키지 — Story 3.7 v4

## v3 리뷰 이슈 수정 사항

| 이슈 | 심각도 | 상태 | 수정 내용 |
|------|--------|------|-----------|
| 1 | H | 설계 결정 | 어댑터 계층이 ConnectionError를 도메인 에러로 변환하는 것은 아키텍처 규칙. 네트워크 레벨 ConnectionError는 v3 except 절이 커버. 어댑터 변경은 Story 범위 밖 — 기술 부채 기록 |
| 2 | H | 수정완료 | `_async_run_*` 내부 `except (ConnectionError, TimeoutError)` 절에서 status="failed" 갱신 제거 → 로그만 남기고 re-raise. 재시도 중 상태 불일치 해결 |
| 3 | M | 수정완료 | 인수 테스트에 `_make_mock_asyncio_run`/`_make_mock_asyncio_run_error` 헬퍼 추가. `return_value` → `side_effect` 패턴으로 전환 (10곳). RuntimeWarning 방지 |
| 4 | M | 설계 결정 | 동기 엔드포인트 유지 검증은 TEA가 선택한 접근. Story 3.7에서 동기 엔드포인트 미수정. 범위 밖 |

## v1 → v2 → v3 → v4 이력

- **v1**: CR (C:1, H:2, M:1, L:1) — 5건 전부 수용
- **v2**: CR (H:1, M:2) — 이슈 1 수용, 이슈 2 설계 결정, 이슈 3 거부
- **v3**: CR (H:2, M:2) — 이슈 1 설계 결정, 이슈 2 수용, 이슈 3 수용, 이슈 4 설계 결정
- **v4**: 이슈 2(H)+3(M) 수정 완료 — 이번 리뷰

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
| `core/tasks/m2_tasks.py` | 신규+v2~v4수정 | M2 Celery 작업. autoretry 외부 수정(v2) + 내부 async 수정(v3) + retryable 상태 갱신 제거(v4) |
| `modules/m2/schemas.py` | 수정 | TaskStatusResponse, AsyncTaskSubmitResponse, AsyncEvaluationRequest, AsyncRedTeamRequest 추가 |
| `app/api/v1/m2.py` | 수정+v2수정 | 비동기 엔드포인트 + apply_async 보상 로직 |
| `tests/unit/core/test_m2_tasks.py` | 신규+v2수정 | m2_tasks 단위 테스트 (34건) + RuntimeWarning 해결 + re-raise 테스트 4건 |
| `tests/unit/modules/test_m2_schemas.py` | 수정 | 신규 스키마 테스트 추가 (17건) |
| `tests/acceptance/conftest.py` | 신규 | Acceptance 테스트용 DB 초기화 픽스처 |
| `tests/acceptance/test_story_3_7_celery_tasks.py` | 신규(TEA)+v4수정 | AC-1/AC-2/AC-5 인수 테스트 (34건) + asyncio.run Mock RuntimeWarning 수정 |
| `tests/acceptance/test_story_3_7_async_api.py` | 신규(TEA) | AC-3/AC-4 인수 테스트 (14건) |
| `tests/acceptance/test_story_3_7_di_wiring.py` | 신규(TEA) | DI 배선 검증 (29건) |

## 품질 검사 결과
- lint: ✅ PASS (ruff + black)
- test: ✅ 2837 passed, 91% 커버리지
- 인수 테스트: 77/77 PASS
- TEA 리뷰: 88/100 (A-, Approve with Comments)

## 리뷰 검증 포인트

### v4 핵심 검증 (이번 수정)
- [ ] `_async_run_evaluation` 내부 `except (ConnectionError, TimeoutError)`: status="failed" 갱신이 제거되고 로그+re-raise만 수행하는가
- [ ] `_async_run_redteam` 내부 `except (ConnectionError, TimeoutError)`: 동일하게 status="failed" 갱신이 제거되었는가
- [ ] 재시도 중 status가 "running" 상태를 유지하고, max_retries 초과 시에만 failed가 되는 흐름이 맞는가
- [ ] 인수 테스트의 asyncio.run Mock에서 `_make_mock_asyncio_run`/`_make_mock_asyncio_run_error` 헬퍼를 사용하여 RuntimeWarning이 방지되는가

### 기존 검증 포인트 유지
- [ ] 어댑터 패턴, 의존성 방향, APIResponse 형식, 기존 동기 엔드포인트
- [ ] v1~v3 수정 사항 유지

## autoretry 상태 전이 흐름 (참고)

```
ConnectionError 발생 (내부 async 함수)
  → except (ConnectionError, TimeoutError): 로그만 + re-raise (status 유지: "running")
  → asyncio.run()이 ConnectionError를 그대로 전파
  → run_evaluation 외부 except (ConnectionError, TimeoutError): 로그 + re-raise
  → Celery autoretry_for=(ConnectionError, TimeoutError) 처리
  → 재시도 시작 (status는 여전히 "running")
  → ...
  → max_retries(3) 초과 시 → MaxRetriesExceededError → 외부 except Exception → status="failed"
```

## 참조 문서
- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- Story 상세: `_bmad-output/implementation-artifacts/3-7-m2-async-celery-tasks.md`
- v1~v3 리뷰 결과: `.team/reviews/review_request_3_7_v[1-3].md`

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록:
- 이슈 N: [심각도 C/H/M/L] [파일:라인] [설명]
