# M3 KOLAS 5단계 (뒤집힘 재검토·개선도 확정) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox 문법.

**Goal:** PLAN_m3-kolas-redesign.md §5의 [4][5] — 이전(M2 전문가 판정)과 이후(best 조합의 terra 판정)를 대조해 뒤집힌 건을 전문가가 재검토하고, 최종 실패 건수로 개선도를 확정한다.

**Architecture:** 예선=결승이 같은 judge(terra)이므로 **best 조합의 예선 verdicts가 곧 이후 판정** — 재수집 없음 (전제 6 해소: 이후 수집 = 탐색 중 1회). 순수 로직(`flip_review.py`)과 API 4개(start/조회/건별 판정/complete)로 구성, 진행 상태는 `optimization_runs.flip_review`(JSONB)에. 건별 판정 즉시 저장(M2 판정 절차와 같은 철학).

**Out of scope:** 재검토 UI 화면(후속 — M2 판정 화면 패턴 재사용 예정), 구 RAGAS 정리.

## 핵심 규칙

- **기준 집합 = 판이 실제로 시험한 시나리오 집합**(best trial verdicts의 scenario_id들). 근거 측정의 전문가 판정을 이 집합으로 좁혀 대조한다 — 판이 부분집합만 돌렸다면 분모(이전 실패)도 같은 집합에서 센다 (그래야 이전/이후가 같은 문제지).
- 판의 시나리오 중 전문가 판정이 없는 건이 있으면 시작 전에 세운다 (`KOLAS_REVIEW_EXPERT_MISSING`).
- 뒤집힘 = 이전(전문가) ≠ 이후(시스템). **양방향 모두** 재검토 대상, 최종 판정 = 전문가. 뒤집히지 않은 건 = 시스템 판정 확정.
- 개선도 = `kolas_metrics.calculate_improvement(baseline_fail, final_fail)` — 기존 2단계 함수 소비.
- 근거 측정 연결: LLM 판은 config_json.source_measurement_id(이미 있음), RAG 판은 `RAGTrackStartRequest.source_measurement_id` 추가 + frozen config에 박제.

## Tasks

### Task A: 순수 로직 — `modules/m3/flip_review.py`
- `detect_flips(expert_before: dict[str,str], system_after: dict[str,bool]) -> list[dict]` — system_after의 키 집합 기준, expert 누락 시 에러, 뒤집힌 건 [{scenario_id, direction, system_verdict, expert_verdict:None}] (scenario_id 정렬)
- `finalize_fail_counts(expert_before, system_after, review_verdicts: dict[str,str]) -> dict` — {baseline_fail_count, final_fail_count, undecided:[…]}; 미결 뒤집힘이 남으면 에러(`KOLAS_REVIEW_INCOMPLETE`), review_verdicts에 뒤집히지 않은 건이 섞여도 무시하지 않고 에러(조작 방지)
- Test: fail→pass 인정/기각, pass→fail 인정/기각, 미결 잔존, 전문가 누락, 부분집합 분모

### Task B: API 4개 (`app/api/v1/m3.py` + 스키마)
- `POST /optimization/{run_id}/review/start` — run(completed, best_trial_id 有) → best trial verdicts + 근거 측정 expert 판정 로드 → detect_flips → `flip_review = {status, source_measurement_id, items:[{scenario_id, direction, system_verdict, expert_verdict, decided_at}]}` 저장. 뒤집힘 0건이면 즉시 확정까지.
- `GET /optimization/{run_id}/review` — items + 화면 재료(질의·판정 기준·이후 응답·시스템 이유) — verdicts와 시나리오 join
- `POST /optimization/{run_id}/review/verdict` — {scenario_id, expert_verdict} 건별 즉시 저장
- `POST /optimization/{run_id}/review/complete` — 전 건 판정 시 finalize_fail_counts → calculate_improvement → run 갱신(baseline/final_fail_count, improvement_rate, improvement_basis="expert_baseline", meets_improvement_target, flip_review.status="completed")
- RAGTrackStartRequest에 source_measurement_id 추가(+rag_optimize frozen config)
- Test: 순수 로직은 A에서 소진, 라우트는 등록 수준 + 실물 스모크로 검증

### Task C: 실물 스모크
- 기존 보안 축 스모크 run(예선 verdicts 저장됨) × 근거 측정(46b32abd)으로 start→조회→건별 판정→complete 전 과정 실행, 개선도·meets가 run에 박히는지 확인 → PLAN 기록

## 검증
- 태스크별 경량 검사, 마지막에 전체 스위트 **기준선(177) 숫자 대조 후** 커밋 (4단계 실수 재발 방지: 검증과 커밋을 한 체인에 묶지 않는다)
