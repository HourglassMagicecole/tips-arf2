# 인계 — 2026-09-09 작업분 (다음 세션용)

브랜치 `feat/m1-stage1-kolas-profiles`, **미push 10커밋**(10e5599 … 6db87df). 작업 트리 깨끗함.

## 오늘 바꾼 것 (커밋 순)
| 커밋 | 내용 |
|---|---|
| 10e5599 | 계획 재배분 부족 산정 — 목표를 채운 단위의 FAIL은 부족이 아님 (RAG 계획 "부족 2건" 오표시, DB 이력도 비움) |
| a64b0cc | 회차 표·판정 목록은 고른 축의 회차만 |
| 1c31dd1 | **시스템 판정은 "시스템 채점" 버튼으로만 시작, 잠금도 그때.** 10건째 저장은 저장만. POST /judge가 10건 확인(VERDICT_INCOMPLETE)·잠금·재배분·태스크 투입 |
| cb5a905 | 시나리오 판정 기준 9곳 문장 수정(사고 과정 1·2·3, 프롬프트 1·2·3, RED팀 2, 보안 3·RED팀 4) + "지시문"→"시나리오 생성 지시문". **저장소만 — 템플릿에 미반영** |
| 4e4bcb0 | 환경변수 KOLAS_* 6개 → M2_* (.env·.env.example·읽는 코드), 제출 문서의 "KOLAS"→"인증" |
| 59d15a5 | M2 "추천대로 전체 저장" — POST /measurements/{id}/approve-recommendations (페이지 20건이 아니라 전체) |
| 90dec09 | 채점기 grade(…, scenario_id=) — 동시 추천의 로그 라벨 섞임 수정 |
| df5ca94 | M2 채점 진행률 = 서버가 센 채점 건수(summary.scored) |
| bc3a0bb | M3 판 기록 표에 "조합당 평균" 열 |
| 6db87df | 시나리오 생성 지시문 제목에서 KOLAS 삭제 |

## 지금 데이터 상태 (템플릿 "은행 Agent" `bd7ea5eb-9516-4825-9098-483392cbe69d`)
- 프로필 해시(옛 문장): 가이드라인 `ed21bf09` · 지시문 `74d74c87` · 페르소나 `8a7d3798` · 문서 `bd841b34…`(10개)
- RAG: 20회차 완료, 확정 풀 100/100. 사고 과정: R001 judged(F1 0.89, 시스템 FAIL 2건 = 1·10번 계산 정확성). 나머지 축 회차 없음
- M2: RAG 측정 `bf519c2b` awaiting_verdict — 전문가 1건 판정, 추천 99건 저장됨. "추천대로 전체 저장" 한 번이면 99/100 → 채점 가능
- M3: RAG 판 `658b381c`(조합당 106.6초), 프롬프트 판 `5b84d6d2`(14.2초) 완료

## 이어서 할 것 (후보 — 사용자와 하나씩)
1. **가이드라인 CSV·지시문 md 다시 올리기** — 올리면 해시가 바뀌어 RAG 풀 100/100과 두 축 계획이 초기화되고 새 회차부터 새 문장. 인증용 회차 시작 시점에 맞춰 올린다 (`seed-data/kolas/grading_guideline.csv`, `generation_instruction.md`)
2. `docker compose up -d` — 환경변수 이름 변경(M2_*) 반영. 기본값이 같아 안 해도 동작은 같음
3. 화면의 KOLAS 문구(테스트 자동화 "KOLAS 인증 측정" 탭, 최적화 화면 "KOLAS 채점기" 안내), API 경로·오류 코드·파일명은 요청 범위 밖으로 둔 상태
4. 인증 문서(docs/certification, gitignore) — TC2에 "10건째 저장 시 시스템 판정 자동 실행"이라 적혀 있음 → "시스템 채점 버튼으로 시작"으로 고칠 것. 남은 확인 사항: 100회차 평균 F1 산출 스크립트 없음, 100회차 요건 해석(M2 1회 채점·M3 조합 100개), 회차별 F1≥0.9 vs 평균
5. M2 채점기·추천기가 "문서에 없는 내용" 항목에서 문서 전문을 못 봄(M1 판정은 붙임) — S-RAG-013처럼 실제 조항을 인용한 답을 fail로 봄. 바꾸면 Loss 재료가 바뀌는 설계 문제
6. 사용자가 마지막에 grading_guideline.md 38행(사고 과정 **답변 채점 기준** 2번)을 보고 있었음 — 답변 채점 기준 문장 검토가 다음일 수 있음. 오늘은 시나리오 판정 기준만 손봄

## 검사·실행 메모 (전과 같음)
- 파이썬 테스트는 api 컨테이너: `docker compose exec -T api python -m pytest <경로> -q -p no:cacheprovider`. 린트 `uvx ruff check`, `uvx black --check`
- 웹: `cd web && npx vitest run <파일>`, `npx eslint <파일>`. prettier 금지
- 전체 게이트 기준선(옛 자산): ruff 17건(alembic 3·ragas_adapter·perf_evaluation_state·test-agent), black 1(test-agent 테스트), pytest test_m1_service 1건 실패, vitest acceptance 옛 실패
- 가이드라인 문장 원본은 `scripts/kolas_scenarios/guideline.py` VERDICTS → CSV(셀 안 큰따옴표는 `""`) → `python3 scripts/kolas_guideline_to_md.py`
