# Code Review Request — Story 4.8 v1

## Story 정보
- **Story**: 4.8 — 실시간 진행 모니터링 (FR-M3-007, P1)
- **Story 파일**: `_bmad-output/stories/4.8.md`
- **AC**: 7건 (Celery trial progress, API response extension, schema, M3Service callback, Streamlit UI, trial chart, api_client 호환)

## 변경 파일 목록

### 구현 파일 (6건)
| 파일 | 변경 내용 |
|------|-----------|
| `modules/m3/schemas.py` | `TrialProgressEntry`, `OptimizationProgressResponse` 스키마 추가 (+35줄) |
| `core/tasks/m3_tasks.py` | `_async_execute_optimization`에 trial progress `update_state()` 추가 (+38줄) |
| `app/api/v1/m3.py` | `get_optimization_status()` 반환 타입을 `APIResponse[OptimizationProgressResponse]`로 변경 (+24줄, -8줄) |
| `frontend/pages/4_optimization.py` | Streamlit UI polling에 trial progress 표시 + 차트 연동 (+32줄, -4줄) |
| `frontend/components/charts.py` | `create_trial_progress_chart()` 추가 — Plotly 라인차트 (+59줄) |
| `tests/unit/app/test_m3_routes.py` | `test_returns_progress_info` 응답 구조 변경 대응 (+2줄, -1줄) |

### 인수 테스트 (5파일, Step 1.5 TEA 생성)
| 파일 | 테스트 수 | AC 커버리지 |
|------|----------|------------|
| `tests/acceptance/test_story_4_8_schema.py` | 22 | AC-3 |
| `tests/acceptance/test_story_4_8_celery.py` | 10 | AC-1, AC-4 |
| `tests/acceptance/test_story_4_8_api.py` | 12 | AC-2, AC-3, AC-7 |
| `tests/acceptance/test_story_4_8_ui_chart.py` | 11 | AC-5, AC-6 |
| `tests/acceptance/test_story_4_8_di_wiring.py` | 33 | DI 배선 검증 |

## 품질 검사 결과
- **전체 테스트**: 4435 passed, 4 failed (기존)
- **커버리지**: 86.96% (기준 80% 충족)
- **인수 테스트**: 88/88 PASS
- **린트**: PASS
- **TEA 점수**: 90/100 (A-, Approve with Comments)

## 검증 포인트 (리뷰어 확인 요청)

### Architecture Rules
- [ ] `modules/m3/schemas.py`에서 외부 라이브러리 직접 import 없는지 (어댑터 패턴)
- [ ] `core/tasks/m3_tasks.py`에서 Celery task가 S3 경로만 전달하는지 (대용량 데이터 X)
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는지
- [ ] `APIResponse[OptimizationProgressResponse]` 제네릭 타입이 올바르게 사용되는지

### 구현 품질
- [ ] `TrialProgressEntry` / `OptimizationProgressResponse` Pydantic v2 스키마 정의가 적절한지
- [ ] Celery `update_state()` 호출이 기존 5단계 progress와 호환되는지
- [ ] `create_trial_progress_chart()` Plotly 구현이 적절한지 (빈 데이터 처리, 실패 trial 표시)
- [ ] Streamlit polling 루프에서 session_state 관리가 올바른지

### AC 범위 테이블
| AC | 설명 | 검증 테스트 |
|----|------|------------|
| AC-1 | Celery task에서 trial별 progress 보고 | test_story_4_8_celery.py |
| AC-2 | API 응답에 trial 진행 정보 포함 | test_story_4_8_api.py |
| AC-3 | TrialProgressEntry, OptimizationProgressResponse 정의 | test_story_4_8_schema.py |
| AC-4 | M3Service에서 callback 지원 | test_story_4_8_celery.py |
| AC-5 | Streamlit UI에서 모니터링 | test_story_4_8_ui_chart.py (간접) |
| AC-6 | Trial 메트릭 차트 | test_story_4_8_ui_chart.py |
| AC-7 | api_client 호환성 | test_story_4_8_api.py |

## 참조 문서
- Story: `_bmad-output/stories/4.8.md`
- Architecture: `_bmad-output/planning-artifacts/architecture.md`
- Project Context: `_bmad-output/project-context.md`
- TEA Review: `.team/reports/tea/4.8_review.md`
