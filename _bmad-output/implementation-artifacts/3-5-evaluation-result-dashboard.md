# Story 3.5: 평가 결과 대시보드 (M2 Streamlit UI)

Status: done

## Story

As a QA 엔지니어,
I want 테스트 결과를 직관적인 차트와 테이블로 확인하고 다운로드할 수 있기를,
So that 평가 결과를 빠르게 파악하고 팀에 공유할 수 있다.

## 커버하는 요구사항

| FR ID | 설명 | 우선순위 |
|-------|------|---------|
| FR-M2-009 | 평가 세부 정보 대시보드 | P0 |
| 보류사항 #8 | CSV/JSON 다운로드 기능 위치 | P0 |

---

## Acceptance Criteria (BDD)

### AC-1: M2 Streamlit 페이지 — 설정 폼 및 테스트 실행 UI

**Given** M2 대시보드 페이지가 없을 때
**When** `frontend/pages/3_test_evaluation.py`를 구현하면
**Then** Agent 엔드포인트 설정 폼(URL, API 키)이 제공된다
**And** API 키는 마스킹 처리되어 표시된다
**And** 메트릭 선택 체크박스가 3개 카테고리로 분류되어 제공된다:
  - Retrieval 4종: Context Precision, Context Recall, Context F1, NDCG
  - Generation 2종: Answer Relevancy, Faithfulness
  - Security: RED Team Security
**And** TestSuite 선택 드롭다운이 제공된다 (기존 TestSuite 목록 조회)
**And** "테스트 실행" 버튼과 진행률 표시(`st.progress` / `st.spinner`)가 제공된다
**And** 모든 폼 상태가 `st.session_state`로 관리되어 Streamlit re-run(위젯 상호작용) 시에도 session 내 유지된다

### AC-2: evaluation_runs ORM 모델 및 DB 마이그레이션

**Given** evaluation_runs DB 테이블이 필요할 때
**When** Alembic 마이그레이션을 생성하면
**Then** `core/models/evaluation_run.py`에 EvaluationRunRecord ORM 모델이 정의된다
**And** evaluation_runs 테이블에 다음 컬럼이 포함된다:
  - `id` (UUID PK, TimestampMixin 기본)
  - `experiment_id` (UUID FK → experiments.id)
  - `suite_id` (UUID FK → test_suites.id)
  - `agent_endpoint` (String, 평가 대상 Agent URL)
  - `status` (String, 기본값 "pending": pending/running/completed/failed)
  - `aggregate_metrics` (JSONB, MetricScores 직렬화)
  - `total_cases` (Integer)
  - `passed_cases` (Integer)
  - `security_findings_count` (Integer, 기본값 0)
  - `artifact_path` (String, S3 경로)
  - `started_at` (DateTime with timezone, nullable)
  - `completed_at` (DateTime with timezone, nullable)
  - `created_at`, `updated_at` (TimestampMixin)
**And** Alembic 마이그레이션 파일이 `alembic/versions/005_create_evaluation_runs_table.py`로 생성된다
**And** `core/models/__init__.py`에 EvaluationRunRecord가 re-export된다

### AC-3: 결과 대시보드 — 시각화, 테이블, 보안 결과, 다운로드, M3 전달

**Given** 테스트 결과가 존재할 때
**When** 결과 대시보드를 조회하면
**Then** 메트릭별 점수가 Plotly 차트로 시각화된다:
  - 바 차트: 메트릭별 점수를 가로/세로 막대 차트로 비교
  - 레이더 차트: 전체 메트릭 프로파일을 방사형 차트로 오버뷰 제공
**And** 개별 테스트케이스의 다음 정보를 `st.dataframe` 테이블로 확인할 수 있다:
  - 실제 응답 (actual_output)
  - 기대 응답 (expected_output)
  - 메트릭 점수 (각 메트릭별)
  - 통과 여부 (pass_status)
**And** 보안 테스트 결과가 별도 섹션으로 표시된다:
  - 취약점 목록 (카테고리, 설명, 테스트 입력, 실제 출력)
  - 심각도별 색상 구분 (critical: 빨강, high: 주황, medium: 노랑, low: 초록)
  - 카테고리별 통과/실패 요약 통계
**And** 결과를 CSV, JSON 형식으로 `st.download_button`을 통해 다운로드할 수 있다
**And** "최적화로 전달" 버튼으로 EvaluationResult를 M3 전달 API(`POST /api/v1/transfer/results`)에 전달할 수 있다

> **Note**: M3는 아직 구현 전이므로 "최적화로 전달" 버튼은 `api_client.transfer_to_m3()` 호출만 준비한다. 실제 M3 연동은 Story 3.6에서 `POST /api/v1/transfer/results` 엔드포인트 구현 시 완성된다.

---

## Tasks / Subtasks

### [ ] Task 1: EvaluationRunRecord ORM 모델 생성 (AC: #2)

**파일**: `core/models/evaluation_run.py` (신규 생성)

```python
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, String, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base, TimestampMixin


class EvaluationRunRecord(Base, TimestampMixin):
    """evaluation_runs 테이블 ORM 모델."""

    __tablename__ = "evaluation_runs"

    experiment_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("experiments.id"), nullable=False,
    )
    suite_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("test_suites.id"), nullable=False,
    )
    agent_endpoint: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending",
    )
    aggregate_metrics: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    security_findings_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0,
    )
    artifact_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
```

- [ ] Subtask 1.1: `core/models/evaluation_run.py` 생성
- [ ] Subtask 1.2: `core/models/__init__.py`에 EvaluationRunRecord 추가
- [ ] Subtask 1.3: Alembic 마이그레이션 생성 (`alembic/versions/005_create_evaluation_runs_table.py`)

### [ ] Task 2: M2ApiClient 확장 (AC: #1, #3)

**파일**: `frontend/api_client.py` (수정)

기존 `M1ApiClient` 클래스에 M2 전용 메서드를 추가하거나, 별도의 `M2ApiClient` 클래스를 생성한다.
기존 패턴을 따라 `_request()` 래퍼를 재사용한다.

추가할 메서드:
```python
class M2ApiClient:
    """M2 모듈 HTTP 클라이언트."""

    def __init__(self) -> None:
        self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
        self.client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(30.0, read=3660.0),  # RED팀 기본 timeout 3600초 + 여유 60초
        )

    # _handle_response, _request는 M1ApiClient와 동일 패턴

    def test_agent_connection(self, config: dict) -> dict:
        """POST /api/v1/m2/agent/test-connection"""
        return self._request("POST", "/api/v1/m2/agent/test-connection", json=config)

    def get_available_metrics(self, category: str | None = None) -> dict:
        """GET /api/v1/m2/metrics"""
        params = {"category": category} if category else {}
        return self._request("GET", "/api/v1/m2/metrics", params=params)

    def list_test_suites(self) -> dict:
        """GET /api/v1/m2/suites — TestSuite 목록 조회"""
        return self._request("GET", "/api/v1/m2/suites")

    def run_evaluation(self, request: dict) -> dict:
        """POST /api/v1/m2/evaluate — 평가 실행"""
        return self._request("POST", "/api/v1/m2/evaluate", json=request)

    def run_redteam(self, request: dict) -> dict:
        """POST /api/v1/m2/redteam — RED팀 테스트 실행"""
        return self._request("POST", "/api/v1/m2/redteam", json=request)

    def get_evaluation_run(self, run_id: str) -> dict:
        """GET /api/v1/m2/evaluation-runs/{run_id} — 평가 실행 결과 조회"""
        return self._request("GET", f"/api/v1/m2/evaluation-runs/{run_id}")

    def list_evaluation_runs(self, experiment_id: str | None = None) -> dict:
        """GET /api/v1/m2/evaluation-runs — 평가 실행 목록 조회"""
        params = {"experiment_id": experiment_id} if experiment_id else {}
        return self._request("GET", "/api/v1/m2/evaluation-runs", params=params)

    def transfer_to_m3(self, request: dict) -> dict:
        """POST /api/v1/transfer/results — M3 전달 (Story 3.6 연동 대비)"""
        return self._request("POST", "/api/v1/transfer/results", json=request)
```

- [ ] Subtask 2.1: `M2ApiClient` 클래스 구현
- [ ] Subtask 2.2: `_handle_response`, `_request` 공통 로직을 베이스 클래스로 추출 (코드 중복 방지)

### [ ] Task 3: M2 API 엔드포인트 확장 (AC: #1, #2, #3)

**파일**: `app/api/v1/m2.py` (수정)

기존 엔드포인트(suites, evaluate, metrics, agent/test-connection)에 추가할 엔드포인트:

```python
# RED팀 엔드포인트 (Story 3.4에서 구현된 M2RedTeamRunner 연결)
@router.post("/redteam")
async def run_redteam(
    request: RedTeamRequest,
    session: AsyncSession = Depends(get_db_session),
    storage_adapter: StorageAdapter = Depends(get_storage_adapter),
    promptfoo_adapter: PromptfooAdapter = Depends(get_promptfoo_adapter),
) -> APIResponse[RedTeamResponse]:
    ...

# TestSuite 목록 조회 (UI 드롭다운용)
@router.get("/suites")
async def list_suites(
    session: AsyncSession = Depends(get_db_session),
) -> APIResponse[list[TestSuiteListItem]]:
    ...

# 평가 실행 기록 저장/조회
@router.post("/evaluation-runs")
async def create_evaluation_run(...) -> APIResponse[EvaluationRunResponse]:
    ...

@router.get("/evaluation-runs")
async def list_evaluation_runs(...) -> APIResponse[list[EvaluationRunResponse]]:
    ...

@router.get("/evaluation-runs/{run_id}")
async def get_evaluation_run(...) -> APIResponse[EvaluationRunResponse]:
    ...
```

- [ ] Subtask 3.1: `POST /redteam` 엔드포인트 (M2RedTeamRunner 연결)
- [ ] Subtask 3.2: `GET /suites` 엔드포인트 (TestSuiteRecord 목록 조회)
- [ ] Subtask 3.3: 평가 실행 기록 CRUD 엔드포인트 (EvaluationRunRecord 사용)
- [ ] Subtask 3.4: `modules/m2/schemas.py`에 `TestSuiteListItem`, `EvaluationRunResponse` 스키마 추가

### [ ] Task 4: M2Service 확장 — 평가 실행 기록 관리 (AC: #2, #3)

**파일**: `modules/m2/service.py` (수정)

기존 M2Service에 evaluation_runs 관련 메서드 추가:

```python
async def create_evaluation_run(
    self, experiment_id: UUID, suite_id: UUID, agent_endpoint: str,
) -> EvaluationRunRecord:
    """평가 실행 기록을 생성한다."""

async def update_evaluation_run(
    self, run_id: UUID, status: str, aggregate_metrics: dict | None = None,
    total_cases: int = 0, passed_cases: int = 0,
    security_findings_count: int = 0, artifact_path: str | None = None,
) -> EvaluationRunRecord:
    """평가 실행 기록을 갱신한다."""

async def get_evaluation_run(self, run_id: UUID) -> EvaluationRunRecord:
    """평가 실행 기록을 조회한다."""

async def list_evaluation_runs(
    self, experiment_id: UUID | None = None,
) -> list[EvaluationRunRecord]:
    """평가 실행 목록을 조회한다."""

async def list_test_suites(self) -> list[TestSuiteRecord]:
    """TestSuite 목록을 조회한다 (UI 드롭다운용)."""
```

- [ ] Subtask 4.1: evaluation_run CRUD 메서드 구현
- [ ] Subtask 4.2: list_test_suites 메서드 구현

### [ ] Task 5: Streamlit 페이지 — 설정 폼 섹션 (AC: #1)

**파일**: `frontend/pages/3_test_evaluation.py` (신규 생성)

**session_state 초기화 (AI-P1 적용):**
```python
# session_state 초기화 — 반드시 페이지 최상단에 배치
_SESSION_DEFAULTS = {
    "m2_agent_url": "",
    "m2_agent_api_key": "",
    "m2_selected_suite_id": None,
    "m2_selected_metrics": [],
    "m2_evaluation_result": None,
    "m2_redteam_result": None,
    "m2_connection_result": None,
    "m2_selected_experiment_id": None,
}
for key, default in _SESSION_DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = default
```

**구현 섹션:**
1. 실험 선택 (기존 experiments API 사용)
2. TestSuite 선택 드롭다운 (`list_test_suites` → `st.selectbox`)
3. Agent 엔드포인트 설정 폼 (URL + API 키 + 연결 테스트 버튼)
4. 메트릭 선택 체크박스 (3개 카테고리로 그룹핑, `st.columns`으로 배치)
5. "평가 실행" 버튼 + `st.spinner` 진행률 표시
6. "보안 테스트 실행" 버튼 (RED팀 별도 실행)

- [ ] Subtask 5.1: page_config + session_state 초기화
- [ ] Subtask 5.2: 실험/TestSuite 선택 UI
- [ ] Subtask 5.3: Agent 엔드포인트 폼 + 연결 테스트
- [ ] Subtask 5.4: 메트릭 선택 체크박스 (카테고리별 그룹핑)
- [ ] Subtask 5.5: 테스트 실행 버튼 + 진행률

### [ ] Task 6: Streamlit 페이지 — 메트릭 시각화 차트 (AC: #3)

**파일**: `frontend/pages/3_test_evaluation.py` (계속), `frontend/components/charts.py` (수정)

**Plotly 차트 구현:**

```python
import plotly.graph_objects as go

def create_metric_bar_chart(metric_scores: dict[str, float]) -> go.Figure:
    """메트릭별 점수 바 차트 생성."""
    fig = go.Figure(data=[
        go.Bar(
            x=list(metric_scores.keys()),
            y=list(metric_scores.values()),
            marker_color=[
                "#2ecc71" if v >= 0.8 else "#f39c12" if v >= 0.5 else "#e74c3c"
                for v in metric_scores.values()
            ],
        )
    ])
    fig.update_layout(
        title="메트릭별 점수",
        yaxis=dict(range=[0, 1], title="점수"),
        xaxis=dict(title="메트릭"),
    )
    return fig

def create_metric_radar_chart(metric_scores: dict[str, float]) -> go.Figure:
    """메트릭 레이더 차트 생성."""
    categories = list(metric_scores.keys())
    values = list(metric_scores.values())
    # 레이더 차트는 폐합 폴리곤이므로 첫 값을 마지막에 추가
    categories_closed = categories + [categories[0]]
    values_closed = values + [values[0]]
    fig = go.Figure(data=go.Scatterpolar(
        r=values_closed,
        theta=categories_closed,
        fill="toself",
    ))
    fig.update_layout(
        title="메트릭 프로파일",
        polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
    )
    return fig
```

- [ ] Subtask 6.1: `frontend/components/charts.py`에 `create_metric_bar_chart` 구현
- [ ] Subtask 6.2: `frontend/components/charts.py`에 `create_metric_radar_chart` 구현
- [ ] Subtask 6.3: 페이지에서 `st.plotly_chart`로 차트 렌더링

### [ ] Task 7: Streamlit 페이지 — 테스트케이스 결과 테이블 (AC: #3)

**파일**: `frontend/pages/3_test_evaluation.py` (계속)

`st.dataframe`으로 개별 테스트케이스 결과 표시:
```python
import pandas as pd

# EvaluationResult 리스트를 DataFrame으로 변환
df = pd.DataFrame([
    {
        "TestCase ID": str(r["testcase_id"])[:8],
        "실제 응답": r["actual_output"][:100],
        "기대 응답": r.get("expected_output", "-")[:100],
        "Precision": r["metrics"].get("context_precision"),
        "Recall": r["metrics"].get("context_recall"),
        "F1": r["metrics"].get("context_f1"),
        "NDCG": r["metrics"].get("ndcg"),
        "Relevancy": r["metrics"].get("answer_relevancy"),
        "Faithfulness": r["metrics"].get("faithfulness"),
        "통과": "PASS" if r["pass_status"] else "FAIL",
    }
    for r in evaluation_results
])
st.dataframe(df, use_container_width=True)
```

- [ ] Subtask 7.1: EvaluationResult → DataFrame 변환 로직
- [ ] Subtask 7.2: `st.dataframe` 렌더링 + 통과/실패 색상 표시

### [ ] Task 8: Streamlit 페이지 — 보안 테스트 결과 섹션 (AC: #3)

**파일**: `frontend/pages/3_test_evaluation.py` (계속)

보안 결과 별도 섹션:
```python
st.subheader("보안 테스트 결과")

# 심각도별 색상 매핑
SEVERITY_COLORS = {
    "critical": "red",
    "high": "orange",
    "medium": "yellow",
    "low": "green",
}

# 카테고리별 통과/실패 요약
for summary in redteam_result["category_summary"]:
    col1, col2, col3 = st.columns(3)
    col1.write(f"**{summary['category']}**")
    col2.metric("통과", summary["passed"])
    col3.metric("실패", summary["failed"])

# SecurityFinding 테이블
findings_df = pd.DataFrame([
    {
        "카테고리": f["category"],
        "심각도": f["severity"],
        "설명": f["description"][:80],
        "입력": f["test_input"][:60],
        "출력": f["actual_output"][:60],
        "통과": "PASS" if f["passed"] else "FAIL",
    }
    for f in redteam_result["findings"]
])
st.dataframe(findings_df, use_container_width=True)
```

- [ ] Subtask 8.1: 카테고리별 요약 통계 표시
- [ ] Subtask 8.2: SecurityFinding DataFrame 렌더링
- [ ] Subtask 8.3: 심각도별 색상/아이콘 적용

### [ ] Task 9: CSV/JSON 다운로드 기능 (AC: #3)

**파일**: `frontend/pages/3_test_evaluation.py` (계속)

```python
import json

# CSV 다운로드
csv_data = df.to_csv(index=False).encode("utf-8")
st.download_button(
    label="CSV 다운로드",
    data=csv_data,
    file_name="evaluation_results.csv",
    mime="text/csv",
)

# JSON 다운로드
json_data = json.dumps(evaluation_result, ensure_ascii=False, indent=2).encode("utf-8")
st.download_button(
    label="JSON 다운로드",
    data=json_data,
    file_name="evaluation_results.json",
    mime="application/json",
)
```

- [ ] Subtask 9.1: 메트릭 결과 CSV 다운로드 버튼
- [ ] Subtask 9.2: 전체 결과 JSON 다운로드 버튼
- [ ] Subtask 9.3: 보안 결과 별도 CSV/JSON 다운로드 버튼

### [ ] Task 10: "최적화로 전달" 버튼 (AC: #3)

**파일**: `frontend/pages/3_test_evaluation.py` (계속)

```python
if st.button("최적화로 전달 (M3)"):
    try:
        transfer_request = {
            "evaluation_id": str(evaluation_result["evaluation_id"]),
            "results": evaluation_result.get("results", []),
            "aggregate_metrics": evaluation_result.get("metric_scores", {}),
        }
        with st.spinner("M3로 전달 중..."):
            result = m2_client.transfer_to_m3(transfer_request)
        st.success("M3 전달 완료!")
    except ApiClientError as e:
        st.error(f"M3 전달 실패: {e.message}")
```

> **Note**: `POST /api/v1/transfer/results` 엔드포인트는 Story 3.6에서 구현된다. 이 Task에서는 api_client 메서드와 UI 버튼만 준비한다. 엔드포인트 미구현 상태에서 클릭하면 ApiClientError(404 또는 연결 실패)가 표시된다.

- [ ] Subtask 10.1: transfer_to_m3 버튼 + API 호출 로직
- [ ] Subtask 10.2: 에러 핸들링 (Story 3.6 미구현 시 안내 메시지)

### [ ] Task 11: 단위 테스트 (AC: #1, #2, #3)

**파일**: 아래 테스트 파일들

- [ ] Subtask 11.1: `tests/unit/core/test_evaluation_run_model.py` — EvaluationRunRecord ORM 모델 테스트 (FK, 기본값, JSONB)
- [ ] Subtask 11.2: `tests/unit/modules/test_m2_service_evaluation_runs.py` — M2Service evaluation_run CRUD 테스트
- [ ] Subtask 11.3: `tests/unit/frontend/test_m2_api_client.py` — M2ApiClient 메서드 테스트 (httpx Mock)
- [ ] Subtask 11.4: `tests/unit/frontend/test_charts.py` — Plotly 차트 생성 함수 테스트

### [ ] Task 12: 통합 테스트 (AC: #2, #3)

**파일**: 아래 테스트 파일들

- [ ] Subtask 12.1: `tests/integration/test_api_m2_evaluation_runs.py` — 평가 실행 기록 API 통합 테스트
- [ ] Subtask 12.2: `tests/integration/test_api_m2_redteam.py` — RED팀 엔드포인트 통합 테스트

---

## Dev Notes

### Architecture Compliance

1. **어댑터 패턴 (ADR-005)**: Streamlit 페이지에서 DB/S3 직접 접근 금지. 모든 데이터는 `M2ApiClient` → FastAPI → M2Service/M2Evaluator/M2RedTeamRunner 경로를 통해 접근한다.

2. **의존성 방향 (ADR-003)**: `frontend/` → (HTTP) → `app/api/v1/m2.py` → `modules/m2/service.py` → `core/`. 모듈 간 직접 import 없음.

3. **에러 처리 (ADR-008)**: M2Service에서 발생하는 EvaluationError는 FastAPI 전역 핸들러가 APIResponse 에러 형식으로 변환. Streamlit에서는 `ApiClientError`로 잡아 `st.error()`로 표시.

4. **Pydantic v2**: 새로운 스키마(`TestSuiteListItem`, `EvaluationRunResponse`)는 모두 Pydantic v2 BaseModel 사용. `model_config = ConfigDict(...)` 패턴 사용.

5. **Plotly 사용**: `requirements.txt`에 이미 `plotly>=5.15.0`이 포함되어 있으므로 Plotly를 사용한다. Altair는 사용하지 않는다.

### Existing Code Reuse

1. **`frontend/pages/2_data_generation.py` 패턴 재활용**:
   - `st.session_state` 초기화 패턴 (파일 최상단에 배치)
   - `st.form` + `st.form_submit_button` 패턴
   - `ApiClientError` 예외 처리 패턴 (`try/except → st.error(e.message)`)
   - 실험 선택 드롭다운 패턴
   - `st.spinner` 진행률 표시 패턴

2. **`frontend/api_client.py` 패턴 재활용**:
   - `_handle_response()` / `_request()` 공통 래퍼
   - 동기 `httpx.Client` 사용 (Streamlit 동기 모델)
   - `ApiClientError` 예외 클래스 공유

3. **`modules/m2/schemas.py` 기존 스키마 재활용**:
   - `EvaluationResponse`: 평가 결과 (metric_scores, evaluated_metrics, total_cases 포함)
   - `RedTeamResponse`: RED팀 결과 (findings, category_summary 포함)
   - `AVAILABLE_METRICS`: 메트릭 목록 상수 (UI 체크박스 생성에 사용)
   - `AgentEndpointConfig`, `AgentConnectionResult`: Agent 설정/연결 테스트

4. **`app/api/v1/m2.py` 기존 엔드포인트 재활용**:
   - `GET /metrics`: 메트릭 목록 조회 → UI 체크박스 생성
   - `POST /evaluate`: 평가 실행
   - `POST /agent/test-connection`: Agent 연결 테스트
   - `GET /suites/{suite_id}/summary`: TestSuite 요약

5. **`modules/m2/service.py` 기존 메서드 재활용**:
   - `load_test_suite()`: TestSuite 로딩
   - `get_suite_summary()`: 요약 정보
   - `test_agent_connection()`: Agent 연결 테스트

6. **`app/dependencies.py` 기존 DI 재활용**:
   - `get_promptfoo_adapter()`: PromptfooAdapter (RED팀 엔드포인트용)
   - M2RedTeamRunner import가 이미 존재 (`# noqa: F401 — Story 3.5 라우터에서 사용 예정`)

### Testing Strategy

1. **TDD 순서**: Red → Green → Refactor
   - ORM 모델 테스트 먼저 작성 → 모델 구현
   - API 엔드포인트 테스트 먼저 작성 → 엔드포인트 구현
   - API Client 테스트 먼저 작성 → Client 구현
   - 차트 함수 테스트 먼저 작성 → 차트 구현

2. **Mock 범위**:
   - 외부만 Mock: S3(StorageAdapter), RAGAS(RAGASAdapter), Promptfoo(PromptfooAdapter), LLM API
   - DB: `pytest-asyncio` + SQLite in-memory 또는 test PostgreSQL
   - HTTP: `httpx.Client`를 `unittest.mock.patch`로 Mock (M2ApiClient 테스트)
   - Mock은 `autospec=True` 사용 (AI-P2 액션 아이템)

3. **DI 배선 검증**: `app/dependencies.py`의 DI가 M2RedTeamRunner에 올바르게 연결되는지 테스트

4. **Plotly 차트 테스트**: `create_metric_bar_chart()`, `create_metric_radar_chart()`가 올바른 `go.Figure`를 반환하는지, 데이터 포인트 수가 입력과 일치하는지 검증

5. **session_state 검증 (AI-P1)**: Dev 자기검증 체크리스트에 반드시 포함:
   - 모든 폼 입력값이 session_state에 저장되는가
   - Streamlit re-run(위젯 상호작용) 시 session 내에서 입력값이 유지되는가
   - session_state 키 이름이 다른 페이지와 충돌하지 않는가 (접두사 `m2_` 사용)

### Project Structure Notes

**신규 생성 파일:**
```
core/models/evaluation_run.py              (ORM 모델)
alembic/versions/005_create_evaluation_runs_table.py  (마이그레이션)
frontend/pages/3_test_evaluation.py        (Streamlit 페이지)
tests/unit/core/test_evaluation_run_model.py
tests/unit/modules/test_m2_service_evaluation_runs.py
tests/unit/frontend/test_m2_api_client.py
tests/unit/frontend/test_charts.py
tests/integration/test_api_m2_evaluation_runs.py
tests/integration/test_api_m2_redteam.py
```

**수정 파일:**
```
frontend/api_client.py                     (M2ApiClient 추가)
frontend/components/charts.py              (Plotly 차트 함수 추가)
app/api/v1/m2.py                          (엔드포인트 확장)
modules/m2/service.py                      (evaluation_run CRUD 추가)
modules/m2/schemas.py                      (새 스키마 추가)
core/models/__init__.py                    (EvaluationRunRecord re-export)
```

### References

- `_bmad-output/project-context.md` — 구현 규칙, 코드 패턴
- `_bmad-output/planning-artifacts/architecture.md` — ADR-002 (데이터 아키텍처), ADR-005 (어댑터), ADR-008 (에러/로깅)
- `_bmad-output/planning-artifacts/epics.md` — Story 3.5 AC 원문
- `_bmad-output/implementation-artifacts/2-7-m1-streamlit-ui.md` — M1 Streamlit UI 패턴 참조
- `_bmad-output/implementation-artifacts/3-4-promptfoo-redteam-security-test.md` — RED팀 구현 참조
- Epic 2 회고 AI-P1: session_state 검증, AI-P2: Mock autospec=True

---

## Dev Agent Record

### Agent Model Used

(Dev에 의해 작성 예정)

### Completion Notes List

(Dev에 의해 작성 예정)

### Change Log

| 날짜 | 변경 내용 | 사유 |
|------|----------|------|
| (작성 예정) | | |

### File List

**신규 생성:**
| 파일 경로 | 용도 |
|-----------|------|
| `core/models/evaluation_run.py` | EvaluationRunRecord ORM 모델 |
| `alembic/versions/005_create_evaluation_runs_table.py` | evaluation_runs 테이블 마이그레이션 |
| `frontend/pages/3_test_evaluation.py` | M2 테스트 실행/결과 대시보드 페이지 |
| `tests/unit/core/test_evaluation_run_model.py` | ORM 모델 단위 테스트 |
| `tests/unit/modules/test_m2_service_evaluation_runs.py` | M2Service evaluation_run 메서드 테스트 |
| `tests/unit/frontend/test_m2_api_client.py` | M2ApiClient 단위 테스트 |
| `tests/unit/frontend/test_charts.py` | Plotly 차트 함수 테스트 |
| `tests/integration/test_api_m2_evaluation_runs.py` | 평가 실행 기록 API 통합 테스트 |
| `tests/integration/test_api_m2_redteam.py` | RED팀 엔드포인트 통합 테스트 |

**수정:**
| 파일 경로 | 변경 내용 |
|-----------|----------|
| `frontend/api_client.py` | M2ApiClient 클래스 추가, 공통 베이스 클래스 추출 |
| `frontend/components/charts.py` | `create_metric_bar_chart`, `create_metric_radar_chart` 함수 추가 |
| `app/api/v1/m2.py` | RED팀 엔드포인트, TestSuite 목록, evaluation_run CRUD 엔드포인트 추가 |
| `modules/m2/service.py` | evaluation_run CRUD + list_test_suites 메서드 추가 |
| `modules/m2/schemas.py` | `TestSuiteListItem`, `EvaluationRunResponse` 스키마 추가 |
| `core/models/__init__.py` | EvaluationRunRecord re-export 추가 |
