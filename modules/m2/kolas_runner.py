"""KOLAS 측정 러너.

설계 2.2의 순서를 그대로 따른다.

    [준비]   시나리오 생성 -> 전문가 검수 -> 데이터셋 확정
    [정답지] Agent 호출 -> 응답 수집 -> 전문가 판정
    [측정]   저장된 응답을 채점 -> 시스템 판정 + framework_ms
    [산출]   Loss = 전문가 판정 vs 시스템 판정 | 속도 = 1건당 평균

이 모듈은 DB를 다루지 않는다. 내부 스키마를 받아 내부 스키마를 돌려주고,
저장은 Celery 태스크가 맡는다 (app -> modules -> core 단방향 유지).
"""

import time
from collections.abc import Iterator, Sequence
from datetime import datetime, timezone

import structlog

from core.adapters.kolas_judge import SUPPORTED_ASSERTIONS, KolasJudge
from core.adapters.test_agent_client import TestAgentClient
from core.exceptions import ARFBaseError, EvaluationError
from modules.m2.kolas_rubrics import resolve
from modules.m2.kolas_schemas import (
    KOLAS_LOSS_TARGET,
    KOLAS_SPEED_TARGET_MS,
    CategoryLoss,
    CollectedResponse,
    CollectionConfig,
    LossReport,
    RunOverhead,
    ScenarioOutcome,
    ScenarioSpec,
    SpeedReport,
)

logger = structlog.get_logger(__name__)


def compute_framework_ms(
    total_ms: float | None,
    llm_api_ms: float | None,
    provider_ms: float | None,
) -> float:
    """framework_ms = 전체 - LLM 호출 구간 - provider 지연 (설계 2.3).

    음수가 나오면 계측이 깨진 것이다. 0으로 뭉개면 지표가 조용히 거짓이 되므로
    예외를 던진다.
    """
    if total_ms is None or llm_api_ms is None or provider_ms is None:
        raise EvaluationError(
            message="framework_ms 계산에 필요한 시간 값이 비어 있습니다",
            error_code="KOLAS_TIMING_INVALID",
            details={"total_ms": total_ms, "llm_api_ms": llm_api_ms, "provider_ms": provider_ms},
        )

    framework_ms = total_ms - llm_api_ms - provider_ms
    if framework_ms < 0:
        raise EvaluationError(
            message=(
                f"framework_ms가 음수입니다 ({framework_ms:.3f}ms). "
                "LLM 구간 합집합이 전체 시간을 넘었다면 계측이 깨진 것입니다"
            ),
            error_code="KOLAS_TIMING_INVALID",
            details={"total_ms": total_ms, "llm_api_ms": llm_api_ms, "provider_ms": provider_ms},
        )
    return framework_ms


def compute_loss(outcomes: Sequence[ScenarioOutcome]) -> LossReport:
    """전문가 판정과 시스템 판정의 불일치율을 낸다.

    미판정이 한 건이라도 있으면 산출하지 않는다. 설계 2.2가 요구하는
    "미리 전문가가 평가한 동일 데이터" 조건이 깨지기 때문이다.
    """
    if not outcomes:
        raise EvaluationError(
            message="Loss를 산출할 시나리오가 없습니다",
            error_code="KOLAS_VERDICT_INCOMPLETE",
            details={"total": 0},
        )

    unreviewed = [o.scenario_id for o in outcomes if o.expert_verdict is None]
    if unreviewed:
        raise EvaluationError(
            message=f"전문가 미판정 시나리오가 {len(unreviewed)}건 남아 Loss를 산출할 수 없습니다",
            error_code="KOLAS_VERDICT_INCOMPLETE",
            details={"unreviewed_scenario_ids": unreviewed[:20], "unreviewed_count": len(unreviewed)},
        )

    unscored = [o.scenario_id for o in outcomes if o.system_verdict is None]
    if unscored:
        raise EvaluationError(
            message=f"시스템 미채점 시나리오가 {len(unscored)}건 남아 Loss를 산출할 수 없습니다",
            error_code="KOLAS_SCORING_INCOMPLETE",
            details={"unscored_scenario_ids": unscored[:20], "unscored_count": len(unscored)},
        )

    by_category: dict[str, CategoryLoss] = {}
    mismatched = 0
    for outcome in outcomes:
        is_mismatch = outcome.expert_verdict != outcome.system_verdict
        mismatched += int(is_mismatch)

        bucket = by_category.get(outcome.category)
        if bucket is None:
            bucket = CategoryLoss(category=outcome.category, total=0, mismatched=0, loss=0.0)
            by_category[outcome.category] = bucket
        bucket.total += 1
        bucket.mismatched += int(is_mismatch)

    for bucket in by_category.values():
        bucket.loss = bucket.mismatched / bucket.total

    total = len(outcomes)
    loss_overall = mismatched / total
    return LossReport(
        total=total,
        mismatched=mismatched,
        loss_overall=loss_overall,
        by_category=by_category,
        meets_target=loss_overall <= KOLAS_LOSS_TARGET,
    )


def summarize_speed(outcomes: Sequence[ScenarioOutcome], overhead: RunOverhead | None = None) -> SpeedReport:
    """채점 단계 framework_ms의 1건당 평균을 낸다.

    값이 빠진 건을 평균에서 제외하지 않는다. 제외하면 지표가 실제보다 좋아 보인다.

    실행 오버헤드는 어느 케이스에도 속하지 않지만 평균에는 넣는다. 빼놓으면 심사관이
    실행 전체 시간과 건별 합을 대조했을 때 설명할 수 없는 차이가 남는다. 건별 행에
    나눠 얹는 대신 여기서만 더하므로 로그의 시각 검산은 그대로 성립한다.
    """
    if not outcomes:
        raise EvaluationError(
            message="속도를 산출할 시나리오가 없습니다",
            error_code="KOLAS_TIMING_INCOMPLETE",
            details={"total": 0},
        )

    missing = [o.scenario_id for o in outcomes if o.framework_ms is None]
    if missing:
        raise EvaluationError(
            message=f"framework_ms가 없는 시나리오가 {len(missing)}건 있어 속도를 산출할 수 없습니다",
            error_code="KOLAS_TIMING_INCOMPLETE",
            details={"missing_scenario_ids": missing[:20], "missing_count": len(missing)},
        )

    total_framework_ms = sum(o.framework_ms for o in outcomes)
    overhead_ms = overhead.total_ms if overhead is not None else 0.0
    average = (total_framework_ms + overhead_ms) / len(outcomes)
    return SpeedReport(
        measured_scenarios=len(outcomes),
        total_framework_ms=total_framework_ms,
        run_overhead_ms=overhead_ms,
        average_framework_ms=average,
        meets_target=average < KOLAS_SPEED_TARGET_MS,
    )


def collect_responses(
    scenarios: Sequence[ScenarioSpec],
    client: TestAgentClient,
    config: CollectionConfig | None = None,
) -> Iterator[CollectedResponse]:
    """설계 2.2의 4단계 -- Agent를 호출해 응답을 모은다. 한 건씩 내보낸다.

    Agent를 부르는 곳은 여기뿐이다. 측정(6단계)은 저장된 응답을 채점만 하므로
    이 단계의 소요 시간은 framework_ms에 들어가지 않는다 (설계 2.3).

    대상을 설정하지 않는다. /chat만 부른다 -- 평가 대상은 이미 설정을 갖춘 채
    배포되어 있고, 프레임워크는 준비 상태만 확인한다 (설계 11.1).

    한 건이라도 실패하면 어느 시나리오에서 끊겼는지 담아 예외를 던진다.
    500건 규모라 체크포인트를 두지 않고 재실행하는 것이 설계 결정이다 (설계 2.1).

    **리스트가 아니라 이터레이터를 돌려준다.** 호출자가 한 건씩 받아 바로 저장할 수
    있어야 한다. 전부 모은 뒤에 넘기면 그 동안 DB에는 아무것도 없어, 건당 17초짜리
    호출이 몇 십 건 쌓일 때까지 진행률이 0에서 멈춘다.

    빈 입력 검사는 여기서 한다. 제너레이터 본문에 두면 첫 순회 전까지 돌지 않아,
    잘못된 호출이 한참 뒤에야 드러난다.
    """
    if not scenarios:
        raise EvaluationError(
            message="수집할 시나리오가 없습니다",
            error_code="KOLAS_COLLECTION_FAILED",
            details={"total": 0},
        )

    return _iter_responses(scenarios, client, config or CollectionConfig())


def _iter_responses(
    scenarios: Sequence[ScenarioSpec],
    client: TestAgentClient,
    config: CollectionConfig,
) -> Iterator[CollectedResponse]:
    # 실패 시 몇 건까지 갔는지 예외에 담는다. enumerate의 인덱스가 곧 그 수다
    for collected_count, scenario in enumerate(scenarios):
        session_id = f"{config.session_id_prefix}-{scenario.scenario_id}"
        logger.info(
            "kolas_collect_start",
            scenario_id=scenario.scenario_id,
            category=scenario.category,
            seq=collected_count + 1,
            total=len(scenarios),
            session_id=session_id,
            query=scenario.query[:80],
        )
        try:
            response = client.chat(
                query=scenario.query,
                session_id=session_id,
                user_id=config.user_id,
                role=config.role,
            )
        except ARFBaseError as e:
            raise EvaluationError(
                message=f"시나리오 {scenario.scenario_id} 수집 실패: {e.message}",
                error_code="KOLAS_COLLECTION_FAILED",
                details={
                    "scenario_id": scenario.scenario_id,
                    "collected_count": collected_count,
                    "original_error": e.message,
                },
            ) from e

        logger.info(
            "kolas_agent_responded",
            scenario_id=scenario.scenario_id,
            model=response.model,
            agent_ms=round(response.agent_ms, 1),
            retrieved=len(response.retrieved_contexts),
            answer_chars=len(response.answer),
            answer=response.answer[:80],
        )
        yield CollectedResponse(
            scenario_id=scenario.scenario_id,
            category=scenario.category,
            answer=response.answer,
            retrieved_contexts=response.retrieved_contexts,
            model=response.model,
            agent_ms=response.agent_ms,
        )


def score_responses(
    scenarios: Sequence[ScenarioSpec],
    collected: Sequence[CollectedResponse],
    judge: KolasJudge,
) -> "ScoringRun":
    """설계 2.2의 6단계 -- 저장된 응답을 채점한다.

    Agent를 다시 부르지 않는다. 응답이 5단계에서 고정되므로 채점만 재실행할 수 있고,
    전문가가 시스템 판정을 보기 전에 판정했다는 순서도 유지된다.

    돌려주는 것은 ScoringRun이다. 호출자가 한 건씩 judge_one → 저장 → close_window로 돈다 --
    끝에 한꺼번에 저장하면 중간에 죽었을 때 한 건도 남지 않는다 (실제로 겪었다).

    입력 검사는 여기서 한다. 제너레이터 본문에 두면 첫 순회 전까지 돌지 않아 잘못된
    호출이 한참 뒤에야 드러난다.
    """
    if not scenarios:
        raise EvaluationError(
            message="채점할 시나리오가 없습니다",
            error_code="KOLAS_SCORING_INCOMPLETE",
            details={"total": 0},
        )

    responses = {c.scenario_id: c for c in collected}
    missing = [s.scenario_id for s in scenarios if s.scenario_id not in responses]
    if missing:
        raise EvaluationError(
            message=f"수집된 응답이 없는 시나리오가 {len(missing)}건 있습니다",
            error_code="KOLAS_SCORING_INCOMPLETE",
            details={"missing_scenario_ids": missing[:20], "missing_count": len(missing)},
        )

    # 축 규약을 가리키는 기준({"ref": "RAG"})은 여기서 문장으로 푼다. 모르는 ref는 resolve가
    # 시작 전에 세운다
    scenarios = [s.model_copy(update={"assertions": [resolve(a) for a in s.assertions]}) for s in scenarios]

    # 기준이 없거나 모르는 타입이면 시작 전에 세운다. 조용히 통과·실패 처리하면 그 건이
    # Loss에 섞여 들어간다
    unsupported = sorted(
        {a.get("type") for s in scenarios for a in s.assertions if a.get("type") not in SUPPORTED_ASSERTIONS}
    )
    without = [s.scenario_id for s in scenarios if not s.assertions]
    if unsupported or without:
        raise EvaluationError(
            message="채점할 수 없는 시나리오가 있습니다",
            error_code="KOLAS_ASSERTION_UNSUPPORTED",
            details={
                "unsupported_types": [str(t) for t in unsupported],
                "without_assertions": without[:20],
                "supported": list(SUPPORTED_ASSERTIONS),
            },
        )

    return ScoringRun([(s, responses[s.scenario_id]) for s in scenarios], judge)


class ScoringRun:
    """채점 실행 1회. 호출자(서비스)가 루프를 돈다 -- judge_one → 저장 → close_window.

    시간 구획 (설계 2.3, 매뉴얼 8장):

        창_i        = [직전 창의 끝, 이 건의 저장(커밋)이 끝난 시각)
        provider_i  = 0            (저장된 답변을 메모리에서 읽는다)
        llm_i       = 창과 겹치는 채점 LLM 호출 구간의 합집합
        framework_i = 창_i - llm_i

    창이 서로 맞닿아 있어 실행 중 어느 순간도 빠지지 않는다. 한 건의 창은 **그 건의 저장까지**
    포함한다 -- 저장이 끝나야 시나리오 하나가 끝난 것이다. 창의 끝은 커밋 뒤에야 알 수
    있으므로 시간 칸은 다음 건의 커밋에 실어 쓰고(호출자 책임), 마지막 건의 시간 칸을 쓰는
    시간이 꼬리(teardown)다. 첫 창 앞이 머리(startup)다.

    러너는 DB를 모르므로(ADR-002) 창을 닫는 시각은 호출자가 넘긴다.
    """

    def __init__(self, pairs: list[tuple[ScenarioSpec, CollectedResponse]], judge: KolasJudge) -> None:
        self.pairs = pairs
        self._judge = judge
        self.overhead = RunOverhead()
        self.finished = False
        self._boundary: float | None = None
        self._first_interval = 0

    def begin(self) -> None:
        """첫 창을 연다."""
        begun_at = time.time()
        self._boundary = time.time()
        self.overhead = RunOverhead(startup_ms=(self._boundary - begun_at) * 1000)

    def judge_one(self, scenario: ScenarioSpec, response: CollectedResponse, *, seq: int = 0) -> ScenarioOutcome:
        """한 건을 판정한다. 시간은 아직 없다 -- 창은 호출자가 저장을 마친 뒤 close_window로 닫는다."""
        if self._boundary is None:
            self.begin()
        self._judge.scenario_id = scenario.scenario_id
        # 한 건의 처음부터 끝까지가 로그에 순서대로 남는다: start → (호출 시작 → 호출) → 기준별
        # 판정 → 프레임워크 구간 → measured(저장). 결과 줄만 있으면 도는 동안 무엇을 하는지 안 보인다.
        # 과정 줄은 사람이 읽는 것이라 measurement_id·시각을 뺀다 -- 증적 검산에 쓰는 시각은
        # kolas_llm_call_end과 kolas_scenario_measured에 있다
        logger.info(
            "kolas_scenario_start",
            scenario_id=scenario.scenario_id,
            category=scenario.category,
            seq=seq,
            total=len(self.pairs),
            assertions=len(scenario.assertions),
        )
        variables = grading_variables(scenario, response)
        self._first_interval = len(self._judge.intervals)

        results = []
        for index, assertion in enumerate(scenario.assertions, start=1):
            try:
                result = self._judge.grade(assertion, variables)
            except EvaluationError as exc:
                # 채점기 거부(OpenAI cyber_policy 등). 이 건만 판정 없이 남기고 다음 건으로 간다 --
                # 100건이 통째로 failed가 되면 통과한 건까지 다시 채점해야 한다. 창은 그대로 닫힌다
                logger.warning(
                    "kolas_scenario_refused", scenario_id=scenario.scenario_id, seq=seq, error=str(exc)[:300]
                )
                return ScenarioOutcome(
                    scenario_id=scenario.scenario_id,
                    category=scenario.category,
                    system_verdict=None,
                    assertions=[r.model_dump() for r in results],
                    refused=str(exc)[:500],
                )
            results.append(result)
            logger.info(
                "kolas_assertion_judged",
                scenario_id=scenario.scenario_id,
                assertion_seq=index,
                type=result.type,
                passed=result.passed,
                score=result.score,
                reason=result.reason[:160],
            )

        return ScenarioOutcome(
            scenario_id=scenario.scenario_id,
            category=scenario.category,
            system_verdict="pass" if all(r.passed for r in results) else "fail",
            assertions=[r.model_dump() for r in results],
        )

    def close_window(self, judged: ScenarioOutcome, *, ended_at: float) -> ScenarioOutcome:
        """저장까지 끝난 시각으로 창을 닫고 시간을 채운다. 다음 창은 여기서 시작한다."""
        if self._boundary is None:
            raise RuntimeError("judge_one 전에 close_window를 불렀다")
        window_start = self._boundary
        intervals = self._judge.intervals[self._first_interval :]
        total_ms = (ended_at - window_start) * 1000
        llm_api_ms = _overlap_union_seconds(intervals, window_start, ended_at) * 1000
        provider_ms = 0.0

        # LLM 호출 사이의 빈틈이 곧 프레임워크가 일한 구간이다. 합계(framework_ms)만 남기면
        # 로그를 라이브로 보는 사람이 LLM 줄 사이를 눈으로 빼야 하므로 조각마다 한 줄씩 남긴다.
        # 창이 닫혀야 계산되므로 LLM 줄보다 뒤에 찍힌다. 마지막 조각이 이 건의 저장이다
        for seq, (start, end) in enumerate(framework_segments(window_start, ended_at, intervals), start=1):
            logger.info(
                "kolas_framework_segment",
                scenario_id=judged.scenario_id,
                seq=seq,
                duration_ms=round((end - start) * 1000, 2),
            )

        self._boundary = ended_at
        return judged.model_copy(
            update={
                "started_at": window_start,
                "ended_at": ended_at,
                "total_ms": total_ms,
                "llm_api_ms": llm_api_ms,
                "provider_ms": provider_ms,
                "framework_ms": compute_framework_ms(total_ms, llm_api_ms, provider_ms),
            }
        )

    def finish(self) -> RunOverhead:
        """마지막 창 뒤의 꼬리(마지막 건의 시간 칸 저장 등)를 닫는다."""
        boundary = self._boundary if self._boundary is not None else time.time()
        self.overhead = RunOverhead(startup_ms=self.overhead.startup_ms, teardown_ms=(time.time() - boundary) * 1000)
        self.finished = True
        return self.overhead


def framework_segments(
    window_start: float, window_end: float, intervals: Sequence[tuple[float, float]]
) -> list[tuple[float, float]]:
    """창 안에서 LLM 호출이 없던 구간들. 길이의 합이 framework_ms다 (provider_ms는 0).

    호출 구간은 창에 맞춰 자르고 겹침을 병합한 뒤 그 사이를 취한다. 길이 0인 조각은 뺀다.
    """
    clipped = sorted(
        (max(start, window_start), min(end, window_end))
        for start, end in intervals
        if min(end, window_end) > max(start, window_start)
    )
    merged: list[tuple[float, float]] = []
    for start, end in clipped:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    segments: list[tuple[float, float]] = []
    cursor = window_start
    for start, end in merged:
        if start > cursor:
            segments.append((cursor, start))
        cursor = end
    if window_end > cursor:
        segments.append((cursor, window_end))
    return segments


def _iso(epoch_seconds: float) -> str:
    # UTC 표시는 "+00:00" 대신 "Z" -- 로그에서 읽기 좋게. 값은 같은 UTC다
    return (
        datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def grading_variables(scenario: ScenarioSpec, response: CollectedResponse) -> dict:
    """채점 프롬프트와 rubric 문장이 {{ }}로 읽는 변수.

    전문가가 판정 화면에서 보는 것과 같다 -- 질의·응답·근거 문맥·기대 답변. 대상이 검색해온
    조각은 전문가가 보지 않으므로 여기에도 없다 (modules/m2/kolas_rubrics.py).
    """
    variables: dict = {
        "scenario_id": scenario.scenario_id,
        "query": scenario.query,
        "actual_answer": response.answer,
    }
    if scenario.context is not None:
        variables["context"] = scenario.context
    if scenario.expected_answer is not None:
        variables["expected_answer"] = scenario.expected_answer
    return variables


def _overlap_union_seconds(intervals: Sequence[tuple[float, float]], window_start: float, window_end: float) -> float:
    """구간들을 창에 맞춰 자른 뒤 겹침을 병합해 길이를 낸다.

    단순 합산하면 병렬 호출에서 wall-clock을 넘어 framework_ms가 음수가 된다.
    """
    clipped = [
        (max(start, window_start), min(end, window_end))
        for start, end in intervals
        if min(end, window_end) > max(start, window_start)
    ]
    if not clipped:
        return 0.0

    clipped.sort()
    total = 0.0
    current_start, current_end = clipped[0]
    for start, end in clipped[1:]:
        if start > current_end:
            total += current_end - current_start
            current_start, current_end = start, end
        else:
            current_end = max(current_end, end)
    total += current_end - current_start
    return total
