# Architecture Validation Report

## 검증 개요
- 검증 일시: 2026-02-27
- 검증 대상: architecture.md
- 기준 문서: prd.md, technical-research-report.md

---

## 1. Technical Success 달성 가능성 [최우선]

### Overall Verdict: WARNING

| NFR ID | 목표값 | 아키텍처 대응 | 판정 | 근거/리스크 |
|--------|--------|-------------|------|------------|
| NFR-P01 | 합성데이터 생성 300ms/건 이하 (LLM API 호출 제외) | AutoRAG 배치 처리 + Celery 비동기 | 조건부 달성 | AutoRAG의 4단계 파이프라인(파싱→청킹→QA생성→매핑)에서 LLM 호출을 제외한 순수 시스템 처리(Parquet I/O, 스키마 변환, 검증)가 300ms 이내인지는 AutoRAG 내부 오버헤드에 의존. 특히 Parquet 파일을 S3에 업로드/다운로드하는 시간이 네트워크 조건에 따라 변동. 아키텍처에서 이 지표를 측정하는 계측 포인트(instrumentation)가 명시되지 않았음 |
| NFR-P02 | 합성데이터 검증 정확도 F1 >= 0.9 | RAGAS 기반 검증 + 자체 품질 필터링 | 리스크 있음 | RAGAS를 검증 도구로 활용하는 것은 적절하나, F1 >= 0.9는 "전문가 수동 검증 대비"의 정확도이므로 RAGAS 메트릭 점수 자체가 아니라 별도의 벤치마크/비교 실험이 필요. 아키텍처에서 이 벤치마크 수행 방법이 정의되지 않음. "성능 미달 시 검증 프롬프트 튜닝"이라는 전략만으로는 달성 보장이 어려움 |
| NFR-P03 | 테스트 처리 300ms/건 이하 (LLM API 호출 제외) | RAGAS 비동기 ascore() + Celery 배치 | 조건부 달성 | RAGAS의 ascore() 메서드가 내부적으로 LLM을 호출하므로, LLM 호출을 제외한 "시스템 처리 시간"을 분리 측정하는 로직이 필요. 아키텍처에서 LLM 호출 시간과 시스템 처리 시간을 분리하는 계측 방법이 구체적으로 정의되지 않음. 단, RAGAS evaluate() 자체의 데이터 변환 오버헤드(SingleTurnSample 변환 등)는 300ms 이내로 충분히 가능 |
| NFR-P04 | 테스트 정확도 Loss <= 0.1 | RAGAS 표준 메트릭 + 자체 구현(F1, NDCG) | 조건부 달성 | RAGAS 메트릭은 업계 표준으로 검증되어 있으나, "전문가 대비 오류율"은 도메인/데이터셋에 따라 다름. RAGAS 자체의 평가 품질이 LLM 모델 성능에 의존하므로, 사용하는 LLM 모델에 따라 결과가 달라질 수 있음. 자체 구현하는 NDCG/F1은 결정적(deterministic) 계산이므로 Loss가 낮을 것으로 예상 |
| NFR-P05 | 최적화 3분/Trial 이하 | AutoRAG Greedy 알고리즘 + GPU Worker 전용 큐 | 달성 가능 | AutoRAG의 Greedy 알고리즘은 노드별 순차 최적화이므로 단일 Trial은 해당 노드의 모듈 1개를 평가하는 것. 리서치 보고서에서도 AutoRAG이 이를 네이티브로 지원한다고 확인. GPU 전용 큐로 리소스 보장이 설계됨. 다만, Trial 내에서 LLM API 호출이 포함되면 외부 API 응답 지연이 영향을 줄 수 있음 |
| NFR-P06 | 최적화 개선도 5% 이상 | AutoRAG 네이티브 최적화 | 달성 가능 | AutoRAG의 Greedy 알고리즘이 8개 노드에 걸쳐 최적 조합을 탐색하므로, 기본 설정 대비 5% 개선은 합리적인 목표. 아키텍처에서 "개선율 미달 시 탐색 범위 확장 또는 사용자에게 리포트"라는 폴백 전략도 명시됨. 다만, 이미 최적화된 파이프라인에서는 5% 개선이 어려울 수 있으며, 이는 아키텍처의 문제가 아닌 도메인 특성 |

### 상세 분석

#### NFR-P01: 합성데이터 생성 속도

아키텍처에서 M1 모듈은 `modules/m1/generator.py`가 `AutoRAGAdapter`를 통해 Data Creation 파이프라인을 호출하고, 결과를 `core/schemas/test_case.py`의 내부 스키마로 변환합니다. LLM API 호출을 제외한 시스템 처리 시간에는 다음이 포함됩니다:

1. Parquet 파일 읽기/쓰기 (S3 I/O)
2. AutoRAG 내부 데이터 변환
3. Pydantic 스키마 검증
4. DB 메타데이터 저장

이 중 S3 I/O가 가장 큰 변수입니다. 아키텍처는 LLM 비용 추적(`LLMCostTracker`)은 설계했지만, 시스템 처리 시간을 LLM 호출 시간과 분리하여 측정하는 계측 포인트는 명시하지 않았습니다. 이는 NFR 검증 시 필요한 요소입니다.

#### NFR-P02: 합성데이터 검증 정확도

아키텍처는 `modules/m1/validator.py`가 `RAGASAdapter`를 통해 품질을 검증하도록 설계했습니다. 그러나 PRD의 "전문가 수동 검증 대비 F1 >= 0.9"는 다음을 전제합니다:

- 전문가가 수동으로 PASSED/FAILED를 판정한 골드 스탠다드 데이터셋이 존재
- 시스템의 자동 검증(RAGAS) 결과와 골드 스탠다드를 비교하여 F1 계산

아키텍처에는 이 골드 스탠다드 데이터셋의 관리나 벤치마크 파이프라인이 포함되어 있지 않습니다. 이는 구현 단계에서 보완해야 할 사항이지 아키텍처 수준의 결함은 아니지만, 달성 확신을 주기에는 불충분합니다.

#### NFR-P03, NFR-P04: 테스트 처리 속도 및 정확도

RAGAS의 `ascore()` 비동기 메서드 활용과 Celery 배치 처리 설계는 적절합니다. 다만 NFR-P01과 동일하게, LLM 호출 시간과 시스템 처리 시간의 분리 측정 방법이 구체적이지 않습니다.

NFR-P04의 Loss <= 0.1 역시 NFR-P02와 동일한 문제로, 전문가 대비 벤치마크가 필요합니다. RAGAS 자체는 업계에서 검증된 메트릭이므로, 적절한 LLM 모델을 사용하면 조건부로 달성 가능하다고 판단합니다.

---

## 2. PRD FR 정합성

### Overall: 40/40 매핑 완료

아키텍처는 Requirements Coverage 섹션에서 PRD의 40개 FR 전체를 아키텍처 구성요소에 매핑했습니다. P0 33개, P1 7개 모두 해당 구성요소가 지정되어 있습니다.

#### Critical (P0 누락)

없음 — P0 33개 FR이 모두 아키텍처 구성요소에 매핑되어 있습니다.

#### Warning (P1 누락 또는 불완전 매핑)

1. **FR-M1-002 (P0) — TestType 스키마 불일치 (Critical)**

   PRD의 FR-M1-002는 "Testing, Training, Security" 3가지 테스트 타입을 정의합니다. 그런데 아키텍처의 `core/schemas/test_case.py`에서 `TestType` enum은 다음과 같이 정의되어 있습니다:

   ```python
   class TestType(str, Enum):
       FUNCTIONAL = "functional"
       SECURITY = "security"
       RED_TEAM = "red_team"
   ```

   - PRD의 "Testing" → 아키텍처의 "FUNCTIONAL"로 변경됨 (이름만 다를 수 있으나, SRS 매핑이 M1-002이므로 원래 명칭 유지가 바람직)
   - PRD의 **"Training" 타입이 누락**됨 — Training(학습 데이터) 타입은 아키텍처에서 대응하는 enum 값이 없습니다
   - PRD에 없는 "RED_TEAM"이 추가됨

   이는 **Critical 수준의 불일치**입니다. PRD AC에서 "3가지 타입 중 하나 이상을 선택할 수 있다"고 명시했는데, 아키텍처가 이를 충실히 반영하지 않았습니다.

2. **FR-M3-010 (P0) — IOptimizeToSynth 인터페이스 범위 불명확**

   PRD에서 M3-010은 P0로 분류되어 있으며, AC4에서 "(P1) 전달된 피드백이 M1의 추가 테스트케이스 생성(FR-M1-010)을 자동 트리거한다"고 명시합니다. 즉, M3-010 자체(피드백 데이터 전달)는 P0이고, 자동 트리거만 P1입니다.

   아키텍처에서는 API-003 엔드포인트와 `OptimizationResult.weak_points` 스키마로 이를 매핑했지만, MVP 범위에서 "약점 영역 추출 + API 전달"까지만 구현하고 "자동 트리거"는 Post-MVP라는 구분이 ADR-004에서 간접적으로만 언급됩니다. 매핑 자체는 존재하므로 Warning 수준입니다.

3. **FR-M2-009 (P0) — 대시보드 상세 미흡**

   PRD의 AC4는 "결과를 CSV, JSON 형식으로 다운로드할 수 있다"를 요구합니다. 아키텍처에서 Streamlit 페이지(`frontend/pages/3_test_evaluation.py`)와 Plotly를 매핑했지만, 다운로드 기능의 구현 위치(프론트엔드 vs 백엔드 API)가 명시되지 않았습니다. Streamlit의 `st.download_button`으로 구현 가능하므로 기술적 장애는 없으나, 아키텍처에 명시적 언급이 없는 것은 경미한 누락입니다.

4. **FR-M1-001 (P0) — 템플릿 저장소 위치 불일치**

   아키텍처 Requirements Coverage에서 FR-M1-001의 구성요소를 `modules/m1/templates.py + DB templates`로 매핑했으나, PostgreSQL 테이블 설계에는 `templates` 테이블이 포함되어 있지 않습니다. DB 테이블 설계와 FR 매핑 사이에 소규모 불일치가 있습니다.

---

## 3. 레이어 규칙 및 모듈 격리

### Overall: PASS

아키텍처는 레이어 규칙과 모듈 격리에 대해 명확하고 일관된 설계를 제시합니다.

#### 의존성 방향 규칙

아키텍처 문서의 "Architectural Boundaries" 섹션에서 다음 규칙을 명시합니다:

```
app/ (API Layer) → modules/ (Business Logic) → core/ (Shared Layer)
```

- `app/`은 `modules/`와 `core/`에 의존
- `modules/`는 `core/`에만 의존 (다른 모듈에 직접 의존 금지)
- `core/`는 외부 라이브러리에 의존 (adapters/ 통해서만)

이 규칙은 디렉토리 구조와 코드 예시에서 일관되게 적용되어 있습니다.

#### 외부 라이브러리 격리

ADR-005에서 Adapter 패턴을 통한 격리가 명확히 정의되어 있습니다:

- `core/adapters/autorag_adapter.py` — AutoRAG 격리
- `core/adapters/ragas_adapter.py` — RAGAS 격리
- `core/adapters/promptfoo_adapter.py` — Promptfoo 격리
- `core/adapters/storage_adapter.py` — S3/MinIO 격리

각 어댑터의 핵심 메서드와 데이터 변환 흐름이 구체적으로 정의되어 있어, 비즈니스 로직이 외부 라이브러리에 직접 의존하지 않는 구조입니다.

#### 모듈 간 직접 import 금지

`modules/m1/`에서 `modules/m2/`를 직접 import하지 않고, `core/`를 통해서만 데이터를 교환하는 규칙이 명시되어 있으며, 데이터 교환 흐름도에서 이를 확인할 수 있습니다.

#### Celery Task에서 비즈니스 로직 분리

ADR-006과 "Task Boundary" 규칙에서 "Celery 작업 함수(`core/tasks/`)는 Service를 호출만 하고, 비즈니스 로직을 직접 포함하지 않음"이 명시되어 있습니다. 코드 예시에서도 `run_m1_generation` 태스크가 `m1_service.generate()`를 호출하는 패턴을 따릅니다.

#### 경미한 관찰 사항

- `core/tasks/`에 Celery 작업이 있고, `core/adapters/`에 외부 라이브러리 어댑터가 있습니다. `core/` 내에서 tasks가 adapters를 직접 호출하는지, 아니면 modules의 service를 통해 간접 호출하는지에 대한 명시적 규칙이 있으면 좋겠으나, 코드 예시에서 tasks → service → adapter 순서를 일관되게 보여주고 있어 실질적 문제는 없습니다.

---

## 4. 기술적 실현 가능성

### Overall: PASS (경미한 Warning 포함)

#### ADR-001: 모듈러 모놀리스

**판정: 실현 가능**

3개 모듈이 동일 데이터 모델을 공유하고 팀 규모가 작으므로, 모듈러 모놀리스는 적절한 선택입니다. 리서치 보고서에서 FastAPI + Streamlit 별도 프로세스 패턴이 "업계 표준 패턴으로 다수의 프로덕션 사례 존재"라고 평가한 것과 일치합니다.

#### ADR-002: 데이터 아키텍처

**판정: 실현 가능 (Warning 1건)**

Pydantic v2 내부 스키마 설계는 SRS 3.1~3.3의 인터페이스 스키마를 충실히 반영합니다. PostgreSQL + S3 분리 저장 전략은 리서치 보고서에서 "MLflow (PostgreSQL + MinIO) 패턴으로 검증된 아키텍처"로 평가한 것과 일치합니다.

**Warning**: 앞서 지적한 대로, `TestType` enum이 PRD와 불일치합니다. 이는 데이터 아키텍처의 핵심 스키마 문제이므로 수정이 필요합니다.

#### ADR-003: 모듈 간 통신 패턴

**판정: 실현 가능**

동기 함수 호출 + Celery 비동기 작업의 혼합 패턴은 합리적입니다. Streamlit → FastAPI HTTP 통신만 외부 통신이고, FastAPI 내부에서는 함수 호출로 처리하는 것은 모듈러 모놀리스에 적합합니다.

#### ADR-004: 파이프라인 오케스트레이션

**판정: 실현 가능**

Celery Canvas의 chain을 활용한 M1→M2→M3 순차 실행은 리서치 보고서에서 "Celery + Redis + FastAPI는 2025-2026년 기준 가장 검증된 Python 비동기 처리 스택"으로 평가한 것과 일치합니다. Post-MVP의 피드백 루프 종료 조건(최대 3회, 개선율 1% 미만, 비용 상한)이 명시된 것도 적절합니다.

#### ADR-005: 외부 라이브러리 격리 전략

**판정: 실현 가능**

리서치 보고서의 권고사항 1번("중앙 데이터 모델을 정의하고 각 라이브러리와의 변환 어댑터를 아키텍처 핵심 요소로 설계할 것")을 충실히 반영했습니다.

각 어댑터의 변환 방향이 명확합니다:
- `AutoRAGAdapter`: 내부 스키마 ↔ Parquet
- `RAGASAdapter`: 내부 스키마 ↔ SingleTurnSample/EvaluationDataset
- `PromptfooAdapter`: 내부 스키마 ↔ YAML/JSON

리서치 보고서에서 지적한 "AutoRAG(Parquet), RAGAS(자체 Dataset), Promptfoo(YAML) 간 형식이 다르므로 중앙 데이터 모델을 정의하고 어댑터를 설계해야 한다"는 리스크에 적절히 대응하고 있습니다.

#### ADR-006: 비동기 작업 관리

**판정: 실현 가능**

큐 분리 전략(default, generation, evaluation, optimization)은 리서치 보고서의 "GPU/CPU 작업별 별도 큐로 Worker를 수평 확장 가능"이라는 요구사항과 일치합니다. 작업 직렬화 전략(파일 경로만 전달, 대용량 데이터 직접 전달 금지)은 리서치 보고서의 "Parquet 파일 경로를 전달하고 실제 데이터는 공유 스토리지에서 읽는 패턴"과 일치합니다.

#### ADR-007: Promptfoo Node.js 통합

**판정: 실현 가능**

리서치 보고서의 권고사항 4번("Python에서 Promptfoo를 안정적으로 호출하기 위한 CLI 래퍼 클래스를 설계하고, 에러 핸들링/타임아웃/결과 파싱을 표준화")을 충실히 반영했습니다.

CLI 래퍼의 구현 코드가 구체적이며, 다음 요소를 포함합니다:
- `asyncio.create_subprocess_exec`로 비동기 실행
- `asyncio.wait_for`로 타임아웃 처리
- 프로세스 종료 코드 검사 및 에러 변환
- JSON 출력 파싱 및 `SecurityFinding` 변환
- Docker multi-stage build로 Node.js 런타임 포함

리서치 보고서에서 "Promptfoo는 TypeScript/Node.js 기반이므로 Subprocess 또는 CLI 래퍼 방식으로 통합해야 함"이라고 한 것과 정확히 일치합니다.

**경미한 관찰**: Promptfoo의 `--output json` 플래그가 `redteam run` 서브커맨드에서 지원되는지 확인이 필요합니다. Promptfoo 문서에서 `eval` 커맨드의 `--output` 옵션과 `redteam run`의 출력 형식이 다를 수 있습니다. 구현 시 실제 CLI 출력 형식을 검증해야 합니다.

#### ADR-008: 에러 처리 및 로깅

**판정: 실현 가능**

도메인별 예외 계층이 체계적이며, HTTP 에러 코드 매핑과 structlog 기반 JSON 로깅이 적절합니다. LLM 비용 추적 미들웨어는 리서치 보고서의 권고사항 5번("API 호출 추적 미들웨어를 초기 단계부터 구축")을 반영했습니다.

#### ADR-009: 보안 아키텍처

**판정: 실현 가능**

Pydantic Settings + `SecretStr`로 API 키를 관리하고, CORS 화이트리스트로 Streamlit만 허용하는 설계는 PRD 보안 요구사항과 일치합니다. RED팀 테스트 격리 전략(별도 큐, 프로덕션 경고)도 적절합니다.

#### 리서치 보고서 리스크 대응 검증

| 리서치 보고서 리스크 | 아키텍처 대응 | 대응 적절성 |
|---------------------|-------------|------------|
| M1-M2-M3 순환 오케스트레이션 복잡도 | ADR-004: Celery Canvas chain + 상태 머신 준비 | 적절 — MVP에서 단순 시작, Post-MVP에서 점진적 확장 |
| 데이터 형식 변환 어댑터 부담 | ADR-005: Adapter 패턴 + 내부 Pydantic 스키마 | 적절 — 리서치 보고서 권고사항 1번 충실 반영 |
| Promptfoo Node.js 의존성 | ADR-007: CLI 래퍼 + Docker multi-stage build | 적절 — 리서치 보고서 권고사항 4번 충실 반영 |
| LLM API 비용 누적 | ADR-008: LLMCostTracker + 비용 상한 + DB 추적 | 적절 — 리서치 보고서 권고사항 5번 충실 반영 |
| AutoRAG API 불안정성 | ADR-005: v0.3.21 고정 + AutoRAGAdapter 래퍼 | 적절 — 리서치 보고서 권고사항 7번 충실 반영 |
| MinIO 유지보수 모드 | boto3만 사용 + StorageAdapter 격리 | 적절 — 리서치 보고서 권고사항 6번 충실 반영 |

---

## 종합 판정

| 검증 영역 | 판정 |
|-----------|------|
| Technical Success | WARNING |
| FR 정합성 | WARNING |
| 레이어 규칙 | PASS |
| 기술적 실현 가능성 | PASS |
| **Overall** | **WARNING** |

### Critical Issues

1. **TestType enum 불일치 (FR-M1-002)**
   - PRD는 "Testing, Training, Security" 3개 타입을 정의
   - 아키텍처는 `FUNCTIONAL, SECURITY, RED_TEAM` 3개 타입을 정의
   - "Training" 타입이 완전히 누락됨
   - "Testing"이 "FUNCTIONAL"로 이름이 변경됨 (SRS와 일관성 없음)
   - "RED_TEAM"이 PRD에 없는 새 타입으로 추가됨
   - **수정 필요**: TestType을 `TESTING, TRAINING, SECURITY`로 변경하거나, PRD와의 매핑 근거를 문서화해야 함. RED_TEAM은 Security의 하위 분류이므로 별도 TestType보다는 내부 구분으로 처리하는 것이 PRD와 일관적

2. **templates 테이블 미정의 (FR-M1-001)**
   - FR-M1-001의 구성요소로 "DB templates"를 명시했으나, PostgreSQL 테이블 설계에 해당 테이블이 없음
   - **수정 필요**: `templates` 테이블을 PostgreSQL 스키마에 추가하거나, 파일 기반 관리라면 그에 맞게 매핑을 수정해야 함

### Non-Blocking Warnings

1. **NFR 성능 계측 미비**: NFR-P01~P04의 "LLM API 호출 시간 제외" 시스템 처리 시간을 분리 측정하는 계측(instrumentation) 방법이 아키텍처에 정의되지 않았습니다. LLMCostTracker는 비용 추적에는 적절하지만, 시간 분리 측정에는 별도의 타이머/계측 유틸리티가 필요합니다.

2. **NFR-P02/P04 벤치마크 방법 미정의**: "전문가 수동 검증 대비" 정확도를 측정하려면 골드 스탠다드 데이터셋과 비교 파이프라인이 필요하나, 아키텍처에 이에 대한 언급이 없습니다. 이는 구현 단계에서 보완 가능하지만, 아키텍처 수준에서 접근 방향을 명시하면 더 좋겠습니다.

3. **CSV/JSON 다운로드 기능 위치 미명시 (FR-M2-009)**: Streamlit `st.download_button`으로 충분히 구현 가능하므로 기술적 장애는 없으나, 아키텍처에서 명시적으로 언급하면 좋겠습니다.

4. **Promptfoo `redteam run --output json` 호환성**: CLI 래퍼 구현에서 `--output json` 플래그를 사용하고 있으나, Promptfoo `redteam run` 서브커맨드에서 이 플래그의 동작이 `eval` 커맨드와 다를 수 있습니다. 구현 시 실제 CLI 출력을 검증해야 합니다.

### 권고사항

1. **TestType enum 수정**: PRD/SRS와 일관되도록 `TESTING, TRAINING, SECURITY`로 변경하세요. RED_TEAM이 필요하다면 별도의 `SubType` 필드나 `SecurityFinding.category`에서 구분하는 것이 바람직합니다.

2. **templates 테이블 추가**: PostgreSQL 스키마에 `templates` 테이블을 추가하거나, 템플릿 관리 방식(DB vs 파일 시스템)을 명확히 하세요.

3. **성능 계측 유틸리티 설계**: NFR 달성 검증을 위해, LLM API 호출 시간과 시스템 처리 시간을 분리 측정하는 타이머/계측 유틸리티를 설계에 추가하세요. `LLMCostTracker` 패턴을 확장하여 `PerformanceTracker`를 만드는 것이 자연스럽습니다.

4. **NFR-P02/P04 벤치마크 접근**: 골드 스탠다드 데이터셋 관리와 벤치마크 실행 방법을 아키텍처에 간략히 기술하세요. 예: `tests/benchmarks/` 디렉토리에 벤치마크 스크립트를 포함하는 방식 등.

---

*검증 완료 — 전반적으로 아키텍처 설계가 PRD 요구사항을 높은 수준으로 커버하고 있으며, 리서치 보고서의 리스크에 체계적으로 대응하고 있습니다. 위에서 식별된 Critical Issues 2건을 수정하면 구현 진입이 가능합니다.*
