# Story 4.2 코드 리뷰 요청 패키지 (v1)

## 리뷰 대상
- **Story**: 4.2 — 파이프라인 구성 및 평가 지표 선택 (PipelineNodeRegistry, MetricRegistry, PipelineConfigBuilder)
- **Story 파일**: `_bmad-output/implementation-artifacts/4-2-pipeline-config-metric-selection.md`

## 리뷰 유형
코드 리뷰 (구현 완료 후 품질 검증)

## 변경 파일 목록

### 신규 생성 (3파일)
| 파일 | 설명 | LOC (약) |
|------|------|----------|
| `modules/m3/pipeline_registry.py` | PipelineNodeRegistry (8노드/40모듈) + MetricRegistry (3카테고리/14지표) + ModuleInfo 모델 | ~250 |
| `modules/m3/pipeline_config.py` | PipelineConfigBuilder — 빌더 패턴, 메서드 체이닝, OptimizationYAMLConfig 생성 | ~180 |
| `modules/m3/schemas.py` | PipelineConfigRequest, PipelineRegistryResponse, NodeSelection, ModuleSelection | ~80 |

### 수정 (4파일)
| 파일 | 변경 내용 |
|------|----------|
| `modules/m3/service.py` | get_pipeline_registry(), create_pipeline_config() 메서드 2개 추가 |
| `modules/m3/__init__.py` | PipelineNodeRegistry, MetricRegistry, PipelineConfigBuilder export 추가 |
| `app/api/v1/m3.py` | router + def get_pipeline_registry() + def create_pipeline_config() 엔드포인트 2개 구현 |
| `app/api/router.py` | m3 라우터 등록 (import + include_router 주석 해제) |

### 테스트 (8파일, 185개)
| 파일 | 설명 | 테스트 수 |
|------|------|----------|
| `tests/acceptance/test_story_4_2_pipeline_registry.py` | AC-1 노드/모듈 레지스트리 인수 테스트 | 25 |
| `tests/acceptance/test_story_4_2_metric_registry.py` | AC-2 지표 레지스트리 인수 테스트 | 16 |
| `tests/acceptance/test_story_4_2_pipeline_config.py` | AC-1+2 빌더 패턴 인수 테스트 | 29 |
| `tests/acceptance/test_story_4_2_service_api.py` | 서비스 + API + DI + 스키마 인수 테스트 | 24 |
| `tests/unit/modules/test_m3_pipeline_registry.py` | PipelineNodeRegistry/MetricRegistry 단위 테스트 | 47 |
| `tests/unit/modules/test_m3_pipeline_config.py` | PipelineConfigBuilder 단위 테스트 | 28 |
| `tests/unit/modules/test_m3_schemas.py` | Pydantic 스키마 단위 테스트 | 9 |
| `tests/unit/app/test_m3_routes.py` | API 라우트 단위 테스트 | 7 |

## 변경 의도
1. AutoRAG의 8개 RAG 파이프라인 노드(query_expansion, retrieval, passage_augmenter, passage_reranker, passage_filter, passage_compressor, prompt_maker, generator)와 40종 모듈을 순수 Python 레지스트리로 제공
2. 3카테고리(retrieval, token, generation) 14종 평가 지표를 레지스트리로 제공
3. 빌더 패턴으로 사용자가 노드/모듈/지표를 선택하여 OptimizationYAMLConfig를 생성
4. M3Service에 레지스트리 조회 + 파이프라인 구성 생성 메서드 추가
5. 동기 API 엔드포인트 2개 + 라우터 등록

## 설계 결정
- **동기 엔드포인트**: M3Service 메서드가 동기이므로 `def` 엔드포인트 사용 (FastAPI가 threadpool에서 자동 실행)
- **순수 Python 레지스트리**: AutoRAG import 없이 classmethod 기반 딕셔너리로 구현 (어댑터 패턴 준수)
- **node_line 구조**: 각 노드 타입마다 별도 node_line (예: "query_expansion_line", "retrieval_line")
- **ModuleInfo**: Pydantic BaseModel로 module_type, description, default_parameters 정보 제공

## 품질 검사 결과
| 항목 | 결과 |
|------|------|
| ruff check | All checks passed |
| 전체 테스트 | 3177 passed (기존 대비 +184) |
| 기존 회귀 | 없음 (3 failed = Docker 인프라, 22 errors = DB 연결 — 기존) |
| 커버리지 | 91% (기준 80%) |
| TEA 점수 | 93/100 (A, Approve with Comments) |

## 검증 포인트

### 아키텍처 준수 (프로젝트 CLAUDE.md 필수 검증)
- [ ] 어댑터 패턴 준수: PipelineNodeRegistry/MetricRegistry가 AutoRAG를 직접 import하지 않는가
- [ ] 내부 스키마 사용: PipelineConfigRequest, PipelineRegistryResponse가 `modules/m3/schemas.py`에 정의되는가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가
- [ ] 모듈 간 격리: modules/m3에서 modules/m1, m2 import가 없는가
- [ ] 에러 처리 계층: OptimizationError(ARFBaseError) 사용이 올바른가
- [ ] DI 배선: M3Service가 AutoRAGAdapter, StorageAdapter, M3Analyzer를 주입받는가
- [ ] 라우터 등록: app/api/router.py에 m3 라우터가 올바르게 등록되는가

### 코드 품질
- [ ] Pydantic v2 스타일 사용 (class Config 대신 model_config)
- [ ] 빌더 패턴이 올바르게 구현되었는가 (메서드 체이닝, 전제 조건 검증)
- [ ] Mock autospec=True 사용 (AI-P2 회고 액션 아이템)
- [ ] 에러 메시지가 디버깅에 유용한가
- [ ] 변수명/메서드명이 기존 코드 패턴(Story 4.1)과 일관되는가
- [ ] API 엔드포인트가 APIResponse 형식을 사용하는가

### AC 범위 테이블

| AC | Then 절 | 커버 | 유형 |
|----|---------|------|------|
| AC-1-1 | 8개 노드 타입별 모듈 목록 | FULL | PipelineNodeRegistry |
| AC-1-2 | 파이프라인 구성 생성 (노드+모듈 선택 → YAML config) | FULL | PipelineConfigBuilder |
| AC-1-3 | 하이퍼파라미터 기본값/범위 | FULL | ModuleInfo.default_parameters |
| AC-1-4 | 잘못된 노드/모듈 에러 | FULL | OptimizationError |
| AC-2-1 | 3카테고리별 지표 목록 | FULL | MetricRegistry |
| AC-2-2 | 지표 선택 → strategy 반영 | FULL | PipelineConfigBuilder.set_metrics() |
| AC-2-3 | 빈 지표 에러 | FULL | OptimizationError |

## TEA 테스트 리뷰 결과 요약
- 93/100 (A), Approve with Comments
- P0/P1 이슈 없음
- P2: 인수 테스트 2파일 길이 초과 (비블로커)
- P3: error_code 부분 누락, API 에러 본문 미검증, 인수/단위 중복 (비블로커)
- create_autospec 전면 적용 확인 (AI-P2 이행)

## 참조 문서
- `_bmad-output/planning-artifacts/architecture.md` — ADR-002, ADR-005
- `_bmad-output/project-context.md` — 구현 규칙
- `core/adapters/autorag_adapter.py` — OptimizationYAMLConfig, create_optimization_yaml() (Story 4.1)
- `modules/m3/analyzer.py` — M3Analyzer (Story 4.1)
- `.team/reports/tea/4-2_review.md` — TEA 테스트 품질 리뷰 보고서
