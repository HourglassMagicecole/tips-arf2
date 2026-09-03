"""AutoRAG 로컬 작업 디렉토리 정리.

어댑터는 project_dir을 컨테이너 cwd(/app = 리포 루트 마운트) 기준 절대경로로 쓰므로 산출물이 호스트 리포 루트에
남는다(`m3_rag/trial_N/<run_id>`, 옛 흐름은 `autorag/<run_id>`). 판 삭제 API가 DB 기록과 함께 이 디렉토리도 지운다
(2026-09-03 사용자 결정). S3 산출물은 그대로 둔다(증적).
"""

from __future__ import annotations

import shutil
from pathlib import Path


def remove_run_workdirs(base_project_dir: str, run_id: str) -> list[str]:
    """`<base>/<run_id>`와 `<base>/trial_*/<run_id>`를 지우고 지운 경로를 돌려준다. run_id가 비면 아무것도 안 한다."""
    if not run_id or not base_project_dir:
        return []
    base = Path(base_project_dir)
    if base.name == run_id:  # 옛 흐름은 config_json에 run_id까지 붙은 경로가 박제돼 있다
        base = base.parent
    if not base.is_dir():
        return []
    targets = [base / run_id, *sorted(base.glob(f"trial_*/{run_id}"))]
    removed: list[str] = []
    for path in targets:
        if path.is_dir():
            shutil.rmtree(path)
            removed.append(str(path))
    return removed
