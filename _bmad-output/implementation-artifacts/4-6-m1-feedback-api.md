# Story 4.6: 약점 영역 M1 피드백 API (IOptimizeToSynth)

Status: done

## Story

As a ML 엔지니어,
I want 최적화 결과의 약점 영역을 M1에 피드백할 수 있기를,
So that 다음 테스트 사이클에서 약점 영역에 집중된 테스트케이스가 생성된다.

## Acceptance Criteria (BDD)

### AC-1: M3Analyzer 약점 분석 — 기존 구현 확인 (재구현 금지)

**Given** 최적화 결과에서 약점을 분석해야 할 때
**When** `modules/m3/analyzer.py`의 `M3Analyzer.identify_optimization_targets()`를 실행하면
**Then** 최적화 결과에서 `WeakPoint`(area, metric_name, current_score, target_score, description)가 자동으로 추출된다
**And** `SuggestedTestCase`(test_type, focus_area, description, priority)가 도출된다

> **중요**: M3Analyzer, WeakPoint, SuggestedTestCase는 이미 완전 구현되어 있다.
> 이 AC는 기존 구현이 요구사항을 충족하는지 **테스트로 확인만** 하면 된다.
> **절대로 재구현하지 않는다.**

### AC-2: POST /api/v1/transfer/feedback 엔드포인트 (핵심 구현)

**Given** 피드백을 M1에 전달해야 할 때
**When** `POST /api/v1/transfer/feedback` API를 호출하면
**Then** `TransferFeedbackRequest` 스키마(optimization_run_id, weak_points, suggested_testcases 포함)가 Request Body로 전달된다
**And** 수신된 데이터의 스키마 유효성이 검증된다 (Pydantic v2 자동 검증)
**And** 피드백 데이터가 S3에 JSON으로 저장된다 (`feedback/{optimization_run_id}.json`)
**And** 전달 결과가 `APIResponse[TransferFeedbackResponse]` 형식으로 반환된다

**P0 범위**: 피드백 데이터 전달 기능 (API-003) — 데이터 저장 + API 응답
**P1 범위**: 전달된 피드백이 M1의 추가 테스트케이스 생성(FR-M1-010)을 자동 트리거하는 기능은 Epic 5에서 구현

**커버하는 요구사항:** FR-M3-010, FR-API-003, 보류사항 #4(P0/P1 AC 분리)

---

## Tasks / Subtasks

### Task 1: TransferFeedback 스키마 정의 — `modules/m3/schemas.py` (AC: #2)

기존 Transfer 스키마 패턴(TransferTestCasesRequest/Response, TransferResultsRequest/Response)을 따라 M3→M1 피드백 전용 스키마를 추가한다.

- [x] Task 1.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/m3/test_transfer_feedback_schemas.py`
  - **TransferFeedbackRequest 유효성:**
    - optimization_run_id (UUID), weak_points (list[WeakPoint]), suggested_testcases (list[SuggestedTestCase]) 필드 존재 확인
    - weak_points가 빈 리스트여도 허용 (약점 없는 경우)
    - suggested_testcases가 빈 리스트여도 허용
    - optimization_run_id가 UUID가 아니면 ValidationError
  - **TransferFeedbackResponse 유효성:**
    - feedback_id (UUID), artifact_path (str), total_weak_points (int), total_suggestions (int) 필드 존재 확인
    - total_weak_points, total_suggestions가 0 이상 정수인지 확인

- [x] Task 1.2: 스키마 구현 (GREEN)
  - `modules/m3/schemas.py` 하단에 Transfer 섹션 추가
  - `TransferFeedbackRequest`: optimization_run_id (UUID), weak_points (list[WeakPoint]), suggested_testcases (list[SuggestedTestCase])
  - `TransferFeedbackResponse`: feedback_id (UUID), artifact_path (str), total_weak_points (int), total_suggestions (int)
  - WeakPoint, SuggestedTestCase는 `core/schemas/optimization_result.py`에서 import

### Task 2: M3Service.transfer_feedback() 메서드 — `modules/m3/service.py` (AC: #2)

피드백 데이터를 S3에 저장하고 결과를 반환하는 서비스 메서드를 추가한다.

- [x] Task 2.1: 테스트 먼저 작성 (RED) — `tests/unit/modules/m3/test_m3_service_feedback.py`
  - **정상 경로:**
    - TransferFeedbackRequest를 받아 S3에 JSON 저장 → TransferFeedbackResponse 반환
    - S3 경로: `feedback/{optimization_run_id}.json`
    - storage_adapter.upload_json() 호출 1회 검증
    - 반환값의 feedback_id, artifact_path, total_weak_points, total_suggestions 정확성 검증
  - **빈 리스트 경로:**
    - weak_points=[], suggested_testcases=[] → 정상 저장 (에러 아님)
  - **에러 경로:**
    - storage_adapter.upload_json()에서 예외 발생 → OptimizationError로 변환 검증
    - error_code: "M3_TRANSFER_FEEDBACK_FAILED"

- [x] Task 2.2: 서비스 메서드 구현 (GREEN)
  - M3Service에 `transfer_feedback(request: TransferFeedbackRequest) -> TransferFeedbackResponse` 추가
  - S3 업로드: `self._storage_adapter.upload_json(bucket, path, data_dict)`
  - 저장 데이터 형식: `{"optimization_run_id": str, "weak_points": [...], "suggested_testcases": [...]}` (Pydantic model_dump 사용)
  - 에러 처리: 기존 M3Service 에러 패턴 준수 (OptimizationError 변환)

### Task 3: POST /feedback 엔드포인트 — `app/api/v1/transfer.py` (AC: #2)

기존 /testcases, /results 엔드포인트와 동일한 패턴으로 /feedback를 추가한다.

- [x] Task 3.1: 테스트 먼저 작성 (RED) — `tests/unit/app/api/v1/test_transfer_feedback.py`
  - **정상 응답:**
    - POST /api/v1/transfer/feedback → 200, APIResponse[TransferFeedbackResponse]
    - status="success", data에 feedback_id/artifact_path/total_weak_points/total_suggestions 포함
    - metadata에 requested_at ISO 형식 존재
  - **스키마 검증 실패:**
    - optimization_run_id 누락 → 422 Validation Error
    - weak_points에 유효하지 않은 데이터 → 422 Validation Error
  - **서비스 에러:**
    - M3Service.transfer_feedback()에서 OptimizationError → 적절한 에러 응답

- [x] Task 3.2: 엔드포인트 구현 (GREEN)
  - `app/api/v1/transfer.py`에 `@router.post("/feedback")` 추가
  - DI: `M3Service = Depends(get_m3_service)`, `StorageAdapter = Depends(get_storage_adapter)` 활용
  - 기존 패턴 참조: transfer_testcases(), transfer_results() 함수의 구조를 따름
  - M3Service에 이미 storage_adapter가 주입되어 있으므로 `get_m3_service`로 DI 주입
  - import 추가: TransferFeedbackRequest, TransferFeedbackResponse를 modules/m3/schemas.py에서 import

### Task 4: DI 배선 검증 테스트 (AC: #2)

- [x] Task 4.1: DI 배선 통합 테스트 — `tests/integration/test_transfer_feedback_di.py`
  - FastAPI TestClient로 /api/v1/transfer/feedback 엔드포인트가 정상 라우팅되는지 확인
  - M3Service가 올바르게 DI 주입되는지 확인 (dependency_overrides 활용)
  - 엔드포인트 → M3Service.transfer_feedback() → StorageAdapter.upload_json() 전체 체인 검증

### Task 5: AC-1 기존 구현 확인 테스트 (AC: #1)

> M3Analyzer는 Story 4.4에서 이미 구현 완료. 이 Task는 AC-1이 요구하는 약점 분석 기능이 기존 코드로 충족됨을 테스트로 확인하는 것이다.

- [x] Task 5.1: AC-1 확인 테스트 — `tests/acceptance/test_story_4_6.py` (인수 테스트에 포함)
  - M3Analyzer.identify_optimization_targets()가 WeakPoint, SuggestedTestCase를 정확히 반환하는지 확인
  - WeakPoint 필드: area, metric_name, current_score, target_score, description
  - SuggestedTestCase 필드: test_type, focus_area, description, priority
  - 임계값 미만 메트릭이 있을 때 약점이 추출되는지 확인
  - 임계값 이상이면 빈 리스트 반환 확인

### Task 6: 인수 테스트 확장 — AC-2 E2E 확인 (AC: #1, #2)

- [x] Task 6.1: 인수 테스트 — `tests/acceptance/test_story_4_6.py`
  - AC-2 E2E: POST /api/v1/transfer/feedback 호출 → S3 저장 → APIResponse 반환 전체 흐름
  - AC-1 + AC-2 연동: M3Analyzer로 추출한 WeakPoint/SuggestedTestCase를 TransferFeedbackRequest에 담아 전달하는 시나리오

---

## Dev Notes

### 핵심 원칙: 기존 코드 재사용

이 Story의 구현 범위는 **AC-2 (POST /feedback API)가 전부**이다.

- **M3Analyzer** (`modules/m3/analyzer.py`): 174줄, 완전 구현됨. `identify_optimization_targets()` 메서드가 AC-1을 이미 충족. **수정/재구현 금지.**
- **WeakPoint, SuggestedTestCase** (`core/schemas/optimization_result.py`): Pydantic v2 모델로 이미 정의됨. **재정의 금지.**
- **OptimizationResult** (`core/schemas/optimization_result.py`): weak_points, suggested_testcases 필드 포함. **수정 금지.**

### Transfer API 패턴 (필수 준수)

기존 2개 Transfer 엔드포인트와 동일한 패턴을 따른다:

| 항목 | /testcases (Story 2.6) | /results (Story 3.6) | /feedback (Story 4.6) |
|------|----------------------|---------------------|---------------------|
| 방향 | M1 → M2 | M2 → M3 | M3 → M1 |
| Service | M1Service | M2Service | M3Service |
| Request 스키마 위치 | modules/m1/schemas.py | modules/m2/schemas.py | modules/m3/schemas.py |
| DI 주입 | session, storage, autorag, cost_tracker | session, storage | m3_service (get_m3_service) |

**차이점**: /feedback는 M3Service를 사용하며, M3Service에는 이미 storage_adapter가 DI 주입되어 있다. 따라서 `get_m3_service` Depends 하나로 충분하다. 단, M3Service 생성자에 session이 없으므로 DB 기록이 필요하면 별도 검토가 필요하다 (P0 범위에서는 S3 저장만).

### 크로스 모듈 import 금지

- `modules/m3/`에서 `modules/m1/` import **절대 금지**
- 피드백 데이터는 Transfer API(`app/api/v1/transfer.py`)를 통해 전달
- M3 → M1 직접 함수 호출 불가. REST API 경계를 통한 데이터 전달만 허용
- P1(Epic 5)에서 M1이 피드백 데이터를 S3에서 읽어 처리하는 로직을 추가할 예정

### S3 저장 경로 규칙

피드백 데이터 S3 저장 경로: `feedback/{optimization_run_id}.json`

저장 데이터 형식 (JSON):
```json
{
  "optimization_run_id": "uuid-string",
  "weak_points": [
    {
      "area": "retrieval",
      "metric_name": "context_precision",
      "current_score": 0.45,
      "target_score": 0.7,
      "description": "..."
    }
  ],
  "suggested_testcases": [
    {
      "test_type": "retrieval_optimization",
      "focus_area": "retrieval",
      "description": "...",
      "priority": "high"
    }
  ]
}
```

### StorageAdapter.upload_json 사용법

`core/adapters/storage_adapter.py`의 `upload_json()` 메서드를 사용한다:
```python
self._storage_adapter.upload_json(
    bucket=bucket_name,
    key=f"feedback/{optimization_run_id}.json",
    data=feedback_data_dict,
)
```

단, `upload_json`이 없을 경우 `upload_file()`과 JSON 직렬화를 조합한다. Dev는 StorageAdapter의 실제 메서드 시그니처를 확인하고 적절한 메서드를 사용해야 한다.

### 에러 처리 패턴

기존 M3Service 에러 패턴을 그대로 따른다:
```python
try:
    # S3 저장 로직
except OptimizationError:
    raise
except Exception as e:
    raise OptimizationError(
        message=f"피드백 전달 실패: {e}",
        error_code="M3_TRANSFER_FEEDBACK_FAILED",
        details={"original_error": str(e)},
    ) from e
```

### P0 vs P1 범위 명확 분리

| 범위 | 기능 | Story |
|------|------|-------|
| **P0 (이 Story)** | 피드백 데이터를 S3에 저장하고 API 응답 반환 | Story 4.6 |
| **P1 (Epic 5)** | S3에 저장된 피드백을 M1이 읽어 자동으로 추가 테스트케이스 생성 (FR-M1-010) | Epic 5 |

이 Story에서는 **데이터 저장**까지만 구현한다. M1이 피드백을 읽고 처리하는 로직은 포함하지 않는다.

### 테스트 전략

| 테스트 유형 | 파일 | Mock 대상 |
|------------|------|-----------|
| 스키마 단위 | tests/unit/modules/m3/test_transfer_feedback_schemas.py | 없음 (순수 Pydantic 검증) |
| 서비스 단위 | tests/unit/modules/m3/test_m3_service_feedback.py | StorageAdapter (Mock) |
| API 단위 | tests/unit/app/api/v1/test_transfer_feedback.py | M3Service (Mock) |
| DI 배선 통합 | tests/integration/test_transfer_feedback_di.py | StorageAdapter, AutoRAGAdapter (dependency_overrides) |
| 인수 | tests/acceptance/test_story_4_6.py | StorageAdapter (Mock — 외부 서비스) |

- **Mock 범위**: StorageAdapter(S3), AutoRAGAdapter(AutoRAG)만 Mock. M3Analyzer, M3Service 내부 로직은 실제 객체 사용.
- **autospec=True 필수** (AI-P2 회고 액션 아이템)

### Project Structure Notes

**수정 대상 파일:**
- `modules/m3/schemas.py` — TransferFeedbackRequest, TransferFeedbackResponse 추가
- `modules/m3/service.py` — transfer_feedback() 메서드 추가
- `app/api/v1/transfer.py` — POST /feedback 엔드포인트 추가 + import 추가

**신규 생성 파일:**
- `tests/unit/modules/m3/test_transfer_feedback_schemas.py`
- `tests/unit/modules/m3/test_m3_service_feedback.py`
- `tests/unit/app/api/v1/test_transfer_feedback.py`
- `tests/integration/test_transfer_feedback_di.py`
- `tests/acceptance/test_story_4_6.py`

**참조만 (수정 없음):**
- `core/schemas/optimization_result.py` — WeakPoint, SuggestedTestCase (import만)
- `modules/m3/analyzer.py` — M3Analyzer (AC-1 확인 테스트에서 참조)
- `app/dependencies.py` — get_m3_service (기존 DI 함수 활용)

### References

- **요구사항**: `_bmad-output/planning-artifacts/epics.md` (Story 4.6)
- **아키텍처**: `_bmad-output/planning-artifacts/architecture.md` (ADR-002 데이터 아키텍처, ADR-005 어댑터 패턴, FR-API-003)
- **프로젝트 규칙**: `_bmad-output/project-context.md`
- **기존 Transfer API**: `app/api/v1/transfer.py` (패턴 참조)
- **M3 서비스**: `modules/m3/service.py` (transfer_feedback 추가 대상)
- **M3 Analyzer**: `modules/m3/analyzer.py` (AC-1 — 기존 구현 확인 대상)
- **M3 스키마**: `modules/m3/schemas.py` (Transfer 스키마 추가 대상)
- **Core 스키마**: `core/schemas/optimization_result.py` (WeakPoint, SuggestedTestCase import)
- **DI 함수**: `app/dependencies.py` (get_m3_service, get_storage_adapter)
- **이전 Story**: `_bmad-output/implementation-artifacts/4-5-m3-dashboard.md`
- **Transfer 패턴 참조**: Story 2.6 (`2-6-m2-testsuite-transfer-api.md`), Story 3.6 (`3-6-m3-result-transfer-api.md`)

---

## Dev Agent Record

### Agent Model Used
claude-opus-4-6

### Debug Log References
- ruff check: All checks passed
- pytest: 3663 passed, 0 failed, 22 errors (pre-existing DB integration errors)
- coverage: 88.66% (>80% required)

### Completion Notes List
1. StorageAdapter에 upload_json()이 없어 upload(bucket, key, json_str)을 사용 — upload()가 str을 bytes로 자동 변환
2. M3Service.transfer_feedback()은 동기 메서드로 구현 — DB 접근 없으므로 async 불필요
3. TransferFeedbackResponse.total_weak_points/total_suggestions에 ge=0 Field 제약 추가
4. 기존 에러 22건(Epic 1 DB 통합, M1 통합)은 Story 4.6과 무관한 기존 에러

### Change Log
- modules/m3/schemas.py: TransferFeedbackRequest, TransferFeedbackResponse 추가
- modules/m3/service.py: import 추가 (json, uuid4, TransferFeedbackRequest/Response) + transfer_feedback() 메서드 추가
- app/api/v1/transfer.py: import 추가 (get_m3_service, TransferFeedbackRequest/Response, M3Service) + POST /feedback 엔드포인트 추가

### File List
**수정:**
- `modules/m3/schemas.py`
- `modules/m3/service.py`
- `app/api/v1/transfer.py`

**신규:**
- `tests/unit/modules/m3/__init__.py`
- `tests/unit/modules/m3/test_transfer_feedback_schemas.py`
- `tests/unit/modules/m3/test_m3_service_feedback.py`
- `tests/unit/app/__init__.py`
- `tests/unit/app/api/__init__.py`
- `tests/unit/app/api/v1/__init__.py`
- `tests/unit/app/api/v1/test_transfer_feedback.py`
- `tests/integration/test_transfer_feedback_di.py`
- `.team/reports/dev/4-6.md`
