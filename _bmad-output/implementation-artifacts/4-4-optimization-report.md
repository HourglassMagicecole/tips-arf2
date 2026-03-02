# Story 4.4: 최적 파라미터 조합 리포트

Status: done

## Story

As a ML 엔지니어,
I want 최적화 완료 후 최적 파이프라인 설정과 성능 개선율을 리포트로 확인할 수 있기를,
So that 최적화 효과를 정량적으로 파악하고 최적 설정을 즉시 적용할 수 있다.

## Acceptance Criteria (BDD)

### AC-1: 최적 파이프라인 노드별 모듈/파라미터 표시

**Given** 최적화가 완료된 OptimizationRunRecord(status="completed")가 존재할 때
**When** 최적 파라미터 조합 리포트를 조회하면 (GET /api/v1/m3/optimization/{optimization_run_id}/report)
**Then** 최적 파이프라인의 노드별 모듈과 하이퍼파라미터가 구조화된 형식으로 표시된다
**And** 응답 스키마가 `OptimizationReportResponse` 형식을 따른다
**And** 최적화가 완료되지 않은(status!="completed") 레코드 조회 시 적절한 에러 응답이 반환된다

### AC-2: 기준 대비 성능 개선율(%) 표시

**Given** 최적화가 완료된 OptimizationRunRecord가 존재할 때
**When** 리포트를 조회하면
**Then** 기준(baseline) 대비 성능 개선율(improvement_rate)이 %로 표시된다
**And** 총 Trial 수(total_trials)와 최적 Trial 번호(best_trial_id)가 표시된다

### AC-3: NFR-P06 달성 여부 표시

**Given** 리포트에 성능 개선율이 포함되어 있을 때
**When** 리포트를 조회하면
**Then** NFR-P06 기준(5% 이상) 달성 여부가 boolean(`meets_improvement_target`)으로 표시된다
**And** NFR-P06 목표값(5.0%)이 리포트에 명시된다

### AC-4: 최적 설정 YAML 파일 다운로드

**Given** 최적화가 완료된 OptimizationRunRecord가 존재할 때
**When** YAML 다운로드 엔드포인트를 호출하면 (GET /api/v1/m3/optimization/{optimization_run_id}/report/download)
**Then** 최적 설정(best_config)이 YAML 형식으로 직렬화되어 다운로드된다
**And** Content-Disposition 헤더에 파일명이 `best_config_{optimization_run_id}.yaml`로 설정된다
**And** Content-Type이 `application/x-yaml`이다
**And** 존재하지 않는 ID 조회 시 404, 미완료 상태 조회 시 적절한 에러 응답이 반환된다

**커버하는 요구사항:** FR-M3-008

---

## Tasks / Subtasks

### Task 1: 리포트 서비스 로직 — `M3ReportService` (AC: #1, #2, #3)

리포트 생성 비즈니스 로직을 담당하는 서비스를 `modules/m3/report_service.py`에 신규 생성한다. DB에서 OptimizationRunRecord를 읽고 리포트 스키마로 변환하는 역할이다.

- [ ] Task 1.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_report_service.py`
  - **generate_report 정상 플로우:**
    - 완료 상태(status="completed")의 OptimizationRunRecord가 주어졌을 때
    - `OptimizationReportResponse`가 올바르게 생성되는지 검증
    - 반환값의 `node_configs` 필드에 노드별 모듈/파라미터가 구조화되어 있는지 검증
    - `improvement_rate`, `total_trials`, `best_trial_id` 필드가 정확한지 검증
    - `meets_improvement_target` 필드가 improvement_rate >= 5.0일 때 True인지 검증
    - `meets_improvement_target` 필드가 improvement_rate < 5.0일 때 False인지 검증
    - `improvement_target_pct` 필드가 5.0인지 검증
  - **best_config 파싱 검증:**
    - `best_config` JSONB에서 노드별 구조를 `NodeConfigDetail` 리스트로 변환하는지 검증
    - 빈 best_config(None 또는 {}) 시 빈 리스트 반환 검증
  - **미완료 상태 검증:**
    - status="running" 레코드 → `OptimizationError` 발생 검증
    - status="pending" 레코드 → `OptimizationError` 발생 검증
    - status="failed" 레코드 → `OptimizationError` 발생 검증
  - **best_config YAML 직렬화 검증:**
    - `generate_yaml_bytes()` 메서드가 best_config를 YAML bytes로 직렬화하는지 검증
    - best_config가 None일 때 `OptimizationError` 발생 검증
  - **weak_points 포함 검증:**
    - 리포트에 `weak_points` 리스트가 포함되는지 검증

- [ ] Task 1.2: 구현 — `modules/m3/report_service.py`
  ```python
  """M3 최적화 리포트 서비스.

  최적화 실행 결과를 리포트로 변환하는 비즈니스 로직을 제공한다.
  DB에서 OptimizationRunRecord를 읽고 리포트 스키마로 변환하는 역할이다.

  사용 규칙:
      - 외부 라이브러리 직접 import 금지
      - 모든 예외는 OptimizationError로 변환
  """

  from __future__ import annotations

  import structlog
  import yaml

  from core.exceptions import OptimizationError
  from modules.m3.schemas import (
      NodeConfigDetail,
      OptimizationReportResponse,
  )

  NFR_P06_IMPROVEMENT_TARGET = 5.0  # %


  class M3ReportService:
      """최적화 리포트 생성 서비스.

      OptimizationRunRecord의 데이터를 리포트 형식으로 변환한다.
      DB 접근은 수행하지 않는다 — 호출자가 DB에서 읽어 전달한다.
      """

      def __init__(self) -> None:
          self._logger = structlog.get_logger(__name__)

      def generate_report(
          self,
          *,
          optimization_run_id: str,
          status: str,
          total_trials: int,
          best_trial_id: int | None,
          improvement_rate: float | None,
          best_config: dict | None,
          weak_points: list[dict] | None,
          artifact_path: str | None,
          started_at: str | None,
          completed_at: str | None,
      ) -> OptimizationReportResponse:
          """최적화 결과를 리포트로 변환한다.

          Args:
              optimization_run_id: 최적화 실행 ID
              status: 실행 상태 (completed 외에는 에러)
              ... (DB 필드)

          Returns:
              OptimizationReportResponse

          Raises:
              OptimizationError: 미완료 상태이거나 best_config가 없을 때
          """
          ...

      def _parse_node_configs(
          self, best_config: dict | None
      ) -> list[NodeConfigDetail]:
          """best_config JSONB에서 노드별 구조를 추출한다."""
          ...

      def generate_yaml_bytes(
          self, best_config: dict | None
      ) -> bytes:
          """best_config를 YAML bytes로 직렬화한다.

          Raises:
              OptimizationError: best_config가 None이거나 빈 dict일 때
          """
          ...
  ```

  **핵심 로직:**
  1. status가 "completed"가 아니면 `OptimizationError` 발생
  2. best_config JSONB를 `NodeConfigDetail` 리스트로 변환 (`_parse_node_configs`)
  3. improvement_rate와 NFR_P06_IMPROVEMENT_TARGET(5.0%) 비교하여 `meets_improvement_target` 결정
  4. YAML 직렬화는 `yaml.safe_dump()` 사용 (외부 라이브러리이나, yaml은 Python 표준 라이브러리에 준하는 범용 라이브러리이므로 어댑터 불필요)

### Task 2: Pydantic 리포트 스키마 추가 (AC: #1, #2, #3, #4)

리포트 관련 스키마를 `modules/m3/schemas.py`에 추가한다.

- [ ] Task 2.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/test_m3_schemas.py` (기존 파일에 추가)
  - **NodeConfigDetail:**
    - `node_type` (str), `module_type` (str), `parameters` (dict) 필드 검증
    - 필수 필드 누락 시 ValidationError 검증
  - **OptimizationReportResponse:**
    - `optimization_run_id` (str) 필드 검증
    - `status` (str) — "completed" 고정 검증
    - `total_trials` (int), `best_trial_id` (int | None) 필드 검증
    - `improvement_rate` (float | None) 필드 검증
    - `meets_improvement_target` (bool) 필드 검증
    - `improvement_target_pct` (float) — 기본값 5.0 검증
    - `node_configs` (list[NodeConfigDetail]) 필드 검증
    - `weak_points` (list[dict] | None) 필드 검증
    - `artifact_path` (str | None) 필드 검증
    - `started_at`, `completed_at` (str | None) 필드 검증

- [ ] Task 2.2: 구현 — `modules/m3/schemas.py` (기존 파일에 추가)
  ```python
  class NodeConfigDetail(BaseModel):
      """리포트용 노드별 최적 설정 상세."""

      node_type: str
      module_type: str
      parameters: dict[str, Any] = Field(default_factory=dict)


  class OptimizationReportResponse(BaseModel):
      """최적 파라미터 조합 리포트 응답."""

      optimization_run_id: str
      status: str = "completed"
      total_trials: int
      best_trial_id: int | None = None
      improvement_rate: float | None = None
      meets_improvement_target: bool
      improvement_target_pct: float = 5.0  # NFR-P06
      node_configs: list[NodeConfigDetail] = Field(default_factory=list)
      weak_points: list[dict] | None = None
      artifact_path: str | None = None
      started_at: str | None = None
      completed_at: str | None = None
  ```

### Task 3: API 엔드포인트 — 리포트 조회 + YAML 다운로드 (AC: #1, #2, #3, #4)

기존 M3 라우터(`app/api/v1/m3.py`)에 리포트 관련 엔드포인트 2개를 추가한다.

- [ ] Task 3.1: 테스트 먼저 작성 (RED) — `tests/unit/app/test_m3_routes.py` (기존 파일에 추가)
  - **GET /api/v1/m3/optimization/{optimization_run_id}/report:**
    - status="completed" 레코드 → 200 OK + `OptimizationReportResponse` 반환 검증
    - 존재하지 않는 ID → 404 Not Found 검증
    - status!="completed" 레코드 → 400 Bad Request (또는 409 Conflict) 검증
    - 유효하지 않은 UUID → 400 Bad Request 검증
    - `APIResponse[OptimizationReportResponse]` 형식 검증
  - **GET /api/v1/m3/optimization/{optimization_run_id}/report/download:**
    - status="completed" + best_config 존재 → 200 OK + YAML bytes 반환 검증
    - Content-Type: `application/x-yaml` 검증
    - Content-Disposition: `attachment; filename="best_config_{id}.yaml"` 검증
    - 존재하지 않는 ID → 404 Not Found 검증
    - best_config가 None인 레코드 → 400 Bad Request 검증
    - status!="completed" 레코드 → 400 Bad Request 검증

- [ ] Task 3.2: 구현 — `app/api/v1/m3.py` (기존 파일에 추가)
  ```python
  from fastapi.responses import Response

  from modules.m3.report_service import M3ReportService


  @router.get("/optimization/{optimization_run_id}/report")
  async def get_optimization_report(
      optimization_run_id: str,
      session: AsyncSession = Depends(get_db_session),
  ) -> APIResponse[OptimizationReportResponse]:
      """최적 파라미터 조합 리포트를 조회한다.

      완료된 최적화 실행의 결과를 구조화된 리포트 형식으로 반환한다.
      노드별 최적 모듈/파라미터, 성능 개선율, NFR-P06 달성 여부를 포함한다.

      Args:
          optimization_run_id: 최적화 실행 UUID
          session: DB 세션 (DI)

      Returns:
          APIResponse[OptimizationReportResponse]

      Raises:
          HTTPException(404): 해당 ID의 기록이 없을 때
          HTTPException(400): 최적화가 완료되지 않았을 때
      """
      # 1. DB에서 OptimizationRunRecord 조회
      # 2. M3ReportService.generate_report() 호출
      # 3. APIResponse로 래핑하여 반환
      ...


  @router.get("/optimization/{optimization_run_id}/report/download")
  async def download_optimization_yaml(
      optimization_run_id: str,
      session: AsyncSession = Depends(get_db_session),
  ) -> Response:
      """최적 설정 YAML 파일을 다운로드한다.

      완료된 최적화 실행의 best_config를 YAML 형식으로 직렬화하여
      파일 다운로드 응답을 반환한다.

      Args:
          optimization_run_id: 최적화 실행 UUID
          session: DB 세션 (DI)

      Returns:
          Response (application/x-yaml, Content-Disposition: attachment)

      Raises:
          HTTPException(404): 해당 ID의 기록이 없을 때
          HTTPException(400): 최적화 미완료 또는 best_config 없을 때
      """
      # 1. DB에서 OptimizationRunRecord 조회
      # 2. status 검증 + best_config 존재 검증
      # 3. M3ReportService.generate_yaml_bytes() 호출
      # 4. Response(content=yaml_bytes, media_type="application/x-yaml",
      #             headers={"Content-Disposition": f'attachment; filename="best_config_{id}.yaml"'})
      ...
  ```

  **FastAPI 파일 다운로드 패턴 (핵심):**
  ```python
  from fastapi.responses import Response

  # APIResponse가 아닌 fastapi.responses.Response를 직접 반환한다.
  # 바이너리 파일 다운로드이므로 APIResponse 래핑이 불가능하다.
  return Response(
      content=yaml_bytes,
      media_type="application/x-yaml",
      headers={
          "Content-Disposition": f'attachment; filename="best_config_{optimization_run_id}.yaml"'
      },
  )
  ```

  **설계 결정: 다운로드 엔드포인트는 APIResponse를 사용하지 않는다**
  - YAML 바이너리 파일을 직접 반환하므로 JSON 래핑이 불가능하다
  - `fastapi.responses.Response`를 직접 사용하여 Content-Type과 Content-Disposition을 설정한다
  - 에러 시에만 HTTPException(JSON 응답)이 반환된다

### Task 4: DI 등록 — M3ReportService (AC: #1)

`app/dependencies.py`에 `M3ReportService` 팩토리 함수를 추가한다.

- [ ] Task 4.1: 테스트 먼저 작성 (RED) — `tests/unit/app/test_dependencies.py` (기존 파일에 추가)
  - **get_m3_report_service:**
    - 반환 타입이 `M3ReportService` 인스턴스인지 검증
    - @lru_cache 또는 싱글턴으로 동일 인스턴스 반환 검증

- [ ] Task 4.2: 구현 — `app/dependencies.py` (기존 파일에 추가)
  ```python
  from modules.m3.report_service import M3ReportService

  @lru_cache
  def get_m3_report_service() -> M3ReportService:
      return M3ReportService()
  ```

---

## Dev Notes

### Story 4.3과의 관계 (핵심 — 반드시 이해할 것)

**이 Story는 Story 4.3에서 생성/저장된 `OptimizationRunRecord` 데이터를 읽기 전용으로 조회하여 리포트로 변환하는 Story이다.**

- **Story 4.3이 생성한 것**: `OptimizationRunRecord` (ORM 모델), DB CRUD 함수, Celery 작업, 최적화 시작/상태 조회 API
- **이 Story가 추가하는 것**: 리포트 조회 API, YAML 다운로드 API, 리포트 서비스 로직

**데이터 흐름:**
```
OptimizationRunRecord (DB, Story 4.3에서 생성)
    ↓ session.get() (API 엔드포인트에서 직접 조회)
OptimizationRunRecord (ORM 인스턴스)
    ↓ M3ReportService.generate_report()
OptimizationReportResponse (리포트 스키마)
    ↓ APIResponse 래핑
JSON 응답

OptimizationRunRecord.best_config (JSONB)
    ↓ M3ReportService.generate_yaml_bytes()
YAML bytes
    ↓ fastapi.responses.Response
파일 다운로드
```

### best_config JSONB 구조

Story 4.3의 `_async_execute_optimization` 헬퍼에서 `result.best_config`를 DB에 저장한다. `OptimizationResult.best_config`는 `dict[str, Any]` 타입이며, AutoRAG가 반환하는 최적 파이프라인 설정을 담고 있다.

**예상되는 best_config 구조 (AutoRAG 출력 기반):**
```python
{
    "node_lines": [
        {
            "node_type": "query_expansion",
            "strategy": {"metrics": ["retrieval_f1"]},
            "modules": [
                {
                    "module_type": "query_decompose",
                    "llm": "openai",
                    "temperature": 0.2
                }
            ]
        },
        {
            "node_type": "retrieval",
            "strategy": {"metrics": ["retrieval_f1"]},
            "modules": [
                {
                    "module_type": "bm25",
                    "top_k": 10
                }
            ]
        }
    ]
}
```

**`_parse_node_configs` 변환 로직:**
- `best_config["node_lines"]` 리스트를 순회
- 각 항목에서 `node_type`, 첫 번째 module의 `module_type`과 나머지 키를 `parameters`로 추출
- `NodeConfigDetail` 리스트로 변환
- best_config 구조가 예상과 다를 경우(키 부재 등) 빈 리스트 반환 (방어적 파싱)

### NFR-P06 기준 적용

- **NFR-P06**: 최적화 개선도 5% 이상 (기준 대비 개선)
- 상수 `NFR_P06_IMPROVEMENT_TARGET = 5.0`을 `report_service.py` 모듈 레벨에 정의
- `meets_improvement_target = (improvement_rate or 0.0) >= NFR_P06_IMPROVEMENT_TARGET`
- improvement_rate가 None인 경우(데이터 없음) → `meets_improvement_target = False`

### YAML 직렬화 라이브러리 선택

- `pyyaml`(yaml) 라이브러리 사용: `yaml.safe_dump(best_config, default_flow_style=False, allow_unicode=True)`
- pyyaml은 프로젝트에 이미 AutoRAG 의존성으로 설치되어 있음
- yaml은 Python 생태계 표준 범용 라이브러리이므로 별도 어댑터 패턴 불필요
- 다만, `modules/m3/report_service.py`에서 직접 import (`import yaml`)

### 아키텍처 규칙 준수 사항

- [x] **어댑터 패턴 (ADR-005)**: 이 Story는 외부 라이브러리를 직접 호출하지 않음 (yaml은 범용 직렬화). DB 조회는 API 레이어에서 직접 수행
- [x] **내부 스키마 (ADR-002)**: `OptimizationReportResponse`, `NodeConfigDetail`을 `modules/m3/schemas.py`에 정의
- [x] **예외 계층 (fatal #5)**: 모든 예외를 `OptimizationError(ARFBaseError)`로 변환
- [x] **의존성 방향 (ADR-001)**: app → modules → core 단방향만 허용
- [x] **APIResponse 패턴**: 리포트 조회 엔드포인트에 `APIResponse[OptimizationReportResponse]` 사용. 다운로드 엔드포인트만 `Response` 직접 반환 (바이너리이므로)
- [x] **DB 접근 규칙**: M3ReportService는 DB에 접근하지 않는다. API 엔드포인트에서 session으로 ORM 조회 후 서비스에 필드를 전달한다

### Testing Standards

- TDD: Red → Green → Refactor
- Mock 대상: DB 세션 (AsyncSession), OptimizationRunRecord 조회 결과
- Mock autospec=True 필수 (AI-P2 회고 액션 아이템)
- 커버리지: 80% 이상 유지
- M3ReportService는 순수 로직이므로 Mock 없이 직접 테스트 가능
- API 엔드포인트 테스트: FastAPI TestClient + DB session Mock

### Project Structure Notes

**신규 파일:**
- `modules/m3/report_service.py` — M3ReportService (리포트 생성 + YAML 직렬화)
- `tests/unit/modules/test_m3_report_service.py` — 리포트 서비스 단위 테스트

**수정 파일:**
- `modules/m3/schemas.py` — NodeConfigDetail, OptimizationReportResponse 추가
- `app/api/v1/m3.py` — GET /optimization/{id}/report, GET /optimization/{id}/report/download 추가
- `app/dependencies.py` — get_m3_report_service() 추가
- `tests/unit/modules/test_m3_schemas.py` — 새 스키마 테스트 추가
- `tests/unit/app/test_m3_routes.py` — 새 엔드포인트 테스트 추가
- `tests/unit/app/test_dependencies.py` — get_m3_report_service 테스트 추가

### 의존성 방향 검증

```
app/api/v1/m3.py → modules/m3/report_service.py → core/exceptions.py
                 → modules/m3/schemas.py
                 → core/models/optimization_run.py (ORM 조회)
                 → core/schemas/response.py (APIResponse)
```
모두 app → modules → core 단방향. 위반 없음.

### 구현 순서 권장

1. **Task 2** — 스키마 (Task 1, 3에서 사용)
2. **Task 1** — M3ReportService (순수 로직, DB 접근 없음)
3. **Task 4** — DI 등록
4. **Task 3** — API 엔드포인트 (서비스 + 스키마 + DI 모두 필요)

### References

- [Source: core/models/optimization_run.py] — OptimizationRunRecord ORM 모델 (best_config JSONB, improvement_rate, status 등)
- [Source: modules/m3/schemas.py] — 기존 M3 스키마 (PipelineConfigRequest, OptimizationStartRequest/Response, OptimizationRunResponse)
- [Source: modules/m3/service.py] — M3Service.run_optimization() (best_config 생성 흐름 이해)
- [Source: core/adapters/autorag_adapter.py] — extract_best_config(), parse_optimization_result() (best_config 구조 이해)
- [Source: core/schemas/optimization_result.py] — OptimizationResult (best_config: dict[str, Any])
- [Source: app/api/v1/m3.py] — 기존 M3 라우터 (GET /optimization/{id}, POST /optimization/start)
- [Source: app/dependencies.py] — get_m3_service(), get_db_session() 패턴 참조
- [Source: core/schemas/response.py] — APIResponse 통합 응답 구조
- [Source: core/exceptions.py] — OptimizationError(ARFBaseError)
- [Source: core/tasks/m3_tasks.py] — _async_execute_optimization (best_config DB 저장 흐름)
- [Source: _bmad-output/planning-artifacts/prd.md] — FR-M3-008 AC, NFR-P06 정의
- [Source: _bmad-output/planning-artifacts/architecture.md#ADR-001] — 모듈러 모놀리스 의존성 방향
- [Source: _bmad-output/planning-artifacts/architecture.md#ADR-005] — 어댑터 격리 전략
- [Source: _bmad-output/project-context.md] — 구현 규칙, 코드 패턴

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
