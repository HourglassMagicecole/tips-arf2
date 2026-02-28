# ATDD Checklist — Story 1.7: Celery + Redis 비동기 작업 큐 구성

## 인수 테스트 파일
- `tests/acceptance/test_story_1_7_celery_redis_queue.py`

## AC 매핑

### AC-1: Celery 인스턴스 및 Redis 설정 (8 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac1_celery_app_importable` | celery_app import 가능 |
| 2 | `test_ac1_celery_app_name_is_tips_arf2` | Celery 인스턴스 이름 "tips_arf2" |
| 3 | `test_ac1_broker_url_starts_with_redis` | broker_url이 redis:// 로 시작 |
| 4 | `test_ac1_result_backend_starts_with_redis` | result_backend이 redis:// 로 시작 |
| 5 | `test_ac1_broker_uses_redis_db_0` | broker가 Redis DB 0 사용 |
| 6 | `test_ac1_result_backend_uses_redis_db_1` | result_backend이 Redis DB 1 사용 (broker와 분리) |
| 7 | `test_ac1_broker_and_backend_different_db` | broker와 backend가 서로 다른 DB 번호 |
| 8 | `test_ac1_celery_app_uses_os_getenv_not_settings` | os.getenv 사용, Settings import 금지 |

### AC-2: JSON 직렬화 및 기본 설정 (7 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac2_task_serializer_is_json` | task_serializer == "json" |
| 2 | `test_ac2_result_serializer_is_json` | result_serializer == "json" |
| 3 | `test_ac2_accept_content_is_json_only` | accept_content == ["json"] |
| 4 | `test_ac2_timezone_is_utc` | timezone == "UTC" |
| 5 | `test_ac2_task_track_started_enabled` | task_track_started == True |
| 6 | `test_ac2_task_acks_late_enabled` | task_acks_late == True |
| 7 | `test_ac2_worker_prefetch_multiplier_is_one` | worker_prefetch_multiplier == 1 |

### AC-3: 4개 큐 라우팅 규칙 (6 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac3_task_routes_is_dict` | task_routes가 dict 타입 |
| 2 | `test_ac3_task_routes_has_four_entries` | task_routes에 4개 라우팅 엔트리 |
| 3 | `test_ac3_m1_routes_to_generation_queue` | m1.* → generation 큐 |
| 4 | `test_ac3_m2_routes_to_evaluation_queue` | m2.* → evaluation 큐 |
| 5 | `test_ac3_m3_routes_to_optimization_queue` | m3.* → optimization 큐 |
| 6 | `test_ac3_pipeline_routes_to_default_queue` | pipeline.* → default 큐 |

### AC-4: 최적화/RED팀 작업 제한 어노테이션 (9 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac4_task_annotations_is_dict` | task_annotations가 dict 타입 |
| 2 | `test_ac4_m3_optimize_in_annotations` | m3.optimize 키 존재 |
| 3 | `test_ac4_m3_optimize_rate_limit` | rate_limit == "1/h" |
| 4 | `test_ac4_m3_optimize_time_limit` | time_limit == 86400 (24시간) |
| 5 | `test_ac4_m3_optimize_soft_time_limit` | soft_time_limit == 72000 (20시간) |
| 6 | `test_ac4_m2_redteam_in_annotations` | m2.redteam 키 존재 |
| 7 | `test_ac4_m2_redteam_time_limit` | time_limit == 7200 (2시간) |
| 8 | `test_ac4_m2_redteam_soft_time_limit` | soft_time_limit == 6000 (100분) |
| 9 | `test_ac4_m3_optimize_soft_less_than_hard` | soft < hard 불변성 검증 |
| 10 | `test_ac4_m2_redteam_soft_less_than_hard` | soft < hard 불변성 검증 |

### AC-5: 더미 태스크 등록 및 직접 호출 (14 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac5_health_ping_registered` | health.ping 태스크 등록 확인 |
| 2 | `test_ac5_m1_dummy_registered` | m1.dummy 태스크 등록 확인 |
| 3 | `test_ac5_m2_dummy_registered` | m2.dummy 태스크 등록 확인 |
| 4 | `test_ac5_m3_dummy_registered` | m3.dummy 태스크 등록 확인 |
| 5 | `test_ac5_pipeline_dummy_registered` | pipeline.dummy 태스크 등록 확인 |
| 6 | `test_ac5_health_ping_returns_pong` | ping() 직접 호출 → "pong" |
| 7 | `test_ac5_m1_dummy_direct_call` | m1.dummy 직접 호출 → dict 반환 |
| 8 | `test_ac5_m2_dummy_direct_call` | m2.dummy 직접 호출 → dict 반환 |
| 9 | `test_ac5_m3_dummy_direct_call` | m3.dummy 직접 호출 → dict 반환 |
| 10 | `test_ac5_pipeline_dummy_direct_call` | pipeline.dummy 직접 호출 → dict 반환 |
| 11 | `test_ac5_m1_dummy_identifies_itself` | m1.dummy 응답에 "m1" 또는 "generation" 포함 |
| 12 | `test_ac5_m2_dummy_identifies_itself` | m2.dummy 응답에 "m2" 또는 "evaluation" 포함 |
| 13 | `test_ac5_m3_dummy_identifies_itself` | m3.dummy 응답에 "m3" 또는 "optimization" 포함 |
| 14 | `test_ac5_pipeline_dummy_identifies_itself` | pipeline.dummy 응답에 "pipeline" 또는 "default" 포함 |

### AC-6: Docker Compose Worker 서비스 (9 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_ac6_dockerfile_worker_exists` | Dockerfile.worker 파일 존재 |
| 2 | `test_ac6_dockerfile_worker_cmd_has_celery` | CMD에 celery 명령 포함 |
| 3 | `test_ac6_dockerfile_worker_cmd_references_celery_app` | CMD에 core.tasks.celery_app 포함 |
| 4 | `test_ac6_dockerfile_worker_subscribes_default_queue` | default 큐 구독 |
| 5 | `test_ac6_dockerfile_worker_subscribes_generation_queue` | generation 큐 구독 |
| 6 | `test_ac6_dockerfile_worker_subscribes_evaluation_queue` | evaluation 큐 구독 |
| 7 | `test_ac6_dockerfile_worker_subscribes_optimization_queue` | optimization 큐 구독 |
| 8 | `test_ac6_docker_compose_has_worker_service` | docker-compose.yml에 worker 서비스 정의 |
| 9 | `test_ac6_docker_compose_worker_uses_dockerfile_worker` | worker가 Dockerfile.worker 사용 |

### DI 배선 검증 (3 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_di_celery_app_exported_from_core_tasks` | from core.tasks import celery_app 가능 |
| 2 | `test_di_celery_app_in_all` | core.tasks.__all__에 celery_app 포함 |
| 3 | `test_di_celery_app_is_celery_instance` | celery_app이 Celery 인스턴스 타입 |

### S3 경로 전달 규칙 (fatal_implications #4) (2 tests)
| # | 테스트 | 검증 항목 |
|---|--------|----------|
| 1 | `test_s3_rule_documented_in_module_docstring` | S3 경로 전달 규칙 문서화 |
| 2 | `test_s3_rule_mentions_no_large_data` | 대용량 데이터 직접 전달 금지 명시 |

## 테스트 합계

| AC | 테스트 수 | RED 상태 | 비고 |
|----|----------|---------|------|
| AC-1 | 8 | 2 FAIL, 6 PASS | result_backend DB 분리가 미구현 |
| AC-2 | 7 | 3 FAIL, 4 PASS | 신규 설정 3개 미적용 |
| AC-3 | 6 | 6 FAIL | task_routes 미설정 |
| AC-4 | 10 | 10 FAIL | task_annotations 미설정 |
| AC-5 | 14 | 12 FAIL, 2 PASS | 더미 태스크 미등록 (health.ping만 존재) |
| AC-6 | 9 | 0 FAIL, 9 PASS | Docker 파일 이미 올바르게 설정됨 |
| DI | 3 | 2 FAIL, 1 PASS | __init__.py에 export 미설정 |
| S3 규칙 | 2 | 2 FAIL | docstring에 규칙 미기록 |
| **합계** | **59** | **37 FAIL, 22 PASS** | |

## Dev 구현 체크리스트

Story 1.7 구현 시 아래 항목을 순서대로 진행하면 모든 테스트가 GREEN으로 전환됩니다.

### 1단계: core/tasks/celery_app.py 확장

- [ ] 모듈 docstring에 S3 경로 전달 규칙 명시 (fatal_implications #4)
  - "대용량 데이터를 직접 전달하지 않는다" 문구 포함
  - "S3 파일 경로(artifact_path)만 전달" 문구 포함
- [ ] result_backend을 Redis DB 1로 분리
  - `_redis_url.rsplit("/", 1)[0] + "/1"` 패턴 사용
- [ ] conf.update()에 3개 설정 추가
  - `task_track_started = True`
  - `task_acks_late = True`
  - `worker_prefetch_multiplier = 1`
- [ ] task_routes 딕셔너리 추가 (4개 라우팅)
  - `"m1.*": {"queue": "generation"}`
  - `"m2.*": {"queue": "evaluation"}`
  - `"m3.*": {"queue": "optimization"}`
  - `"pipeline.*": {"queue": "default"}`
- [ ] task_annotations 딕셔너리 추가
  - `"m3.optimize": {"rate_limit": "1/h", "time_limit": 86400, "soft_time_limit": 72000}`
  - `"m2.redteam": {"time_limit": 7200, "soft_time_limit": 6000}`

### 2단계: 더미 태스크 추가

- [ ] `m1.dummy` 태스크 (dict 반환, "m1" 또는 "generation" 식별 가능)
- [ ] `m2.dummy` 태스크 (dict 반환, "m2" 또는 "evaluation" 식별 가능)
- [ ] `m3.dummy` 태스크 (dict 반환, "m3" 또는 "optimization" 식별 가능)
- [ ] `pipeline.dummy` 태스크 (dict 반환, "pipeline" 또는 "default" 식별 가능)
- [ ] 기존 `health.ping` 태스크 유지

### 3단계: core/tasks/__init__.py 갱신

- [ ] `from core.tasks.celery_app import celery_app` 추가
- [ ] `__all__ = ["celery_app"]` 설정

### 4단계: 품질 검사

- [ ] `ruff check .` 통과
- [ ] `pytest tests/acceptance/test_story_1_7_celery_redis_queue.py -v` 전체 PASS
- [ ] `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing` 커버리지 80% 이상
- [ ] 기존 테스트 회귀 없음 확인

## 참고 사항

- **Mock 사용 없음**: 모든 테스트는 실제 Celery 인스턴스의 conf 속성을 직접 검증. Redis 연결 불필요
- **Docker 테스트 (AC-6)**: 파일 존재/내용 검증 수준. 실제 Docker 기동은 Step 2.7에서 검증
- **fatal_implications #4**: S3 경로 전달 규칙은 docstring/주석 검증으로 강제
- **PASS 상태 테스트 (22건)**: 현재 이미 구현된 기능 (이름, 기본 직렬화, Docker 파일 등)
