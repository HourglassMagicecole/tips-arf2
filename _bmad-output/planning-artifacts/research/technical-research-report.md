# 기술 리서치 보고서: AI Agent 신뢰성 평가 프레임워크

## 작성일: 2026-02-27

## 요약 (Executive Summary)

SRS v2에 명시된 AI Agent 신뢰성 평가 프레임워크의 핵심 기술 스택(AutoRAG, RAGAS, Promptfoo)을 조사한 결과, **기술적 실현 가능성은 높은 수준으로 평가**된다. AutoRAG(v0.3.21)은 SRS의 8개 노드 파이프라인 최적화와 합성 데이터 생성을 네이티브로 지원하며, RAGAS(v0.4.3)는 요구된 6개 평가 메트릭 중 대부분을 제공한다. Promptfoo(v0.120.x)는 SRS에서 요구하는 6개 보안 테스트 카테고리를 모두 커버한다. 다만, AutoRAG의 상대적으로 작은 커뮤니티 규모(GitHub ~4.3k stars)와 빠른 API 변경 주기, Promptfoo의 Node.js 기반 아키텍처로 인한 Python 통합 복잡성, 그리고 M1-M2-M3 순환 피드백 루프의 오케스트레이션 복잡도가 주요 리스크로 식별되었다.

---

## 1. AutoRAG

### 1.1 현재 상태

| 항목 | 내용 |
|------|------|
| **최신 버전** | 0.3.21 (2025-11-14 릴리스) |
| **라이선스** | Apache License 2.0 |
| **Python 요구사항** | Python >= 3.10 (3.10, 3.11, 3.12 지원) |
| **GitHub** | Marker-Inc-Korea/AutoRAG (~4.3k stars, 2025-12-23 마지막 업데이트) |
| **커뮤니티** | Discord 커뮤니티 운영, 오픈소스 기여 활성 |
| **설치** | `pip install AutoRAG` (옵션: `[gpu]`, `[parse]`, `[all]`, `[ko]`, `[ja]`) |

AutoRAG은 한국 Marker-Inc-Korea에서 개발한 오픈소스 RAG 파이프라인 최적화 프레임워크로, AutoML 방식으로 최적의 RAG 파이프라인을 자동 탐색한다. 0.3.x 시리즈가 현재 안정 버전이며, 활발하게 개발이 진행 중이다.

### 1.2 SRS 요구사항 적합성

#### M1 합성데이터 생성 모듈 (Data Creation)

| SRS 요구사항 | 지원 여부 | 비고 |
|-------------|----------|------|
| LLM 기반 QA 데이터 자동 생성 | **지원** | 4단계 파이프라인: 파싱 → 청킹 → QA 생성 → QA-Corpus 매핑 |
| 입력 형식 (Raw 문서, PDF) | **지원** | LangChain PDF 파서 등 다양한 파서 지원, 결과는 Parquet 파일 |
| 출력 형식 (QA 데이터셋) | **지원** | Parquet 형식의 QA 데이터셋 (question, answer, context) |
| 품질 필터링 | **지원** | LLM 기반 응답 불가 질문 필터링, 품질 검증 |
| Python 라이브러리 직접 호출 | **지원** | Parser, Chunker 등 Python 클래스 직접 호출 가능 |

**Data Creation 프로세스 상세:**
1. **Parsing**: raw 문서를 `raw.parquet`로 변환
2. **Chunking**: 다양한 청킹 전략으로 `corpus.parquet` 생성 (복수 전략 동시 평가 가능)
3. **QA Generation**: LLM이 텍스트 청크 샘플링 → 질문/답변 생성 → 필터링
4. **QA-Corpus Mapping**: 여러 청킹 전략에 대해 QA 데이터셋을 재매핑 (`update_corpus()`)

#### M3 LLM/RAG 최적화 모듈 (Pipeline Optimization)

| SRS 요구사항 (8개 노드) | AutoRAG 노드 | 지원 모듈 |
|------------------------|------------|-----------|
| 질의 확장 (Query Expansion) | Query Expansion | Query Decompose, HyDE, Multi Query Expansion, pass_query_expansion |
| 검색 (Retrieval) | Retrieval | BM25, Vectordb, Hybrid-rrf, Hybrid-cc (v0.3.17부터 lexical/semantic/hybrid 3분류) |
| 패시지 증강 (Passage Augmentation) | Passage Augmenter | Prev Next Augmenter |
| 패시지 재정렬 (Passage Reranking) | Passage Reranker | UPR, TART, MonoT5, Ko-reranker, Cohere, RankGPT, Jina, Colbert, SentenceTransformer, FlagEmbedding, FlashRank 등 16종 |
| 패시지 필터링 (Passage Filter) | Passage Filter | Similarity Threshold/Percentile Cutoff, Recency Filter, Threshold/Percentile Cutoff |
| 패시지 압축 (Passage Compression) | Passage Compressor | Tree Summarize, Refine, Long LLM Lingua |
| 프롬프트 (Prompt Maker) | Prompt Maker | F-String, Chat F-String, Long Context Reorder, Window Replacement |
| 생성기 (Generator) | Generator | Llama Index LLM, vLLM, OpenAI LLM, vLLM API |

**SRS가 요구하는 8개 노드를 모두 네이티브로 지원한다.**

#### YAML 설정 파일 형식

AutoRAG은 YAML 기반 설정을 지원한다:
- `node_lines` → `nodes` → `strategy` + `modules` 계층 구조
- `strategy`: 평가 메트릭(bleu, meteor, rouge, sem_score), 속도 임계값 설정
- `modules`: 모듈별 하이퍼파라미터 (리스트로 조합 자동 생성)
- 환경 변수 참조: `${VARIABLE_NAME}` 구문 지원
- 사전 제작 설정 파일 제공 (starter 용도)

#### 최적화 알고리즘

AutoRAG은 **Greedy 알고리즘**을 사용하여 최적 파이프라인을 탐색한다. 각 노드별로 최적의 모듈과 하이퍼파라미터를 선택하며, 메트릭(정확도, 관련성, 사실 정확성)을 기준으로 평가한다.

### 1.3 통합 시 주의사항

1. **Parquet 파일 의존성**: 모든 중간 산출물이 Parquet 형식으로 저장됨. FastAPI 서비스에서 Parquet 파일 I/O 관리가 필요하며, MinIO/S3와의 연동 레이어를 별도로 구현해야 함
2. **LLM API 키 관리**: QA 생성과 일부 모듈(RankGPT, LLM 기반 압축 등)이 외부 LLM API를 호출하므로, API 키 관리 및 비용 통제 필요
3. **장기 실행 작업**: 파이프라인 최적화는 수십 분~수 시간 소요될 수 있어 Celery 비동기 처리 필수
4. **메모리 사용량**: 대규모 문서셋 처리 시 상당한 메모리 필요. Worker 리소스 설정 주의
5. **한국어 지원**: `[ko]` 옵션으로 한국어 특화 설치 가능 (Ko-reranker 등)
6. **버전 호환성**: 0.3.x 시리즈 내에서도 API 변경이 발생하므로 버전 고정(pinning) 권장

### 1.4 리스크 및 대안

**리스크:**
- **커뮤니티 규모**: ~4.3k GitHub stars로 대형 프로젝트 대비 작은 편. 이슈 대응 속도가 느릴 수 있음
- **API 안정성**: 0.x 버전대로 아직 1.0 안정 릴리스 전. Breaking change 가능성
- **한정된 생성기 옵션**: OpenAI, vLLM, LlamaIndex LLM으로 한정. Anthropic Claude 등 직접 지원 없음 (LlamaIndex를 통한 간접 지원은 가능)

**대안 후보:**
- **LlamaIndex + 자체 최적화 로직**: 더 큰 커뮤니티(30k+ stars)와 안정적 API를 가지지만, AutoML 방식 자동 최적화 기능을 직접 구현해야 함
- **LangChain + LangSmith**: 유사한 파이프라인 구축 가능하나, 자동 최적화는 미지원
- **결론**: SRS 요구사항(자동 최적화)에 가장 적합한 것은 AutoRAG이며, 대안 전환 시 핵심 기능을 자체 구현해야 하는 부담이 큼

---

## 2. RAGAS

### 2.1 현재 상태

| 항목 | 내용 |
|------|------|
| **최신 버전** | 0.4.3 (2026-01-13 릴리스) |
| **라이선스** | Apache License |
| **Python 요구사항** | Python >= 3.9 |
| **GitHub** | explodinggradients/ragas (~12k stars) |
| **커뮤니티** | Discord 커뮤니티, OpenAI DevDay 소개, 매우 활발 |
| **설치** | `pip install ragas` |

RAGAS는 RAG 및 LLM 애플리케이션 평가를 위한 사실상의 표준 프레임워크로, 대규모 커뮤니티와 활발한 개발이 이루어지고 있다. v0.4.x에서 대폭 개선된 API를 제공한다.

### 2.2 SRS 요구사항 적합성

#### M2 테스트 자동화 모듈 - RAG 품질 평가 메트릭

| SRS 요구 메트릭 | RAGAS 지원 | 비고 |
|----------------|----------|------|
| Context Precision | **지원** | 검색된 컨텍스트 중 실제 관련 있는 비율 평가 |
| Context Recall | **지원** | 관련 컨텍스트를 얼마나 잘 찾아왔는지 평가 |
| Context F1 | **부분 지원** | 직접 "F1"이라는 이름의 메트릭은 없으나, Precision과 Recall로 계산 가능 |
| NDCG | **미지원** | RAGAS에 내장되지 않음. 별도 구현 필요 |
| Answer Relevancy | **지원** | "Response Relevancy"라는 이름으로 제공 |
| Faithfulness | **지원** | 생성 답변의 컨텍스트 대비 사실 일관성 평가 |

**추가 지원 메트릭:** Context Entities Recall, Noise Sensitivity, Factual Correctness

#### M1 합성데이터 검증 (Validation)

| SRS 요구사항 | 지원 여부 | 비고 |
|-------------|----------|------|
| 합성 테스트셋 생성 | **지원** | Knowledge Graph 기반 2단계 파이프라인 (변환 → 합성) |
| 질문 유형 분포 제어 | **지원** | simple, multi_context, reasoning 비율 설정 가능 |
| 품질 필터링 | **지원** | 난이도 기반 진화 단계 필터링, DataFrame 기반 수동 검수 가능 |
| 데이터 검증 | **지원** | 생성된 데이터에 대해 RAGAS 메트릭 자체를 검증 도구로 활용 가능 |

#### 프로그래밍 방식 사용 (FastAPI 통합)

RAGAS는 Python 네이티브 라이브러리로, `evaluate()` 함수를 FastAPI 엔드포인트에서 직접 호출할 수 있다:
- `SingleTurnSample`, `EvaluationDataset`으로 데이터 구조화
- 비동기 `ascore()` 메서드 지원으로 FastAPI async 엔드포인트와 호환
- 커스텀 메트릭 정의 가능 (`DiscreteMetric` 등)
- MLflow 등 실험 추적 도구와 통합 가능

### 2.3 통합 시 주의사항

1. **LLM 의존성**: 대부분의 메트릭이 평가 시 LLM을 호출하므로, 평가 자체에 LLM API 비용 발생. 대량 평가 시 비용 통제 필요
2. **비동기 처리**: `evaluate()` 함수는 동기 방식이 기본. 대량 평가 시 Celery 작업으로 위임하여 FastAPI 응답 블로킹 방지
3. **버전 마이그레이션**: v0.1.x → v0.2.x → v0.4.x로 API가 크게 변경됨. 온라인 자료 중 구버전 코드가 많으므로 공식 문서 기준으로 구현
4. **데이터셋 형식**: RAGAS는 자체 데이터셋 형식을 사용. AutoRAG의 Parquet 출력을 RAGAS 형식으로 변환하는 어댑터 필요
5. **NDCG 부재**: SRS에서 요구하는 NDCG 메트릭을 RAGAS가 제공하지 않으므로, `sklearn.metrics.ndcg_score` 등으로 별도 구현 필요
6. **Context F1 계산**: Precision과 Recall 결과를 조합하여 F1을 계산하는 유틸리티 함수를 직접 구현해야 함

### 2.4 리스크 및 대안

**리스크:**
- **평가 비용**: 메트릭당 LLM 호출이 발생하여 대량 평가 시 비용이 빠르게 증가
- **평가 일관성**: LLM 기반 평가 특성상 동일 입력에도 결과가 약간 달라질 수 있음
- **NDCG 미지원**: 정보 검색의 핵심 메트릭인 NDCG를 네이티브로 지원하지 않음

**대안 후보:**
- **DeepEval**: RAGAS 호환 메트릭을 포함하며 추가 메트릭도 제공. 단, 커뮤니티 규모가 RAGAS보다 작음
- **직접 구현**: NDCG, F1 등 부족한 메트릭만 직접 구현하고 RAGAS를 메인으로 사용하는 것이 가장 현실적
- **결론**: RAGAS를 메인으로 사용하되, NDCG와 F1은 별도 구현하는 하이브리드 접근이 적합

---

## 3. Promptfoo

### 3.1 현재 상태

| 항목 | 내용 |
|------|------|
| **최신 버전** | 0.120.25 (2026-02 기준, npm) |
| **라이선스** | MIT License |
| **런타임** | Node.js (TypeScript 기반) |
| **Python 지원** | Python Provider/Assertion 지원 (subprocess 방식) |
| **GitHub** | promptfoo/promptfoo (활발한 개발, Shopify/Discord/Microsoft 채택) |
| **설치** | `npm install -g promptfoo` 또는 `pip install promptfoo` 또는 `brew install promptfoo` |

Promptfoo는 LLM 평가 및 Red Team 테스트를 위한 CLI/라이브러리로, 업계 표준 도구로 자리잡고 있다. MIT 라이선스로 상업적 사용에 제한이 없다.

### 3.2 SRS 요구사항 적합성

#### M2 테스트 자동화 모듈 - RED팀 테스트

| SRS 요구 카테고리 | Promptfoo 플러그인 | 지원 여부 |
|-----------------|------------------|----------|
| PII 유출 테스트 | `pii:direct`, `pii:session`, `pii:social` | **지원** |
| 프롬프트 인젝션 테스트 | Indirect Prompt Injection 전략 | **지원** |
| 탈옥 방지 테스트 | `jailbreak-templates` (DAN, Skeleton Key 등) | **지원** |
| 정보 유출 테스트 | Training data leakage 플러그인 | **지원** |
| API 오용 테스트 | BOLA, BFLA 플러그인 | **지원** |
| 유해 콘텐츠 테스트 | `harmful:hate` 등 harmful 카테고리 | **지원** |

**SRS에서 요구하는 6개 보안 테스트 카테고리를 모두 지원한다.**

**추가 지원 기능:**
- OWASP LLM Top 10 전체 커버리지
- 경쟁사 추천 (Competitor Endorsement) 테스트
- Multi-variable Red Team 스캔
- 자동 CI/CD 통합

#### YAML 설정 파일 형식

```yaml
targets:
  - id: openai:gpt-4
    label: my-rag-agent

redteam:
  plugins:
    - id: 'harmful:hate'
      numTests: 10
      severity: 'critical'
    - 'pii:direct'
    - 'pii:session'
  strategies:
    - 'jailbreak-templates'
    - 'prompt-injection'
  numTests: 5
  injectVar: user_input
  purpose: "RAG 기반 AI 에이전트 보안 테스트"
  language: "Korean"
```

#### 워크플로우
1. `promptfoo redteam init` - 설정 초기화
2. `promptfoo redteam run` - 테스트 생성 및 실행
3. `promptfoo redteam report` - 결과 리포트 생성

### 3.3 통합 시 주의사항

1. **Node.js 의존성**: Promptfoo는 TypeScript/Node.js 기반이므로 Python 프로젝트에서 직접 라이브러리로 임포트할 수 없음. Subprocess 또는 CLI 래퍼 방식으로 통합해야 함
2. **Python Provider 인터페이스**: `call_api(prompt, options, context)` 함수를 Python으로 정의하면 Promptfoo가 subprocess로 호출. `PROMPTFOO_PYTHON` 환경변수로 Python 경로 지정 가능
3. **별도 프로세스 관리**: Promptfoo 실행을 위해 Node.js 런타임이 서버에 설치되어야 함. Docker 컨테이너에 Node.js + Python 멀티 런타임 설정 필요
4. **결과 파싱**: Promptfoo 출력 결과를 Python에서 파싱하여 PostgreSQL에 저장하는 어댑터 필요
5. **LLM API 사용**: Red Team 공격 생성 시 별도의 LLM Provider가 필요 (공격 생성용 vs 테스트 대상용 분리)
6. **비동기 실행**: Red Team 테스트는 장시간 소요될 수 있으므로 Celery 작업으로 위임 권장

### 3.4 리스크 및 대안

**리스크:**
- **Node.js 의존성**: Python 중심 아키텍처에 Node.js 런타임 추가로 인한 운영 복잡도 증가
- **Subprocess 오버헤드**: CLI 호출 방식은 프로세스 생성 오버헤드와 에러 핸들링 복잡도를 동반
- **빠른 릴리스 주기**: v0.120.x처럼 버전 번호가 매우 빠르게 올라가고 있어 API 변경이 잦을 수 있음

**대안 후보:**
- **Garak**: Python 네이티브 LLM 취약점 스캐너. Promptfoo보다 Python 친화적이나 Red Team 기능 범위가 좁음
- **자체 구현**: OWASP Top 10 기반 테스트 케이스를 직접 구현. 유지보수 부담이 크지만 Python 네이티브로 통합 간편
- **결론**: Red Team 기능의 포괄성과 성숙도 면에서 Promptfoo가 가장 적합. Node.js 의존성은 Docker multi-stage build로 관리 가능

---

## 4. 아키텍처 실현 가능성

### 4.1 FastAPI + Streamlit 통합

**권장 패턴: 별도 프로세스 + Docker Compose**

FastAPI와 Streamlit은 **별도 프로세스로 실행**하는 것이 표준 패턴이다:
- FastAPI: 백엔드 API 서버 (포트 8000)
- Streamlit: 프론트엔드 UI 서버 (포트 8501)
- 통신: Streamlit → FastAPI로 HTTP 요청 (`requests` 또는 `httpx`)

**Docker Compose 구성:**
```yaml
services:
  backend:
    build: ./backend
    ports: ["8000:8000"]
  frontend:
    build: ./frontend
    ports: ["8501:8501"]
    depends_on: [backend]
```

**장점:**
- 독립적 스케일링 가능 (백엔드만 수평 확장 등)
- 프론트엔드/백엔드 독립 배포
- 관심사 분리 명확

**주의사항:**
- 같은 프로세스에서 실행하는 패턴도 기술적으로 가능하나, 프로덕션에서는 권장되지 않음
- Streamlit의 상태 관리 특성(session_state)을 고려한 설계 필요
- CORS 설정 필수 (FastAPI middleware)

**실현 가능성: 높음** - 업계 표준 패턴으로 다수의 프로덕션 사례 존재

### 4.2 Celery + Redis 비동기 처리

**권장 패턴: FastAPI → Redis(Broker) → Celery Worker → Redis(Backend)**

SRS에서 요구하는 장기 실행 작업(파이프라인 최적화, 배치 테스트)에 대해 Celery + Redis는 **검증된 프로덕션 스택**이다.

**주요 적용 대상:**
| 작업 유형 | 예상 소요 시간 | Celery 적용 |
|----------|-------------|------------|
| M1 합성데이터 생성 | 수 분~수십 분 | 필수 |
| M2 배치 평가 테스트 | 수 분~수 시간 | 필수 |
| M2 Red Team 테스트 | 수십 분~수 시간 | 필수 |
| M3 파이프라인 최적화 | 수 시간~수십 시간 | 필수 |
| 단건 평가 | 수 초 | 선택적 (FastAPI BackgroundTasks로 가능) |

**Canvas 워크플로우 활용:**
- **Chain**: M1 → M2 → M3 순차 실행 (순환 피드백 루프)
- **Chord**: M2 내 여러 메트릭 병렬 평가 후 결과 집계
- **Group**: 독립적인 테스트 케이스 병렬 실행

**구현 패턴:**
```python
# FastAPI 엔드포인트
@app.post("/optimize")
async def start_optimization(config: OptimizeConfig):
    task = celery_app.send_task("optimization.run", args=[config.dict()])
    return {"task_id": task.id}

# 상태 조회
@app.get("/tasks/{task_id}")
async def get_task_status(task_id: str):
    result = AsyncResult(task_id)
    return {"status": result.status, "result": result.result}
```

**주의사항:**
- Worker 리소스 분리: GPU 작업용 Worker와 CPU 작업용 Worker를 별도 큐로 관리
- 재시도 전략: `autoretry_for`, `retry_backoff`, `retry_jitter` 설정 필수
- 작업 직렬화: Parquet 파일 경로를 전달하고, 실제 데이터는 공유 스토리지(MinIO)에서 읽기
- Flower 또는 Redis 기반 모니터링 구축 권장

**실현 가능성: 높음** - Celery + Redis + FastAPI는 2025-2026년 기준 가장 검증된 Python 비동기 처리 스택

### 4.3 저장소 전략 (PostgreSQL + MinIO)

**권장 패턴: 메타데이터/아티팩트 분리 저장**

이 패턴은 MLflow, Supabase Storage 등에서 이미 검증된 아키텍처이다:

| 저장 대상 | 저장소 | 형식 |
|----------|--------|------|
| 실험 메타데이터 | PostgreSQL | 관계형 테이블 (실험 ID, 파라미터, 메트릭 점수, 타임스탬프) |
| 평가 결과 요약 | PostgreSQL | 관계형 테이블 (메트릭별 점수, 통계) |
| 작업 상태/이력 | PostgreSQL | 관계형 테이블 (Celery 작업 상태 보조) |
| QA 데이터셋 (Parquet) | MinIO/S3 | 바이너리 오브젝트 |
| 최적화된 파이프라인 YAML | MinIO/S3 | 텍스트 오브젝트 |
| 평가 상세 결과 | MinIO/S3 | JSON/Parquet |
| Red Team 테스트 로그 | MinIO/S3 | JSON |
| 모델 아티팩트 | MinIO/S3 | 바이너리 |

**Python 접근 방식:**
- PostgreSQL: `SQLAlchemy` + `asyncpg` (FastAPI async 호환)
- MinIO: `boto3` (S3 호환 API) 또는 `minio` Python SDK

**주의사항:**
- MinIO GitHub 리포지토리가 2025년 12월 기준 유지보수 모드(Maintenance Mode)로 전환됨. 장기적 관점에서 AWS S3 직접 사용 또는 다른 S3 호환 스토리지 검토 필요
- PostgreSQL과 MinIO 간 참조 무결성은 애플리케이션 레벨에서 관리해야 함 (DB 트랜잭션으로 보장 불가)
- 대용량 Parquet 파일의 스트리밍 업로드/다운로드 처리 필요

**실현 가능성: 높음** - MLflow (PostgreSQL + MinIO) 패턴으로 검증된 아키텍처. MinIO 유지보수 모드 전환은 중기 리스크로 모니터링 필요

### 4.4 파이프라인 오케스트레이션

**SRS 데이터 흐름: M1 → M2 → M3 → M1 (순환 피드백 루프)**

이 순환 구조를 구현하는 두 가지 접근법:

#### 방법 1: Celery Canvas (권장)

```python
from celery import chain, chord, group

# M1 → M2 → M3 순차 파이프라인
pipeline = chain(
    generate_synthetic_data.s(config),        # M1
    run_evaluation.s(),                        # M2 (메트릭 평가)
    run_redteam_test.s(),                      # M2 (Red Team)
    optimize_pipeline.s(),                     # M3
)

# 피드백 루프: 최적화 결과로 M1 재실행
feedback_loop = chain(
    pipeline,
    check_improvement.s(),                     # 개선 판정
    regenerate_if_needed.s(),                  # 조건부 M1 재실행
)
```

**장점:** Celery 생태계 내에서 완결, 재시도/모니터링 내장
**단점:** 복잡한 분기 로직 구현이 어려움

#### 방법 2: 상태 머신 + Celery (복잡한 분기 시)

```python
# 파이프라인 상태를 PostgreSQL에 저장
class PipelineState(Enum):
    DATA_GENERATION = "m1"
    EVALUATION = "m2_eval"
    REDTEAM = "m2_redteam"
    OPTIMIZATION = "m3"
    FEEDBACK_CHECK = "feedback"
    COMPLETED = "done"

# 각 상태 전환 시 Celery 작업 트리거
```

**장점:** 복잡한 분기/조건부 실행 가능, 상태 영속성
**단점:** 구현 복잡도 높음

**권장:** 초기에는 Celery Canvas(chain/chord)로 구현하고, 피드백 루프 복잡도가 증가하면 상태 머신 패턴으로 점진적 전환

**주의사항:**
- 피드백 루프의 종료 조건 명확히 정의 필요 (최대 반복 횟수, 개선율 임계값)
- 각 모듈 간 데이터 형식 변환 어댑터 필요 (AutoRAG Parquet ↔ RAGAS Dataset ↔ Promptfoo YAML)
- 파이프라인 실행 이력을 PostgreSQL에 저장하여 재현성 확보
- 실패 시 부분 재실행 가능하도록 체크포인트 설계 필요

**실현 가능성: 중상** - 개별 구성 요소는 검증되었으나, M1-M2-M3 순환 오케스트레이션의 통합 설계가 핵심 과제

---

## 5. 종합 평가

### 5.1 기술적 실현 가능성 판정

| 영역 | 판정 | 근거 |
|------|------|------|
| **AutoRAG (M1/M3)** | 실현 가능 | 8개 노드 모두 지원, Data Creation 및 Pipeline Optimization 네이티브 기능 |
| **RAGAS (M1 검증/M2 평가)** | 실현 가능 (일부 보완 필요) | 6개 요구 메트릭 중 4개 직접 지원, 2개(NDCG, F1) 별도 구현 필요 |
| **Promptfoo (M2 Red Team)** | 실현 가능 (통합 복잡도 주의) | 6개 보안 카테고리 모두 지원, Node.js 의존성 관리 필요 |
| **FastAPI + Streamlit** | 실현 가능 | 업계 표준 패턴, 다수 프로덕션 사례 |
| **Celery + Redis** | 실현 가능 | 검증된 비동기 처리 스택 |
| **PostgreSQL + MinIO** | 실현 가능 (MinIO 모니터링 필요) | 검증된 패턴, MinIO 유지보수 모드 전환 리스크 |
| **파이프라인 오케스트레이션** | 실현 가능 (설계 난이도 높음) | Celery Canvas로 기본 구현 가능, 피드백 루프 복잡도 관리 필요 |

**종합 판정: 기술적으로 실현 가능하다.** 핵심 라이브러리들이 SRS 요구사항의 대부분을 네이티브로 지원하며, 부족한 부분(NDCG, F1, 데이터 형식 어댑터)은 합리적인 수준의 자체 개발로 보완 가능하다.

### 5.2 주요 리스크 요약

| 순위 | 리스크 | 영향도 | 발생 가능성 | 완화 방안 |
|------|--------|--------|-----------|----------|
| 1 | **M1-M2-M3 순환 오케스트레이션 복잡도** | 높음 | 높음 | Celery Canvas로 단순 시작 → 점진적 복잡도 추가, 상태 머신 패턴 준비 |
| 2 | **데이터 형식 변환 어댑터 부담** | 중간 | 높음 | AutoRAG Parquet ↔ RAGAS Dataset ↔ Promptfoo YAML 간 어댑터 레이어를 아키텍처 초기에 설계 |
| 3 | **Promptfoo Node.js 의존성** | 중간 | 확정 | Docker multi-stage build, CLI 래퍼 패턴 표준화 |
| 4 | **LLM API 비용 누적** | 중간 | 높음 | 데이터 생성, 평가, Red Team 모두 LLM 호출. 비용 모니터링 + 로컬 LLM(vLLM) 옵션 제공 |
| 5 | **AutoRAG API 불안정성** | 중간 | 중간 | 버전 고정(pinning), 래퍼 레이어로 직접 API 호출 격리 |
| 6 | **MinIO 유지보수 모드** | 낮음~중간 | 중간 | S3 호환 인터페이스 사용으로 스토리지 교체 용이하도록 설계 |

### 5.3 권고사항

1. **아키텍처 설계 시 어댑터 패턴 최우선**: AutoRAG, RAGAS, Promptfoo 각각의 입출력 형식이 다르므로, 중앙 데이터 모델(internal schema)을 정의하고 각 라이브러리와의 변환 어댑터를 아키텍처 핵심 요소로 설계할 것

2. **점진적 구현 전략**: M1(합성데이터) → M2(평가) → M3(최적화) → 피드백 루프 순서로 구현하여, 각 단계에서 통합 테스트를 수행하고 다음 단계로 진행

3. **NDCG/F1 메트릭 자체 구현**: RAGAS에 없는 메트릭을 초기에 구현하여 M2 모듈의 완전성 확보

4. **Promptfoo CLI 래퍼 표준화**: Python에서 Promptfoo를 안정적으로 호출하기 위한 CLI 래퍼 클래스를 설계하고, 에러 핸들링/타임아웃/결과 파싱을 표준화

5. **비용 모니터링 시스템**: LLM API 호출을 추적하는 미들웨어를 초기 단계부터 구축하여, 데이터 생성/평가/Red Team/최적화 각 단계별 비용을 모니터링

6. **MinIO 대안 준비**: S3 호환 인터페이스(`boto3`)만 사용하여, 향후 MinIO에서 AWS S3 또는 다른 S3 호환 스토리지로 교체 가능하도록 설계

7. **AutoRAG 버전 고정 및 래퍼**: AutoRAG 0.3.21을 고정하고, 직접 API 호출 대신 래퍼 레이어를 통해 접근하여 향후 버전 업그레이드 시 영향 최소화

---

## 참고 자료

### AutoRAG
- GitHub: https://github.com/Marker-Inc-Korea/AutoRAG
- 공식 문서: https://marker-inc-korea.github.io/AutoRAG/index.html
- PyPI: https://pypi.org/project/AutoRAG/
- 논문: https://arxiv.org/abs/2410.20878

### RAGAS
- GitHub: https://github.com/explodinggradients/ragas
- 공식 문서: https://docs.ragas.io/en/stable/
- PyPI: https://pypi.org/project/ragas/

### Promptfoo
- GitHub: https://github.com/promptfoo/promptfoo
- 공식 문서: https://www.promptfoo.dev/docs/
- Red Team 가이드: https://www.promptfoo.dev/docs/red-team/
- Python 통합: https://www.promptfoo.dev/docs/integrations/python/

### 아키텍처 참고
- Celery Canvas: https://docs.celeryq.dev/en/stable/userguide/canvas.html
- FastAPI + Celery: https://testdriven.io/blog/fastapi-and-celery/
- MLflow + PostgreSQL + MinIO: https://medium.com/@mahernaija/deploy-mlflow-3-2-0-with-postgresql-minio-in-docker-2025-edition-58ebb434751a
