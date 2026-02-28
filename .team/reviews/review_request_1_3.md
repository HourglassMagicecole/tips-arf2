# 코드 리뷰 요청 패키지 — Story 1.3 v1

## 변경 요약

Story 1.3 "도메인 예외 계층 및 구조화 로깅 구성" 구현. ARFBaseError 기반 12개 예외 클래스 계층, FastAPI 전역 에러 핸들러(isinstance 기반 HTTP 매핑), structlog 구조화 로깅(30일 로테이션)을 구현하고 create_app에 통합.

## 변경 파일 목록

| 파일 | 변경 유형 | 설명 |
|------|-----------|------|
| `core/exceptions.py` | 수정 (스텁→구현) | ARFBaseError + 모듈별 6개 + 인프라 6개 = 12 예외 클래스 |
| `core/logging.py` | 수정 (스텁→구현) | setup_logging + get_logger (structlog + TimedRotatingFileHandler) |
| `app/error_handlers.py` | 수정 (스텁→구현) | _get_status_code + register_error_handlers (ARFBaseError + Exception) |
| `app/main.py` | 수정 | setup_logging() + register_error_handlers() 호출 추가 |
| `pyproject.toml` | 수정 | acceptance 마커 등록 |
| `tests/acceptance/test_story_1_3_exceptions_logging.py` | 신규 | 인수 테스트 58개 |
| `tests/unit/core/test_exceptions.py` | 신규 | 단위 테스트 52개 |
| `tests/unit/core/test_logging.py` | 신규 | 단위 테스트 18개 |
| `tests/unit/app/test_error_handlers.py` | 신규 | 단위 테스트 14개 |
| `tests/integration/test_error_handlers.py` | 신규 | 통합 테스트 21개 |

## 품질 검사 결과

- lint: All checks passed
- test: 418 passed, 2 failed + 8 errors (Docker 테스트만 — Story 1.1 기존 이슈)
- coverage: 92.36% (핵심 3파일 모두 100%)
- TEA 테스트 리뷰: Approved (91/100), AC 4/4 Complete

## 리뷰 검증 포인트

- [ ] 어댑터 패턴 준수: structlog은 로깅 인프라로 core/에서 직접 사용 허용 (project-context.md 기준)
- [ ] 에러 처리 계층: 12개 예외 클래스가 ARFBaseError 하위이고 전역 핸들러에서 처리되는가
- [ ] isinstance 기반 HTTP 매핑이 ADR-008 매핑 테이블과 정합하는가 (400/429/502/500)
- [ ] 에러 응답이 APIResponse 형식(status, data, error, metadata)인가
- [ ] 미처리 Exception이 500 + 원본 메시지 미노출로 처리되는가
- [ ] structlog 설정: JSON 출력, ISO 타임스탬프, 로그 레벨 필터링, 30일 로테이션
- [ ] create_app 초기화 순서: 로깅→앱생성→CORS→에러핸들러→라우터→헬스체크
- [ ] 의존성 방향: app → core (단방향만 사용)
- [ ] 테스트 커버리지 80% 이상
- [ ] Mock 사용 없음 (내부 모듈 간)

## 참조 문서 (반드시 읽고 정합성 검증에 활용할 것)

- 구현 규칙: `_bmad-output/project-context.md`
- 아키텍처: `_bmad-output/planning-artifacts/architecture.md` (ADR-008: 에러 처리 및 로깅 전략)
- 해당 Story AC: `_bmad-output/planning-artifacts/epics.md` (Story 1.3, lines 204-231)
- 프로젝트 규칙: `CLAUDE.md` (critical_rules, fatal_implications)

## 리뷰 결과 형식

Approved 또는 Changes Requested + 이슈 목록:
- 이슈 N: [심각도 H/M/L] [파일:라인] [설명]
