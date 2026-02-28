# 코드 리뷰 요청 패키지 — Story 1.6 v1

## 변경 요약
S3 호환 스토리지 어댑터(StorageAdapter)를 구현. boto3 S3 API를 래핑하여 파일 업로드/다운로드/목록/삭제 기능을 제공하며, 모든 boto3 예외를 StorageError(ARFBaseError 하위)로 변환한다. FastAPI DI를 통해 @lru_cache 싱글턴으로 주입된다.

## 변경 파일 목록
| 파일 | 변경 유형 | 설명 |
|------|-----------|------|
| core/adapters/storage_adapter.py | 신규 | StorageAdapter 클래스 (upload/download/list_objects/delete/ensure_bucket/ensure_buckets) |
| core/adapters/__init__.py | 수정 | StorageAdapter export 추가 |
| app/dependencies.py | 수정 | get_storage_adapter() DI 함수 추가 |
| tests/acceptance/test_story_1_6_s3_storage_adapter.py | 신규 | ATDD 인수 테스트 69건 (AC-1~7 + DI 배선) |
| tests/unit/core/test_storage_adapter.py | 신규 | 단위 테스트 43건 |
| tests/unit/app/test_dependencies.py | 수정 | DI 테스트 3건 추가 (get_storage_adapter) |
| tests/conftest.py | 수정 | get_storage_adapter cache clear + S3 환경변수 기본값 추가 |

## 품질 검사 결과
- lint: ✅ PASS (ruff check)
- test: ✅ 836 passed, 2 failed (Docker만 — 기존 이슈), coverage 95.14%
- TEA 테스트 품질 검토: Approve with Comments (93.8/100, A등급)
- 실환경 연동 검증: ALL PASS (8/8) — MinIO 직접 연동 확인

## 리뷰 검증 포인트
- [ ] 어댑터 패턴 준수: 외부 라이브러리(boto3)가 `core/adapters/` 에서만 import되는가
- [ ] MinIO SDK 미사용: minio 패키지 import가 없는가 (fatal_implications #8)
- [ ] 에러 처리 계층: 모든 boto3 예외가 StorageError(ARFBaseError 하위)로 변환되는가
- [ ] DI 배선: get_storage_adapter()가 @lru_cache 싱글턴이며, Settings SecretStr을 올바르게 처리하는가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가
- [ ] 테스트 격리: 외부 서비스(boto3) Mock만 사용, 내부 모듈 간 Mock 금지 준수
- [ ] upload data 타입 분기: bytes, str, BinaryIO 모두 정상 처리하는가
- [ ] ensure_bucket 멱등성: 이미 존재하는 버킷에 대해 에러 없이 처리하는가
- [ ] NoSuchKey 분리 처리: download에서 NoSuchKey → STORAGE_NOT_FOUND 에러코드로 분리하는가

## 참조 문서 (반드시 읽고 정합성 검증에 활용할 것)
- 구현 규칙: _bmad-output/project-context.md
- 아키텍처: _bmad-output/planning-artifacts/architecture.md
- Story AC: _bmad-output/implementation-artifacts/1-6-s3-storage-adapter.md
- 프로젝트 CLAUDE.md (루트): CLAUDE.md

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록:
- 이슈 1: [파일:라인] [심각도 H/M/L] [설명]
- 이슈 2: [파일:라인] [심각도 H/M/L] [설명]
