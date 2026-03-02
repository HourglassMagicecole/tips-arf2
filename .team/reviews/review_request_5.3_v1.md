# Code Review Request — Story 5.3 v1

## Story 정보
- **Story**: 5.3 파이프라인 실패 시 재실행 (FR-PIP-004, P1)
- **Story 파일**: `_bmad-output/stories/5.3.md`
- **AC**: 7건, Task: 12건

## 변경 의도
실패한 파이프라인 재실행 기능 구현:
- 실패 단계(m1/m2/m3) 식별 → 해당 단계부터 Celery chain 재구성
- 이전 단계 산출물(result_metadata)을 재사용하여 중복 실행 방지
- config_override로 재실행 시 설정 변경 가능 (재실행 단계 이후만 적용)
- 프론트엔드 Retry 버튼 + REST API 엔드포인트

## 변경 파일 (소스 8파일)

### 수정 파일
1. `core/models/pipeline_run.py` — retry_from_run_id (UUID FK), retry_from_stage (String), result_metadata (JSONB) 컬럼 추가
2. `core/schemas/pipeline.py` — PipelineRetryRequest, PipelineRetryResponse 스키마 추가 + PipelineStatusResponse에 is_retryable, failed_stage, retry 메타 필드 추가
3. `core/tasks/pipeline_tasks.py` — build_retry_chain(), _update_pipeline_result_metadata() 추가
4. `modules/pipeline/service.py` — retry_pipeline(), _determine_retry_stage(), _extract_stage_artifacts() 추가 + _record_to_status_response() 확장
5. `app/api/v1/pipeline.py` — POST /{pipeline_run_id}/retry 엔드포인트 추가
6. `app/dependencies.py` — PipelineService에 storage_adapter DI 추가 (M-1 반영)
7. `frontend/api_client.py` — retry_pipeline() 메서드 추가
8. `frontend/pages/1_dashboard.py` — 실패 run에 Retry 버튼 추가

### 신규 테스트 파일 (16파일)
- 인수 테스트 5파일 (71개)
- 단위 테스트 9파일
- 통합 테스트 2파일

## 품질 검사 결과
- **테스트**: 4758 passed, 88.24% cov (기준 80%)
- **기존 실패**: Docker 3건 (Story 1.1), Story 3.5 1건 — 기존 이월, 본 Story 무관
- **TEA 검토**: 90/100 (A-), Approve with Comments, AC 7/7 FULL

## 리뷰 수정사항 (Step 1에서 기록, 구현 반영 완료)
- **H-1**: result_metadata JSONB 컬럼 별도 추가 (config와 분리)
- **H-2**: build_retry_chain에 chain 자동 전달 검증 테스트 포함
- **M-1**: PipelineService 생성자에 storage_adapter 추가
- **M-2**: PIPELINE_CONFIG_NOT_FOUND 에러 케이스 추가
- **M-3**: retry_pipeline()에서 experiment_id 원본 복사
- **M-4**: config_override는 retry_from_stage 이후 단계만 적용

## 검증 포인트
- [ ] 어댑터 패턴 준수: 외부 라이브러리가 `core/adapters/`에서만 import되는가
- [ ] 내부 스키마 사용: 모듈 간 데이터 교환이 Pydantic v2 스키마를 경유하는가
- [ ] 에러 처리 계층: 도메인 예외가 ARFBaseError 하위 클래스(PipelineError)인가
- [ ] 테스트 커버리지: 80% 이상, TDD 작성인가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가
- [ ] Celery 데이터 전달: S3 파일 경로만 전달하는가
- [ ] APIResponse 형식: POST /retry 엔드포인트가 통합 응답 구조를 사용하는가
- [ ] AC 범위: 7개 AC 전부 테스트로 검증되는가

## 참조 문서
- `_bmad-output/planning-artifacts/architecture.md` — ADR-001~009
- `_bmad-output/project-context.md` — 구현 규칙
- `.team/reports/tea/5.3_review.md` — TEA 테스트 품질 검토 보고서
