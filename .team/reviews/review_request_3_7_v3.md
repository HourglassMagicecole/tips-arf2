# 코드 리뷰 요청 패키지 — Story 3.7 v3

## v2 리뷰 이슈 수정 사항

| 이슈 | 심각도 | 상태 | 수정 내용 |
|------|--------|------|-----------|
| 1 | H | 수정완료 | `_async_run_evaluation`/`_async_run_redteam` 내부에 `except (ConnectionError, TimeoutError)` 절 추가 — status="failed" 갱신 후 래핑 없이 re-raise하여 autoretry_for 완전 활성화 |
| 2 | M | 설계 결정 | asyncio.run Mock 패턴은 M1 동일 구조적 한계. 테스트 변경 없음 |
| 3 | M | 거부 | 변경 파일 목록의 이전 Story 파일은 git status의 미커밋 변경이며 Story 3.7 범위가 아님 |

## v1 → v2 → v3 이력

- **v1**: CR (C:1, H:2, M:1, L:1) — 5건 전부 수용
- **v2**: CR (H:1, M:2) — 이슈 1 수용, 이슈 2 설계 결정, 이슈 3 거부
- **v3**: 이슈 1(H) 수정 완료 — 이번 리뷰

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
| `core/tasks/m2_tasks.py` | 신규+v2수정+v3수정 | M2 Celery 작업 + autoretry 외부 수정(v2) + 내부 async 함수 수정(v3) + _init_worker_deps fallback |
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

### v3 핵심 검증 (이번 수정)
- [ ] `_async_run_evaluation` 내부 except 체인: `except EvaluationError` → `except (ConnectionError, TimeoutError)` → `except Exception as e` 순서가 올바른가
- [ ] `_async_run_redteam` 내부 except 체인: `except (RedTeamError, EvaluationError)` → `except (ConnectionError, TimeoutError)` → `except Exception as e` 순서가 올바른가
- [ ] ConnectionError/TimeoutError가 내부 async 함수에서 래핑되지 않고 그대로 전파되는가
- [ ] 래핑 없이 re-raise되므로 asyncio.run() → 외부 sync 함수의 `except (ConnectionError, TimeoutError): raise` → Celery autoretry_for 경로가 활성화되는가
- [ ] 내부 async 함수에서도 ConnectionError/TimeoutError 발생 시 status="failed" 갱신이 수행되는가

### 기존 검증 포인트 유지
- [ ] 어댑터 패턴, 의존성 방향, APIResponse 형식, 기존 동기 엔드포인트
- [ ] v1 이슈 1~5 수정 유지, v2 이슈 2(설계 결정) 문서화

## autoretry 경로 전체 흐름 (참고)

```
ConnectionError 발생 (예: RAGAS API 호출 중)
  → _async_run_evaluation 내 except (ConnectionError, TimeoutError): raise  [v3 추가]
  → asyncio.run()이 ConnectionError를 그대로 전파
  → run_evaluation 내 except (ConnectionError, TimeoutError): raise  [v2 추가]
  → Celery autoretry_for=(ConnectionError, TimeoutError) 처리
  → 지수 백오프로 재시도 (max_retries=3)
```

## 참조 문서
- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- Story 상세: `_bmad-output/implementation-artifacts/3-7-m2-async-celery-tasks.md`
- v1 리뷰 결과: `.team/reviews/review_request_3_7_v1.md`
- v2 리뷰 결과: `.team/reviews/review_request_3_7_v2.md`
- M1 Celery 패턴: `core/tasks/m1_tasks.py`

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록:
- 이슈 N: [심각도 C/H/M/L] [파일:라인] [설명]
