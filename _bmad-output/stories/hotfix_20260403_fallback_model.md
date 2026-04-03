# Hotfix: test-agent OpenAI API fallback 모델 전략

**ID**: hotfix_20260403_fallback_model
**Severity**: P1
**Route**: Lightweight
**Date**: 2026-04-03

## 증상

OpenAI `gpt-5-nano` 모델이 간헐적으로 500 에러를 반환하며, 기존 재시도 로직(동일 모델 3회)으로도 실패하는 경우 존재.

## 해결 방향

동일 모델 재시도 대신, 1차 모델 실패 시 fallback 모델로 전환하여 재시도하는 전략 도입.

## AC (수정 기준)

1. 기존 `_call_with_retry()` 로직을 변경: 1차 모델(설정된 모델) 1회 재시도 → 실패 시 fallback 모델로 1회 재시도
2. Fallback 모델: `gpt-5.4-nano` (config에서 설정 가능)
3. `chat()` 메서드에서 fallback 모델이 사용된 경우, `ChatResponse.model`에 실제 사용된 모델명 반환
4. `_get_embeddings()`는 fallback 불필요 (임베딩 모델은 별도) — 기존 재시도 로직 유지
5. Regression test: fallback 동작 검증

## Tasks

- [ ] Task 1: `rag_engine.py` — `_call_with_retry()`를 fallback 모델 전략으로 변경, `chat()`에서 실제 사용 모델 반환
- [ ] Task 2: `config.py` — `fallback_llm_model` 설정 추가
- [ ] Task 3: Regression test — fallback 동작 검증 (기존 재시도 테스트 업데이트 포함)

## Lifecycle Log

### HOTFIX_USER_VERIFY — 2026-04-03 15:54
- Approved — M2 성능 평가 정상 동작 확인, fallback 모델 전략 + 환경변수 설정 완료


### HOTFIX_IMPL — 2026-04-03 12:18
- Scoped lint PASS, 30/30 tests passed (1 pre-existing 무관), _call_with_fallback 메서드 추가 완료


### BUG_TRIAGE — 2026-04-03 12:14
- Severity: P1, Route: lightweight. 1차 모델 실패 시 gpt-5.4-nano fallback

---

## Dev Agent Record

### Implementation Plan
1. `config.py`에 `fallback_llm_model: str = "gpt-5.4-nano"` 설정 추가
2. `rag_engine.py`에 `_call_with_fallback()` 메서드 신규 추가 — chat() 전용 fallback 전략
3. `chat()`에서 `_call_with_fallback()` 사용, `ChatResponse.model`에 실제 사용 모델명 반환
4. `_call_with_retry()`는 임베딩용으로 그대로 유지 (변경 없음)
5. 테스트 파일 업데이트: 기존 테스트 유지 + fallback 관련 13개 테스트 추가

### Completion Notes

**Task 1: config.py**
- `Settings` 클래스에 `fallback_llm_model: str = "gpt-5.4-nano"` 필드 추가 완료

**Task 2: rag_engine.py**
- `_call_with_fallback()` 메서드 신규 추가:
  - 1차 모델로 최대 2회 시도(1회 호출 + 1회 재시도)
  - 실패 시 fallback 모델로 최대 2회 시도
  - 서버 에러(500/502/503/529)만 재시도, 400계열 즉시 실패 유지
  - `(response, used_model)` 튜플 반환
- `chat()`에서 `_call_with_fallback()` 사용, `ChatResponse.model`에 실제 사용 모델명 설정
- `_call_with_retry()`는 변경 없음 — `_get_embeddings()`에서 기존대로 사용
- 상수 `FALLBACK_MAX_ATTEMPTS = 2` 추가

**Task 3: 테스트**
- 기존 8개 테스트 유지 (TestCallWithRetryServerError, ClientError, MaxRetriesExceeded)
- `TestCallWithFallback` 클래스 추가 (6개 테스트): 단위 테스트
- `TestChatFallbackIntegration` 클래스 추가 (4개 테스트): chat() 통합 검증
- `TestEmbeddingsRetryIntegration` 확장 (3개 테스트): 임베딩 fallback 미사용 확인
- 총 21개 테스트 전체 통과

### File List
| 파일 | 변경 유형 |
|------|----------|
| `test-agent/app/config.py` | Modified — fallback_llm_model 필드 추가 |
| `test-agent/app/rag_engine.py` | Modified — _call_with_fallback() 추가, chat()에서 사용 |
| `test-agent/tests/test_openai_retry.py` | Modified — fallback 테스트 13개 추가 |

### Change Log
- 2026-04-03: Hotfix 구현 완료 (Dev)

### 품질 검사 결과
- `ruff check`: 3개 파일 통과 (SIM300 자동 수정 1건)
- Docker 테스트: 21/21 passed (test_openai_retry.py)
- 전체 테스트: 30/31 passed — 1개 실패는 기존 환경 변수 설정 불일치 (test_status_before_configure, 이번 변경과 무관)
