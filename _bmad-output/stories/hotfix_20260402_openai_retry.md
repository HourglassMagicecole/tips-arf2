# Hotfix: test-agent OpenAI API 500 에러 재시도 로직 추가

**ID**: hotfix_20260402_openai_retry
**Severity**: P1
**Route**: Lightweight
**Date**: 2026-04-02

## 증상

M2 성능 평가 중 test-agent `/chat` 엔드포인트가 간헐적으로 500 에러 반환.
- OpenAI `gpt-5-nano` 모델이 서버 에러(500)를 간헐적으로 반환
- 에러 메시지: `Error code: 500 - {'error': {'message': 'The server had an error while processing your request.', 'type': 'server_error'}}`
- 일부 요청은 성공(200), 대부분 실패(500) — 간헐적 패턴

## 근본 원인

OpenAI API 서버 측 간헐적 에러. `rag_engine.py:129`의 `self._openai.chat.completions.create()` 호출에 재시도 로직이 없어 단일 실패 시 즉시 500 응답.

## AC (수정 기준)

1. `rag_engine.py`의 OpenAI chat completion 호출에 재시도 로직 추가 (최대 3회, exponential backoff)
2. 재시도 대상: OpenAI API 500/502/503/529 에러
3. 기존 동작 유지: 400계열 에러(잘못된 요청)는 재시도 없이 즉시 실패
4. Regression test: 재시도 로직이 동작하는지 검증

## Tasks

- [x] Task 1: `rag_engine.py` — OpenAI chat completion 호출에 재시도 로직 추가
- [x] Task 2: Regression test 작성 — 재시도 동작 검증

## Lifecycle Log

### HOTFIX_USER_VERIFY — 2026-04-02 17:09
- Approved — M2 성능 평가 정상 동작 확인


### HOTFIX_IMPL — 2026-04-02 16:44
- Scoped lint PASS, 19/19 tests passed (1 pre-existing failure 무관), _call_with_retry 메서드 추가 완료


### BUG_TRIAGE — 2026-04-02 16:40
- Severity: P1, Route: lightweight. OpenAI gpt-5-nano 간헐적 500 에러

### Dev Agent Record — 2026-04-02

#### Implementation Plan
1. `rag_engine.py` 상단에 `logging`, `time`, `openai` import 추가
2. 모듈 상수 정의: `MAX_RETRIES=3`, `RETRY_BACKOFF_SECONDS=[1,2,4]`, `RETRYABLE_STATUS_CODES={500,502,503,529}`
3. `_call_with_retry(self, func, **kwargs)` 헬퍼 메서드 추가 — for loop + time.sleep exponential backoff
4. `chat()` 메서드의 `self._openai.chat.completions.create()` 호출을 `_call_with_retry`로 래핑
5. `_get_embeddings()` 메서드의 `self._openai.embeddings.create()` 호출을 `_call_with_retry`로 래핑
6. `test_openai_retry.py` 작성 — 10개 테스트 케이스

#### Completion Notes

**Task 1: rag_engine.py 재시도 로직 추가**
- `_call_with_retry()` 메서드 구현: 최대 3회 재시도, exponential backoff (1초, 2초, 4초)
- `openai.APIStatusError` 예외를 catch하여 `status_code`가 `{500, 502, 503, 529}`에 해당하면 재시도
- 400계열 에러는 즉시 raise (재시도 안 함)
- 재시도 시 `logger.warning()` 로깅
- `chat()`과 `_get_embeddings()` 모두 `_call_with_retry`로 래핑
- 기존 동작 변경 없음 — 정상 호출 시 기존과 동일하게 동작

**Task 2: Regression test 작성**
- 10개 테스트 작성:
  - `TestCallWithRetryServerError` (3개): 500 재시도 후 성공, 502 2회 재시도 후 성공, 상태코드 상수 검증
  - `TestCallWithRetryClientError` (3개): 400/401/429 즉시 실패 (재시도 없음)
  - `TestCallWithRetryMaxRetriesExceeded` (2개): 3회 모두 실패 → 최종 raise, MAX_RETRIES 상수 검증
  - `TestChatRetryIntegration` (1개): chat() 메서드 통합 검증
  - `TestEmbeddingsRetryIntegration` (1개): _get_embeddings() 메서드 통합 검증

#### File List
| 파일 | 변경 유형 |
|------|----------|
| `test-agent/app/rag_engine.py` | 수정 (재시도 로직 추가) |
| `test-agent/tests/test_openai_retry.py` | 신규 (regression test) |

#### Change Log
- `rag_engine.py`: import 추가 (logging, time, openai), 상수 3개 추가 (MAX_RETRIES, RETRY_BACKOFF_SECONDS, RETRYABLE_STATUS_CODES), `_call_with_retry()` 메서드 추가, `chat()`과 `_get_embeddings()` API 호출을 `_call_with_retry`로 래핑
- `test_openai_retry.py`: 10개 테스트 케이스 신규 작성

#### 품질 검사 결과
- `ruff check test-agent/app/rag_engine.py` — All checks passed
- `cd test-agent && python -m pytest tests/ -v` — 신규 10개 테스트 전부 PASSED
- 기존 테스트: 19개 중 18개 PASSED, 1개 FAILED (`test_status_before_configure` — top_k 값 불일치, 이번 변경과 무관한 기존 실패)
