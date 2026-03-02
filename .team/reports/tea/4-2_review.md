# TEA 리뷰 보고서 — Story 4.2

**Story**: 4.2 - 파이프라인 구성 및 평가 지표 선택
**날짜**: 2026-03-02
**리뷰어**: TEA (Test Architect)

---

## 1. Executive Summary

| 항목 | 값 |
|------|-----|
| **점수** | 93/100 |
| **등급** | A (우수) |
| **판정** | Approve with Comments |
| **인수 테스트** | 94개 전체 PASS |
| **단위 테스트** | 91개 전체 PASS |
| **총 테스트** | 185개 전체 PASS (1.11초) |
| **ruff lint** | All checks passed |

Story 4.2의 테스트 스위트는 전반적으로 높은 품질을 보인다. AC-1(8개 노드 파이프라인 구성)과 AC-2(평가 지표 선택) 모두 충분히 커버되어 있으며, 에러 경로, 경계값, 빌더 패턴 검증이 체계적으로 구성되어 있다. Mock 사용에서 `create_autospec` 적용(AI-P2 회고 액션)이 잘 이행되었다. 일부 파일 길이 초과와 경미한 중복이 존재하나 기능적으로 문제가 되지 않는 수준이다.

---

## 2. Key Strengths

1. **Mock 규율 준수 (AI-P2)**: `create_autospec(AutoRAGAdapter, instance=True)`, `create_autospec(StorageAdapter, instance=True)`, `create_autospec(M3Analyzer, instance=True)`, `create_autospec(M3Service, instance=True)` 일관되게 적용. `autospec=True` 회고 액션 아이템이 충실히 이행됨.

2. **내부 객체 실제 사용 원칙 준수**: PipelineNodeRegistry, MetricRegistry, PipelineConfigBuilder, Pydantic 스키마 등 모든 내부 모듈은 Mock 없이 실제 객체를 사용. 프로젝트의 "Mock은 외부 서비스에만" 규칙이 정확히 준수됨.

3. **체계적인 AC 커버리지**: AC-1의 4개 시나리오(노드별 모듈 목록, 파이프라인 구성 생성, 하이퍼파라미터 범위, 에러 처리)와 AC-2의 3개 시나리오(카테고리별 지표 목록, 지표 선택 반영, 빈 지표 에러) 모두 인수 테스트로 직접 매핑됨.

4. **빌더 패턴 검증 충실**: 메서드 체이닝(`assert result is builder`), 전제 조건 검증(노드 없음/지표 없음/project_dir 없음), 복합 시나리오(멀티 노드 빌드), strategy 옵션 반영까지 빈틈 없이 테스트.

5. **API 레이어 테스트 구조**: `TestClient` + `patch`로 M3Service를 Mock한 후 HTTP 상태 코드(200, 201, 422), APIResponse 형식, metadata 타임스탬프, 라우터 등록까지 검증. API 엔드포인트 테스트가 잘 구성됨.

---

## 3. Key Weaknesses

1. **인수 테스트 파일 길이 초과 (P2)**: `test_story_4_2_pipeline_config.py` (502줄)와 `test_story_4_2_service_api.py` (464줄)가 권장 300줄을 초과. 기능별로 분리되어 있어 읽기에 큰 문제는 없으나, 향후 유지보수 시 파일 분할 고려 필요.

2. **인수/단위 테스트 간 중복 (P3)**: 인수 테스트와 단위 테스트에서 동일한 시나리오(예: add_node 유효/무효, set_metrics 빈 목록 등)가 상당 부분 중복됨. 이는 인수 테스트=AC 검증, 단위 테스트=구현 세부 검증이라는 ATDD 원칙 하에 의도된 것으로 보이나, 유지보수 비용이 증가할 수 있음.

3. **에러 코드 구체성 부분 누락 (P3)**: 일부 인수 테스트에서 `pytest.raises(OptimizationError)` 만 사용하고 `error_code` 검증을 하지 않는 경우가 있음 (예: `test_add_module_to_nonexistent_node_raises_error`, `test_build_without_nodes_raises_error` 등). 단위 테스트에서는 `error_code`를 정확히 검증함.

4. **API 에러 응답 본문 검증 미흡 (P3)**: `test_invalid_payload_returns_422`에서 HTTP 422 상태 코드만 검증하고, 에러 응답 본문(error.code, error.message)을 검증하지 않음.

---

## 4. Quality Criteria Assessment

| 기준 | 판정 | 상세 |
|------|------|------|
| **결정론성** | PASS | 랜덤, 시간 의존, 외부 상태 없음. 순수 Python 레지스트리 + 빌더 + Mock 기반 |
| **격리** | PASS | 테스트 간 공유 상태 없음. fixture로 매 테스트마다 새 인스턴스 생성 |
| **Mock 품질** | PASS | `create_autospec` 전면 적용 (AI-P2). 외부 서비스에만 Mock. 내부 모듈은 실제 객체 |
| **Assertion 명확성** | PASS | 구체적 값 비교, set 비교, isinstance, error_code 검증. 매직 넘버 없음 |
| **테스트 길이** | WARN | 2/8 파일이 300줄 초과 (502줄, 464줄). 나머지 6파일은 160~260줄로 적절 |
| **에러 케이스** | PASS | 무효 노드/모듈/지표, 빈 목록, 전제 조건 미충족, 422 응답 등 체계적 커버 |
| **AC 커버리지** | PASS | AC-1 4개 시나리오 + AC-2 3개 시나리오 모두 FULL 커버 (아래 상세 테이블) |
| **DI 배선** | PASS | M3Service 메서드 존재, import 가능성, 라우터 등록 검증 포함 |
| **Pydantic 검증** | PASS | 필수 필드, min_length, 기본값 None, ValidationError 발생 테스트 |
| **비동기 처리** | N/A | Story 4.2는 동기 서비스/엔드포인트. 해당 없음 |

---

## 5. Critical Issues (Must Fix)

없음.

---

## 6. Recommendations (Should Fix)

### P2-1: 인수 테스트 파일 길이 초과 (-2점)

| 파일 | 줄 수 | 권장 |
|------|-------|------|
| `tests/acceptance/test_story_4_2_pipeline_config.py` | 502 | 300 이하 |
| `tests/acceptance/test_story_4_2_service_api.py` | 464 | 300 이하 |

**영향**: 현재는 클래스별로 잘 분리되어 가독성 문제가 크지 않으나, 향후 Story 확장 시 추가 테스트가 들어오면 관리 부담 증가.

**권장 조치**: 현재 수준에서는 수정 불필요. 다음 Epic에서 M3 관련 테스트 추가 시 파일 분할 검토.

### P3-1: 일부 인수 테스트에서 error_code 검증 누락 (-1점)

해당 케이스:
- `test_story_4_2_pipeline_config.py` 281행: `test_build_without_nodes_raises_error` — `error_code` 미검증
- `test_story_4_2_pipeline_config.py` 294행: `test_build_without_metrics_raises_error` — `error_code` 미검증
- `test_story_4_2_pipeline_config.py` 311행: `test_build_without_project_dir_raises_error` — `error_code` 미검증
- `test_story_4_2_pipeline_config.py` 204행: `test_add_module_to_nonexistent_node_raises_error` — `error_code` 미검증

**참고**: 대응하는 단위 테스트(`test_m3_pipeline_config.py`)에서는 `error_code`를 정확히 검증하고 있음 (예: `NO_NODES_CONFIGURED`, `NO_METRICS_SELECTED`, `NO_PROJECT_CONFIG`). 인수 테스트는 AC 수준의 검증이므로 `OptimizationError` 발생 자체가 중요하며, error_code는 단위 테스트에서 보완됨. 심각한 이슈는 아님.

### P3-2: API 에러 응답 본문 미검증 (-1점)

`test_m3_routes.py` 133행: `test_invalid_payload_returns_422`에서 상태 코드만 검증.

```python
# 현재
assert response.status_code == 422

# 권장 (추가)
data = response.json()
assert "detail" in data  # FastAPI 표준 ValidationError 형식
```

### P3-3: 인수/단위 테스트 중복 (-1점)

인수 테스트와 단위 테스트에서 다음 시나리오가 거의 동일하게 반복됨:
- PipelineNodeRegistry 8개 노드별 모듈 수 검증
- MetricRegistry 카테고리별 지표 수 검증
- PipelineConfigBuilder 기본 빌드 흐름

ATDD 원칙 상 인수 테스트(AC 검증)와 단위 테스트(구현 세부 검증)의 역할이 다르므로 의도된 중복이나, 향후 레지스트리 모듈 추가 시 두 곳 모두 수정해야 하는 유지보수 비용이 존재. 현재 수준에서는 수정 불필요.

---

## 7. Best Practices Found

1. **`@pytest.mark.parametrize` 활용** (`test_m3_pipeline_registry.py` 51-63행): 8개 노드의 모듈 수를 파라미터화하여 반복 코드 제거. 단위 테스트에서 모범적 패턴.

2. **fixture 분리** (`configured_builder` vs `builder`): 기본 빌더와 설정 완료 빌더를 분리하여 테스트 의도를 명확히 함.

3. **create_autospec 일관 적용**: 모든 Mock에 `create_autospec(..., instance=True)` 패턴 사용. 시그니처 불일치 시 자동 실패하여 인터페이스 계약 보장.

4. **빌더 패턴의 `self` 반환 검증**: `assert result is builder` 패턴으로 메서드 체이닝이 정상 동작하는지 확인.

5. **set 기반 비교**: 순서 무관한 집합 비교에 `set()` 변환 사용. 레지스트리의 노드/모듈/카테고리 검증에 적절.

6. **DI 배선 테스트 포함**: `hasattr` 검증과 import 가능성 테스트로 모듈 공개 인터페이스가 올바른지 확인.

---

## 8. AC 커버리지 테이블

### AC-1: 8개 노드 파이프라인 구성 기능

| AC Then/And | 테스트 | 커버리지 |
|-------------|--------|----------|
| 8개 노드별 사용 가능한 모듈 목록 제공 | `test_story_4_2_pipeline_registry.py::TestPipelineNodeRegistryNodeTypes`, `TestPipelineNodeRegistryModules` 전체 | FULL |
| 각 노드별로 탐색할 모듈을 선택 가능 | `test_story_4_2_pipeline_config.py::TestPipelineConfigBuilderAddNode`, `TestPipelineConfigBuilderAddModule` | FULL |
| 선택한 모듈별 하이퍼파라미터 범위 설정 가능 | `test_story_4_2_pipeline_config.py::TestPipelineConfigBuilderHyperparameters` | FULL |
| AutoRAG 지원 전체 모듈 선택 가능 | `test_m3_pipeline_registry.py::TestPipelineNodeRegistryModules` (8개 노드별 모듈 수 + 타입 검증) | FULL |
| **시나리오 1**: 노드별 모듈 목록 조회 | `test_query_expansion_module_types`, `test_retrieval_module_types` 등 8개 노드 검증 | FULL |
| **시나리오 2**: 파이프라인 구성 생성 | `TestPipelineConfigBuilderBasicFlow` 7개 테스트 + `TestPipelineConfigBuilderMultiNode` | FULL |
| **시나리오 3**: 하이퍼파라미터 범위 설정 | `test_parameter_list_preserved_in_build` (top_k: [3,5,10]) | FULL |
| **시나리오 4**: 잘못된 노드/모듈 선택 시 에러 | `TestPipelineNodeRegistryErrors` 7개 테스트 | FULL |

### AC-2: 평가 지표 선택 기능

| AC Then/And | 테스트 | 커버리지 |
|-------------|--------|----------|
| 3개 카테고리 지표 목록 제공 | `test_story_4_2_metric_registry.py::TestMetricRegistryCategories`, `TestMetricRegistryByCategory` | FULL |
| 사용자가 최적화 목표 지표 선택 가능 | `test_story_4_2_pipeline_config.py::TestPipelineConfigBuilderSetMetrics` | FULL |
| AutoRAG strategy에 선택 지표 반영 | `TestPipelineConfigBuilderNodeLineStructure::test_strategy_metrics_in_each_node` | FULL |
| **시나리오 1**: 카테고리별 지표 목록 조회 | retrieval 5종, token 3종, generation 6종 각각 검증 | FULL |
| **시나리오 2**: 지표 선택 -> strategy 반영 | `test_build_contains_configured_metrics`, `test_strategy_metrics_in_each_node` | FULL |
| **시나리오 3**: 빈 지표 선택 시 에러 | `test_validate_metrics_empty_list_raises_error`, `test_set_metrics_empty_list_raises_error` | FULL |

### 서비스/API/DI 레이어

| 항목 | 테스트 | 커버리지 |
|------|--------|----------|
| M3Service.get_pipeline_registry | `TestM3ServiceGetPipelineRegistry` 4개 테스트 | FULL |
| M3Service.create_pipeline_config | `TestM3ServiceCreatePipelineConfig` 4개 테스트 | FULL |
| GET /api/v1/m3/pipeline/registry | `TestGetPipelineRegistry` 3개 테스트 | FULL |
| POST /api/v1/m3/pipeline/config | `TestCreatePipelineConfig` 4개 테스트 | FULL |
| DI 배선 (import + hasattr) | `TestDIWiringM3PipelineConfig` 5개 + `TestM3RouterRegistration` 3개 | FULL |
| Pydantic 스키마 검증 | `TestPipelineConfigRequestSchema` 6개 + `TestPipelineRegistryResponseSchema` 2개 + 단위 9개 | FULL |

---

## 9. 점수 상세

| 항목 | 점수 변동 | 사유 |
|------|----------|------|
| 기본 | 100 | 시작 |
| P2-1: 파일 길이 초과 (2파일) | -2 | 502줄, 464줄 > 300줄 권장 |
| P3-1: error_code 검증 누락 (4건) | -1 | 단위 테스트에서 보완되나 인수 테스트에서 누락 |
| P3-2: API 에러 본문 미검증 | -1 | 422 상태 코드만 검증, 본문 미확인 |
| P3-3: 인수/단위 중복 | -1 | ATDD 원칙 상 의도적이나 유지보수 비용 |
| 보너스: create_autospec 전면 적용 | 0 | AI-P2 필수 사항 이행 (추가 보너스 없음) |
| 보너스: parametrize 활용 | 0 | 1개 테스트 클래스에서만 사용 (부분 적용) |
| **최종** | **93/100** | |

단, 비감점 보너스 요소 (가산하지 않았으나 긍정적 패턴):
- AC 커버리지 ALL FULL (인수 7시나리오 + 서비스/API/DI/스키마 전부 커버)
- 185개 전체 PASS, 1.11초 실행
- ruff 통과
- 아키텍처 규칙 (어댑터 패턴, 의존성 방향, 내부 스키마) 준수 확인

---

## 10. Decision

**판정: Approve with Comments**

**근거:**
- 185개 테스트 전체 PASS, ruff 통과
- AC-1 4개 시나리오, AC-2 3개 시나리오 모두 FULL 커버
- Mock 규율 (`create_autospec`) AI-P2 회고 액션 충실 이행
- 내부 모듈 실제 객체 사용, 외부 서비스만 Mock
- 에러 경로, 경계값, DI 배선, Pydantic 검증 포함
- P0/P1 이슈 없음
- P2/P3 이슈는 경미하며 코드 리뷰 단계에서 선택적 보완 가능

**Comments (선택적 보완):**
1. 인수 테스트 `build()` 에러 케이스에 `error_code` 검증 추가 권장 (P3-1)
2. API 422 테스트에 응답 본문 구조 검증 추가 권장 (P3-2)
3. 두 파일 길이 초과는 현재 수준에서 조치 불필요 (P2-1)
