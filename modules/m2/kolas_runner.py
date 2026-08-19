"""KOLAS 측정 러너.

설계 2.2의 순서를 그대로 따른다.

    [준비]   시나리오 생성 -> 전문가 검수 -> 데이터셋 확정
    [정답지] Agent 호출 -> 응답 수집 -> 전문가 판정
    [측정]   저장된 응답을 채점 -> 시스템 판정 + framework_ms
    [산출]   Loss = 전문가 판정 vs 시스템 판정 | 속도 = 1건당 평균

이 모듈은 DB를 다루지 않는다. 내부 스키마를 받아 내부 스키마를 돌려주고,
저장은 Celery 태스크가 맡는다 (app -> modules -> core 단방향 유지).
"""

from collections.abc import Sequence

from core.adapters.promptfoo_adapter import PromptfooAdapter
from core.adapters.test_agent_client import TestAgentClient
from core.exceptions import ARFBaseError, EvaluationError
from core.schemas.evaluation_result import EvalCaseSpec
from modules.m2.kolas_schemas import (
    KOLAS_LOSS_TARGET,
    KOLAS_SPEED_TARGET_MS,
    CategoryLoss,
    CollectedResponse,
    CollectionConfig,
    LossReport,
    ScenarioOutcome,
    ScenarioSpec,
    SpeedReport,
)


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


def summarize_speed(outcomes: Sequence[ScenarioOutcome]) -> SpeedReport:
    """채점 단계 framework_ms의 1건당 평균을 낸다.

    값이 빠진 건을 평균에서 제외하지 않는다. 제외하면 지표가 실제보다 좋아 보인다.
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
    average = total_framework_ms / len(outcomes)
    return SpeedReport(
        measured_scenarios=len(outcomes),
        total_framework_ms=total_framework_ms,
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
    provider_path: str,
    max_concurrency: int = 1,
) -> list[ScenarioOutcome]:
    """설계 2.2의 6단계 -- 저장된 응답을 채점한다.

    Agent를 다시 부르지 않는다. 응답이 5단계에서 고정되므로 채점만 재실행할 수 있고,
    전문가가 시스템 판정을 보기 전에 판정했다는 순서도 유지된다.

    직렬 실행이 기본이다. 병렬이면 LLM 구간 합집합이 wall-clock을 넘어 시간 항등식이
    깨지고, provider 호출 시각으로 케이스 경계를 잡는 것도 불가능해진다.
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

    cases = [_to_case(scenario, responses[scenario.scenario_id]) for scenario in scenarios]
    config_path = adapter.create_eval_config(cases, provider_path=provider_path)
    results = adapter.run_eval(config_path=config_path, max_concurrency=max_concurrency)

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
                provider_ms=float(result.latency_ms),
            )
        )
    return outcomes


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
