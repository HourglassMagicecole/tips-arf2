"""AutoRAG 로컬 작업 디렉토리 정리 — 판 삭제 시 호스트(리포 루트 마운트)에 남는 산출물을 지운다 (PLAN §14)."""

from core.autorag_workdir import remove_run_workdirs


def test_removes_rag_trial_dirs_and_legacy_run_dir(tmp_path):
    run_id = "25034abd-121d-4f87-b518-507b32c3cd1f"
    other = "ffffffff-0000-0000-0000-000000000000"
    base = tmp_path / "m3_rag"
    for trial in ("trial_0", "trial_1"):
        (base / trial / run_id / "0").mkdir(parents=True)
        (base / trial / other).mkdir(parents=True)
    (base / run_id).mkdir()  # 옛 흐름 배치: <base>/<run_id>

    removed = remove_run_workdirs(str(base), run_id)

    assert sorted(removed) == sorted(
        [str(base / run_id), str(base / "trial_0" / run_id), str(base / "trial_1" / run_id)]
    )
    assert not (base / "trial_0" / run_id).exists()
    assert (base / "trial_0" / other).exists()  # 다른 판은 건드리지 않는다


def test_base_that_already_ends_with_run_id_uses_parent(tmp_path):
    run_id = "25034abd-121d-4f87-b518-507b32c3cd1f"
    scoped = tmp_path / "autorag" / run_id
    scoped.mkdir(parents=True)
    assert remove_run_workdirs(str(scoped), run_id) == [str(scoped)]
    assert not scoped.exists()


def test_missing_base_is_noop(tmp_path):
    assert remove_run_workdirs(str(tmp_path / "nope"), "x") == []


def test_refuses_empty_run_id(tmp_path):
    (tmp_path / "a").mkdir()
    assert remove_run_workdirs(str(tmp_path), "") == []
    assert (tmp_path / "a").exists()
