# Hotfix: M3 AutoRAG subprocess OOM Kill (exit code=-9)

**ID**: hotfix_20260401_m3_oom_kill
**Severity**: P1
**Route**: Lightweight
**Date**: 2026-04-01

## 증상

M3 최적화 실행 시 AutoRAG evaluate subprocess가 exit code -9 (SIGKILL)로 종료됨.
- combo_index=89에서 발생
- Worker 로그: `autorag_optimization_failed error='autorag evaluate 실패 (code=-9)'`

## 근본 원인

`core/adapters/autorag_adapter.py:1044`에서 `subprocess.run(capture_output=True)`가 AutoRAG의 모든 stdout/stderr를 메모리에 버퍼링.
AutoRAG는 각 노드마다 상세 로그를 대량 출력하며, Celery worker concurrency=4에서 여러 subprocess가 동시 실행되면 메모리가 누적되어 OS의 OOM Killer가 프로세스를 SIGKILL.

## AC (수정 기준)

1. `capture_output=True`를 제거하고, stdout/stderr를 파일 또는 DEVNULL로 리다이렉트
2. 기존 에러 핸들링(returncode != 0 시 stderr 읽기)이 계속 동작하도록 보장
3. Regression test: subprocess.run 호출 시 capture_output=True가 사용되지 않는지 검증

## Tasks

- [x] Task 1: `autorag_adapter.py` — `subprocess.run` 호출에서 `capture_output=True` 제거, stdout/stderr를 로그 파일 또는 DEVNULL로 변경
- [x] Task 2: 에러 발생 시 stderr 내용을 로그 파일에서 읽도록 에러 핸들링 수정
- [x] Task 3: Regression test 작성 — subprocess 호출 옵션 검증

## Dev Agent Record

### Implementation Plan
- `capture_output=True` 제거 → stdout을 `subprocess.DEVNULL`, stderr를 `tempfile.NamedTemporaryFile`로 리다이렉트
- 에러 발생 시(returncode != 0) `Path(stderr_path).read_text(errors='replace')`로 stderr 내용 읽기
- `finally` 블록에서 임시 파일 정리 (`Path.unlink(missing_ok=True)`)

### Completion Notes
- **Task 1-2**: `core/adapters/autorag_adapter.py` 라인 1044-1066 수정 완료
  - `capture_output=True` 제거
  - stdout → `subprocess.DEVNULL` (AutoRAG INFO 로그 버림)
  - stderr → 임시 파일 (`_autorag_stderr.log` suffix)로 리다이렉트
  - 에러 핸들링: bytes decode 로직 → `Path.read_text()` 기반으로 교체
  - stdout_text 관련 코드 제거 (stderr만 사용)
- **Task 3**: `tests/unit/core/test_autorag_adapter_optimization.py`에 `TestSubprocessNoCapture` 클래스 추가 (4개 테스트)
  - `test_no_capture_output_in_subprocess_call` — capture_output 키워드 부재 확인
  - `test_stdout_is_devnull` — stdout=DEVNULL 확인
  - `test_stderr_redirected_to_file` — stderr가 파일 객체인지 확인
  - `test_nonzero_returncode_reads_stderr_from_file` — 실패 시 stderr 파일 내용이 에러 메시지에 포함되는지 확인
- **품질 검사**: ruff check 통과, 39/39 테스트 통과 (기존 35 + 신규 4)

### File List
- `core/adapters/autorag_adapter.py` — 수정 (subprocess.run 호출 변경)
- `tests/unit/core/test_autorag_adapter_optimization.py` — 수정 (regression 테스트 4개 추가)

### Change Log
- 2026-04-01: Hotfix — subprocess capture_output=True 제거, 파일 기반 stderr 캡처로 OOM 방지

## Lifecycle Log

### HOTFIX_USER_VERIFY — 2026-04-03 09:22
- Approved — M3 최적화 OOM 없이 정상 동작 확인


### HOTFIX_IMPL — 2026-04-01 22:46
- Scoped lint PASS, 39/39 tests passed, capture_output 제거 완료

<!-- 리더가 상태 전환마다 추가 -->

### BUG_TRIAGE — 2026-04-01 13:45
- Severity: P1, Route: lightweight
- Root cause: capture_output=True → 메모리 버퍼링 → OOM Kill

### HOTFIX_IMPL — 2026-04-01
- 3개 Task 모두 완료, 39/39 테스트 통과, ruff check 통과
- Scoped quality check: lint ✅, related tests 39 passed
