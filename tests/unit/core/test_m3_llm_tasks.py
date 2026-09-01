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
