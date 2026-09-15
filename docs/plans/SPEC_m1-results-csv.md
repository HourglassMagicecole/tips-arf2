# SPEC — M1 결과 CSV 내려받기 (TC1 시간 · TC2 정확도)

> 2026-09-16. 사전 테스트 피드백: 회차별 시간·정확도 결과를 CSV로 받고 싶다. 회차 1건 = 1행.

## 결정

1. **시각 4개는 새 회차부터** 기록한다. 이미 만든 회차는 빈칸(추정값 안 넣음).
2. **템플릿 전체 축**을 한 파일에. TC1용·TC2용 각 1개.
3. 시각은 **KST 고정**(`Asia/Seoul`, `+09:00` 붙은 ISO 문자열). 컨테이너 TZ(지금 UTC)와 무관.
4. 양성 = PASS (기존 `agreement()` 규약 그대로). CSV 첫 행에 주석으로 명시.

## 변경

### 1. 시각 기록 — `core/tasks/m1_tasks.py` `_async_run_round`
생성 완료 시점 벽시계(`datetime.now(KST)`)를 `succeeded_at`으로 잡고, monotonic 값과의 차로 역산:
- `received_at = succeeded_at − total_s`
- `llm_started_at = succeeded_at − (now_mono − 첫 LLM 시작)`, `llm_ended_at = succeeded_at − (now_mono − 마지막 LLM 끝)`

`timing` JSON(이미 있는 열)에 네 키를 넣는다. DB 변경 없음.

### 2. API — `GET /api/v1/m1/templates/{template_id}/results?kind=timing|agreement`
`RoundService.result_rows(template_id, kind)` → `_file_response`(BOM 포함 CSV). 축·회차 순.

- `timing`: `axis, round_no, round_id, received_at, succeeded_at, llm_started_at, llm_ended_at, total_ms, llm_ms, system_ms, per_item_ms`
- `agreement`: `axis, round_no, round_id, item_count, expert_pass, expert_fail, system_pass, system_fail, tp, fp, fn, tn, precision, recall, f1`. 첫 행 `# 양성=PASS …` 주석.

없는 값은 빈칸(실패 회차의 시간, 채점 전 회차의 tp 이후).

### 3. 화면 — `web/components/m1/RoundPanel.tsx`
상단에 "결과 CSV: 시간 · 정확도" 링크 2개. 기존 회차 CSV와 같은 `<a download>`.

### 4. 테스트
- 시각 역산: `timing`에 네 키가 KST(`+09:00`)로 들어가는지 1건.
- `result_rows`: 옛 회차(시각 없음)·채점 전 회차가 빈칸으로 나오는지 1건.
