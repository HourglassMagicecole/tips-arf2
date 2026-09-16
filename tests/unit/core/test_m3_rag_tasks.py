"""M3 RAG 판 Celery task — 등록·직렬 체인·finalize 재사용 (PLAN_m3-kolas-stage4.md Task C)."""

from __future__ import annotations


class TestTaskRegistration:
    def test_tasks_registered(self) -> None:
        import core.tasks.m3_tasks  # noqa: F401
        from core.tasks.celery_app import celery_app

        for name in ("m3.rag_optimize", "m3.run_rag_combination"):
            assert name in celery_app.tasks, name


class TestBuildRagChain:
    def test_chain_is_serial_and_reuses_finalize_llm(self) -> None:
        """조합은 chain 직렬 — 같은 project_dir을 공유하므로 병렬(chord)이면 충돌한다.

        마감은 m3.finalize_llm 재사용 (트랙 무관: trials→best(pass_count)→속도 판정).
        """
        from celery.canvas import _chain

        from core.tasks.m3_tasks import _build_rag_chain

        combos = [{"nodes": [], "metrics": ["retrieval_f1"], "project_dir": f"/tmp/p/{i}"} for i in range(3)]
        workflow = _build_rag_chain("run-1", combos)

        assert isinstance(workflow, _chain)
        assert len(workflow.tasks) == 4
        assert workflow.tasks[-1].task == "m3.finalize_llm"
        assert all(sig.task == "m3.run_rag_combination" for sig in workflow.tasks[:-1])
        assert all(sig.immutable for sig in workflow.tasks)
        # combo_index는 목록 순서다
        assert [sig.args[2] for sig in workflow.tasks[:-1]] == [0, 1, 2]


class TestCreateRunTrack:
    def test_create_llm_optimization_run_accepts_track(self) -> None:
        """같은 생성 헬퍼가 track='rag' 판도 만든다 (테이블·마감 공용)."""
        import inspect

        from core.tasks.task_db_helpers import create_llm_optimization_run

        assert "track" in inspect.signature(create_llm_optimization_run).parameters


class TestReviewRoutesRegistered:
    def test_review_routes_exist(self) -> None:
        from app.api.v1.m3 import router

        paths = {route.path for route in router.routes if hasattr(route, "path")}
        for suffix in ("review/start", "review", "review/verdict", "review/complete"):
            assert any(p.endswith(f"/optimization/{{optimization_run_id}}/{suffix}") for p in paths), suffix


class TestRagSuggestRoute:
    def test_rag_suggest_route_exists(self) -> None:
        """RAG 판도 LLM 트랙처럼 실패 사례에서 탐색 계획을 제안받는다 (PLAN §14)."""
        from app.api.v1.m3 import router

        paths = {route.path for route in router.routes if hasattr(route, "path")}
        assert any(p.endswith("/optimization/rag/suggest") for p in paths)


class TestBuildRerunChain:
    def test_only_failed_combos_rerun_with_same_config_then_finalize(self) -> None:
        """실패 조합만 같은 combo_config·combo_index로 다시 돌고, 끝은 finalize_llm(best·속도 재계산)."""
        from celery.canvas import _chain

        from core.tasks.m3_tasks import build_rerun_chain

        failed = [{"combo_index": 7, "combo_config": {"top_k": 3}}, {"combo_index": 2, "combo_config": {"top_k": 1}}]
        for track, task_name in (("rag", "m3.run_rag_combination"), ("llm", "m3.run_llm_combination")):
            workflow = build_rerun_chain("run-1", track, failed)
            assert isinstance(workflow, _chain)
            assert [sig.task for sig in workflow.tasks] == [task_name, task_name, "m3.finalize_llm"]
            assert all(sig.immutable for sig in workflow.tasks)
            # combo_index 순, 구성은 저장된 것 그대로
            assert [sig.args[1:] for sig in workflow.tasks[:-1]] == [({"top_k": 1}, 2), ({"top_k": 3}, 7)]
