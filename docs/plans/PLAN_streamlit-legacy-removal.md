# Streamlit 레거시 제거 — 범위 조사 기록

> 조사일 2026-08-19 · **미착수**. M2 재구현과 독립적이라 나중에 진행한다.
> 이 문서는 착수 시 재조사하지 않도록 범위만 기록한 것이다.

---

## 왜 남아 있나

```
2026-03-18  Maintenance Epic 8: Streamlit → Next.js 전환 시작
2026-03-25  frontend/ 마지막 수정 (7405356)
2026-03-27  docker-compose에서 streamlit 서비스 주석 처리 (4bce9f0)
      ~     이후 45개 커밋 동안 frontend/ 관련 작업 0건
```

Epic 8이 "전환"으로 종료되고 **"구버전 제거"가 후속 작업으로 잡히지 않았다.**
의도적으로 남긴 것이 아니라 정리를 안 한 것으로 보인다 (`progress.md`에 제거 관련 항목 없음).

## 현재 비용

- `pytest tests/` 실패 149건 중 **약 50건**이 `tests/unit/frontend/`
- `frontend/` 4,572줄 + `tests/unit/frontend/` 15개 파일이 매 실행마다 수집·실행됨
- `requirements.txt`의 `streamlit`, `plotly`가 이미지에 설치됨
- `Dockerfile.streamlit`, `docker-compose.yml`의 주석 블록이 남아 있음

## 의존 관계 — 완전히 고립되어 있다

`app/`, `core/`, `modules/`, `web/` 어디서도 `frontend/`를 import하지 않는다.
참조하는 곳은 자기 자신과 테스트, 그리고 `pyproject.toml:38`의 커버리지 omit 뿐이다.

`plotly`도 `frontend/` 전용이다 (전수 조사 완료).

---

## 제거 범위 — 두 갈래

### ① 통째 삭제 — 판단 불필요

```
frontend/                    4,572줄
tests/unit/frontend/         15개 파일
Dockerfile.streamlit
docker-compose.yml           주석 처리된 streamlit 블록 (약 20줄)
pyproject.toml:38            커버리지 omit에서 "frontend/*" 제거
requirements.txt:40-41       streamlit, plotly 제거
```

### ② 부분 수정 — 실제 작업량은 여기 있다

**`tests/acceptance/`의 19개 파일이 `frontend`를 참조한다.** 그 안에 테스트 488건.

| 테스트 수 | 파일 |
|---|---|
| 94 | `test_story_1_1_project_skeleton.py` |
| 47 | `test_story_4_7_di_wiring.py` |
| 37 | `test_story_2_7_api_client.py` |
| 34 | `test_story_3_5_api_endpoints.py` |
| 33 | `test_story_4_8_di_wiring.py` |
| 27 | `test_story_3_5_evaluation_dashboard.py` |
| 24 | `test_m3_d4_api_ui_update.py` |
| 23 | `test_story_2_7_data_generation_page.py` |
| 23 | `test_story_4_5_m3_api_client.py` |
| 20 | `test_story_2_8_template_ui.py` |
| 20 | `test_story_4_5_dashboard.py` |
| 18 | `test_story_4_5_charts.py` |
| 18 | `test_story_5_1_dashboard_settings.py` |
| 17 | `test_story_3_9_di_wiring.py` |
| 16 | `test_story_4_5_optimization_ui.py` |
| 15 | `test_story_3_5_evaluation_ui.py` |
| 11 | `test_story_4_8_ui_chart.py` |
| 9 | `test_story_5_3_retry_api.py` |
| 2 | `test_story_4_8_api.py` |

**파일을 통째로 지우면 안 된다.** 대부분은 frontend 외의 것도 함께 검증한다.
예: `test_story_1_1_project_skeleton.py`는 프로젝트 구조 전반을 보면서
`frontend/` 디렉터리 존재와 `requirements.txt`의 `plotly` 항목(`:381`)도 확인한다.

→ 파일마다 **frontend 관련 단정만 골라내야** 한다.

---

## 착수 시 주의

**이 488건 중 상당수는 현재 통과 중이다.** 잘못 건드리면 지금 초록불인 테스트를 깨뜨리고,
회귀 판정의 기준선 자체가 흔들린다.

권장 순서:

1. ① 통째 삭제 대상 중 **`requirements.txt`와 `pyproject.toml`은 마지막에** 손댄다
   (`test_story_1_1_project_skeleton.py:381`이 `plotly` 존재를 단정하므로 먼저 그 단정을 고쳐야 함)
2. `frontend/`와 `tests/unit/frontend/` 삭제 → 실패 149건이 약 99건으로 감소하는지 확인
3. ②의 19개 파일을 하나씩 열어 frontend 관련 단정 제거 → 파일마다 회귀 확인
4. 마지막에 의존성·설정 파일 정리

각 단계마다 실패 목록을 `comm`으로 대조해 **신규 실패 0건**을 확인한다.

---

## 참고 — 전체 실패 149건의 구성

| 분류 | 건수 | 비고 |
|---|---|---|
| Streamlit 레거시 | 50 | 이 문서의 대상 |
| 메트릭 개수 단정 | 29 | `assert len(metrics) == 4` 류. 상수 참조로 바꾸면 재발 방지 |
| RAGAS 반환형 관련 | 34 | |
| M1 검증/전달 관련 | 32 | |
| 기타 | 4 | |

프론트엔드(`vitest`)는 별도로 91건이 실패 중이며, **커밋된 `main` 기준에서도 동일**하다.

`CLAUDE.md`의 커밋 전 전체 품질 게이트(`pytest --cov=...`)는 현재 통과할 수 없는 상태다.
인증 시험 전에는 정리가 필요하다.
