# 코드 리뷰 요청 패키지 — Story 3.8 v1

## 변경 요약
M2 테스트 자동화 모듈에 YAML 기반 테스트 설정 파일 내보내기/불러오기/저장/목록/로드 기능을 구현했다. Pydantic v2 스키마 9종, M2Service 메서드 5개, REST API 엔드포인트 5개, Streamlit UI 설정 관리 섹션, api_client 메서드 5개를 추가했다.

## AC 범위

| AC | 설명 | 구현 파일 |
|----|------|-----------|
| AC-1 | TestConfigYAML 스키마 정의 (필드 검증, metric_names 유효성) | modules/m2/schemas.py |
| AC-2 | YAML 내보내기 (export_config 동기, api_key 마스킹) | modules/m2/service.py, app/api/v1/m2.py |
| AC-3 | YAML 불러오기 (import_config, 마스킹 api_key→None, 검증) | modules/m2/service.py, app/api/v1/m2.py |
| AC-4 | 잘못된 YAML 에러 처리 (파싱 실패, 유효성 실패, 잘못된 메트릭) | modules/m2/service.py |
| AC-5 | S3 저장/목록/로드 (StorageAdapter 경유, UUID 경로) | modules/m2/service.py, app/api/v1/m2.py |
| AC-6 | Streamlit UI 설정 관리 (내보내기/가져오기/저장/불러오기) | frontend/pages/3_test_evaluation.py |

## 변경 파일 목록

| 파일 | 변경 유형 | 설명 |
|------|-----------|------|
| `modules/m2/schemas.py` | 수정 | ExecutionOptions, RedTeamConfigYAML, TestConfigYAML, TestConfigExportRequest/Response, TestConfigImportRequest/Response, TestConfigSaveResponse, TestConfigListItem 9개 스키마 추가 |
| `modules/m2/service.py` | 수정 | export_config(동기), import_config, save_config, list_configs, load_config 5개 메서드 추가 |
| `app/api/v1/m2.py` | 수정 | POST /configs/export, POST /configs/import, POST /configs/save, GET /configs, GET /configs/{config_id} 5개 엔드포인트 추가 |
| `frontend/api_client.py` | 수정 | M2ApiClient에 export_config, import_config, save_config, list_configs, load_config 5개 메서드 추가 |
| `frontend/pages/3_test_evaluation.py` | 수정 | 설정 관리 UI 섹션 추가 (위젯 키 m2_config_ 접두사) |
| `tests/acceptance/test_story_3_8_yaml_config.py` | 신규 | AC-1~5 YAML 스키마/내보내기/불러오기/에러 인수 테스트 (22건) |
| `tests/acceptance/test_story_3_8_api_config.py` | 신규 | AC-2~5 API 엔드포인트 인수 테스트 (11건) |
| `tests/acceptance/test_story_3_8_ui_config.py` | 신규 | AC-6 UI 인수 테스트 (6건) |
| `tests/acceptance/test_story_3_8_di_config.py` | 신규 | DI 배선 검증 인수 테스트 (31건) |
| `tests/unit/modules/test_m2_config_schemas.py` | 신규 | 스키마 단위 테스트 |
| `tests/unit/modules/test_m2_config_service.py` | 신규 | 서비스 단위 테스트 |
| `tests/integration/test_api_m2_config.py` | 신규 | API 통합 테스트 |

## 핵심 설계 결정
1. **export_config는 동기 함수** — I/O 없이 스키마 변환+yaml.dump()만 수행
2. **api_key 마스킹 → None 변환** — import 시 마스킹 패턴(앞4자+"****") 감지하면 api_key=None으로 설정 + validation_warnings 추가
3. **metric_names 사전 검증** — Pydantic validator 전에 서비스에서 유효 메트릭 목록 대조 (에러 코드 INVALID_METRIC_NAMES)
4. **CONFIG_NOT_FOUND → HTTP 404** — 설정 미존재 시 404 반환
5. **PyYAML은 어댑터 미사용** — json/datetime 같은 유틸리티 라이브러리이므로 직접 사용 허용 (어댑터 패턴 대상 아님)
6. **last_modified (not created_at)** — S3 LastModified 기준
7. **위젯 키 m2_config_ 접두사** — 기존 m2_ 키와 충돌 방지

## 품질 검사 결과
- lint: ✅ PASS (ruff + black)
- test: ✅ 4106 passed, 85.70% 커버리지
- 인수 테스트: 81/81 PASS
- TEA 리뷰: 92/100 (A, Approve with Comments)

## 리뷰 검증 포인트

- [ ] 어댑터 패턴 준수: PyYAML은 유틸리티 라이브러리이므로 어댑터 불필요. 외부 라이브러리(StorageAdapter)만 adapters/ 경유하는가
- [ ] 내부 스키마 사용: 모듈 간 데이터 교환이 Pydantic v2 스키마를 경유하는가
- [ ] 에러 처리 계층: EvaluationError(YAML_PARSE_FAILED, YAML_VALIDATION_FAILED, INVALID_METRIC_NAMES, CONFIG_NOT_FOUND)가 ARFBaseError 하위 클래스인가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가
- [ ] APIResponse 형식: 모든 API 엔드포인트가 통합 응답 구조를 사용하는가
- [ ] export_config 동기 확인: async 키워드 없이 순수 동기 함수인가
- [ ] api_key 마스킹 라운드트립: export 시 마스킹 → import 시 None 변환 + warning
- [ ] S3 경로 형식: configs/{uuid}.yaml 패턴 사용하는가
- [ ] Streamlit fatal_implications #9: frontend에서 DB/S3 직접 접근 없이 API 경유만 하는가
- [ ] Mock 규칙: 외부 서비스(StorageAdapter, AsyncSession)만 Mock, 내부 모듈은 실제 객체

## 참조 문서 (반드시 읽고 정합성 검증에 활용할 것)
- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- Story 상세: `_bmad-output/stories/3.8.md`
- 기존 M2 서비스: `modules/m2/service.py`
- 기존 M2 스키마: `modules/m2/schemas.py`

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록:
- 이슈 N: [심각도 C/H/M/L] [파일:라인] [설명]
