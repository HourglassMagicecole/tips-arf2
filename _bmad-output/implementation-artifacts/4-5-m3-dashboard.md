# Story 4.5: M3 시각화 대시보드 (Streamlit UI)

Status: done

## Story

As a ML 엔지니어,
I want Trial 비교 차트와 파라미터 영향도를 대시보드에서 시각적으로 확인할 수 있기를,
So that 최적화 결과를 직관적으로 분석할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: 파이프라인 설정 폼 + 평가 지표 선택 + "최적화 시작" 버튼 + 진행 상태

**Given** M3 대시보드 페이지가 없을 때
**When** frontend/pages/4_optimization.py를 구현하면
**Then** 파이프라인 노드별 모듈/파라미터 설정 폼이 제공된다
**And** 평가 지표 선택 체크박스가 제공된다
**And** "최적화 시작" 버튼과 진행 상태 표시가 제공된다

### AC-2: Trial 비교 메트릭 차트 (Plotly)

**Given** 최적화 결과가 존재할 때
**When** 결과 대시보드를 조회하면
**Then** 전체 Trial의 메트릭 점수를 비교하는 차트가 표시된다 (Plotly 기반)

### AC-3: 파라미터 영향도 시각화

**Given** 최적화 결과가 존재할 때
**When** 결과 대시보드를 조회하면
**Then** 각 파라미터가 성능에 미치는 영향도가 시각화된다

### AC-4: 인터랙티브 차트 + YAML 다운로드

**Given** 최적화 결과가 존재할 때
**When** 결과 대시보드를 조회하면
**Then** 인터랙티브 차트(확대/축소, 호버 정보)가 제공된다
**And** 최적 설정을 YAML로 st.download_button을 통해 다운로드할 수 있다

**커버하는 요구사항:** FR-M3-009

---

## Tasks / Subtasks

### Task 1: M3ApiClient — `frontend/api_client.py` (AC: #1, #2, #3, #4)

기존 `_BaseApiClient`를 상속하여 M3 전용 HTTP 클라이언트를 추가한다. M2ApiClient 패턴을 따른다.

- [ ] Task 1.1: 테스트 먼저 작성 (RED) — `tests/unit/frontend/test_api_client_m3.py`
  - **M3ApiClient 인스턴스 생성:**
    - `M3ApiClient` 클래스가 `_BaseApiClient`를 상속하는지 검증
    - `base_url`이 환경변수 `API_BASE_URL` 또는 기본값 `http://localhost:8000`인지 검증
    - `client`가 `httpx.Client` 인스턴스인지 검증
    - timeout 설정: connect=30초, read=300초 (최적화는 장시간 소요 가능)
  - **get_pipeline_registry():**
    - `GET /api/v1/m3/pipeline/registry` 호출 검증
    - 정상 응답 시 dict 반환 검증
    - ApiClientError 시 예외 전파 검증
  - **create_pipeline_config(request):**
    - `POST /api/v1/m3/pipeline/config` 호출 + JSON body 전달 검증
    - 정상 응답 시 dict 반환 검증
  - **start_optimization(request):**
    - `POST /api/v1/m3/optimization/start` 호출 + JSON body 전달 검증
    - 정상 응답 시 dict 반환 (task_id 포함) 검증
  - **get_optimization_status(task_id):**
    - `GET /api/v1/m3/optimization/task/{task_id}/status` 호출 검증
    - 정상 응답 시 dict 반환 (state, progress 포함) 검증
  - **get_optimization_run(optimization_run_id):**
    - `GET /api/v1/m3/optimization/{optimization_run_id}` 호출 검증
    - 정상 응답 시 dict 반환 검증
  - **get_optimization_report(optimization_run_id):**
    - `GET /api/v1/m3/optimization/{optimization_run_id}/report` 호출 검증
    - 정상 응답 시 dict 반환 (OptimizationReportResponse 구조) 검증
  - **download_optimization_yaml(optimization_run_id):**
    - `GET /api/v1/m3/optimization/{optimization_run_id}/report/download` 호출 검증
    - **주의:** 이 엔드포인트는 JSON이 아닌 YAML bytes를 반환하므로, `_handle_response`의 `.json()` 파싱이 아닌 raw bytes 반환이 필요
    - 별도 메서드 구현: `_request`를 사용하지 않고 `client.get()` → `response.content` (bytes) 반환
    - Content-Type: `application/x-yaml` 검증
    - HTTPStatusError 시 ApiClientError 변환 검증
  - **list_experiments():**
    - `GET /api/v1/experiments` 호출 검증 (M1/M2 클라이언트와 동일)

  **Mock 전략 (autospec=True 필수, AI-P2):**
  - `httpx.Client`를 Mock하여 request/response 흐름 검증
  - 또는 `respx` 라이브러리로 HTTP 모킹 (프로젝트에 이미 의존성 있는지 확인 필요)

- [ ] Task 1.2: 구현 — `frontend/api_client.py` (기존 파일에 M3ApiClient 클래스 추가)
  ```python
  class M3ApiClient(_BaseApiClient):
      """M3 모듈 HTTP 클라이언트.

      모든 M3 관련 API 호출이 이 클래스를 통해 이루어진다.
      최적화 작업의 장시간 소요를 고려하여 read timeout을 300초로 설정한다.
      Streamlit에서 DB/S3에 직접 접근하지 않는다 (fatal_implications #9).
      """

      def __init__(self) -> None:
          self.base_url = os.getenv("API_BASE_URL", "http://localhost:8000")
          self.client = httpx.Client(
              base_url=self.base_url,
              timeout=httpx.Timeout(30.0, read=300.0),
          )

      def get_pipeline_registry(self) -> dict:
          """GET /api/v1/m3/pipeline/registry — 파이프라인 레지스트리 조회."""
          return self._request("GET", "/api/v1/m3/pipeline/registry")

      def create_pipeline_config(self, request: dict) -> dict:
          """POST /api/v1/m3/pipeline/config — 파이프라인 구성 생성."""
          return self._request("POST", "/api/v1/m3/pipeline/config", json=request)

      def start_optimization(self, request: dict) -> dict:
          """POST /api/v1/m3/optimization/start — 최적화 비동기 시작."""
          return self._request("POST", "/api/v1/m3/optimization/start", json=request)

      def get_optimization_status(self, task_id: str) -> dict:
          """GET /api/v1/m3/optimization/task/{task_id}/status — 작업 상태 조회."""
          return self._request("GET", f"/api/v1/m3/optimization/task/{task_id}/status")

      def get_optimization_run(self, optimization_run_id: str) -> dict:
          """GET /api/v1/m3/optimization/{optimization_run_id} — 실행 기록 조회."""
          return self._request("GET", f"/api/v1/m3/optimization/{optimization_run_id}")

      def get_optimization_report(self, optimization_run_id: str) -> dict:
          """GET /api/v1/m3/optimization/{optimization_run_id}/report — 리포트 조회."""
          return self._request("GET", f"/api/v1/m3/optimization/{optimization_run_id}/report")

      def download_optimization_yaml(self, optimization_run_id: str) -> bytes:
          """GET /api/v1/m3/optimization/{id}/report/download — YAML 다운로드.

          JSON이 아닌 YAML bytes를 반환하므로 _request가 아닌 직접 호출.
          """
          url = f"/api/v1/m3/optimization/{optimization_run_id}/report/download"
          try:
              response = self.client.get(url)
          except httpx.RequestError as e:
              raise ApiClientError(f"서버 연결 실패: {e}", status_code=0) from e
          try:
              response.raise_for_status()
          except httpx.HTTPStatusError as e:
              try:
                  body = e.response.json()
                  msg = body.get("error", {}).get("message", str(e))
              except Exception:
                  msg = str(e)
              raise ApiClientError(msg, e.response.status_code) from e
          return response.content

      def list_experiments(self) -> dict:
          """GET /api/v1/experiments — 실험 목록 조회."""
          return self._request("GET", "/api/v1/experiments")
  ```

### Task 2: 4_optimization.py 메인 페이지 — 설정 폼, 시작 버튼, 진행률 (AC: #1)

`frontend/pages/4_optimization.py`를 신규 생성한다. 3_test_evaluation.py 패턴을 따른다.

- [ ] Task 2.1: 구현 — `frontend/pages/4_optimization.py`

  **페이지 구조:**
  ```
  [page_config + title]
  [session_state 초기화 (m3_ 접두사)]
  [실험 선택 드롭다운]
  [파이프라인 노드별 모듈/파라미터 설정 폼]
    - 레지스트리 API에서 노드/모듈 목록 로드
    - 노드별 expander로 모듈 선택 (selectbox)
    - 선택된 모듈의 파라미터 입력 (default_parameters 기반 number_input/text_input)
  [평가 지표 선택 체크박스]
    - 레지스트리 API에서 3개 카테고리(retrieval, token, generation) 지표 목록 로드
    - 카테고리별 columns에 체크박스 배치
  [필수 입력 필드]
    - project_dir (text_input)
    - qa_data_path (text_input)
    - corpus_data_path (text_input)
  ["최적화 시작" 버튼]
    - 검증: 최소 1개 노드 선택, 최소 1개 지표 선택, 필수 경로 입력
    - 1단계: create_pipeline_config → s3_path 수신
    - 2단계: start_optimization → task_id 수신 → session_state에 저장
    - 3단계: 진행 상태 폴링 (st.spinner + time.sleep 루프)
      - get_optimization_status(task_id) 호출
      - state별 분기: PENDING/STARTED → 대기, PROGRESS → 진행률 표시, SUCCESS → 결과 로드, FAILURE → 에러 표시
    - 완료 시: optimization_run_id를 session_state에 저장 → 리포트 로드
  [진행 상태 표시]
    - st.progress() 바 + st.text() 상태 메시지
    - PROGRESS state일 때: progress.current/progress.total 비율 표시
  ```

  **session_state 키 (m3_ 접두사, AI-P1):**
  ```python
  _SESSION_DEFAULTS = {
      "m3_selected_experiment_id": None,
      "m3_node_selections": {},        # {node_type: {"module_type": str, "parameters": dict}}
      "m3_selected_metrics": [],
      "m3_project_dir": "",
      "m3_qa_data_path": "",
      "m3_corpus_data_path": "",
      "m3_task_id": None,
      "m3_optimization_run_id": None,
      "m3_report_data": None,
      "m3_optimization_status": None,
  }
  ```

  **주의사항:**
  - frontend/ 디렉토리는 테스트 커버리지 제외 대상이므로 이 파일 자체의 단위 테스트는 불필요
  - 모든 API 통신은 M3ApiClient 경유 (fatal_implications #9)
  - Plotly 차트는 Task 3에서 생성하는 함수를 import하여 `st.plotly_chart()`로 렌더링

### Task 3: 차트 컴포넌트 — Trial 비교, 파라미터 영향도 (AC: #2, #3, #4)

기존 `frontend/components/charts.py`에 M3 전용 차트 생성 함수를 추가한다.

- [ ] Task 3.1: 테스트 먼저 작성 (RED) — `tests/unit/frontend/test_charts_m3.py`
  - **create_trial_comparison_chart(trials_data):**
    - 입력: Trial 목록 (`list[dict]`, 각 dict에 `trial_id`, `metric_scores: dict[str, float]`)
    - 출력: `go.Figure` (grouped bar chart)
    - 검증: Figure 객체의 data 트레이스 수가 메트릭 수와 일치하는지
    - 검증: x축이 Trial ID, y축이 점수(0~1 범위)인지
    - 검증: 빈 리스트 입력 시 빈 Figure 반환
    - 검증: hover 정보에 Trial ID + 메트릭 이름 + 점수가 포함되는지
  - **create_parameter_impact_chart(node_configs, metric_scores):**
    - 입력: 노드별 설정 리스트 (`list[dict]`, 각 dict에 `node_type`, `module_type`, `parameters`)
             + 해당 Trial의 메트릭 점수
    - 출력: `go.Figure` (heatmap 또는 bar chart)
    - 검증: Figure 객체 생성 검증
    - 검증: 빈 입력 시 빈 Figure 반환
    - 검증: 노드별 파라미터가 시각화에 반영되는지 (최소 축 라벨 존재 검증)
  - **create_improvement_gauge(improvement_rate, target):**
    - 입력: 개선율 float, 목표 float (기본 5.0)
    - 출력: `go.Figure` (indicator/gauge)
    - 검증: Figure 객체 생성 검증
    - 검증: 목표 이상 시 초록, 미달 시 빨강 색상
    - 검증: None 입력 시 0.0으로 처리

  **Mock 전략:** Plotly는 프레젠테이션 라이브러리이므로 Mock 불필요. 반환된 go.Figure의 data/layout 속성만 검증.

- [ ] Task 3.2: 구현 — `frontend/components/charts.py` (기존 파일에 추가)
  ```python
  def create_trial_comparison_chart(
      trials_data: list[dict],
  ) -> go.Figure:
      """Trial별 메트릭 점수 비교 grouped bar chart를 생성한다.

      Args:
          trials_data: Trial 목록. 각 dict 구조:
              {"trial_id": int, "metric_scores": {"metric_name": float, ...}}

      Returns:
          Plotly go.Figure (grouped bar chart).
          빈 리스트 입력 시 빈 Figure 반환.
      """
      ...


  def create_parameter_impact_chart(
      node_configs: list[dict],
      metric_scores: dict[str, float],
  ) -> go.Figure:
      """노드별 모듈/파라미터가 성능에 미치는 영향도 차트를 생성한다.

      노드별로 선택된 모듈 타입과 해당 Trial의 메트릭 점수를 시각화한다.
      Heatmap 또는 horizontal bar chart로 표현한다.

      Args:
          node_configs: 노드별 설정 리스트. 각 dict 구조:
              {"node_type": str, "module_type": str, "parameters": dict}
          metric_scores: 해당 Trial의 메트릭 점수 dict.

      Returns:
          Plotly go.Figure.
          빈 입력 시 빈 Figure 반환.
      """
      ...


  def create_improvement_gauge(
      improvement_rate: float | None,
      target: float = 5.0,
  ) -> go.Figure:
      """성능 개선율 게이지 차트를 생성한다.

      NFR-P06 목표(기본 5%) 대비 개선율을 게이지로 표시한다.

      Args:
          improvement_rate: 성능 개선율 (%). None이면 0.0으로 처리.
          target: NFR-P06 목표 개선율 (%). 기본 5.0.

      Returns:
          Plotly go.Figure (indicator gauge).
      """
      ...
  ```

  **차트 상세 설계:**

  1. **create_trial_comparison_chart** (AC-2):
     - Grouped bar chart: x축 = Trial ID, y축 = 점수(0~1), 색상 = 메트릭별
     - 모든 Trial의 메트릭을 나란히 비교
     - 최적 Trial을 강조 표시 (예: 테두리 또는 별표)
     - `hovertemplate`으로 Trial ID, 메트릭 이름, 정확한 점수 표시
     - Plotly의 기본 인터랙티브 기능(확대/축소, 호버) 활용 (AC-4)

  2. **create_parameter_impact_chart** (AC-3):
     - Horizontal bar chart: y축 = "node_type: module_type", x축 = 대표 메트릭 점수
     - 각 노드에서 어떤 모듈이 선택되었고 성능이 얼마인지 시각화
     - 색상: 점수에 따라 gradational (낮음=빨강, 높음=초록)
     - 호버: 파라미터 상세값 표시

  3. **create_improvement_gauge** (AC-2 보조):
     - Plotly Indicator (gauge 모드)
     - 현재 개선율 vs 목표(5%) 시각화
     - 목표 이상: 초록, 미달: 빨강

### Task 4: 결과 대시보드 섹션 — 리포트 표시, 인터랙티브 차트, YAML 다운로드 (AC: #2, #3, #4)

`frontend/pages/4_optimization.py`에 결과 표시 섹션을 추가한다.

- [ ] Task 4.1: 구현 — `frontend/pages/4_optimization.py` (Task 2에서 생성한 파일에 추가)

  **결과 대시보드 구조:**
  ```
  [st.divider()]
  [st.header("최적화 결과")]
    - m3_optimization_run_id가 session_state에 있을 때만 표시
    - M3ApiClient.get_optimization_report(run_id) 호출하여 리포트 데이터 로드

  [요약 지표 (st.metric)]
    - 총 Trial 수 (total_trials)
    - 최적 Trial 번호 (best_trial_id)
    - 성능 개선율 (improvement_rate) — % 표시
    - NFR-P06 달성 여부 (meets_improvement_target) — 달성/미달 표시

  [개선율 게이지]
    - create_improvement_gauge(improvement_rate, improvement_target_pct) 호출
    - st.plotly_chart(fig, use_container_width=True)

  [Trial 비교 차트 (AC-2)]
    - 리포트의 trial 데이터를 create_trial_comparison_chart()에 전달
    - st.plotly_chart(fig, use_container_width=True)

  [파라미터 영향도 차트 (AC-3)]
    - 리포트의 node_configs를 create_parameter_impact_chart()에 전달
    - st.plotly_chart(fig, use_container_width=True)

  [노드별 최적 설정 테이블]
    - node_configs 리스트를 pandas DataFrame으로 변환
    - 컬럼: 노드, 모듈, 파라미터
    - st.dataframe(df, use_container_width=True)

  [약점 영역 표시]
    - weak_points 리스트가 있을 때 표시
    - 각 약점: area, metric_name, current_score, target_score, description
    - st.dataframe() 또는 st.table()

  [YAML 다운로드 (AC-4)]
    - M3ApiClient.download_optimization_yaml(run_id) 호출하여 YAML bytes 수신
    - st.download_button(
          label="최적 설정 YAML 다운로드",
          data=yaml_bytes,
          file_name=f"best_config_{run_id}.yaml",
          mime="application/x-yaml",
          key="m3_download_yaml",
      )
  ```

  **Trial 데이터 구성 (중요):**
  현재 `OptimizationReportResponse`에는 개별 Trial 데이터(trial별 메트릭 점수)가 포함되어 있지 않다.
  `OptimizationRunRecord`의 `best_config`와 `improvement_rate`만 저장되어 있다.

  **대안 접근:**
  - 리포트의 `node_configs`를 Trial 비교 대신 최적 설정의 노드별 분석으로 활용
  - Trial 비교 차트에는 현재 가용한 데이터(최적 Trial의 메트릭 점수 + 개선율)를 표시
  - 향후 Trial별 상세 데이터가 추가되면 차트를 확장 가능하도록 인터페이스 설계
  - **현재 구현 범위**: 최적 Trial의 노드별 메트릭 분석 차트 + 개선율 게이지 + 노드별 설정 테이블

### Task 5: 단위 테스트 — M3ApiClient, 차트 함수 (AC: 전체)

frontend/ 디렉토리가 커버리지 제외이므로, 테스트 가능한 로직만 단위 테스트한다.

- [ ] Task 5.1: M3ApiClient 테스트 — `tests/unit/frontend/test_api_client_m3.py`
  - Task 1.1에서 정의한 테스트 항목 구현
  - Mock 대상: `httpx.Client` (autospec=True)
  - 총 테스트 케이스: 약 15건
    - 정상 호출 7건 (각 메서드별)
    - 에러 처리 4건 (HTTPStatusError, RequestError, YAML 다운로드 에러)
    - 초기화 검증 2건 (기본 URL, 환경변수 URL)
    - YAML 다운로드 특수 처리 2건 (bytes 반환, Content-Type 확인)

- [ ] Task 5.2: M3 차트 함수 테스트 — `tests/unit/frontend/test_charts_m3.py`
  - Task 3.1에서 정의한 테스트 항목 구현
  - Mock 불필요 (Plotly는 프레젠테이션 라이브러리, 직접 실행)
  - 총 테스트 케이스: 약 12건
    - create_trial_comparison_chart: 정상 4건, 빈 입력 1건
    - create_parameter_impact_chart: 정상 3건, 빈 입력 1건
    - create_improvement_gauge: 목표 달성 1건, 미달 1건, None 입력 1건

### Task 6: DI 등록 확인 + 엔드-투-엔드 수동 검증 체크리스트

- [ ] Task 6.1: DI 등록 확인
  - `app/dependencies.py`에 M3 관련 DI가 이미 등록되어 있는지 확인 (Story 4.1~4.4에서 완료됨)
  - `get_m3_service()`, `get_m3_report_service()` 존재 확인
  - 추가 DI 등록 불필요 (이 Story는 프론트엔드 전용)

- [ ] Task 6.2: 수동 검증 체크리스트 (Streamlit UI는 자동 테스트 불가)
  - [ ] `streamlit run frontend/app.py`로 앱 시작
  - [ ] "최적화" 페이지 접근 가능
  - [ ] 파이프라인 노드별 모듈 선택 폼 렌더링 확인
  - [ ] 평가 지표 체크박스 렌더링 확인
  - [ ] "최적화 시작" 버튼 클릭 시 입력 검증 동작 확인
  - [ ] (백엔드 가동 시) 최적화 실행 → 진행 상태 표시 → 결과 대시보드 렌더링
  - [ ] Trial 비교 차트: 확대/축소, 호버 정보 확인
  - [ ] 파라미터 영향도 차트: 노드별 모듈 시각화 확인
  - [ ] YAML 다운로드 버튼 동작 확인

---

## Dev Notes

### 기존 패턴 참조 (3_test_evaluation.py)

이 Story는 Story 3.5(M2 대시보드)와 동일한 패턴을 따른다.

**공통 패턴:**
1. `st.set_page_config(page_title="...", layout="wide")` 페이지 설정
2. API 클라이언트 인스턴스 생성 (`m3_client = M3ApiClient()`)
3. session_state 초기화 (`m3_` 접두사로 모든 키 관리)
4. API 호출 → `try/except ApiClientError` → `st.error(e.message)`
5. Plotly 차트: `st.plotly_chart(fig, use_container_width=True)`
6. 다운로드: `st.download_button(label=..., data=..., file_name=..., mime=..., key=...)`

**3_test_evaluation.py와 다른 점:**
- M3는 비동기 최적화(Celery)를 사용하므로 진행 상태 폴링 로직이 필요
- M3는 파이프라인 노드/모듈 설정이 복잡하므로 동적 폼 생성이 필요
- M3 차트는 Trial 비교와 파라미터 영향도가 핵심 (M2는 메트릭 바/레이더 차트)

### Celery 작업 상태 폴링 패턴

```python
import time

# 최적화 시작 후 진행 상태 폴링
if st.session_state.get("m3_task_id"):
    task_id = st.session_state["m3_task_id"]
    status_placeholder = st.empty()
    progress_bar = st.progress(0)

    while True:
        try:
            status_resp = m3_client.get_optimization_status(task_id)
            status_data = status_resp.get("data", {})
            state = status_data.get("state", "PENDING")

            if state == "PROGRESS":
                progress = status_data.get("progress", {})
                current = progress.get("current", 0)
                total = progress.get("total", 1)
                pct = current / total if total > 0 else 0
                progress_bar.progress(pct)
                status_placeholder.text(f"최적화 진행 중... ({current}/{total} trials)")
            elif state == "SUCCESS":
                progress_bar.progress(1.0)
                result = status_data.get("result", {})
                st.session_state["m3_optimization_run_id"] = result.get("optimization_run_id")
                st.success("최적화 완료!")
                break
            elif state == "FAILURE":
                error = status_data.get("error", {})
                st.error(f"최적화 실패: {error.get('message', '알 수 없는 오류')}")
                break
            else:
                status_placeholder.text(f"상태: {state}")

            time.sleep(3)  # 3초 간격 폴링
        except ApiClientError as e:
            st.error(f"상태 조회 실패: {e.message}")
            break
```

**주의:** `time.sleep` + while 루프는 Streamlit의 동기 실행 모델에서 UI를 블로킹한다.
대안으로 `st.rerun()` + session_state 상태 머신 패턴을 사용할 수 있다.
Dev가 두 접근 중 적절한 것을 선택한다.

### 파이프라인 노드 설정 폼 동적 생성

```python
# 레지스트리 API에서 노드/모듈 정보 로드
registry = m3_client.get_pipeline_registry()
nodes_registry = registry.get("data", {}).get("nodes", {})

# 노드별 설정 폼
for node_type, modules in nodes_registry.items():
    with st.expander(f"노드: {node_type}", expanded=False):
        module_names = [m.get("module_type", "") for m in modules]
        selected_module = st.selectbox(
            "모듈 선택",
            options=module_names,
            key=f"m3_node_{node_type}_module",
        )
        # 선택된 모듈의 기본 파라미터 표시
        selected_info = next((m for m in modules if m.get("module_type") == selected_module), None)
        if selected_info:
            params = selected_info.get("default_parameters", {})
            for param_name, default_value in params.items():
                # 타입에 따라 입력 위젯 선택
                if isinstance(default_value, (int, float)):
                    st.number_input(param_name, value=default_value, key=f"m3_param_{node_type}_{param_name}")
                else:
                    st.text_input(param_name, value=str(default_value), key=f"m3_param_{node_type}_{param_name}")
```

### Trial 데이터 한계와 대안

**현재 제약:** `OptimizationReportResponse`는 best Trial의 설정만 포함한다. 개별 Trial별 메트릭 점수 목록은 DB에 저장되어 있지 않다 (Story 4.3에서 `total_trials`와 `best_trial_id`만 저장).

**대안 설계:**
1. `node_configs` (최적 Trial의 노드별 설정)를 메트릭 점수와 연관지어 시각화
2. `improvement_rate`를 게이지 차트로 단독 표시
3. Trial 비교 차트는 노드별 최적 모듈의 기여도 분석으로 대체
4. 향후 Trial별 상세 데이터가 추가되면 (`trials: list[TrialResult]` 등) create_trial_comparison_chart를 full 기능으로 확장

### Plotly 인터랙티브 차트 (AC-4)

Plotly의 기본 동작이 인터랙티브(확대/축소, 호버, 범례 토글)를 제공한다.
`st.plotly_chart(fig, use_container_width=True)` 호출만으로 AC-4의 인터랙티브 요건을 충족한다.
추가 설정:
- `fig.update_layout(hovermode="x unified")` — 같은 x축의 모든 트레이스 호버 동시 표시
- `fig.update_traces(hovertemplate=...)` — 호버 정보 커스터마이즈

### Plotly 어댑터 패턴 면제

Plotly는 순수 프레젠테이션/시각화 라이브러리이므로 어댑터 패턴 적용 대상이 아니다.
`json`, `yaml`과 같은 범용 라이브러리 취급이다.
`frontend/components/charts.py`에서 `plotly.graph_objects`를 직접 import한다.

### session_state 키 관리 (AI-P1)

모든 session_state 키에 `m3_` 접두사를 사용하여 다른 페이지의 키와 충돌을 방지한다.
이 규칙은 Epic 2 회고(AI-P1)에서 확립된 것이다.

### 아키텍처 규칙 준수 사항

- [x] **어댑터 패턴 (ADR-005)**: 이 Story는 외부 라이브러리를 직접 호출하지 않음. Plotly는 프레젠테이션 라이브러리로 면제
- [x] **fatal_implications #9**: Streamlit에서 DB/S3 직접 접근 금지 — 모든 통신 M3ApiClient 경유
- [x] **의존성 방향 (ADR-001)**: frontend → api_client → (HTTP) → app → modules → core. 위반 없음
- [x] **내부 스키마**: API 응답 dict를 UI에서 직접 사용 (프론트엔드에서 Pydantic 모델 재정의 불필요)
- [x] **에러 처리**: ApiClientError 캐치 → st.error() 표시
- [x] **session_state 관리**: m3_ 접두사 (AI-P1)
- [x] **Mock autospec=True**: 단위 테스트에서 필수 (AI-P2)
- [x] **커버리지**: frontend/ 제외이므로 api_client.py + components/charts.py만 테스트 대상

### Testing Standards

- TDD: Red -> Green -> Refactor
- Mock 대상: httpx.Client (API 클라이언트 테스트), autospec=True 필수 (AI-P2)
- Plotly 차트 테스트: Mock 없이 go.Figure 반환값의 data/layout 속성 직접 검증
- frontend/pages/4_optimization.py: 커버리지 제외 대상 (자동 테스트 불가, Task 6.2 수동 검증)
- 커버리지: 80% 이상 유지 필수

### Project Structure Notes

**신규 파일:**
- `frontend/pages/4_optimization.py` — M3 시각화 대시보드 Streamlit 페이지
- `tests/unit/frontend/test_api_client_m3.py` — M3ApiClient 단위 테스트
- `tests/unit/frontend/test_charts_m3.py` — M3 차트 함수 단위 테스트

**수정 파일:**
- `frontend/api_client.py` — M3ApiClient 클래스 추가
- `frontend/components/charts.py` — M3 차트 함수 3개 추가 (create_trial_comparison_chart, create_parameter_impact_chart, create_improvement_gauge)

### 의존성 방향 검증

```
frontend/pages/4_optimization.py → frontend/api_client.py (M3ApiClient)
                                  → frontend/components/charts.py (차트 함수)
frontend/api_client.py → httpx (HTTP 클라이언트)
frontend/components/charts.py → plotly.graph_objects (차트 라이브러리)

HTTP 경유:
M3ApiClient → (HTTP) → app/api/v1/m3.py → modules/m3/service.py → core/
```
모두 frontend → (HTTP) → app → modules → core 단방향. 위반 없음.

### 구현 순서 권장

1. **Task 1** — M3ApiClient (다른 Task의 전제조건)
2. **Task 3** — 차트 컴포넌트 (Task 4에서 사용)
3. **Task 5** — 단위 테스트 (Task 1, 3 테스트)
4. **Task 2** — 4_optimization.py 메인 페이지 (설정 폼 + 시작 버튼)
5. **Task 4** — 결과 대시보드 섹션 (차트 + 다운로드)
6. **Task 6** — DI 확인 + 수동 검증

---

## References

- [Source: frontend/pages/3_test_evaluation.py] — M2 대시보드 (Streamlit 페이지 패턴 참조)
- [Source: frontend/api_client.py] — _BaseApiClient, M1ApiClient, M2ApiClient (API 클라이언트 패턴)
- [Source: frontend/components/charts.py] — create_metric_bar_chart, create_metric_radar_chart (기존 차트 함수)
- [Source: app/api/v1/m3.py] — M3 API 엔드포인트 7개 (Story 4.1~4.4에서 구현 완료)
- [Source: modules/m3/schemas.py] — PipelineRegistryResponse, OptimizationReportResponse 등
- [Source: modules/m3/report_service.py] — M3ReportService (리포트 생성 로직)
- [Source: modules/m3/pipeline_registry.py] — PipelineNodeRegistry, MetricRegistry (노드/모듈/지표 레지스트리)
- [Source: app/dependencies.py] — get_m3_service(), get_m3_report_service() DI
- [Source: _bmad-output/planning-artifacts/prd.md] — FR-M3-009 AC, NFR-P06
- [Source: _bmad-output/planning-artifacts/architecture.md#ADR-008] — Streamlit 5개 페이지
- [Source: _bmad-output/planning-artifacts/architecture.md#ADR-005] — 어댑터 격리 전략
- [Source: _bmad-output/project-context.md] — 구현 규칙, 코드 패턴, 디렉토리 구조

---

## Dev Agent Record

### Agent Model Used

(To be filled by Dev agent)

### Debug Log References

(To be filled by Dev agent)

### Completion Notes List

(To be filled by Dev agent)

### File List

(To be filled by Dev agent)
