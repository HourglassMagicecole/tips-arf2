"""M3 LLM 트랙 Celery task — 등록·직렬 체인·best 선발 (PLAN_m3-kolas-stage3.md Task E)."""

from __future__ import annotations


class TestTaskRegistration:
    def test_tasks_registered(self) -> None:
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        for name in ("m3.llm_optimize", "m3.run_llm_combination", "m3.finalize_llm"):
            assert name in celery_app.tasks, name

    def test_queue_routing_covers_llm_tasks(self) -> None:
        """m3.* 패턴이라 신규 태스크도 optimization 큐로 간다."""
        from core.tasks.celery_app import celery_app

        assert celery_app.conf.task_routes["m3.*"]["queue"] == "optimization"


class TestBuildLlmChain:
    def test_chain_is_serial_and_ends_with_finalize(self) -> None:
        """조합은 chord(병렬)가 아니라 chain(직렬)이다 — test-agent 전역 설정 공유 때문."""
        from celery.canvas import _chain

        from core.tasks.m3_tasks import _build_llm_chain

        combos = [
            {"combo_index": i, "model": "m", "reasoning_effort": "none", "variant_name": f"v{i}", "system_prompt": "p"}
            for i in range(3)
        ]
        workflow = _build_llm_chain("run-1", combos)

        assert isinstance(workflow, _chain)
        assert len(workflow.tasks) == 4  # 조합 3 + finalize 1
        assert workflow.tasks[-1].task == "m3.finalize_llm"
        assert all(sig.task == "m3.run_llm_combination" for sig in workflow.tasks[:-1])
        # 인자 불변 시그니처(si) — chain이 이전 결과를 다음 인자로 밀어넣지 않게
        assert all(sig.immutable for sig in workflow.tasks)


class TestSelectBestLlmTrial:
    def test_max_pass_count_wins(self) -> None:
        from core.tasks.m3_tasks import _select_best_llm_trial

        trials = [
            {"combo_index": 0, "pass_count": 90, "status": "completed"},
            {"combo_index": 1, "pass_count": 96, "status": "completed"},
            {"combo_index": 2, "pass_count": 93, "status": "completed"},
        ]
        assert _select_best_llm_trial(trials)["combo_index"] == 1

    def test_tie_breaks_to_lower_index(self) -> None:
        """동률이면 낮은 combo_index — 결정적이어야 재현된다."""
        from core.tasks.m3_tasks import _select_best_llm_trial

        trials = [
            {"combo_index": 2, "pass_count": 96, "status": "completed"},
            {"combo_index": 1, "pass_count": 96, "status": "completed"},
        ]
        assert _select_best_llm_trial(trials)["combo_index"] == 1

    def test_failed_trials_excluded(self) -> None:
        from core.tasks.m3_tasks import _select_best_llm_trial

        trials = [
            {"combo_index": 0, "pass_count": 99, "status": "failed"},
            {"combo_index": 1, "pass_count": 90, "status": "completed"},
        ]
        assert _select_best_llm_trial(trials)["combo_index"] == 1

    def test_no_completed_trials_returns_none(self) -> None:
        from core.tasks.m3_tasks import _select_best_llm_trial

        assert _select_best_llm_trial([{"combo_index": 0, "pass_count": 1, "status": "failed"}]) is None


class TestWorkerDeps:
    def test_llm_track_factories_present(self) -> None:
        """worker_deps가 LLM 트랙 의존(클라이언트·judge·규약 해석)을 제공한다."""
        from core.tasks.worker_deps import init_m3_worker_deps

        deps = init_m3_worker_deps()
        assert callable(deps["test_agent_client_factory"])
        assert callable(deps["kolas_judge_factory"])
        assert callable(deps["resolve_assertion"])


class TestAgentBaselineRestore:
    """판 전후로 test-agent 운영 구성이 보존된다 — 판이 조합마다 갈아끼운 변형이 남지 않는다."""

    def test_snapshot_picks_baseline_keys(self) -> None:
        from unittest.mock import MagicMock

        from core.tasks.m3_tasks import snapshot_agent_baseline

        client = MagicMock()
        client.status.return_value = {
            "system_prompt": "페르소나",
            "model": "gpt-5.6-luna",
            "reasoning_effort": "none",
            "verbosity": None,
            "security_mode": "strict",
            "document_count": 10,  # 박제 대상 아님
        }
        assert snapshot_agent_baseline(client) == {
            "system_prompt": "페르소나",
            "model": "gpt-5.6-luna",
            "reasoning_effort": "none",
            "verbosity": None,
            "security_mode": "strict",
            # 검색 설정 (PLAN §13). 옛 test-agent면 None으로 남는다
            "top_k": None,
            "chunk_size": None,
            "chunk_overlap": None,
            "chunk_count": None,
            "embedding_model": None,
            "document_paths": None,
        }

    def test_restore_configures_agent_with_baseline(self) -> None:
        from unittest.mock import MagicMock

        from core.tasks.m3_tasks import restore_agent_baseline

        client = MagicMock()
        ok = restore_agent_baseline(
            client,
            {
                "system_prompt": "페르소나",
                "model": "gpt-5.6-luna",
                "reasoning_effort": "none",
                "verbosity": None,
                "security_mode": "strict",
            },
        )
        assert ok is True
        client.configure.assert_called_once_with(
            "페르소나", security_mode="strict", model="gpt-5.6-luna", reasoning_effort="none", verbosity="", top_k=None
        )
        client.status.assert_not_called()  # chunk_size 없으면 재인덱싱 여부를 물을 필요가 없다

    def test_restore_skips_without_baseline(self) -> None:
        from unittest.mock import MagicMock

        from core.tasks.m3_tasks import restore_agent_baseline

        client = MagicMock()
        assert restore_agent_baseline(client, None) is False
        client.configure.assert_not_called()


_RETRIEVAL_BASELINE = {
    "system_prompt": "페르소나",
    "model": "gpt-5.6-luna",
    "reasoning_effort": "none",
    "verbosity": None,
    "security_mode": "strict",
    "top_k": 5,
    "chunk_size": 500,
    "chunk_overlap": 50,
    "chunk_count": 34,
    "embedding_model": "text-embedding-3-small",
    "document_paths": ["datasets/kolas/documents/"],
}


class TestAgentBaselineRetrieval:
    """PLAN §13: 새 판은 검색 설정도 박제·복원한다. chunk_size는 값이 바뀐 경우만 재인덱싱."""

    def test_snapshot_includes_retrieval_settings(self) -> None:
        from unittest.mock import MagicMock

        from core.tasks.m3_tasks import snapshot_agent_baseline

        client = MagicMock()
        client.status.return_value = {**_RETRIEVAL_BASELINE, "configured": True}
        assert snapshot_agent_baseline(client) == _RETRIEVAL_BASELINE

    def test_restore_sends_top_k_only_when_chunk_unchanged(self) -> None:
        from unittest.mock import MagicMock

        from core.tasks.m3_tasks import restore_agent_baseline

        client = MagicMock()
        client.status.return_value = {"chunk_size": 500, "chunk_overlap": 50, "document_paths": ["x/"]}
        assert restore_agent_baseline(client, _RETRIEVAL_BASELINE) is True
        kwargs = client.configure.call_args.kwargs
        assert kwargs["top_k"] == 5
        assert "s3_document_paths" not in kwargs

    def test_restore_reindexes_when_last_combo_changed_chunk(self) -> None:
        from unittest.mock import MagicMock

        from core.tasks.m3_tasks import restore_agent_baseline

        client = MagicMock()
        client.status.return_value = {"chunk_size": 1000, "chunk_overlap": 50, "document_paths": ["x/"]}
        restore_agent_baseline(client, _RETRIEVAL_BASELINE)
        kwargs = client.configure.call_args.kwargs
        assert kwargs["s3_document_paths"] == ["x/"]
        assert kwargs["chunk_size"] == 500
        assert kwargs["top_k"] == 5
        assert kwargs["model"] == "gpt-5.6-luna"  # 전체 재설정에서 모델이 기본값으로 안 돌아가게


class TestSelectBestExcludesBaseline:
    """PLAN §13: 기본 조합이 1등이면 '개선된 조합 없음'이 정직한 결과 — best에서 제외."""

    def test_baseline_trials_excluded(self) -> None:
        from core.tasks.m3_tasks import _select_best_llm_trial

        trials = [
            {"combo_index": 0, "pass_count": 99, "status": "completed", "combo_config": {"baseline": True}},
            {"combo_index": 1, "pass_count": 90, "status": "completed", "combo_config": {"baseline": False}},
            {"combo_index": 2, "pass_count": 93, "status": "completed", "combo_config": {}},
        ]
        assert _select_best_llm_trial(trials)["combo_index"] == 2

    def test_only_baseline_trials_returns_none(self) -> None:
        from core.tasks.m3_tasks import _select_best_llm_trial

        trials = [
            {"combo_index": i, "pass_count": 90, "status": "completed", "combo_config": {"baseline": True}}
            for i in range(3)
        ]
        assert _select_best_llm_trial(trials) is None
