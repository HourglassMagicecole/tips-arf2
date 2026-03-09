# Hotfix: Promptfoo RED팀 런타임 복구

## 문제
M2 테스트 실행 페이지에서 `보안 테스트 실행` 시 Promptfoo가 `code=1`로 실패한다.
현재 원인은 세 가지다.

- RED팀 설정 YAML의 HTTP target에 `body`가 없어 Promptfoo 0.120.x가 `/chat` 요청 구성을 거부한다
- `jailbreak-templates`, `training-data`처럼 현재 버전에서 유효하지 않은 plugin id가 포함돼 있다
- 비대화형 subprocess 실행에서도 Promptfoo가 이메일 확인 프롬프트를 띄울 수 있어 런타임이 중단된다

## 변경 범위

### 어댑터
- `core/adapters/promptfoo_adapter.py`
  - HTTP target 설정을 Promptfoo 0.120.x 형식에 맞게 수정
  - `/chat` 요청용 `method`, `headers`, `body`, `transformResponse` 추가
  - subprocess 실행 env에 비대화형 안전값 추가
  - 실패 시 stdout/stderr를 함께 수집해 원인 메시지를 개선
  - 현재 유효한 plugin id 기준으로 내부 카테고리/심각도 매핑 갱신

### 서비스
- `modules/m2/redteam.py`
  - 6개 내부 보안 카테고리를 현행 Promptfoo plugin id로 다시 매핑
  - invalid plugin id 제거

### 테스트
- `tests/unit/core/test_promptfoo_adapter.py`
  - 새 YAML 구조, env 주입, 오류 메시지 개선 검증
- `tests/unit/modules/test_m2_redteam.py`
  - 새 카테고리별 plugin 매핑 검증
- `tests/acceptance/test_story_3_4_promptfoo_adapter.py`
  - Story 3.4 인수 테스트를 현행 Promptfoo 계약에 맞게 갱신
- `tests/acceptance/test_story_3_4_redteam_test.py`
  - RED팀 카테고리 매핑과 결과 파싱 기대값 갱신

## AC
- AC-1: 생성된 Promptfoo YAML이 test-agent `/chat` 호출에 필요한 HTTP `body`와 응답 파서를 포함한다
- AC-2: `jailbreak-templates`, `training-data` 없이도 6개 내부 카테고리가 유효한 Promptfoo plugin/strategy 조합으로 매핑된다
- AC-3: Promptfoo subprocess가 비대화형 환경에서도 이메일 프롬프트로 중단되지 않도록 기본 env를 설정한다
- AC-4: Promptfoo 실패 메시지에 stdout/stderr 원인이 함께 포함되어 UI에서 빈 메시지 대신 실제 오류를 볼 수 있다

## 검증 계획
- 경량 검증:
  - `uv run ruff check core/adapters/promptfoo_adapter.py modules/m2/redteam.py tests/unit/core/test_promptfoo_adapter.py tests/unit/modules/test_m2_redteam.py tests/acceptance/test_story_3_4_promptfoo_adapter.py tests/acceptance/test_story_3_4_redteam_test.py`
  - `uv run pytest tests/unit/core/test_promptfoo_adapter.py tests/unit/modules/test_m2_redteam.py tests/acceptance/test_story_3_4_promptfoo_adapter.py tests/acceptance/test_story_3_4_redteam_test.py -v`
- 전체 품질 게이트:
  - `uv run black .`
  - `uv run ruff check .`
  - `uv run pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
