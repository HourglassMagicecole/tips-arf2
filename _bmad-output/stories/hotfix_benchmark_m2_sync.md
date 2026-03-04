# Hotfix: 벤치마크 후 M2 전달 validation_status 미동기화

Status: review

## Story

As a 데이터 엔지니어,
I want 벤치마크 실행 후 UI의 test_cases validation_status가 벤치마크 결과(predicted_labels)와 동기화되기를,
so that 벤치마크 완료 후 "테스트 실행으로 전달" 버튼이 정상 동작한다.

## 버그 상세

**현상**: Streamlit UI에서 합성 데이터 생성 -> 벤치마크 실행 -> M2 전달 순서로 진행하면 "전달할 PASSED 상태의 TestCase가 없습니다" 에러 발생.

**근본 원인**:
1. 벤치마크 API(`POST /api/v1/m1/benchmark`)가 내부적으로 `validate_test_cases()`를 호출하여 각 TestCase의 `validation_status`를 PASSED/FAILED로 변경
2. `BenchmarkResult` 응답에는 `predicted_labels`(문자열 리스트)만 포함하고, 변경된 test_cases 객체를 반환하지 않음
3. Streamlit UI의 `benchmark_test_cases`는 `gen_data["test_cases"]`의 참조이며, 벤치마크 후에도 여전히 `validation_status=PENDING` 상태로 남음
4. M2 전달(`transfer_to_m2`)이 `validation_status == PASSED`만 필터링 -> 0건 -> 에러

**수정 범위**: `frontend/pages/2_data_generation.py` 725~728줄, 4줄 추가

## Acceptance Criteria

### AC-1: 벤치마크 후 M2 전달이 정상 동작한다

```gherkin
Given 합성 데이터가 생성되어 test_cases가 session_state에 존재하고
  And 모든 test_cases의 validation_status가 PENDING이고
  And 골드 레이블이 입력되어 있을 때
When 벤치마크를 실행하고 성공 응답(predicted_labels 포함)을 받은 후
  And "테스트 실행으로 전달" 버튼을 클릭하면
Then benchmark_test_cases의 각 항목의 validation_status가 predicted_labels 값(PASSED/FAILED)으로 업데이트되어 있고
  And M2 전달 API가 PASSED 상태의 TestCase를 정상적으로 수신하고
  And "전달할 PASSED 상태의 TestCase가 없습니다" 에러가 발생하지 않는다
```

## Tasks / Subtasks

- [x] Task 1: 벤치마크 성공 후 validation_status 동기화 코드 추가 (AC: #1)
  - 파일: `frontend/pages/2_data_generation.py` 725~728줄
  - `bm_result["data"]["predicted_labels"]`를 사용하여 `benchmark_test_cases`의 각 항목의 `validation_status`를 업데이트
  - `benchmark_test_cases`는 `gen_data["test_cases"]`의 dict 참조이므로, in-place 수정이 `st.session_state["generation_result"]`에 자동 반영됨
  - 수정 코드:
    ```python
    # 기존 (725-728줄)
    if bm_result.get("data"):
        st.session_state["benchmark_result"] = bm_result["data"]
        st.success("벤치마크 완료!")
        st.rerun()

    # 수정 후
    if bm_result.get("data"):
        st.session_state["benchmark_result"] = bm_result["data"]
        # 벤치마크 결과의 predicted_labels로 test_cases validation_status 동기화
        predicted = bm_result["data"].get("predicted_labels", [])
        if predicted and len(predicted) == len(benchmark_test_cases):
            for i, tc in enumerate(benchmark_test_cases):
                tc["validation_status"] = predicted[i]
        st.success("벤치마크 완료!")
        st.rerun()
    ```

- [x] Task 2: 단위 테스트 작성 (AC: #1)
  - 파일: `tests/unit/frontend/test_benchmark_ui.py` (기존 파일 활용 또는 신규)
  - 테스트 시나리오:
    1. 벤치마크 성공 후 `benchmark_test_cases`의 `validation_status`가 `predicted_labels`로 업데이트되는지 검증
    2. `predicted_labels` 길이가 `benchmark_test_cases` 길이와 불일치할 때 업데이트를 건너뛰는지 검증
    3. `predicted_labels`가 빈 리스트일 때 업데이트를 건너뛰는지 검증

## Dev Notes

### 앵커 포인트

| 항목 | 파일 | 라인 | 설명 |
|------|------|------|------|
| benchmark_test_cases 할당 | `frontend/pages/2_data_generation.py` | 650 | `benchmark_test_cases = gen_data["test_cases"]` — dict 참조 |
| gen_data 출처 | `frontend/pages/2_data_generation.py` | 641 | `gen_data = st.session_state["generation_result"]["data"]` |
| 벤치마크 성공 분기 | `frontend/pages/2_data_generation.py` | 725-728 | 수정 대상 코드 |
| M2 전달 시 test_cases 사용 | `frontend/pages/2_data_generation.py` | 798 | `"test_cases": benchmark_test_cases` |
| PASSED 필터링 | `modules/m1/service.py` | 514 | `passed_cases = [tc for tc in request.test_cases if tc.validation_status == ValidationStatus.PASSED]` |
| NO_PASSED 에러 | `modules/m1/service.py` | 520-527 | `"전달할 PASSED 상태의 TestCase가 없습니다"` |
| BenchmarkResult 스키마 | `modules/m1/schemas.py` | 235-251 | `predicted_labels: list[str]` 필드 포함 |
| BenchmarkResult.predicted_labels | `modules/m1/schemas.py` | 251 | `predicted_labels: list[str]` — PASSED/FAILED 문자열 리스트 |

### 핵심 메커니즘

- `benchmark_test_cases`는 `gen_data["test_cases"]`의 참조(Python dict list). in-place 수정 시 `st.session_state["generation_result"]["data"]["test_cases"]`에 자동 반영됨.
- `predicted_labels`는 `BenchmarkResult` 스키마의 `list[str]` 필드로, `validate_test_cases()`가 각 TestCase에 대해 판정한 PASSED/FAILED 문자열을 순서대로 담고 있음.
- 길이 불일치 가드(`len(predicted) == len(benchmark_test_cases)`)를 추가하여 인덱스 에러 방지.

### Regression 체크리스트

- [ ] 기존 벤치마크 실행 흐름 정상 동작
- [ ] 벤치마크 결과 시각화(F1, Confusion Matrix) 정상 표시
- [ ] M2 전달 후 성공 메시지 정상 표시
- [ ] predicted_labels 없는 응답(이전 버전 호환)에서 에러 없음

### References

- [Source: .team/decisions.md#BUG_TRIAGE] 벤치마크 후 M2 전달 실패 버그 트리아지 기록
- [Source: modules/m1/schemas.py#BenchmarkResult] predicted_labels 스키마 정의
- [Source: modules/m1/service.py#transfer_to_m2] PASSED 필터링 로직
- [Source: frontend/pages/2_data_generation.py#650] benchmark_test_cases 할당
- [Source: frontend/pages/2_data_generation.py#725-728] 수정 대상 코드

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6 (claude-opus-4-6)

### Completion Notes List

- Task 1: `_sync_validation_status()` 헬퍼 함수를 `frontend/pages/data_generation_helpers.py`로 분리하여 테스트 가능성 확보. `2_data_generation.py`의 벤치마크 성공 분기(726-732줄)에서 이 함수를 호출하여 `predicted_labels`로 `benchmark_test_cases`의 `validation_status`를 in-place 업데이트.
- Task 2: 3개 단위 테스트 작성 — (1) 정상 동기화, (2) 길이 불일치 시 스킵, (3) 빈 리스트 시 스킵. TDD red-green 사이클 준수.
- 기존 테스트 7건 + 신규 테스트 3건 = 10건 전체 통과
- ruff check: PASS
- 전체 커버리지: 86.09% (80% 이상 충족)
- pre-existing 실패 4건 (이전 NFR-P02 핫픽스의 unstaged 변경으로 인한 `TestBenchmarkResult` 스키마 테스트) — 이번 핫픽스와 무관

### Change Log

- 2026-03-04: 벤치마크 후 validation_status 동기화 핫픽스 구현 + 테스트 3건 추가

### File List

- `frontend/pages/2_data_generation.py` (수정: import 추가 + 동기화 호출 3줄)
- `frontend/pages/data_generation_helpers.py` (신규: _sync_validation_status 헬퍼 함수)
- `tests/unit/frontend/test_benchmark_ui.py` (수정: TestSyncValidationStatus 클래스 3개 테스트 추가)
