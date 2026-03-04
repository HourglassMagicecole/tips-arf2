# Hotfix Story: NFR-P02 전문가 벤치마크 평가 UI 및 API

Status: review

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

---

## Story

As a QA 엔지니어/팀 리드,
I want 전문가 골드 레이블을 입력하고 시스템 판정과 비교하여 벤치마크 정확도(F1/Precision/Recall)를 측정할 수 있기를,
So that NFR-P02(합성데이터 검증 정확도 F1 >= 0.9) 충족 여부를 실제로 검증할 수 있다.

**커버하는 요구사항:** NFR-P02, FR-M1-007 AC3

**Hotfix 배경:**
- `M1Validator.benchmark_accuracy()` 로직(Precision/Recall/F1 계산, NFR-P02 충족 판정)은 이미 구현됨 (`modules/m1/validator.py:187-257`)
- `BenchmarkResult` 스키마도 존재 (`modules/m1/schemas.py:235-250`, 9필드: precision, recall, f1, meets_nfr, total, tp, fp, tn, fn)
- 하지만 이를 호출할 API 엔드포인트(`POST /api/v1/m1/benchmark`)와 전문가 레이블 입력 UI가 없어서 NFR-P02를 실제 검증 불가
- P1 Hotfix로 분류: 기존 비즈니스 로직 변경 없이 API/UI 연결 계층만 추가

---

## Acceptance Criteria (BDD)

### AC-1: 벤치마크 API 정상 응답

**Given** 유효한 test_cases(N개)와 gold_labels(N개, 각각 PASSED 또는 FAILED)가 있을 때
**When** `POST /api/v1/m1/benchmark`에 JSON 요청을 보내면
**Then** HTTP 200과 `APIResponse[BenchmarkResult]` 형식의 응답이 반환된다
**And** 응답 `data`에 precision, recall, f1(각 0.0~1.0), meets_nfr(bool), total, tp, fp, tn, fn 필드가 포함된다
**And** 응답 `metadata.requested_at`이 ISO 형식 UTC 타임스탬프이다

### AC-2: 벤치마크 API 입력 검증

**Given** test_cases와 gold_labels의 길이가 다를 때 (예: test_cases 3개, gold_labels 2개)
**When** `POST /api/v1/m1/benchmark`에 요청하면
**Then** HTTP 422 Validation Error가 반환된다
**And** test_cases가 빈 배열일 때도 422가 반환된다

### AC-3: 개별 골드 레이블 입력 및 벤치마크 실행

**Given** M1 페이지에서 생성된 테스트케이스가 `st.session_state["generation_result"]`에 존재할 때
**When** 사용자가 "벤치마크 평가 (NFR-P02)" 섹션에서 `st.data_editor`를 통해 각 케이스에 PASSED/FAILED 골드 레이블을 선택하고 "벤치마크 실행" 버튼을 누르면
**Then** `M1ApiClient.run_benchmark()`을 통해 API를 호출한다
**And** F1/Precision/Recall 결과가 `st.metric` 위젯으로 화면에 표시된다
**And** meets_nfr 값에 따라 NFR-P02 충족/미충족 상태가 표시된다

### AC-4: 파일 업로드 골드 레이블 적용

**Given** CSV(`test_case_id,gold_label`) 또는 JSON(`[{"test_case_id":"uuid","gold_label":"PASSED|FAILED"}]`) 형식의 골드 레이블 파일이 있을 때
**When** "파일 업로드" 탭에서 파일을 업로드하면
**Then** test_case_id 기준으로 기존 테스트케이스와 매칭하여 골드 레이블이 적용된다
**And** 매칭되지 않는 test_case_id가 있으면 `st.warning`으로 경고를 표시한다
**And** 매칭된 레이블로 벤치마크를 실행할 수 있다

### AC-5: 결과 시각화 (Confusion Matrix + 비교 테이블)

**Given** 벤치마크 결과(`benchmark_result`)가 `st.session_state`에 존재할 때
**When** 결과 시각화 섹션을 확인하면
**Then** Confusion Matrix 차트(Plotly `go.Heatmap`, TP/FP/FN/TN 숫자 표시)가 `st.plotly_chart`로 렌더링된다
**And** 케이스별 상세 비교 테이블(`st.dataframe`)에 ID, 질문(축약), 시스템 판정, 전문가 판정, 일치 여부(O/X) 컬럼이 표시된다

### AC-6: NFR-P02 충족 판정 표시

**Given** 벤치마크가 실행되었을 때
**When** F1 >= 0.9이면
**Then** meets_nfr=True가 표시되고 NFR-P02 충족 메시지가 표시된다
**When** F1 < 0.9이면
**Then** meets_nfr=False가 표시되고 NFR-P02 미충족 경고가 표시된다

---

## Tasks / Subtasks

### Task 1: BenchmarkRequest 스키마 추가 (AC: #2)

- **File:** `modules/m1/schemas.py`
- **Action:** 수정 (기존 `BenchmarkResult` 클래스 뒤, 라인 250 이후에 추가)
- **Detail:**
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
- **Import 추가:** `from pydantic import model_validator` (기존 import 확장)
- **앵커 포인트:** `BenchmarkResult` 클래스 위치 `schemas.py:235`, `ValidateRequest`의 `test_cases_not_empty` 패턴 재사용
- **Notes:** `ValidationStatus`는 `core/schemas/test_case.py:25`에 정의. `PENDING`, `PASSED`, `FAILED` 3개 값. gold_labels에는 `PASSED`/`FAILED`만 의미 있으나, 스키마 수준에서는 `ValidationStatus` 전체를 허용 (비즈니스 로직에서 PENDING 필터링).

### Task 2: 벤치마크 API 엔드포인트 추가 (AC: #1, #2)

- **File:** `app/api/v1/m1.py`
- **Action:** 수정 (기존 `validate_test_cases` 엔드포인트, 라인 280 뒤에 추가)
- **Detail:**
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
- **Import 추가:** `BenchmarkRequest`, `BenchmarkResult`를 기존 `from modules.m1.schemas import (...)` 확장
- **앵커 포인트:**
  - `router = APIRouter()` at `m1.py:50`
  - `validate_test_cases` 엔드포인트 패턴 (`m1.py:258-280`) — DI 패턴 동일
  - `M1Validator.__init__` at `validator.py:15-19` — `(ragas_adapter, cost_tracker)` 2개 인자
  - `benchmark_accuracy()` at `validator.py:187` — `(cases: list[TestCase], gold_labels: list[ValidationStatus]) -> BenchmarkResult`
- **에러 처리:** 길이 불일치는 `@model_validator`에서 `ValueError` -> FastAPI 422 자동 변환. RAGAS 실패는 `DataGenerationError` -> 전역 핸들러(`error_handlers.py`)가 처리.

### Task 3: API 클라이언트 메서드 추가 (AC: #3)

- **File:** `frontend/api_client.py`
- **Action:** 수정 (`M1ApiClient` 클래스 내 `validate_test_cases` 메서드 뒤에 추가)
- **Detail:**
  ```python
  def run_benchmark(self, request: dict) -> dict:
      """POST /api/v1/m1/benchmark - 벤치마크 정확도 측정."""
      return self._request("POST", "/api/v1/m1/benchmark", json=request)
  ```
- **앵커 포인트:**
  - `M1ApiClient` at `api_client.py:65` — `_BaseApiClient` 상속, `_request()` 메서드 사용
  - `validate_test_cases` 패턴 (`api_client.py:111-113`) — 동일한 `_request("POST", path, json=data)` 호출
- **Notes:** timeout은 기본값(read=120s) 유지. benchmark 내부에서 RAGAS 호출이 발생하므로 충분.

### Task 4: Confusion Matrix 차트 함수 추가 (AC: #5)

- **File:** `frontend/components/charts.py`
- **Action:** 수정 (파일 끝에 `create_confusion_matrix_chart()` 추가)
- **Detail:**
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
- **앵커 포인트:** `charts.py` 끝 — 기존 `create_metric_bar_chart()` 패턴(`go.Figure` + `fig.update_layout` + return) 참조
- **Notes:** `go.Heatmap`으로 2x2 행렬 시각화. `texttemplate="%{text}"`로 annotation에 TP/FP/FN/TN 라벨과 숫자를 동시 표시. `autorange="reversed"`로 y축 순서를 위→아래로 정렬.

### Task 5: Streamlit 벤치마크 섹션 추가 (AC: #3, #4, #5, #6)

- **File:** `frontend/pages/2_data_generation.py`
- **Action:** 수정 (3개 하위 위치에 코드 추가)
- **하위 Task:**
  - [x] **5a. Session state 초기화** (파일 상단 초기화 블록에 추가):
    ```python
    if "benchmark_result" not in st.session_state:
        st.session_state["benchmark_result"] = None
    if "gold_labels" not in st.session_state:
        st.session_state["gold_labels"] = None
    if "benchmark_file_key" not in st.session_state:
        st.session_state["benchmark_file_key"] = None
    ```
  - [x] **5b. 골드 레이블 입력 UI** (기존 "품질 검증" 버튼 및 M2 전달 섹션 뒤, 라인 656 이후에 추가):
    - `st.subheader("벤치마크 평가 (NFR-P02)")` 헤더
    - 조건: `st.session_state.get("generation_result")`에 test_cases가 있을 때만 표시
    - 탭 2개: `tab1, tab2 = st.tabs(["개별 평가", "파일 업로드"])`
    - **개별 평가 탭 (`tab1`):**
      - `st.data_editor`로 테스트케이스 테이블 표시
      - 컬럼: ID(8자 축약), 질문(축약 50자), 답변(축약 50자), gold_label(selectbox: PASSED/FAILED)
      - 편집 결과를 `st.session_state["gold_labels"]`에 저장
    - **파일 업로드 탭 (`tab2`):**
      - `st.file_uploader("골드 레이블 파일", type=["csv", "json"])`
      - CSV 파싱: `csv.DictReader`, 컬럼 `test_case_id`, `gold_label`
      - JSON 파싱: `json.loads`, 배열 형식 `[{"test_case_id":"uuid","gold_label":"PASSED|FAILED"}]`
      - test_case_id로 매칭하여 gold_labels 리스트 구성
      - 매칭 실패 시 `st.warning("N건의 test_case_id가 매칭되지 않았습니다")`
    - **공통: "벤치마크 실행" 버튼:**
      ```python
      if st.button("벤치마크 실행"):
          try:
              with st.spinner("벤치마크 실행 중..."):
                  result = client.run_benchmark({
                      "test_cases": cases,
                      "gold_labels": gold_labels
                  })
              if result.get("data"):
                  st.session_state["benchmark_result"] = result["data"]
                  st.success("벤치마크 완료!")
                  st.rerun()
          except ApiClientError as e:
              st.error(f"벤치마크 실패: {e.message}")
      ```
  - [x] **5c. 결과 시각화** (`st.session_state["benchmark_result"]`가 있을 때):
    - F1/Precision/Recall/NFR 충족 여부를 `st.metric` 4컬럼으로 표시:
      ```python
      col1, col2, col3, col4 = st.columns(4)
      col1.metric("F1 Score", f"{result['f1']:.4f}")
      col2.metric("Precision", f"{result['precision']:.4f}")
      col3.metric("Recall", f"{result['recall']:.4f}")
      col4.metric("NFR-P02", "충족" if result["meets_nfr"] else "미충족")
      ```
    - Confusion Matrix 차트: `create_confusion_matrix_chart(tp, fp, fn, tn)` -> `st.plotly_chart(fig, use_container_width=True)`
    - 케이스별 비교 테이블: `st.dataframe`으로 ID, 질문, 시스템 판정, 전문가 판정, 일치 여부(O/X) 컬럼
- **Import 추가:** `from frontend.components.charts import create_confusion_matrix_chart`, `import csv`, `import json`
- **앵커 포인트:**
  - Session state 초기화 패턴: 기존 `if "key" not in st.session_state:` 블록에 추가
  - API 호출 패턴: `2_data_generation.py:634-656` — `st.button` + `try/except ApiClientError` + `st.rerun()`
  - 파일 업로드 패턴: `2_data_generation.py:79-107` — `st.file_uploader` + `file_key` 중복 방지
  - 검증 결과 표시 위치: `2_data_generation.py:634` — 기존 "품질 검증" 버튼 뒤
- **비용 주의 UI:** `st.info("benchmark_accuracy()는 모든 케이스에 대해 RAGAS 평가를 수행합니다. N개 케이스 = N회 LLM 호출이 발생합니다.")` 경고 표시 권장

### Task 6: API 엔드포인트 단위 테스트 (AC: #1, #2)

- **File:** `tests/unit/app/test_m1_benchmark_api.py` (신규 생성)
- **Action:** `POST /api/v1/m1/benchmark` 엔드포인트 테스트
- **테스트 케이스:**
  - [x] `test_benchmark_200_success`: 정상 요청(test_cases N개 + gold_labels N개) -> 200 + APIResponse 형식 + BenchmarkResult 필드 확인
  - [x] `test_benchmark_apiresponse_format`: `status="success"`, `data`에 f1/precision/recall/meets_nfr 존재 확인
  - [x] `test_benchmark_422_empty_cases`: `test_cases=[]` -> 422 Validation Error
  - [x] `test_benchmark_422_length_mismatch`: `test_cases` 3개 + `gold_labels` 2개 -> 422 Validation Error
  - [x] `test_benchmark_ragas_error_propagation`: RAGAS 실패 시 에러 응답 반환
- **테스트 패턴:**
  ```python
  # 헬퍼 함수
  def _make_client_for_benchmark(test_settings):
      """테스트용 TestClient를 DI override와 함께 생성."""
      mock_ragas = MagicMock(spec=RAGASAdapter)
      mock_cost_tracker = AsyncMock(spec=LLMCostTracker)
      app.dependency_overrides[get_ragas_adapter] = lambda: mock_ragas
      app.dependency_overrides[get_cost_tracker] = lambda: mock_cost_tracker
      return TestClient(app), mock_ragas, mock_cost_tracker
  ```
- **Mock 대상:** `RAGASAdapter`(MagicMock, spec=True), `LLMCostTracker`(AsyncMock, spec=True) -- 외부 서비스만 Mock (프로젝트 규칙 준수)
- **앵커 포인트:** 기존 API 테스트 패턴 참조 (`tests/unit/app/` 디렉토리 내 기존 테스트 파일)

### Task 7: Streamlit AppTest UI 테스트 (AC: #3, #5)

- **File:** `tests/unit/frontend/test_benchmark_ui.py` (신규 생성)
- **Action:** 벤치마크 UI 렌더링 검증
- **테스트 케이스:**
  - [x] `test_page_renders_without_exception`: AppTest.from_file() 로드 시 예외 없음 확인
  - [x] `test_benchmark_section_visible_with_data`: `generation_result`가 session_state에 있을 때 벤치마크 섹션이 표시되는지 확인
  - [x] `test_benchmark_section_hidden_without_data`: `generation_result`가 없으면 벤치마크 섹션이 미표시되는지 확인
  - [x] `test_benchmark_tabs_exist_with_data` (원래 test_file_uploader_accepts_csv_json -- AppTest 제약으로 탭 검증으로 변경): 파일 업로더 위젯 존재 확인
- **테스트 패턴:**
  ```python
  # AppTest + patch 패턴 (TD-4 PoC에서 확립)
  from streamlit.testing.v1 import AppTest

  def test_page_renders_without_exception():
      with patch("frontend.api_client.M1ApiClient") as mock_client:
          at = AppTest.from_file("frontend/pages/2_data_generation.py")
          at.run()
          assert not at.exception
  ```
- **앵커 포인트:** `tests/unit/frontend/test_dashboard_apptest.py` (TD-4에서 생성된 AppTest PoC 파일, 커밋 `318cc79`) — 동일한 패턴 사용

### Task 8: 린트 + 테스트 + 커버리지 검증 (전체 AC 회귀 확인)

- **Action:** 전체 품질 검사 실행
- **Commands:**
  ```bash
  black .
  ruff check .
  pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
  ```
- **검증 항목:**
  - [x] `ruff check .` PASS (lint 에러 0건)
  - [x] 기존 테스트 회귀 없음 (4811 passed, 1 skipped)
  - [x] 신규 테스트 전부 PASS (Task 6: 5건, Task 7: 4건)
  - [x] 커버리지 86.29% (80% 이상 충족)
- **Notes:** 기존 인수 테스트 68건(Story 2.4)이 `benchmark_accuracy()` 핵심 로직을 이미 검증 -- 이번 Hotfix에서는 API/UI 연결 계층만 테스트 추가

---

## Dev Notes

### 핵심 아키텍처 준수 사항

1. **어댑터 패턴 준수:** `M1Validator`는 이미 `RAGASAdapter`를 DI로 주입받는 구조 (`validator.py:15-19`). 새 API 엔드포인트에서도 동일한 `Depends(get_ragas_adapter)` 패턴을 사용한다. 외부 라이브러리 직접 import 없음.

2. **APIResponse 형식 필수:** `POST /benchmark` 응답은 반드시 `APIResponse[BenchmarkResult]` 형식. `status="success"`, `data=BenchmarkResult`, `metadata={"requested_at": ...}` 구조.

3. **에러 처리 계층:**
   - 스키마 검증 실패(길이 불일치, 빈 배열) -> `ValueError` -> FastAPI 422 자동 변환
   - RAGAS 실패 -> `DataGenerationError`(ARFBaseError 하위) -> 전역 핸들러(`error_handlers.py`) 처리
   - 새로운 예외 클래스 추가 불필요 (기존 계층 재사용)

4. **LLM 비용 추적:** `benchmark_accuracy()` 내부에서 `validate_test_cases()`를 호출하여 RAGAS 평가 수행. `LLMCostTracker`가 DI로 전달되어 비용이 자동 기록됨. 추가 비용 추적 코드 불필요.

5. **Streamlit -> FastAPI 경계:** UI에서 DB/S3 직접 접근 금지. 반드시 `M1ApiClient.run_benchmark()`를 통해 FastAPI 백엔드 호출.

### 기존 코드 앵커 포인트 요약

| 앵커 | 파일:라인 | 연결 방법 |
|------|-----------|-----------|
| `M1Validator.__init__` | `modules/m1/validator.py:15-19` | `(ragas_adapter, cost_tracker)` 2개 인자로 초기화 |
| `benchmark_accuracy()` | `modules/m1/validator.py:187` | `(cases: list[TestCase], gold_labels: list[ValidationStatus]) -> BenchmarkResult` |
| `BenchmarkResult` | `modules/m1/schemas.py:235` | 9필드: precision, recall, f1, meets_nfr, total, tp, fp, tn, fn |
| `ValidationStatus` | `core/schemas/test_case.py:25` | Enum: `PENDING`, `PASSED`, `FAILED` |
| `router` | `app/api/v1/m1.py:50` | `router = APIRouter()` -- 여기에 `@router.post("/benchmark")` 추가 |
| `validate_test_cases` | `app/api/v1/m1.py:258-280` | 동일한 DI 패턴 참조 (`Depends(get_ragas_adapter)`, `Depends(get_cost_tracker)`) |
| `M1ApiClient` | `frontend/api_client.py:65` | `_BaseApiClient` 상속, `_request()` 메서드 사용 |
| `validate_test_cases` client | `frontend/api_client.py:111-113` | `_request("POST", path, json=data)` 패턴 |
| 검증 결과 표시 위치 | `frontend/pages/2_data_generation.py:634` | 기존 "품질 검증" 버튼 뒤에 벤치마크 섹션 추가 |
| 차트 모듈 | `frontend/components/charts.py` 끝 | `create_confusion_matrix_chart()` 추가 |
| Session state 초기화 | `2_data_generation.py` 상단 | 기존 패턴: `if "key" not in st.session_state:` |
| 파일 업로드 패턴 | `2_data_generation.py:79-107` | `st.file_uploader` + `file_key` 중복 방지 |

### 기술 결정

1. **BenchmarkRequest 스키마:** `ValidateRequest` 패턴을 따르되 `gold_labels: list[ValidationStatus]` 필드 추가. `len(test_cases) == len(gold_labels)` 검증은 `@model_validator`로 스키마 수준에서 수행.
2. **API 에러 처리:** 길이 불일치는 스키마 `@model_validator`에서 `ValueError` -> FastAPI 422 자동 변환. RAGAS 실패는 `DataGenerationError` -> 전역 핸들러가 처리.
3. **CSV 형식:** `test_case_id,gold_label` 2컬럼. 첫 행 헤더. gold_label은 "PASSED" 또는 "FAILED".
4. **JSON 형식:** `[{"test_case_id": "uuid", "gold_label": "PASSED|FAILED"}]` 배열.
5. **개별 체크 UI:** `st.data_editor`로 테스트케이스 목록에 gold_label 드롭다운 컬럼 추가. 대량(100+) 케이스에서도 성능 유지.
6. **Confusion Matrix 차트:** Plotly `go.Heatmap`으로 2x2 행렬 시각화. annotation으로 TP/FP/FN/TN 숫자 표시.
7. **케이스별 비교 테이블:** `st.dataframe`으로 ID, 질문(축약), 시스템 판정, 전문가 판정, 일치 여부 컬럼.

### 비용 주의사항

- `benchmark_accuracy()`는 내부적으로 `validate_test_cases()`를 호출하여 모든 케이스에 대해 RAGAS 평가를 수행한다
- 100개 케이스 = 100회 LLM 호출
- UI에서 비용 경고 표시 필요: `st.info()` 또는 `st.warning()`으로 LLM 호출 횟수 안내

### 수정 대상 파일 목록

| 파일 | 작업 | 신규/수정 |
|------|------|----------|
| `modules/m1/schemas.py` | `BenchmarkRequest` 스키마 추가 | 수정 |
| `app/api/v1/m1.py` | `POST /benchmark` 엔드포인트 추가 | 수정 |
| `frontend/api_client.py` | `M1ApiClient.run_benchmark()` 메서드 추가 | 수정 |
| `frontend/pages/2_data_generation.py` | 벤치마크 평가 섹션 추가 | 수정 |
| `frontend/components/charts.py` | `create_confusion_matrix_chart()` 함수 추가 | 수정 |
| `tests/unit/app/test_m1_benchmark_api.py` | API 단위 테스트 5건 | 신규 |
| `tests/unit/frontend/test_benchmark_ui.py` | Streamlit AppTest UI 테스트 4건 | 신규 |

### Project Structure Notes

- 모든 파일이 기존 디렉토리 구조 내에 위치. 새 디렉토리 생성 불필요.
- 기존 `modules/m1/schemas.py`에 스키마 추가 -- 별도 파일 생성하지 않음 (기존 패턴 유지)
- 테스트 파일은 `tests/unit/app/`과 `tests/unit/frontend/`에 배치 (1:1 대응 규칙 준수)
- 의존성 방향: `app` -> `modules` -> `core` (단방향만 사용). `app/api/v1/m1.py`가 `modules/m1/schemas.py`를 import하는 기존 패턴 유지.

### References

- [Source: _bmad-output/implementation-artifacts/tech-spec-wip.md] -- 전체 구현 상세 (8 Task, 6 AC, 앵커 포인트)
- [Source: _bmad-output/planning-artifacts/prd.md#NFR-P02] -- NFR-P02 정의 (F1 >= 0.9, 전문가 수동 검증 대비)
- [Source: _bmad-output/project-context.md#Section2] -- 어댑터 패턴, 에러 처리 계층, 테스트 규칙
- [Source: modules/m1/validator.py:187-257] -- `benchmark_accuracy()` 기존 구현
- [Source: modules/m1/schemas.py:235-250] -- `BenchmarkResult` 기존 스키마
- [Source: core/schemas/test_case.py:25-33] -- `ValidationStatus` 정의
- [Source: app/api/v1/m1.py:258-280] -- `validate_test_cases` API 패턴 (DI 참조)
- [Source: frontend/api_client.py:65,111-113] -- `M1ApiClient` 및 `_request()` 패턴
- [Source: frontend/pages/2_data_generation.py:79-107,634-656] -- 파일 업로드 및 API 호출 패턴
- [Source: frontend/components/charts.py] -- Plotly 차트 패턴
- [Source: tests/unit/frontend/test_dashboard_apptest.py] -- AppTest PoC 패턴 (TD-4, 커밋 318cc79)
- [Source: .team/decisions.md] -- 최근 기술 부채 해소 기록, AppTest 패턴 확립

---

## Regression Test Checklist

- [x] 기존 테스트 전부 PASS (4811 passed, 1 skipped — 신규 9건 포함)
- [x] 기존 `validate_test_cases` API 엔드포인트 정상 동작 (스키마 변경 영향 없음)
- [x] 기존 M1 Streamlit 페이지의 데이터 생성/검증 기능 정상 (UI 추가만, 기존 동작 변경 없음)
- [x] 기존 `BenchmarkResult` 스키마 필드 변경 없음 (신규 `BenchmarkRequest`만 추가)
- [x] 기존 `charts.py` 함수들 정상 동작 (신규 함수 추가만)

---

## Dev Agent Record

### Agent Model Used

Claude Opus 4.6

### Debug Log References

- AppTest `file_uploader` 속성 미지원 -> `tabs` 존재 여부로 대체 검증 (Streamlit testing v1 제약)
- SIM102 ruff 경고: 중첩 if -> 단일 if+and로 병합

### Completion Notes List

- Task 1: `BenchmarkRequest` 스키마 추가 (`modules/m1/schemas.py:253-281`). `@model_validator`로 길이 검증, `@field_validator`로 빈 배열 검증.
- Task 2: `POST /api/v1/m1/benchmark` 엔드포인트 추가 (`app/api/v1/m1.py:285-305`). DI 패턴으로 RAGASAdapter, LLMCostTracker 주입.
- Task 3: `M1ApiClient.run_benchmark()` 메서드 추가 (`frontend/api_client.py:115-117`).
- Task 4: `create_confusion_matrix_chart()` 함수 추가 (`frontend/components/charts.py:311-356`). Plotly go.Heatmap 2x2 행렬.
- Task 5: Streamlit 벤치마크 섹션 추가. session state 초기화(3개), 개별 평가 탭(data_editor), 파일 업로드 탭(CSV/JSON), 벤치마크 실행 버튼, 결과 시각화(metric + confusion matrix + 비교 테이블).
- Task 6: API 단위 테스트 5건 통과. 200 성공, APIResponse 형식, 422 빈 배열, 422 길이 불일치, RAGAS 에러 전파.
- Task 7: UI AppTest 테스트 4건 통과. 페이지 로딩, 벤치마크 섹션 표시/미표시, 탭 존재.
- Task 8: ruff PASS, 4811 passed, 커버리지 86.29%.

### File List

| 파일 | 작업 |
|------|------|
| `modules/m1/schemas.py` | 수정 - BenchmarkRequest 추가, ValidationStatus import |
| `app/api/v1/m1.py` | 수정 - POST /benchmark 엔드포인트, import 추가 |
| `frontend/api_client.py` | 수정 - run_benchmark() 메서드 추가 |
| `frontend/components/charts.py` | 수정 - create_confusion_matrix_chart() 추가 |
| `frontend/pages/2_data_generation.py` | 수정 - 벤치마크 섹션 전체 추가 |
| `tests/unit/app/test_m1_benchmark_api.py` | 신규 - API 단위 테스트 5건 |
| `tests/unit/frontend/test_benchmark_ui.py` | 신규 - UI 테스트 4건 |
| `.team/reports/dev/hotfix_nfr_p02.md` | 신규 - 구현 보고서 |

### Change Log

- 2026-03-04: Hotfix NFR-P02 벤치마크 API/UI 구현 (8 Tasks 완료, 9건 테스트 추가)
