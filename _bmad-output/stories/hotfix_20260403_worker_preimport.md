# Hotfix: Worker 시작 시 RAGAS/AutoRAG 사전 import로 평가 처리 속도 최적화

**ID**: hotfix_20260403_worker_preimport
**Severity**: P1
**Route**: Lightweight
**Date**: 2026-04-03

## 증상

M2 성능 평가 시 매 task마다 AutoRAG/RAGAS import에 ~3초 소요. 100회차 기준 ~5분 낭비.
로그 기준 task received → 첫 LLM 호출까지 ~5초 (목표: 300ms 이내).

## 근본 원인

`core/adapters/ragas_adapter.py`의 `_ensure_imports()`가 매 task 호출 시 lazy import 수행. Worker가 fork로 프로세스를 생성할 때마다 첫 task에서 import 비용 발생.

## AC (수정 기준)

1. Celery worker 시작 시 RAGAS/AutoRAG 모듈을 사전 import
2. `_ensure_imports()`의 기존 guard 로직은 유지 (이미 import된 경우 스킵)
3. LLM 인스턴스 생성, DB 연결 등 상태를 가진 초기화는 변경하지 않음 (기존 lazy 유지)
4. 로그 기준 task received → 첫 LLM 호출 구간이 기존 대비 대폭 감소 확인

## Tasks

- [x] Task 1: Worker 시작 시 RAGAS/AutoRAG 사전 import 로직 추가
- [x] Task 2: 기존 동작 회귀 없음 확인

## Lifecycle Log

### HOTFIX_USER_VERIFY — 2026-04-06 13:34
- Approved — 시스템 처리 시간 ~6초→49ms(2라운드~), RAGAS 사전import+DI캐시+비동기status+Worker분리+커넥션풀+공유이벤트루프+RAGAS_DO_NOT_TRACK


### HOTFIX_IMPL — 2026-04-03 18:38
- celery_app.py에 worker_process_init signal 추가, 테스트 229개 통과


### BUG_TRIAGE — 2026-04-03 18:35
- Severity: P1, Route: lightweight. Worker RAGAS/AutoRAG 사전 import

---

## Dev Agent Record

### Implementation Plan
- `core/tasks/celery_app.py`에 `worker_process_init` signal 핸들러 추가
- 핸들러에서 `RAGASAdapter._ensure_imports()` 호출하여 RAGAS 모듈을 worker 프로세스 시작 시 사전 로드
- import 실패 시 silent pass로 worker 정상 시작 보장

### Completion Notes
- `worker_process_init.connect`로 fork된 자식 프로세스마다 RAGAS import 1회 수행
- `_ensure_imports()`는 global 변수 guard가 있으므로 task 시점에 중복 import 없음
- `worker_max_tasks_per_child=1` 설정으로 매 task마다 새 프로세스가 생성되지만, signal 핸들러가 매번 사전 import 수행
- LLM 인스턴스, DB 연결 등 상태를 가진 초기화는 변경하지 않음

### File List
| 파일 | 변경 유형 |
|------|----------|
| `core/tasks/celery_app.py` | Modified — `worker_process_init` signal 핸들러 추가 |

### Change Log
- `celery.signals.worker_process_init` import 추가
- `preload_ragas_modules()` signal 핸들러 함수 추가 (line 91~107)

### 품질 검사 결과
- `ruff check core/tasks/celery_app.py` — All checks passed
- `pytest tests/ -k "ragas"` — 173 passed (기존 실패 3건은 frontend 모듈 미존재로 무관)
- `pytest tests/ -k "celery_app"` — 56 passed, 회귀 없음
