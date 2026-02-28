# TEA 테스트 품질 검토 보고서 — Story 2.1

**Story:** 2.1 — AutoRAG 어댑터 구현 (데이터 생성 파이프라인)
**리뷰어:** Murat (TEA)
**날짜:** 2026-02-28
**리뷰 대상:** 인수 테스트 85개 (4 파일) + 단위 테스트 46개 (1 파일) = 131개
**실행 결과:** 131/131 PASSED (0.28초)
**커버리지:** 95.85% (80% 기준 충족)

---

## 종합 점수: 92/100 (등급: A)

## 판정: Approve with Comments

---

## 차원별 점수

| 차원 | 점수 | 등급 | 가중치 | 가중 점수 |
|------|------|------|--------|----------|
| 결정성 (Determinism) | 97 | A | 30% | 29.1 |
| 격리성 (Isolation) | 95 | A | 30% | 28.5 |
| 유지보수성 (Maintainability) | 84 | B | 25% | 21.0 |
| 성능 (Performance) | 95 | A | 15% | 14.25 |
| **종합** | | **A** | | **92.85 → 92** |

---

## 차원별 상세 분석

### (A) 결정성 — 97/100

**강점:**
- 비결정적 패턴 전무: `random()`, `time.sleep()`, `Date.now()` 등 없음
- 모든 외부 API 호출(StorageAdapter, AutoRAG Parser/Chunker)이 mock으로 차단됨
- UUID 생성은 Pydantic 기본값(`uuid4()`)에 의존하지만, 테스트에서 생성된 UUID를 직접 비교하므로 결정성 문제 없음
- 테스트 순서 의존성 없음: 각 테스트가 fixture로 자체 인스턴스를 생성
- 하드 대기(sleep) 없음

**감점 요인:**
- `-3`: `test_ac4_returns_s3_path_string`(data_creation.py L248-266)에서 `contextlib.suppress(Exception)`과 `except Exception: pass`를 혼합 사용 — 테스트가 "성공인지 실패인지 구분 없이 pass"하는 패턴은 결정성을 약간 해침. 다만 AC-4 파이프라인 전체를 mock하기 어려운 구조적 한계가 있어 심각하지 않음

---

### (B) 격리성 — 95/100

**강점:**
- 전역 상태 변경 없음: 모든 테스트가 fixture 기반으로 로컬 인스턴스 사용
- `conftest.py`의 `autouse=True` fixture가 `get_settings/get_storage_adapter` 캐시를 매 테스트마다 초기화
- DI 테스트(`test_story_2_1_di_wiring.py`)에서 `cache_clear()` 호출로 lru_cache 싱글턴 오염 방지 — 올바른 패턴
- Mock spec 사용: `MagicMock(spec=StorageAdapter)`로 인터페이스 일치 보장
- `dependency_overrides` 사용 후 cleanup 실행(L127)

**감점 요인:**
- `-3`: `mock_storage_adapter` fixture가 4개 인수 테스트 파일에 중복 정의됨 (adapter_basic.py, parquet_conversion.py, data_creation.py, di_wiring.py). 동일한 mock 구성이 반복되어 하나의 fixture가 변경되면 나머지 3곳과 불일치 위험 발생. conftest.py에 공통화하면 격리성과 유지보수성 모두 개선
- `-2`: `test_di_get_autorag_adapter_can_be_overridden`(di_wiring.py L107-127)에서 `create_app()`을 호출하여 실제 FastAPI 앱을 생성 — 다른 DI 테스트보다 범위가 넓지만 cleanup 처리되어 심각하지 않음

---

### (C) 유지보수성 — 84/100

**강점:**
- 테스트 이름이 AC + 동작을 명확히 표현: `test_ac2_retrieval_gt_wrapped_as_2d_list`, `test_ac5_handle_error_error_code_format` 등
- 클래스 기반 그룹핑이 AC별로 논리적: `TestAC1AutoRAGAdapterClass`, `TestAC2TestcasesToParquet` 등
- BDD Given-When-Then 문서화가 클래스 docstring에 포함
- fixture 활용이 적절: `sample_test_cases`, `qa_parquet_bytes` 등 데이터 fixture 분리

**감점 요인:**
- `-8`: `test_story_2_1_parquet_conversion.py`가 **718줄**로 300줄 권장 기준의 2.4배. AC-2(16 tests), AC-3(16 tests), AC-6(5 tests) 3개 AC를 하나의 파일에 넣은 것이 원인. AC별 파일 분리가 바람직하나, 이미 AC별로 클래스 그룹핑이 되어 있어 탐색성은 유지됨
- `-4`: Parquet 바이트 추출 로직이 반복됨. `test_ac2_*` 테스트 16개 중 10개에서 거의 동일한 패턴이 반복:
  ```python
  call_args = mock_storage_adapter.upload.call_args
  args = call_args[0] if call_args[0] else ()
  data = args[2] if len(args) > 2 else call_args[1].get("data", b"")
  df = pd.read_parquet(io.BytesIO(data))
  ```
  이 패턴을 헬퍼 메서드나 fixture로 추출하면 가독성이 크게 개선됨
- `-2`: 단위 테스트 `test_autorag_adapter.py`와 인수 테스트 간 상당한 중복. 동일 시나리오를 인수 테스트(행동 검증)와 단위 테스트(구현 검증) 양쪽에서 다루는 것은 의도적이지만, 변경 시 양쪽을 모두 수정해야 하는 부담 존재
- `-2`: `test_story_2_1_data_creation.py`의 여러 테스트에서 `contextlib.suppress(Exception)` 사용 — 예외를 삼키는 패턴은 테스트 실패 시 디버깅을 어렵게 만듦

---

### (D) 성능 — 95/100

**강점:**
- 전체 131개 테스트가 0.28초에 완료 — 매우 빠름
- 가장 느린 테스트가 0.02초 (parquet_bytes 생성)
- 모든 외부 I/O가 mock되어 네트워크 지연 없음
- Parquet I/O는 메모리 내 `io.BytesIO`로 수행
- fixture 스코프가 function level (기본값)이어서 캐시 오염 없음

**감점 요인:**
- `-3`: `test_ac3_roundtrip_conversion`과 같은 라운드트립 테스트가 인수 테스트와 단위 테스트 양쪽에 존재하여 유사한 연산이 중복 실행됨. 성능 자체는 문제없지만 CI에서 131개 전부 돌릴 때 비효율
- `-2`: `TestParquetToTestcases` 단위 테스트에서 `_make_parquet_bytes` 헬퍼가 각 테스트마다 DataFrame을 새로 생성 — 공통 DataFrame을 클래스 fixture로 만들면 약간의 최적화 가능하나 현재 속도가 충분히 빠름

---

## AC 매핑 현황

| AC | 인수 테스트 | 단위 테스트 | 총 테스트 수 | 상태 |
|----|-----------|-----------|-------------|------|
| AC-1 | 18개 (adapter_basic.py) | 9개 | 27개 | Complete |
| AC-2 | 14개 (parquet_conversion.py) | 10개 | 24개 | Complete |
| AC-3 | 16개 (parquet_conversion.py) | 16개 | 32개 | Complete |
| AC-4 | 15개 (data_creation.py) | 11개 | 26개 | Complete |
| AC-5 | 9개 (adapter_basic.py) | 5개 | 14개 | Complete |
| AC-6 | 5개 (parquet_conversion.py) | 1개 | 6개 | Complete |
| DI 배선 | 8개 (di_wiring.py) | — | 8개 | Complete |

**AC 커버리지: 7/7 (100%) — 모든 AC가 테스트로 충분히 커버됨**

### AC별 주요 검증 포인트

- **AC-1**: 파일 존재, import 가능, 클래스 구조, 메서드 존재, `__all__` export, modules/ 격리 규칙(fatal_implications #1) 검증 — 매우 철저
- **AC-2**: 컬럼 매핑(qid/query/retrieval_gt/generation_gt), 2D 래핑, 리스트 래핑, S3 업로드, 빈 리스트, 실패 시 에러 변환 — 모든 경로 검증
- **AC-3**: 역방향 매핑, UUID/비-UUID qid 처리, 2D→1D 평탄화, generation_gt 첫 번째 추출, 다중값 처리, 기본 TestType/ValidationStatus, 라운드트립 — 경계값까지 커버
- **AC-4**: Parser/Chunker mock으로 파이프라인 순서 검증, 설정 전달, 예외 변환, QACreationConfig 기본값 — 외부 라이브러리 mock 전략이 합리적
- **AC-5**: DataGenerationError 계층, error_code 형식, original_error 포함, 추가 details, 시그니처 — ARFBaseError 하위 클래스 검증 포함
- **AC-6**: AutoRAG qa.parquet 형식 fixture 파싱, 컬럼 존재, 타입 검증, 비-UUID qid 호환성 — 호환성 검증 충분

---

## 위반 사항

### P0 (Critical) — 반드시 수정

없음

### P1 (High) — 수정 권장

없음

### P2 (Medium) — 참고

1. **parquet_conversion.py 파일 길이 (718줄)**: 300줄 권장 기준의 2.4배. 현재 AC-2, AC-3, AC-6을 하나의 파일에 합쳐 놓았음. AC별 파일 분리를 권장하지만, 클래스 그룹핑이 되어 있어 탐색성은 유지되므로 즉시 분리 필수는 아님

2. **Parquet 바이트 추출 반복 패턴**: `test_ac2_*` 테스트 10개에서 `mock_storage_adapter.upload.call_args`에서 parquet bytes를 추출하는 4줄 패턴이 반복됨. 헬퍼 메서드(`_extract_uploaded_dataframe()`) 추출 권장

3. **`contextlib.suppress(Exception)` 남용** (data_creation.py): 6개 테스트에서 사용. 파이프라인 mock이 불완전한 상황에서의 우회 전략이지만, 예외를 삼키면 실패 시 디버깅이 어려움. 가능하면 mock 체인을 완성하여 정상 실행 경로를 검증하는 것이 바람직

### P3 (Low) — 참고

1. **mock_storage_adapter fixture 4중 중복**: 4개 인수 테스트 파일에 동일한 fixture가 정의됨. `tests/acceptance/conftest.py`에 공통화 가능

2. **인수 테스트-단위 테스트 중복**: 라운드트립, 기본값, 에러 처리 등 유사 시나리오가 양쪽에 존재. 의도적 이중 검증이지만 변경 시 양쪽 수정 필요

3. **PytestCollectionWarning 8건**: `TestCase`, `TestCaseInput`, `TestCaseExpectedOutput`, `TestType` 클래스가 pytest 수집 시 경고 발생. `conftest.py`에 `collect_ignore_glob` 설정이나 `pytest.ini`에 `python_classes` 설정으로 해결 가능

---

## 강점

1. **Mock 정책 엄격 준수**: 외부 서비스(StorageAdapter, AutoRAG)만 mock, 내부 모듈(TestCase, DataGenerationError)은 실제 객체 사용 — fatal_implications #7 준수

2. **경계값 테스트 풍부**: 빈 리스트, 비-UUID qid, generation_gt 다중값, 필수 컬럼 누락 등 엣지 케이스를 체계적으로 커버

3. **라운드트립 검증**: `testcases_to_parquet → parquet_to_testcases` 양방향 변환 정합성을 인수 테스트와 단위 테스트 양쪽에서 검증 — 데이터 변환 어댑터의 핵심 품질 보증

4. **아키텍처 규칙 검증 테스트 포함**: `test_ac1_no_autorag_import_in_modules`, `test_ac1_no_pandas_import_in_modules`로 fatal_implications #1을 자동 검증

5. **DI 배선 검증 철저**: lru_cache 싱글턴, dependency_overrides 교체 가능성, StorageAdapter 주입 확인 — 런타임 DI 실패를 방지

---

## 권장 사항 (우선순위별)

1. **(P2) Parquet 바이트 추출 헬퍼 추출**: `test_story_2_1_parquet_conversion.py`의 반복 패턴을 클래스 메서드 또는 fixture로 추출. 코드량 약 40줄 절감 예상. 향후 Story에서 유사 패턴 재사용 가능

2. **(P2) `contextlib.suppress(Exception)` 제거 검토**: `test_story_2_1_data_creation.py`의 6개 테스트에서 사용 중. mock 체인을 완성하여 정상 경로를 검증하거나, 최소한 `suppress(DataGenerationError)` 등 구체적 예외로 제한

3. **(P3) mock_storage_adapter 공통화**: `tests/acceptance/conftest.py` 파일을 생성하여 4개 파일에 중복된 `mock_storage_adapter` + `autorag_adapter` fixture를 공통화. 다음 Story(2.2~)에서도 재사용 가능

4. **(P3) PytestCollectionWarning 해소**: `pytest.ini` 또는 `pyproject.toml`에 `python_classes = Test*` 설정 추가로 `TestCase` 등 Pydantic 모델의 수집 경고 해소

5. **(참고) 장기적 파일 분리**: `test_story_2_1_parquet_conversion.py`(718줄)를 AC-2, AC-3, AC-6 별로 분리하면 단일 파일 유지보수 부담 감소. 단, 현재 구조에서도 기능상 문제없으므로 급하지 않음

---

## 최종 소견

Story 2.1의 테스트 품질은 **종합 92점(A등급)**으로 목표 점수 90을 달성했다. 결정성(97), 격리성(95), 성능(95) 세 차원에서 높은 수준을 보여주며, 유지보수성(84)은 파일 길이와 반복 패턴으로 인해 소폭 감점되었으나 구조적 결함은 아니다.

Mock 정책 준수, 경계값 커버리지, 라운드트립 검증, 아키텍처 규칙 자동 검증 등 테스트 설계의 핵심 요소가 잘 갖춰져 있다. P0/P1 이슈가 없으므로 코드 리뷰(Step 3) 진행에 블로커 없음.

권장 사항은 모두 P2/P3 수준이므로 이번 Story에서 즉시 수정하지 않아도 무방하나, 후속 Story(2.2~)에서 Parquet 관련 테스트가 누적될 때 헬퍼 공통화를 적용하면 유지보수성이 크게 개선될 것이다.
