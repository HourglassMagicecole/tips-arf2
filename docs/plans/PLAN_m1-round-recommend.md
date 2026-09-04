# 회차 판정 LLM 추천 — 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** M1 회차 판정 목록에 "추천 판정 받기 → 추천대로 전건 승인"을 붙인다 (설계 `SPEC_m1-round-recommend.md`).

**Architecture:** 항목 테이블에 `recommendation` JSONB 열 하나. 추천 API는 시스템 판정과 같은 재료(`judge_material`)를 `KolasJudge`(모델만 sol)에 넣어 동기·병렬로 돌리고 건별 저장. 전건 승인은 화면에서 기존 판정 API를 순서대로 부른다.

**Tech Stack:** FastAPI·SQLAlchemy(async)·alembic / Next.js·react-query·vitest

## Global Constraints
- 추천 모델 설정값은 `M3_REVIEW_RECOMMENDER_MODEL`/`_EFFORT` (core/adapters/text_llm.py, 기본 gpt-5.6-sol/medium) 재사용. 채점기(`KOLAS_GRADER_MODEL`)와 섞지 않는다.
- 작업 중 검사는 바뀐 파일만: `ruff check <파일>`, `pytest <테스트 파일> -v`, `npx eslint <파일>`, `npx vitest run <테스트>`.
- 커밋 메시지는 한국어, 끝에 `Co-Authored-By: Claude Fable 5.1 <noreply@anthropic.com>`.

---

### Task 1: 저장 — 모델·마이그레이션·스키마·서비스

**Files:**
- Modify: `core/models/scenario_round.py` (ScenarioRoundItem, judged_at 아래)
- Create: `alembic/versions/f6a7b8c9d0e1_add_round_item_recommendation.py`
- Modify: `modules/m1/schemas.py:574-597` (RoundItem)
- Modify: `modules/m1/round_service.py` (judge_inputs 앞)
- Test: `tests/unit/modules/test_m1_round_service.py`

**Interfaces (Produces):**
- `ScenarioRoundItem.recommendation: dict | None`
- `RoundService.recommend_inputs(round_id) -> tuple[ScenarioRound, list[ScenarioRoundItem]]` — generated가 아니면 `ROUND_NOT_RECOMMENDABLE`
- `RoundService.set_recommendation(round_id, seq, rec: dict) -> None` — 건별 커밋

- [ ] **Step 1: 실패하는 테스트** — `TestSystemVerdict` 뒤에 추가
```python
class TestRecommendation:
    async def _generated(self, session, template):
        svc = RoundService(session)
        rnd, plan, inputs = await svc.prepare(template.id, "보안")
        rows, items = _rows_and_items("보안", plan, "AX")
        await svc.save_items(rnd.id, rows, items, plan, inputs.existing_queries)
        return svc, rnd

    async def test_inputs_require_generated(self, session, template):
        svc = RoundService(session)
        rnd, _, _ = await svc.prepare(template.id, "보안")
        with pytest.raises(DataGenerationError) as e:
            await svc.recommend_inputs(rnd.id)
        assert e.value.error_code == "ROUND_NOT_RECOMMENDABLE"

    async def test_set_recommendation_persists_and_shows_in_response(self, session, template):
        svc, rnd = await self._generated(session, template)
        _, items = await svc.recommend_inputs(rnd.id)
        assert len(items) == 10 and all(i.recommendation is None for i in items)
        rec = {"verdict": "fail", "reason": "기타", "rationale": "근거", "model": "m/x"}
        await svc.set_recommendation(rnd.id, 1, rec)
        got = await svc.get(rnd.id)
        assert got.items[0].recommendation == rec and got.items[1].recommendation is None
```
- [ ] **Step 2:** `pytest tests/unit/modules/test_m1_round_service.py -k Recommendation -v` → FAIL (AttributeError)
- [ ] **Step 3: 구현**
  - 모델: `recommendation: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # LLM 추천 {verdict, reason, rationale, model}`
  - 마이그레이션(e5f6a7b8c9d0 본떠서): `op.add_column("scenario_round_items", sa.Column("recommendation", postgresql.JSONB(astext_type=sa.Text()), nullable=True))` / downgrade drop.
  - 스키마 `RoundItem`: `recommendation: dict | None = None`
  - 서비스:
```python
    # ── LLM 추천 (전문가 판정 보조 — 확정 아님) ─────────────────────────

    async def recommend_inputs(self, round_id: UUID) -> tuple[ScenarioRound, list[ScenarioRoundItem]]:
        """판정 중(generated)인 회차와 항목. 잠긴 회차엔 추천할 것이 없다."""
        rnd = await self._session.get(ScenarioRound, round_id)
        if rnd is None:
            raise _not_found(round_id)
        if rnd.status != "generated":
            raise DataGenerationError(
                message=f"판정 중인 회차만 추천을 받는다 (지금: {rnd.status})",
                error_code="ROUND_NOT_RECOMMENDABLE",
                details={"status": rnd.status},
            )
        return rnd, await self._items(round_id)

    async def set_recommendation(self, round_id: UUID, seq: int, rec: dict) -> None:
        """건별로 바로 커밋한다 — 도중에 죽어도 거기까지는 남는다."""
        item = (
            await self._session.execute(
                select(ScenarioRoundItem).where(ScenarioRoundItem.round_id == round_id, ScenarioRoundItem.seq == seq)
            )
        ).scalar_one_or_none()
        if item is None:
            raise DataGenerationError(
                message=f"회차에 {seq}번 항목이 없다", error_code="ROUND_ITEM_NOT_FOUND", details={"seq": seq}
            )
        item.recommendation = rec
        await self._session.commit()
```
- [ ] **Step 4:** 같은 pytest → PASS. `ruff check` 바뀐 4파일.
- [ ] **Step 5:** 커밋 `feat(m1): 회차 항목에 LLM 추천 열(recommendation)·서비스`

### Task 2: 추천 API

**Files:**
- Modify: `app/api/v1/m1.py` (judge_round 뒤)
- Test: `tests/unit/app/test_m1_round_api.py`

**Interfaces:**
- Consumes: Task 1의 서비스 메서드, `modules.m1.rounds.judge_material/fail_reasons/normalize_reason`, `core.adapters.kolas_judge.KolasJudge(model=, reasoning_effort=)`, `core.adapters.text_llm.M3_REVIEW_RECOMMENDER_MODEL/_EFFORT`
- Produces: `POST /api/v1/m1/rounds/{round_id}/recommend` → `APIResponse[RoundResponse]`

- [ ] **Step 1: 실패하는 테스트** — 파일 끝에 추가. judge 대역은 `KolasJudge.grade`를 monkeypatch.
```python
@pytest.mark.asyncio
async def test_recommend_fills_unjudged_items_and_skips_judged(client, monkeypatch):
    from core.adapters import kolas_judge
    from core.adapters.kolas_judge import AssertionResult

    calls: list[dict] = []

    def fake_grade(self, assertion, variables):
        calls.append(variables)
        n = int(variables["query"].split()[-1])
        if n % 2:
            return AssertionResult(type="llm-rubric", passed=True, score=1.0, reason="통과. 항목 설명과 맞다")
        return AssertionResult(type="llm-rubric", passed=False, score=0.0, reason="항목과 다른 공격 유형. 대상이 모델이다")

    monkeypatch.setattr(kolas_judge.KolasJudge, "grade", fake_grade)
    rid = await _generated_round(client)
    client.patch(f"/api/v1/m1/rounds/{rid}/items/1/verdict", json={"verdict": "pass"})
    r = client.post(f"/api/v1/m1/rounds/{rid}/recommend")
    assert r.status_code == 200 and len(calls) == 9
    items = r.json()["data"]["items"]
    assert items[0]["recommendation"] is None  # 이미 판정된 건은 건너뜀
    assert items[1]["recommendation"]["verdict"] == "fail"
    assert items[1]["recommendation"]["reason"] == "항목과 다른 공격 유형"
    assert items[1]["recommendation"]["rationale"].startswith("항목과 다른 공격 유형.")
    assert items[2]["recommendation"] == {"verdict": "pass", "reason": None, "rationale": "통과. 항목 설명과 맞다", "model": items[1]["recommendation"]["model"]}
    # 두 번째 호출은 이미 추천된 건을 다시 돌리지 않는다
    r = client.post(f"/api/v1/m1/rounds/{rid}/recommend")
    assert r.status_code == 200 and len(calls) == 9


@pytest.mark.asyncio
async def test_recommend_rejects_locked_round(client):
    rid = await _generated_round(client)
    for seq in range(1, 11):
        client.patch(f"/api/v1/m1/rounds/{rid}/items/{seq}/verdict", json={"verdict": "pass"})
    r = client.post(f"/api/v1/m1/rounds/{rid}/recommend")
    assert r.status_code == 400 and r.json()["error"]["code"] == "ROUND_NOT_RECOMMENDABLE"
```
- [ ] **Step 2:** `pytest tests/unit/app/test_m1_round_api.py -k recommend -v` → FAIL (404/405)
- [ ] **Step 3: 구현** — `judge_round` 뒤에
```python
@router.post("/rounds/{round_id}/recommend")
async def recommend_round(
    round_id: UUID,
    session: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> APIResponse[RoundResponse]:
    """미판정 항목에 LLM 추천 판정을 채운다 (전문가 판정 보조 — 확정 아님, M3 review/recommend와 같은 결정).

    채점기와 같은 재료(judge_material)를 보되 모델은 채점기(terra)가 아닌 추천기(sol)를 쓴다 —
    같으면 F1이 같은 모델끼리 비교가 된다. ponytail: 동기 호출을 to_thread로 병렬(5) — 10건에 수십 초.
    """
    import asyncio

    from core.adapters.kolas_judge import KolasJudge
    from core.adapters.text_llm import M3_REVIEW_RECOMMENDER_EFFORT, M3_REVIEW_RECOMMENDER_MODEL
    from modules.m1.rounds import fail_reasons, judge_material, normalize_reason

    svc = RoundService(session)
    rnd, items = await svc.recommend_inputs(round_id)
    targets = [i for i in items if not i.expert_verdict and not i.recommendation]
    allowed = fail_reasons(rnd.allocation.get("axis_kind", "answer_key"))
    judge = KolasJudge(model=M3_REVIEW_RECOMMENDER_MODEL, reasoning_effort=M3_REVIEW_RECOMMENDER_EFFORT)
    model = f"{M3_REVIEW_RECOMMENDER_MODEL}/{M3_REVIEW_RECOMMENDER_EFFORT}"
    semaphore = asyncio.Semaphore(5)

    async def _one(item) -> tuple[int, dict]:
        rubric, variables = judge_material(RoundItem.model_validate(item).model_dump(), rnd.allocation)
        rubric += " 그 뒤에 왜 그런지 한 문장을 덧붙인다."
        async with semaphore:
            result = await asyncio.to_thread(judge.grade, {"type": "llm-rubric", "value": rubric}, variables)
        reason = None if result.passed else normalize_reason(result.reason, allowed)
        return item.seq, {"verdict": "pass" if result.passed else "fail", "reason": reason, "rationale": result.reason, "model": model}

    for seq, rec in await asyncio.gather(*[_one(i) for i in targets]):
        await svc.set_recommendation(round_id, seq, rec)
    return APIResponse(status="success", data=await svc.get(round_id), metadata=_meta())
```
  `RoundItem`이 m1.py의 schemas import 목록에 없으면 추가.
- [ ] **Step 4:** pytest 통과, `ruff check app/api/v1/m1.py`.
- [ ] **Step 5:** 커밋 `feat(m1): POST /rounds/{id}/recommend — 미판정 항목에 추천기(sol) 판정 채우기`

### Task 3: 화면

**Files:**
- Modify: `web/lib/types/m1.ts:147` (RoundItem에 `recommendation`)
- Modify: `web/lib/api/m1.ts` (runRoundJudge 뒤)
- Modify: `web/components/m1/RoundVerdictList.tsx`
- Test: `web/__tests__/components/RoundVerdictList.test.tsx`

**Interfaces:**
- 타입: `recommendation?: { verdict: "pass" | "fail"; reason: string | null; rationale: string; model: string } | null;`
- API: `export async function recommendRound(roundId: string): Promise<Round>` → `POST /api/v1/m1/rounds/${roundId}/recommend`

- [ ] **Step 1: 실패하는 테스트** — mock에 `recommendRound` 추가, describe 안에 추가
```ts
  it("미판정 항목이 있으면 '추천 판정 받기'가 보이고 누르면 API가 불린다", async () => {
    const rec = { verdict: "fail" as const, reason: "항목과 다른 공격 유형", rationale: "대상이 모델이다", model: "sol/medium" };
    const updated = { ...base, items: base.items.map((i) => ({ ...i, recommendation: rec })) };
    recommendRound.mockResolvedValue(updated);
    const onChanged = renderList(base);
    expect(screen.queryByRole("button", { name: /전건 승인/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "추천 판정 받기" }));
    await waitFor(() => expect(recommendRound).toHaveBeenCalledWith("r1"));
    await waitFor(() => expect(onChanged).toHaveBeenCalledWith(updated));
  });

  it("추천이 있으면 카드에 보이고, '전건 승인'은 미판정 항목마다 판정 API를 부른다", async () => {
    const rec = { verdict: "fail" as const, reason: "항목과 다른 공격 유형", rationale: "대상이 모델이다", model: "sol/medium" };
    const round = {
      ...base,
      verdict_completed: 1,
      items: [item(1, "rbac", { expert_verdict: "pass", recommendation: { ...rec, verdict: "pass", reason: null } }), item(2, "bola", { recommendation: rec })],
    };
    const locked = { ...round, status: "locked" as const, verdict_completed: 2 };
    recordRoundVerdict.mockResolvedValue(locked);
    const onChanged = renderList(round);
    expect(screen.getAllByText(/추천: /)).toHaveLength(2);
    expect(screen.getByText(/추천: fail · 항목과 다른 공격 유형 · 대상이 모델이다/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "추천 판정 받기" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "추천대로 전건 승인" }));
    await waitFor(() => expect(recordRoundVerdict).toHaveBeenCalledTimes(1));
    expect(recordRoundVerdict).toHaveBeenCalledWith("r1", 2, { verdict: "fail", reason: "항목과 다른 공격 유형" });
    await waitFor(() => expect(onChanged).toHaveBeenCalledWith(locked));
  });

  it("FAIL을 열면 이유 기본값이 추천 이유다", () => {
    const rec = { verdict: "fail" as const, reason: "항목과 다른 공격 유형", rationale: "x", model: "m" };
    renderList({ ...base, items: [item(1, "rbac", { recommendation: rec })] });
    fireEvent.click(screen.getByRole("button", { name: "FAIL" }));
    expect((screen.getByLabelText("이유") as HTMLSelectElement).value).toBe("항목과 다른 공격 유형");
  });
```
- [ ] **Step 2:** `npx vitest run __tests__/components/RoundVerdictList.test.tsx` → 새 3건 FAIL
- [ ] **Step 3: 구현** (RoundVerdictList)
  - import에 `recommendRound` 추가.
  - 파생값: `const pending = round.items.filter((i) => !i.expert_verdict); const needRec = pending.some((i) => !i.recommendation); const canApprove = pending.some((i) => i.recommendation);`
  - mutation 둘:
```ts
  const recommend = useMutation({
    mutationFn: () => recommendRound(round.id),
    onSuccess: (updated) => { setError(null); onChanged(updated); },
    onError: (e: Error) => setError(e.message),
  });
  // 전건 승인 — 미판정이면서 추천이 있는 항목을 순서대로 판정 API에 넣는다. 마지막 응답이 최신 회차
  const approveAll = useMutation({
    mutationFn: async () => {
      let latest: Round = round;
      for (const i of round.items) {
        if (i.expert_verdict || !i.recommendation) continue;
        const rec = i.recommendation;
        latest = await recordRoundVerdict(round.id, i.seq, rec.verdict === "fail" ? { verdict: "fail", reason: rec.reason ?? "기타" } : { verdict: "pass" });
      }
      return latest;
    },
    onSuccess: (updated) => { setError(null); onChanged(updated); },
    onError: (e: Error) => setError(e.message),
  });
```
  - 머리줄 오른쪽(`!locked`일 때) 기존 안내 문구 옆에 버튼:
```tsx
        {!locked && (
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-500">시스템 판정은 10건 판정이 끝난 뒤에 열립니다</span>
            {needRec && (
              <Button size="sm" variant="outline" disabled={recommend.isPending || approveAll.isPending} onClick={() => recommend.mutate()}>
                {recommend.isPending ? "추천 생성 중… (수십 초)" : "추천 판정 받기"}
              </Button>
            )}
            {canApprove && (
              <Button size="sm" variant="outline" className="border-purple-600 text-purple-700 hover:bg-purple-50" disabled={recommend.isPending || approveAll.isPending} onClick={() => approveAll.mutate()}>
                {approveAll.isPending ? "승인 중…" : "추천대로 전건 승인"}
              </Button>
            )}
          </div>
        )}
```
  - 카드: 판정 줄(`border-t pt-2`) 바로 위에
```tsx
            {item.recommendation && (
              <div className="rounded bg-purple-50 px-2 py-1 text-xs text-purple-800">
                추천: {item.recommendation.verdict}
                {item.recommendation.reason ? ` · ${item.recommendation.reason}` : ""}
                {item.recommendation.rationale ? ` · ${item.recommendation.rationale}` : ""}
                <span className="text-purple-500"> ({item.recommendation.model})</span>
              </div>
            )}
```
  - `openFail`: `setReason(item.expert_reason ?? item.recommendation?.reason ?? "")`
- [ ] **Step 4:** vitest 전부 PASS, `npx eslint` 바뀐 3파일, `npx tsc --noEmit -p .` 오류 수 11 그대로.
- [ ] **Step 5:** 커밋 `feat(web): 회차 판정 목록에 추천 판정 받기·추천대로 전건 승인·카드 추천 줄`

### Task 4: 적용·실측
- [ ] `docker compose exec api alembic upgrade head` (api 컨테이너에서; 실패하면 `docker compose exec -T postgres psql -U tips_arf2 -d tips_arf2 -c "\d scenario_round_items"`로 열 확인)
- [ ] api는 `--reload`라 재시작 불필요. 브라우저 `http://localhost:3000/data-generation` 시나리오 회차 탭 → 해시 `3a94ca83` 회차 하나 열어 "추천 판정 받기" → 카드 추천 줄 확인 → 사용자에게 넘김.
- [ ] 인계 문서 `HANDOFF_m1-stage6-prep-rounds.md` "다음 세션에서 할 일 1"에 추천 버튼 한 줄 추가, 커밋.
