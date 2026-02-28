# Dev 구현 보고서 — Story 2.1: AutoRAG 어댑터 구현

## 테스트 결과
- 전체 테스트: 1254 passed (1 failed + 8 errors — Story 1.1 Docker 관련, 기존 이슈)
- 인수 테스트: 85/85 passed
- 단위 테스트: 46 passed (신규 46개)
- 리그레션: 없음
- 커버리지: 95.85%

## 구현 파일
### 신규
- `core/adapters/autorag_adapter.py` — AutoRAGAdapter 클래스, QACreationConfig 모델, `_to_python_list` 헬퍼
- `tests/unit/core/test_autorag_adapter.py` — 46개 단위 테스트

### 수정
- `core/adapters/__init__.py` — AutoRAGAdapter re-export 추가
- `app/dependencies.py` — `get_autorag_adapter()` 함수 추가
- `tests/acceptance/test_story_2_1_parquet_conversion.py` — pandas 2.x + pyarrow 호환성 수정 (4건)

## AC 충족 현황
- AC-1: ✅ AutoRAGAdapter 클래스 존재, 생성자 (storage_adapter, default_bucket), 3개 메서드, _handle_error, re-export, QACreationConfig, DI 배선
- AC-2: ✅ testcases_to_parquet — TestCase→DataFrame→Parquet→S3 업로드, 컬럼 매핑 (qid, query, retrieval_gt 2D, generation_gt list)
- AC-3: ✅ parquet_to_testcases — S3 다운로드→DataFrame→TestCase, retrieval_gt 2D→1D, generation_gt 첫 요소, 비-UUID qid 처리, 라운드트립 검증
- AC-4: ✅ create_qa_data — Parser→Chunker 파이프라인, YAML config 경로 전달, 예외 변환, S3 업로드
- AC-5: ✅ _handle_error — DataGenerationError(AUTORAG_{OPERATION}_FAILED), original_error + details
- AC-6: ✅ qa.parquet 컬럼 스키마 호환성 검증 통과, AutoRAG 비-UUID qid 파싱 가능

## 특이사항 / 결정사항
1. pandas 2.x + pyarrow: Parquet 읽기 시 numpy array 반환 → `_to_python_list()` 헬퍼로 Python native list 변환
2. AutoRAG lazy import: try/except ImportError로 모듈 레벨 lazy import (테스트 환경에 autorag 미설치)
3. `from __future__ import annotations` 추가 (타입 힌트 forward reference)
4. numpy import: `_to_python_list`에서 numpy.ndarray 타입 검사용 (pandas 필수 의존성)

## lifespan 통합 확인 (AI-P3)
- 해당 없음: AutoRAGAdapter는 @lru_cache 싱글톤, lifespan 미관련

## 리더 Spot Check
- 린트: All checks passed
- 인수 테스트: 85/85 PASS
- 단위 테스트: 46/46 PASS
- 아키텍처 격리: modules/, app/에서 autorag/pandas import 없음
- 스토리 Status: review
- Task 체크박스: 15/15 [x]
- **판정: 통과**
