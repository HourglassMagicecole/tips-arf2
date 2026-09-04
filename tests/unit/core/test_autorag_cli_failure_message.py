"""AutoRAG CLI 실패 메시지 — 원인은 stdout(AutoRAG 로거)에도 찍힌다 (2026-09-03 판 a4c78710: stderr엔 HF 경고뿐)."""

import os
import sys

import pytest

from core.adapters.autorag_adapter import run_cli_or_raise


def test_failure_message_includes_stdout_and_stderr_tails(tmp_path):
    cmd = [
        sys.executable,
        "-c",
        "import sys; print('ValueError: Please select the model between [...]'); "
        "print('Warning: HF Hub', file=sys.stderr); sys.exit(1)",
    ]
    with pytest.raises(RuntimeError) as exc:
        run_cli_or_raise(cmd, cwd=str(tmp_path), env=dict(os.environ), timeout=30)
    message = str(exc.value)
    assert "code=1" in message
    assert "Please select the model" in message
    assert "Warning: HF Hub" in message


def test_success_returns_quietly(tmp_path):
    run_cli_or_raise([sys.executable, "-c", "print('x' * 100000)"], cwd=str(tmp_path), env=dict(os.environ), timeout=30)
