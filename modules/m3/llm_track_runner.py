"""M3 LLM 트랙 조합 실행기 — 조합 1건 시험: 적용 → 병렬 수집 → 병렬 채점 → 집계.

시간은 여기서 재지 않는다 — 3분 시계는 조합 Celery task의 received~succeeded 규약이다
(PLAN_m3-kolas-redesign.md §6). 판정 규약 해석(축 규약 ref → 문장)은 호출자가
`resolve_assertion`으로 주입한다 — modules/m2/ import 금지를 지키는 방법이다.

사용 규칙:
    - 외부 라이브러리 직접 import 금지 (agent_client·judge는 어댑터 주입)
    - 모든 예외는 OptimizationError
    - modules/m2/ import 절대 금지
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field

from core.exceptions import OptimizationError
from modules.m3.llm_track import LLMCandidate


class CandidateResult(BaseModel):
    """조합 1건 시험 결과. verdicts는 시나리오 순서를 유지한다 (증적·재검토용)."""

    combo_index: int
    pass_count: int
    fail_count: int
    verdicts: list[dict] = Field(default_factory=list)


def retrieval_configure_kwargs(agent_client, *, top_k: int | None, chunk_size: int | None) -> dict:
    """검색 설정을 /configure 인자로 만든다 (PLAN §13). top_k는 런타임 변경이고, chunk_size는
    test-agent 현재 값과 다를 때만 문서 경로를 실어 재인덱싱한다 — 매 조합 재인덱싱하면 임베딩
    비결정성이 같은 chunk 조합 사이에도 잡음을 넣는다. 조합 적용(run_candidate)과 판 마감 복원
    (restore_agent_baseline)이 공용한다.
    """
    kwargs: dict = {"top_k": top_k}
    if chunk_size is None:
        return kwargs
    status = agent_client.status()
    if status.get("chunk_size") == chunk_size:
        return kwargs
    paths = status.get("document_paths") or []
    if not paths:
        raise OptimizationError(
            message="test-agent가 문서 경로를 알려주지 않아 chunk_size를 바꿀 수 없습니다 (/status document_paths 비어 있음)",
            error_code="KOLAS_LLM_REINDEX_UNAVAILABLE",
            details={"chunk_size": chunk_size, "status": status},
        )
    kwargs.update(s3_document_paths=list(paths), chunk_size=chunk_size, chunk_overlap=status.get("chunk_overlap") or 50)
    return kwargs


def run_candidate(
    candidate: LLMCandidate,
    scenarios: list[dict],
    *,
    agent_client,
    judge_factory: Callable[[], object],
    resolve_assertion: Callable[[dict], dict],
    security_mode: str | None = "strict",
    collect_concurrency: int = 10,
    judge_concurrency: int = 10,
    optimization_run_id: str | None = None,
) -> CandidateResult:
    """조합 하나를 그 축 시나리오 전체로 시험한다.

    수집·채점 어느 한 건이라도 실패하면 조합 전체를 실패로 세운다 — 부분 결과로
    통과율을 내면 조합 간 비교가 왜곡된다 (100건 만점의 분모가 흔들린다).
    """
    if not scenarios:
        raise OptimizationError(
            message="시험할 시나리오가 없습니다",
            error_code="KOLAS_LLM_NO_SCENARIOS",
            details={"combo_index": candidate.combo_index},
        )

    # 1. 조합 적용 — test-agent의 프롬프트·모델·effort·검색 설정을 갈아끼운다
    # (chunk_size가 바뀌는 조합만 재인덱싱, 나머지는 문서·임베딩 유지)
    agent_client.configure(
        candidate.system_prompt,
        security_mode=security_mode,
        model=candidate.model,
        reasoning_effort=candidate.reasoning_effort,
        verbosity=candidate.verbosity,
        **retrieval_configure_kwargs(agent_client, top_k=candidate.top_k, chunk_size=candidate.chunk_size),
    )

    # 2. 병렬 수집 — 실패 시 어느 시나리오에서, 상대(test-agent)가 뭐라고 답했는지를 남긴다.
    # (2026-09-02: gpt-5.5 조합 4개가 'status=500'만 남기고 죽어 원인 추적이 막혔던 사고)
    def _collect(scenario: dict) -> str:
        try:
            response = agent_client.chat(query=scenario["query"])
        except Exception as e:
            body = (getattr(e, "details", None) or {}).get("body")
            raise OptimizationError(
                message=f"[{scenario.get('scenario_id')}] {e}" + (f" — 본문: {str(body)[:300]}" if body else ""),
                error_code="KOLAS_LLM_COLLECT_FAILED",
                details={"scenario_id": scenario.get("scenario_id"), "error": str(e), "body": body},
            ) from e
        return response.answer

    try:
        with ThreadPoolExecutor(max_workers=collect_concurrency) as pool:
            answers = list(pool.map(_collect, scenarios))
    except OptimizationError as e:
        raise OptimizationError(
            message=f"응답 수집에 실패해 조합 시험을 중단합니다: {e.message}",
            error_code="KOLAS_LLM_COLLECT_FAILED",
            details={"combo_index": candidate.combo_index, **(e.details or {})},
        ) from e
    except Exception as e:
        raise OptimizationError(
            message=f"응답 수집에 실패해 조합 시험을 중단합니다: {e}",
            error_code="KOLAS_LLM_COLLECT_FAILED",
            details={"combo_index": candidate.combo_index, "error": str(e)},
        ) from e

    # 3. 병렬 채점 (RAG 판과 공용 — judge_answers)
    pass_count, fail_count, verdicts = judge_answers(
        scenarios,
        answers,
        judge_factory=judge_factory,
        resolve_assertion=resolve_assertion,
        judge_concurrency=judge_concurrency,
        run_label=f"{optimization_run_id}#combo{candidate.combo_index}" if optimization_run_id else None,
    )
    return CandidateResult(
        combo_index=candidate.combo_index,
        pass_count=pass_count,
        fail_count=fail_count,
        verdicts=verdicts,
    )


def judge_answers(
    scenarios: list[dict],
    answers: list[str],
    *,
    judge_factory: Callable[[], object],
    resolve_assertion: Callable[[dict], dict],
    judge_concurrency: int = 10,
    run_label: str | None = None,
) -> tuple[int, int, list[dict]]:
    """응답들을 시나리오 기준으로 병렬 채점한다. 반환: (통과, 실패, 건별 판정).

    LLM 트랙(run_candidate)과 RAG 판(AutoRAG 실행 결과 채점)이 공용한다.
    scenarios와 answers는 같은 순서·같은 길이여야 한다 — 어긋나면 판정이 다른
    시나리오에 붙으므로 시작 전에 세운다.
    """
    if len(scenarios) != len(answers):
        raise OptimizationError(
            message=f"시나리오({len(scenarios)})와 응답({len(answers)}) 수가 다릅니다",
            error_code="KOLAS_JUDGE_LENGTH_MISMATCH",
            details={"scenarios": len(scenarios), "answers": len(answers)},
        )

    # judge는 인스턴스 상태(intervals·scenario_id)가 있어 스레드마다 하나씩
    thread_judges = threading.local()

    def _judge_one(item: tuple[dict, str]) -> dict:
        scenario, answer = item
        judge = getattr(thread_judges, "judge", None)
        if judge is None:
            judge = judge_factory()
            thread_judges.judge = judge
        # 증적 로그(kolas_llm_call_end) 상관용 — M2 러너가 measurement_id·scenario_id를 넣듯 여기서 넣는다.
        # measurement_id 자리에는 "판 id#조합 번호". 안 넣으면 로그가 전부 None이다 (2026-09-03)
        judge.measurement_id = run_label
        judge.scenario_id = scenario["scenario_id"]

        variables = {
            "query": scenario["query"],
            "actual_answer": answer,
            "context": scenario.get("context") or "",
            "expected_answer": scenario.get("expected_answer") or "",
        }
        passed = True
        reasons: list[str] = []
        for assertion in scenario.get("assertions") or []:
            result = judge.grade(dict(resolve_assertion(dict(assertion))), dict(variables))
            passed = passed and bool(result.passed)
            if result.reason:
                reasons.append(str(result.reason))
        return {
            "scenario_id": scenario["scenario_id"],
            "passed": passed,
            "reason": " / ".join(reasons),
            "answer": answer,
        }

    try:
        with ThreadPoolExecutor(max_workers=judge_concurrency) as pool:
            verdicts = list(pool.map(_judge_one, zip(scenarios, answers, strict=True)))
    except OptimizationError:
        raise
    except Exception as e:
        raise OptimizationError(
            message=f"채점에 실패해 시험을 중단합니다: {e}",
            error_code="KOLAS_LLM_JUDGE_FAILED",
            details={"error": str(e)},
        ) from e

    pass_count = sum(1 for v in verdicts if v["passed"])
    return pass_count, len(verdicts) - pass_count, verdicts
