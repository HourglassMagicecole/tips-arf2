# Agent Reliability Framework (ARF)

AI Agent의 신뢰성을 체계적으로 평가하고 최적화하기 위한 통합 웹 애플리케이션.

## 핵심 기능

3개 모듈 순환 파이프라인으로 구성됩니다.

| 모듈 | 기능 | 핵심 도구 |
|------|------|----------|
| **M1** 합성데이터 생성 | 시드 데이터 기반 QA 테스트케이스 생성 + 벤치마크 | AutoRAG |
| **M2** 테스트 자동화 | Agent 응답 수집 + 자동 평가(RAGAS 4개 메트릭) + RED팀 보안 테스트 | RAGAS, Promptfoo |
| **M3** LLM/RAG 최적화 | 8개 RAG 파이프라인 노드의 모듈/하이퍼파라미터 자동 탐색 | AutoRAG |

각 모듈 페이지에 **성능 평가 탭**이 내장되어 있어, 반복 측정 + 통계 + Excel 리포트를 모듈별로 독립 수행할 수 있습니다.

## 기술 스택

### Backend
- **API**: FastAPI (Python 3.10+)
- **비동기 작업**: Celery + Redis (4개 큐)
- **DB**: PostgreSQL + SQLAlchemy 2.0 (async)
- **스토리지**: MinIO/S3 (boto3 호환 API)

### Frontend
- **Web**: Next.js 16 + React 19 + TypeScript
- **상태관리**: Zustand + TanStack React Query
- **차트**: recharts
- **UI**: Tailwind CSS

### 외부 라이브러리
- AutoRAG v0.3.21 (QA 생성 + RAG 최적화)
- RAGAS v0.4.3 (평가 메트릭)
- Promptfoo v0.120.x (RED팀 보안 테스트)

## 프로젝트 구조

```
tips-arf2/
├── app/                  # API 계층 (FastAPI 라우터, 미들웨어)
├── core/                 # 핵심 공유 계층 (스키마, 어댑터, 모델, 작업)
│   ├── adapters/         # 외부 라이브러리 어댑터 (AutoRAG, RAGAS, Promptfoo, S3)
│   ├── models/           # SQLAlchemy ORM 모델
│   ├── schemas/          # Pydantic v2 내부 스키마
│   └── tasks/            # Celery 작업 정의
├── modules/              # 비즈니스 로직 (M1, M2, M3 Service)
├── web/                  # Next.js 프론트엔드
│   ├── app/              # 페이지 (데이터 생성, Agent 테스트, 최적화, 실험 관리)
│   ├── components/       # React 컴포넌트
│   └── lib/              # API 클라이언트, Zustand store, 유틸
├── frontend/             # Streamlit 프론트엔드 (레거시)
├── tests/                # 테스트 (unit, integration, acceptance)
├── alembic/              # DB 마이그레이션
├── docker-compose.yml         # 컨테이너 오케스트레이션 (로컬 개발용)
├── docker-compose.prod.yml    # 컨테이너 오케스트레이션 (클라우드 VM 배포용)
└── .env.prod.example          # 배포용 환경변수 템플릿
```

## 실행 방법

### Docker (권장)

```bash
docker compose up -d
```

서비스 구성:
- API: http://localhost:8000
- PostgreSQL: localhost:5432
- Redis: localhost:6379
- MinIO: http://localhost:9000 (Console: http://localhost:9001)
- test-agent: http://localhost:8100

### 프론트엔드 (로컬 개발)

```bash
cd web
npm install
npm run dev
```

http://localhost:3000 에서 접근 가능.

### DB 마이그레이션

```bash
alembic upgrade head
```

## 클라우드 VM 배포

로컬 개발용 `docker-compose.yml`은 소스 볼륨 마운트, `--reload`, 전체 포트 공개, 평문 기본 비밀번호를 사용하므로 **VM에 그대로 올리면 안 됩니다.** 배포에는 `docker-compose.prod.yml`을 사용합니다.

| 항목 | `docker-compose.yml` (개발) | `docker-compose.prod.yml` (배포) |
|------|------|------|
| 소스 코드 | `.:/app` 볼륨 마운트 | 이미지에 구워진 코드만 사용 |
| API 실행 | `uvicorn --reload` | `--reload` 없음 |
| 외부 공개 포트 | 8000, 5432, 6379, 9000, 9001, 8100, 3000 전부 | **3000(web) 하나만** |
| API / MinIO 콘솔 | 전체 공개 | `127.0.0.1` 바인딩 (SSH 터널 전용) |
| DB / Redis / test-agent | 전체 공개 | 노출 없음 (컨테이너 네트워크 내부만) |
| 자격증명 | compose 파일에 평문 | `.env.prod`로 분리, 미설정 시 기동 거부 |
| Redis 인증 | 없음 | `--requirepass` |
| 재시작 / 로그 | 없음 | `unless-stopped` + 로그 로테이션 |

### 서버 사양 (2026-09-11 산정)

**권장: 4 vCPU · 16GB 메모리 · SSD 100GB · GPU 없음** (네이버 클라우드 Standard s4-g3 급). 
조합당 속도 시험(3분)에 여유를 더 두려면 CPU만 8 vCPU로 올린다(High-CPU 8 vCPU·16GB). OS는 Ubuntu 22.04/24.04 LTS, Docker Engine + Compose v2.

| 자원 | 근거 (슬림 이미지 기준 실측) |
|------|------|
| 메모리 | 유휴 합계 약 2.5GB — 채점 워커 1.3GB(프로세스 4개 × 380MB), api 0.5GB, web(standalone) 0.2~0.3GB, DB·Redis·MinIO·test-agent 0.2GB. M2 채점과 M3 판이 동시에 돌 때 최대 6GB 안팎으로 본다(M3 워커 최대치는 미실측, 1~2GB 추정). VM에서 빌드하면 Next.js 빌드가 3GB쯤 더 쓰지만 시험과 겹치지 않는다 |
| CPU | LLM 호출은 전부 외부 API라 대기 시간이고, CPU를 쓰는 건 BM25 색인·pandas·집계뿐. GPU를 쓰는 AutoRAG 모듈은 레지스트리에서 사용 불가로 막혀 있다. 로컬(Apple Silicon)에서 RAG 조합 1개 144초 — x86 4 vCPU는 코어당 느려 150~170초로 보이며 목표 180초에 걸릴 여지가 있다. 이것이 4와 8 vCPU를 가르는 유일한 이유 |
| 디스크 | 이미지 합계 약 9GB(api·worker 각 3.6GB, web 0.34GB, test-agent 0.9GB, DB류 0.7GB) + 빌드 캐시 5~10GB. 판 산출물은 판당 14MB, 로그는 컨테이너당 30MB 회전. 50GB로도 돌지만 재빌드 두어 번이면 정리가 필요해 100GB를 권한다 |
| 네트워크 | 공인 IP 1개, 인바운드는 3000(web)만. OpenAI 호출이 잦으니 아웃바운드 HTTPS 제한 없어야 한다 |

`docker-compose.prod.yml`의 M3 워커에는 메모리 상한 6G가 걸려 있다(16GB VM 기준). 32GB VM이면 8G로 올려도 된다. 판이 상한을 넘으면 워커 컨테이너만 재시작되고 나머지 서비스는 영향이 없다.

### 배포 절차

```bash
# 1. 환경변수 준비
cp .env.prod.example .env.prod
chmod 600 .env.prod
# 편집기로 .env.prod 를 열어 비밀번호와 API 키를 채웁니다.
# 비밀번호 생성 예시: openssl rand -hex 24

# 2. 빌드 (VM에서 직접 빌드해야 합니다 — 아래 주의사항 참조)
docker compose -f docker-compose.prod.yml --env-file .env.prod build

# 3. 기동
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d

# 4. 상태 확인
docker compose -f docker-compose.prod.yml --env-file .env.prod ps
docker compose -f docker-compose.prod.yml --env-file .env.prod logs -f api

# 5. 초기 자료 적재 (첫 배포 때 1회) — MinIO 가 비어 있으면 test-agent 가 미설정 상태로 뜬다
#    근거 문서 + 페르소나를 S3 에 올리고, test-agent 를 재시작해 부트스트랩을 다시 돌린다
docker compose -f docker-compose.prod.yml --env-file .env.prod exec api \
  sh -c "cd /app && PYTHONPATH=/app python scripts/kolas_upload_documents.py seed-data/kolas/documents"
docker compose -f docker-compose.prod.yml --env-file .env.prod restart test-agent
#    확인: configured=true, document_count>0 이어야 한다 (SSH 터널 없이 컨테이너 안에서)
docker compose -f docker-compose.prod.yml --env-file .env.prod exec api \
  python -c "import urllib.request;print(urllib.request.urlopen('http://test-agent:8100/status').read()[:300])"
```

DB 는 alembic 마이그레이션만 자동이고 데이터는 비어 있다. M1 템플릿·프로필과 M2 데이터셋은 화면에서 올린다
(`docs/plans/HANDOFF_integration-test-m1-m2-m3.md` §1·§2 — M2 데이터셋은 `seed-data/kolas/scenarios_*100.csv` 업로드).

기동 후 `http://<VM_IP>:3000` 으로 접속합니다. 브라우저의 API 호출은 Next.js의 `rewrites` 프록시를 거쳐 내부 `api:8000` 으로 전달되므로, API 포트를 외부에 열 필요가 없습니다.

내부 서비스에 접근해야 할 때는 SSH 터널을 사용합니다.

```bash
ssh -L 8000:localhost:8000 -L 9001:localhost:9001 <user>@<VM_IP>
# → http://localhost:8000/docs  (API 문서)
# → http://localhost:9001       (MinIO 콘솔)
```

### 주의사항

- **VM에서 직접 빌드하는 것을 권장합니다.** Apple Silicon(arm64)에서 그냥 빌드한 이미지는 x86_64 VM에서 실행되지 않습니다. 로컬에서 빌드해 올리려면 `docker buildx build --platform linux/amd64` 로 빌드해야 합니다 (2026-09-11 promptfoo·torch 제거 후 남은 의존성은 전부 미리 빌드된 wheel 이라 크로스 빌드도 됩니다).
- **이미지 크기(2026-09-11 기준)**: api·worker 각 3.6GB, web 0.34GB, test-agent 0.9GB. `.dockerignore` 가 autorag/·logs/·.venv/·tests/·docs/ 를 빼므로 빌드 컨텍스트에 이것들이 있어도 이미지에 들어가지 않습니다.
- **`-f` 로 두 compose 파일을 겹쳐 쓰지 마세요.** Compose의 리스트 병합 규칙 때문에 `volumes`와 `ports`가 제거되지 않고 합쳐집니다. `docker-compose.prod.yml`은 단독 실행 전용입니다.
- **비밀번호에는 영문·숫자만 사용하세요.** `@ : / #` 같은 기호가 들어가면 `DATABASE_URL` / `REDIS_URL` 접속 문자열 파싱이 깨집니다.
- **`.env.prod` 는 절대 커밋하지 마세요.** `.gitignore`와 `.dockerignore` 양쪽에서 제외되도록 설정되어 있습니다 (커밋 방지 + 이미지 레이어에 구워지는 것 방지).
- **방화벽/보안그룹을 별도로 설정하세요.** compose에서 포트를 닫는 것과 클라우드 방화벽은 별개입니다. 3000번(또는 리버스 프록시 사용 시 80/443)만 열고 나머지는 차단해야 합니다.
- 개발 스택과는 프로젝트명(`tips-arf2-prod`)이 분리되어 있어 컨테이너와 볼륨이 겹치지 않습니다.
- AutoRAG 산출물(parquet, trial 결과)은 `autorag_data` 볼륨에 영속화됩니다. 소스 볼륨 마운트를 제거했기 때문에, 이 볼륨이 없으면 재배포 시 산출물이 사라집니다.

### 업데이트 배포

```bash
git pull
docker compose -f docker-compose.prod.yml --env-file .env.prod build
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d
```

`web`은 코드가 이미지에 빌드 시점으로 구워지므로 프론트엔드를 수정했다면 **반드시 재빌드**해야 반영됩니다.

## 아키텍처 원칙

- **모듈러 모놀리스**: `app` -> `modules` -> `core` 단방향 의존성
- **어댑터 패턴**: 모든 외부 라이브러리를 `core/adapters/`에서 격리
- **Celery Canvas**: chain으로 M1->M2->M3 파이프라인 오케스트레이션

## 모듈 동작 상세

각 모듈이 실제로 무엇을 대상으로, 어떤 순서로 동작하는지 정리한다.

### 모듈별 평가 대상 요약

세 모듈 모두 RAGAS를 사용하지만, **평가 대상이 서로 다르다.**

| 모듈 | 평가 대상 | 답변/출력 생성 주체 | 판정 방식 |
|------|----------|-------------------|----------|
| **M1** | **생성된 합성 테스트케이스(QA) 자체의 품질** | M1이 LLM으로 생성한 QA | RAGAS 점수 임계값 → PASSED/FAILED, 전문가 레이블과 비교해 F1 |
| **M2** | **test-agent (RAG Agent)의 응답 품질** | test-agent (`POST /chat`) | RAGAS 4개 메트릭 → 평균 0.7 이상이면 PASS |
| **M3** | **AutoRAG RAG 파이프라인 조합의 성능** | AutoRAG `generator` 노드 | RAGAS 점수로 Trial 간 비교 → 최적 조합 선정 |

### M1 — 합성데이터 품질 검증

M1의 평가 대상은 **자신이 생성한 테스트케이스**다. 외부 Agent를 호출하지 않는다.

**시스템 판정 흐름** (`modules/m1/validator.py`)

```
1. _pre_validate()        필수 필드(query, response) 누락 시 즉시 FAILED
        ↓
2. RAGAS 평가             유효 케이스만 faithfulness / answer_relevancy 측정
        ↓
3. 임계값 판정            avg = (faithfulness + answer_relevancy) / 2
                         avg >= 0.5 → PASSED,  미만 → FAILED
```

임계값은 `_VALIDATION_THRESHOLD = 0.5`이다 (`validator.py:39`).

**벤치마크 — 시스템 판정 vs 전문가 판정** (`benchmark_accuracy()`)

위 시스템 판정 결과(`predicted_labels`)를 **전문가가 부여한 정답 레이블(`gold_labels`)** 과 비교해 confusion matrix를 만들고 Precision / Recall / F1을 계산한다. `PASSED`를 positive로 본다.

| 항목 | 내용 |
|------|------|
| positive 정의 | `validation_status == PASSED` |
| 지표 | Precision, Recall, F1 |
| 합격 기준 | `f1 >= 0.9` → `meets_nfr = True` (`validator.py:236`) |

`gold_labels` 입력 UI는 **M1 성능 평가 탭 전용**이다. 데이터 생성 화면에서는 노출하지 않으며(`TestCasesTable.tsx`의 `SHOW_GOLD_LABEL_UI`), 그 화면은 생성 결과 검토와 선택 삭제만 담당한다.

> 즉 M1의 F1은 "생성된 QA가 좋은가"가 아니라, **"시스템의 자동 품질판정이 전문가 판단과 얼마나 일치하는가"** 를 측정한 값이다.

### test-agent — M2의 평가 대상 RAG Agent

M2가 평가하는 대상은 `test-agent` 컨테이너에 구현된 RAG Agent다 (`test-agent/app/rag_engine.py`).

| 단계 | 구현 |
|------|------|
| 청킹 | `RecursiveCharacterTextSplitter` (chunk_size / overlap은 `/configure` 인자) |
| 임베딩 | OpenAI `text-embedding-3-small` |
| 벡터 저장소 | ChromaDB, 컬렉션 `test_agent_docs` |
| 검색 | 쿼리 임베딩 → 유사도 상위 `top_k` 건 (기본 5, `test-agent/app/config.py`) |
| 생성 | 검색된 컨텍스트를 프롬프트에 결합 후 LLM 호출 |

`POST /chat`은 `answer`와 함께 `retrieved_contexts`를 반환하며, 이 값이 RAGAS의 `context_precision` / `context_recall` 계산에 그대로 사용된다.

`POST /configure`는 두 가지로 분기한다 (`test-agent/app/main.py`).

| 요청 | 동작 |
|------|------|
| `s3_document_paths` 있음 | 기존 컬렉션 `reset()` 후 문서 전체 재인덱싱 + 프롬프트 교체 |
| `s3_document_paths` 없음 | **프롬프트만 교체, 기존 문서 인덱스 유지** |
| `system_prompt` 누락 | 필수 필드이므로 HTTP 422 (요청 거부) |

### M2 — 평가 흐름과 사람 개입 지점

M2는 **Agent 테스트**(일상 평가)와 **성능 평가**(프레임워크 자체 정확도 측정) 두 흐름으로 나뉘며, 사람 판정은 후자에만 존재한다.

| 흐름 | 단계 | 사람 개입 |
|------|------|----------|
| **Agent 테스트** | Agent 응답 수집 → 자동 평가(RAGAS) → Pass/Fail | 없음 (완전 자동) |
| **성능 평가** | 라운드별 응답 수집 → 자동 평가 → **전문가 Pass/Fail 판정** → F1 / Loss | 판정 (기본 Pass, 문제 케이스만 Fail로 변경) |

자동 Pass/Fail 기준은 **선택된 RAGAS 메트릭의 평균 ≥ 0.7**이다 (`modules/m2/evaluator.py:706`). 전문가 판정은 이 자동 판정과 비교해 F1 / Loss를 산출하는 용도로만 쓰이며, RAGAS 점수 계산에는 관여하지 않는다.

> M1의 골드 레이블과 M2의 전문가 판정은 같은 역할이다 — **"시스템의 자동 판정이 사람 판단과 얼마나 일치하는가"** 를 재는 정답 기준이며, 성능 평가 지표(F1 ≥ 0.9, Loss ≤ 0.1)의 근거가 된다.

### M2 — TestSuite 교체 시 Agent 재설정

TestSuite에는 생성 당시의 `system_prompt`와 `source_document_path`가 함께 저장된다 (`test_suites` 테이블). M2는 Suite를 선택/전환할 때 이 두 값으로 test-agent를 재설정한다.

| 화면 | 재설정 시점 | 호출 방식 |
|------|------------|----------|
| Agent 테스트 (`SuiteSelector.tsx`) | Suite 선택할 때마다 | `void` (완료 대기 안 함) |
| 성능 평가 탭 (`M2PerfEvaluationTab.tsx`) | 라운드가 넘어갈 때마다 | **`await`** (완료 후 응답 수집) |

성능 평가 탭의 실행 순서는 다음과 같아, 이전 Suite의 문서로 응답을 수집하는 상황이 발생하지 않는다.

```
getSuiteCases(suiteId)        테스트케이스 조회
        ↓
await configureTestAgent()    프롬프트 + 문서 재인덱싱 (완료 대기)
        ↓
for → POST /chat              Agent 응답 수집
```

> **참고**: 화면의 「Agent 상태」 패널은 **「Agent 상태 확인」 버튼을 누를 때만** 조회한다 (`AgentStatusPanel.tsx`). Suite를 바꿔도 패널 표시는 자동 갱신되지 않으므로, 재설정 결과를 확인하려면 버튼을 다시 눌러야 한다.

### M3 — 최적화 대상과 실행 구조

M3의 최적화 대상은 **AutoRAG가 구성하는 RAG 파이프라인**이며, test-agent와는 별개다. M3 코드에는 test-agent를 호출하는 부분이 없다.

**탐색 대상 — 8개 노드** (`GET /api/v1/m3/pipeline/registry`)

| 노드 | 선택 가능 모듈 (예) |
|------|-------------------|
| `query_expansion` | query_decompose, hyde, multi_query_expansion, pass |
| `retrieval` | bm25, vectordb, hybrid_rrf, hybrid_cc |
| `passage_augmenter` | prev_next_augmenter, pass |
| `passage_reranker` | upr, tart, monot5, koreranker, rankgpt 등 (17종) |
| `passage_filter` | similarity_threshold_cutoff, recency_filter 등 (6종) |
| `passage_compressor` | tree_summarize, refine, longllmlingua, pass |
| `prompt_maker` | fstring, chat_fstring, long_context_reorder, window_replacement |
| `generator` | llama_index_llm, vllm, openai_llm, vllm_api |

**입력** — M1이 생성한 QA 데이터(`qa_data_path`)와 원본 문서(`corpus_data_path`)를 S3에서 받아 parquet으로 변환 후 AutoRAG CLI에 전달한다 (`core/adapters/autorag_adapter.py`).

**답변 생성 주체** — M2와 M3는 답변을 만드는 주체가 다르다.

| | 답변 생성 | 시점 |
|---|---|---|
| **M2** | test-agent (`POST /chat`) | 평가 직전 실시간 호출 |
| **M3** | AutoRAG의 `generator` 노드 | AutoRAG 실행 중, Trial마다 |

M3는 AutoRAG가 Trial별로 남긴 결과 parquet에서 생성 답변과 검색 컨텍스트를 읽어 RAGAS에 넘긴다. 답변을 새로 생성하지 않고 채점만 한다.

```
{project_dir}/{trial_id}/post_retrieve_node_line/generator/best_0.parquet
    ├─ generated_texts      → RAGAS actual_outputs
    └─ retrieved_contents   → RAGAS retrieved_contexts
```

관련 코드는 `AutoRAGAdapter.extract_trial_evaluation_batch()`와 `M2Evaluator.run_evaluation_with_outputs()`이다.

**결과물** — 최적 설정(`best_config`)은 DB(JSONB), S3(`best_config.yaml`), 화면 리포트, YAML 다운로드로 산출된다. 실행 중인 시스템에 자동 반영되는 경로는 없으며, 적용은 별도 작업이다.

### M3 결과 화면의 시간 지표

Trial별 조합 비교 테이블의 두 시간 항목은 측정 구간이 다르다.

| 컬럼 | 필드 | 측정 구간 |
|------|------|----------|
| **최적화 실행 시간** | `duration_seconds` | Celery task `received` ~ `succeeded` 전체. worker cold-start(프로세스 fork, AutoRAG import)와 AutoRAG 실행(검색·재랭킹·답변 생성)을 모두 포함 |
| **평가 시간** | `ragas_duration_seconds` | Trial 결과 parquet 로드 + RAGAS 채점. **답변 생성 비용은 포함하지 않음** |

`duration_seconds`는 Celery signal 기반으로 측정되어 Celery 로그의 `succeeded in Xs`와 일치한다 (`core/tasks/timing.py`). M3 worker는 OOM 방지를 위해 `--max-tasks-per-child=1`로 동작하므로 조합마다 프로세스가 새로 생성되며, 이 cold-start 비용이 측정에 포함된다.

## 성능 평가 지표

| 모듈 | 평가 항목 | 목표치 |
|------|----------|--------|
| M1 | 합성데이터 생성 소요 시간 | < 300ms/건 |
| M1 | 합성데이터 검증 정확도 | F1 >= 0.9 |
| M2 | 테스트프레임워크 처리 속도 | < 300ms/건 |
| M2 | 테스트프레임워크 정확도 | Loss <= 0.1 |
| M3 | LLM/RAG 최적화 처리 속도 | < 3min |
| M3 | LLM/RAG 최적화 개선도 | >= 5% |

## 라이선스

Private - All rights reserved.
