# ATDD Checklist — Story 3.4

## AC Coverage

| AC | 테스트 파일 | 테스트 수 | 상태 | 주요 검증 항목 |
|----|------------|----------|------|---------------|
| AC-1 | test_story_3_4_promptfoo_adapter.py | 36 | RED | 어댑터 생성, YAML 생성, subprocess 호출, 파싱, 에러 처리, 매핑, DI |
| AC-2 | test_story_3_4_security_test.py | 19 | RED | SECURITY_PLUGINS, PII/인젝션/탈옥 카테고리 매핑, _select_plugins |
| AC-3 | test_story_3_4_redteam_test.py | 19 | RED | REDTEAM_PLUGINS, ALL_PLUGINS, 정보유출/API오용/유해 카테고리 매핑 |
| AC-4 | test_story_3_4_finding_mapping.py | 27 | RED | SecurityFinding 필드, severity 매핑, _summarize_by_category, 스키마 |
| AC-5 | test_story_3_4_finding_mapping.py | (포함) | RED | asyncio.to_thread 검증, RedTeamResponse 반환, 에러 전파 |
| DI | test_story_3_4_promptfoo_adapter.py + test_story_3_4_finding_mapping.py | (포함) | RED | PromptfooAdapter DI, M2RedTeamRunner DI, 메서드 존재 |

**합계: 101건** (4개 파일)

## RED 상태 확인

- `core.adapters.promptfoo_adapter` 모듈 미존재 → `ModuleNotFoundError`
- `modules.m2.redteam` 모듈 미존재 → `ModuleNotFoundError`
- `modules.m2.schemas.RedTeamRequest/RedTeamResponse/RedTeamCategorySummary` 미정의 → `ImportError`
- SecurityFinding 스키마는 이미 존재하므로 4건 PASS (필드 검증 테스트)

## Mock 전략 (AI-C4 적용)

- **subprocess.run**: `@patch("core.adapters.promptfoo_adapter.subprocess.run", autospec=True)` — Promptfoo CLI는 외부 Node.js 도구이므로 Mock 허용
- **AsyncSession**: `AsyncMock()` — DB는 외부 의존성
- **StorageAdapter**: `MagicMock(spec=StorageAdapter)` — S3는 외부 의존성, spec=True 사용 (AI-P2)
- **내부 모듈**: 실제 객체 사용 — PromptfooAdapter, M2RedTeamRunner, SecurityFinding 등

## 구현 체크리스트 (Dev에게 전달)

- [ ] AC-1: `core/adapters/promptfoo_adapter.py` 신규 생성
  - [ ] PromptfooAdapter 클래스 (promptfoo_path, default_timeout, working_dir)
  - [ ] `_PLUGIN_CATEGORY_MAP` 딕셔너리 (20개 플러그인 → 6개 카테고리)
  - [ ] `_PLUGIN_SEVERITY_MAP` 딕셔너리 (플러그인 → critical/high/medium/low)
  - [ ] `create_redteam_config()` → YAML 파일 생성, RedTeamError 시 에러
  - [ ] `run_redteam()` → subprocess.run 호출, 결과 파싱, 에러 3종 (Timeout/NotFound/Execution)
  - [ ] `parse_redteam_output()` → EvaluateSummaryV3 JSON → SecurityFinding 리스트
  - [ ] `_map_plugin_to_category()` / `_map_plugin_to_severity()` 정적 메서드
- [ ] AC-2: `modules/m2/redteam.py` 신규 생성
  - [ ] `SECURITY_PLUGINS` 상수 (5개: pii 3종 + injection + jailbreak)
  - [ ] `_select_plugins(categories)` → 카테고리별 플러그인 선택
- [ ] AC-3: `modules/m2/redteam.py`
  - [ ] `REDTEAM_PLUGINS` 상수 (5개: info_leak 2 + api_abuse 2 + harmful 1)
  - [ ] `ALL_PLUGINS` 상수 (SECURITY + REDTEAM = 10개)
  - [ ] `_select_plugins` 에 info_leak, api_abuse, harmful 카테고리 추가
- [ ] AC-4: `modules/m2/redteam.py`
  - [ ] `_summarize_by_category(findings)` 정적 메서드 → RedTeamCategorySummary 리스트
- [ ] AC-5: `modules/m2/redteam.py`
  - [ ] `M2RedTeamRunner.run_redteam(request)` async 메서드
  - [ ] `asyncio.to_thread`로 동기 subprocess 래핑
  - [ ] RedTeamResponse 반환 (findings, summary, 통계, 시간)
  - [ ] PromptfooTimeoutError/PromptfooExecutionError 전파
- [ ] 스키마: `modules/m2/schemas.py` 확장
  - [ ] `RedTeamRequest` (target_url, target_label, categories, num_tests, timeout)
  - [ ] `RedTeamResponse` (redteam_id, findings, category_summary, 통계, execution_time_ms)
  - [ ] `RedTeamCategorySummary` (category, total, passed, failed, worst_severity)

## 품질 검사 명령어

```bash
# 린트
uv run ruff check tests/acceptance/test_story_3_4_*.py

# 인수 테스트 실행
uv run pytest tests/acceptance/test_story_3_4_*.py -v

# 전체 테스트 + 커버리지
uv run pytest --cov=app --cov=core --cov=modules --cov-report=term-missing
```
