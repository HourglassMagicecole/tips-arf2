# Hotfix: test-agent RAG 문서 자동 적용

## 배경
M1에서 TestSuite 생성 시 원본 문서 경로(seed_data_path)를 DB에 저장하지 않아,
M2에서 TestSuite 선택 후 test-agent /configure 호출 시 s3_document_paths를 전달할 수 없다.
결과적으로 test-agent가 RAG 검색 없이 LLM 직통 응답만 수행한다.

## AC (Acceptance Criteria)

- AC-1: TestSuiteRecord에 source_document_path 컬럼이 추가된다 (nullable)
- AC-2: Alembic 마이그레이션이 생성되고 upgrade/downgrade가 동작한다
- AC-3: M1 transfer_to_m2() 호출 시 source_document_path가 DB에 저장된다
- AC-4: M2 list_suites API가 source_document_path를 반환한다
- AC-5: 프론트엔드 3_test_evaluation.py에서 TestSuite 선택 시 s3_document_paths가 /configure에 전달된다
- AC-6: 프론트엔드 2_data_generation.py에서 M2 전달 시 source_document_path가 포함된다
- AC-7: 기존 테스트에 회귀가 없다

## 변경 파일

| # | 파일 | 변경 |
|---|------|------|
| 1 | core/models/test_suite.py | source_document_path 컬럼 추가 |
| 2 | alembic/versions/008_*.py | 마이그레이션 생성 |
| 3 | modules/m1/schemas.py | TransferTestCasesRequest에 source_document_path 추가 |
| 4 | modules/m1/service.py | transfer_to_m2에서 source_document_path 저장, process_batch에서 마지막 item의 seed_data_path 저장 |
| 5 | modules/m2/schemas.py | TestSuiteListItem에 source_document_path 추가 |
| 6 | app/api/v1/m2.py | list_suites에서 source_document_path 매핑 |
| 7 | frontend/pages/3_test_evaluation.py | /configure에 s3_document_paths 전달 |
| 8 | frontend/pages/2_data_generation.py | transfer_request에 source_document_path 포함 |
| 9 | 테스트 파일들 | 새 필드 반영 |
