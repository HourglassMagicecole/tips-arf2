# 코드 리뷰 요청 패키지 — Story 2.1 v1

## 변경 요약
AutoRAG v0.3.21 Data Creation 파이프라인을 래핑하는 AutoRAGAdapter를 구현.
내부 스키마(TestCase) ↔ 외부 형식(qa.parquet) 간 양방향 변환과 QA 데이터 생성 파이프라인을 제공한다.

## AC 범위 (AI-P1)
이 Story의 AC는 다음 6건이며, 코드 리뷰는 이 범위 내에서만 판단해야 한다:
- **AC-1**: AutoRAGAdapter 클래스 존재, 생성자, 3개 메서드, _handle_error, re-export, QACreationConfig, DI 배선
- **AC-2**: testcases_to_parquet — TestCase→DataFrame→Parquet→S3 업로드, 컬럼 매핑
- **AC-3**: parquet_to_testcases — S3 다운로드→DataFrame→TestCase, retrieval_gt 2D→1D, non-UUID qid 처리
- **AC-4**: create_qa_data — Parser→Chunker 파이프라인, YAML config 전달, 예외 변환, S3 업로드
- **AC-5**: _handle_error — DataGenerationError(AUTORAG_{OPERATION}_FAILED), original_error + details
- **AC-6**: qa.parquet 컬럼 스키마 호환성 검증, AutoRAG non-UUID qid 파싱

AC 범위 밖의 사항(예: async 래핑, Celery 통합, M1 서비스 레이어)은 후속 Story에서 다루므로 이 리뷰에서 제외한다.

## 변경 파일 목록
| 파일 | 변경 유형 | 설명 |
|------|-----------|------|
| `core/adapters/autorag_adapter.py` | 신규 | AutoRAGAdapter 클래스, QACreationConfig 모델, _to_python_list 헬퍼 |
| `tests/unit/core/test_autorag_adapter.py` | 신규 | 46개 단위 테스트 |
| `core/adapters/__init__.py` | 수정 | AutoRAGAdapter re-export 추가 |
| `app/dependencies.py` | 수정 | get_autorag_adapter() DI 함수 추가 |
| `tests/acceptance/test_story_2_1_adapter_basic.py` | 기존 | 인수 테스트 AC-1, AC-5 (27개) |
| `tests/acceptance/test_story_2_1_parquet_conversion.py` | 수정 | 인수 테스트 AC-2, AC-3, AC-6 (35개) — pandas 2.x pyarrow 호환 수정 4건 |
| `tests/acceptance/test_story_2_1_data_creation.py` | 기존 | 인수 테스트 AC-4 (15개) |
| `tests/acceptance/test_story_2_1_di_wiring.py` | 기존 | DI 배선 테스트 (8개) |

## 품질 검사 결과
- lint: ✅ PASS (`ruff check .` All checks passed)
- test: ✅ PASS (1254 passed, 인수 85/85, 단위 46/46, 커버리지 95.85%)
- 리그레션: 없음 (1 failed + 8 errors는 기존 Story 1.1 Docker 관련)

## TEA 테스트 품질 검토 결과
- 점수: 92/100 (A), Approve with Comments
- 차원별: Determinism 97, Isolation 95, Maintainability 84, Performance 95
- AC 매핑: 7/7 Complete
- P0/P1 이슈: 없음

## 리뷰 검증 포인트
- [ ] **어댑터 패턴 준수 (AI-C2 — 최우선)**: autorag, pandas, numpy import가 `core/adapters/autorag_adapter.py`에서만 발생하는가. `modules/`, `app/`에서 직접 import 없는가
- [ ] 내부 스키마 사용: TestCase ↔ qa.parquet 변환이 어댑터 내부에서만 이루어지는가
- [ ] 에러 처리 계층: 모든 예외가 DataGenerationError(ARFBaseError 하위)로 변환되는가
- [ ] 테스트 커버리지: 80% 이상이고 TDD로 작성되었는가
- [ ] 의존성 방향: app → modules → core 단방향만 사용되는가
- [ ] DI 배선: get_autorag_adapter()가 올바르게 의존성을 조립하는가
- [ ] Mock 정책: autorag(외부 라이브러리)와 StorageAdapter(외부 서비스)만 Mock. 내부 스키마(TestCase 등)는 실제 객체

## 참조 문서 (반드시 읽고 정합성 검증에 활용할 것)
- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md`
- 스토리 파일: `_bmad-output/implementation-artifacts/2-1-autorag-adapter.md`
- Epic/Story AC: `_bmad-output/planning-artifacts/epics.md` (Story 2.1 섹션)

## 리뷰 결과 형식
Approved 또는 Changes Requested + 이슈 목록 (심각도: H/M/L):
- 이슈 N (심각도): [파일:라인] [설명]
