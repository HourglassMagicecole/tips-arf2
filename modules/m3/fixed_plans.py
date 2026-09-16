"""고정 계획(SPEC_m3-fixed-plans §2) — 축별 조합 목록을 저장소 파일로 고정한다.

파일: seed-data/m3/fixed_plans/{track}/{category}.json. track은 llm|rag. 저장 API는 없다(사용자 결정 09-16):
평가 업체는 불러온 내용으로 곧장 시작하고, 계획을 바꾸려면 파일을 고쳐 배포한다. sha256이 판의 증적이 된다.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

FIXED_PLAN_DIR = Path(__file__).resolve().parents[2] / "seed-data" / "m3" / "fixed_plans"
TRACKS = ("llm", "rag")


def fixed_plan_path(track: str, category: str) -> Path:
    if track not in TRACKS or "/" in category or ".." in category:
        raise ValueError(f"잘못된 고정 계획 위치: {track}/{category}")
    return FIXED_PLAN_DIR / track / f"{category}.json"


def load_fixed_plan(track: str, category: str) -> dict | None:
    """{track, category, sha256, plan} 또는 None. 파일 바이트 기준 해시라 공백만 바꿔도 다른 판본이다."""
    path = fixed_plan_path(track, category)
    if not path.is_file():
        return None
    raw = path.read_bytes()
    return {
        "track": track,
        "category": category,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "plan": json.loads(raw.decode("utf-8")),
    }
