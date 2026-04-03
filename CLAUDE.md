# tips-arf2 — 프로젝트 설정

<law>
project-orchestrator 스킬이 활성화된 상태에서는, 매 응답 시작에 반드시 상태 표시줄 2줄을 출력한다:
```
[{Phase}/{Epic}/{Story}] {STATE} | {auto|semi-auto} | Next: {action}
⛔ {현재 상태의 핵심 리마인더 1줄}
```
예외 없음. 컨텍스트 압축 후에도 이 규칙은 유지된다.
</law>

> 이 파일은 프로젝트 루트의 `CLAUDE.md`로 배포됩니다.
> 팀 오케스트레이션 절차는 `project-orchestrator` 스킬에서 관리한다 (`/project-orchestrator` 호출 시 활성화).
> 이 파일에는 **워크플로우 절차와 실행 명령어**만 포함한다.
> 기술 규칙, 코드 패턴, 아키텍처 규칙, 금지사항은 `_bmad-output/project-context.md`를 참조.

---

## 프로젝트 개요

AI Agent의 신뢰성을 체계적으로 평가하고 최적화하기 위한 통합 웹 애플리케이션 (tips-arf2)

**필수 참조 문서** (bmad 표준 경로):
- `_bmad-output/project-context.md` — 기술스택, 아키텍처 규칙, 코드 패턴, 금지사항, 테스트 규칙, 디렉토리 구조
- `_bmad-output/planning-artifacts/architecture.md` — 아키텍처 설계
- `_bmad-output/planning-artifacts/epics.md` — Epic/Story 분해
- `_bmad-output/prd.md` — 제품 요구사항

---

## 핵심 개발 원칙

<critical_rules>
MANDATORY: 모든 코드 변경 전:
1. 변경 계획을 발표하고 승인 대기
2. 작업 중 (STORY_IMPL, STORY_FIX): 변경 범위 기준 경량 검사 필수 (전체 품질 게이트 실행 금지)
   - 변경 파일 린트: `ruff check path/to/changed_file.py`
   - 관련 테스트만: `pytest tests/unit/path/to/test_file.py -v`
3. 커밋 전 (STORY_COMPLETE): 전체 품질 게이트 — 이 시점에서만 전체 스위트 실행
   - `black .`
   - `ruff check .`
   - `pytest --cov=app --cov=core --cov=modules --cov-report=term-missing`
4. 기존 테스트 회귀 없음 확인 후 결과 명시적 보고
※ Hotfix/Maintenance 시에는 전체 품질 게이트 대신 경량 검사만 수행한다 (maintenance-states.md 참조)
※ 아키텍처 규칙과 금지사항은 `_bmad-output/project-context.md` 참조
</critical_rules>

---

## Quick Reference Commands

<common_tasks>

### 일상 개발
```bash
docker compose up -d
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
streamlit run frontend/app.py --server.port 8501
celery -A core.tasks.celery_app worker -Q default,generation,evaluation,optimization -l info
alembic revision --autogenerate -m "description"
alembic upgrade head
```

### 작업 중 경량 검사 (필수 — 커밋 전까지는 이것만 실행)
```bash
ruff check path/to/changed_file.py
pytest tests/unit/path/to/test_file.py -v
```

### 전체 품질 게이트 (커밋 전 필수)
```bash
black .
ruff check .
pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```
</common_tasks>

---

## System Reminders

<system_reminder>
모든 응답 전: (1) 작업 유형 확인 (2) `_bmad-output/project-context.md` 규칙 준수 확인 (3) 품질 검사 범위 명시 (4) 완료 시 결과 보고
</system_reminder>
