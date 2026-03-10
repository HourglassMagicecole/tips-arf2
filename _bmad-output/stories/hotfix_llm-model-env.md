# Hotfix: LLM 모델명 환경변수화 (llm-model-env)

## 목적
시스템 전반에 하드코딩된 LLM 모델명을 `.env` 환경변수로 관리하도록 변경한다.

## AC (Acceptance Criteria)

- AC-1: `core/config.py` Settings에 `default_llm_model`, `default_fast_llm_model`, `default_embedding_model` 필드가 추가되고 `.env`에서 로드된다
- AC-2: 하드코딩된 모델명이 Settings 값을 참조하도록 변경된다 (test-agent 제외)
- AC-3: `.env.example`에 새 환경변수가 문서화된다
- AC-4: 기존 테스트가 깨지지 않는다

## 변경 대상 파일

### 1. 설정 추가
- `core/config.py` — 3개 필드 추가:
  - `default_llm_model: str = "gpt-4o-mini"` (범용 LLM)
  - `default_strong_llm_model: str = "gpt-4o"` (고성능 LLM — 검증/평가용)
  - `default_embedding_model: str = "text-embedding-3-small"` (임베딩)
- `.env.example` — 3개 환경변수 추가
- `.env` — 3개 환경변수 추가

### 2. 하드코딩 교체 (Settings 참조)
- `modules/m1/service.py:60` — `gpt-4o-mini` → Settings.default_llm_model
- `modules/m1/validator.py:154` — `gpt-4o` → Settings.default_strong_llm_model
- `modules/m2/evaluator.py:236,410` — `gpt-4o` → Settings.default_strong_llm_model
- `core/adapters/ragas_adapter.py:300` — `gpt-4o-mini` → Settings.default_llm_model
- `core/adapters/autorag_adapter.py:909` — `gpt-4o-mini` → Settings.default_llm_model
- `core/tasks/pipeline_tasks.py:737` — `gpt-4o-mini`, `text-embedding-3-small` → Settings

### 3. 제외 (변경하지 않음)
- `test-agent/` — 독립 서비스, 자체 환경변수로 관리
- `core/middleware/cost_tracker.py` — 비용 참조 테이블, 모델명이 아닌 비용 데이터
- `modules/m3/pipeline_registry.py` — AutoRAG 최적화 파이프라인 정의, 사용자가 UI에서 선택

## 설계 제약
- Settings 인스턴스는 `get_settings()` 함수로 접근 (기존 패턴 유지)
- 어댑터/모듈에서 Settings 직접 import하지 않고, 호출 시점에 기본값으로 사용
- Celery Worker에서도 동일 환경변수 접근 가능 (docker-compose env 전달)
