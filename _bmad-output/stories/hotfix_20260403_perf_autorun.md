# Hotfix: M1/M2 성능 평가 자동 실행 기능

**ID**: hotfix_20260403_perf_autorun
**Severity**: P1
**Route**: Lightweight
**Date**: 2026-04-03

## 증상

M1/M2 성능 평가 100회차를 진행하려면 매 라운드마다 수동 클릭 필요 (최소 200번 이상).

## 해결 방향

"자동 실행" 버튼 추가 — 한 번 누르면 현재 라운드부터 마지막까지 자동 연속 진행. "중지" 버튼으로 현재 라운드 완료 후 정지.

## AC (수정 기준)

1. M1 PerfEvaluationTab: "측정 시작" 옆에 "자동 실행" 버튼 추가
2. M2 M2PerfEvaluationTab: "측정 시작" 옆에 "자동 실행" 버튼 추가
3. 자동 실행 중 "중지" 버튼 표시 — 현재 라운드 완료 후 정지, 수동 모드 복귀
4. 자동 실행 흐름:
   - M1: generate → benchmark → next round → 반복 (isComplete까지)
   - M2: collect responses → auto eval → next round → 반복 (isComplete까지)
5. 에러 발생 시 자동 실행 중단, 에러 메시지 표시
6. 자동 실행 중에도 DB 상태 저장 (기존 로직 유지)
7. 백엔드 변경 없음 — 프론트엔드만 수정

## Tasks

- [ ] Task 1: M1 `PerfEvaluationTab.tsx` — 자동 실행/중지 로직 + UI 버튼 추가
- [ ] Task 2: M2 `M2PerfEvaluationTab.tsx` — 자동 실행/중지 로직 + UI 버튼 추가

## Lifecycle Log

### HOTFIX_USER_VERIFY — 2026-04-03 18:31
- Approved — M1/M2 자동 실행 정상 동작 확인, M2 클로저 stale 이슈 수정 포함


### HOTFIX_IMPL — 2026-04-03 16:15
- M1/M2 자동 실행 구현 완료, Next.js 빌드 PASS


### BUG_TRIAGE — 2026-04-03 16:11
- Severity: P1, Route: lightweight. M1/M2 성능 평가 자동 실행 버튼 추가
