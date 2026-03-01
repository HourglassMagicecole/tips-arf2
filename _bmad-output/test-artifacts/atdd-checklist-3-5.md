# ATDD Checklist — Story 3.5

## AC Coverage

| AC | 테스트 파일 | 테스트 수 | 상태 | 주요 검증 항목 |
|----|------------|----------|------|---------------|
| AC-1 | test_story_3_5_evaluation_ui.py | 14 | RED | 페이지 존재, session_state m2_ 접두사, 키 충돌 없음, 메트릭 카테고리 분류, API 키 마스킹, 금지 import, 심각도 색상 |
| AC-2 | test_story_3_5_evaluation_run_model.py | 24 | RED | ORM 파일 존재, import, re-export, 테이블명, 상속, 필수 컬럼(14개), FK, JSONB, 기본값, Alembic 마이그레이션 |
| AC-3 | test_story_3_5_evaluation_dashboard.py | 23 | RED | Plotly 차트(bar+radar), 색상 로직, 폐합 폴리곤, 축 범위, 보안 요약, CSV/JSON 변환, M3 전달, 결과 테이블 구조 |
| API | test_story_3_5_api_endpoints.py | 31 | RED | M2ApiClient 초기화/메서드(11개)/에러 처리, 라우터 등록, 스키마 확장, DI 배선, M2Service 확장 메서드 |

**합계: 92건** (4개 파일)

## RED 상태 확인

- `core/models/evaluation_run.py` 미존재 → `FileNotFoundError` / `ImportError`
- `frontend/pages/3_test_evaluation.py` 미존재 → `AssertionError`
- `frontend/components/charts.py` 미존재 → `ImportError`
- `frontend/api_client.M2ApiClient` 미정의 → `ImportError`
- `modules/m2/schemas.TestSuiteListItem` 미정의 → `ImportError`
- `modules/m2/schemas.EvaluationRunResponse` 미정의 → `ImportError`
- `modules/m2/service.M2Service.create_evaluation_run` 미정의 → `AssertionError`
- 기존 코드에서 PASS 가능: MetricCategory, AVAILABLE_METRICS, AgentEndpointConfig.mask_api_key, SecurityFinding, EvaluationResult, MetricScores, M2RedTeamRunner._summarize_by_category

## Mock 전략

- **httpx.Client**: `@patch("frontend.api_client.httpx.Client")` — Streamlit → FastAPI HTTP 호출 Mock (외부 통신)
- **내부 모듈**: 실제 객체 사용 — AvailableMetric, MetricCategory, SecurityFinding, EvaluationResult, MetricScores, M2RedTeamRunner
- **Plotly**: 실제 plotly.graph_objects 사용 — Figure 메타데이터 검사
- **AI-P2**: Mock 사용 시 autospec=True 강제 (이 Story에서는 httpx.Client Mock만 사용하므로 해당 없음)

## 구현 체크리스트 (Dev에게 전달)

### AC-2: EvaluationRunRecord ORM 모델
- [ ] `core/models/evaluation_run.py` 신규 생성
  - [ ] EvaluationRunRecord(Base, TimestampMixin) 상속
  - [ ] __tablename__ = "evaluation_runs"
  - [ ] experiment_id (UUID FK → experiments.id, nullable=False)
  - [ ] suite_id (UUID FK → test_suites.id, nullable=False)
  - [ ] agent_endpoint (String(2048), nullable=False)
  - [ ] status (String(20), nullable=False, default="pending")
  - [ ] aggregate_metrics (JSONB, nullable=True)
  - [ ] total_cases (Integer, nullable=False, default=0)
  - [ ] passed_cases (Integer, nullable=False, default=0)
  - [ ] security_findings_count (Integer, nullable=False, default=0)
  - [ ] artifact_path (String(1024), nullable=True)
  - [ ] started_at (DateTime(timezone=True), nullable=True)
  - [ ] completed_at (DateTime(timezone=True), nullable=True)
- [ ] `core/models/__init__.py`에 EvaluationRunRecord 추가 (__all__ 포함)
- [ ] `alembic/versions/005_create_evaluation_runs_table.py` 마이그레이션 생성

### AC-1: Streamlit 페이지 + M2ApiClient
- [ ] `frontend/pages/3_test_evaluation.py` 신규 생성
  - [ ] _SESSION_DEFAULTS (m2_ 접두사 키 6개 이상)
  - [ ] Agent 엔드포인트 설정 폼 (URL + API 키 + 마스킹)
  - [ ] 메트릭 선택 체크박스 (Retrieval 4종, Generation 2종, Security 1종)
  - [ ] TestSuite 선택 드롭다운
  - [ ] 테스트 실행 버튼 + 진행률
  - [ ] 보안 테스트 실행 버튼
  - [ ] 심각도 색상 매핑 (SEVERITY_COLORS)
  - [ ] 금지 import 없음 (fatal_implications #9)
- [ ] `frontend/api_client.py` M2ApiClient 클래스 추가
  - [ ] __init__ (base_url, httpx.Client with extended timeout)
  - [ ] _handle_response, _request 공통 로직 (M1ApiClient 패턴 재활용)
  - [ ] test_agent_connection → POST /api/v1/m2/agent/test-connection
  - [ ] get_available_metrics → GET /api/v1/m2/metrics
  - [ ] list_test_suites → GET /api/v1/m2/suites
  - [ ] run_evaluation → POST /api/v1/m2/evaluate
  - [ ] run_redteam → POST /api/v1/m2/redteam
  - [ ] get_evaluation_run → GET /api/v1/m2/evaluation-runs/{run_id}
  - [ ] list_evaluation_runs → GET /api/v1/m2/evaluation-runs
  - [ ] transfer_to_m3 → POST /api/v1/transfer/results

### AC-3: 결과 대시보드 (차트, 테이블, 다운로드, M3 전달)
- [ ] `frontend/components/charts.py` 신규 생성
  - [ ] create_metric_bar_chart(metric_scores: dict) → go.Figure
    - 색상: >= 0.8 초록(#2ecc71), >= 0.5 주황(#f39c12), < 0.5 빨강(#e74c3c)
    - Y축 범위 [0, 1]
  - [ ] create_metric_radar_chart(metric_scores: dict) → go.Figure
    - 폐합 폴리곤 (첫 값 마지막에 반복)
    - fill="toself"
    - 방사형 축 범위 [0, 1]
- [ ] Streamlit 페이지에 차트 렌더링 (st.plotly_chart)
- [ ] 테스트케이스 결과 st.dataframe 테이블
- [ ] 보안 결과 별도 섹션 (카테고리별 요약 + SecurityFinding 테이블 + 심각도 색상)
- [ ] CSV/JSON 다운로드 (st.download_button)
- [ ] "최적화로 전달" 버튼 (transfer_to_m3 API 호출)

### API 엔드포인트 확장
- [ ] `app/api/v1/m2.py` 확장
  - [ ] POST /redteam (M2RedTeamRunner 연결)
  - [ ] GET /suites (TestSuite 목록 조회)
  - [ ] POST /evaluation-runs (생성)
  - [ ] GET /evaluation-runs (목록)
  - [ ] GET /evaluation-runs/{run_id} (단일 조회)
- [ ] `modules/m2/schemas.py` 확장
  - [ ] TestSuiteListItem (id/suite_id, name, total_cases, created_at)
  - [ ] EvaluationRunResponse (id, experiment_id, suite_id, agent_endpoint, status, aggregate_metrics, total_cases, passed_cases, security_findings_count)
- [ ] `modules/m2/service.py` 확장
  - [ ] create_evaluation_run()
  - [ ] update_evaluation_run()
  - [ ] get_evaluation_run()
  - [ ] list_evaluation_runs()
  - [ ] list_test_suites()

## 품질 검사 명령어

```bash
# 린트
uv run ruff check tests/acceptance/test_story_3_5_*.py

# 인수 테스트 실행
uv run pytest tests/acceptance/test_story_3_5_*.py -v

# 전체 테스트 + 커버리지
uv run pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```
