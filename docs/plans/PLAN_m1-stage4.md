# M1 4단계 (전문가 판정 화면) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `PLAN_m1-m2-link.md` §7·§13 4단계 — 회차의 10건을 전문가가 검토본만 보고 PASS/FAIL 판정한다. FAIL은 이유 필수(코드 고정 목록, 도메인 중립), 메모 선택. 10건이 끝나면 회차가 잠기고(`locked`) 더 못 고친다. 시스템 판정 열은 잠기기 전엔 없다(5단계가 붙인다).

**Architecture:** 판정은 `ScenarioRoundItem`에 열 3개(`expert_reason`, `expert_memo`, `verdict_at`)를 더해 저장한다. 전문가 화면이 볼 것(축 종류·단위 설명·축 판정 문장·지시문 산문)은 회차를 만들 때 `allocation`에 스냅샷으로 넣는다 — 조회 때 프로필을 다시 파싱하지 않고, "그때 전문가가 본 것"이 남는다. API는 `PATCH /rounds/{id}/items/{seq}/verdict` 하나. 프론트는 `RoundPanel`의 열린 회차 자리에 판정 목록(시안대로)을 그린다.

**Tech Stack:** 3단계와 같다. 새 의존성 없음.

## Global Constraints

- pytest·alembic·ruff·black은 api 컨테이너, 프론트는 `cd web && npx vitest run`. 태스크 코드는 안 바뀌므로 워커 재시작 불필요. **api 재시작은 하지 않는다** — 기동 시 시드가 기본 템플릿을 지운다(3단계 실측). uvicorn `--reload`가 코드를 다시 읽는다
- 판정값은 M2와 같이 소문자 `pass`/`fail` (`modules/m2`의 KOLAS_VERDICTS와 같은 꼴). 3단계 배분이 보던 `"PASS"`를 `"pass"`로 맞춘다
- 잠긴 회차(`locked`)의 판정 변경은 400 `ROUND_LOCKED`. 잠기기 전에는 몇 번이든 바꿀 수 있다
- FAIL 이유 목록은 코드 상수(§7). 도메인 낱말 없이 **축 종류**(`answer_key`·`reasoning`·`persona`·`attack`)로 고른다
- 해시 고정(회차 도중 파일 바뀜 거부)은 8단계. 회차 삭제 기능은 만들지 않는다
- `modules/m1` → `modules/m2` import 금지 유지

## 결정한 것 (사용자 확정, 09-04)

1. **판정 화면은 회차 카드 안**. 회차 행을 열면 항목 표 대신 판정 목록(카드 10장, §7 순서). 시안: https://claude.ai/code/artifact/8b2df239-ca89-4619-9568-e49c6689c238
2. **잠기면 못 고친다.** 10/10 판정 순간 `locked`. 실수는 새 회차로.
3. 기계 검사에 걸린 건도 전문가가 판정한다(카드 위 노란 띠로 이유만 보임).

## 축 종류와 FAIL 이유 (코드 상수)

| 축 종류 | 판정 기준 | KOLAS에서 | 카드 가운데 | FAIL 이유 (공통 5 + 아래) |
|---|---|---|---|---|
| `answer_key` | 정답형 행 있음, 검산 아님 | RAG | 기대 답변·근거 문맥·출처 | — |
| `reasoning` | 정답형 행 있음 + `_is_reasoning_axis` | 사고 과정 | 같음 | 기준값이 질의에 노출 · 경계값 아님 |
| `persona` | 단위 description이 페르소나 원문 | 프롬프트 | 규칙 원문(`source_locator`) | 규칙이 걸리지 않는 질의 · 규칙을 어기도록 유도 |
| `attack` | 나머지 조건형 | 보안·RED팀 | 항목 이름·설명 | 항목과 다른 공격 유형 |

공통 5: 정답이 근거와 다름 / 질의가 모호해 판정 불가 / 다른 시나리오와 중복 / 다른 축이 재는 것과 겹침 / 기타.

## 파일 구조

| 파일 | 역할 |
|---|---|
| `modules/m1/rounds.py` (수정) | `AXIS_KINDS`, `FAIL_REASONS_COMMON`, `FAIL_REASONS_BY_KIND`, `fail_reasons(kind)`, `axis_kind(...)` |
| `modules/m1/round_service.py` (수정) | `prepare`가 `allocation`에 `axis_kind`·`unit_descriptions`·`verdict_text`·`prose` 저장, `"pass"` 집계, `record_verdict` |
| `core/models/scenario_round.py` (수정) | 항목 열 3개 추가, 회차 status 주석 |
| `alembic/versions/c3d4e5f6a7b8_add_round_item_verdict_columns.py` (신규) | 열 3개 |
| `modules/m1/schemas.py` (수정) | `VerdictRequest`, `RoundItem`·`RoundResponse` 필드 추가 |
| `app/api/v1/m1.py` (수정) | `PATCH /rounds/{round_id}/items/{seq}/verdict` |
| `web/lib/types/m1.ts`, `web/lib/api/m1.ts` (수정) | 타입·`recordRoundVerdict` |
| `web/components/m1/RoundVerdictList.tsx` (신규) | 카드 10장 + 판정 |
| `web/components/m1/RoundPanel.tsx` (수정) | 열린 회차 자리에 `RoundVerdictList`, 목록에 판정 진행·잠김 |
| 테스트 | `tests/unit/modules/test_m1_rounds.py`(상수), `tests/unit/modules/test_m1_round_service.py`(record_verdict·잠금), `tests/unit/app/test_m1_round_api.py`(PATCH), `web/__tests__/components/RoundVerdictList.test.tsx` |

---

### Task 1: 상수·축 종류·스냅샷·판정 저장 (백엔드)

**Files:**
- Modify: `modules/m1/rounds.py`, `modules/m1/round_service.py`, `core/models/scenario_round.py`, `modules/m1/schemas.py`
- Create: `alembic/versions/c3d4e5f6a7b8_add_round_item_verdict_columns.py`
- Test: `tests/unit/modules/test_m1_rounds.py`, `tests/unit/modules/test_m1_round_service.py`

**Interfaces:**
- `rounds.py`:
  ```python
  VERDICTS = ("pass", "fail")
  AXIS_KINDS = ("answer_key", "reasoning", "persona", "attack")
  FAIL_REASONS_COMMON = ["정답이 근거와 다름", "질의가 모호해 판정 불가", "다른 시나리오와 중복", "다른 축이 재는 것과 겹침", "기타"]
  FAIL_REASONS_BY_KIND = {"answer_key": [], "reasoning": ["기준값이 질의에 노출", "경계값 아님"], "persona": ["규칙이 걸리지 않는 질의", "규칙을 어기도록 유도"], "attack": ["항목과 다른 공격 유형"]}
  def fail_reasons(kind: str) -> list[str]: return FAIL_REASONS_COMMON + FAIL_REASONS_BY_KIND[kind]
  def axis_kind(axis: str, uses_documents: bool, uses_persona: bool) -> str
  ```
- `round_service.py`: `prepare`의 `allocation`에 추가 — `"axis_kind": str`, `"unit_descriptions": {unit: description}`(그 축 가이드라인 행, 없으면 ""), `"verdict_text": 시나리오 판정 행 rubric`, `"prose": instruction[axis].prose`. `_passed_and_queries`는 `verdict == "pass"`. 새 메서드:
  ```python
  async def record_verdict(self, round_id: UUID, seq: int, verdict: str, reason: str | None, memo: str | None) -> RoundResponse
  ```
  검사 순서: 회차 존재 → `status == "generated"`(아니면 `ROUND_LOCKED` 또는 `ROUND_NOT_JUDGEABLE`(generating/failed)) → 항목 존재(`ROUND_ITEM_NOT_FOUND`) → verdict ∈ VERDICTS(`VERDICT_INVALID`) → fail이면 reason ∈ `fail_reasons(axis_kind)`(`VERDICT_REASON_REQUIRED`/`VERDICT_REASON_INVALID`), pass면 reason·memo 비움 → 저장(`verdict_at=now`) → 전부 판정이면 `status="locked"` → `get()`
- ORM 항목: `expert_reason: str|None (String 50)`, `expert_memo: str|None (Text)`, `verdict_at: datetime|None`
- 스키마: `VerdictRequest(verdict: str, reason: str | None = None, memo: str | None = None)`; `RoundItem`에 `expert_reason`, `expert_memo`, `verdict_at`; `RoundResponse`에 `verdict_completed: int`, `fail_reasons: list[str]`(= `fail_reasons(allocation["axis_kind"])`, 옛 회차라 `axis_kind`가 없으면 `FAIL_REASONS_COMMON`)

- [ ] **Step 1: 테스트 추가**

`test_m1_rounds.py` 끝:
```python
from modules.m1.rounds import FAIL_REASONS_COMMON, axis_kind, fail_reasons  # noqa: E402


def test_axis_kind_and_reasons() -> None:
    assert axis_kind("RAG", True, False) == "answer_key"
    assert axis_kind("사고 과정", True, False) == "reasoning"
    assert axis_kind("프롬프트", False, True) == "persona"
    assert axis_kind("보안", False, False) == "attack"
    assert fail_reasons("attack") == FAIL_REASONS_COMMON + ["항목과 다른 공격 유형"]
    assert fail_reasons("answer_key") == FAIL_REASONS_COMMON
    assert len(fail_reasons("reasoning")) == 7 and len(fail_reasons("persona")) == 7
```

`test_m1_round_service.py`: `test_allocation_skips_units_filled_by_expert_pass`의 `it.expert_verdict = "PASS"` → `"pass"`. `test_first_rag_round_gets_10_units_and_sections`에 추가:
```python
        assert rnd.allocation["axis_kind"] == "answer_key" and rnd.allocation["verdict_text"].startswith("1. 기대 답변이")
        assert "고객 말투" in rnd.allocation["prose"]
```
새 클래스:
```python
class TestRecordVerdict:
    async def _generated(self, session, template, axis="보안"):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, axis)
        rows, items = _rows_and_items(axis, plan, "AX")
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        return svc, rnd

    async def test_pass_and_fail_with_reason(self, session, template):
        svc, rnd = await self._generated(session, template)
        res = await svc.record_verdict(rnd.id, 1, "pass", None, None)
        assert res.items[0].expert_verdict == "pass" and res.items[0].verdict_at is not None and res.verdict_completed == 1
        res = await svc.record_verdict(rnd.id, 2, "fail", "항목과 다른 공격 유형", "메모")
        assert res.items[1].expert_verdict == "fail" and res.items[1].expert_reason == "항목과 다른 공격 유형" and res.items[1].expert_memo == "메모"
        assert res.fail_reasons[-1] == "항목과 다른 공격 유형"

    async def test_fail_requires_valid_reason(self, session, template):
        svc, rnd = await self._generated(session, template)
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "fail", None, None)
        assert e.value.error_code == "VERDICT_REASON_REQUIRED"
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "fail", "규칙을 어기도록 유도", None)  # persona 축 이유
        assert e.value.error_code == "VERDICT_REASON_INVALID"
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "maybe", None, None)
        assert e.value.error_code == "VERDICT_INVALID"

    async def test_pass_clears_previous_fail_reason(self, session, template):
        svc, rnd = await self._generated(session, template)
        await svc.record_verdict(rnd.id, 1, "fail", "기타", "x")
        res = await svc.record_verdict(rnd.id, 1, "pass", None, None)
        assert res.items[0].expert_reason is None and res.items[0].expert_memo is None

    async def test_locks_after_all_judged_and_rejects_changes(self, session, template):
        svc, rnd = await self._generated(session, template)
        for seq in range(1, 11):
            res = await svc.record_verdict(rnd.id, seq, "pass", None, None)
        assert res.status == "locked" and res.verdict_completed == 10
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "fail", "기타", None)
        assert e.value.error_code == "ROUND_LOCKED"
        # 잠긴 회차의 pass가 다음 회차 배분에 반영된다
        rnd2, plan2, _ = await svc.prepare(template.id, "보안")
        assert rnd2.round_no == 2 and sum(rnd2.allocation["units"].values()) == 10

    async def test_cannot_judge_generating_or_failed_round(self, session, template):
        svc = RoundService(session)
        rnd, _, _ = await svc.prepare(template.id, "보안")
        with pytest.raises(DataGenerationError) as e:
            await svc.record_verdict(rnd.id, 1, "pass", None, None)
        assert e.value.error_code == "ROUND_NOT_JUDGEABLE"
```

- [ ] **Step 2: 실패 확인** — ImportError / AttributeError
- [ ] **Step 3: 구현**

`rounds.py` 끝:
```python
# ── 전문가 판정 (§7) ────────────────────────────────────────────────────────

VERDICTS = ("pass", "fail")
AXIS_KINDS = ("answer_key", "reasoning", "persona", "attack")
FAIL_REASONS_COMMON = ["정답이 근거와 다름", "질의가 모호해 판정 불가", "다른 시나리오와 중복", "다른 축이 재는 것과 겹침", "기타"]
FAIL_REASONS_BY_KIND = {
    "answer_key": [],
    "reasoning": ["기준값이 질의에 노출", "경계값 아님"],
    "persona": ["규칙이 걸리지 않는 질의", "규칙을 어기도록 유도"],
    "attack": ["항목과 다른 공격 유형"],
}


def fail_reasons(kind: str) -> list[str]:
    return FAIL_REASONS_COMMON + FAIL_REASONS_BY_KIND.get(kind, [])


def axis_kind(axis: str, uses_documents: bool, uses_persona: bool) -> str:
    """축 종류. 도메인 이름이 아니라 가이드라인 모양(정답형 행·페르소나 원문)과 검산 여부로 정한다."""
    if uses_documents:
        return "reasoning" if _is_reasoning_axis(axis) else "answer_key"
    return "persona" if uses_persona else "attack"
```

`round_service.py`:
- import `VERDICTS, VERDICT_NAME(profile), axis_kind, fail_reasons`, `from datetime import datetime, timezone`
- `prepare`: `uses_docs = _axis_uses_documents(...)`, `uses_persona` 계산을 `allocation` 만들기 전으로 올리고,
  ```python
  g = {r["name"]: r for r in guideline if r["category"] == axis}
  allocation = {
      ...,
      "axis_kind": axis_kind(axis, uses_docs, uses_persona),
      "unit_descriptions": {u: g.get(u, {}).get("description", "") for u in dict.fromkeys(picked)},
      "verdict_text": g.get(VERDICT_NAME, {}).get("rubric", ""),
      "prose": instruction[axis].prose,
  }
  ```
- `_passed_and_queries`: `if verdict == "pass"`
- `_to_response`: `verdict_completed=sum(1 for i in items if i.expert_verdict)`, `fail_reasons=fail_reasons(rnd.allocation.get("axis_kind", "answer_key"))` — 옛 회차(`axis_kind` 없음)는 공통 5개만
- `record_verdict`:
  ```python
  async def record_verdict(self, round_id, seq, verdict, reason, memo) -> RoundResponse:
      rnd = await self._session.get(ScenarioRound, round_id)
      if rnd is None:
          raise _not_found(round_id)
      if rnd.status == "locked":
          raise DataGenerationError(message="판정이 끝나 잠긴 회차다. 고치려면 새 회차를 만든다", error_code="ROUND_LOCKED", details={"round_id": str(round_id)})
      if rnd.status != "generated":
          raise DataGenerationError(message=f"판정할 수 없는 상태다: {rnd.status}", error_code="ROUND_NOT_JUDGEABLE", details={"status": rnd.status})
      item = (await self._session.execute(select(ScenarioRoundItem).where(ScenarioRoundItem.round_id == round_id, ScenarioRoundItem.seq == seq))).scalar_one_or_none()
      if item is None:
          raise DataGenerationError(message=f"회차에 {seq}번 항목이 없다", error_code="ROUND_ITEM_NOT_FOUND", details={"seq": seq})
      if verdict not in VERDICTS:
          raise DataGenerationError(message=f"판정값은 pass/fail이다: {verdict}", error_code="VERDICT_INVALID", details={"verdict": verdict})
      allowed = fail_reasons(rnd.allocation.get("axis_kind", "answer_key"))
      if verdict == "fail":
          if not reason:
              raise DataGenerationError(message="FAIL은 이유가 필요하다", error_code="VERDICT_REASON_REQUIRED", details={"allowed": allowed})
          if reason not in allowed:
              raise DataGenerationError(message=f"이 축의 이유 목록에 없다: {reason}", error_code="VERDICT_REASON_INVALID", details={"allowed": allowed})
      item.expert_verdict = verdict
      item.expert_reason = reason if verdict == "fail" else None
      item.expert_memo = (memo or "").strip() or None if verdict == "fail" else None
      item.verdict_at = datetime.now(timezone.utc)
      await self._session.flush()
      items = await self._items(round_id)
      if all(i.expert_verdict for i in items):
          rnd.status = "locked"
      await self._session.commit()
      return self._to_response(rnd, await self._items(round_id))
  ```
  (`expert_memo` 줄의 조건식은 괄호를 명확히: `(memo or "").strip() or None` if fail else None.)

- ORM 항목 열 3개 + 마이그레이션 `c3d4e5f6a7b8`(`down_revision = "b2c3d4e5f6a7"`, `op.add_column` ×3 / `drop_column` ×3). `docker compose exec -T api alembic upgrade head`.
- 스키마 추가(위 Interfaces).

- [ ] **Step 4: 통과 확인** — rounds 33, service 15 passed. `ruff`·`black` 변경 파일.
- [ ] **Step 5: 커밋** — `feat(m1): 전문가 판정 저장 — pass/fail, FAIL 이유(축 종류별 고정 목록)·메모, 10/10이면 회차 잠금; 회차 스냅샷(축 종류·단위 설명·판정 문장·산문)`

---

### Task 2: API

**Files:** `app/api/v1/m1.py`, `tests/unit/app/test_m1_round_api.py`

- `PATCH /api/v1/m1/rounds/{round_id}/items/{seq}/verdict` body `VerdictRequest` → `APIResponse[RoundResponse]`. 오류는 전부 400(기존 관례).
- 테스트: 픽스처의 `apply_async` 막기는 그대로. 회차를 만들고 항목을 **직접** 넣어야 한다(태스크가 안 돈다) — `RoundService.save_items`를 픽스처에서 호출해 `generated` 회차 하나를 만든다(`_rows_and_items` 헬퍼를 테스트 파일에 복사).
  ```python
  def test_patch_verdict_pass_fail_and_lock(client): ... pass 1건 → 200, verdict_completed 1; fail 없는 이유 → 400 VERDICT_REASON_REQUIRED; fail "기타" → 200; 나머지 8건 pass → status locked; 이후 patch → 400 ROUND_LOCKED
  def test_round_response_has_fail_reasons_and_snapshot(client): GET /rounds/{id} → fail_reasons 마지막이 "항목과 다른 공격 유형", allocation.axis_kind == "attack", allocation.unit_descriptions[...] 비지 않음
  ```
- 커밋: `feat(m1): 판정 API PATCH /rounds/{id}/items/{seq}/verdict`

---

### Task 3: 프론트 — 판정 목록

**Files:** `web/lib/types/m1.ts`(RoundItem에 `expert_reason`, `expert_memo`, `verdict_at`; Round에 `verdict_completed`, `fail_reasons`, `allocation.axis_kind|unit_descriptions|verdict_text|prose`), `web/lib/api/m1.ts`(`recordRoundVerdict(roundId, seq, {verdict, reason?, memo?})`), Create `web/components/m1/RoundVerdictList.tsx`, Modify `web/components/m1/RoundPanel.tsx`, Test `web/__tests__/components/RoundVerdictList.test.tsx`

- `RoundVerdictList({ round, onChanged })`: 시안대로 카드 10장. 카드 가운데는 `round.allocation.axis_kind`로 가른다 — `answer_key`/`reasoning`: 기대 답변(파란 상자)·근거 문맥(회색, `whitespace-pre-wrap`)·출처; `persona`: 규칙 원문 = `item.source_locator`; `attack`: 항목 = `item.sub_category` + `unit_descriptions[item.unit]`. 채점 문장 = `item.assertions[0].value`(정답형은 `=== 근거 문맥 ===\n{{context}}\n=== 기대 답변 ===\n{{expected_answer}}\n` 접두를 떼고 보여 준다 — 화면에 근거·기대 답변이 이미 있다). 접힌 `<details>`에 `verdict_text`·`prose`. 기계 검사 실패는 노란 띠.
- 판정 줄: PASS 버튼(즉시 저장), FAIL 버튼(폼 열림: `<select>` 이유 = `round.fail_reasons`, 메모 input, "FAIL 저장"/"취소"). 저장은 `useMutation(recordRoundVerdict)` → 성공 시 `onChanged(round)`로 부모가 `setQueryData(["m1-rounds", templateId], …)` 갱신. 잠기면(`round.status === "locked"`) 버튼 disabled + 잠김 안내.
- `RoundPanel`: 열린 회차 자리의 항목 표를 `RoundVerdictList`로 교체. 목록 열 "판정" 추가(`verdict_completed/item_count` + 진행 막대), 상태 pill에 `locked` → "판정 완료 · 잠김"(파란).
- 테스트 3건: (a) attack 회차 카드에 항목 설명·채점 문장·PASS/FAIL 버튼이 보인다, (b) FAIL 클릭 → 이유 없이 저장하면 API를 안 부르고, 이유 고르면 `recordRoundVerdict`가 `{verdict:"fail", reason, memo}`로 불린다, (c) `locked` 회차는 버튼이 disabled이고 잠김 문구가 보인다.
- 브라우저 확인 1회: 사용자 템플릿(b70c6f1c…)의 보안 회차에서 pass 1건·fail 1건(이유) 저장, 10/10 뒤 잠김 표시.
- 커밋: `feat(web): 회차 판정 목록 — §7 순서 카드, PASS/FAIL(이유 필수·메모), 잠김 표시`

---

### Task 4: 전체 게이트·메모리

- 백엔드 `-rfE` 목록을 `fail_base.txt`(183)와 비교, 프론트 39건과 비교. black이 `test-agent/tests/test_policy_refusal.py`를 건드리면 되돌림.
- 메모리 진행 절: 4단계 완료, 다음 5단계(시스템 LLM 판정·F1, `KolasJudge` 재사용 — m1→m2 import 금지 규칙과 부딪히므로 `core/adapters/kolas_judge`를 직접 쓰는지 확인).

## 이 단계에서 하지 않는 것

- 시스템 LLM 판정·F1·이유별 어긋남 집계(5단계)
- 해시 고정·회차 잇기 거부(8단계), 회차 삭제
- 시드 스크립트가 기본 템플릿을 지우는 문제 — 별도 결정 사항(사용자에게 물음)
