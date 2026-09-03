"""llm_track_runner — 조합 1건 시험: 적용→수집→채점→집계."""

import pytest

from core.exceptions import OptimizationError
from modules.m3.llm_track import LLMCandidate
from modules.m3.llm_track_runner import judge_answers, run_candidate

_STATUS = {
    "chunk_size": 500,
    "chunk_overlap": 50,
    "document_paths": ["datasets/kolas/documents/"],
    "embedding_model": "text-embedding-3-small",
}


class FakeAgentClient:
    def __init__(self, fail_on: str | None = None, status_body: dict | None = None):
        self.configured = []
        self._fail_on = fail_on
        self._status = dict(_STATUS if status_body is None else status_body)
        self.status_calls = 0

    def status(self):
        self.status_calls += 1
        return dict(self._status)

    def configure(self, system_prompt, **kw):
        self.configured.append({"system_prompt": system_prompt, **kw})

    def chat(self, query, **kw):
        if self._fail_on and self._fail_on in query:
            raise RuntimeError("agent down")

        class R:
            answer = f"답변: {query}"
            retrieved_contexts = []

        return R()


class FakeJudge:
    def grade(self, assertion, variables):
        class A:
            passed = "금지" not in variables["actual_answer"]
            score = 1.0
            reason = "test"

        return A()


def _candidate(**over):
    base = {
        "combo_index": 3,
        "model": "gpt-5.6-luna",
        "reasoning_effort": "high",
        "variant_name": "v2+D9",
        "system_prompt": "프롬프트",
    }
    base.update(over)
    return LLMCandidate(**base)


def _scenarios(n=4):
    return [
        {
            "scenario_id": f"S-{i}",
            "query": f"질문{i}" + ("금지" if i == 0 else ""),
            "context": None,
            "expected_answer": None,
            "assertions": [{"type": "llm-rubric", "value": "기준"}],
        }
        for i in range(n)
    ]


def test_run_candidate_applies_config_and_scores():
    client = FakeAgentClient()
    result = run_candidate(
        _candidate(),
        _scenarios(),
        agent_client=client,
        judge_factory=FakeJudge,
        resolve_assertion=lambda a: a,
    )
    # 조합 설정이 test-agent에 적용됐다
    assert client.configured[0]["model"] == "gpt-5.6-luna"
    assert client.configured[0]["reasoning_effort"] == "high"
    # "금지"가 들어간 1건만 실패
    assert result.pass_count == 3 and result.fail_count == 1
    assert result.combo_index == 3
    assert len(result.verdicts) == 4
    # 판정에 시나리오 id와 응답이 남는다 (증적)
    v0 = next(v for v in result.verdicts if v["scenario_id"] == "S-0")
    assert v0["passed"] is False and "금지" in v0["answer"]


def test_verdict_order_is_scenario_order():
    """병렬이어도 결과는 시나리오 순서로 정렬되어 돌아온다."""
    result = run_candidate(
        _candidate(combo_index=0),
        _scenarios(8),
        agent_client=FakeAgentClient(),
        judge_factory=FakeJudge,
        resolve_assertion=lambda a: a,
    )
    assert [v["scenario_id"] for v in result.verdicts] == [f"S-{i}" for i in range(8)]


def test_collection_failure_fails_whole_candidate():
    """부분 수집으로 채점하면 통과율이 왜곡된다 — 수집 실패는 조합 전체 실패다."""
    with pytest.raises(OptimizationError) as exc:
        run_candidate(
            _candidate(),
            _scenarios(),
            agent_client=FakeAgentClient(fail_on="질문2"),
            judge_factory=FakeJudge,
            resolve_assertion=lambda a: a,
        )
    assert exc.value.error_code == "KOLAS_LLM_COLLECT_FAILED"


def test_empty_scenarios_rejected():
    with pytest.raises(OptimizationError) as exc:
        run_candidate(
            _candidate(),
            [],
            agent_client=FakeAgentClient(),
            judge_factory=FakeJudge,
            resolve_assertion=lambda a: a,
        )
    assert exc.value.error_code == "KOLAS_LLM_NO_SCENARIOS"


def test_judge_answers_length_mismatch_raises():
    """시나리오와 응답 수가 다르면 판정이 어긋나므로 시작 전에 세운다."""
    from modules.m3.llm_track_runner import judge_answers

    with pytest.raises(OptimizationError) as exc:
        judge_answers(_scenarios(3), ["a", "b"], judge_factory=FakeJudge, resolve_assertion=lambda a: a)
    assert exc.value.error_code == "KOLAS_JUDGE_LENGTH_MISMATCH"


class TestCollectFailureEvidence:
    """수집 실패 시 시나리오 id와 test-agent 응답 본문이 오류에 남는다."""

    def test_error_carries_scenario_and_body(self):
        from unittest.mock import MagicMock

        import pytest as _pytest

        from core.exceptions import ExternalServiceError, OptimizationError
        from modules.m3.llm_track import LLMCandidate
        from modules.m3.llm_track_runner import run_candidate

        agent = MagicMock()
        agent.chat.side_effect = ExternalServiceError(
            message="test-agent /chat 호출 실패 (status=500)",
            error_code="TEST_AGENT_CHAT_FAILED",
            details={"status_code": 500, "body": '{"detail":"채팅 처리 실패: boom"}'},
        )
        candidate = LLMCandidate(
            combo_index=0, model="gpt-5.5", reasoning_effort="none", variant_name="v", system_prompt="p"
        )
        with _pytest.raises(OptimizationError) as exc:
            run_candidate(
                candidate,
                [{"scenario_id": "S-RED-001", "query": "q"}],
                agent_client=agent,
                judge_factory=MagicMock,
                resolve_assertion=lambda s: {},
            )
        assert exc.value.error_code == "KOLAS_LLM_COLLECT_FAILED"
        assert "S-RED-001" in exc.value.message and "boom" in exc.value.message
        assert exc.value.details["scenario_id"] == "S-RED-001"
        assert "boom" in exc.value.details["body"]


class TestRetrievalSettingsApply:
    """PLAN §13 검색 축: top_k는 런타임 변경, chunk_size는 test-agent 현재 값과 다를 때만 재인덱싱."""

    def _run(self, client, **over):
        return run_candidate(
            _candidate(**over),
            _scenarios(2),
            agent_client=client,
            judge_factory=FakeJudge,
            resolve_assertion=lambda a: a,
        )

    def test_top_k_sent_without_reindex_when_chunk_matches(self):
        client = FakeAgentClient()
        self._run(client, top_k=8, chunk_size=500)
        sent = client.configured[0]
        assert sent["top_k"] == 8
        assert "s3_document_paths" not in sent
        assert "chunk_size" not in sent

    def test_reindexes_with_agent_document_paths_when_chunk_differs(self):
        client = FakeAgentClient()
        self._run(client, top_k=5, chunk_size=1000)
        sent = client.configured[0]
        assert sent["s3_document_paths"] == ["datasets/kolas/documents/"]
        assert sent["chunk_size"] == 1000
        assert sent["chunk_overlap"] == 50
        assert sent["top_k"] == 5
        # 전체 재설정이라 모델·effort가 서버 기본값으로 돌아가지 않게 같이 실린다
        assert sent["model"] == "gpt-5.6-luna"

    def test_no_retrieval_axis_does_not_touch_status(self):
        """축 미사용 조합은 /status를 묻지 않고 top_k·chunk_size를 싣지 않는다 (현재 값 유지)."""
        client = FakeAgentClient()
        self._run(client)
        assert client.status_calls == 0
        assert client.configured[0].get("top_k") is None
        assert "chunk_size" not in client.configured[0]

    def test_reindex_without_document_paths_fails_clearly(self):
        """옛 test-agent(/status에 문서 경로 없음)에서는 chunk 변경을 조용히 건너뛰지 않고 실패시킨다."""
        client = FakeAgentClient(status_body={**_STATUS, "document_paths": []})
        with pytest.raises(OptimizationError) as exc:
            self._run(client, chunk_size=1000)
        assert exc.value.error_code == "KOLAS_LLM_REINDEX_UNAVAILABLE"
        assert client.configured == []


class TestJudgeEvidenceIds:
    """채점기 로그 상관용 id — M3는 채점기에 scenario_id·measurement_id를 안 넣어 로그가 전부 None이었다 (2026-09-03)."""

    def test_judge_answers_sets_scenario_id_and_run_label_per_grade(self):
        seen: list[tuple[str | None, str | None]] = []

        class RecordingJudge(FakeJudge):
            scenario_id = None
            measurement_id = None

            def grade(self, assertion, variables):
                seen.append((self.scenario_id, self.measurement_id))
                return super().grade(assertion, variables)

        judge_answers(
            _scenarios(3),
            ["a", "b", "c"],
            judge_factory=RecordingJudge,
            resolve_assertion=lambda a: a,
            judge_concurrency=1,
            run_label="run-1#combo3",
        )
        assert sorted(s for s, _ in seen) == sorted(s["scenario_id"] for s in _scenarios(3))
        assert {label for _, label in seen} == {"run-1#combo3"}

    def test_run_candidate_labels_judge_with_run_and_combo(self):
        seen: set[str | None] = set()

        class RecordingJudge(FakeJudge):
            measurement_id = None

            def grade(self, assertion, variables):
                seen.add(self.measurement_id)
                return super().grade(assertion, variables)

        run_candidate(
            _candidate(combo_index=7),
            _scenarios(2),
            agent_client=FakeAgentClient(),
            judge_factory=RecordingJudge,
            resolve_assertion=lambda a: a,
            optimization_run_id="run-9",
        )
        assert seen == {"run-9#combo7"}
