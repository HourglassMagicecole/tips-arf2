---
title: '전문가 벤치마크 평가 UI 및 API'
slug: 'expert-benchmark-evaluation'
created: '2026-03-04'
status: 'review'
stepsCompleted: [1, 2, 3]
tech_stack: [FastAPI, Streamlit, Pydantic v2, Plotly, pytest, httpx]
files_to_modify:
  - modules/m1/schemas.py
  - app/api/v1/m1.py
  - frontend/api_client.py
  - frontend/pages/2_data_generation.py
  - frontend/components/charts.py
code_patterns:
  - 'APIResponse[T] 래퍼 + metadata timestamp'
  - 'Depends(get_ragas_adapter) + Depends(get_cost_tracker) DI'
  - 'M1ApiClient._request("POST", path, json=data)'
  - 'st.session_state["key"] 명시적 초기화'
  - 'try: client.method() except ApiClientError as e: st.error(e.message)'
  - 'go.Figure() Plotly 차트 → st.plotly_chart(fig)'
test_patterns:
  - 'app.dependency_overrides[dep] = lambda: mock for API tests'
  - 'MagicMock(spec=RAGASAdapter) for external service mocks'
  - 'AppTest.from_file() + patch API client for Streamlit tests'
  - '@pytest.mark.asyncio for async validator tests'
---

# Tech-Spec: 전문가 벤치마크 평가 UI 및 API

**Created:** 2026-03-04

## Overview

### Problem Statement

M1 모듈의 `benchmark_accuracy()` 로직(Precision/Recall/F1 계산, NFR-P02 충족 판정)은 구현되어 있지만, 이를 실제로 호출할 수 있는 API 엔드포인트와 전문가 레이블 입력 UI가 없다. 따라서 NFR-P02(합성데이터 검증 정확도 F1 >= 0.9)를 실제로 검증할 수 없는 상태이다.

### Solution

1. 벤치마크 API 엔드포인트(`POST /api/v1/m1/benchmark`)를 추가하여 기존 `benchmark_accuracy()` 메서드를 노출한다.
2. 기존 M1 Streamlit 페이지에 전문가 평가 섹션을 추가하여 골드 레이블 입력(개별 체크 + CSV/JSON 업로드)과 벤치마크 결과 시각화(Confusion Matrix, F1/P/R, 케이스별 상세 비교)를 제공한다.

### Scope

**In Scope:**
- `POST /api/v1/m1/benchmark` API 엔드포인트
- `BenchmarkRequest` Pydantic v2 스키마
- `M1ApiClient.run_benchmark()` 클라이언트 메서드
- Streamlit UI: 전문가 레이블 개별 체크 입력
- Streamlit UI: CSV/JSON 골드 레이블 일괄 업로드
- 결과 시각화: Confusion Matrix 차트
- 결과 시각화: F1/Precision/Recall 수치 표시
- 결과 시각화: 테스트케이스별 시스템 판정 vs 전문가 판정 상세 비교
- 기존 `2_data_generation.py` 페이지에 섹션으로 추가

**Out of Scope:**
- 골드 스탠다드 데이터셋 자체 제작/배포
- NFR-P04 (M2 테스트 정확도) 벤치마크
- 벤치마크 결과 DB 영속화 (향후 확장)

## Context for Development

### Codebase Patterns

**API 엔드포인트 패턴** (참조: `app/api/v1/m1.py:258-280`):
```python
@router.post("/validate")
async def validate_test_cases(
    request: ValidateRequest,
    ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),  # noqa: B008
    cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
) -> APIResponse[ValidationResult]:
    validator = M1Validator(ragas_adapter, cost_tracker)
    result = await validator.validate_test_cases(request.test_cases)
    return APIResponse(
        status="success",
        data=result,
        metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
    )
```

**API 클라이언트 패턴** (참조: `frontend/api_client.py:111-113`):
```python
def validate_test_cases(self, request: dict) -> dict:
    return self._request("POST", "/api/v1/m1/validate", json=request)
```

**Streamlit API 호출 패턴** (참조: `2_data_generation.py:634-656`):
```python
if st.button("품질 검증 실행"):
    try:
        with st.spinner("품질 검증 중..."):
            result = client.validate_test_cases({"test_cases": cases})
        if result.get("data"):
            st.session_state["validation_result"] = result["data"]
            st.success("완료!")
            st.rerun()
    except ApiClientError as e:
        st.error(f"실패: {e.message}")
```

**Plotly 차트 패턴** (참조: `frontend/components/charts.py`):
```python
def create_metric_bar_chart(metric_scores: dict[str, float]) -> go.Figure:
    colors = ["#2ecc71" if v >= 0.8 else "#f39c12" if v >= 0.5 else "#e74c3c" for v in values]
    fig = go.Figure(data=[go.Bar(x=names, y=values, marker_color=colors)])
    fig.update_layout(title="...", yaxis={"range": [0, 1]})
    return fig
```

**파일 업로드 패턴** (참조: `2_data_generation.py:79-107`):
```python
uploaded_file = st.file_uploader("파일", type=["csv", "json"])
if uploaded_file is not None:
    file_key = f"{uploaded_file.name}_{uploaded_file.size}"
    if st.session_state.get("uploaded_file_key") != file_key:
        file_content = uploaded_file.read()
        # 처리...
```

**Session state 초기화 패턴**:
```python
if "benchmark_result" not in st.session_state:
    st.session_state["benchmark_result"] = None
```

### Files to Modify

| File | Action | Detail |
| ---- | ------ | ------ |
| `modules/m1/schemas.py` | 수정 | `BenchmarkRequest` 스키마 추가 (test_cases + gold_labels) |
| `app/api/v1/m1.py` | 수정 | `POST /benchmark` 엔드포인트 추가 |
| `frontend/api_client.py` | 수정 | `M1ApiClient.run_benchmark()` 메서드 추가 |
| `frontend/pages/2_data_generation.py` | 수정 | 벤치마크 평가 섹션 추가 (레이블 입력 + 결과 시각화) |
| `frontend/components/charts.py` | 수정 | `create_confusion_matrix_chart()` 함수 추가 |

### Files to Create (Tests)

| File | Purpose |
| ---- | ------- |
| `tests/unit/app/test_m1_benchmark_api.py` | API 엔드포인트 단위 테스트 |
| `tests/unit/frontend/test_benchmark_ui.py` | Streamlit AppTest UI 테스트 |

### Technical Decisions

1. **BenchmarkRequest 스키마**: `ValidateRequest` 패턴을 따르되 `gold_labels: list[ValidationStatus]` 필드 추가. `len(test_cases) == len(gold_labels)` 검증은 `@model_validator`로 스키마 수준에서 수행.
2. **API 에러 처리**: 길이 불일치는 스키마 `@model_validator`에서 `ValueError` → FastAPI 422 자동 변환. RAGAS 실패는 `DataGenerationError` → 전역 핸들러가 처리.
3. **CSV 형식**: `test_case_id,gold_label` 2컬럼. 첫 행 헤더. gold_label은 "PASSED" 또는 "FAILED".
4. **JSON 형식**: `[{"test_case_id": "uuid", "gold_label": "PASSED|FAILED"}]` 배열.
5. **개별 체크 UI**: `st.data_editor`로 테스트케이스 목록에 gold_label 드롭다운 컬럼 추가. 대량(100+) 케이스에서도 성능 유지.
6. **Confusion Matrix 차트**: Plotly `go.Heatmap`으로 2x2 행렬 시각화. annotation으로 TP/FP/FN/TN 숫자 표시.
7. **케이스별 비교 테이블**: `st.dataframe`으로 ID, 질문(축약), 시스템 판정, 전문가 판정, 일치 여부 컬럼.

### Anchor Points (기존 코드 연결점)

| Anchor | Location | How to Connect |
| ------ | -------- | -------------- |
| `M1Validator.__init__` | `validator.py:15-19` | `(ragas_adapter, cost_tracker)` 2개 인자 |
| `benchmark_accuracy()` | `validator.py:187` | `(cases: list[TestCase], gold_labels: list[ValidationStatus]) -> BenchmarkResult` |
| `BenchmarkResult` | `schemas.py:235` | 9필드: precision, recall, f1, meets_nfr, total, tp, fp, tn, fn |
| `ValidationStatus` | `test_case.py:25` | `PENDING`, `PASSED`, `FAILED` |
| `router` | `m1.py:50` | `router = APIRouter()` — 여기에 `@router.post("/benchmark")` 추가 |
| `M1ApiClient` | `api_client.py:65` | `_BaseApiClient` 상속, `_request()` 메서드 사용 |
| 검증 결과 표시 위치 | `2_data_generation.py:634` | 기존 "품질 검증" 버튼 뒤에 벤치마크 섹션 추가 |
| 차트 모듈 | `charts.py` 끝 | 새 함수 `create_confusion_matrix_chart()` 추가 |

## Implementation Plan

### Tasks

- [ ] **Task 1: BenchmarkRequest 스키마 추가**
  - File: `modules/m1/schemas.py`
  - Action: `BenchmarkResult` 클래스 뒤(라인 250 이후)에 `BenchmarkRequest` 추가
  - Detail:
    ```python
    class BenchmarkRequest(BaseModel):
        """벤치마크 정확도 측정 요청 스키마."""
        test_cases: list[TestCase]
        gold_labels: list[ValidationStatus]

        @model_validator(mode="after")
        def validate_lengths_match(self) -> "BenchmarkRequest":
            if len(self.test_cases) != len(self.gold_labels):
                raise ValueError(
                    f"test_cases({len(self.test_cases)})와 "
                    f"gold_labels({len(self.gold_labels)}) 길이가 일치하지 않습니다"
                )
            return self

        @field_validator("test_cases")
        @classmethod
        def test_cases_not_empty(cls, v: list[TestCase]) -> list[TestCase]:
            if len(v) == 0:
                raise ValueError("test_cases must contain at least one TestCase")
            return v
    ```
  - Notes: `from pydantic import model_validator` import 추가 필요. `ValidateRequest`의 `test_cases_not_empty` 검증 패턴 재사용.

- [ ] **Task 2: 벤치마크 API 엔드포인트 추가**
  - File: `app/api/v1/m1.py`
  - Action: 기존 `validate_test_cases` 엔드포인트(라인 280) 뒤에 추가
  - Detail:
    ```python
    @router.post("/benchmark")
    async def run_benchmark(
        request: BenchmarkRequest,
        ragas_adapter: RAGASAdapter = Depends(get_ragas_adapter),  # noqa: B008
        cost_tracker: LLMCostTracker = Depends(get_cost_tracker),  # noqa: B008
    ) -> APIResponse[BenchmarkResult]:
        """전문가 골드 레이블 대비 시스템 판정의 벤치마크 정확도를 측정한다."""
        validator = M1Validator(ragas_adapter, cost_tracker)
        result = await validator.benchmark_accuracy(
            request.test_cases, request.gold_labels
        )
        return APIResponse(
            status="success",
            data=result,
            metadata={"requested_at": datetime.now(timezone.utc).isoformat()},
        )
    ```
  - Notes: import에 `BenchmarkRequest`, `BenchmarkResult` 추가. 기존 `from modules.m1.schemas import (...)` 확장.

- [ ] **Task 3: API 클라이언트 메서드 추가**
  - File: `frontend/api_client.py`
  - Action: `M1ApiClient` 클래스 내 `validate_test_cases` 메서드 뒤에 추가
  - Detail:
    ```python
    def run_benchmark(self, request: dict) -> dict:
        """POST /api/v1/m1/benchmark — 벤치마크 정확도 측정."""
        return self._request("POST", "/api/v1/m1/benchmark", json=request)
    ```
  - Notes: timeout은 기본값(read=120s) 유지. benchmark 내부에서 RAGAS 호출이 발생하므로 충분.

- [ ] **Task 4: Confusion Matrix 차트 함수 추가**
  - File: `frontend/components/charts.py`
  - Action: 파일 끝에 `create_confusion_matrix_chart()` 추가
  - Detail:
    ```python
    def create_confusion_matrix_chart(
        tp: int, fp: int, fn: int, tn: int,
    ) -> go.Figure:
        """Confusion Matrix 히트맵 차트를 생성한다.

        Args:
            tp: True Positive (시스템 PASSED, 전문가 PASSED)
            fp: False Positive (시스템 PASSED, 전문가 FAILED)
            fn: False Negative (시스템 FAILED, 전문가 PASSED)
            tn: True Negative (시스템 FAILED, 전문가 FAILED)
        """
        z = [[tp, fp], [fn, tn]]
        labels = [["TP", "FP"], ["FN", "TN"]]
        text = [[f"{labels[i][j]}<br>{z[i][j]}" for j in range(2)] for i in range(2)]

        fig = go.Figure(
            data=go.Heatmap(
                z=z,
                x=["PASSED (전문가)", "FAILED (전문가)"],
                y=["PASSED (시스템)", "FAILED (시스템)"],
                text=text,
                texttemplate="%{text}",
                colorscale="Blues",
                showscale=False,
            )
        )
        fig.update_layout(
            title="Confusion Matrix",
            xaxis={"title": "전문가 판정 (골드 레이블)"},
            yaxis={"title": "시스템 판정 (RAGAS)", "autorange": "reversed"},
        )
        return fig
    ```
  - Notes: annotation으로 TP/FP/FN/TN 숫자와 라벨 동시 표시.

- [ ] **Task 5: Streamlit 벤치마크 섹션 추가**
  - File: `frontend/pages/2_data_generation.py`
  - Action: 기존 "품질 검증 실행" 버튼 및 M2 전달 섹션(라인 656 이후) 뒤에 벤치마크 섹션 추가
  - Detail — 3개 하위 섹션:
    - **5a. Session state 초기화** (파일 상단 초기화 블록에 추가):
      ```python
      if "benchmark_result" not in st.session_state:
          st.session_state["benchmark_result"] = None
      if "gold_labels" not in st.session_state:
          st.session_state["gold_labels"] = None
      if "benchmark_file_key" not in st.session_state:
          st.session_state["benchmark_file_key"] = None
      ```
    - **5b. 골드 레이블 입력 UI** (`st.subheader("벤치마크 평가 (NFR-P02)")`):
      - 조건: `generation_result`에 test_cases가 있을 때만 표시
      - 탭 2개: "개별 평가" | "파일 업로드"
      - **개별 평가 탭**: `st.data_editor`로 테스트케이스 테이블 표시. 컬럼: ID(8자 축약), 질문(축약), 답변(축약), gold_label(selectbox: PASSED/FAILED). 편집 결과를 `st.session_state["gold_labels"]`에 저장.
      - **파일 업로드 탭**: `st.file_uploader("골드 레이블 파일", type=["csv", "json"])`. CSV 파싱(`csv.DictReader`), JSON 파싱(`json.loads`). test_case_id로 매칭하여 gold_labels 리스트 구성. 매칭 실패 시 `st.warning`.
      - 공통: "벤치마크 실행" 버튼 → API 호출
    - **5c. 결과 시각화** (`benchmark_result`가 있을 때):
      - F1/Precision/Recall/NFR 충족 여부를 `st.metric` 4컬럼으로 표시
      - Confusion Matrix 차트: `create_confusion_matrix_chart(tp, fp, fn, tn)` → `st.plotly_chart`
      - 케이스별 상세 비교 테이블: `st.dataframe`으로 ID, 질문, 시스템 판정, 전문가 판정, 일치 여부(O/X) 표시
  - Notes: `from frontend.components.charts import create_confusion_matrix_chart` import 추가. `import csv`, `import json` 추가.

- [ ] **Task 6: API 엔드포인트 단위 테스트**
  - File: `tests/unit/app/test_m1_benchmark_api.py` (신규)
  - Action: `POST /api/v1/m1/benchmark` 엔드포인트 테스트
  - Detail — 테스트 케이스:
    - `test_benchmark_200_success`: 정상 요청 → 200 + APIResponse 형식 + BenchmarkResult 필드 확인
    - `test_benchmark_apiresponse_format`: status="success", data에 f1/precision/recall/meets_nfr 존재
    - `test_benchmark_422_empty_cases`: test_cases=[] → 422
    - `test_benchmark_422_length_mismatch`: test_cases 3개 + gold_labels 2개 → 422
    - `test_benchmark_ragas_error_propagation`: RAGAS 실패 시 에러 응답
  - Pattern: `_make_client_for_benchmark(test_settings)` 헬퍼 → `app.dependency_overrides`로 `get_ragas_adapter`, `get_cost_tracker` Mock 주입. `MagicMock(spec=RAGASAdapter)`, `AsyncMock(spec=LLMCostTracker)` 사용.

- [ ] **Task 7: Streamlit AppTest UI 테스트**
  - File: `tests/unit/frontend/test_benchmark_ui.py` (신규)
  - Action: 벤치마크 UI 렌더링 검증
  - Detail — 테스트 케이스:
    - `test_page_renders_without_exception`: AppTest 로드 시 예외 없음
    - `test_benchmark_section_visible_with_data`: generation_result가 있을 때 벤치마크 섹션 표시
    - `test_benchmark_section_hidden_without_data`: generation_result가 없으면 벤치마크 섹션 미표시
    - `test_file_uploader_accepts_csv_json`: 파일 업로더 위젯 존재 확인
  - Pattern: `AppTest.from_file("frontend/pages/2_data_generation.py")` + `patch("frontend.api_client.M1ApiClient")` Mock 주입.

- [ ] **Task 8: 린트 + 테스트 + 커버리지 검증**
  - Action: 전체 품질 검사 실행
  - Commands:
    ```bash
    ruff check .
    pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
    ```
  - Notes: 기존 테스트 회귀 없음 확인. 커버리지 80% 이상 유지.

### Acceptance Criteria

- [ ] **AC-1**: Given 유효한 test_cases와 gold_labels가 있을 때, When `POST /api/v1/m1/benchmark`에 요청하면, Then `APIResponse[BenchmarkResult]` 형식으로 precision, recall, f1, meets_nfr, confusion matrix 값이 반환된다.

- [ ] **AC-2**: Given test_cases와 gold_labels의 길이가 다를 때, When `POST /api/v1/m1/benchmark`에 요청하면, Then 422 Validation Error가 반환된다.

- [ ] **AC-3**: Given M1 페이지에서 생성된 테스트케이스가 있을 때, When 사용자가 각 케이스에 PASSED/FAILED 골드 레이블을 개별 선택하고 "벤치마크 실행" 버튼을 누르면, Then API를 호출하여 F1/Precision/Recall 결과가 화면에 표시된다.

- [ ] **AC-4**: Given CSV 또는 JSON 형식의 골드 레이블 파일이 있을 때, When 파일을 업로드하면, Then test_case_id 기준으로 매칭하여 골드 레이블이 적용되고 벤치마크를 실행할 수 있다.

- [ ] **AC-5**: Given 벤치마크 결과가 있을 때, When 결과 시각화 섹션을 확인하면, Then Confusion Matrix 차트(TP/FP/FN/TN)와 케이스별 시스템 판정 vs 전문가 판정 비교 테이블이 표시된다.

- [ ] **AC-6**: Given 벤치마크가 실행되었을 때, When F1 >= 0.9이면, Then meets_nfr=True가 표시되고, F1 < 0.9이면 meets_nfr=False가 표시된다.

## Additional Context

### Dependencies

- **기존 구현** (변경 없음):
  - `M1Validator.benchmark_accuracy()` — `modules/m1/validator.py:187-257`
  - `BenchmarkResult` — `modules/m1/schemas.py:235-250`
  - `ValidationStatus` — `core/schemas/test_case.py:25-33`
- **외부 라이브러리**:
  - RAGAS 어댑터: benchmark 내부에서 `validate_test_cases()` 호출 시 사용
  - LLMCostTracker: 벤치마크 실행 시 비용 추적
  - Plotly: Confusion Matrix heatmap (`go.Heatmap`)
  - pandas: 케이스별 비교 테이블 렌더링

### Testing Strategy

- **API 단위 테스트** (`test_m1_benchmark_api.py`): `TestClient` + DI override로 `POST /benchmark` 검증 (정상 200, 422 검증 에러, RAGAS 에러 전파). Mock 대상: `RAGASAdapter`(spec=True), `LLMCostTracker`(AsyncMock, spec=True).
- **Streamlit AppTest** (`test_benchmark_ui.py`): `AppTest.from_file()` + `patch("frontend.api_client.M1ApiClient")`. 렌더링 예외 없음, 위젯 존재 확인, 조건부 섹션 표시 검증.
- **기존 인수 테스트 68건**(Story 2.4)이 `benchmark_accuracy()` 핵심 로직은 이미 검증 완료 — 이번 스펙에서는 API/UI 연결 계층만 테스트.
- **수동 테스트**: 개별 레이블 선택 → 벤치마크 실행 → 결과 확인, CSV/JSON 업로드 → 매칭 → 실행 → 결과 확인.

### Notes

- **비용 주의**: `benchmark_accuracy()`는 내부적으로 `validate_test_cases()`를 호출하여 모든 케이스에 대해 RAGAS 평가를 수행한다. 100개 케이스 = 100회 LLM 호출. UI에서 비용 경고 표시 권장.
- **이미 검증된 케이스**: test_cases의 `validation_status`가 이미 PASSED/FAILED인 경우에도 `benchmark_accuracy()`가 재검증한다 (현재 구현). 향후 최적화 대상이나 이번 스펙 범위 밖.
- **NFR-P02 기준**: F1 >= 0.9. `BenchmarkResult.meets_nfr` 필드로 자동 판정.
