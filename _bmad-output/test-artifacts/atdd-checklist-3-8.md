# ATDD Checklist — Story 3.8: YAML 기반 테스트 설정 파일 지원

## 테스트 파일 구조

| 파일 | 대상 AC | 테스트 수 | 설명 |
|------|---------|----------|------|
| `tests/acceptance/test_story_3_8_yaml_config.py` | AC-1~5 | 22 | 스키마 + M2Service 메서드 테스트 |
| `tests/acceptance/test_story_3_8_api_config.py` | AC-2~5 | 11 | API 엔드포인트 통합 테스트 |
| `tests/acceptance/test_story_3_8_ui_config.py` | AC-6 | 6 | Streamlit UI 비즈니스 로직 테스트 |
| `tests/acceptance/test_story_3_8_di_config.py` | DI | 31 | DI 배선 + 스키마/메서드/라우트 검증 |
| **합계** | | **70** | |

## AC → 테스트 매핑

### AC-1: 테스트 설정 YAML 스키마 정의

| 테스트 | 파일 | 검증 항목 |
|--------|------|----------|
| test_test_config_yaml_valid_creation | yaml_config | TestConfigYAML 정상 생성 |
| test_test_config_yaml_missing_required_field | yaml_config | 필수 필드 누락 → ValidationError |
| test_test_config_yaml_empty_metric_names | yaml_config | metric_names 빈 리스트 → ValidationError |
| test_test_config_yaml_invalid_metric_name | yaml_config | 잘못된 메트릭 이름 → ValidationError |
| test_execution_options_defaults | yaml_config | ExecutionOptions 기본값 검증 |
| test_execution_options_timeout_range | yaml_config | timeout 범위 초과 → ValidationError |
| test_redteam_config_yaml_valid | yaml_config | RedTeamConfigYAML 정상 생성 |
| test_redteam_config_yaml_empty_categories | yaml_config | categories 빈 리스트 → ValidationError |
| test_test_config_export_request_valid | yaml_config | TestConfigExportRequest 정상 생성 |
| test_test_config_import_response_with_warnings | yaml_config | TestConfigImportResponse warnings 필드 |
| test_test_config_yaml_name_length_validation | yaml_config | name 길이 검증 (1~255자) |

### AC-2: 테스트 설정 YAML 내보내기 (Export)

| 테스트 | 파일 | 검증 항목 |
|--------|------|----------|
| test_export_config_returns_yaml_string | yaml_config | export_config → YAML 문자열 반환 |
| test_export_config_masks_api_key | yaml_config | API 키 마스킹 (앞 4자 + "****") |
| test_export_config_is_sync_method | yaml_config | 동기 메서드 확인 |
| test_export_returns_200_with_yaml | api_config | POST /configs/export → HTTP 200 |
| test_export_response_is_api_response_format | api_config | APIResponse 형식 검증 |

### AC-3: 테스트 설정 YAML 불러오기 (Import)

| 테스트 | 파일 | 검증 항목 |
|--------|------|----------|
| test_import_config_valid_yaml | yaml_config | import_config → 정상 파싱 |
| test_import_config_masked_api_key_detection | yaml_config | 마스킹 api_key → None + warnings |
| test_import_export_roundtrip | yaml_config | export→import 라운드트립 (api_key 제외) |
| test_import_returns_200_with_config | api_config | POST /configs/import → HTTP 200 |

### AC-4: 잘못된 YAML 파일 에러 처리

| 테스트 | 파일 | 검증 항목 |
|--------|------|----------|
| test_invalid_yaml_parse_failed | yaml_config | YAML 파싱 실패 → YAML_PARSE_FAILED |
| test_missing_required_fields_validation_failed | yaml_config | 필수 필드 누락 → YAML_VALIDATION_FAILED |
| test_invalid_metric_names_error | yaml_config | 잘못된 메트릭 → INVALID_METRIC_NAMES |
| test_invalid_yaml_returns_400 | api_config | HTTP 400 응답 |
| test_missing_fields_returns_400 | api_config | HTTP 400 응답 |
| test_invalid_metric_names_returns_400 | api_config | HTTP 400 응답 |

### AC-5: 설정 파일 S3 저장 및 목록 관리

| 테스트 | 파일 | 검증 항목 |
|--------|------|----------|
| test_save_config_uploads_to_s3 | yaml_config | save_config → S3 업로드 + config_id |
| test_save_config_returns_http_201_compatible | yaml_config | 반환 값에 config_id, s3_path, name |
| test_list_configs_returns_list | yaml_config | list_configs → TestConfigListItem 리스트 |
| test_load_config_from_s3 | yaml_config | load_config → S3 다운로드 + 파싱 |
| test_load_config_not_found | yaml_config | CONFIG_NOT_FOUND 에러 |
| test_save_config_storage_error | yaml_config | StorageError → CONFIG_SAVE_FAILED |
| test_save_returns_201 | api_config | POST /configs/save → HTTP 201 |
| test_list_returns_200_with_items | api_config | GET /configs → HTTP 200 |
| test_get_config_returns_200 | api_config | GET /configs/{id} → HTTP 200 |
| test_get_config_not_found_returns_404 | api_config | GET /configs/{id} → HTTP 404 |

### AC-6: Streamlit UI 내보내기/불러오기

| 테스트 | 파일 | 검증 항목 |
|--------|------|----------|
| test_export_collects_session_state_fields | ui_config | session_state 필드 수집 가능 |
| test_export_filename_format | ui_config | 다운로드 파일명 형식 검증 |
| test_import_updates_session_state | ui_config | import 후 session_state 갱신 |
| test_import_api_key_none_triggers_warning | ui_config | api_key None → warning 조건 |
| test_list_configs_provides_selectbox_data | ui_config | 목록 → selectbox 데이터 |
| test_load_config_updates_session_state | ui_config | 저장된 설정 불러오기 → session_state |

### DI 배선 검증

| 테스트 | 파일 | 검증 항목 |
|--------|------|----------|
| test_test_config_yaml_importable/fields | di_config | TestConfigYAML 스키마 존재 + 7개 필드 |
| test_execution_options_importable/fields | di_config | ExecutionOptions 스키마 + 3개 필드 |
| test_redteam_config_yaml_importable/fields | di_config | RedTeamConfigYAML 스키마 + 3개 필드 |
| test_export/import_request/response_importable | di_config | 요청/응답 스키마 존재 |
| test_save_response_importable/fields | di_config | TestConfigSaveResponse + 3개 필드 |
| test_list_item_importable/fields | di_config | TestConfigListItem + 3개 필드 |
| test_export_config_exists/is_sync | di_config | M2Service.export_config 동기 메서드 |
| test_import_config_exists/is_async | di_config | M2Service.import_config 비동기 메서드 |
| test_save_config_exists/is_async | di_config | M2Service.save_config 비동기 메서드 |
| test_list_configs_exists/is_async | di_config | M2Service.list_configs 비동기 메서드 |
| test_load_config_exists/is_async | di_config | M2Service.load_config 비동기 메서드 |
| test_configs_export/import/save/list/get_route_exists | di_config | 5개 라우트 등록 |
| test_configs_*_is_post/get | di_config | HTTP 메서드 검증 |
| test_no_autorag/ragas/boto3_import_in_m2_service | di_config | ADR-003 외부 라이브러리 직접 import 금지 |
| test_no_m1/m3_import_in_m2_schemas | di_config | ADR-003 cross-module import 금지 |

## RED 상태 요약

- **총 테스트**: 81건 (70 FAIL + 11 PASS)
- **FAIL 70건**: 스키마 미존재, 메서드 미존재, 라우트 미등록 → 정상적인 RED 상태
- **PASS 11건**: UI 로직 검증 (session_state 시뮬레이션) + ADR-003 기존 코드 검증
- **기존 테스트 회귀**: 없음 (기존 4건 실패는 이전부터 존재)

## Dev 구현 체크리스트

Dev가 이 테스트들을 통과시키려면 아래 항목을 구현해야 합니다:

### 1. 스키마 추가 (`modules/m2/schemas.py`)
- [ ] `ExecutionOptions` — timeout_seconds(60~86400, 기본 3600), async_mode(기본 True), retry_count(0~10, 기본 3)
- [ ] `RedTeamConfigYAML` — categories(min_length=1), num_tests(1~100, 기본 5), timeout(60~86400, 기본 3600)
- [ ] `TestConfigYAML` — agent_endpoint(AgentEndpointConfig), metric_names(min_length=1, AVAILABLE_METRICS 검증), execution_options(기본 ExecutionOptions()), redteam_config(선택), name(1~255자), description(선택), version(기본 "1.0")
- [ ] `TestConfigExportRequest` — metric_names, agent_endpoint, execution_options(선택), redteam_config(선택), name
- [ ] `TestConfigExportResponse` — yaml_content(str), name(str)
- [ ] `TestConfigImportRequest` — yaml_content(str)
- [ ] `TestConfigImportResponse` — config(TestConfigYAML), validation_warnings(list[str])
- [ ] `TestConfigSaveResponse` — config_id(UUID), s3_path(str), name(str)
- [ ] `TestConfigListItem` — config_id(str), name(str), last_modified(datetime | None)

### 2. M2Service 메서드 추가 (`modules/m2/service.py`)
- [ ] `def export_config(self, request: TestConfigExportRequest) -> TestConfigExportResponse` — 동기, YAML 생성, API 키 마스킹
- [ ] `async def import_config(self, request: TestConfigImportRequest) -> TestConfigImportResponse` — YAML 파싱, 검증, 마스킹 감지
- [ ] `async def save_config(self, config: TestConfigYAML) -> TestConfigSaveResponse` — S3 업로드
- [ ] `async def list_configs(self) -> list[TestConfigListItem]` — S3 목록 + YAML 헤더 파싱
- [ ] `async def load_config(self, config_id: str) -> TestConfigYAML` — S3 다운로드 + 파싱

### 3. API 엔드포인트 추가 (`app/api/v1/m2.py`)
- [ ] `POST /configs/export` → HTTP 200, APIResponse[TestConfigExportResponse]
- [ ] `POST /configs/import` → HTTP 200, APIResponse[TestConfigImportResponse]
- [ ] `POST /configs/save` → HTTP 201, APIResponse[TestConfigSaveResponse]
- [ ] `GET /configs` → HTTP 200, APIResponse[list[TestConfigListItem]]
- [ ] `GET /configs/{config_id}` → HTTP 200, APIResponse[TestConfigYAML]; 미존재 시 HTTP 404

### 4. 에러 코드 매핑
- [ ] `YAML_PARSE_FAILED` → yaml.safe_load 실패 시
- [ ] `YAML_VALIDATION_FAILED` → Pydantic 유효성 검증 실패 시
- [ ] `INVALID_METRIC_NAMES` → AVAILABLE_METRICS에 없는 메트릭 시
- [ ] `CONFIG_EXPORT_FAILED` → export 중 예외 시
- [ ] `CONFIG_SAVE_FAILED` → S3 업로드 실패 시
- [ ] `CONFIG_NOT_FOUND` → S3에서 파일 미존재 시

### 5. Streamlit UI (`frontend/pages/3_test_evaluation.py`)
- [ ] "설정 관리" st.expander 섹션 추가
- [ ] 내보내기: session_state 수집 → export API → st.download_button
- [ ] 불러오기: st.file_uploader → import API → session_state 갱신
- [ ] 저장된 설정: list_configs → st.selectbox → load_config → session_state 갱신
- [ ] api_key None 시 st.warning 표시

### 6. api_client 확장 (`frontend/api_client.py`)
- [ ] M2ApiClient에 export_config, import_config, save_config, list_configs, load_config 메서드 추가

### Mock 규칙
- StorageAdapter만 Mock (외부 서비스)
- 모든 Mock에 `autospec=True` 또는 `spec=` 사용 (AI-P2)
- M2Service, 스키마 등 내부 모듈은 실제 객체 사용

### 에러 응답 HTTP 매핑 (error_handlers.py 확인)
- CONFIG_NOT_FOUND → HTTP 404 (error_handlers에서 처리 필요할 수 있음)
- YAML_PARSE_FAILED, YAML_VALIDATION_FAILED, INVALID_METRIC_NAMES → HTTP 400
- CONFIG_SAVE_FAILED → HTTP 400
