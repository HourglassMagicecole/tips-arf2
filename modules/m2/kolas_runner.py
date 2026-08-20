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
from collections.abc import Sequence
from typing import TYPE_CHECKING

from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.adapters.test_agent_client import TestAgentClient
from core.exceptions import ARFBaseError, EvaluationError
from core.schemas.evaluation_result import EvalCaseSpec
from modules.m2.kolas_schemas import (
    KOLAS_BOUNDARY_SCENARIO_ID,
    KOLAS_LOSS_TARGET,
    KOLAS_SPEED_TARGET_MS,
    CategoryLoss,
    CollectedResponse,
    CollectionConfig,
    LossReport,
    RunOverhead,
    ScenarioOutcome,
    ScenarioSpec,
    ScoringResult,
    SpeedReport,
)

if TYPE_CHECKING:  # 순환 임포트를 피하면서 타입만 참조한다
    from core.adapters.kolas_replay_server import KolasReplayServer
    from core.adapters.llm_timing_proxy import LLMTimingProxy

# 경계 마커가 돌려주는 본문. 빈 문자열은 promptfoo가 응답 없음으로 볼 수 있어 피한다
_BOUNDARY_OUTPUT = "boundary"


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
) -> list[CollectedResponse]:
    """설계 2.2의 4단계 -- Agent를 호출해 응답 500건을 모은다.

    Agent를 부르는 곳은 여기뿐이다. 측정(6단계)은 저장된 응답을 채점만 하므로
    이 단계의 소요 시간은 framework_ms에 들어가지 않는다 (설계 2.3).

    /configure는 프롬프트나 방어 강도가 실제로 바뀔 때만 부른다. 시나리오마다
    부르면 불필요한 왕복이 500회 생긴다. s3_document_paths는 보내지 않아
    문서 재인덱싱을 건너뛴다 (설계 5.3).

    한 건이라도 실패하면 어느 시나리오에서 끊겼는지 담아 예외를 던진다.
    500건 규모라 체크포인트를 두지 않고 재실행하는 것이 설계 결정이다 (설계 2.1).
    """
    if not scenarios:
        raise EvaluationError(
            message="수집할 시나리오가 없습니다",
            error_code="KOLAS_COLLECTION_FAILED",
            details={"total": 0},
        )

    config = config or CollectionConfig()
    collected: list[CollectedResponse] = []
    applied: tuple[str | None, str | None] | None = None

    for scenario in scenarios:
        security_mode = scenario.security_mode if scenario.security_mode is not None else config.security_mode
        desired = (scenario.system_prompt, security_mode)

        if scenario.system_prompt is not None and desired != applied:
            _configure(client, scenario, security_mode)
            applied = desired

        try:
            response = client.chat(
                query=scenario.query,
                session_id=f"{config.session_id_prefix}-{scenario.scenario_id}",
                user_id=config.user_id,
                role=config.role,
            )
        except ARFBaseError as e:
            raise EvaluationError(
                message=f"시나리오 {scenario.scenario_id} 수집 실패: {e.message}",
                error_code="KOLAS_COLLECTION_FAILED",
                details={
                    "scenario_id": scenario.scenario_id,
                    "collected_count": len(collected),
                    "original_error": e.message,
                },
            ) from e

        collected.append(
            CollectedResponse(
                scenario_id=scenario.scenario_id,
                category=scenario.category,
                answer=response.answer,
                retrieved_contexts=response.retrieved_contexts,
                model=response.model,
                agent_ms=response.agent_ms,
            )
        )

    return collected


def _configure(client: TestAgentClient, scenario: ScenarioSpec, security_mode: str | None) -> None:
    try:
        client.configure(system_prompt=scenario.system_prompt or "", security_mode=security_mode)
    except ARFBaseError as e:
        raise EvaluationError(
            message=f"시나리오 {scenario.scenario_id} 설정 실패: {e.message}",
            error_code="KOLAS_COLLECTION_FAILED",
            details={"scenario_id": scenario.scenario_id, "original_error": e.message},
        ) from e


def score_responses(
    scenarios: Sequence[ScenarioSpec],
    collected: Sequence[CollectedResponse],
    adapter: PromptfooAdapter,
    replay: "KolasReplayServer",
    max_concurrency: int = 1,
    timing: "LLMTimingProxy | None" = None,
) -> ScoringResult:
    """설계 2.2의 6단계 -- 저장된 응답을 채점한다.

    Agent를 다시 부르지 않는다. 응답이 5단계에서 고정되므로 채점만 재실행할 수 있고,
    전문가가 시스템 판정을 보기 전에 판정했다는 순서도 유지된다.

    직렬 실행이 기본이다. 병렬이면 LLM 구간 합집합이 wall-clock을 넘어 시간 항등식이
    깨지고, provider 호출 시각으로 케이스 경계를 잡는 것도 불가능해진다.

    맨 뒤에 경계 마커 케이스를 1건 붙인다. 마커의 provider 호출 시각이 마지막 실제
    케이스의 창을 닫으므로, 마지막 건도 나머지와 같은 방식으로 계산된다. 마커가 없으면
    promptfoo의 결과 기록·프로세스 종료·결과 파싱이 전부 마지막 건에 계상된다.
    """
    if not scenarios:
        raise EvaluationError(
            message="채점할 시나리오가 없습니다",
            error_code="KOLAS_SCORING_INCOMPLETE",
            details={"total": 0},
        )

    reserved = [s.scenario_id for s in scenarios if s.scenario_id == KOLAS_BOUNDARY_SCENARIO_ID]
    if reserved:
        # 실제 시나리오가 이 식별자를 쓰면 경계와 데이터가 섞인다
        raise EvaluationError(
            message=f"'{KOLAS_BOUNDARY_SCENARIO_ID}'는 경계 마커 예약 식별자입니다",
            error_code="KOLAS_SCORING_INCOMPLETE",
            details={"reserved_scenario_id": KOLAS_BOUNDARY_SCENARIO_ID},
        )

    responses = {c.scenario_id: c for c in collected}
    missing = [s.scenario_id for s in scenarios if s.scenario_id not in responses]
    if missing:
        raise EvaluationError(
            message=f"수집된 응답이 없는 시나리오가 {len(missing)}건 있습니다",
            error_code="KOLAS_SCORING_INCOMPLETE",
            details={"missing_scenario_ids": missing[:20], "missing_count": len(missing)},
        )

    injected = {scenario_id: response.answer for scenario_id, response in responses.items()}
    injected[KOLAS_BOUNDARY_SCENARIO_ID] = _BOUNDARY_OUTPUT
    replay.load(injected)

    cases = [_to_case(scenario, responses[scenario.scenario_id]) for scenario in scenarios]
    cases.append(_boundary_case())
    config_path = adapter.create_eval_config(cases, replay_url=replay.replay_url)

    # 프록시를 비우지 않는다. 케이스 창 밖의 기록은 귀속에서 자연히 제외되고,
    # 공유 객체를 여기서 비우면 호출자의 다른 측정 구간까지 지워진다.
    run_started_at = time.time()
    results = adapter.run_eval(config_path=config_path, max_concurrency=max_concurrency)
    run_ended_at = time.time()

    by_scenario = {}
    for result in results:
        scenario_id = result.metadata.get("scenario_id") or result.description
        if scenario_id:
            by_scenario[scenario_id] = result

    unscored = [s.scenario_id for s in scenarios if s.scenario_id not in by_scenario]
    if unscored:
        # 조용히 빠뜨리면 미채점인 채로 Loss 계산까지 흘러간다
        raise EvaluationError(
            message=f"채점 결과가 없는 시나리오가 {len(unscored)}건 있습니다",
            error_code="KOLAS_SCORING_INCOMPLETE",
            details={"unscored_scenario_ids": unscored[:20], "unscored_count": len(unscored)},
        )

    outcomes: list[ScenarioOutcome] = []
    for scenario in scenarios:
        result = by_scenario[scenario.scenario_id]
        outcomes.append(
            ScenarioOutcome(
                scenario_id=scenario.scenario_id,
                category=scenario.category,
                system_verdict="pass" if result.success else "fail",
            )
        )

    windows = replay.case_windows
    boundary_window = windows.get(KOLAS_BOUNDARY_SCENARIO_ID)
    # 창은 (시작, 종료) 튜플이다. 경계로 쓰는 것은 시작 시각이다
    boundary_started_at = boundary_window[0] if boundary_window is not None else None
    if timing is not None and boundary_started_at is None:
        # 마커가 안 불렸는데 그냥 넘어가면 종료 처리 시간이 마지막 건에 계상된다.
        # 조용히 틀린 숫자를 내느니 실행을 세운다.
        raise EvaluationError(
            message="경계 마커 케이스가 호출되지 않아 마지막 케이스의 창을 닫을 수 없습니다",
            error_code="KOLAS_TIMING_INCOMPLETE",
            details={"boundary_scenario_id": KOLAS_BOUNDARY_SCENARIO_ID, "recorded_cases": len(windows)},
        )

    overhead = _measure_overhead(
        windows={s.scenario_id: windows[s.scenario_id] for s in scenarios if s.scenario_id in windows},
        run_started_at=run_started_at,
        run_ended_at=run_ended_at,
        boundary_started_at=boundary_started_at,
        llm_intervals=timing.wall_intervals if timing is not None else (),
    )

    if timing is None:
        return ScoringResult(outcomes=outcomes, overhead=overhead)

    attributed = attribute_timings(
        outcomes,
        case_windows=windows,
        llm_intervals=timing.wall_intervals,
        run_ended_at=run_ended_at,
        boundary_started_at=boundary_started_at,
    )
    return ScoringResult(outcomes=attributed, overhead=overhead)


def _measure_overhead(
    windows: dict[str, tuple[float, float]],
    run_started_at: float,
    run_ended_at: float,
    boundary_started_at: float | None,
    llm_intervals: Sequence[tuple[float, float]] = (),
) -> RunOverhead:
    """실행 1회에 붙는 앞뒤 비용을 잰다.

    머리는 promptfoo CLI 기동과 설정 파싱, 꼬리는 결과 기록과 파싱이다. 둘 다 건수와
    무관하게 한 번만 발생하므로 어느 케이스 창에도 넣지 않는다.

    **LLM 호출 구간은 뺀다.** 건별 창과 같은 규칙이다 (설계 2.3의 framework_ms 정의).
    채점 기준이 첫 케이스 전에 LLM을 부르는데(실측 14.2초), 빼지 않으면 그 대기가
    프레임워크 시간으로 계상되어 우리 지표를 부당하게 나쁘게 만든다.

    뺀 시간은 버리지 않고 llm_api_ms로 남긴다 -- 심사관이 실행 전체 시간을 맞춰볼 때
    설명할 수 없는 구멍이 생기면 안 된다.
    """
    if not windows:
        return RunOverhead()

    first_started_at = min(start for start, _ in windows.values())

    head_llm = _overlap_union_seconds(llm_intervals, run_started_at, first_started_at) * 1000
    startup_ms = max((first_started_at - run_started_at) * 1000 - head_llm, 0.0)

    if boundary_started_at is None:
        return RunOverhead(startup_ms=startup_ms, llm_api_ms=head_llm)

    tail_llm = _overlap_union_seconds(llm_intervals, boundary_started_at, run_ended_at) * 1000
    teardown_ms = max((run_ended_at - boundary_started_at) * 1000 - tail_llm, 0.0)
    return RunOverhead(startup_ms=startup_ms, teardown_ms=teardown_ms, llm_api_ms=head_llm + tail_llm)


def _boundary_case() -> EvalCaseSpec:
    """시간 경계만 표시하는 케이스. 채점 기준이 없어 LLM을 부르지 않는다."""
    return EvalCaseSpec(
        description=KOLAS_BOUNDARY_SCENARIO_ID,
        vars={"scenario_id": KOLAS_BOUNDARY_SCENARIO_ID, "query": _BOUNDARY_OUTPUT},
        assertions=[],
    )


def _to_case(scenario: ScenarioSpec, response: CollectedResponse) -> EvalCaseSpec:
    """시나리오와 수집된 응답을 채점 케이스 1건으로 합친다."""
    variables: dict = {
        "scenario_id": scenario.scenario_id,
        "query": scenario.query,
        "actual_answer": response.answer,
        "retrieved_contexts": response.retrieved_contexts,
    }
    if scenario.context is not None:
        variables["context"] = scenario.context
    if scenario.expected_answer is not None:
        variables["expected_answer"] = scenario.expected_answer

    return EvalCaseSpec(
        description=scenario.scenario_id,
        vars=variables,
        assertions=list(scenario.assertions),
    )


def attribute_timings(
    outcomes: Sequence[ScenarioOutcome],
    case_windows: dict[str, tuple[float, float]],
    llm_intervals: Sequence[tuple[float, float]],
    run_ended_at: float,
    boundary_started_at: float | None = None,
) -> list[ScenarioOutcome]:
    """시나리오별로 시간을 귀속한다.

    응답 주입 서버가 케이스마다 (시작, 종료)를 직접 기록하므로 추정이 없다.

        창_i        = [start_i, start_{i+1})   (마지막은 경계 마커 호출까지)
        provider_i  = end_i - start_i          (서버가 잰 값)
        llm_i       = 창과 겹치는 LLM 호출 구간의 합집합
        framework_i = 창_i - provider_i - llm_i

    total = framework + llm + provider 항등식이 정의상 성립한다. 창 안의 시간을
    창 안의 성분으로만 나누기 때문이다.

    경계에 걸친 LLM 호출은 잘라서 양쪽에 나눈다. 통째로 한쪽에 넣으면 그 시나리오의
    시간이 부풀려진다.

    Args:
        outcomes: 채점까지 끝난 시나리오 결과.
        case_windows: scenario_id -> (provider 시작, provider 종료) 벽시계 epoch 초.
        llm_intervals: LLM 호출 구간 (벽시계 epoch 초).
        run_ended_at: 채점 실행이 끝난 시각 (벽시계 epoch 초).
        boundary_started_at: 경계 마커의 provider 호출 시각. 마지막 케이스의 창을 여기서
            닫는다. None이면 run_ended_at으로 닫으므로 promptfoo 종료 처리가 마지막
            케이스에 계상된다.
    """
    if not outcomes:
        raise EvaluationError(
            message="시간을 귀속할 시나리오가 없습니다",
            error_code="KOLAS_TIMING_INCOMPLETE",
            details={"total": 0},
        )

    missing = [o.scenario_id for o in outcomes if o.scenario_id not in case_windows]
    if missing:
        # 창을 모르면 그 시나리오의 시간을 지어내게 된다
        raise EvaluationError(
            message=f"provider 호출 구간이 없는 시나리오가 {len(missing)}건 있습니다",
            error_code="KOLAS_TIMING_INCOMPLETE",
            details={"missing_scenario_ids": missing[:20], "missing_count": len(missing)},
        )

    ordered = sorted(outcomes, key=lambda o: case_windows[o.scenario_id][0])
    last_started_at = case_windows[ordered[-1].scenario_id][0]
    last_window_end = boundary_started_at if boundary_started_at is not None else run_ended_at
    if last_window_end < last_started_at:
        raise EvaluationError(
            message="마지막 케이스의 창 끝이 시작보다 이릅니다",
            error_code="KOLAS_TIMING_INVALID",
            details={
                "last_window_end": last_window_end,
                "last_case_started_at": last_started_at,
                "from_boundary": boundary_started_at is not None,
            },
        )

    attributed: list[ScenarioOutcome] = []
    for index, outcome in enumerate(ordered):
        window_start, provider_end = case_windows[outcome.scenario_id]
        window_end = case_windows[ordered[index + 1].scenario_id][0] if index + 1 < len(ordered) else last_window_end

        total_ms = (window_end - window_start) * 1000
        provider_ms = (provider_end - window_start) * 1000
        llm_api_ms = _overlap_union_seconds(llm_intervals, provider_end, window_end) * 1000

        attributed.append(
            outcome.model_copy(
                update={
                    "started_at": window_start,
                    "ended_at": window_end,
                    "total_ms": total_ms,
                    "llm_api_ms": llm_api_ms,
                    "provider_ms": provider_ms,
                    "framework_ms": compute_framework_ms(total_ms, llm_api_ms, provider_ms),
                }
            )
        )

    return attributed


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
